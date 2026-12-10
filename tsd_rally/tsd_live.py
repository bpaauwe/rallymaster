"""A TSD event's timing (1.3.0; docs/design/live-events.md, Phase 9): Richta, as before, or Car Rallys, where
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
    """'app' when Car Rallys times the event, else 'richta' (every TSD event before 1.3.0)."""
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
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    return measuring.checkpoints(v["text"]) if v else []


def active_blocks(e):
    """Why a TSD event timed by Car Rallys can't go active yet: [problem]."""
    problems = []
    cs = controls(e)
    missing = [c["n"] for c in cs if not c["where"]]
    if not any(c["kind"] != "outpoint" for c in cs):
        problems.append("The route has no checkpoints to time.")
    if missing:
        problems.append(f"{', '.join(missing)} {'has' if len(missing) == 1 else 'have'} no position. "
                        f"Add {'it' if len(missing) == 1 else 'them'} on the route's Checkpoints page, or with Measure on a phone.")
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
            "can_switch": st not in ("closed", "cancelled"), "classes": classes(e["club_id"]),
            "club": db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"]),
            "blocks": active_blocks(e) if timing(e) == "app" and st in ("draft", "open") else []}


def _number(f, name, lo, hi, default):
    try:
        v = float(f.get(name))
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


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
        if to == timing(e):
            return back
        s["timing"] = to
        db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
        flash("Timing is by Car Rallys now: teams join on their phones, which time each car at the checkpoints."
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
    segments, _ = tsd_timing.timed_route(routeinfo.split_header(v["text"])[1])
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
                   "clock": (first.out_time + car * 60) if first.out_kind == "tod" else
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
    return {"car": car, "sections": sections, "times": times, "outs": outs,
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
    segments, _ = tsd_timing.timed_route(routeinfo.split_header(v["text"])[1])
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
