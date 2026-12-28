"""Emails to registered teams, phase 3 of event registration (docs/design/event-registration.md).

Organizers email selected cars, every car, the cars with releases missing, or a class, to everyone in each
car with an email or the drivers only, with fill-ins. Each send is kept on the event's messages list. Two
automatic reminders go out (a week and a day before the event, each on if the settings say so), with any
release still to sign; they run from the hourly housekeeping check (qa.purge_now_and_then), since the host
has no scheduler.

Replies: the email says who sent it and their address; RALLY_MAIL_SHARE_REPLY_TO=1 also sets Reply-To
(some relays call that spam, as with share emails).
"""
import re
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

import auth
import db
import perms

bp = Blueprint("regmail", __name__)

MOST = 400                       # recipients in one send
FILLINS = ("{first name}", "{car number}", "{class}", "{registration link}", "{unsigned releases}", "{event}", "{date}")


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS event_messages (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    audience TEXT NOT NULL,          -- what it went to, in words ("3 selected cars, everyone")
    recipients INTEGER NOT NULL,
    sent_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    automatic INTEGER NOT NULL DEFAULT 0,
    sent_at TEXT NOT NULL
);
""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(event_registration)")}
    for col in ("remind_week", "remind_day"):
        if col not in cols:
            con.execute(f"ALTER TABLE event_registration ADD COLUMN {col} INTEGER NOT NULL DEFAULT 1")
    cols = {r[1] for r in con.execute("PRAGMA table_info(registrations)")}
    for col in ("reminded_week", "reminded_day"):
        if col not in cols:
            con.execute(f"ALTER TABLE registrations ADD COLUMN {col} TEXT")


# ---------------------------------------------------------------- who

def audience(e, to, ids=()):
    """The registrations an audience means: 'selected' (ids), 'all', 'missing' (releases to sign),
    'class:<id>'."""
    import registration
    import waivers
    s = registration.settings(e["id"])
    regs = registration.active_regs(e["id"])
    if to == "selected":
        want = {int(i) for i in ids}
        return [r for r in db.all("SELECT * FROM registrations WHERE event_id = ? AND status IN ('registered', 'waitlist', 'offered') "
                                  "ORDER BY car_no, created_at", e["id"]) if r["id"] in want]
    if to == "waitlist":
        return db.all("SELECT * FROM registrations WHERE event_id = ? AND status IN ('waitlist', 'offered') ORDER BY created_at", e["id"])
    if to == "missing":
        return [r for r in regs if any(not x["signature"] for x in waivers.needed(r, s))]
    if to.startswith("class:"):
        cid = int(to.split(":", 1)[1]) if to.split(":", 1)[1].isdigit() else -1
        return [r for r in regs if r["class_id"] == cid]
    return regs


def recipients(regs, who):
    """[(registration, person)] for everyone in each car with an email, or the drivers only."""
    import registration
    out = []
    for r in regs:
        for p in registration.people_of(r["id"]):
            if p["email"] and (p["role"] == "driver" or (who == "everyone" and p["role"] == "adult")):
                out.append((r, p))
    return out


def audience_words(e, to, n_cars, who):
    if to.startswith("class:"):
        c = db.one("SELECT name FROM club_classes WHERE id = ?", to.split(":", 1)[1])
        what = f"the {c['name'] if c else ''} class"
    else:
        what = {"selected": "selected cars", "all": "all cars", "missing": "cars with releases to sign",
                "waitlist": "the waitlist"}.get(to, "cars")
    return f"{what} ({n_cars}), {'everyone' if who == 'everyone' else 'drivers only'}"


# ---------------------------------------------------------------- the words

def filled(text, e, reg, person, s):
    import registration
    import sheet
    import waivers
    cls = db.one("SELECT name FROM club_classes WHERE id = ?", reg["class_id"]) if reg["class_id"] else None
    left = [x for x in waivers.needed(reg, s) if not x["signature"]]
    unsigned = ", ".join(x["person"]["name"] if x["person"] else f"{x['child']['name']} (by a parent or guardian)"
                         for x in left) if left else "none"
    values = {"first name": person["name"].split()[0] if person["name"] else "",
              "car number": str(reg["car_no"] or ""), "class": cls["name"] if cls else "",
              "registration link": registration.public_url(url_for("reg.mine", code=reg["code"])),
              "unsigned releases": unsigned, "event": e["title"],
              "date": sheet.pretty_date(e["event_date"] or "") if e["event_date"] else ""}
    return re.sub(r"\{(first name|car number|class|registration link|unsigned releases|event|date)\}",
                  lambda m: values[m.group(1)], text)


def _footer(e):
    sender = g.user
    return (f"\n\n--\nSent by {sender['name']} ({sender['email']}) for {e['title']}, through CarRallys. "
            "To answer, write to that address.")


def _send_all(e, s, pairs, subject, body, footer):
    reply_to = g.user["email"] if g.user and current_app.config.get("MAIL_SHARE_REPLY_TO") else None
    failed = 0
    for reg, p in pairs:
        if auth.send_mail(p["email"], filled(subject, e, reg, p, s), filled(body, e, reg, p, s) + footer,
                          reply_to=reply_to):
            failed += 1
    return failed


# ---------------------------------------------------------------- organizers: compose and send

@bp.route("/events/<int:eid>/registrations/email", methods=["GET", "POST"])
@auth.login_required
def compose(eid):
    import registration
    e = registration._event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    s = registration.settings(eid)
    if s is None:
        abort(404)
    f = request.values
    to = f.get("to") or ("selected" if f.get("ids") else "all")
    ids = [i for i in (f.get("ids") or "").split(",") if i.isdigit()] or f.getlist("id")
    who = "drivers" if f.get("who") == "drivers" else "everyone"
    if registration.mode_for(e) == "rsvp":
        who = "drivers"
    regs = audience(e, to, ids)
    pairs = recipients(regs, who)
    problem = None
    if request.method == "POST":
        subject, body = (f.get("subject") or "").strip()[:200], (f.get("body") or "").strip()[:20000]
        if f.get("action") == "count":
            pass
        elif not subject or not body:
            problem = "Write a subject and a message."
        elif not pairs:
            problem = "No one to send it to."
        elif len(pairs) > MOST:
            problem = f"At most {MOST} people in one email."
        elif f.get("action") == "test":
            r0, p0 = pairs[0]
            auth.send_mail(g.user["email"], "[Test] " + filled(subject, e, r0, p0, s),
                           f"(A test, filled in as it would be for {p0['name']}, car {r0['car_no']}.)\n\n"
                           + filled(body, e, r0, p0, s) + _footer(e))
            flash(f"Sent you a test, filled in for {p0['name']}.")
            return render_template("reg_email.html", **_page(e, s, to, ids, who, regs, pairs, problem, f))
        elif f.get("action") == "send":
            failed = _send_all(e, s, pairs, subject, body, _footer(e))
            if f.get("copy"):
                auth.send_mail(g.user["email"], "[Copy] " + subject, body + _footer(e))
            db.insert("event_messages", event_id=eid, subject=subject, body=body,
                      audience=audience_words(e, to, len(regs), who), recipients=len(pairs) - failed,
                      sent_by=g.user["id"], sent_at=db.now())
            flash(f"Sent to {len(pairs) - failed} {'person' if len(pairs) - failed == 1 else 'people'}."
                  + (f" {failed} couldn't be sent: the mail server refused them." if failed else ""))
            return redirect(url_for("reg.registrations", eid=eid))
    return render_template("reg_email.html", **_page(e, s, to, ids, who, regs, pairs, problem, f)), 400 if problem else 200


def _page(e, s, to, ids, who, regs, pairs, problem, f):
    import registration
    return dict(e=e, s=s, to=to, ids=",".join(str(i) for i in ids), who=who, regs=regs, pairs=pairs, problem=problem,
                form=f, FILLINS=FILLINS, mode=registration.mode_for(e),
                classes=registration.offered_classes(e, s) if registration.mode_for(e) == "full" else [],
                sent=db.all("SELECT m.*, u.name AS by_name FROM event_messages m LEFT JOIN users u ON u.id = m.sent_by "
                            "WHERE m.event_id = ? ORDER BY m.id DESC LIMIT 30", e["id"]),
                missing=len(audience(e, "missing")), n_all=len(registration.active_regs(e["id"])),
                n_wait=len(audience(e, "waitlist")))


@bp.route("/events/<int:eid>/messages/<int:mid>")
@auth.login_required
def message(eid, mid):
    import registration
    e = registration._event(eid)
    if not perms.can_view_event(e, g.user):
        abort(403)
    m = db.one("SELECT m.*, u.name AS by_name FROM event_messages m LEFT JOIN users u ON u.id = m.sent_by "
               "WHERE m.id = ? AND m.event_id = ?", mid, eid)
    if m is None:
        abort(404)
    return render_template("reg_message.html", e=e, m=m)


def remind_releases(e, s, regs):
    """Send each adult still to sign their link again, and each driver the list. Returns emails sent."""
    import waivers
    n = 0
    for reg in regs:
        left = [x for x in waivers.needed(reg, s) if not x["signature"]]
        for x in left:
            if x["kind"] == "adult" and x["person"]["role"] == "adult" and x["person"]["email"]:
                waivers.send_link(e, x, x["person"])
                n += 1
        if left:
            import registration
            d = next(p for p in registration.people_of(reg["id"]) if p["role"] == "driver")
            auth.send_mail(d["email"], f"{e['title']}: releases still to sign",
                           filled("Hi {first name},\n\nReleases still to sign for car {car number}: {unsigned releases}. "
                                  "Sign them here before the event:\n", e, reg, d, s)
                           + registration.public_url(url_for("waivers.sign_car", code=reg["code"])) + "\n\nCarRallys")
            n += 1
    return n


# ---------------------------------------------------------------- automatic reminders

def _local_today():
    import registration
    return datetime.strptime(registration.local_now()[:10], "%Y-%m-%d").date()


def send_reminders(today=None):
    """A week before, and the day before, each registered car gets a reminder (once each)."""
    import registration
    import sheet
    import stages
    import waivers
    today = today or _local_today()
    rows = db.all("SELECT e.*, r.event_id AS rid FROM events e JOIN event_registration r ON r.event_id = e.id "
                  "WHERE r.enabled = 1 AND e.event_date IS NOT NULL AND e.event_date != ''")
    sent = 0
    for e in rows:
        if stages.status(e) not in ("open", "active"):
            continue
        try:
            day = date.fromisoformat(e["event_date"][:10])
        except ValueError:
            continue
        s = registration.settings(e["id"])
        which = "day" if day - today == timedelta(days=1) and s["remind_day"] else \
            "week" if timedelta(days=1) < day - today <= timedelta(days=7) and s["remind_week"] else None
        if which is None:
            continue
        n = 0
        for reg in registration.active_regs(e["id"]):
            if reg[f"reminded_{which}"]:
                continue
            if which == "week" and reg["created_at"][:10] >= (today - timedelta(days=1)).isoformat():
                db.update("registrations", "id = ?", [reg["id"]], reminded_week=db.now())   # just registered
                continue
            people = registration.people_of(reg["id"])
            d = next((p for p in people if p["role"] == "driver"), None)
            left = [x for x in waivers.needed(reg, s) if not x["signature"]]
            link = registration.public_url(url_for("reg.mine", code=reg["code"]))
            when = "tomorrow" if which == "day" else f"on {sheet.pretty_date(e['event_date'])}"
            import registration
            import events as events_mod
            times = registration.times_text(e, events_mod.route_for_version(e["route_version_id"]))
            body = (f"Hi {d['name'].split()[0]},\n\n{e['title']} is {when}"
                    + (f" ({times})" if times else "") + f". You're car {reg['car_no']}.\n\n"
                    + (s["confirm_note"] + "\n\n" if s["confirm_note"] else "")
                    + (filled("Releases still to sign: {unsigned releases}. Sign here: ", e, reg, d, s)
                       + registration.public_url(url_for("waivers.sign_car", code=reg["code"])) + "\n\n" if left else "")
                    + f"Your registration: {link}\n\nCarRallys")
            if d:
                auth.send_mail(d["email"], f"{e['title']} is {when}", body, link=link)
            if which == "week":
                for x in left:
                    if x["kind"] == "adult" and x["person"]["role"] == "adult" and x["person"]["email"]:
                        waivers.send_link(e, x, x["person"])
            db.update("registrations", "id = ?", [reg["id"]], **{f"reminded_{which}": db.now()})
            n += 1
        sent += n
        if n:
            db.insert("event_messages", event_id=e["id"], subject=f"Reminder: {e['title']} ({'the day before' if which == 'day' else 'a week before'})",
                      body="Automatic reminder, with any release still to sign.", audience="registered cars",
                      recipients=n, sent_by=None, automatic=1, sent_at=db.now())
    return sent
