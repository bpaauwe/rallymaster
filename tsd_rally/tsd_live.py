"""A TSD event's timing (1.3.0; docs/design/live-events.md, Phase 9): Richta, as before, or CarRallys, where
the teams' phones time each car and the event runs live like the other types.

The choice and the scoring are in the event's settings: settings.timing = "richta" | "app", and
settings.tsd = {unit, points, cap, missed, off_course, show, min_wait}. An event can switch either way until
it closes (its results published); nothing recorded is deleted, so switching back shows it again.
"""
import json

from flask import Blueprint, abort, flash, g, redirect, request, url_for

import auth
import db
import live
import measuring
import perms
import stages

bp = Blueprint("tsd_live", __name__)

DEFAULTS = {"unit": "s", "points": 1, "cap": 60, "missed": 60, "off_course": 60, "show": "cp", "min_wait": 30}
UNITS = {"s": ("second", 1.0), "hund": ("1/100 minute", 0.6)}
SHOW = {"cp": "At the checkpoint", "out": "At the next out point", "after": "After the event"}
MIN_WAITS = (0, 15, 30, 45, 60)


def timing(e):
    """'app' when CarRallys times the event, else 'richta' (every TSD event before 1.3.0)."""
    if live.is_paper(e):                  # on paper: timed with Richta (or by hand)
        return "richta"
    return "app" if live.settings(e).get("timing") == "app" else "richta"


def app_timed(e, kind):
    return kind == "tsd" and timing(e) == "app"


def scoring(e):
    s = dict(DEFAULTS)
    got = live.settings(e).get("tsd")
    if isinstance(got, dict):
        s.update({k: v for k, v in got.items() if k in DEFAULTS})
    return s


def classes(club_id):
    return db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", club_id)


def car_zero(e):
    """An event's car zero time, clock seconds (events.start_time): car N leaves at it + N minutes, and CZT
    out points count from it."""
    import tsd
    try:
        return float(tsd.parse_clock(e["start_time"] or "09:00:00"))
    except (ValueError, TypeError):
        return 9 * 3600.0


def czt_hint(e):
    """'Car 1 leaves at 09:31:00, car 12 at 09:42:00.' for the event page, from its teams' car numbers
    (or its number of cars)."""
    import tsd
    cz = car_zero(e)
    cars = [r["car_no"] for r in db.all("SELECT car_no FROM teams WHERE event_id = ? AND car_no IS NOT NULL", e["id"])]
    last = max(cars) if cars else (e["car_count"] or 1)
    first = min(cars) if cars else 1
    text = f"Car {first} leaves at {tsd.fmt_clock(cz + first * 60)}"
    if last != first:
        text += f", car {last} at {tsd.fmt_clock(cz + last * 60)}"
    return text + ". Out points written CZT +20 count from it."


def team_classes(e):
    """The classes a team in this event picks from: its club's, when the event is a TSD rally timed by Car
    Rallys (for the team forms; [] otherwise)."""
    route = live.event_and_route(e["id"])[1]
    return classes(e["club_id"]) if route and app_timed(e, route["kind"]) else []


def class_id_from(e, value):
    """A team form's class: one of the event's club's classes, or None."""
    try:
        cid = int(value)
    except (TypeError, ValueError):
        return None
    return cid if db.one("SELECT 1 FROM club_classes WHERE id = ? AND club_id = ?", cid, e["club_id"]) else None


def controls(e):
    """The event's out points and checkpoints (measuring.checkpoints), with each out point's times for the
    event: out_times ('09:30 + car number · car 1 09:31:00'), and for a TOD clock time, czt_fix: the CZT
    offset it is from the car zero time (Make it CZT +N)."""
    import tsd
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    cz = car_zero(e)
    out = measuring.checkpoints(v["text"], cz) if v else []
    for c in out:
        c["out_times"], c["czt_fix"] = "", None
        if c["out_kind"] == "czt" or (c["out_kind"] == "tod" and c["out_time"] is not None):
            t = c["out_time"] if c["out_kind"] == "tod" else cz + c["out_rel"]
            c["out_times"] = f"{tsd.fmt_tod(t)} + car number · car 1 {tsd.fmt_clock(t + 60)}"
            if c["out_kind"] == "tod":
                c["czt_fix"] = round((c["out_time"] - cz) / 60, 2)
        elif c["out"] == "NEXTMIN":
            c["out_times"] = f"the next free minute, {scoring(e)['min_wait']} s after arriving"
    return out


def active_blocks(e):
    """Why a TSD event timed by CarRallys can't go active yet: [problem]."""
    problems = []
    cs = controls(e)
    missing = [c["n"] for c in cs if not c["where"]]
    if not any(c["kind"] != "outpoint" for c in cs):
        problems.append("The course has no checkpoints to time.")
    if missing:
        problems.append(f"{', '.join(missing)} {'has' if len(missing) == 1 else 'have'} no position. "
                        f"Add {'it' if len(missing) == 1 else 'them'} on the course's Checkpoints page, or with Measure on a phone.")
    teams = db.all("SELECT * FROM teams WHERE event_id = ?", e["id"])
    no_car = [t["name"] for t in teams if t["car_no"] is None]
    if no_car:
        problems.append(f"Every team needs a car number: {', '.join(no_car[:5])}{' and more' if len(no_car) > 5 else ''}.")
    if classes(e["club_id"]):
        no_class = [t["name"] for t in teams if t["class_id"] is None]
        if no_class:
            problems.append(f"Every team needs a class: {', '.join(no_class[:5])}{' and more' if len(no_class) > 5 else ''}.")
    return problems


def context(e, route, can_edit):
    """The event page's Timing section (TSD events only; None otherwise)."""
    if route["kind"] != "tsd":
        return None
    cs = controls(e)
    st = stages.status(e)
    return {"timing": timing(e), "scoring": scoring(e), "units": UNITS, "show": SHOW, "min_waits": MIN_WAITS,
            "controls": cs, "missing": [c for c in cs if not c["where"]], "can_edit": can_edit,
            "can_switch": st not in ("closed", "cancelled"), "paper": live.is_paper(e), "classes": classes(e["club_id"]),
            "club": db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"]),
            "blocks": active_blocks(e) if timing(e) == "app" and st in ("draft", "open") else [],
            "can_fix_czt": can_edit and st in ("draft", "open") and __import__("eventroute").can_edit_for_event(e, route)
                           and e["route_version_id"] == route["current_version_id"],
            "report": _report_summary(e) if can_edit and timing(e) == "app" else None}


def _report_summary(e):
    """For the Timing section's link to the checkpoint positions report: {times, flagged}, or None."""
    if not db.one("SELECT 1 FROM tsd_times WHERE event_id = ? AND source = 'gps'", e["id"]):
        return None
    import tsd_report
    return tsd_report.report(e)[1]


def _number(f, name, lo, hi, default):
    try:
        v = float(f.get(name))
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


def _test_team(team, e):
    """The first out point of a pre-run team's test run, or None if it can't have one."""
    import routeinfo
    import tsd_timing
    if not team["prerun"] or stages.status(e) != "open":
        return None
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    segments, _ = tsd_timing.timed_route(routeinfo.split_header(v["text"])[1], car_zero(e))
    return tsd_timing.first_out(segments)


@bp.route("/team/tsd/start", methods=["POST"])
def phone_start():
    """{out (clock seconds, a whole minute)}: a pre-run team's Start when ready. Its out time at the first out
    point is `out`, and its shift, out minus the event's own out time there for its car, moves every TOD, CZT
    and fixed out time and every due time for it. The first start counts; Start again clears it."""
    from flask import jsonify
    team, e, data = _phone_request()
    if team is None:
        return data
    start = _test_team(team, e)
    if start is None:
        return jsonify(ok=False, error="Only a pre-run team starts when it's ready, while the event is open."), 403
    if team["tsd_shift"] is not None:
        return jsonify(ok=True, shift=team["tsd_shift"])
    out = _clock(data.get("out"))
    if out is None or abs(out - round(out / 60) * 60) > 0.001:
        return jsonify(ok=False, error="The out time must be a whole minute."), 400
    planned = start.out_time + ((team["car_no"] or 0) * 60 if start.out_kind in ("tod", "czt") else 0)
    shift = float(out - planned)
    db.run("UPDATE teams SET tsd_shift = ? WHERE id = ? AND tsd_shift IS NULL", shift, team["id"])
    got = db.one("SELECT tsd_shift FROM teams WHERE id = ?", team["id"])["tsd_shift"]
    return jsonify(ok=True, shift=got)


def restart(team):
    """Clear a pre-run team's test run: its times, out times and start."""
    db.run("DELETE FROM tsd_times WHERE team_id = ?", team["id"])
    db.run("DELETE FROM tsd_outs WHERE team_id = ?", team["id"])
    db.run("UPDATE teams SET tsd_shift = NULL WHERE id = ?", team["id"])


@bp.route("/team/tsd/restart", methods=["POST"])
def phone_restart():
    """Start again: a pre-run team clears its test run, to drive it again."""
    from flask import jsonify
    team, e, data = _phone_request()
    if team is None:
        return data
    if _test_team(team, e) is None:
        return jsonify(ok=False, error="Only a pre-run team's test run can be started again, while the event is open."), 403
    restart(team)
    return jsonify(ok=True)


@bp.route("/events/<int:eid>/tsd/czt", methods=["POST"])
@auth.login_required
def make_czt(eid):
    """Make a TOD out point a CZT one: `TOD 09:50` with car zero time 09:30 becomes `CZT +20`, saved as a new
    version of the route, which the event then uses. Only for the route's current version, by its editors."""
    import routeinfo
    import tsd
    from drive_positions import new_version
    e, route = live.event_and_route(eid)
    if not perms.can_view_event(e, g.user) or route["kind"] != "tsd":
        abort(404)
    back = redirect(url_for("events.event", eid=eid) + "#timing")
    if not __import__("eventroute").can_edit_for_event(e, route):
        abort(403)
    if stages.status(e) not in ("draft", "open"):
        flash("The course can't change once the event is active.")
        return back
    if e["route_version_id"] != route["current_version_id"]:
        flash("The event uses an older version of the course: use the newest version first, then change the out point.")
        return back
    line = request.form.get("line", type=int)
    c = next((x for x in controls(e) if x["line"] == line and x["czt_fix"] is not None), None)
    if c is None:
        abort(400)
    if c["czt_fix"] < 0:
        flash(f"TOD {tsd.fmt_tod(c['out_time'])} is before the car zero time: change the car zero time first.")
        return back
    v = db.one("SELECT * FROM route_versions WHERE id = ?", e["route_version_id"])
    _, body = routeinfo.split_header(v["text"])
    lines = body.split("\n")
    cells = lines[line - 1].split("|")
    cells[3] = " " + tsd.fmt_czt(c["czt_fix"] * 60) + " "
    lines[line - 1] = "|".join(cells)
    text = routeinfo.compose(route["kind"], route["name"], "\n".join(lines))
    number = new_version(route, text, f"Out point on line {line}: {tsd.fmt_czt(c['czt_fix'] * 60)}", g.user["id"])
    import events
    events._switch_to(e, db.one("SELECT current_version_id FROM routes WHERE id = ?", route["id"])["current_version_id"])
    flash(f"The out point is now {tsd.fmt_czt(c['czt_fix'] * 60)}: it moves with the car zero time. "
          f"Saved as version {number} of the course; the event uses it.")
    return back


@bp.route("/events/<int:eid>/timing", methods=["POST"])
@auth.login_required
def save(eid):
    """Switch a TSD event's timing (until it closes), or save its scoring."""
    e, route = live.event_and_route(eid)
    if not perms.can_view_event(e, g.user) or route["kind"] != "tsd":
        abort(404)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    back = redirect(url_for("events.event", eid=eid) + "#timing")
    if stages.status(e) in ("closed", "cancelled"):
        flash("The timing can't be changed once the event is closed.")
        return back
    f = request.form
    s = live.settings(e)
    if f.get("action") == "switch":
        to = "app" if f.get("timing") == "app" else "richta"
        if to == "app" and live.is_paper(e):
            flash("This event runs on paper, so it's timed with Richta. " + __import__("plans").NEED_PREMIUM_LIVE
                  if __import__("plans").paper_only(db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"]))
                  else "This event runs on paper, so it's timed with Richta.")
            return back
        if to == timing(e):
            return back
        s["timing"] = to
        db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
        flash("Timing is by CarRallys now: teams join on their phones, which time each car at the checkpoints."
              if to == "app" else
              "Timing is by Richta now. Teams' phones say so, and anything they recorded is kept, in case you switch back.")
        return back
    old = scoring(e)
    new = {"unit": f.get("unit") if f.get("unit") in UNITS else old["unit"],
           "points": _number(f, "points", 0.1, 100, old["points"]),
           "cap": int(_number(f, "cap", 1, 10000, old["cap"])),
           "missed": int(_number(f, "missed", 0, 10000, old["missed"])),
           "off_course": int(_number(f, "off_course", 0, 10000, old["off_course"])),
           "show": f.get("show") if f.get("show") in SHOW else old["show"],
           "min_wait": int(f.get("min_wait")) if f.get("min_wait") in {str(m) for m in MIN_WAITS} else old["min_wait"]}
    if new["points"] == int(new["points"]):
        new["points"] = int(new["points"])
    if (s.get("tsd") or {}).get("thrown_out"):          # checkpoints thrown out (tsd_results.throw) stay so
        new["thrown_out"] = s["tsd"]["thrown_out"]
    s["tsd"] = new
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    flash("Scoring saved.")
    return back


# ---------------------------------------------------------------- the team's phone (step 4)

def points(diff, sc):
    """Points for being `diff` seconds early or late: sc['points'] per unit (a second, or 1/100 minute),
    rounded to the nearest whole point, at most sc['cap']. static/tsd-run.js does the same."""
    import math
    unit_s = UNITS.get(sc["unit"], UNITS["s"])[1]
    return min(int(sc["cap"]), int(math.floor(abs(diff) / unit_s * float(sc["points"]) + 0.5)))


def _aim(r):
    """A checkpoint's or out point's own radius (m) and direction for the phone; None: the defaults."""
    return {"radius_m": round(r.radius_ft * 0.3048, 1) if r.radius_ft else None, "dir": r.direction}


def phone_data(e, team):
    """What a team's phone needs to time its car: the route's timed sections (out points and checkpoints,
    their positions and messages), the car's TOD out times, the scoring, and what it has recorded. With
    results shown only after the event, the perfect times are left out, so the phone can't work out early
    or late."""
    import tsd_timing
    import routeinfo
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    segments, _ = tsd_timing.timed_route(routeinfo.split_header(v["text"])[1], car_zero(e))
    tags = measuring.control_tags(segments)
    sc = scoring(e)
    hide = sc["show"] == "after"
    car = team["car_no"] or 0
    sections, n_rally = [], 0
    for seg in segments:
        if not seg.rows:
            continue
        untimed = seg.kind != "rally" or all(r.cp_kind == "check" and r.cp_sec is None for r in seg.rows)
        if untimed:
            # an odometer check, a transit zone, or lines before the first section: only time checks are
            # here, untimed (one at the start shows the phone is timing before the car leaves)
            checks = [r for r in seg.rows if r.cp_kind == "check"]
            if checks:
                sections.append({"label": "At the start" if not sections else seg.heading, "out": None, "end": None,
                                 "untimed": True,
                                 "controls": [{"line": r.line_no, "tag": tags[r.line_no], "kind": "check",
                                               "name": measuring.plain(r.instruction), "where": list(r.where) if r.where else None,
                                               "message": r.message, "cp_sec": None, "elapsed": None, **_aim(r)} for r in checks]})
            continue
        n_rally += 1
        first = seg.rows[0]
        out = None
        if first.is_out:
            out = {"line": first.line_no, "kind": first.out_kind, "name": measuring.plain(first.instruction),
                   "where": list(first.where) if first.where else None, "message": first.message,
                   "clock": (first.out_time + car * 60) if first.out_kind in ("tod", "czt") else
                            (first.out_time if first.out_kind not in ("nextmin", "rel") else None),
                   "rel": first.out_rel if first.out_kind == "rel" else None, **_aim(first)}
        controls = [{"line": r.line_no, "tag": tags[r.line_no], "kind": r.cp_kind, "name": measuring.plain(r.instruction),
                     "where": list(r.where) if r.where else None, "message": r.message,
                     "cp_sec": None if hide or r.cp_kind == "off" else r.cp_sec,
                     "elapsed": None if hide or r.cp_kind == "off" else r.arrive, **_aim(r)}
                    for r in seg.rows if r.is_cp]
        label = seg.label or f"Rally section {n_rally}"
        sections.append({"label": label, "out": out, "end": None if hide else seg.rows[-1].depart, "controls": controls})
    times = {r["line"]: r["at"] for r in db.all("SELECT line, at FROM tsd_times WHERE team_id = ?", team["id"])}
    outs = {r["line"]: r["out"] for r in db.all("SELECT line, out FROM tsd_outs WHERE team_id = ?", team["id"])}
    start = tsd_timing.first_out(segments)
    test = None
    if team["prerun"] and stages.status(e) == "open" and start is not None:
        # a pre-run team's test run: it starts when it's ready, and every out time moves with it
        test = {"line": start.line_no, "shift": team["tsd_shift"], "start_url": url_for("tsd_live.phone_start"),
                "restart_url": url_for("tsd_live.phone_restart")}
    return {"car": car, "sections": sections, "times": times, "outs": outs, "test": test,
            "scoring": {"unit_s": UNITS[sc["unit"]][1], "points": sc["points"], "cap": sc["cap"],
                        "off_course": sc["off_course"], "show": sc["show"], "min_wait": sc["min_wait"]},
            "event_date": e["event_date"] or ""}


def _phone_request():
    """(team, event, data) for a TSD phone POST, or (None, None, error response)."""
    from flask import jsonify
    import run
    team, e = live.current_team()
    if team is None:
        return None, None, (jsonify(ok=False, error="Join your team first."), 401)
    route = run.route_of(e)
    if not app_timed(e, route["kind"]):
        return None, None, (jsonify(ok=False, error="This event is timed by Richta."), 409)
    if not stages.can_mark(e, team):
        return None, None, (jsonify(ok=False, error="Timing isn't on now."), 403)
    if not request.is_json:              # also what keeps other sites from posting here (no CSRF token)
        return None, None, (jsonify(ok=False, error="Bad request."), 400)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, None, (jsonify(ok=False, error="Bad request."), 400)
    live.seen(team)
    return team, e, data


def _lines(e):
    """{line: 'cp' | 'nextmin' | 'out'} for the event's route: what a phone may send a time for."""
    import tsd_timing
    import routeinfo
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    segments, _ = tsd_timing.timed_route(routeinfo.split_header(v["text"])[1], car_zero(e))
    out = {}
    for seg in segments:
        for r in seg.rows:
            if r.is_cp:
                out[r.line_no] = "cp"
            elif r.is_out:
                out[r.line_no] = "nextmin" if r.out_kind == "nextmin" else "out"
    return out


def _clock(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if 0 <= v < 2 * 86400 else None


@bp.route("/team/tsd/time")
def phone_time():
    """The server's clock (ms since 1970), for a phone to correct its own."""
    from flask import jsonify
    import time
    r = jsonify(ok=True, ms=int(time.time() * 1000))
    r.headers["Cache-Control"] = "no-store"
    return r


@bp.route("/team/tsd/out", methods=["POST"])
def phone_out():
    """{line, arrived, now (clock seconds)} at a NEXTMIN out point: the car's out time, the first whole minute at
    least the event's minimum wait after arriving, still to come (10 s or more after `now`, when the phone saw
    the arrival), that no other car has here. Asked again, the same answer."""
    from flask import jsonify
    import sqlite3
    import tsd_timing
    team, e, data = _phone_request()
    if team is None:
        return data
    line, arrived, now = data.get("line"), _clock(data.get("arrived")), _clock(data.get("now"))
    if _lines(e).get(line) != "nextmin" or arrived is None:
        return jsonify(ok=False, error="Not a NEXTMIN out point."), 400
    have = db.one("SELECT out FROM tsd_outs WHERE team_id = ? AND line = ?", team["id"], line)
    if have:
        return jsonify(ok=True, out=have["out"])
    wait = scoring(e)["min_wait"]
    for _ in range(5):                   # another car may take the same minute at the same moment
        taken = [r["out"] for r in db.all("SELECT out FROM tsd_outs WHERE event_id = ? AND line = ? AND source = 'server'",
                                          e["id"], line)]
        out = tsd_timing.nextmin_out(arrived, wait, taken, not_before=now)
        try:
            db.insert("tsd_outs", event_id=e["id"], team_id=team["id"], line=line, arrived=arrived, out=out,
                      source="server", created_at=db.now())
            break
        except sqlite3.IntegrityError:
            have = db.one("SELECT out FROM tsd_outs WHERE team_id = ? AND line = ?", team["id"], line)
            if have:
                return jsonify(ok=True, out=have["out"])
    else:
        return jsonify(ok=False, error="Try again."), 503
    _record(e, team, line, "arrive", arrived, "")
    return jsonify(ok=True, out=out)


def _record(e, team, line, kind, at, evidence):
    """A time from the phone: the first for this checkpoint or out point counts; later ones are ignored."""
    if db.one("SELECT 1 FROM tsd_times WHERE team_id = ? AND line = ?", team["id"], line):
        return False
    db.run("INSERT OR IGNORE INTO tsd_times (event_id, team_id, line, kind, at, source, evidence, created_at) "
           "VALUES (?, ?, ?, ?, ?, 'gps', ?, ?)", e["id"], team["id"], line, kind, at, evidence[:2000], db.now())
    return True


@bp.route("/team/tsd/times", methods=["POST"])
def phone_times():
    """{times: [{line, at (clock seconds), evidence, out (a NEXTMIN out time the phone worked out without
    signal)}]}: what the phone recorded, sent whenever there's signal; sending twice is harmless."""
    from flask import jsonify
    team, e, data = _phone_request()
    if team is None:
        return data
    lines = _lines(e)
    got = data.get("times")
    if not isinstance(got, list):
        return jsonify(ok=False, error="Bad request."), 400
    saved = []
    for t in got[:200]:
        if not isinstance(t, dict) or t.get("line") not in lines:
            continue
        line, at = t["line"], _clock(t.get("at"))
        if at is None:
            continue
        ev = t.get("evidence")
        evidence = json.dumps(ev)[:2000] if isinstance(ev, (list, dict)) else ""
        kind = "cp" if lines[line] == "cp" else "arrive"
        _record(e, team, line, kind, at, evidence)
        out = t.get("out")
        if lines[line] == "nextmin" and isinstance(out, (int, float)) and out % 60 == 0 and 0 <= out < 2 * 86400:
            if not db.one("SELECT 1 FROM tsd_outs WHERE team_id = ? AND line = ?", team["id"], line):
                db.insert("tsd_outs", event_id=e["id"], team_id=team["id"], line=line, arrived=at, out=int(out),
                          source="phone", created_at=db.now())
        saved.append(line)
    return jsonify(ok=True, saved=saved)
