"""Live events: an event whose route type has stops (photo rally, poker run...) runs from the teams'
phones. This module holds what every live event type shares before the run starts:

  organizers   the event's live settings (status, live window, units, self sign-up), its teams,
               and printable team cards with QR codes
  phones       joining a team with its code (typed, or a card's QR code, which asks first), or
               signing a team up with the event's code when the organizer allows it

A phone has no account: the team it joined is kept in its session. The run page (the team's page,
route, stops and marks) is in run.py.

When teams may join, see the route and mark follows the event's stage (stages.py): phones join an
open or active event, see the route once it is active (or early, for a pre-run team), and mark while
it is running. Self sign-up (events.self_signup): off | until_live (while open) | open (while open
or active).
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
import qa
import qr
import stages
import units

bp = Blueprint("live", __name__)

# Unambiguous characters only (no 0/O, 1/I/L), so codes survive being read aloud
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LEN = 6
SIGNUP = {"off": "Off: team codes only", "until_live": "On until the event is active",
          "open": "On, including while it's active"}
CARD_LAYOUTS = (2, 4, 6, 8)           # cards per printed page
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
BASE_RE = re.compile(r"^https?://[A-Za-z0-9._~:/\-\[\]@%]+$")


def is_live(route_kind):
    """Does this route type run live from phones? (A TSD rally runs live when its event is timed by Car
    Rallys: event_is_live.)"""
    return bool(kinds.get(route_kind).stop_kinds)


def event_is_live(e, route_kind):
    """Does this event run live from phones: a live route type, or a TSD rally timed by CarRallys? Never
    an event on paper (events.paper)."""
    import tsd_live
    if is_paper(e):
        return False
    return is_live(route_kind) or tsd_live.app_timed(e, route_kind)


def is_paper(e):
    return bool("paper" in e.keys() and e["paper"])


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
    return stages.can_join(e) and not is_paper(e)


def signup_open(e):
    if e["self_signup"] == "until_live":
        return stages.status(e) == "open"
    if e["self_signup"] == "open":
        return stages.status(e) in ("open", "active")
    return False


def team_status(e, team):
    """What a team's phone shows as the event's state."""
    s = stages.status(e)
    if s == "open":
        return "Pre-run" if team["prerun"] else "Not active yet"
    if s == "active":
        return stages.PHASES[stages.phase(e)]
    return stages.LABELS[s]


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


def organizer_event(eid, edit=True, content=True):
    """The event, for its organizers (edit) or anyone who may view it, such as helpers. With content,
    a helper must also be allowed the event's route and board (once it is active)."""
    e, route = event_and_route(eid)
    if not perms.can_view_event(e, g.user):
        abort(404)
    if edit and not perms.can_edit_event(e, g.user):
        abort(403)
    if not edit and content and not perms.can_see_event_content(e, g.user):
        abort(403)
    if not event_is_live(e, route["kind"]):
        abort(404)
    return e, route


def results_event(eid):
    """The event, for its results: its organizers and helpers (as organizer_event), and once it has
    closed, the admins of the clubs it's shared with (audience.py)."""
    import audience
    e, route = event_and_route(eid)
    if not audience.can_see_results(e, g.user):
        abort(403 if perms.can_view_event(e, g.user) else 404)     # a helper before the event is active: 403
    if not event_is_live(e, route["kind"]):
        abort(404)
    return e, route


def teams_of(eid):
    return db.all("SELECT * FROM teams WHERE event_id = ? ORDER BY car_no IS NULL, car_no, name COLLATE NOCASE", eid)


def event_context(e, route):
    """What the event page's Live event section needs (None for a printed-only event)."""
    if not event_is_live(e, route["kind"]):
        return None
    import photo
    teams = [dict(t) for t in teams_of(e["id"])]
    reached = {r["team_id"]: r["n"] for r in db.all(
        "SELECT team_id, COUNT(DISTINCT stop_key) AS n FROM checkins WHERE event_id = ? GROUP BY team_id", e["id"])}
    now = db.now()
    answered = {r["team_id"]: r["n"] for r in db.all(
        "SELECT team_id, COUNT(*) AS n FROM answers WHERE event_id = ? GROUP BY team_id", e["id"])}
    trails = {r["team_id"] for r in db.all("SELECT team_id FROM trail_teams WHERE event_id = ?", e["id"])}
    for t in teams:
        t["join_url"] = join_url(t)
        t["reached"] = reached.get(t["id"], 0)
        t["results"] = reached.get(t["id"], 0) + answered.get(t["id"], 0)        # anything a test run left
        t["trail_started"] = t["id"] in trails                                   # a clue trail started, maybe nothing found
        t["seen_min"] = int(db.seconds_between(t["last_seen_at"], now) // 60) if t["last_seen_at"] else None
    n_tests, test_marks = stages.test_summary(e["id"])
    qa_pending = None
    if route["kind"] == "hunt":
        import qa_views
        qa_pending = qa_views.scored(e)[2]["pending"]
    import poker
    return {"photo": photo.rules_context(e) if route["kind"] == "photo" else None,
            "poker": poker.rules_context(e) if route["kind"] == "poker" else None,
            "markers": __import__("markers").rules_context(e) if route["kind"] == "markers" else None,
            "trail": __import__("trail").rules_context(e) if route["kind"] == "trail" else None,
            "area": __import__("area").context(e, perms.can_edit_event(e, g.user)),
            "kind": route["kind"], "keep_days": qa.keep_days(e), "results": route["kind"] in ("photo", "hunt", "poker", "markers", "trail")
                                                                     or __import__("tsd_live").app_timed(e, route["kind"]), "qa_pending": qa_pending,
            "can_edit_route": __import__("eventroute").can_edit_for_event(e, route),
            "phases": stages.PHASES, "phase": stages.phase(e), "phase_help": stages.phase_help(route["kind"]),
            "signup": SIGNUP, "teams": teams, "n_tests": n_tests, "test_marks": test_marks,
            "code": event_code(e) if e["self_signup"] != "off" else "",
            "signup_open": signup_open(e), "join_url": public_base() + url_for("live.join")}


# ---------------------------------------------------------------- organizers

def _clean_time(s):
    s = (s or "").strip()
    m = TIME_RE.match(s)
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


@bp.route("/events/<int:eid>/live", methods=["POST"])
@auth.login_required
def save_settings(eid):
    """Self sign-up and the live window (any stage but closed)."""
    e, _ = organizer_event(eid)
    if stages.status(e) in ("closed", "cancelled"):
        abort(403)
    f = request.form
    signup = f.get("self_signup") if f.get("self_signup") in SIGNUP else e["self_signup"]
    live_from, live_until = _clean_time(f.get("live_from")), _clean_time(f.get("live_until"))
    if live_from and live_until and live_until <= live_from:
        flash("The live window ends before it starts, so it wasn't changed.")
        live_from, live_until = e["live_from"], e["live_until"]
    values = {"self_signup": signup, "live_from": live_from, "live_until": live_until, "updated_at": db.now()}
    if f.get("proof_keep_days") is not None:
        try:
            days = int(f.get("proof_keep_days"))
        except (TypeError, ValueError):
            days = None
        if days is None or not 1 <= days <= 365:
            flash("Keep for 1 to 365 days; that setting wasn't changed.")
        else:
            s = settings(e)
            s["proof_keep_days"] = days
            values["settings_json"] = json.dumps(s)
    db.update("events", "id = ?", [eid], **values)
    if signup != "off":
        event_code(db.one("SELECT * FROM events WHERE id = ?", eid))
    flash("Live settings saved.")
    return redirect(url_for("events.event", eid=eid) + "#live")


@bp.route("/events/<int:eid>/phase", methods=["POST"])
@auth.login_required
def set_phase(eid):
    """An active event's live phase: viewing, running or scoring."""
    e, _ = organizer_event(eid)
    p = request.form.get("phase")
    if stages.status(e) != "active" or p not in stages.PHASES:
        abort(400)
    db.update("events", "id = ?", [eid], live_status=p, updated_at=db.now())
    route = db.one("SELECT r.kind FROM route_versions v JOIN routes r ON r.id = v.route_id WHERE v.id = ?",
                   e["route_version_id"])
    flash(f"{stages.PHASES[p]}: {stages.phase_help(route['kind'] if route else '')[p]}")
    return redirect(url_for("events.event", eid=eid))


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


def _with_class(e, f, values):
    """A team's class, for a TSD event timed by CarRallys (tsd_live): kept as it is when the form has none."""
    import tsd_live
    if "class_id" in f:
        values["class_id"] = tsd_live.class_id_from(e, f.get("class_id"))
    return values


def _prerun(e, f, team=None):
    """A team's pre-run permission: given while the event is open (and taken away when it goes active)."""
    if stages.status(e) != "open":
        return 0
    if "prerun" in f or "prerun_set" in f:
        return 1 if f.get("prerun") else 0
    return team["prerun"] if team else 0


def _car_taken(eid, car_no, team_id=None):
    if car_no is None:
        return False
    row = db.one("SELECT id FROM teams WHERE event_id = ? AND car_no = ?", eid, car_no)
    return row is not None and row["id"] != team_id


@bp.route("/events/<int:eid>/teams", methods=["POST"])
@auth.login_required
def save_team(eid):
    """Add, change or remove a team (while the event is open or active)."""
    e, _ = organizer_event(eid)
    f = request.form
    back = redirect(url_for("board.board", eid=eid) if f.get("next") == "board"
                    else url_for("events.event", eid=eid) + "#teams")
    action = f.get("action")
    if not stages.teams_open(e):
        flash("Teams can be added once the event is open, and changed until it closes.")
        return back
    team = None
    if action == "clear_all_tests":
        if stages.status(e) != "open":
            abort(403)
        tests = db.all("SELECT id FROM teams WHERE event_id = ? AND prerun = 1", eid)
        n = stages.clear_results([t["id"] for t in tests])
        flash(f"Cleared {n} test mark{'s' if n != 1 else ''} and answer{'s' if n != 1 else ''} from "
              f"{len(tests)} pre-run team{'s' if len(tests) != 1 else ''}.")
        return back
    if action in ("save", "remove", "prerun", "clear_tests"):
        team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", f.get("team_id", type=int), eid)
        if team is None:
            abort(404)
    if action == "remove":
        db.run("DELETE FROM teams WHERE id = ?", team["id"])
        stages.sync_car_count(eid)
        flash(f"Removed {team['name']}. Its code no longer works.")
        return back
    if action == "clear_tests":
        if stages.status(e) != "open" or not team["prerun"]:
            flash("Only a pre-run team's results can be cleared, while the event is open.")
            return back
        n = stages.clear_results([team["id"]])
        flash(f"Cleared {team['name']}'s test results ({n}), ready for another run." if n
              else f"Cleared {team['name']}'s test run, ready for another.")
        return back
    if action == "prerun":
        on = _prerun(e, f, team)
        db.update("teams", "id = ?", [team["id"]], prerun=on, updated_at=db.now())
        flash(f"{team['name']} {'may pre-run the event' if on else 'can no longer pre-run'}." if stages.status(e) == "open"
              else "Teams can pre-run only while the event is open.")
        return back
    if action not in ("add", "save"):
        abort(400)
    values, problem = _team_values(f)
    if problem:
        flash(problem)
        return back
    values = _with_class(e, f, values)
    if _car_taken(eid, values["car_no"], team["id"] if team else None):
        flash(f"Car {values['car_no']} is already in this event.")
        return back
    if action == "add":
        stamp = db.now()
        db.insert("teams", event_id=eid, join_code=new_code(), source="organizer", created_at=stamp,
                  updated_at=stamp, prerun=_prerun(e, f), **values)
        stages.sync_car_count(eid)
        flash(f"Added {values['name']}.")
    else:
        db.update("teams", "id = ?", [team["id"]], updated_at=db.now(), prerun=_prerun(e, f, team), **values)
        flash(f"Saved {values['name']}.")
    return back


def join_url(team):
    """The address that opens "Join this team?" on a phone: on the team's card as a QR code, and the
    one to write on an NFC tag."""
    return public_base() + url_for("live.join_link", code=team["join_code"])


@bp.route("/events/<int:eid>/teams.csv")
@auth.login_required
def teams_csv(eid):
    """Every team's join link, for writing NFC tags (or a mail merge). Helpers can download it too,
    as they can print the cards."""
    import csv
    import io

    import routeinfo
    from flask import Response
    e, _ = organizer_event(eid, edit=False, content=False)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Car", "Team", "Driver", "Navigator", "Join code", "Join link"])
    for t in teams_of(eid):
        w.writerow([t["car_no"] if t["car_no"] is not None else "", t["name"], t["driver"] or "", t["navigator"] or "",
                    t["join_code"], join_url(t)])
    name = routeinfo.file_name(e["title"], "_join_links.csv")
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.route("/events/<int:eid>/cards")
@auth.login_required
def cards(eid):
    """Printable team cards (each team's QR code opens a "Join this team?" page) and the event's
    sign-up QR code. Helpers can print them too."""
    e, _ = organizer_event(eid, edit=False, content=False)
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
                url = join_url(t)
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
    import area
    import checkins_auto
    import qa
    return render_template("play/join_confirm.html", team=team, e=e, tracks=checkins_auto.tracks(e),
                           keep_days=qa.keep_days(e), kind=event_and_route(e["id"])[1]["kind"],
                           auto=bool(checkins_auto.auto_stops(e)), area=area.of(e) is not None)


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
        if not problem:
            import tsd_live
            values = _with_class(e, form, values)
            if tsd_live.team_classes(e) and not values.get("class_id"):
                problem = "Choose your class."
        if not problem and _car_taken(e["id"], values["car_no"]):
            problem = f"Car {values['car_no']} has already signed up. Check your number, or ask the organizer."
        if not problem:
            stamp = db.now()
            tid = db.insert("teams", event_id=e["id"], join_code=new_code(), source="self", created_at=stamp,
                            updated_at=stamp, **values)
            stages.sync_car_count(e["id"])
            join_team(db.one("SELECT * FROM teams WHERE id = ?", tid))
            return redirect(url_for("run.home", new=1))
    return render_template("play/signup.html", e=e, form=form, problem=problem), 400 if problem else 200
