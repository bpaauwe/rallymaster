"""Live events: an event whose route type has stops (photo rally, poker run...) runs from the teams'
phones. This module holds what every live event type shares before the run starts:

  organizers   the event's live settings (status, live window, units, self sign-up), its teams,
               and printable team cards with QR codes
  phones       joining a team with its code (typed, or a card's QR code, which asks first), or
               signing a team up with the event's code when the organizer allows it

A phone has no account: the team it joined is kept in its session. The run page (the team's page,
route, stops and marks) is in run.py.

Live status (events.live_status), from photo-rally:
  closed    teams can't join yet
  open      teams can join and look; nothing is recorded
  running   the event is on
  scoring   finished; the organizer is checking results
  final     results are published
Self sign-up (events.self_signup): off | until_live (while open) | open (while open or running).
"""
import json
import re
import secrets

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, session,
                   url_for)

import auth
import db
import kinds
import perms
import qr
import units

bp = Blueprint("live", __name__)

# Unambiguous characters only (no 0/O, 1/I/L), so codes survive being read aloud
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LEN = 6
STATUSES = {"closed": "Closed", "open": "Open for viewing", "running": "Running", "scoring": "Scoring",
            "final": "Final"}
STATUS_HELP = {"closed": "Teams can't join yet.",
               "open": "Teams can join and look at the event; nothing is recorded.",
               "running": "The event is on.",
               "scoring": "The event is over and you are checking results.",
               "final": "Results are published."}
SIGNUP = {"off": "Off: team codes only", "until_live": "On until the event goes live",
          "open": "On, including while it runs"}
CARD_LAYOUTS = (2, 4, 6, 8)           # cards per printed page
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
BASE_RE = re.compile(r"^https?://[A-Za-z0-9._~:/\-\[\]@%]+$")


def is_live(route_kind):
    """Does this route type run live from phones?"""
    return bool(kinds.get(route_kind).stop_kinds)


def settings(e):
    try:
        s = json.loads(e["settings_json"] or "{}")
    except (TypeError, ValueError):
        s = {}
    return s if isinstance(s, dict) else {}


def units_of(e):
    return units.system(settings(e).get("units"))


def norm_code(text):
    """'k7m 2qx', 'K7M-2QX' -> 'K7M2QX'."""
    return re.sub(r"[\s\-]+", "", text or "").upper()


def new_code():
    """A code no team or event uses yet."""
    for _ in range(50):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
        if not db.one("SELECT 1 FROM teams WHERE join_code = ?", code) and \
                not db.one("SELECT 1 FROM events WHERE join_code = ?", code):
            return code
    raise RuntimeError("couldn't find an unused code")


def event_code(e):
    """The event's own code (for self sign-up), made the first time it's needed."""
    if e["join_code"]:
        return e["join_code"]
    code = new_code()
    db.update("events", "id = ?", [e["id"]], join_code=code)
    return code


def can_join(e):
    return e["live_status"] != "closed"


def signup_open(e):
    if e["self_signup"] == "until_live":
        return e["live_status"] == "open"
    if e["self_signup"] == "open":
        return e["live_status"] in ("open", "running")
    return False


def public_base():
    """The address phones should use, for QR codes: RALLY_PUBLIC_URL, else this request's address."""
    s = (current_app.config.get("PUBLIC_URL") or "").strip().rstrip("/")
    return s if s and len(s) <= 150 and BASE_RE.match(s) else request.url_root.rstrip("/")


def event_and_route(eid):
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is None:
        abort(404)
    route = db.one("SELECT r.* FROM routes r JOIN route_versions v ON v.route_id = r.id WHERE v.id = ?",
                   e["route_version_id"])
    return e, route


def organizer_event(eid, edit=True):
    """The event, for its organizers (edit) or anyone who may view it, such as helpers."""
    e, route = event_and_route(eid)
    allowed = perms.can_edit_event(e, g.user) if edit else perms.can_view_event(e, g.user)
    if not allowed:
        abort(404 if not perms.can_view_event(e, g.user) else 403)
    if not is_live(route["kind"]):
        abort(404)
    return e, route


def teams_of(eid):
    return db.all("SELECT * FROM teams WHERE event_id = ? ORDER BY car_no IS NULL, car_no, name COLLATE NOCASE", eid)


def event_context(e, route):
    """What the event page's Live event section needs (None for a printed-only event)."""
    if not is_live(route["kind"]):
        return None
    import photo
    return {"photo": photo.rules_context(e) if route["kind"] == "photo" else None,
            "can_edit_route": perms.can_edit_route(route, g.user),
            "statuses": STATUSES, "status_help": STATUS_HELP, "signup": SIGNUP, "units": units.SYSTEMS,
            "unit": units_of(e), "teams": teams_of(e["id"]), "code": event_code(e) if e["self_signup"] != "off" else "",
            "signup_open": signup_open(e), "join_url": public_base() + url_for("live.join")}


# ---------------------------------------------------------------- organizers

def _clean_time(s):
    s = (s or "").strip()
    m = TIME_RE.match(s)
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


@bp.route("/events/<int:eid>/live", methods=["POST"])
@auth.login_required
def save_settings(eid):
    e, _ = organizer_event(eid)
    f = request.form
    status = f.get("live_status") if f.get("live_status") in STATUSES else e["live_status"]
    signup = f.get("self_signup") if f.get("self_signup") in SIGNUP else e["self_signup"]
    live_from, live_until = _clean_time(f.get("live_from")), _clean_time(f.get("live_until"))
    if live_from and live_until and live_until <= live_from:
        flash("The live window ends before it starts, so it wasn't changed.")
        live_from, live_until = e["live_from"], e["live_until"]
    s = settings(e)
    s["units"] = units.system(f.get("units"))
    db.update("events", "id = ?", [eid], live_status=status, self_signup=signup, live_from=live_from,
              live_until=live_until, settings_json=json.dumps(s), updated_at=db.now())
    if signup != "off":
        event_code(db.one("SELECT * FROM events WHERE id = ?", eid))
    flash("Live event settings saved.")
    return redirect(url_for("events.event", eid=eid) + "#live")


def _team_values(f):
    """(values, problem) from a team form."""
    name = (f.get("name") or "").strip()[:80]
    car = (f.get("car_no") or "").strip()
    if car and not re.fullmatch(r"\d{1,4}", car):
        return None, "A car number is a whole number."
    if not name:
        return None, "Give the team a name."
    return {"name": name, "car_no": int(car) if car else None, "driver": (f.get("driver") or "").strip()[:80],
            "navigator": (f.get("navigator") or "").strip()[:80]}, None


def _car_taken(eid, car_no, team_id=None):
    if car_no is None:
        return False
    row = db.one("SELECT id FROM teams WHERE event_id = ? AND car_no = ?", eid, car_no)
    return row is not None and row["id"] != team_id


@bp.route("/events/<int:eid>/teams", methods=["POST"])
@auth.login_required
def save_team(eid):
    """Add, change or remove a team."""
    organizer_event(eid)
    f = request.form
    back = redirect(url_for("board.board", eid=eid) if f.get("next") == "board"
                    else url_for("events.event", eid=eid) + "#teams")
    action = f.get("action")
    team = None
    if action in ("save", "remove"):
        team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", f.get("team_id", type=int), eid)
        if team is None:
            abort(404)
    if action == "remove":
        db.run("DELETE FROM teams WHERE id = ?", team["id"])
        flash(f"Removed {team['name']}. Its code no longer works.")
        return back
    if action not in ("add", "save"):
        abort(400)
    values, problem = _team_values(f)
    if problem:
        flash(problem)
        return back
    if _car_taken(eid, values["car_no"], team["id"] if team else None):
        flash(f"Car {values['car_no']} is already in this event.")
        return back
    if action == "add":
        stamp = db.now()
        db.insert("teams", event_id=eid, join_code=new_code(), source="organizer", created_at=stamp,
                  updated_at=stamp, **values)
        flash(f"Added {values['name']}.")
    else:
        db.update("teams", "id = ?", [team["id"]], updated_at=db.now(), **values)
        flash(f"Saved {values['name']}.")
    return back


@bp.route("/events/<int:eid>/cards")
@auth.login_required
def cards(eid):
    """Printable team cards (each team's QR code opens a "Join this team?" page) and the event's
    sign-up QR code. Helpers can print them too."""
    e, _ = organizer_event(eid, edit=False)
    base = public_base()
    per = request.args.get("per", type=int)
    per = per if per in CARD_LAYOUTS else 6
    show = request.args.get("show") if request.args.get("show") in ("teams", "event", "all") else "teams"
    team_id = request.args.get("team", type=int)
    items = []
    if show in ("event", "all") and e["self_signup"] != "off":
        code = event_code(e)
        url = base + url_for("live.signup", code=code)
        items.append({"kind": "event", "code": code, "svg": qr.svg(url, "QR code to sign up a team")})
    if show in ("teams", "all"):
        for t in teams_of(eid):
            if team_id is None or t["id"] == team_id:
                url = base + url_for("live.join_link", code=t["join_code"])
                items.append({"kind": "team", "team": t, "svg": qr.svg(url, f"QR code to join {t['name']}")})
    sheets = [items[i:i + per] for i in range(0, len(items), per)]
    return render_template("team_cards.html", e=e, sheets=sheets, n_items=len(items), per=per,
                           per_options=CARD_LAYOUTS, show=show, team_id=team_id, base=base,
                           secure=base.startswith("https://") or "//localhost" in base,
                           join_display=(base + url_for("live.join")).split("://", 1)[1],
                           signup_off=e["self_signup"] == "off")


# ---------------------------------------------------------------- phones

def current_team():
    """(team, event) this phone has joined, or (None, None). A phone whose team was merged into
    another follows it there."""
    tid = session.get("team_id")
    if not isinstance(tid, int):
        return None, None
    t = db.one("SELECT * FROM teams WHERE id = ?", tid)
    if t is None:
        moved = db.one("SELECT new_team_id FROM team_merges WHERE old_team_id = ?", tid)
        t = db.one("SELECT * FROM teams WHERE id = ?", moved["new_team_id"]) if moved else None
        if t is None:
            session.pop("team_id", None)
            return None, None
        session["team_id"] = t["id"]
    return t, db.one("SELECT * FROM events WHERE id = ?", t["event_id"])


SEEN_EVERY_S = 60       # how often a phone's visits update teams.last_seen_at


def join_team(team):
    """This phone joins the team."""
    session["team_id"] = team["id"]
    session.permanent = True
    stamp = db.now()
    db.run("UPDATE teams SET joined_at = COALESCE(joined_at, ?), last_seen_at = ? WHERE id = ?", stamp, stamp, team["id"])


def seen(team):
    """Note that one of the team's phones is in use (for the live board), at most once a minute."""
    last = team["last_seen_at"]
    stamp = db.now()
    if last is None or db.seconds_between(last, stamp) >= SEEN_EVERY_S:
        db.run("UPDATE teams SET last_seen_at = ?, joined_at = COALESCE(joined_at, ?) WHERE id = ?",
               stamp, stamp, team["id"])


def _not_open(e):
    flash(f"{e['title']} isn't open to teams yet. Try again closer to the day.")
    return redirect(url_for("live.join"))


@bp.route("/join", methods=["GET", "POST"])
def join():
    """Enter a team code (or an event code, to sign a team up)."""
    if request.method == "POST":
        code = norm_code(request.form.get("code"))
        team = db.one("SELECT * FROM teams WHERE join_code = ?", code) if code else None
        if team:
            return redirect(url_for("live.join_link", code=code))
        e = db.one("SELECT * FROM events WHERE join_code = ?", code) if code else None
        if e and signup_open(e):
            return redirect(url_for("live.signup", code=code))
        if e:
            flash("That's the event's code, and sign-up isn't open. Use the code on your team card.")
        else:
            flash("That code wasn't found. Check it and try again.")
        return render_template("play/join.html", code=request.form.get("code", "")), 404
    team, e = current_team()
    return render_template("play/join.html", code="", current=team, current_event=e)


@bp.route("/join/<code>", methods=["GET", "POST"])
def join_link(code):
    """Where a team card's QR code points. Asks before joining, so a scan (or a link preview)
    never signs anyone in by itself."""
    team = db.one("SELECT * FROM teams WHERE join_code = ?", norm_code(code))
    if team is None:
        flash("That code wasn't found. Check it and try again.")
        return redirect(url_for("live.join"))
    e = db.one("SELECT * FROM events WHERE id = ?", team["event_id"])
    if not can_join(e):
        return _not_open(e)
    if request.method == "POST":
        join_team(team)
        return redirect(url_for("run.home"))
    return render_template("play/join_confirm.html", team=team, e=e)


@bp.route("/signup/<code>", methods=["GET", "POST"])
def signup(code):
    """Self sign-up with the event's code: a car number and team name, names optional."""
    e = db.one("SELECT * FROM events WHERE join_code = ?", norm_code(code))
    if e is None:
        flash("That code wasn't found. Check it and try again.")
        return redirect(url_for("live.join"))
    if not signup_open(e):
        if not can_join(e):
            return _not_open(e)
        flash("Sign-up for this event is closed. Ask the organizer for your team's code.")
        return redirect(url_for("live.join"))
    form, problem = request.form, None
    if request.method == "POST":
        values, problem = _team_values(form)
        if not problem and values["car_no"] is None:
            problem = "Enter your car number."
        if not problem and _car_taken(e["id"], values["car_no"]):
            problem = f"Car {values['car_no']} has already signed up. Check your number, or ask the organizer."
        if not problem:
            stamp = db.now()
            tid = db.insert("teams", event_id=e["id"], join_code=new_code(), source="self", created_at=stamp,
                            updated_at=stamp, **values)
            join_team(db.one("SELECT * FROM teams WHERE id = ?", tid))
            return redirect(url_for("run.home", new=1))
    return render_template("play/signup.html", e=e, form=form, problem=problem), 400 if problem else 200
