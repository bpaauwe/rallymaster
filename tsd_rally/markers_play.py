"""Course marker rallies on the day: a marker found becomes an award with its points, and the team's
phone shows each marker found (its name and message), and its points only when the event says so.

- award() records the marker for the team, once (awards is unique on team and stop), with its points
  (awards.points) and its name and message as they were (value_json), so later edits to the route
  don't change what a team found.
- The event's marker rules (settings "markers"): show points to teams with the results (default) or
  as they're found; exact ties broken by fewer off-course markers, then shared (default), or shared.
- Organizers award a marker by hand (a staff check-in with a reason) or remove one found by mistake
  (award_removals keeps what it was and why; the automatic check-in stays, so it isn't found again).
- standings() and trap_report() are the results; overlaps() and prerun_traps() are the warnings for
  markers a car can find together, and for traps the pre-run found.

Design: docs/design/live-events.md, "Phase 4".
"""
import json
import uuid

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


# ---------------------------------------------------------------- by hand

def _ref(e, key):
    """Where the marker is (lat, lon) for a check-in made by hand, or (0, 0) if it has no position."""
    import checkins_auto
    st = next((x for x in checkins_auto.auto_stops(e) if x.key == key), None)
    return (st.lat, st.lon) if st else (0.0, 0.0)


def award_by_hand(e, team, key, user_id, reason):
    """An organizer awards the team marker `key`, with a reason. Returns the award, or None if the
    team already has it."""
    key = key.upper()
    if db.one("SELECT 1 FROM awards WHERE team_id = ? AND stop_key = ?", team["id"], key):
        return None
    lat, lon = _ref(e, key)
    now = db.now()
    cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, source, client_ts, server_ts, client_uuid, "
                 "recorded_by, note) VALUES (?, ?, ?, ?, ?, 'staff', ?, ?, ?, ?, ?)",
                 e["id"], team["id"], key, lat, lon, now.replace(" ", "T") + "Z", now, f"staff-{uuid.uuid4()}", user_id,
                 f"by hand: {reason}"[:200])
    return award(e, team, key, cid)


def remove(e, team, key, user_id, reason):
    """Take marker `key` away from the team, keeping what it was and why. True if it had it."""
    key = key.upper()
    a = db.one("SELECT * FROM awards WHERE team_id = ? AND stop_key = ?", team["id"], key)
    if a is None:
        return False
    db.run("INSERT INTO award_removals (event_id, team_id, stop_key, points, reason, by_user, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
           e["id"], team["id"], key, a["points"], reason[:200], user_id, db.now())
    db.run("DELETE FROM awards WHERE id = ?", a["id"])
    c = db.one("SELECT * FROM checkins WHERE id = ?", a["checkin_id"])
    if c is not None and c["source"] == "staff":            # an award by hand taken back: nothing to keep
        db.run("DELETE FROM checkins WHERE id = ?", c["id"])
    return True


def removals(team_id):
    """{key: the newest removal} for the team."""
    out = {}
    for r in db.all("SELECT r.*, u.name AS by_name FROM award_removals r LEFT JOIN users u ON u.id = r.by_user "
                    "WHERE r.team_id = ? ORDER BY r.at, r.id", team_id):
        out[r["stop_key"]] = r
    return out


# ---------------------------------------------------------------- results

def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _found_by_team(e):
    out = {}
    for a in db.all("SELECT team_id, stop_key, points FROM awards WHERE event_id = ? ORDER BY id", e["id"]):
        out.setdefault(a["team_id"], {})[a["stop_key"]] = _num(a["points"]) or 0
    return out


def standings(e):
    """{"rows": [...], "rule": "fewer_off"|"share", "markers": [Stop]}. Each row: team, total, on, off,
    msg (counts of markers found by kind), found ({key: points}), place, place_label, broken (its
    place was decided by fewer off-course markers)."""
    rule = rules(e)["ties"]
    found = _found_by_team(e)
    rows = []
    for t in live.teams_of(e["id"]):
        mine = found.get(t["id"], {})
        rows.append({"team": t, "found": mine, "total": sum(mine.values()),
                     "on": sum(1 for p in mine.values() if p > 0), "off": sum(1 for p in mine.values() if p < 0),
                     "msg": sum(1 for p in mine.values() if p == 0)})
    key = (lambda r: (-r["total"], r["off"])) if rule == "fewer_off" else (lambda r: (-r["total"],))
    rows.sort(key=lambda r: key(r) + (r["team"]["car_no"] is None, r["team"]["car_no"] or 0, r["team"]["name"].lower()))
    i = 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and key(rows[j + 1]) == key(rows[i]):
            j += 1
        for r in rows[i:j + 1]:
            r.update(place=i + 1, place_label=_ordinal(i + 1) if i == j else f"{i + 1}=",
                     broken=rule == "fewer_off" and any(x["total"] == r["total"] and x["off"] != r["off"] for x in rows))
        i = j + 1
    return {"rows": rows, "rule": rule, "markers": marker_stops(e)}


def trap_report(e, d=None):
    """{"traps": [{name, markers: [(key, name)], teams: [(row, [keys])]}], "missed": [{key, name,
    teams: [row]}]}. Traps are off-course markers grouped by trap name (branch), or each on its own;
    missed are on-course markers and the teams taking part (phones joined, or a marker found) that
    didn't find them."""
    d = d or standings(e)
    traps = {}
    for st in d["markers"]:
        if (st.points or 0) < 0:
            traps.setdefault(st.branch or st.key.upper(), []).append(st)
    out = []
    for name, sts in traps.items():
        keys = [x.key.upper() for x in sts]
        caught = [(r, [k for k in keys if k in r["found"]]) for r in d["rows"]]
        out.append({"name": name if len(sts) > 1 or sts[0].branch else (sts[0].text or name), "markers": [(x.key.upper(), x.text or x.key.upper()) for x in sts],
                    "teams": [(r, ks) for r, ks in caught if ks]})
    missed = []
    for st in d["markers"]:
        if (st.points or 0) > 0:
            k = st.key.upper()
            missed.append({"key": k, "name": st.text or k,
                           "teams": [r for r in d["rows"] if (r["team"]["joined_at"] is not None or r["found"]) and k not in r["found"]]})
    return {"traps": out, "missed": missed}


def team_place(e, team):
    return next((r for r in standings(e)["rows"] if r["team"]["id"] == team["id"]), None)


# ---------------------------------------------------------------- warnings

def _angle(a, b):
    return abs((a - b + 180) % 360 - 180)


def overlaps(items):
    """Pairs of markers a car can find together: their rings overlap, and their directions don't
    rule it out (both set and more than 120 degrees apart: no direction of travel is within 60 of
    both). items: [{key, name, lat, lon, radius_m, direction}]; returns [(a, b)]."""
    import photo_scoring as geo
    out = []
    placed = [x for x in items if x.get("lat") is not None]
    for i, a in enumerate(placed):
        for b in placed[i + 1:]:
            if geo.haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]) >= a["radius_m"] + b["radius_m"]:
                continue
            if a["direction"] is not None and b["direction"] is not None \
                    and _angle(a["direction"], b["direction"]) > 2 * fmt.DIR_TOLERANCE:
                continue
            out.append((a, b))
    return out


def overlap_text(a, b):
    return (f"{a['name']} and {b['name']} can both be found on one pass. "
            "Give them opposite directions or move them apart.")


def event_overlaps(e):
    import checkins_auto
    names = {s.key.upper(): s.text or s.key.upper() for s in marker_stops(e)}
    return overlaps([{"key": x.key, "name": names.get(x.key, x.key), "lat": x.lat, "lon": x.lon, "radius_m": x.radius,
                      "direction": x.direction} for x in checkins_auto.auto_stops(e) if x.kind == "marker"])


def prerun_traps(event_ids):
    """Off-course markers that pre-run teams found, in these events: [{key, name, teams: [label]}]."""
    if not event_ids:
        return []
    marks = ",".join("?" * len(event_ids))
    out = {}
    for a in db.all(f"SELECT a.stop_key, a.value_json, t.name, t.car_no FROM awards a JOIN teams t ON t.id = a.team_id "
                    f"WHERE a.event_id IN ({marks}) AND t.prerun = 1 AND a.points < 0 ORDER BY a.id", *event_ids):
        v = json.loads(a["value_json"])
        w = out.setdefault(a["stop_key"], {"key": a["stop_key"], "name": v.get("name") or a["stop_key"], "teams": []})
        label = f"Car {a['car_no']}" if a["car_no"] is not None else a["name"]
        if label not in w["teams"]:
            w["teams"].append(label)
    return list(out.values())


def prerun_text(w):
    return (f"The pre-run found {w['name']}, an off-course marker. "
            "Make its radius smaller or give it a direction.")
