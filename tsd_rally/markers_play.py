"""Course marker rallies on the day: a marker found becomes an award with its points, and the team's
phone shows each marker found (its name and message), and its points only when the event says so.

- award() records the marker for the team, once (awards is unique on team and stop), with its points
  (awards.points) and its name and message as they were (value_json), so later edits to the route
  don't change what a team found.
- The event's marker rules (settings "markers"): show points to teams with the results (default) or
  as they're found; exact ties broken by fewer off-course markers, then shared (default), or shared.

Design: docs/design/live-events.md, "Phase 4".
"""
import json

import db
import live
import stages
import stops as fmt

SHOW = {"results": "With the results", "found": "As they're found"}
TIES = {"fewer_off": "Fewer off-course markers first, then share the place", "share": "Share the place"}
DEFAULTS = {"show": "results", "ties": "fewer_off"}


def rules(e):
    r = dict(DEFAULTS)
    got = live.settings(e).get("markers")
    if isinstance(got, dict):
        r.update({k: v for k, v in got.items() if k in DEFAULTS})
    if r["show"] not in SHOW:
        r["show"] = "results"
    if r["ties"] not in TIES:
        r["ties"] = "fewer_off"
    return r


def marker_stops(e):
    """The event's markers in route order (Stop objects)."""
    import run
    return [s for s in run.event_stops(e) if s.kind == "marker"]


def award(e, team, key, checkin_id):
    """The team found marker `key` (its check-in is checkin_id). Returns the award, or None if it had
    already found it."""
    key = key.upper()
    s = next((x for x in marker_stops(e) if x.key.upper() == key), None)
    pts = (s.points if s is not None and s.points is not None else fmt.MARKER_POINTS)
    value = {"name": (s.text if s else "") or key, "message": s.details if s else ""}
    con = db.get()
    try:
        aid = con.execute("INSERT INTO awards (event_id, team_id, stop_key, checkin_id, value_json, points, created_at) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (e["id"], team["id"], key, checkin_id, json.dumps(value), pts, db.now())).lastrowid
        con.commit()
    except Exception as x:                       # already found (another request got there first)
        con.rollback()
        if "UNIQUE" in str(x):
            return None
        raise
    return {"id": aid, "stop_key": key, "kind": "marker", "points": _num(pts), **value}


def points_shown(e):
    """Do teams see points now?"""
    return rules(e)["show"] == "found" or stages.results_public(e)


def as_phone_sees(e, a):
    """An award as the team's phone shows it: name, message, and points only when they're shown."""
    return {"id": a["id"], "kind": "marker", "title": a.get("name") or a["stop_key"], "message": a.get("message") or "",
            "points": _num(a["points"]) if points_shown(e) else None}


def found(e, team):
    """The markers a team has found, newest first: [{id, key, name, message, points, at}]. `at` is when
    the car passed it (the phone's time), as ISO UTC."""
    out = []
    for a in db.all("SELECT a.*, c.client_ts, c.server_ts FROM awards a JOIN checkins c ON c.id = a.checkin_id "
                    "WHERE a.team_id = ? ORDER BY COALESCE(c.client_ts, c.server_ts) DESC, a.id DESC", team["id"]):
        v = json.loads(a["value_json"])
        out.append({"id": a["id"], "key": a["stop_key"], "name": v.get("name") or a["stop_key"], "message": v.get("message", ""),
                    "points": _num(a["points"]), "at": a["client_ts"] or a["server_ts"]})
    return out


def _num(p):
    """Points as stored (a REAL column): whole numbers as int, so 5.0 shows as 5."""
    return int(p) if p is not None and float(p).is_integer() else p


def team_view(e, team):
    """What the team's phone shows: markers found (with points only when shown) and, when shown, the
    total so far."""
    show = points_shown(e)
    got = found(e, team)
    return {"found": [dict(f, points=f["points"] if show else None) for f in got], "n": len(got), "show_points": show,
            "total": sum(f["points"] or 0 for f in got) if show else None}
