"""Automatic check-ins: a team's phone sends where it is as the car drives, and the server works out
which automatic stops (card stops with how=auto) the car passed. Stop positions never reach the phone.

The phone (run.js) keeps a fix every 20 m or 5 s and posts them in batches every 15 s, holding them
while there's no signal. Here (add_fixes):

- Each fix is stored once (track_fixes, unique on the team and the phone's time), so a batch sent
  twice is harmless, and fixes that arrive late are slotted in by their own time.
- A fix that would need more than 150 mph from its neighbor is flagged and ignored, allowing for
  both fixes' accuracy. If three fixes in a row are flagged against the same one, that one was the
  bad fix: it's flagged instead and they're used.
- Closest approach: a car at 50 mph covers 110 m between fixes 5 s apart, so a fix may never land
  inside a 150 ft radius even though the car drove right past. So each new pair of consecutive fixes
  is checked as a line, and the closest point on it to each automatic stop counts when it's within
  the stop's radius, the two fixes are at most 60 s apart, and neither's accuracy is worse than the
  radius (or 30 m if that's larger). The check-in gets the closest point's place and time.
- A stop counts once per team (checkins, source 'auto', client_uuid auto:<team>:<key>); later passes
  do nothing.
- Course markers (Phase 4) are automatic stops too. A marker with a direction counts only for a pair
  of fixes whose travel (the bearing from one to the next, at least 5 m apart) is within 60 degrees
  of it. A card stop deals a card (poker_deal); a marker awards its points (markers_play).

Fixes are deleted a set number of days after the event closes (purge, with the proof photos).
Design: docs/design/live-events.md, "Phase 3".
"""
import math
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import db
import positions
import stops as fmt
from collections import namedtuple

R = 6371000.0
MAX_GAP_S = 60                 # two fixes further apart than this don't make a line
MAX_SPEED = 150 * 0.44704      # 150 mph in m/s: faster than this between fixes is a bad fix
MIN_ACCURACY_LIMIT = 30.0      # a fix may be this inaccurate (m) even at a stop with a smaller radius
MAX_BATCH = 300                # fixes in one post (15 s of fixes is about 3; a phone back in signal more)
_cache = {}                    # (event id, version id) -> (time, auto stops)
MIN_DIR_SEG_M = 5              # fixes closer than this give no reliable direction of travel

AutoStop = namedtuple("AutoStop", "key lat lon radius kind direction")


def auto_stops(e):
    """The event's automatic stops: [AutoStop(key, lat, lon, radius_m, kind, direction)]: card stops
    with how=auto, and course markers; placed ones only. Cached for a minute, since 60 phones post
    every 15 s and a pin correction can wait that long."""
    import run
    k = (e["id"], e["route_version_id"])
    hit = _cache.get(k)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    out = []
    for s in run.event_stops(e):
        if not (s.kind == "marker" or (s.kind == "card" and (s.how or "auto") == "auto")
                or (s.kind == "place" and s.found == "auto")):
            continue
        ref = positions.reference_point(pos.get(s.key.upper()), over.get(s.key.upper()), s)
        if ref is not None:
            dflt = {"marker": fmt.MARKER_RADIUS_M, "place": fmt.PLACE_RADIUS_M}.get(s.kind, fmt.CARD_RADIUS_M)
            out.append(AutoStop(s.key.upper(), ref[0], ref[1], s.radius_m if s.radius_m is not None else dflt, s.kind,
                                s.direction if s.kind == "marker" else None))
    _cache[k] = (time.time(), out)
    return out


def forget(event_id=None):
    """Drop cached stops (tests; or after a pin moves)."""
    for k in [k for k in _cache if event_id is None or k[0] == event_id]:
        _cache.pop(k, None)
    import area
    area.forget(event_id)


# ---------------------------------------------------------------- geometry

def distance_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(a)))


def closest_approach(a, b, lat, lon):
    """(distance in m, t from 0 at a to 1 at b) of the point on the line a-b nearest (lat, lon).
    a and b are (lat, lon). Flat-earth meters around the stop: exact enough over a few hundred m."""
    k = math.cos(math.radians(lat))

    def xy(p):
        return (math.radians(p[1] - lon) * R * k, math.radians(p[0] - lat) * R)
    (ax, ay), (bx, by) = xy(a), xy(b)
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
    return math.hypot(ax + t * dx, ay + t * dy), t


def _too_fast(f, g):
    """Would going from fix f to fix g take more than 150 mph, allowing for their accuracy?"""
    d = distance_m(f["lat"], f["lon"], g["lat"], g["lon"]) - (f["accuracy_m"] or 0) - (g["accuracy_m"] or 0)
    return d > 0 and d / max(abs(g["at_ms"] - f["at_ms"]) / 1000, 1) > MAX_SPEED


# ---------------------------------------------------------------- fixes in

def clean(raw):
    """The usable fixes from a phone's batch, sorted by time: dicts with at_ms, lat, lon, accuracy_m,
    speed, heading. Anything malformed is dropped. Raises ValueError if it isn't a list."""
    if not isinstance(raw, list):
        raise ValueError("fixes")
    now = time.time() * 1000
    out = {}

    def num(v, lo, hi):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi
        return float(v) if ok else None
    for f in raw[:MAX_BATCH]:
        if not isinstance(f, dict):
            continue
        t, lat, lon = num(f.get("t"), 1e12, now + 120000), num(f.get("lat"), -90, 90), num(f.get("lon"), -180, 180)
        if t is None or lat is None or lon is None:
            continue
        out[int(t)] = {"at_ms": int(t), "lat": lat, "lon": lon, "accuracy_m": num(f.get("acc"), 0, 100000),
                       "speed": num(f.get("speed"), 0, 200), "heading": num(f.get("heading"), 0, 360)}
    return [out[k] for k in sorted(out)]


def _neighbor(team_id, at_ms, before):
    op, order = ("<", "DESC") if before else (">", "ASC")
    return db.one(f"SELECT * FROM track_fixes WHERE team_id = ? AND flagged = 0 AND at_ms {op} ? "
                  f"ORDER BY at_ms {order} LIMIT 1", team_id, at_ms)


def add_fixes(e, team, raw):
    """Store a phone's batch of fixes and check the new pairs; each stop passed deals a card
    (poker_deal) or awards a marker (markers_play). Returns (fixes stored, [the awards made now])."""
    import markers_play
    import poker_deal
    import trail_play
    fixes = clean(raw)
    con, stamp, new = db.get(), db.now(), []
    for f in fixes:
        try:
            cur = con.execute("INSERT INTO track_fixes (event_id, team_id, at_ms, lat, lon, accuracy_m, speed, heading, "
                              "server_ts, flagged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 2)",      # 2: not placed yet
                              (e["id"], team["id"], f["at_ms"], f["lat"], f["lon"], f["accuracy_m"], f["speed"],
                               f["heading"], stamp))
            new.append(dict(f, id=cur.lastrowid))
        except sqlite3.IntegrityError:          # sent before
            pass
    con.commit()
    ids = {f["id"] for f in new}            # and any a failed request left unplaced
    new = sorted(new + [dict(r) for r in db.all("SELECT * FROM track_fixes WHERE team_id = ? AND flagged = 2",
                                                 team["id"]) if r["id"] not in ids], key=lambda f: f["at_ms"])
    stops_ = auto_stops(e)
    if any(s.kind == "place" for s in stops_):     # a clue trail: only the team's current place
        stops_ = [s for s in stops_ if s.kind != "place"] + trail_play.auto_targets(e, team, stops_)
    done = {r["stop_key"] for r in db.all("SELECT stop_key FROM checkins WHERE team_id = ? AND source = 'auto'",
                                          team["id"])}
    pairs = [pair for f in new for pair in _place(team["id"], f)]     # the whole batch placed first,
    found = []                                                         # so a pass can look ahead in it
    for a, b in sorted(pairs, key=lambda p: p[0]["at_ms"]):
        for st, cid in _check_pair(e, team, a, b, stops_, done):
            done.add(st.key)
            award = (markers_play.award(e, team, st.key, cid) if st.kind == "marker"
                     else trail_play.auto_found(e, team, st.key, cid) if st.kind == "place"
                     else poker_deal.deal(e, team, st.key, "auto", checkin_id=cid))
            if award:
                found.append(award)
            if st.kind == "place":
                break                              # the next place is a new current place: next batch
    return len(new), found


def _place(team_id, f):
    """Flag f if it's an impossible jump; otherwise the pairs it makes with its neighbors. A batch's
    fixes are placed in time order, and only placed fixes are neighbors."""
    prev, nxt = _neighbor(team_id, f["at_ms"], True), _neighbor(team_id, f["at_ms"], False)
    if (prev is not None and _too_fast(prev, f)) or (prev is None and nxt is not None and _too_fast(f, nxt)):
        db.run("UPDATE track_fixes SET flagged = 1 WHERE id = ?", f["id"])
        return _recover(team_id, prev, f) if prev is not None else []
    db.run("UPDATE track_fixes SET flagged = 0 WHERE id = ?", f["id"])
    return [(a, b) for a, b in ((prev, f), (f, nxt)) if a is not None and b is not None]


def _recover(team_id, anchor, f):
    """Three fixes in a row flagged against the same good-looking fix: that fix was the bad one.
    Flag it, use the three, and return their pairs (and the one before them) to check."""
    run_ = db.all("SELECT * FROM track_fixes WHERE team_id = ? AND at_ms > ? AND at_ms <= ? ORDER BY at_ms",
                  team_id, anchor["at_ms"], f["at_ms"])
    if len(run_) < 3 or not all(r["flagged"] == 1 for r in run_) or any(_too_fast(x, y) for x, y in zip(run_, run_[1:])):
        return []
    db.run("UPDATE track_fixes SET flagged = 1 WHERE id = ?", anchor["id"])
    db.run(f"UPDATE track_fixes SET flagged = 0 WHERE id IN ({','.join('?' * len(run_))})", *[r["id"] for r in run_])
    before = _neighbor(team_id, run_[0]["at_ms"], True)
    chain = ([before] if before is not None and not _too_fast(before, run_[0]) else []) + list(run_)
    return list(zip(chain, chain[1:]))


def _check_pair(e, team, a, b, stops_, done):
    """Stops the line a-b passes within reach of (heading the right way, for a marker with a
    direction), checked in. Yields (AutoStop, check-in id)."""
    dt = abs(b["at_ms"] - a["at_ms"]) / 1000
    if dt > MAX_GAP_S:
        return
    seg = distance_m(a["lat"], a["lon"], b["lat"], b["lon"])
    for st in stops_:
        key, lat, lon, radius, direction = st.key, st.lat, st.lon, st.radius, st.direction
        if key in done:
            continue
        limit = max(radius, MIN_ACCURACY_LIMIT)
        if any(f["accuracy_m"] is not None and f["accuracy_m"] > limit for f in (a, b)):
            continue
        if distance_m(a["lat"], a["lon"], lat, lon) > seg + radius:      # cheap test first
            continue
        if direction is not None and not heading_ok(a, b, direction):
            continue
        d, t = closest_approach((a["lat"], a["lon"]), (b["lat"], b["lon"]), lat, lon)
        if d > radius:
            continue
        d, t, a, b = _closest_along(team["id"], a, b, d, t, lat, lon, radius, direction)
        at = a["at_ms"] + t * (b["at_ms"] - a["at_ms"])
        acc = max(f["accuracy_m"] or 0 for f in (a, b)) or None
        try:
            cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, accuracy_m, n_samples, source, "
                   "client_ts, server_ts, client_uuid, note) VALUES (?, ?, ?, ?, ?, ?, 2, 'auto', ?, ?, ?, ?)",
                   e["id"], team["id"], key, a["lat"] + t * (b["lat"] - a["lat"]), a["lon"] + t * (b["lon"] - a["lon"]),
                   acc, datetime.fromtimestamp(at / 1000, timezone.utc).isoformat(timespec="seconds"), db.now(),
                   f"auto:{team['id']}:{key}", f"came within {round(d)} m")
        except sqlite3.IntegrityError:          # already checked in (another request got there first)
            continue
        yield st, cid


def bearing(a, b):
    """Degrees from north of travel from fix a to fix b."""
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dl = math.radians(b["lon"] - a["lon"])
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def heading_ok(a, b, direction):
    """Was the car travelling within 60 degrees of direction between fixes a and b? Fixes too close
    together to tell (stopped, or creeping) don't count. No direction: any way counts."""
    if direction is None:
        return True
    if distance_m(a["lat"], a["lon"], b["lat"], b["lon"]) < MIN_DIR_SEG_M:
        return False
    diff = abs((bearing(a, b) - direction + 180) % 360 - 180)
    return diff <= fmt.DIR_TOLERANCE


def _closest_along(team_id, a, b, d, t, lat, lon, radius, direction=None):
    """The first pair to come within reach may only touch the edge: follow the fixes after it (those
    already here) while they stay within reach, and keep the closest point. (d, t, a, b) of it."""
    best = (d, t, a, b)
    later = db.all("SELECT * FROM track_fixes WHERE team_id = ? AND flagged = 0 AND at_ms > ? ORDER BY at_ms LIMIT 12",
                   team_id, b["at_ms"])
    for x, y in zip([b] + list(later), later):
        if abs(y["at_ms"] - x["at_ms"]) / 1000 > MAX_GAP_S:
            break
        if direction is not None and not heading_ok(x, y, direction):
            break
        d2, t2 = closest_approach((x["lat"], x["lon"]), (y["lat"], y["lon"]), lat, lon)
        if d2 > radius:
            break
        if d2 < best[0]:
            best = (d2, t2, x, y)
    return best


def evidence(team_id, lat, lon):
    """What a team's track says about a stop it has no card for: the closest its car came (on the
    line between fixes at most a minute apart, or a lone fix), in meters, or None when the track has
    nothing within 2 km (a dead zone, the phone off, or another way round)."""
    fixes = db.all("SELECT at_ms, lat, lon FROM track_fixes WHERE team_id = ? AND flagged = 0 ORDER BY at_ms", team_id)
    best = None
    for i, f in enumerate(fixes):
        d = distance_m(f["lat"], f["lon"], lat, lon)
        if i:
            p = fixes[i - 1]
            if (f["at_ms"] - p["at_ms"]) / 1000 <= MAX_GAP_S and d < 2500:
                d = min(d, closest_approach((p["lat"], p["lon"]), (f["lat"], f["lon"]), lat, lon)[0])
        best = d if best is None else min(best, d)
    return best if best is not None and best <= 2000 else None


def last_fix(team_id):
    """The team's latest good fix (at_ms, lat, lon), or None."""
    return db.one("SELECT at_ms, lat, lon FROM track_fixes WHERE team_id = ? AND flagged = 0 ORDER BY at_ms DESC LIMIT 1",
                  team_id)


# ---------------------------------------------------------------- after the event

def purge(now=None):
    """Delete the fixes of events closed (or cancelled) longer ago than their keep days. Returns how many."""
    import qa
    now = now or datetime.now(timezone.utc)
    gone = 0
    for e in db.all("SELECT * FROM events WHERE status IN ('closed', 'cancelled') AND id IN "
                    "(SELECT DISTINCT event_id FROM track_fixes)"):
        try:
            ended = datetime.fromisoformat(str(qa.closed_at(e) if e["status"] == "closed" else e["updated_at"])
                                           .replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        ended = ended if ended.tzinfo else ended.replace(tzinfo=timezone.utc)
        if now - ended >= timedelta(days=qa.keep_days(e)):
            gone += db.one("SELECT COUNT(*) n FROM track_fixes WHERE event_id = ?", e["id"])["n"]
            db.run("DELETE FROM track_fixes WHERE event_id = ?", e["id"])
    return gone


def tracks(e):
    """Whether this event's phones should send where they are: it has automatic stops, it's a clue
    trail (the board shows where teams are), it has an event area (teams are warned outside it), or it's
    a TSD rally timed by Car Rallys (the board shows where cars are)."""
    import area
    import run
    import tsd_live
    kind = run.route_of(e)["kind"]
    return bool(auto_stops(e)) or kind == "trail" or area.of(e) is not None or tsd_live.app_timed(e, kind)
