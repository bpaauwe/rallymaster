"""Checkpoint positions report for a TSD event timed by CarRallys (tsd_live.py): how close the teams'
phones passed each checkpoint's position, so an organizer can tell one that's set in the wrong place
and move it before the next running.

A phone times a checkpoint where the car came closest to its position, and sends the GPS readings either
side of that moment as evidence (static/tsd-run.js). From those this works out each car's closest point;
then, for each control: how many passed, the typical distance, which way they passed (east and north of
the set position, as medians, so one bad reading doesn't move it), the farthest, the times set by hand,
and the teams with no time there though they have one further on (their phone missed it). A control
whose cars passed well off its position is flagged, with a suggested spot where they actually passed;
its route's editors can save that as the control's adjusted pin, a change on the Checkpoints page.

  /events/<eid>/tsd/positions                      the report (organizers); ?teams=prerun: pre-run teams only
  /events/<eid>/tsd/positions/<line>/pin   POST    save the suggested spot as the control's adjusted pin
"""
import json
import math
import statistics

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import perms

bp = Blueprint("tsd_report", __name__)

OFF_M = 25            # cars typically passing this far from the position: flag it
MIN_PASSES = 2        # ...with at least this many passes to go on


def _xy(origin, p):
    """Meters east and north of `origin` (flat earth, fine at these distances)."""
    kx = math.cos(math.radians(origin[0])) * 111320
    return ((p[1] - origin[1]) * kx, (p[0] - origin[0]) * 110540)


def _latlon(origin, x, y):
    kx = math.cos(math.radians(origin[0])) * 111320
    return (origin[0] + y / 110540, origin[1] + x / kx)


def closest(where, evidence):
    """The car's closest point to `where` from a time's evidence ([[lat, lon, ms], ...]): (east, north)
    meters, or None when there's nothing usable."""
    pts = [e for e in evidence if isinstance(e, (list, tuple)) and len(e) >= 2
           and all(isinstance(v, (int, float)) for v in e[:2])] if isinstance(evidence, list) else []
    if not pts:
        return None
    if len(pts) == 1:
        return _xy(where, pts[0])
    a, b = _xy(where, pts[0]), _xy(where, pts[1])
    vx, vy = b[0] - a[0], b[1] - a[1]
    n = vx * vx + vy * vy
    t = max(0.0, min(1.0, -(a[0] * vx + a[1] * vy) / n)) if n else 0.0
    return (a[0] + t * vx, a[1] + t * vy)


COMPASS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")


def compass(x, y):
    deg = (math.degrees(math.atan2(x, y)) + 360) % 360
    return COMPASS[int((deg + 22.5) // 45) % 8]


def feet(m):
    return f"{round(m * 3.28084 / 5) * 5:.0f} ft"


def report(e, only_prerun=False):
    """[{line, n, kind, instruction, where, radius_m, passes: [{team, x, y, d, prerun}], hand, missed,
    no_time: [team names], median_d, far_d, off: (x, y) or None, off_text, suggested, flag}], and a
    summary {teams, times, flagged}."""
    import tsd_checkpoints
    import tsd_live
    controls = tsd_live.controls(e)
    teams = {t["id"]: t for t in db.all("SELECT * FROM teams WHERE event_id = ?", e["id"])}
    if only_prerun:
        teams = {k: t for k, t in teams.items() if t["prerun"]}
    rows = [r for r in db.all("SELECT * FROM tsd_times WHERE event_id = ? ORDER BY line", e["id"]) if r["team_id"] in teams]
    by_line = {}
    for r in rows:
        by_line.setdefault(r["line"], []).append(r)
    last_line = {}                                  # the furthest control each team has a time for
    for r in rows:
        last_line[r["team_id"]] = max(last_line.get(r["team_id"], 0), r["line"])
    out = []
    for c in controls:
        here = by_line.get(c["line"], [])
        radius_m = (c["radius_ft"] or tsd_checkpoints.DEFAULT_RADIUS_FT) * 0.3048
        item = {"line": c["line"], "n": c["n"], "kind": c["kind"], "instruction": c["instruction"], "where": c["where"],
                "radius_m": radius_m, "passes": [], "hand": 0, "missed": 0, "no_time": [], "median_d": None,
                "far_d": None, "off": None, "off_text": "", "suggested": None, "flag": ""}
        seen = set()
        for r in here:
            seen.add(r["team_id"])
            if r["source"] == "hand":
                item["hand" if r["at"] is not None else "missed"] += 1
                continue
            try:
                ev = json.loads(r["evidence"]) if r["evidence"] else []
            except ValueError:
                ev = []
            p = closest(c["where"], ev) if c["where"] else None
            if p is None:
                continue
            t = teams[r["team_id"]]
            item["passes"].append({"team": t["name"], "car": t["car_no"], "x": p[0], "y": p[1],
                                   "d": math.hypot(*p), "prerun": bool(t["prerun"])})
        # a team with a time further on but none here: its phone missed this checkpoint (an out point's
        # arrival is only sent once the car waits near it, so a missing one says nothing)
        if c["kind"] != "outpoint":
            item["no_time"] = sorted((teams[tid]["name"] for tid, ln in last_line.items()
                                      if ln > c["line"] and tid not in seen), key=str.lower)
        ps = item["passes"]
        if ps:
            item["median_d"] = statistics.median(p["d"] for p in ps)
            item["far_d"] = max(p["d"] for p in ps)
            ox, oy = statistics.median(p["x"] for p in ps), statistics.median(p["y"] for p in ps)
            off = math.hypot(ox, oy)
            item["off"] = (ox, oy)
            item["off_text"] = "right at the position" if off < 5 else f"{feet(off)} {compass(ox, oy)} of the position"
            if len(ps) >= MIN_PASSES and off >= OFF_M:
                item["flag"] = "off"
                item["suggested"] = list(_latlon(c["where"], ox, oy))
        if not item["flag"] and item["no_time"] and ps:
            item["flag"] = "missed"
        out.append(item)
    summary = {"teams": len({r["team_id"] for r in rows}), "times": len(rows),
               "flagged": sum(1 for x in out if x["flag"]), "controls": len(out)}
    return out, summary


def _event(eid):
    import events
    e = events.get_event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(404)
    return e


@bp.route("/events/<int:eid>/tsd/positions")
@auth.login_required
def page(eid):
    import tsd_live
    e = _event(eid)
    route = db.one("SELECT r.* FROM routes r JOIN route_versions v ON v.route_id = r.id WHERE v.id = ?", e["route_version_id"])
    if route is None or route["kind"] != "tsd" or tsd_live.timing(e) != "app":
        abort(404)
    has_prerun = bool(db.one("SELECT 1 FROM teams WHERE event_id = ? AND prerun = 1", eid))
    only = request.args.get("teams") == "prerun" and has_prerun
    items, summary = report(e, only)
    can_pin = perms.can_edit_route(route, g.user) and e["route_version_id"] == route["current_version_id"]
    return render_template("tsd_positions.html", e=e, route=route, items=items, summary=summary, only_prerun=only,
                           has_prerun=has_prerun, can_pin=can_pin, feet=feet, off_m=OFF_M)


@bp.route("/events/<int:eid>/tsd/positions/<int:line>/pin", methods=["POST"])
@auth.login_required
def pin(eid, line):
    """Save the suggested spot as the control's adjusted pin: a change on the route's Checkpoints page,
    kept until an editor saves a version there (its captured position stays)."""
    import tsd_checkpoints
    e = _event(eid)
    route = db.one("SELECT r.* FROM routes r JOIN route_versions v ON v.route_id = r.id WHERE v.id = ?", e["route_version_id"])
    if not perms.can_edit_route(route, g.user) or e["route_version_id"] != route["current_version_id"]:
        abort(403)
    items, _ = report(e, request.form.get("teams") == "prerun")
    it = next((x for x in items if x["line"] == line), None)
    c = next((x for x in tsd_checkpoints.controls_now(route) if x["line"] == line), None)
    if it is None or c is None or not it["suggested"]:
        abort(404)
    values = dict(c["v"], adj_lat=round(it["suggested"][0], 6), adj_lon=round(it["suggested"][1], 6))
    db.run("INSERT INTO tsd_cp_drafts (route_id, line, base_version_id, values_json, updated_by, updated_at) "
           "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (route_id, line) DO UPDATE SET base_version_id = excluded.base_version_id, "
           "values_json = excluded.values_json, updated_by = excluded.updated_by, updated_at = excluded.updated_at",
           route["id"], line, route["current_version_id"], json.dumps(values), g.user["id"], db.now())
    flash(f"{it['n']}'s pin is moved to where the cars passed, as a change on the Checkpoints page. "
          "Save version there to use it in an event.")
    return redirect(url_for("tsd_report.page", eid=eid, **({"teams": "prerun"} if request.form.get("teams") == "prerun" else {}))
                    + f"#cp{line}")
