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
import json
import re
import secrets
from datetime import datetime, timedelta

from flask import (Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, session,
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
STATUS_WORDS = {"registered": "Registered", "waitlist": "Waitlist", "offered": "Offered a spot",
                "cancelled": "Cancelled", "lapsed": "Offer lapsed", "held": "Paying now", "unpaid": "Not paid in time"}
LIVE = ("registered", "waitlist", "offered", "held")  # still in: counted for meals, codes and duplicates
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
    status TEXT NOT NULL DEFAULT 'registered',-- registered | waitlist | offered | held | cancelled | lapsed | unpaid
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
    if "checkin_time" not in {r[1] for r in con.execute("PRAGMA table_info(events)")}:
        # when check-in opens on the day, 'HH:MM' (blank: not said); shown on the public page and in emails
        con.execute("ALTER TABLE events ADD COLUMN checkin_time TEXT NOT NULL DEFAULT ''")
    if "photo" not in {r[1] for r in con.execute("PRAGMA table_info(event_registration)")}:
        # the public page's photo (routephoto.py's files); none: the course's photo when the course is public
        con.execute("ALTER TABLE event_registration ADD COLUMN photo TEXT")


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
    """Cars registered, spots offered to the waitlist, and cars held while their driver pays."""
    return db.one("SELECT COUNT(*) AS n FROM registrations WHERE event_id = ? AND status IN ('registered', 'offered', 'held')",
                  eid)["n"]


def waitlist(eid):
    return db.all("SELECT * FROM registrations WHERE event_id = ? AND status = 'waitlist' ORDER BY created_at, id", eid)


def can_join(e, s, st=None):
    """Can someone use the form now: registration open, or full with a waitlist."""
    st = st or state(e, s)
    return st == "open" or (st == "full" and s["when_full"] == "waitlist")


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
    if s["car_limit"]:
        import payments
        payments.expire_holds()            # a car held too long for payment frees its spot
        if cars_taken(e["id"]) >= s["car_limit"]:
            return "full"
    return "open"


def page_visible(e, s=None):
    """Is the public page up? Registration on, the event open or later, and before it opens only with
    show_before."""
    s = s if s is not None else settings(e["id"])
    st = state(e, s)
    return st != "off" and (st != "soon" or bool(s["show_before"]))


def hidden_reason(e, s=None):
    """For organizers: why visitors can't see the public page, or why it isn't in the Events list; None when
    it's up and listed. Returns (words, fix) where fix is 'open' when opening the event would put it up."""
    s = s if s is not None else settings(e["id"])
    st = stages.status(e)
    if s is None or not s["enabled"]:
        return ("Visitors can't see the public page: Take registrations isn't ticked.", None)
    if not mode_for(e):
        return ("Visitors can't see the public page: only a club's events (on the club plan) and Premium "
                "members' own events have one.", None)
    if st == "draft":
        return ("Visitors can't see the public page yet: the event is still a draft. Open it to put the page up; "
                "registration then follows its own dates.", "open")
    if st == "cancelled":
        return ("Visitors can't see the public page: the event is cancelled.", None)
    if state(e, s) == "soon" and not s["show_before"]:
        return ("Visitors can't see the public page until registration opens, " + pretty_when(s["opens_at"])
                + " (Show the public page before it opens isn't ticked).", None)
    if e["event_date"] and e["event_date"] < local_now()[:10]:
        return ("The public page is up, but it isn't in the Events list: the event's date has passed.", None)
    return None


def can_change(e, s, reg):
    """May a team still change or cancel its own registration?"""
    if reg["status"] not in LIVE or stages.status(e) != "open":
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
        money, parsed = {}, {}
        if problem is None and mode == "full":
            import regextras
            for k in ("entry", "extra", "child", "early", "late", "member_off"):
                v = regextras.cents(f.get(f"price_{k}"))
                if v is False:
                    problem = f"\"{f.get(f'price_{k}')}\" isn't an amount like 45 or 45.50."
                    break
                money[k] = v
            early_until = _clean_when(f.get("early_date"), "", "00:00")
            late_after = _clean_when(f.get("late_date"), "", "00:00")
            incl = (f.get("included_people") or "2").strip()
            if problem is None and (early_until is False or late_after is False):
                problem = "Give the early-bird and late dates as YYYY-MM-DD."
            elif problem is None and not (incl.isdigit() and int(incl) <= 12):
                problem = "People included is a number."
            elif problem is None and money["early"] is not None and not early_until:
                problem = "Give the early-bird price's last day."
            elif problem is None and money["late"] is not None and not late_after:
                problem = "Give the day the late price starts."
            for key, parse in (("meals", regextras.parse_meals), ("codes", regextras.parse_codes),
                               ("questions", regextras.parse_questions)):
                if problem is None:
                    parsed[key], problem = parse(f.get(key))
            if problem is None:
                money.update(early_until=early_until, late_after=late_after, included=int(incl))
        hours = (f.get("offer_hours") or "48").strip()
        if problem is None and not (hours.isdigit() and 1 <= int(hours) <= 336):
            problem = "Hours to take an offered spot: 1 to 336."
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
                remind_week=1 if f.get("remind_week") else 0, remind_day=1 if f.get("remind_day") else 0,
                when_full="closed" if f.get("when_full") == "closed" else "waitlist", offer_hours=int(hours),
                pay_online=1 if f.get("pay") == "online" and mode == "full" else 0)
            if mode == "full":
                values.update(entry_cents=money["entry"], extra_cents=money["extra"] or 0, child_cents=money["child"] or 0,
                              early_cents=money["early"], early_until=money["early_until"], late_cents=money["late"],
                              late_after=money["late_after"], member_off_cents=money["member_off"] or 0,
                              included_people=money["included"])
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
            if mode == "full":
                regextras.save_meals(eid, parsed["meals"])
                regextras.save_codes(eid, parsed["codes"])
                regextras.save_questions(eid, parsed["questions"])
            s = settings(eid)
            promote(e)                         # a higher car limit offers spots to the waitlist
            flash("Registration saved." + ("" if s["enabled"] else " It's turned off: tick Take registrations to open it."))
            return redirect(url_for("reg.setup", eid=eid))
    return render_template("reg_setup.html", e=e, s=s, mode=mode, problem=problem, form=request.form if problem else None,
                           classes=db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", e["club_id"]),
                           chosen={int(x) for x in (s["classes"] or "").split(",") if x.strip().isdigit()} if s else set(),
                           st=state(e, s) if s else "off", STATES=STATES, n=cars_taken(eid),
                           url=public_url(url_for("reg.public", slug=s["slug"])) if s else None,
                           event_status=stages.status(e), waiver_list=_waiver_list(e) if mode == "full" else [],
                           club=db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"]), **_setup_texts(e, mode),
                           is_club_admin=perms.is_club_admin(g.user, e["club_id"]), pay=_pay_setup(e),
                           photo=event_photo(s, _route_of(e)), photo_note=session.pop("photo_note", None),
                           hidden=hidden_reason(e, s) if s else None)


def _pay_setup(e):
    """For the settings page: can this club take money online, and why not."""
    import payments
    club = payments.club_of_event(e)
    return {"site": payments.enabled(), "ready": payments.club_ready(club), "account": bool(club["stripe_account_id"]),
            "needs": club["stripe_needs"], "pct": payments.fee_percent(),
            "url": url_for("payments.club_page", slug=club["slug"])}


def _setup_texts(e, mode):
    if mode != "full":
        return {"meals_text": "", "codes_text": "", "questions_text": "", "money_field": str}
    import regextras
    return {"meals_text": regextras.meals_text(e["id"]), "codes_text": regextras.codes_text(e["id"]),
            "questions_text": regextras.questions_text(e["id"]), "money_field": regextras.money_field,
            "code_uses": {c["code"]: regextras.uses_of(c["id"]) for c in regextras.codes(e["id"])}}


def _waiver_list(e):
    import waivers
    return waivers.club_waivers(e["club_id"])


def setup_summary(e):
    """For the event page: the registration card's line (None when the event can't take registrations)."""
    mode = mode_for(e)
    if not mode:
        return None
    s = settings(e["id"])
    import checkin
    return {"mode": mode, "label": MODES[mode], "set": s is not None, "state": state(e, s) if s else "off",
            "checkin": checkin.summary(e["id"]) if s and stages.status(e) in ("open", "active") else None,
            "state_label": STATES[state(e, s)] if s else "Not set up", "n": cars_taken(e["id"]),
            "limit": s["car_limit"] if s else None, "slug": s["slug"] if s else None}


# ---------------------------------------------------------------- organizers: the list

def people_of(reg_id):
    return db.all("SELECT * FROM registrants WHERE registration_id = ? ORDER BY position, id", reg_id)


TABS = {"registered": ("registered",), "waitlist": ("waitlist", "offered", "held"), "cancelled": ("cancelled", "lapsed", "unpaid"),
        "all": ("registered", "waitlist", "offered", "held", "cancelled", "lapsed", "unpaid")}


def rows_for(e, status="registered"):
    want = TABS.get(status, ("registered",))
    regs = db.all("SELECT r.*, c.name AS class_name FROM registrations r LEFT JOIN club_classes c ON c.id = r.class_id "
                  f"WHERE r.event_id = ? AND r.status IN ({','.join('?' * len(want))}) ORDER BY r.status, r.car_no, r.created_at, r.id",
                  e["id"], *want)
    out = []
    import regextras
    import waivers
    s = settings(e["id"])
    for r in regs:
        ppl = people_of(r["id"])
        driver = next((p for p in ppl if p["role"] == "driver"), None)
        signed, total = waivers.counts(r, s) if s else (0, 0)
        orders = regextras.orders_of(r["id"])
        out.append({"r": r, "driver": driver, "adults": [p for p in ppl if p["role"] == "adult"], "signed": signed, "total": total,
                    "meals": ", ".join(o["name"] for o in orders), "answers": regextras.answers_of(r, e["id"]),
                    "children": [p for p in ppl if p["role"] == "child"],
                    "count": r["people"] if r["kind"] == "rsvp" else len(ppl)})
    return out


SORTS = {"car": lambda x: (x["r"]["car_no"] or 10 ** 6, x["r"]["id"]),
         "driver": lambda x: (x["driver"]["name"].lower() if x["driver"] else "", x["r"]["id"]),
         "class": lambda x: ((x["r"]["class_name"] or "~").lower(), x["r"]["car_no"] or 0),
         "releases": lambda x: (x["signed"] - x["total"], x["r"]["car_no"] or 0),
         "people": lambda x: (x["count"], x["r"]["car_no"] or 0),
         "registered": lambda x: (x["r"]["created_at"], x["r"]["id"]),
         "due": lambda x: (x["r"]["amount_cents"], x["r"]["car_no"] or 0)}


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
    status = a.get("status") if a.get("status") in TABS else "registered"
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
              "cancelled": db.one("SELECT COUNT(*) AS n FROM registrations WHERE event_id = ? AND status IN ('cancelled', 'lapsed')", eid)["n"],
              "waiting": db.one("SELECT COUNT(*) AS n FROM registrations WHERE event_id = ? AND status IN ('waitlist', 'offered')", eid)["n"],
              "due": sum(max(x["r"]["amount_cents"] - x["r"]["paid_cents"], 0) for x in every),
              "in": sum(1 for x in every if x["r"]["checked_in_at"])}
    mode = mode_for(e)
    import regextras
    keep = {k: v for k, v in a.items() if k in ("status", "q", "missing", "minors", "cls") and v}

    def sort_url(key):
        return url_for("reg.registrations", eid=eid, sort=key, desc=1 if sort == key and not a.get("desc") else None, **keep)
    return render_template("reg_list.html", e=e, s=s, rows=rows, status=status, totals=totals, mode=mode,
                           st=state(e, s), STATES=STATES, can_edit=perms.can_edit_event(e, g.user), args=a, keep=keep,
                           sort=sort, desc=bool(a.get("desc")), sort_url=sort_url,
                           classes=offered_classes(e, s) if mode == "full" else [],
                           filtered=any(a.get(k) for k in ("q", "missing", "minors", "cls")),
                           money=regextras.money, meal_totals=regextras.meal_totals(eid) if mode == "full" else [],
                           STATUS_WORDS=STATUS_WORDS, priced=s["entry_cents"] is not None or bool(regextras.meals(eid)),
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
    qs = []
    for x in rows:
        for label, _ in x["answers"]:
            if label not in qs:
                qs.append(label)
    w.writerow(["Car", "Status", "Driver", "Email", "Phone", "Other adults", "Their emails", "Children",
                "People", "Class", "Car (make, model, colour)", "Emergency contact", "Note", "Meals", "Due", "Registered"] + qs)
    for x in rows:
        r, d = x["r"], x["driver"]
        w.writerow([r["car_no"] or "", r["status"], d["name"] if d else "", d["email"] if d else "",
                    d["phone"] if d else "", "; ".join(a["name"] for a in x["adults"]),
                    "; ".join(a["email"] for a in x["adults"]),
                    "; ".join(f"{c['name']} ({c['age']})" for c in x["children"]), x["count"],
                    r["class_name"] or "", r["car"], r["emergency"], r["note"], x["meals"],
                    f"{r['amount_cents'] / 100:.2f}" if r["amount_cents"] else "", r["created_at"][:10]]
                   + [dict(x["answers"]).get(q, "") for q in qs])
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
    import regextras
    return render_template("reg_car.html", e=e, s=s, reg=reg, people=people, cls=cls, items=waivers.needed(reg, s),
                           orders=regextras.orders_of(rid), answers=regextras.answers_of(reg, eid), money=regextras.money,
                           lines=_lines_of(e, s, reg)[0], STATUS_WORDS=STATUS_WORDS, offered_until=_pretty_utc(reg["offered_until"]),
                           mode=mode_for(e), can_edit=perms.can_edit_event(e, g.user), **_money_of(e, s, reg),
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


@bp.route("/events/<int:eid>/registrations/<int:rid>/seat", methods=["POST"])
@auth.login_required
def seat(eid, rid):
    """Organizers: register a waitlisted (or offered) car now, past the car limit if need be, or offer it
    the next spot."""
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    reg = _reg_of(eid, rid)
    s = settings(eid)
    if reg["status"] not in ("waitlist", "offered", "lapsed"):
        abort(400)
    if request.form.get("how") == "offer":
        offer(e, s, reg)
        flash("Offered the spot: the driver is emailed.")
    else:
        reg = _seat(e, rid)
        send_confirmation(e, s, reg, organizers=False)
        import waivers
        waivers.email_others(e, s, reg)
        flash(f"Registered as car {reg['car_no']}: the driver is emailed.")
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
    if reg["status"] in LIVE:
        ours = bool(request.form.get("carrallys")) and bool(g.user["is_site_admin"])
        refunded, trouble = cancel_and_refund(e, reg, "Cancelled by the organizers", by_user=g.user["id"],
                                              carrallys_pays=ours)
        import payments
        import regextras
        flash((f"Car {reg['car_no']} cancelled. Its team is gone from the event." if reg["car_no"] else
               "Taken off the waitlist.") + (f" Refunded {regextras.money(refunded)}." if refunded else "")
              + (f" The refund didn't go through: {trouble} Try again from the car's page." if trouble else ""))
        if refunded:
            d = next((p for p in people_of(reg["id"]) if p["role"] == "driver"), None)
            if d:
                auth.send_mail(d["email"], f"{e['title']}: cancelled",
                               f"The organizers have cancelled your registration for {e['title']}. "
                               + payments.refund_text(refunded) + "\n\nCarRallys")
        if trouble:
            return redirect(url_for("reg.car", eid=eid, rid=rid) + "#money")
    return redirect(url_for("reg.registrations", eid=eid))


# ---------------------------------------------------------------- anyone: the public page and the form

@bp.route("/events")
def upcoming():
    """Every upcoming event with a public registration page, soonest first; q searches the title, the club
    and the start, kind narrows to one route type."""
    import kinds as route_kinds
    q, kind = (request.args.get("q") or "").strip(), request.args.get("kind") or ""
    found = public_events(q=q, kind=kind)
    return render_template("reg_events.html", found=found, q=q, kind=kind, nav="events",
                           kinds=[(k.key, k.label) for k in route_kinds.KINDS.values()], when=pretty_when)


def public_events(club_id=None, q="", kind="", limit=200):
    """Upcoming events whose public page is up: [{e, s, st, route, club, host, photo, left, date}]."""
    import events
    import sheet
    today = local_now()[:10]
    rows = db.all("SELECT e.* FROM events e JOIN event_registration s ON s.event_id = e.id "
                  "WHERE s.enabled = 1 AND e.status NOT IN ('draft', 'cancelled') "
                  "AND (e.event_date IS NULL OR e.event_date = '' OR e.event_date >= ?)"
                  + (" AND e.club_id = ?" if club_id else "")
                  + " ORDER BY (e.event_date IS NULL OR e.event_date = ''), e.event_date, e.title",
                  *([today, club_id] if club_id else [today]))
    words = q.lower().split()
    out = []
    for e in rows:
        s = settings(e["id"])
        if not page_visible(e, s):
            continue
        route = events.route_for_version(e["route_version_id"])
        if kind and route["kind"] != kind:
            continue
        club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
        host = _host_name(club)
        hay = " ".join([e["title"], e["subtitle"] or "", host or club["name"], route["start_address"] or ""]).lower()
        if words and not all(w in hay for w in words):
            continue
        st = state(e, s)
        out.append({"e": e, "s": s, "st": st, "route": route, "club": None if host else club, "host": host,
                    "photo": event_photo(s, route, small=True), "date": sheet.pretty_date(e["event_date"] or ""),
                    "left": (s["car_limit"] - cars_taken(e["id"])) if s["car_limit"] and st == "open" else None,
                    "mode": mode_for(e), "badge": timing_badge(e, route)})
        if len(out) >= limit:
            break
    return out


@bp.route("/events/<int:eid>/registration/photo", methods=["POST"])
@auth.login_required
def photo(eid):
    """The public page's own photo: upload (with the rights box ticked) or remove (action=remove)."""
    import routephoto
    e = _event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    s = settings(eid)
    if s is None:
        flash("Save the registration settings first.")
        return redirect(url_for("reg.setup", eid=eid))
    old = s["photo"]
    if request.form.get("action") == "remove":
        db.update("event_registration", "event_id = ?", [eid], photo=None)
        routephoto.forget(old)
        return _photo_done(eid, "Photo removed." + (" The page shows the course's photo."
                                                    if event_photo(settings(eid), _route_of(e)) else ""), True)
    f = request.files.get("photo")
    if f is None or not f.filename:
        return _photo_done(eid, "Choose a photo first.", False)
    elif request.form.get("rights") != "1":
        return _photo_done(eid, "Tick the box to confirm you took the photo or have permission to use it, then "
                                "choose the photo again.", False)
    else:
        data = f.read(routephoto.MAX_BYTES + 1)
        if len(data) > routephoto.MAX_BYTES:
            return _photo_done(eid, "That photo is over 12 MB. Use a smaller copy.", False)
        else:
            try:
                name = routephoto.save(data)
            except ValueError as err:
                return _photo_done(eid, str(err), False)
            else:
                db.update("event_registration", "event_id = ?", [eid], photo=name)
                if old != name:
                    routephoto.forget(old)
                return _photo_done(eid, "Photo saved.", True)
    return _photo_done(eid, "Choose a photo first.", False)


def _photo_done(eid, words, ok):
    """Back to the settings, with what happened shown beside the photo (not at the top of a long page)."""
    session["photo_note"] = [words, ok]
    return redirect(url_for("reg.setup", eid=eid) + "#photo")


def _route_of(e):
    import events
    return events.route_for_version(e["route_version_id"])


@bp.route("/e/<slug>/contact", methods=["GET", "POST"])
def contact(slug):
    """Write to the organizers without seeing their addresses: the message goes to them with Reply-To the
    sender."""
    e, s = _by_slug(slug)
    to = _organizer_emails(e)
    sent, problem = False, None
    f = request.form
    if request.method == "POST":
        name, email, text = (f.get("name") or "").strip()[:80], (f.get("email") or "").strip()[:120], (f.get("message") or "").strip()
        if not name or not EMAIL_RE.match(email) or len(text) < 5:
            problem = "Give your name, your email address and a message."
        elif len(text) > 4000:
            problem = "That message is too long: keep it under 4,000 characters."
        elif f.get("website"):                 # a field people don't see: a script filled it in
            sent = True
        elif not _allow(("contact", request.remote_addr), 5, 3600) or not _allow(("contact", e["id"]), 40, 3600):
            problem = "Too many messages from here just now. Try again later."
        elif not to:
            problem = "This event has no organizers to write to yet."
        else:
            for addr in to:
                auth.send_mail(addr, f"{e['title']}: a question from {name}",
                               f"{name} ({email}) wrote from the event's public page:\n\n{text}\n\n"
                               "Reply to this email to answer them.\n\nCarRallys", reply_to=email)
            sent = True
    return render_template("reg_contact.html", e=e, s=s, sent=sent, problem=problem, form=f if problem else None,
                           names=organizer_names(e))


@bp.route("/e/<slug>")
def public(slug):
    e, s = _by_slug(slug)
    import events
    import sheet
    route = events.route_for_version(e["route_version_id"])
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    import kinds as route_kinds
    return render_template("reg_public.html", e=e, s=s, st=state(e, s), STATES=STATES, mode=mode_for(e),
                           photo=event_photo(s, route), about=about_html(s["about"] or e["announcement"] or ""),
                           organizers=organizer_names(e), host=_host_name(club), drive=_drive_words(route),
                           hidden=hidden_reason(e, s) if perms.can_edit_event(e, g.user) else None,
                           checkin=clock12(e["checkin_time"]), first_out=first_car_out(e, route),
                           badge=timing_badge(e, route),
                           n=cars_taken(e["id"]), route=route, club=None if club["personal_user_id"] else club,
                           kind_label=route_kinds.label(route["kind"]), pretty_date=sheet.pretty_date(e["event_date"] or ""),
                           logo=events.event_logo(e, club), classes=offered_classes(e, s), when=pretty_when,
                           organizer=perms.can_edit_event(e, g.user), prices=_price_list(e, s),
                           can_join=can_join(e, s), waiting=len(waitlist(e["id"])))


def clock12(t):
    """'08:00' or '08:00:00' as '8:00 am' ('' for blank or unreadable)."""
    m = re.match(r"^(\d{1,2}):(\d{2})", t or "")
    if not m:
        return ""
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{(h % 12) or 12}:{mi:02d} {'am' if h < 12 else 'pm'}"


def first_car_out(e, route):
    """A TSD rally's first car leaves a minute after car zero."""
    if route is None or route["kind"] != "tsd" or not e["start_time"]:
        return ""
    m = re.match(r"^(\d{1,2}):(\d{2})", e["start_time"])
    if not m:
        return ""
    mins = int(m.group(1)) * 60 + int(m.group(2)) + 1
    return clock12(f"{mins // 60 % 24:02d}:{mins % 60:02d}")


def times_text(e, route=None):
    """'check-in 8:00 am, first car out 9:01 am' ('' when neither is known)."""
    parts = [f"check-in {clock12(e['checkin_time'])}"] if e["checkin_time"] else []
    out = first_car_out(e, route)
    if out:
        parts.append(f"first car out {out}")
    return ", ".join(parts)


def when_text(e, route=None):
    """'Sun, Mar 14, 2027; check-in 8:00 am, first car out 9:01 am' for emails."""
    import sheet
    day = sheet.pretty_date(e["event_date"]) if e["event_date"] else "date to be announced"
    times = times_text(e, route)
    return f"{day}; {times}" if times else day


def timing_badge(e, route):
    """How the event runs, for the public page and the Events list: None for a paper event."""
    import live
    import tsd_live
    if route is None or live.is_paper(e):
        return None
    if route["kind"] == "tsd":
        return "Timed by CarRallys on your phone" if tsd_live.timing(e) == "app" else "Timed with Richta"
    if live.event_is_live(e, route["kind"]):
        return "Runs on your phone"
    return None


def event_photo(s, route, small=False):
    """The public page's photo: the event's own, or else its course's when the course is public."""
    import routephoto
    if s is not None and s["photo"]:
        return url_for("routephoto.get", file=f"{s['photo']}{'-sm' if small else ''}.jpg")
    if route is not None and route["photo"] and route["visibility"] == "public":
        return routephoto.url(route, small=small)
    return None


def about_html(text):
    """The About words as HTML: the sheets' markup (paragraphs, '- ' lists, **bold**, *italic*) plus
    '## ' (or '# ') at the start of a line for a heading."""
    from markupsafe import Markup, escape
    from app import formatted, rich
    out, chunk = [], []
    for line in (text or "").splitlines():
        m = re.match(r"^\s*#{1,3}\s+(.+)$", line)
        if m:
            if chunk:
                out.append(formatted("\n".join(chunk)))
                chunk = []
            out.append(Markup("<h3>") + rich(m.group(1).strip()) + Markup("</h3>"))
        else:
            chunk.append(line)
    if chunk:
        out.append(formatted("\n".join(chunk)))
    return Markup("").join(out)


def organizer_names(e):
    """The event's organizers' names, for the public page (never their email addresses)."""
    return [r["name"] for r in db.all("SELECT u.name FROM event_organizers o JOIN users u ON u.id = o.user_id "
                                      "WHERE o.event_id = ? AND o.role = 'organizer' ORDER BY u.name", e["id"])]


def _host_name(club):
    """Who runs a Premium member's own event (its club is personal): the member's name."""
    if club is None or not club["personal_user_id"]:
        return None
    u = db.one("SELECT name FROM users WHERE id = ?", club["personal_user_id"])
    return u["name"] if u else None


def _drive_words(route):
    secs = route["driving_time_s"] if route is not None and "driving_time_s" in route.keys() else None
    if not secs:
        return None
    mins = int(round(secs / 60 / 15) * 15) or 15
    h, m = divmod(mins, 60)
    if not h:
        return f"About {m} minutes of driving"
    return "About " + (f"{h} hour{'s' if h != 1 else ''}" if not m else f"{h}{'½' if m == 30 else ''}" + (
        f" hours" if m == 30 else f" h {m} min")) + " of driving"


def _price_list(e, s):
    """[(label, amount)] for the public page."""
    if mode_for(e) != "full" or s["entry_cents"] is None:
        out = []
    else:
        import regextras
        m = regextras.money
        now = local_now()
        out = []
        if s["early_cents"] is not None and s["early_until"] and now < s["early_until"]:
            out.append((f"Entry, per car ({s['included_people']} adults)" if s["included_people"] else "Entry, per car", m(s["entry_cents"])))
            out.append((f"Early bird, until {pretty_when(s['early_until']).split(' at ')[0]}", m(s["early_cents"])))
        else:
            entry, label = regextras.entry_for(s, now)
            out.append((f"{label}, per car ({s['included_people']} adults)" if s["included_people"] else f"{label}, per car", m(entry)))
        if s["late_cents"] is not None and s["late_after"] and now < s["late_after"]:
            out.append((f"From {pretty_when(s['late_after']).split(' at ')[0]}", m(s["late_cents"])))
        if s["extra_cents"]:
            out.append(("Each extra adult", m(s["extra_cents"])))
        if s["child_cents"]:
            out.append(("Each child", m(s["child_cents"])))
        if s["member_off_cents"]:
            out.append(("Club members", m(s["member_off_cents"]) + " off"))
    if mode_for(e) == "full":
        import regextras
        for meal in regextras.meals(e["id"]):
            ps = [c["price_cents"] for c in meal["choices"] if c["price_cents"]]
            if ps:
                lo, hi = min(ps), max(ps)
                out.append((meal["name"], regextras.money(lo) + (f"–{regextras.money(hi)}" if hi != lo else "")))
    return out


def _form_values(f, e, s, mode, reg=None):
    """(values, people, problem) from the registration form. values carries _orders (meal choices) and
    _code (a discount code) to be taken out before saving."""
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
        values["emergency"] = (f.get("emergency") or "").strip()[:160]      # optional
    values["note"] = (f.get("note") or "").strip()[:500]
    import regextras
    answers, problem = regextras.parse_answers(f, e["id"])
    if problem:
        return None, None, problem
    orders, problem = regextras.parse_orders(f, e["id"], people, reg["id"] if reg else None)
    if problem:
        return None, None, problem
    code, problem = regextras.find_code(e["id"], f.get("code"), reg["id"] if reg else None)
    if problem:
        return None, None, problem
    if reg is not None and not (f.get("code") or "").strip() and reg["code_id"]:
        code = db.one("SELECT * FROM discount_codes WHERE id = ?", reg["code_id"])      # keeps its code
    values.update(answers=json.dumps(answers), code_id=code["id"] if code else None, _orders=orders, _code=code)
    return values, people, None


def _price(e, s, values, people, reg=None):
    """(lines, total, member) for a full registration (an RSVP is free)."""
    if (reg["kind"] if reg else mode_for(e)) != "full":
        return [], 0, False
    import regextras
    user = g.user if reg is None else (db.one("SELECT * FROM users WHERE id = ?", reg["user_id"]) if reg["user_id"] else None)
    member = regextras.is_member(e, user, people[0]["email"])
    when = reg["priced_at"] if reg is not None and reg["priced_at"] else local_now()
    lines, total = regextras.quote(s, people, values.get("_orders", []), values.get("_code"), member, when)
    return lines, total, member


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
    """Save a registration: registered with its team, or on the waitlist when the cars are all taken
    (checked and saved in one step, so two people can't take the last car). None when it's full and has
    no waitlist."""
    import regextras
    orders, code = values.pop("_orders", []), values.pop("_code", None)
    lines, total, member = _price(e, s, {"_orders": orders, "_code": code}, people)
    import payments
    hold = total > 0 and payments.online_for(e, s)       # paid online: held while the driver pays
    stamp = db.now()
    row = dict(event_id=e["id"], code=new_code(), kind=mode, user_id=g.user["id"] if g.user else None,
               created_at=stamp, updated_at=stamp, amount_cents=total, member=1 if member else 0,
               priced_at=local_now(), **values)
    con = db.get()
    con.execute("BEGIN IMMEDIATE")
    try:
        full = bool(s["car_limit"]) and cars_taken(e["id"]) >= s["car_limit"]
        if full and s["when_full"] != "waitlist":
            con.rollback()
            return None
        row["status"] = "waitlist" if full else "held" if hold else "registered"
        if row["status"] == "held":
            row["held_until"] = payments.held_until()
        cur = con.execute(f"INSERT INTO registrations ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                          list(row.values()))
        rid = cur.lastrowid
        con.commit()
    except Exception:
        con.rollback()
        raise
    _save_people(rid, people)
    regextras.save_orders(rid, orders)
    if row["status"] == "registered":
        _seat(e, rid)
    return db.one("SELECT * FROM registrations WHERE id = ?", rid)


def _seat(e, rid):
    """Give a registration its team and car number: registered."""
    import live
    stamp = db.now()
    reg = db.one("SELECT * FROM registrations WHERE id = ?", rid)
    people = people_of(rid)
    car = _next_car(e["id"])
    tid = db.insert("teams", event_id=e["id"], car_no=car, join_code=live.new_code(), source="registration",
                    created_at=stamp, updated_at=stamp,
                    **_team_fields(people, {"class_id": reg["class_id"]}))
    db.update("registrations", "id = ?", [rid], status="registered", team_id=tid, car_no=car, offered_until=None,
              updated_at=stamp)
    _sync(e)
    return db.one("SELECT * FROM registrations WHERE id = ?", rid)


def _cancel(e, reg):
    stamp = db.now()
    if reg["status"] == "held":
        import payments
        for p in db.all("SELECT * FROM payments WHERE registration_id = ? AND status = 'open'", reg["id"]):
            try:
                payments._call("cancel payment", payments.client().v1.payment_intents.cancel, p["intent_id"])
                db.update("payments", "id = ?", [p["id"]], status="cancelled", updated_at=stamp)
            except payments.PaymentError:
                pass
    db.update("registrations", "id = ?", [reg["id"]], status="cancelled", cancelled_at=stamp, updated_at=stamp,
              team_id=None, offered_until=None)
    if reg["team_id"]:
        db.run("DELETE FROM teams WHERE id = ?", reg["team_id"])
    _sync(e)
    if reg["status"] in ("registered", "offered", "held"):
        promote(e)


def cancel_and_refund(e, reg, reason, by_user=None, carrallys_pays=False):
    """Cancel a car and refund all it paid online. (refunded cents, problem or None)."""
    _cancel(e, reg)
    import payments
    owed = payments.refundable(reg["id"])
    if not owed:
        return 0, None
    try:
        return payments.refund(reg, owed, reason, by_user=by_user, carrallys_pays=carrallys_pays), None
    except payments.PaymentError as err:
        return 0, str(err)


def promote(e):
    """Offer freed spots to the waitlist, oldest first: each is held for offer_hours."""
    s = settings(e["id"])
    if s is None or s["when_full"] != "waitlist" or stages.status(e) != "open":
        return 0
    n = 0
    while True:
        if s["car_limit"] and cars_taken(e["id"]) >= s["car_limit"]:
            return n
        nxt = waitlist(e["id"])
        if not nxt:
            return n
        offer(e, s, nxt[0])
        n += 1


def offer(e, s, reg):
    until = (db.parse_ts(db.now()) + timedelta(hours=s["offer_hours"] or 48)).strftime("%Y-%m-%d %H:%M:%S")
    db.update("registrations", "id = ?", [reg["id"]], status="offered", offered_until=until, updated_at=db.now())
    d = next((p for p in people_of(reg["id"]) if p["role"] == "driver"), None)
    if d:
        link = public_url(url_for("reg.mine", code=reg["code"]))
        auth.send_mail(d["email"], f"{e['title']}: a spot is yours",
                       f"Hi {d['name'].split()[0]},\n\nA car dropped out of {e['title']}, and the spot is yours if you "
                       f"want it. Take it within {s['offer_hours'] or 48} hours:\n{link}\n\nIf you don't, it goes to "
                       "the next car on the waitlist.\n\nCarRallys", link=link)


def expire_offers():
    """Offers not taken in time lapse, and their spots go to the next car (the hourly check)."""
    stamp = db.now()
    rows = db.all("SELECT * FROM registrations WHERE status = 'offered' AND offered_until < ?", stamp)
    for reg in rows:
        db.update("registrations", "id = ?", [reg["id"]], status="lapsed", updated_at=stamp, offered_until=None)
        d = next((p for p in people_of(reg["id"]) if p["role"] == "driver"), None)
        e = db.one("SELECT * FROM events WHERE id = ?", reg["event_id"])
        if d and e:
            auth.send_mail(d["email"], f"{e['title']}: the offered spot has gone",
                           f"The spot offered to you for {e['title']} wasn't taken in time, so it has gone to the next "
                           "car on the waitlist.\n\nCarRallys")
        if e:
            promote(e)
    return len(rows)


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
    date = when_text(e, _route_of(e))
    waiting = reg["status"] == "waitlist"
    place = next((i + 1 for i, r in enumerate(waitlist(e["id"])) if r["id"] == reg["id"]), None) if waiting else None
    lines, total = _lines_of(e, s, reg)
    import regextras
    paid = reg["paid_cents"] or 0
    due = max(total - paid, 0)
    money_text = ("".join(f"  {l}: {regextras.money(v)}\n" for l, v in lines)
                  + (f"  Due if you get a spot: {regextras.money(total)}\n" if waiting else
                     (f"  Paid: {regextras.money(paid)}\n" if paid else "")
                     + (f"  Due at check-in: {regextras.money(due)}\n" if due else ""))
                  + "\n") if lines else ""
    body = (f"Hi {driver['name'].split()[0]},\n\n"
            + (f"Your {word} for {e['title']} ({date}) has been changed." if changed else
               f"You're number {place} on the waitlist for {e['title']} ({date}). If a car drops out, we'll email "
               f"you, and you'll have {s['offer_hours'] or 48} hours to take the spot. Nothing is due until then."
               if waiting else
               f"You're {'on the list' if reg['kind'] == 'rsvp' else 'registered'} for {e['title']} ({date}).")
            + (f"\n\nCar {reg['car_no']}" if reg["car_no"] else "") + f"\n{_summary_text(e, reg, people)}\n\n"
            + money_text
            + (f"{s['entry']}\n\n" if s["entry"] else "")
            + (s["confirm_note"] + "\n\n" if s["confirm_note"] else "")
            + _unsigned_text(e, s, reg)
            + f"To see, change or cancel your {word}, keep this link:\n{link}\n\nCarRallys")
    auth.send_mail(driver["email"], f"{e['title']}: " + ("changed" if changed else "on the waitlist" if waiting else
                                                     "you are " + ("on the list" if reg["kind"] == "rsvp" else "registered")),
                   body, link=link)
    if s["notify_organizers"] and not changed and organizers:
        for to in _organizer_emails(e):
            auth.send_mail(to, f"{e['title']}: " + ("a car joined the waitlist" if waiting else
                                                     f"car {reg['car_no']} {'RSVPed' if reg['kind'] == 'rsvp' else 'registered'}"),
                           f"{driver['name']} {'RSVPed' if reg['kind'] == 'rsvp' else 'registered'} for {e['title']}.\n\n"
                           f"{_summary_text(e, reg, people)}\n\n{cars_taken(e['id'])} cars so far.\n"
                           + public_url(url_for("reg.registrations", eid=e["id"])) + "\n\nCarRallys")


@bp.route("/e/<slug>/register", methods=["GET", "POST"])
def register(slug):
    e, s = _by_slug(slug)
    mode = mode_for(e)
    st = state(e, s)
    if not can_join(e, s, st):
        flash({"soon": "Registration isn't open yet.", "full": "Sorry: every car is taken.",
               "closed": "Registration has closed.", "over": "The event is over."}.get(st, "Registration isn't open."))
        return redirect(url_for("reg.public", slug=slug))
    form, problem = request.form, None
    if request.method == "POST":
        values, people, problem = _form_values(form, e, s, mode)
        if not problem:
            dup = db.one("SELECT r.* FROM registrations r JOIN registrants p ON p.registration_id = r.id "
                         "WHERE r.event_id = ? AND r.status IN ('registered', 'waitlist', 'offered', 'held') "
                         "AND p.role = 'driver' AND LOWER(p.email) = LOWER(?)", e["id"], people[0]["email"])
            if dup and dup["status"] == "held":
                flash("You've already started registering: finish paying here, or cancel it from My registration.")
                return redirect(url_for("payments.pay", code=dup["code"]))
            if dup:
                send_confirmation(e, s, dup)
                flash(f"{people[0]['email']} is already registered for this event, so we've emailed its link again: "
                      "use it to make changes.")
                return redirect(url_for("reg.public", slug=slug))
            reg = _register(e, s, mode, values, people)
            if reg is None:
                flash("Sorry: the last car was just taken.")
                return redirect(url_for("reg.public", slug=slug))
            if reg["status"] == "held":         # the confirmation goes when the payment is through
                return redirect(url_for("payments.pay", code=reg["code"]))
            send_confirmation(e, s, reg)
            if reg["status"] == "waitlist":
                return redirect(url_for("reg.mine", code=reg["code"], new=1))
            import waivers
            waivers.email_others(e, s, reg)
            if waivers.needed(reg, s):
                return redirect(url_for("waivers.sign_car", code=reg["code"], new=1))
            return redirect(url_for("reg.mine", code=reg["code"], new=1))
    elif g.user:                       # signed in: start with their own details
        form = {"driver_name": g.user["name"], "driver_email": g.user["email"], "name": g.user["name"],
                "email": g.user["email"]}
    return render_template("reg_form.html", e=e, s=s, mode=mode, form=form, problem=problem, waitlisting=st == "full",
                           classes=offered_classes(e, s), reg=None, adults=_form_rows(form, "adult"),
                           children=_form_rows(form, "child"), **_form_extras(e, s, mode, None)), 400 if problem else 200


def _form_extras(e, s, mode, reg):
    """Meals, questions and prices for the form."""
    if mode != "full":
        return {"meals": [], "questions": [], "pricing": None, "chosen": {}, "answers": {}, "has_codes": False}
    import regextras
    chosen = {}
    if reg is not None:
        ppl = [p["id"] for p in people_of(reg["id"])]
        for o in regextras.orders_of(reg["id"]):
            if o["registrant_id"] in ppl:
                chosen[(o["meal_id"], ppl.index(o["registrant_id"]))] = o["choice_id"]
    counts = regextras.ordered_counts(e["id"], reg["id"] if reg else None)
    ms = regextras.meals(e["id"])
    for m in ms:
        for c in m["choices"]:
            c["left"] = None if not c["most"] else max(c["most"] - counts.get(c["id"], 0), 0)
            c["label"] = c["name"] + (f", {regextras.money(c['price_cents'])}" if c["price_cents"] else "")
    entry, label = regextras.entry_for(s, reg["priced_at"] if reg is not None and reg["priced_at"] else local_now())
    pricing = None if entry is None else {"entry": entry, "label": label, "included": s["included_people"],
                                          "extra": s["extra_cents"], "child": s["child_cents"],
                                          "member_off": s["member_off_cents"], "money": regextras.money}
    return {"meals": ms, "questions": regextras.questions(e["id"]), "pricing": pricing, "chosen": chosen,
            "answers": json.loads(reg["answers"] or "{}") if reg is not None else {},
            "has_codes": bool(regextras.codes(e["id"]))}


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
    import regextras
    import waivers
    place = None
    if reg["status"] == "waitlist":
        place = next((i + 1 for i, r in enumerate(waitlist(e["id"])) if r["id"] == reg["id"]), None)
    return render_template("reg_mine.html", e=e, s=s, reg=reg, people=people, cls=cls, new=request.args.get("new"),
                           releases=waivers.needed(reg, s), place=place, STATUS_WORDS=STATUS_WORDS,
                           orders=regextras.orders_of(reg["id"]), answers=regextras.answers_of(reg, e["id"]),
                           money=regextras.money, lines=_lines_of(e, s, reg)[0],
                           offered_until=_pretty_utc(reg["offered_until"]),
                           can_change=can_change(e, s, reg), pretty_date=sheet.pretty_date(e["event_date"] or ""),
                           until=pretty_when(s["change_until"] or s["closes_at"]),
                           driver=next((p for p in people if p["role"] == "driver"), None), **_money_of(e, s, reg))


def _money_of(e, s, reg):
    """What a car has paid, owes, and got back, for My registration and the car's page."""
    import payments
    def local_day(stamp):                  # a UTC time as the event's local date, e.g. Dec 24
        if not stamp:
            return ""
        from datetime import datetime
        d = datetime.strptime(local_of(stamp)[:10], "%Y-%m-%d")
        return f"{d:%b} {d.day}"
    pays = [dict(p, day=local_day(p["paid_at"])) for p in payments.payments_of(reg["id"]) if p["status"] == "succeeded"]
    return {"due": payments.due_of(reg), "can_pay": payments.online_for(e, s), "pays": pays,
            "refunds": [dict(r, day=local_day(r["created_at"])) for r in
                        db.all("SELECT * FROM refunds WHERE registration_id = ? AND status = 'done' ORDER BY id", reg["id"])],
            "disputes": [dict(d, day=local_day(d["created_at"])) for d in
                         db.all("SELECT d.* FROM disputes d JOIN payments p ON p.id = d.payment_id "
                                "WHERE p.registration_id = ? ORDER BY d.id", reg["id"])],
            "refundable": payments.refundable(reg["id"]), "held_until": _pretty_utc(reg["held_until"])}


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
        values, new_people, problem = _form_values(request.form, e, s, mode, reg)
        if not problem:
            import regextras
            stamp = db.now()
            lines, total, member = _price(e, s, values, new_people, reg)
            orders = values.pop("_orders", [])
            values.pop("_code", None)
            db.update("registrations", "id = ?", [reg["id"]], updated_at=stamp, amount_cents=total,
                      member=1 if member else 0, **values)
            _save_people(reg["id"], new_people)
            regextras.save_orders(reg["id"], orders)
            if reg["team_id"]:
                db.update("teams", "id = ?", [reg["team_id"]], updated_at=stamp, **_team_fields(new_people, values))
            reg = db.one("SELECT * FROM registrations WHERE id = ?", reg["id"])
            import payments
            extra = ""
            over = min((reg["paid_cents"] or 0) - total, payments.refundable(reg["id"]))
            if over > 0:
                try:
                    n = payments.refund(reg, over, "The change cost less", by_user=g.user["id"] if g.user else None)
                    extra = " " + payments.refund_text(n)
                except payments.PaymentError as err:
                    extra = f" The refund of the difference didn't go through ({err}); the organizers will make it."
                reg = db.one("SELECT * FROM registrations WHERE id = ?", reg["id"])
            elif payments.due_of(reg) > 0 and reg["paid_how"] == "online" and payments.online_for(e, s):
                extra = " The change costs more: pay the difference from your registration page, or at check-in."
            send_confirmation(e, s, reg, changed=True)
            import waivers
            waivers.email_others(e, s, reg)
            flash(("Saved, and the driver is emailed the details." if organizer else
                   "Your changes are saved. We've emailed you the details.") + extra)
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
                           children=_form_rows(form, "child"), waitlisting=False,
                           **_form_extras(e, s, mode, reg)), 400 if problem else 200


def _lines_of(e, s, reg):
    """The price lines of a saved registration."""
    if reg["kind"] != "full":
        return [], 0
    import regextras
    people = people_of(reg["id"])
    orders = [(0, dict(o)) for o in regextras.orders_of(reg["id"])]
    code = db.one("SELECT * FROM discount_codes WHERE id = ?", reg["code_id"]) if reg["code_id"] else None
    return regextras.quote(s, people, orders, code, bool(reg["member"]), reg["priced_at"] or local_now())


def local_of(stamp):
    """A stored UTC time as the event's local 'YYYY-MM-DD HH:MM'."""
    name = current_app.config.get("TIMEZONE") or "America/Los_Angeles"
    try:
        from zoneinfo import ZoneInfo
        local = db.parse_ts(stamp).astimezone(ZoneInfo(name))
    except Exception:                      # noqa: BLE001
        local = db.parse_ts(stamp)
    return local.strftime("%Y-%m-%d %H:%M")


def _pretty_utc(stamp):
    if not stamp:
        return ""
    return pretty_when(local_of(stamp))


@bp.route("/r/<code>/accept", methods=["POST"])
def accept(code):
    """Take a spot offered from the waitlist."""
    e, s, reg = _by_code(code)
    if reg["status"] != "offered":
        flash("There's no spot offered to take." if reg["status"] != "lapsed" else "The offer has lapsed.")
        return redirect(url_for("reg.mine", code=code))
    if reg["offered_until"] and reg["offered_until"] < db.now():
        expire_offers()
        flash("Sorry: the offer lapsed.")
        return redirect(url_for("reg.mine", code=code))
    import payments
    if payments.due_of(reg) > 0 and payments.online_for(e, s):
        return redirect(url_for("payments.pay", code=code))      # registered when the payment is through
    reg = _seat(e, reg["id"])
    send_confirmation(e, s, reg)
    import waivers
    waivers.email_others(e, s, reg)
    if waivers.needed(reg, s):
        return redirect(url_for("waivers.sign_car", code=code, new=1))
    flash("You're registered: car " + str(reg["car_no"]) + ".")
    return redirect(url_for("reg.mine", code=code))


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
    refunded, trouble = cancel_and_refund(e, reg, "Cancelled by the team")
    import payments
    people = people_of(reg["id"])
    driver = next(p for p in people if p["role"] == "driver")
    auth.send_mail(driver["email"], f"{e['title']}: cancelled",
                   f"Your registration for {e['title']}" + (f" (car {reg['car_no']})" if reg["car_no"] else "")
                   + " is cancelled." + (" " + payments.refund_text(refunded) if refunded else "")
                   + ("\n\nThe refund didn't go through yet; the organizers will make it." if trouble else "")
                   + "\n\nCarRallys")
    if trouble:
        for to in _organizer_emails(e):
            auth.send_mail(to, f"{e['title']}: a refund to make",
                           f"{driver['name']} cancelled, but the online refund failed ({trouble}). Refund it from the car's "
                           "page:\n" + public_url(url_for("reg.car", eid=e["id"], rid=reg["id"])) + "\n\nCarRallys")
    if s["notify_organizers"]:
        for to in _organizer_emails(e):
            auth.send_mail(to, f"{e['title']}: car {reg['car_no']} cancelled",
                           f"{driver['name']} cancelled car {reg['car_no']}.\n\nCarRallys")
    flash("Your registration is cancelled." + (" " + payments.refund_text(refunded) if refunded else ""))
    return redirect(url_for("reg.mine", code=code))
