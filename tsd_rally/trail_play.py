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
- The event's rules (settings "trail"): order, whether teams can ask the way to the finish, and an
  optional time of day to head to the finish. Points for help come with step 4.
"""
import json
import random
import re
import sqlite3

import db
import live
import positions
import stops as fmt

ORDERS = {"same": "The same for every team, as listed", "rotated": "Rotated: each team starts at a different place and goes round",
          "shuffled": "Shuffled: each team gets its own random order"}
DEFAULTS = {"order": "rotated", "lost": True, "head_at": ""}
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
    return r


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
    """A place found: its award (points: none for the start and the finish), and the end of the
    trail at the finish. Returns the award row id, or None if it was already found."""
    key = stop.key.upper()
    pts = 0 if key in (order[0].key.upper(), order[-1].key.upper()) else (stop.points or fmt.PLACE_POINTS)
    try:
        aid = db.run("INSERT INTO awards (event_id, team_id, stop_key, checkin_id, points, value_json, created_at) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)", e["id"], team["id"], key, cid, pts,
                     json.dumps({"name": stop.text, "help": []}), db.now())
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
        db.run(f"DELETE FROM trail_teams WHERE team_id IN ({','.join('?' * len(team_ids))})", *team_ids)
