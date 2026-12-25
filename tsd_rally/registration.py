"""Event registration, phase 1 (docs/design/event-registration.md).

A club event (clubs.plan 'club') gets **full registration**: a car with its driver, other adults and
children, a class, the car and an emergency contact. A Premium member's own event (their personal club)
gets an **RSVP**: a name, an email, how many people and a note. A Free member's own events get neither
(mode_for). Each registration or RSVP becomes one of the event's teams, numbered in order.

  organizers   /events/<id>/registration      the settings (event_registration)
               /events/<id>/registrations     the list, with a CSV
  anyone       /e/<slug>                      the event's public page, with the registration card
               /e/<slug>/register             the form; no account needed
               /e/<slug>/find                 "Already registered?": the link is emailed again
  the team     /r/<code>                      My registration (the link in the confirmation email):
                                              change or cancel until the change deadline

The public page needs the event open (or later) and registration turned on; registration itself is open
between its dates while the event is open, and until the car limit is reached. Times are the club's local
time (RALLY_TIMEZONE, America/Los_Angeles by default). Later phases add waivers, fees, meals, the waitlist,
emails to teams and check-in.
"""
import csv
import io
import re
import secrets
from datetime import datetime

from flask import (Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request,
                   url_for)

import auth
import db
import perms
import plans
import stages

bp = Blueprint("reg", __name__)

MODES = {"full": "Registration", "rsvp": "RSVP"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+()./\- ]{7,25}$")
STATES = {"off": "Not taking registrations", "soon": "Not open yet", "open": "Registration open",
          "full": "Full", "closed": "Registration closed", "over": "Event over"}
CODE_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS event_registration (
    event_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL DEFAULT 0,
    slug TEXT UNIQUE,                         -- the public page: /e/<slug>
    opens_at TEXT,                            -- 'YYYY-MM-DD HH:MM', the club's local time
    closes_at TEXT,
    show_before INTEGER NOT NULL DEFAULT 1,   -- the public page before it opens ("Not open yet")
    car_limit INTEGER,
    max_people INTEGER NOT NULL DEFAULT 4,
    minors TEXT NOT NULL DEFAULT 'allowed',   -- allowed | no
    adult_phone TEXT NOT NULL DEFAULT 'optional',  -- other adults' phone: required | optional | off
    classes TEXT NOT NULL DEFAULT '',         -- the club classes offered: ids, comma separated ('' all)
    ask_car INTEGER NOT NULL DEFAULT 1,
    ask_emergency INTEGER NOT NULL DEFAULT 1,
    entry TEXT NOT NULL DEFAULT '',           -- the entry fee as shown ("$45 a car, at check-in"); phase 5 charges
    change_until TEXT,                        -- teams change or cancel until then (default: closes_at)
    about TEXT NOT NULL DEFAULT '',           -- the public page's words
    confirm_note TEXT NOT NULL DEFAULT '',    -- added to the confirmation email
    notify_organizers INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS registrations (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    code TEXT NOT NULL UNIQUE,                -- My registration: /r/<code>
    kind TEXT NOT NULL DEFAULT 'full',        -- full | rsvp
    status TEXT NOT NULL DEFAULT 'registered',-- registered | cancelled
    team_id INTEGER REFERENCES teams(id) ON DELETE SET NULL,
    car_no INTEGER,
    class_id INTEGER REFERENCES club_classes(id) ON DELETE SET NULL,
    car TEXT NOT NULL DEFAULT '',
    emergency TEXT NOT NULL DEFAULT '',
    people INTEGER NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT '',
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    cancelled_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_registrations_event ON registrations(event_id);
CREATE TABLE IF NOT EXISTS registrants (
    id INTEGER PRIMARY KEY,
    registration_id INTEGER NOT NULL REFERENCES registrations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,                       -- driver | adult | child (an RSVP has just its driver)
    name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    age INTEGER,                              -- children
    position INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_registrants_reg ON registrants(registration_id);
""")


# ---------------------------------------------------------------- rules

def mode_for(e):
    """'full' for a club's event, 'rsvp' for a Premium member's own event, None otherwise."""
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    if club is None:
        return None
    if club["personal_user_id"]:
        owner = db.one("SELECT * FROM users WHERE id = ?", club["personal_user_id"])
        return "rsvp" if plans.is_premium(owner) else None
    return "full" if club["plan"] == "club" else None


def local_now():
    """Now in the clubs' time zone, as 'YYYY-MM-DD HH:MM' (tests replace this)."""
    name = current_app.config.get("TIMEZONE") or "America/Los_Angeles"
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(name)).strftime("%Y-%m-%d %H:%M")
    except Exception:                      # noqa: BLE001  (no time zone data on the host)
        from datetime import timedelta, timezone
        return datetime.now(timezone(timedelta(hours=-8))).strftime("%Y-%m-%d %H:%M")


def settings(eid):
    return db.one("SELECT * FROM event_registration WHERE event_id = ?", eid)


def active_regs(eid):
    return db.all("SELECT * FROM registrations WHERE event_id = ? AND status = 'registered' ORDER BY car_no, id", eid)


def cars_taken(eid):
    return db.one("SELECT COUNT(*) AS n FROM registrations WHERE event_id = ? AND status = 'registered'", eid)["n"]


def state(e, s=None):
    """Where registration stands: off | soon | open | full | closed | over (STATES)."""
    s = s if s is not None else settings(e["id"])
    st = stages.status(e)
    if s is None or not s["enabled"] or st in ("draft", "cancelled") or not mode_for(e):
        return "off"
    if st == "closed":
        return "over"
    if st != "open":
        return "closed"
    now = local_now()
    if s["opens_at"] and now < s["opens_at"]:
        return "soon"
    if s["closes_at"] and now >= s["closes_at"]:
        return "closed"
    if s["car_limit"] and cars_taken(e["id"]) >= s["car_limit"]:
        return "full"
    return "open"


def page_visible(e, s=None):
    """Is the public page up? Registration on, the event open or later, and before it opens only with
    show_before."""
    s = s if s is not None else settings(e["id"])
    st = state(e, s)
    return st != "off" and (st != "soon" or bool(s["show_before"]))


def can_change(e, s, reg):
    """May a team still change or cancel its own registration?"""
    if reg["status"] != "registered" or stages.status(e) != "open":
        return False
    until = s["change_until"] or s["closes_at"]
    return not until or local_now() < until


def offered_classes(e, s):
    """The club's classes this event offers (TSD rallies, and any event whose club has classes)."""
    rows = db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", e["club_id"])
    picked = {int(x) for x in (s["classes"] or "").split(",") if x.strip().isdigit()} if s else set()
    return [c for c in rows if not picked or c["id"] in picked]


def new_slug(e):
    base = re.sub(r"[^a-z0-9]+", "-", (e["title"] or "event").lower()).strip("-")[:50] or "event"
    slug, n = base, 2
    while db.one("SELECT 1 FROM event_registration WHERE slug = ? AND event_id != ?", slug, e["id"]):
        slug, n = f"{base}-{n}", n + 1
    return slug


def new_code():
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(24))
        if not db.one("SELECT 1 FROM registrations WHERE code = ?", code):
            return code


def public_url(path):
    import live
    return live.public_base() + path


def _event(eid):
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is None:
        abort(404)
    return e


def _by_slug(slug):
    s = db.one("SELECT * FROM event_registration WHERE slug = ?", slug)
    if s is None:
        abort(404)
    e = _event(s["event_id"])
    if not page_visible(e, s) and not perms.can_view_event(e, g.user):
        abort(404)
    return e, s


def _clean_when(date, time, default_time):
    """('2027-02-01', '9:00') -> '2027-02-01 09:00'; ('', ...) -> None; a bad date -> False."""
    date, time = (date or "").strip(), (time or "").strip() or default_time
    if not date:
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*([ap]m?)?", time.lower())
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not m:
        return False
    h, mi = int(m.group(1)), int(m.group(2))
    if m.group(3):
        h = h % 12 + (12 if m.group(3).startswith("p") else 0)
    if h > 23 or mi > 59:
        return False
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return False
    return f"{date} {h:02d}:{mi:02d}"


def pretty_when(value):
    """'2027-03-07 23:59' -> 'Sun, Mar 7 at 11:59 pm'."""
    if not value:
        return ""
    d = datetime.strptime(value, "%Y-%m-%d %H:%M")
    t = d.strftime("%I:%M %p").lstrip("0").lower()
    return f"{d.strftime('%a, %b')} {d.day} at {t}"


# ---------------------------------------------------------------- organizers: settings

@bp.route("/events/<int:eid>/registration", methods=["GET", "POST"])
@auth.login_required
def setup(eid):
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    mode = mode_for(e)
    s = settings(eid)
    problem = None
    if request.method == "POST" and mode:
        f = request.form
        opens = _clean_when(f.get("opens_date"), f.get("opens_time"), "00:00")
        closes = _clean_when(f.get("closes_date"), f.get("closes_time"), "23:59")
        change = _clean_when(f.get("change_date"), f.get("change_time"), "23:59")
        limit = (f.get("car_limit") or "").strip()
        people = (f.get("max_people") or "4").strip()
        if False in (opens, closes, change):
            problem = "Give dates as YYYY-MM-DD and times like 9:00 or 9:00 pm."
        elif opens and closes and closes <= opens:
            problem = "Registration closes before it opens."
        elif limit and not (limit.isdigit() and 0 < int(limit) <= 2000):
            problem = "The most cars is a whole number."
        elif not (people.isdigit() and 1 <= int(people) <= 12):
            problem = "The most people a car is a number from 1 to 12."
        if problem is None:
            classes = ",".join(c for c in f.getlist("class") if c.isdigit())
            all_ids = [str(c["id"]) for c in db.all("SELECT id FROM club_classes WHERE club_id = ?", e["club_id"])]
            if sorted(classes.split(",")) == sorted(all_ids):
                classes = ""
            values = dict(
                enabled=1 if f.get("enabled") else 0, opens_at=opens, closes_at=closes,
                show_before=1 if f.get("show_before") else 0, car_limit=int(limit) if limit else None,
                max_people=int(people), minors="no" if f.get("minors") == "no" else "allowed",
                adult_phone=f.get("adult_phone") if f.get("adult_phone") in ("required", "optional", "off") else "optional",
                classes=classes, ask_car=1 if f.get("ask_car") else 0, ask_emergency=1 if f.get("ask_emergency") else 0,
                entry=(f.get("entry") or "").strip()[:120], change_until=change,
                about=(f.get("about") or "").strip()[:4000], confirm_note=(f.get("confirm_note") or "").strip()[:1000],
                notify_organizers=1 if f.get("notify_organizers") else 0, updated_at=db.now(),
                remind_week=1 if f.get("remind_week") else 0, remind_day=1 if f.get("remind_day") else 0)
            if mode == "full":
                import waivers
                ours = {w["id"]: w for w in waivers.club_waivers(e["club_id"])}
                wid, mid = f.get("waiver_id", type=int), f.get("minor_waiver_id", type=int)
                values.update(waiver_id=wid if wid in ours and ours[wid]["kind"] == "adult" else None,
                              minor_waiver_id=mid if mid in ours and ours[mid]["kind"] == "minor" else None,
                              signers="driver" if f.get("signers") == "driver" else "all")
            if s is None:
                db.insert("event_registration", event_id=eid, slug=new_slug(e), **values)
            else:
                db.update("event_registration", "event_id = ?", [eid], **values)
            s = settings(eid)
            flash("Registration saved." + ("" if s["enabled"] else " It's turned off: tick Take registrations to open it."))
            return redirect(url_for("reg.setup", eid=eid))
    return render_template("reg_setup.html", e=e, s=s, mode=mode, problem=problem, form=request.form if problem else None,
                           classes=db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", e["club_id"]),
                           chosen={int(x) for x in (s["classes"] or "").split(",") if x.strip().isdigit()} if s else set(),
                           st=state(e, s) if s else "off", STATES=STATES, n=cars_taken(eid),
                           url=public_url(url_for("reg.public", slug=s["slug"])) if s else None,
                           event_status=stages.status(e), waiver_list=_waiver_list(e) if mode == "full" else [],
                           club=db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"]),
                           is_club_admin=perms.is_club_admin(g.user, e["club_id"]))


def _waiver_list(e):
    import waivers
    return waivers.club_waivers(e["club_id"])


def setup_summary(e):
    """For the event page: the registration card's line (None when the event can't take registrations)."""
    mode = mode_for(e)
    if not mode:
        return None
    s = settings(e["id"])
    return {"mode": mode, "label": MODES[mode], "set": s is not None, "state": state(e, s) if s else "off",
            "state_label": STATES[state(e, s)] if s else "Not set up", "n": cars_taken(e["id"]),
            "limit": s["car_limit"] if s else None, "slug": s["slug"] if s else None}


# ---------------------------------------------------------------- organizers: the list

def people_of(reg_id):
    return db.all("SELECT * FROM registrants WHERE registration_id = ? ORDER BY position, id", reg_id)


def rows_for(e, status="registered"):
    regs = db.all("SELECT r.*, c.name AS class_name FROM registrations r LEFT JOIN club_classes c ON c.id = r.class_id "
                  "WHERE r.event_id = ? AND (? = 'all' OR r.status = ?) ORDER BY r.status, r.car_no, r.id",
                  e["id"], status, status)
    out = []
    import waivers
    s = settings(e["id"])
    for r in regs:
        ppl = people_of(r["id"])
        driver = next((p for p in ppl if p["role"] == "driver"), None)
        signed, total = waivers.counts(r, s) if s else (0, 0)
        out.append({"r": r, "driver": driver, "adults": [p for p in ppl if p["role"] == "adult"], "signed": signed, "total": total,
                    "children": [p for p in ppl if p["role"] == "child"],
                    "count": r["people"] if r["kind"] == "rsvp" else len(ppl)})
    return out


SORTS = {"car": lambda x: (x["r"]["car_no"] or 10 ** 6, x["r"]["id"]),
         "driver": lambda x: (x["driver"]["name"].lower() if x["driver"] else "", x["r"]["id"]),
         "class": lambda x: ((x["r"]["class_name"] or "~").lower(), x["r"]["car_no"] or 0),
         "releases": lambda x: (x["signed"] - x["total"], x["r"]["car_no"] or 0),
         "people": lambda x: (x["count"], x["r"]["car_no"] or 0),
         "registered": lambda x: (x["r"]["created_at"], x["r"]["id"])}


def _filtered(rows, a):
    """The list's filters: q (names, emails, car, emergency contact), missing (releases to sign), minors,
    cls (a class id)."""
    q = (a.get("q") or "").strip().lower()
    if q:
        def hit(x):
            ppl = [x["driver"]] + x["adults"] + x["children"]
            hay = " ".join([(p["name"] + " " + p["email"] + " " + p["phone"]) for p in ppl if p]
                           + [x["r"]["car"], x["r"]["emergency"], x["r"]["note"], str(x["r"]["car_no"] or "")])
            return q in hay.lower()
        rows = [x for x in rows if hit(x)]
    if a.get("missing"):
        rows = [x for x in rows if x["signed"] < x["total"]]
    if a.get("minors"):
        rows = [x for x in rows if x["children"]]
    if (a.get("cls") or "").isdigit():
        rows = [x for x in rows if x["r"]["class_id"] == int(a["cls"])]
    return rows


@bp.route("/events/<int:eid>/registrations")
@auth.login_required
def registrations(eid):
    e = _event(eid)
    if not perms.can_view_event(e, g.user):
        abort(403)
    s = settings(eid)
    if s is None:
        return redirect(url_for("reg.setup", eid=eid))
    a = request.args
    status = a.get("status") if a.get("status") in ("registered", "cancelled", "all") else "registered"
    if a.get("format") == "csv":
        return _csv(e, _filtered(rows_for(e, "all"), a) if any(a.get(k) for k in ("q", "missing", "minors", "cls"))
                    else rows_for(e, "all"))
    every = rows_for(e)
    rows = _filtered(rows_for(e, status) if status != "registered" else every, a)
    sort = a.get("sort") if a.get("sort") in SORTS else "car"
    rows.sort(key=SORTS[sort], reverse=bool(a.get("desc")))
    totals = {"cars": len(every), "people": sum(x["count"] for x in every),
              "children": sum(len(x["children"]) for x in every),
              "missing": sum(1 for x in every if x["signed"] < x["total"]),
              "unsigned": sum(x["total"] - x["signed"] for x in every),
              "cancelled": db.one("SELECT COUNT(*) AS n FROM registrations WHERE event_id = ? AND status = 'cancelled'", eid)["n"]}
    mode = mode_for(e)
    keep = {k: v for k, v in a.items() if k in ("status", "q", "missing", "minors", "cls") and v}

    def sort_url(key):
        return url_for("reg.registrations", eid=eid, sort=key, desc=1 if sort == key and not a.get("desc") else None, **keep)
    return render_template("reg_list.html", e=e, s=s, rows=rows, status=status, totals=totals, mode=mode,
                           st=state(e, s), STATES=STATES, can_edit=perms.can_edit_event(e, g.user), args=a, keep=keep,
                           sort=sort, desc=bool(a.get("desc")), sort_url=sort_url,
                           classes=offered_classes(e, s) if mode == "full" else [],
                           filtered=any(a.get(k) for k in ("q", "missing", "minors", "cls")),
                           url=public_url(url_for("reg.public", slug=s["slug"])))


@bp.route("/events/<int:eid>/registrations/bulk", methods=["POST"])
@auth.login_required
def bulk(eid):
    """The list's bulk bar: email the ticked cars, set their class, or send their release reminders."""
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    s = settings(eid)
    f = request.form
    ids = [int(i) for i in f.getlist("id") if i.isdigit()]
    regs = [r for r in active_regs(eid) if r["id"] in ids]
    action = f.get("action")
    if action == "email" or action == "email_all":
        return redirect(url_for("regmail.compose", eid=eid, to="selected" if action == "email" else "all",
                                ids=",".join(str(r["id"]) for r in regs) if action == "email" else None))
    if not regs:
        flash("Tick the cars first.")
        return redirect(url_for("reg.registrations", eid=eid))
    if action == "class":
        cid = f.get("class_id", type=int)
        if cid not in {c["id"] for c in offered_classes(e, s)}:
            flash("Choose a class.")
        else:
            for r in regs:
                db.update("registrations", "id = ?", [r["id"]], class_id=cid, updated_at=db.now())
                if r["team_id"]:
                    db.update("teams", "id = ?", [r["team_id"]], class_id=cid, updated_at=db.now())
            flash(f"Class set for {len(regs)} car{'s' if len(regs) != 1 else ''}.")
    elif action == "remind":
        import regmail
        n = regmail.remind_releases(e, s, regs)
        flash(f"Sent {n} release reminder{'s' if n != 1 else ''}." if n else "Those cars have nothing left to sign.")
    return redirect(url_for("reg.registrations", eid=eid))


def _csv(e, rows):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Car", "Status", "Driver", "Email", "Phone", "Other adults", "Their emails", "Children",
                "People", "Class", "Car (make, model, colour)", "Emergency contact", "Note", "Registered"])
    for x in rows:
        r, d = x["r"], x["driver"]
        w.writerow([r["car_no"] or "", r["status"], d["name"] if d else "", d["email"] if d else "",
                    d["phone"] if d else "", "; ".join(a["name"] for a in x["adults"]),
                    "; ".join(a["email"] for a in x["adults"]),
                    "; ".join(f"{c['name']} ({c['age']})" for c in x["children"]), x["count"],
                    r["class_name"] or "", r["car"], r["emergency"], r["note"], r["created_at"][:10]])
    name = re.sub(r"[^A-Za-z0-9]+", "-", e["title"]).strip("-") or "event"
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}-registrations.csv"'})


def _reg_of(eid, rid):
    reg = db.one("SELECT * FROM registrations WHERE id = ? AND event_id = ?", rid, eid)
    if reg is None:
        abort(404)
    return reg


@bp.route("/events/<int:eid>/registrations/<int:rid>/releases")
@auth.login_required
def releases(eid, rid):
    return redirect(url_for("reg.car", eid=eid, rid=rid) + "#releases")


@bp.route("/events/<int:eid>/registrations/<int:rid>")
@auth.login_required
def car(eid, rid):
    """A car's page for organizers and helpers: everyone in it, the answers, the releases (with PDFs),
    the emails sent to the event, and (organizers) change, car number, resend, email, cancel."""
    e = _event(eid)
    if not perms.can_view_event(e, g.user):
        abort(403)
    reg = _reg_of(eid, rid)
    s = settings(eid)
    import waivers
    people = people_of(rid)
    cls = db.one("SELECT name FROM club_classes WHERE id = ?", reg["class_id"]) if reg["class_id"] else None
    return render_template("reg_car.html", e=e, s=s, reg=reg, people=people, cls=cls, items=waivers.needed(reg, s),
                           mode=mode_for(e), can_edit=perms.can_edit_event(e, g.user),
                           driver=next((p for p in people if p["role"] == "driver"), None),
                           link=public_url(url_for("reg.mine", code=reg["code"])))


@bp.route("/events/<int:eid>/registrations/<int:rid>/edit", methods=["GET", "POST"])
@auth.login_required
def organizer_edit(eid, rid):
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    reg = _reg_of(eid, rid)
    if reg["status"] != "registered":
        abort(404)
    return _edit(e, settings(eid), reg, organizer=True)


@bp.route("/events/<int:eid>/registrations/<int:rid>/number", methods=["POST"])
@auth.login_required
def set_number(eid, rid):
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    reg = _reg_of(eid, rid)
    n = (request.form.get("car_no") or "").strip()
    if not (n.isdigit() and 0 < int(n) <= 9999):
        flash("A car number is a whole number.")
    elif db.one("SELECT 1 FROM teams WHERE event_id = ? AND car_no = ? AND id IS NOT ?", eid, int(n), reg["team_id"]):
        flash(f"Car {n} is taken.")
    else:
        db.update("registrations", "id = ?", [rid], car_no=int(n), updated_at=db.now())
        if reg["team_id"]:
            db.update("teams", "id = ?", [reg["team_id"]], car_no=int(n), updated_at=db.now())
        _sync(e)
        flash(f"Now car {n}.")
    return redirect(url_for("reg.car", eid=eid, rid=rid))


@bp.route("/events/<int:eid>/registrations/<int:rid>/resend", methods=["POST"])
@auth.login_required
def resend(eid, rid):
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    reg = _reg_of(eid, rid)
    send_confirmation(e, settings(eid), reg, changed=False, organizers=False)
    flash("Sent the confirmation again, with the registration's link.")
    return redirect(url_for("reg.car", eid=eid, rid=rid))


@bp.route("/events/<int:eid>/registrations/<int:rid>/cancel", methods=["POST"])
@auth.login_required
def organizer_cancel(eid, rid):
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    reg = db.one("SELECT * FROM registrations WHERE id = ? AND event_id = ?", rid, eid)
    if reg is None:
        abort(404)
    if reg["status"] == "registered":
        _cancel(e, reg)
        flash(f"Car {reg['car_no'] or ''} cancelled. Its team is gone from the event.".replace("Car  ", "The car "))
    return redirect(url_for("reg.registrations", eid=eid))


# ---------------------------------------------------------------- anyone: the public page and the form

@bp.route("/e/<slug>")
def public(slug):
    e, s = _by_slug(slug)
    import events
    import sheet
    route = events.route_for_version(e["route_version_id"])
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    import kinds as route_kinds
    return render_template("reg_public.html", e=e, s=s, st=state(e, s), STATES=STATES, mode=mode_for(e),
                           n=cars_taken(e["id"]), route=route, club=None if club["personal_user_id"] else club,
                           kind_label=route_kinds.label(route["kind"]), pretty_date=sheet.pretty_date(e["event_date"] or ""),
                           logo=events.event_logo(e, club), classes=offered_classes(e, s), when=pretty_when,
                           organizer=perms.can_edit_event(e, g.user))


def _form_values(f, e, s, mode):
    """(values, people, problem) from the registration form."""
    if mode == "rsvp":
        name, email = (f.get("name") or "").strip()[:80], (f.get("email") or "").strip()[:120]
        n = (f.get("people") or "1").strip()
        if not name:
            return None, None, "Enter your name."
        if not EMAIL_RE.match(email):
            return None, None, "Enter your email address."
        if not (n.isdigit() and 1 <= int(n) <= s["max_people"]):
            return None, None, f"People in your car: 1 to {s['max_people']}."
        return ({"people": int(n), "note": (f.get("note") or "").strip()[:500]},
                [{"role": "driver", "name": name, "email": email, "phone": "", "age": None}], None)
    people = []
    name, email, phone = ((f.get(k) or "").strip() for k in ("driver_name", "driver_email", "driver_phone"))
    if not name:
        return None, None, "Enter the driver's name."
    if not EMAIL_RE.match(email):
        return None, None, "Enter the driver's email address."
    if not PHONE_RE.match(phone):
        return None, None, "Enter the driver's mobile phone number."
    people.append({"role": "driver", "name": name[:80], "email": email[:120], "phone": phone[:25], "age": None})
    names, emails = f.getlist("adult_name"), f.getlist("adult_email")
    phones = f.getlist("adult_phone") + [""] * len(names)
    for i, an in enumerate(names):
        an, ae, ap = an.strip(), (emails[i] if i < len(emails) else "").strip(), phones[i].strip()
        if not (an or ae or ap):
            continue
        if not an:
            return None, None, "Give each adult's name."
        if not EMAIL_RE.match(ae):
            return None, None, f"Enter {an}'s email address: every adult signs up with one."
        if s["adult_phone"] == "required" and not PHONE_RE.match(ap):
            return None, None, f"Enter {an}'s mobile phone number."
        if ap and s["adult_phone"] != "off" and not PHONE_RE.match(ap):
            return None, None, f"{an}'s phone number doesn't look right."
        people.append({"role": "adult", "name": an[:80], "email": ae[:120],
                       "phone": ap[:25] if s["adult_phone"] != "off" else "", "age": None})
    if s["minors"] != "no" and f.get("minors") == "yes":
        ages = f.getlist("child_age")
        for i, cn in enumerate(f.getlist("child_name")):
            cn, ca = cn.strip(), (ages[i] if i < len(ages) else "").strip()
            if not (cn or ca):
                continue
            if not cn:
                return None, None, "Give each child's first name."
            if not (ca.isdigit() and 0 <= int(ca) <= 17):
                return None, None, f"Give {cn}'s age (under 18)."
            people.append({"role": "child", "name": cn[:40], "email": "", "phone": "", "age": int(ca)})
        if not any(p["role"] == "child" for p in people):
            return None, None, "Give each child's first name and age, or answer No to anyone under 18."
    if len(people) > s["max_people"]:
        return None, None, f"At most {s['max_people']} people a car, children included."
    values = {"people": len(people), "class_id": None, "car": "", "emergency": ""}
    classes = offered_classes(e, s)
    if classes:
        cid = f.get("class_id")
        if not (cid and cid.isdigit() and int(cid) in {c["id"] for c in classes}):
            return None, None, "Choose your class."
        values["class_id"] = int(cid)
    if s["ask_car"]:
        values["car"] = (f.get("car") or "").strip()[:120]
    if s["ask_emergency"]:
        values["emergency"] = (f.get("emergency") or "").strip()[:160]
        if not values["emergency"]:
            return None, None, "Give an emergency contact who isn't in the car: a name and phone number."
    values["note"] = (f.get("note") or "").strip()[:500]
    return values, people, None


def _next_car(eid):
    row = db.one("SELECT MAX(car_no) AS n FROM teams WHERE event_id = ?", eid)
    n = (row["n"] or 0) + 1
    while db.one("SELECT 1 FROM teams WHERE event_id = ? AND car_no = ?", eid, n):
        n += 1
    return n


def _team_fields(people, values):
    driver = next(p for p in people if p["role"] == "driver")
    nav = next((p for p in people if p["role"] == "adult"), None)
    return {"name": driver["name"][:80], "driver": driver["name"][:80], "navigator": nav["name"][:80] if nav else "",
            "class_id": values.get("class_id")}


def _save_people(rid, people):
    """Save the car's people, keeping each one who stays (same role and name, or same email) as the same
    row, so their signatures still count."""
    import waivers
    old = db.all("SELECT * FROM registrants WHERE registration_id = ?", rid)
    kept = set()
    for i, p in enumerate(people):
        same = next((o for o in old if o["id"] not in kept and o["role"] == p["role"] and
                     (waivers.norm(o["name"]) == waivers.norm(p["name"]) or (p["email"] and o["email"].lower() == p["email"].lower()))), None)
        if same:
            kept.add(same["id"])
            db.update("registrants", "id = ?", [same["id"]], position=i, **p)
        else:
            db.insert("registrants", registration_id=rid, position=i, **p)
    for o in old:
        if o["id"] not in kept:
            db.run("DELETE FROM registrants WHERE id = ?", o["id"])


def _sync(e):
    """A live event's number of cars follows its teams; a printed one's grows to the highest car number."""
    import events
    import live
    route = events.route_for_version(e["route_version_id"])
    if live.event_is_live(e, route["kind"]):
        stages.sync_car_count(e["id"])
        return
    top = db.one("SELECT MAX(car_no) AS n FROM registrations WHERE event_id = ? AND status = 'registered'", e["id"])["n"]
    car_count = db.one("SELECT car_count FROM events WHERE id = ?", e["id"])["car_count"]
    if top and top > car_count:
        stages.set_car_count(e["id"], car_count, top)


def _register(e, s, mode, values, people):
    """Save a registration and its team. Returns the registration."""
    import live
    stamp = db.now()
    car = _next_car(e["id"])
    tid = db.insert("teams", event_id=e["id"], car_no=car, join_code=live.new_code(), source="registration",
                    created_at=stamp, updated_at=stamp, **_team_fields(people, values))
    rid = db.insert("registrations", event_id=e["id"], code=new_code(), kind=mode, team_id=tid, car_no=car,
                    user_id=g.user["id"] if g.user else None, created_at=stamp, updated_at=stamp, **values)
    _save_people(rid, people)
    _sync(e)
    return db.one("SELECT * FROM registrations WHERE id = ?", rid)


def _cancel(e, reg):
    stamp = db.now()
    db.update("registrations", "id = ?", [reg["id"]], status="cancelled", cancelled_at=stamp, updated_at=stamp,
              team_id=None)
    if reg["team_id"]:
        db.run("DELETE FROM teams WHERE id = ?", reg["team_id"])
    _sync(e)


def _organizer_emails(e):
    return [r["email"] for r in db.all(
        "SELECT DISTINCT u.email FROM event_organizers o JOIN users u ON u.id = o.user_id "
        "WHERE o.event_id = ? AND o.role = 'organizer'", e["id"])]


def _summary_text(e, reg, people):
    lines = []
    for p in people:
        role = {"driver": "driver", "adult": "", "child": f"{p['age']}"}[p["role"]]
        lines.append(f"  {p['name']}" + (f" ({role})" if role else ""))
    if reg["kind"] == "rsvp":
        lines = [f"  {people[0]['name']}, {reg['people']} in the car"]
    cls = db.one("SELECT name FROM club_classes WHERE id = ?", reg["class_id"]) if reg["class_id"] else None
    if cls:
        lines.append(f"  Class: {cls['name']}")
    if reg["car"]:
        lines.append(f"  Car: {reg['car']}")
    return "\n".join(lines)


def _unsigned_text(e, s, reg):
    import waivers
    left = [x for x in waivers.needed(reg, s) if not x["signature"]]
    if not left:
        return ""
    names = ", ".join(x["person"]["name"] if x["person"] else f"{x['child']['name']} (by a parent or guardian)" for x in left)
    return (f"Releases still to sign: {names}. Sign here:\n{public_url(url_for('waivers.sign_car', code=reg['code']))}\n"
            "(The other adults are emailed their own links.)\n\n")


def send_confirmation(e, s, reg, changed=False, organizers=True):
    people = people_of(reg["id"])
    driver = next(p for p in people if p["role"] == "driver")
    link = public_url(url_for("reg.mine", code=reg["code"]))
    word = "RSVP" if reg["kind"] == "rsvp" else "registration"
    date = e["event_date"] or "date to be announced"
    body = (f"Hi {driver['name'].split()[0]},\n\n"
            + (f"Your {word} for {e['title']} ({date}) has been changed." if changed else
               f"You're {'on the list' if reg['kind'] == 'rsvp' else 'registered'} for {e['title']} ({date}).")
            + f"\n\nCar {reg['car_no']}\n{_summary_text(e, reg, people)}\n\n"
            + (f"Entry: {s['entry']}\n\n" if s["entry"] else "")
            + (s["confirm_note"] + "\n\n" if s["confirm_note"] else "")
            + _unsigned_text(e, s, reg)
            + f"To see, change or cancel your {word}, keep this link:\n{link}\n\nCarRallys")
    auth.send_mail(driver["email"], f"{e['title']}: {'changed' if changed else 'you are ' + ('on the list' if reg['kind'] == 'rsvp' else 'registered')}",
                   body, link=link)
    if s["notify_organizers"] and not changed and organizers:
        for to in _organizer_emails(e):
            auth.send_mail(to, f"{e['title']}: car {reg['car_no']} {'RSVPed' if reg['kind'] == 'rsvp' else 'registered'}",
                           f"{driver['name']} {'RSVPed' if reg['kind'] == 'rsvp' else 'registered'} for {e['title']}.\n\n"
                           f"{_summary_text(e, reg, people)}\n\n{cars_taken(e['id'])} cars so far.\n"
                           + public_url(url_for("reg.registrations", eid=e["id"])) + "\n\nCarRallys")


@bp.route("/e/<slug>/register", methods=["GET", "POST"])
def register(slug):
    e, s = _by_slug(slug)
    mode = mode_for(e)
    st = state(e, s)
    if st != "open":
        flash({"soon": "Registration isn't open yet.", "full": "Sorry: every car is taken.",
               "closed": "Registration has closed.", "over": "The event is over."}.get(st, "Registration isn't open."))
        return redirect(url_for("reg.public", slug=slug))
    form, problem = request.form, None
    if request.method == "POST":
        values, people, problem = _form_values(form, e, s, mode)
        if not problem:
            dup = db.one("SELECT r.* FROM registrations r JOIN registrants p ON p.registration_id = r.id "
                         "WHERE r.event_id = ? AND r.status = 'registered' AND p.role = 'driver' "
                         "AND LOWER(p.email) = LOWER(?)", e["id"], people[0]["email"])
            if dup:
                send_confirmation(e, s, dup)
                flash(f"{people[0]['email']} is already registered for this event, so we've emailed its link again: "
                      "use it to make changes.")
                return redirect(url_for("reg.public", slug=slug))
            reg = _register(e, s, mode, values, people)
            send_confirmation(e, s, reg)
            import waivers
            waivers.email_others(e, s, reg)
            if waivers.needed(reg, s):
                return redirect(url_for("waivers.sign_car", code=reg["code"], new=1))
            return redirect(url_for("reg.mine", code=reg["code"], new=1))
    elif g.user:                       # signed in: start with their own details
        form = {"driver_name": g.user["name"], "driver_email": g.user["email"], "name": g.user["name"],
                "email": g.user["email"]}
    return render_template("reg_form.html", e=e, s=s, mode=mode, form=form, problem=problem,
                           classes=offered_classes(e, s), reg=None, adults=_form_rows(form, "adult"),
                           children=_form_rows(form, "child")), 400 if problem else 200


def _form_rows(form, role):
    """The adult or child rows to show again after a problem (or from a registration being changed)."""
    if not form or not hasattr(form, "getlist"):
        return form.get(role + "s", []) if isinstance(form, dict) else []
    if role == "adult":
        ph = form.getlist("adult_phone") + [""] * 20
        return [{"name": n, "email": em, "phone": ph[i]} for i, (n, em) in
                enumerate(zip(form.getlist("adult_name"), form.getlist("adult_email"))) if n or em]
    ages = form.getlist("child_age") + [""] * 20
    return [{"name": n, "age": ages[i]} for i, n in enumerate(form.getlist("child_name")) if n or ages[i]]


@bp.route("/e/<slug>/find", methods=["GET", "POST"])
def find(slug):
    e, s = _by_slug(slug)
    if request.method == "POST":
        import throttle
        email = (request.form.get("email") or "").strip()
        if EMAIL_RE.match(email) and _allow(f"regfind:{throttle.client_ip()}", 10, 3600):
            regs = db.all("SELECT DISTINCT r.* FROM registrations r JOIN registrants p ON p.registration_id = r.id "
                          "WHERE r.event_id = ? AND r.status = 'registered' AND LOWER(p.email) = LOWER(?) "
                          "AND p.role IN ('driver', 'adult')", e["id"], email)
            for reg in regs:
                link = public_url(url_for("reg.mine", code=reg["code"]))
                auth.send_mail(email, f"{e['title']}: your registration link",
                               f"Here is the link to your registration for {e['title']} (car {reg['car_no']}):\n"
                               f"{link}\n\nCarRallys", link=link)
        flash("If that address is registered for this event, its link is on its way. Check your email.")
        return redirect(url_for("reg.public", slug=slug))
    return render_template("reg_find.html", e=e, s=s)


# ---------------------------------------------------------------- the team: My registration

_RECENT = {}


def _allow(key, most, seconds):
    """At most `most` times in `seconds` per key, in this process (enough to stop a script mailing people)."""
    import time
    now = time.time()
    hits = [t for t in _RECENT.get(key, []) if now - t < seconds]
    if len(hits) >= most:
        _RECENT[key] = hits
        return False
    _RECENT[key] = hits + [now]
    return True


def _by_code(code):
    reg = db.one("SELECT * FROM registrations WHERE code = ?", code)
    if reg is None:
        abort(404)
    e = _event(reg["event_id"])
    s = settings(e["id"])
    if s is None:
        abort(404)
    return e, s, reg


@bp.route("/r/<code>")
def mine(code):
    e, s, reg = _by_code(code)
    import sheet
    people = people_of(reg["id"])
    cls = db.one("SELECT name FROM club_classes WHERE id = ?", reg["class_id"]) if reg["class_id"] else None
    import waivers
    return render_template("reg_mine.html", e=e, s=s, reg=reg, people=people, cls=cls, new=request.args.get("new"),
                           releases=waivers.needed(reg, s),
                           can_change=can_change(e, s, reg), pretty_date=sheet.pretty_date(e["event_date"] or ""),
                           until=pretty_when(s["change_until"] or s["closes_at"]),
                           driver=next((p for p in people if p["role"] == "driver"), None))


@bp.route("/r/<code>/change", methods=["GET", "POST"])
def change(code):
    e, s, reg = _by_code(code)
    if not can_change(e, s, reg):
        flash("Changes are closed: ask the organizers.")
        return redirect(url_for("reg.mine", code=code))
    return _edit(e, s, reg, organizer=False)


def _edit(e, s, reg, organizer):
    """Change a registration: the team itself (until the deadline) or an organizer (any time)."""
    mode = reg["kind"]
    problem = None
    people = people_of(reg["id"])
    back = url_for("reg.car", eid=e["id"], rid=reg["id"]) if organizer else url_for("reg.mine", code=reg["code"])
    if request.method == "POST":
        values, new_people, problem = _form_values(request.form, e, s, mode)
        if not problem:
            stamp = db.now()
            db.update("registrations", "id = ?", [reg["id"]], updated_at=stamp, **values)
            _save_people(reg["id"], new_people)
            if reg["team_id"]:
                db.update("teams", "id = ?", [reg["team_id"]], updated_at=stamp, **_team_fields(new_people, values))
            reg = db.one("SELECT * FROM registrations WHERE id = ?", reg["id"])
            send_confirmation(e, s, reg, changed=True)
            import waivers
            waivers.email_others(e, s, reg)
            flash("Saved, and the driver is emailed the details." if organizer else
                  "Your changes are saved. We've emailed you the details.")
            return redirect(back)
        form = request.form
    else:
        d = next(p for p in people if p["role"] == "driver")
        form = {"driver_name": d["name"], "driver_email": d["email"], "driver_phone": d["phone"], "name": d["name"],
                "email": d["email"], "people": reg["people"], "note": reg["note"], "class_id": reg["class_id"],
                "car": reg["car"], "emergency": reg["emergency"],
                "minors": "yes" if any(p["role"] == "child" for p in people) else "no",
                "adults": [dict(p) for p in people if p["role"] == "adult"],
                "childs": [dict(p) for p in people if p["role"] == "child"]}
    return render_template("reg_form.html", e=e, s=s, mode=mode, form=form, problem=problem, reg=reg, back=back,
                           organizer=organizer, classes=offered_classes(e, s), adults=_form_rows(form, "adult"),
                           children=_form_rows(form, "child")), 400 if problem else 200


@bp.route("/r/<code>/remind/<int:pid>", methods=["POST"])
def remind(code, pid):
    """Send an adult in the car their signing link again."""
    e, s, reg = _by_code(code)
    import waivers
    item = next((x for x in waivers.needed(reg, s) if x["kind"] == "adult" and x["person"]["id"] == pid
                 and not x["signature"]), None)
    if item and item["person"]["email"] and _allow(f"remind:{pid}", 3, 3600):
        waivers.send_link(e, item, item["person"])
        flash(f"Sent {item['person']['name']} the link again.")
    return redirect(url_for("reg.mine", code=code))


@bp.route("/r/<code>/cancel", methods=["POST"])
def cancel(code):
    e, s, reg = _by_code(code)
    if not can_change(e, s, reg):
        flash("It's too late to cancel here: ask the organizers.")
        return redirect(url_for("reg.mine", code=code))
    _cancel(e, reg)
    people = people_of(reg["id"])
    driver = next(p for p in people if p["role"] == "driver")
    auth.send_mail(driver["email"], f"{e['title']}: cancelled",
                   f"Your registration for {e['title']} (car {reg['car_no']}) is cancelled.\n\nCarRallys")
    if s["notify_organizers"]:
        for to in _organizer_emails(e):
            auth.send_mail(to, f"{e['title']}: car {reg['car_no']} cancelled",
                           f"{driver['name']} cancelled car {reg['car_no']}.\n\nCarRallys")
    flash("Your registration is cancelled.")
    return redirect(url_for("reg.mine", code=code))
