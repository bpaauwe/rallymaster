"""Clue trails on the day (design: docs/design/live-events.md, Phase 5): a team's trail.

- A team **starts** (trail_teams.started_at) and gets its **order**: the start, the places between
  in the event's order (the same for all, rotated so teams spread out, or shuffled), and the finish.
  The order is fixed when the team starts.
- Its **current place** is the first in its order not yet found. Only the current place can be found.
- **We've found it** (claim): the phone sends where it is; the place counts if the phone is within
  its radius (allowing for the reading's accuracy, up to 20 m). A place with a check question asks
  it there, and counts once it's answered right. Away from the place, the answer is only "Not here
  yet", never how far.
- **Automatic** places are found from the phone's track, as course markers are (checkins_auto.py),
  but only the team's current place.
- A place found is a check-in and an award (points: the place's, none for the start and finish).
  Finding the finish ends the trail.
- **Lost? Show us the way to the finish** ends the trail too (end_reason 'lost'): the places found
  still count.
- **Help** (trail_help): a place's hint, or the place shown on a map, costs some of its points when
  it's found (2 and 6 by default), never all of them: a place found with help earns at least 1.
- **Results**: most points wins and exact ties share the place; or, with no points, who found what.
  The place summary shows how many teams found each place, how long it took them and the help used.
- Organizers can mark a place found by hand (a staff check-in, with a reason) or take a find back.
- The event's rules (settings "trail"): order, scoring (points or none), what help costs and whether
  each is offered, whether teams can ask the way to the finish, and an optional time of day to head
  to the finish.
"""
import json
import random
from uuid import uuid4
import re
import sqlite3

import db
import live
import positions
import stops as fmt

ORDERS = {"same": "The same for every team, as listed", "rotated": "Rotated: each team starts at a different place and goes round",
          "shuffled": "Shuffled: each team gets its own random order"}
DEFAULTS = {"order": "rotated", "lost": True, "head_at": "", "scoring": "points", "hints": True, "maps": True,
            "hint_cost": 2, "map_cost": 6}
SCORING = {"points": "Points: each place found earns its points; help costs some of them, never all",
           "none": "No points: just for fun; results list who found what"}
HELP = {"hint": "hint", "map": "map"}
STUCK_MIN = 30                     # the board flags a team this long on one clue
ACCURACY_ALLOWANCE_M = 20          # a claim's reading may be this far off and still count
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def rules(e):
    r = dict(DEFAULTS)
    saved = live.settings(e).get("trail")
    if isinstance(saved, dict):
        if saved.get("order") in ORDERS:
            r["order"] = saved["order"]
        if isinstance(saved.get("lost"), bool):
            r["lost"] = saved["lost"]
        if isinstance(saved.get("head_at"), str) and (not saved["head_at"] or TIME_RE.match(saved["head_at"])):
            r["head_at"] = saved["head_at"]
        if saved.get("scoring") in SCORING:
            r["scoring"] = saved["scoring"]
        for k in ("hints", "maps"):
            if isinstance(saved.get(k), bool):
                r[k] = saved[k]
        for k in ("hint_cost", "map_cost"):
            if isinstance(saved.get(k), int) and 0 <= saved[k] <= 100:
                r[k] = saved[k]
    return r


def help_used(team_id):
    """{KEY: {"hint", "map"}} of the help this team used."""
    out = {}
    for h in db.all("SELECT stop_key, kind FROM trail_help WHERE team_id = ?", team_id):
        out.setdefault(h["stop_key"], set()).add(h["kind"])
    return out


def worth(e, stop, used):
    """What a place earns when found with this help: its points less the help, never below 1."""
    pts = stop.points or fmt.PLACE_POINTS
    r = rules(e)
    cost = (r["hint_cost"] if "hint" in used else 0) + (r["map_cost"] if "map" in used else 0)
    return max(min(1, pts), pts - cost)


def ask_help(e, team, kind):
    """The team's current place's hint ({"hint": text}) or position ({"lat", "lon"}), recording that
    it was used. None if it isn't offered."""
    r = rules(e)
    v = view(e, team)
    cur = v["current"]
    if cur is None or kind not in HELP or not r["hints" if kind == "hint" else "maps"]:
        return None
    if kind == "hint" and not cur.hint:
        return None
    if cur is v["order"][-1] and kind == "map":          # the finish: the way there is Lost?, not a map
        return None
    ref = ref_of(e, cur.key.upper()) if kind == "map" else None
    if kind == "map" and ref is None:
        return None
    db.run("INSERT OR IGNORE INTO trail_help (team_id, stop_key, kind, at) VALUES (?, ?, ?, ?)",
           team["id"], cur.key.upper(), kind, db.now())
    return {"hint": cur.hint} if kind == "hint" else {"lat": ref[0], "lon": ref[1]}


def places(e):
    """The route's places, in the route's order: the first is the start, the last the finish."""
    import run
    return [s for s in run.event_stops(e) if s.kind == "place"]


def state(team_id):
    return db.one("SELECT * FROM trail_teams WHERE team_id = ?", team_id)


def _order(e, team, keys):
    """The team's order of keys: start, the middle in the event's order, finish."""
    if len(keys) <= 2:
        return list(keys)
    mid, rule = list(keys[1:-1]), rules(e)["order"]
    if rule == "rotated":
        ids = [t["id"] for t in db.all("SELECT id FROM teams WHERE event_id = ? ORDER BY id", e["id"])]
        k = ids.index(team["id"]) % len(mid) if team["id"] in ids else 0
        mid = mid[k:] + mid[:k]
    elif rule == "shuffled":
        random.Random(f"{e['id']}:{team['id']}").shuffle(mid)
    return [keys[0]] + mid + [keys[-1]]


def start(e, team):
    """Start the team's trail (once); returns its state."""
    st = state(team["id"])
    if st is None:
        keys = [s.key.upper() for s in places(e)]
        try:
            db.run("INSERT INTO trail_teams (team_id, event_id, order_json, started_at) VALUES (?, ?, ?, ?)",
                   team["id"], e["id"], json.dumps(_order(e, team, keys)), db.now())
        except sqlite3.IntegrityError:          # started from another phone a moment ago
            pass
        st = state(team["id"])
    return st


def found_keys(team_id):
    """{KEY: award row} of the places this team has found."""
    return {a["stop_key"]: a for a in db.all("SELECT * FROM awards WHERE team_id = ?", team_id)}


def ref_of(e, key):
    """(lat, lon) of a place for this event, or None."""
    s = next((x for x in places(e) if x.key.upper() == key), None)
    if s is None:
        return None
    row = db.one("SELECT * FROM route_stops WHERE route_version_id = ? AND stop_key = ?", e["route_version_id"], key)
    over = positions.overrides(e["id"]).get(key)
    return positions.reference_point(row, over, s)


def radius_of(stop):
    return stop.radius_m if stop.radius_m is not None else fmt.PLACE_RADIUS_M


def view(e, team):
    """What the team's phone shows: {started, ended, reason, order [Stop], found {KEY: award},
    current (Stop or None), n_found, n_places (between the start and the finish), points, finish
    (Stop), finish_ref (lat, lon), rules}."""
    ps = places(e)
    by_key = {s.key.upper(): s for s in ps}
    st = state(team["id"])
    found = found_keys(team["id"]) if st else {}
    order = [by_key[k] for k in json.loads(st["order_json"]) if k in by_key] if st else ps
    order += [s for s in ps if s not in order and st is not None]      # a place added after the start: at the end
    if st is not None and ps and order[-1] is not ps[-1]:                # keep the finish last
        order = [s for s in order if s is not ps[-1]] + [ps[-1]]
    current = None
    if st is not None and not st["ended_at"]:
        current = next((s for s in order[1:] if s.key.upper() not in found), None)
    middle = [s for s in order[1:-1]]
    return {"started": st is not None, "started_at": st["started_at"] if st else None, "ended": bool(st and st["ended_at"]),
            "reason": st["end_reason"] if st else None, "order": order, "found": found, "current": current,
            "n_found": sum(1 for s in middle if s.key.upper() in found), "n_places": len(middle),
            "index": (order.index(current) if current is not None else len(order)),
            "points": sum(int(a["points"] or 0) for a in found.values()),
            "help": help_used(team["id"]) if st else {},
            "start": ps[0] if ps else None, "finish": ps[-1] if len(ps) > 1 else None,
            "finish_ref": ref_of(e, ps[-1].key.upper()) if len(ps) > 1 else None, "rules": rules(e)}


def normalize(text):
    return " ".join(re.sub(r"[^\w\s.-]", " ", (text or "").lower()).split())


def answer_ok(stop, answer):
    """Does the answer match one of the check question's answers? Case, spaces and punctuation
    don't matter, and numbers match as numbers (1831 = 1,831 = 1831.0)."""
    got = normalize(answer)
    if not got:
        return False
    for a in stop.answers:
        want = normalize(a)
        if got == want:
            return True
        try:
            if float(re.sub(r"[\s,]", "", got)) == float(re.sub(r"[\s,]", "", want)):
                return True
        except ValueError:
            pass
    return False


def _record(e, team, stop, cid, order):
    """A place found: its award (points: none for the start and the finish; less the help used),
    and the end of the trail at the finish. Returns the award row id, or None if it was already found."""
    key = stop.key.upper()
    used = help_used(team["id"]).get(key, set())
    pts = 0 if key in (order[0].key.upper(), order[-1].key.upper()) else worth(e, stop, used)
    try:
        aid = db.run("INSERT INTO awards (event_id, team_id, stop_key, checkin_id, points, value_json, created_at) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)", e["id"], team["id"], key, cid, pts,
                     json.dumps({"name": stop.text, "help": sorted(used)}), db.now())
    except sqlite3.IntegrityError:
        return None
    if key == order[-1].key.upper():
        db.run("UPDATE trail_teams SET ended_at = ?, end_reason = 'finish' WHERE team_id = ? AND ended_at IS NULL",
               db.now(), team["id"])
    return aid


def claim(e, team, lat, lon, acc, answer, client_ts, uuid, key=None):
    """We've found it. Returns {"status": "found" | "question" | "wrong" | "not_here" | "none",
    ...}: the question to ask when the place has one and no right answer came with the claim."""
    v = view(e, team)
    cur = v["current"]
    if cur is None or (key and key.upper() != cur.key.upper()):
        return {"status": "none"}
    ref = ref_of(e, cur.key.upper())
    if ref is None:
        return {"status": "not_here"}
    d = fmt_distance_m(lat, lon, ref[0], ref[1])
    allowance = min(acc or 0, ACCURACY_ALLOWANCE_M)
    if d - allowance > radius_of(cur):
        return {"status": "not_here"}
    if cur.check:
        if answer is None:
            return {"status": "question", "question": cur.check}
        if not answer_ok(cur, answer):
            return {"status": "wrong", "question": cur.check}
    try:
        cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, accuracy_m, n_samples, source, client_ts, "
                     "server_ts, client_uuid, note) VALUES (?, ?, ?, ?, ?, ?, 1, 'mark', ?, ?, ?, ?)",
                     e["id"], team["id"], cur.key.upper(), lat, lon, acc, client_ts, db.now(), uuid,
                     f"within {round(d)} m" + (" · answered" if cur.check else ""))
    except sqlite3.IntegrityError:              # this claim was sent before
        return {"status": "found", "key": cur.key.upper()}
    _record(e, team, cur, cid, v["order"])
    return {"status": "found", "key": cur.key.upper()}


def fmt_distance_m(lat1, lon1, lat2, lon2):
    import checkins_auto
    return checkins_auto.distance_m(lat1, lon1, lat2, lon2)


def auto_targets(e, team, stops_):
    """Of the event's automatic stops, the one this team may find now: its current place, if that's
    automatic."""
    v = view(e, team)
    cur = v["current"]
    if cur is None or (cur.found or "button") != "auto":
        return []
    return [s for s in stops_ if s.key == cur.key.upper()]


def auto_found(e, team, key, cid):
    """An automatic place found from the track: its award, as the phone sees it, or None."""
    v = view(e, team)
    cur = v["current"]
    if cur is None or cur.key.upper() != key:
        return None
    aid = _record(e, team, cur, cid, v["order"])
    if aid is None:
        return None
    return {"id": aid, "stop_key": key, "kind": "place", "name": cur.text}


def lost(e, team):
    """Lost? Show us the way to the finish: the trail ends; the places found count."""
    if not rules(e)["lost"]:
        return False
    st = start(e, team)
    if st["ended_at"]:
        return True
    db.run("UPDATE trail_teams SET ended_at = ?, end_reason = 'lost' WHERE team_id = ? AND ended_at IS NULL",
           db.now(), team["id"])
    return True


def clear(team_ids):
    """A pre-run team's trail, cleared when the event starts (stages.py)."""
    if team_ids:
        marks = ",".join("?" * len(team_ids))
        db.run(f"DELETE FROM trail_teams WHERE team_id IN ({marks})", *team_ids)
        db.run(f"DELETE FROM trail_help WHERE team_id IN ({marks})", *team_ids)


# ---------------------------------------------------------------- by hand

def mark_found(e, team, key, user_id, reason):
    """An organizer marks a place found for the team, with a reason (a staff check-in). The team's
    trail starts if it hadn't. Returns the award id, or None if it was already found."""
    v = view(e, team)
    if not v["started"]:
        start(e, team)
        v = view(e, team)
    stop = next((s for s in v["order"] if s.key.upper() == key), None)
    if stop is None or key in v["found"] or stop is v["order"][0]:
        return None
    ref = ref_of(e, key) or (0.0, 0.0)
    now = db.now()
    cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, source, client_ts, server_ts, client_uuid, "
                 "recorded_by, note) VALUES (?, ?, ?, ?, ?, 'staff', ?, ?, ?, ?, ?)",
                 e["id"], team["id"], key, ref[0], ref[1], now.replace(" ", "T") + "Z", now, f"staff-{uuid4()}", user_id,
                 f"by hand: {reason}"[:200])
    return _record(e, team, stop, cid, v["order"])


def unmark(e, team, key):
    """Take a find back (one marked by mistake). Reopens the trail if it was the finish."""
    a = db.one("SELECT * FROM awards WHERE team_id = ? AND stop_key = ?", team["id"], key)
    if a is None:
        return False
    db.run("DELETE FROM awards WHERE id = ?", a["id"])
    db.run("DELETE FROM checkins WHERE id = ?", a["checkin_id"])
    st = state(team["id"])
    ps = places(e)
    if st and st["end_reason"] == "finish" and ps and ps[-1].key.upper() == key:
        db.run("UPDATE trail_teams SET ended_at = NULL, end_reason = NULL WHERE team_id = ?", team["id"])
    return True


# ---------------------------------------------------------------- results

def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _ts(text):
    """A check-in time (client ISO or server text) as seconds since the epoch, or None."""
    from datetime import datetime, timezone
    if not text:
        return None
    t = text.replace("T", " ").replace("Z", "")[:19]
    try:
        return datetime.strptime(t, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def standings(e):
    """{"rows": [...], "places": [Stop between the start and the finish], "points": bool, "summary"}.
    Each row: team, points, found (count), help (hints, maps), reason, place_label, finds {KEY: award}.
    The summary: per place, how many teams found it, the average minutes it took them (from their
    start or their previous find) and the help used."""
    r = rules(e)
    ps = places(e)
    middle = ps[1:-1] if len(ps) > 2 else []
    awards = {}
    for a in db.all("SELECT a.*, COALESCE(c.client_ts, c.server_ts) AS at FROM awards a JOIN checkins c ON c.id = a.checkin_id "
                    "WHERE a.event_id = ?", e["id"]):
        awards.setdefault(a["team_id"], {})[a["stop_key"]] = a
    helps = {}
    for h in db.all("SELECT h.* FROM trail_help h JOIN teams t ON t.id = h.team_id WHERE t.event_id = ?", e["id"]):
        helps.setdefault(h["team_id"], []).append(h)
    states = {s["team_id"]: s for s in db.all("SELECT * FROM trail_teams WHERE event_id = ?", e["id"])}
    rows = []
    summary = {s.key.upper(): {"stop": s, "found": 0, "mins": [], "hints": 0, "maps": 0} for s in middle}
    for t in live.teams_of(e["id"]):
        finds = awards.get(t["id"], {})
        st = states.get(t["id"])
        hs = helps.get(t["id"], [])
        row = {"team": t, "finds": finds, "points": sum(int(a["points"] or 0) for a in finds.values()),
               "found": sum(1 for s in middle if s.key.upper() in finds),
               "hints": sum(1 for h in hs if h["kind"] == "hint"), "maps": sum(1 for h in hs if h["kind"] == "map"),
               "started": st is not None, "reason": st["end_reason"] if st else None,
               "helped": {h["stop_key"] for h in hs if h["stop_key"] in finds}}
        rows.append(row)
        for h in hs:
            if h["stop_key"] in summary:
                summary[h["stop_key"]]["hints" if h["kind"] == "hint" else "maps"] += 1
        if st:                                   # minutes per place, along the team's own order
            prev = _ts(st["started_at"])
            for k in json.loads(st["order_json"])[1:]:
                a = finds.get(k)
                if a is None:
                    break
                at = _ts(a["at"])
                if k in summary:
                    summary[k]["found"] += 1
                    if prev is not None and at is not None and at >= prev:
                        summary[k]["mins"].append((at - prev) / 60)
                prev = at if at is not None else prev
    key = (lambda x: -x["points"]) if r["scoring"] == "points" else (lambda x: -x["found"])
    rows.sort(key=lambda x: (key(x), x["team"]["car_no"] is None, x["team"]["car_no"] or 0, x["team"]["name"].lower()))
    i = 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and key(rows[j + 1]) == key(rows[i]):
            j += 1
        for x in rows[i:j + 1]:
            x["place_label"] = _ordinal(i + 1) if i == j else f"{i + 1}="
        i = j + 1
    for s in summary.values():
        s["avg"] = round(sum(s["mins"]) / len(s["mins"])) if s["mins"] else None
    return {"rows": rows, "places": middle, "points": r["scoring"] == "points", "summary": list(summary.values()),
            "rules": r, "n_teams": sum(1 for x in rows if x["started"])}
