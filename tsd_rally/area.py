"""The event area: a north-south rectangle around an event's stops, widened by a margin on every side.

A team whose phone goes outside it is warned on the phone and flagged on the live board (design:
docs/design/live-events.md, Phase 6). Nothing is drawn: the rectangle is worked out from the stops
of the route version the event uses, so it follows them until the event is active and the route is
locked. Stored in the event's settings as {"area": {"on": bool, "margin_m": meters}}.
"""
import math
import time

from flask import Blueprint, abort, flash, redirect, request, url_for

import auth
import db
import positions
import units

bp = Blueprint("area", __name__)

MARGIN_M = units.MI                    # 1 mile past the outermost stops
MIN_MARGIN_M, MAX_MARGIN_M = units.MI / 4, units.MI * 10
M_PER_DEG = 111_320.0                  # meters per degree of latitude (and of longitude at the equator)
OUT_READINGS = 2                       # readings in a row outside (or back inside) before it counts
MAX_ACCURACY_M = 20                    # a reading's accuracy counts in its favor up to this


def rules(e):
    import live
    a = live.settings(e).get("area") or {}
    try:
        margin = float(a.get("margin_m", MARGIN_M))
    except (TypeError, ValueError):
        margin = MARGIN_M
    return {"on": bool(a.get("on")), "margin_m": min(MAX_MARGIN_M, max(MIN_MARGIN_M, margin))}


_cache = {}                            # (event id, version id) -> (time, points)


def forget(event_id=None):
    for k in [k for k in _cache if event_id is None or k[0] == event_id]:
        _cache.pop(k, None)


def points(e):
    """[(key, lat, lon)] for each of the event's stops that has a position. Cached for a minute, as
    checkins_auto.auto_stops is: phones post every 15 s, and a moved pin can wait that long."""
    k = (e["id"], e["route_version_id"])
    hit = _cache.get(k)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    out = _points(e)
    _cache[k] = (time.time(), out)
    return out


def _points(e):
    import run
    if run.route_of(e)["kind"] == "tsd":              # a TSD rally: its out points and checkpoints
        import measuring
        v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
        return [(c["n"], c["where"][0], c["where"][1]) for c in measuring.checkpoints(v["text"]) if c["where"]]
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    out = []
    for s in run.event_stops(e):
        k = s.key.upper()
        ref = positions.reference_point(pos.get(k), over.get(k), s)
        if ref is not None:
            out.append((k, ref[0], ref[1]))
    return out


def widen(inner, margin_m):
    """(south, west, north, east) widened by margin_m on every side."""
    s, w, n, ea = inner
    dlat = margin_m / M_PER_DEG
    dlon = margin_m / (M_PER_DEG * max(0.01, math.cos(math.radians((s + n) / 2))))
    return s - dlat, w - dlon, n + dlat, ea + dlon


def size_m(box):
    """(width, height) of a (south, west, north, east) box, in meters."""
    s, w, n, ea = box
    return (ea - w) * M_PER_DEG * math.cos(math.radians((s + n) / 2)), (n - s) * M_PER_DEG


def shape(e, margin_m=None, fresh=False):
    """The rectangle for this event whether it's on or not: {"inner", "outer", "width_m",
    "height_m", "n", "points"}, or None with fewer than two stops that have a position."""
    pts = _points(e) if fresh else points(e)
    if len(pts) < 2:
        return None
    inner = (min(p[1] for p in pts), min(p[2] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts))
    outer = widen(inner, rules(e)["margin_m"] if margin_m is None else margin_m)
    w, h = size_m(outer)
    return {"inner": inner, "outer": outer, "width_m": w, "height_m": h, "n": len(pts), "points": pts}


def of(e):
    """The event's area when it's turned on and can be worked out: (south, west, north, east), else None."""
    if not rules(e)["on"]:
        return None
    sh = shape(e)
    return sh["outer"] if sh else None


def past_edge_m(box, lat, lon):
    """How far a position is outside the box, in meters (0 inside)."""
    s, w, n, ea = box
    dy = max(s - lat, 0, lat - n) * M_PER_DEG
    dx = max(w - lon, 0, lon - ea) * M_PER_DEG * math.cos(math.radians(lat))
    return math.hypot(dx, dy)


def is_outside(box, lat, lon, accuracy_m=None):
    """Outside, allowing for the reading's accuracy (up to MAX_ACCURACY_M)."""
    acc = min(MAX_ACCURACY_M, accuracy_m or 0)
    return past_edge_m(box, lat, lon) > acc


def context(e, can_edit):
    """The Event area section on the event page."""
    import live
    import stages
    r = rules(e)
    u = live.units_of(e)
    unit, per = ("mi", units.MI) if u == "imperial" else ("km", 1000.0)
    sh = shape(e, fresh=True)
    return {"r": r, "shape": sh, "unit": unit, "margin": round(r["margin_m"] / per, 2), "per_unit": per,
            "min": round(MIN_MARGIN_M / per, 2), "max": round(MAX_MARGIN_M / per, 2),
            "width": units.fmt_distance(sh["width_m"], u) if sh else "", "height": units.fmt_distance(sh["height_m"], u) if sh else "",
            "editable": can_edit and stages.status(e) not in ("closed", "cancelled"),
            "stop_word": {"photo": "photo spot", "hunt": "question", "poker": "card stop", "markers": "marker",
                          "trail": "place", "tsd": "checkpoint"}.get(live.event_and_route(e["id"])[1]["kind"], "stop")}


@bp.route("/events/<int:eid>/area", methods=["POST"])
@auth.login_required
def save(eid):
    import json

    import live
    import stages
    e, _ = live.organizer_event(eid)
    if stages.status(e) in ("closed", "cancelled"):
        abort(403)
    f = request.form
    per = units.MI if live.units_of(e) == "imperial" else 1000.0
    s = live.settings(e)
    a = dict(s.get("area") or {})
    a["on"] = f.get("on") == "1"
    try:
        m = float((f.get("margin") or "").strip()) * per
        if not MIN_MARGIN_M - 1 <= m <= MAX_MARGIN_M + 1:
            raise ValueError
        a["margin_m"] = round(m, 1)
    except ValueError:
        flash(f"The margin must be from {round(MIN_MARGIN_M / per, 2):g} to {round(MAX_MARGIN_M / per, 2):g}; it wasn't changed.")
    if a["on"] and shape(e, fresh=True) is None:
        a["on"] = False
        flash("Give at least two stops a position to use an event area.")
    s["area"] = a
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    import checkins_auto
    checkins_auto.forget(eid)            # and the area's own cache
    flash("Event area saved." if a["on"] else "Event area off: teams aren't warned.")
    return redirect(url_for("events.event", eid=eid) + "#area")


# ---------------------------------------------------------------- when a team was outside

def periods(box, fixes):
    """[(start_ms, end_ms or None)]: the stretches a team was outside, from its fixes in time order.
    It leaves on the first of two readings in a row outside, and is back on the first of two in a row
    inside (OUT_READINGS), as the phone judges it, so one jumpy reading changes nothing."""
    out, run, run_start, start = [], 0, None, None
    for f in fixes:
        o = is_outside(box, f["lat"], f["lon"], f["accuracy_m"])
        if (start is None) == o:                     # a reading that would change the state
            run += 1
            run_start = f["at_ms"] if run == 1 else run_start
            if run >= OUT_READINGS:
                if start is None:
                    start = run_start
                else:
                    out.append((start, run_start))
                    start = None
                run = 0
        else:
            run = 0
    if start is not None:
        out.append((start, None))
    return out


RECENT_FIXES = 400                     # the board looks this far back (about 30 min at a fix every 5 s)


def _fixes(team_id, limit=None):
    sql = "SELECT at_ms, lat, lon, accuracy_m FROM track_fixes WHERE team_id = ? AND flagged = 0 ORDER BY at_ms DESC"
    rows = db.all(sql + (f" LIMIT {int(limit)}" if limit else ""), team_id)
    return list(reversed(rows))


def now_outside(box, team_id, now_ms):
    """Minutes the team has been outside, if it's outside now (from its latest positions), else None."""
    p = periods(box, _fixes(team_id, RECENT_FIXES))
    if p and p[-1][1] is None:
        return max(0, int((now_ms - p[-1][0]) / 60000))
    return None


def team_periods(e, team_id):
    """[(start_ms, end_ms or None)] over the whole event, for the team's page; [] without an area."""
    box = of(e)
    return periods(box, _fixes(team_id)) if box else []


@bp.app_template_global("area_periods")
def area_periods(e, team_id):
    """For a team's page: [{"from", "to"}] as ISO times (to is None while still outside)."""
    from datetime import datetime, timezone

    def iso(ms):
        return None if ms is None else datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [{"from": iso(a), "to": iso(b)} for a, b in team_periods(e, team_id)]
