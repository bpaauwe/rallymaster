"""Mileages from the map: follow a course's written instructions on a road map, giving each line a
mileage and a position (docs/design/map-mileages.md; Bob Paauwe's prototype on prototype/map-mileages).

    result = mapmiles.measure(["0.00 | Left out of the lot onto Main St.", " | Right on Oak Rd."], start)

The map file (store.py) is built on a computer (build.py) and uploaded to RALLY_ROAD_MAP, by default
instance/maps/norcal.sqlite. measure() reads only the cells a course drives through.
"""
from __future__ import annotations

import os
import pickle
import time
from dataclasses import dataclass, field

from . import planner as _planner
from .planner import TooSlow  # noqa: F401  (for callers)
from .store import StoredMap

TIME_LIMIT = 25.0           # seconds for one course: under the host's request time (design: about 30 s)
MULTI_TURN_NOTE = "this line has {n} turns; the mileage and position are its first one's"


def estimated(route):
    """The date a course's mileages came from the map, while it hasn't been measured since (its Last
    measured date, set in Course details or by a measuring drive from the start), else None."""
    if route is None or "mileages_from_map" not in route.keys() or not route["mileages_from_map"]:
        return None
    measured = route["measured_on"] if "measured_on" in route.keys() else None
    if measured and measured >= route["mileages_from_map"]:
        return None
    return route["mileages_from_map"]


def estimated_text(day):
    """'Dec 21, 2026' for a stored date."""
    import datetime
    try:
        d = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        return day or ""
    return f"{d:%b} {d.day}, {d.year}"


def local_speeds(path=None):
    """{road type: typical posted mph} saved in the map file when it was built, or {}. Read from the meta
    table alone (see area)."""
    import json as _json
    try:
        return {k: int(v) for k, v in _json.loads(_meta(path or map_path()).get("default_mph") or "{}").items()}
    except (OSError, ValueError, TypeError):
        return {}


_METAS: dict = {}


def _meta(path):
    """The map file's meta table, read once per file in a process, without its names and places."""
    import sqlite3
    key = (os.path.abspath(path), os.path.getmtime(path))
    if key not in _METAS:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            meta = dict(con.execute("SELECT key, value FROM meta"))
        finally:
            con.close()
        _METAS.clear()
        _METAS[key] = meta
    return _METAS[key]


def map_path():
    from flask import current_app
    return current_app.config.get("ROAD_MAP") or os.path.join(current_app.instance_path, "maps", "norcal.sqlite")


def available(path=None):
    return os.path.exists(path or map_path())


def area(path=None):
    """(west, south, east, north) the map covers: read from the file's meta table alone, so an app
    process that only shows the page doesn't hold the map's names and places (store._Shared, about 65 MB;
    runs read those in their child process)."""
    return tuple(float(v) for v in _meta(path or map_path())["bbox"].split(","))


@dataclass
class LineResult:
    index: int                      # the line of the text given
    text: str
    miles: float | None = None      # None: not followed on the map
    lat: float | None = None
    lon: float | None = None
    notes: list = field(default_factory=list)
    turns: int = 0                  # turns read in the line
    section: int = 0                # mileage starts again at each new section (a stretch not followed)
    node: int | None = None
    # the stretch that reaches this line from the line before it that was placed (speeds.py)
    leg_seconds: float | None = None
    leg_mph: int | None = None      # average, with the stops and turns
    posted_share: float = 0.0       # of its distance with a posted limit
    limits: list = field(default_factory=list)   # [(road, posted mph, miles)], longest first
    kept: str | None = None         # 'kept' (at the course's own position), 'measured again' or 'shifted'


@dataclass
class Result:
    lines: list                     # LineResult, one per line of the text given
    path: list                      # [[(lat, lon), ...], ...] the roads driven, in pieces
    grade: str                      # A: every turn followed; B: a few to check; C: needs work
    turns: int
    followed: int
    seconds: float
    cells: int = 0                  # map cells read
    drive_seconds: float = 0.0      # the driving time of the stretches that were timed
    timed_miles: float = 0.0        # their distance
    all_timed: bool = False         # every stretch between followed lines was timed


def grade(plan_result):
    """As the prototype's measure_db.grade: A, B or C, the turns, and the turns followed."""
    turns = [x for v in plan_result.spots.values() for x in v if x.act.kind in ("TURN", "EXIT")]
    lost = [x for x in turns if x.miles is None]
    joined = [x for x in turns if any("joined by" in f or "starts again" in f or "heading back" in f for f in x.flags)]
    guesses = [x for x in turns if any("best fit" in f or "other way" in f for f in x.flags)]
    trouble = len(lost) + len(joined) + 0.5 * len(guesses)
    share = trouble / max(1, len(turns))
    letter = "A" if turns and trouble < 1 else "B" if turns and share <= 0.25 else "C"
    return letter, len(turns), len(turns) - len(lost)


def _names_for(roads):
    """The planner's road name matcher, made once per process and shared by every run on the map."""
    s = roads.s
    with s.lock:
        if s.names is None:
            s.names = _planner.Names(roads)
        return s.names


def _time(planner, res, out):
    """Time each stretch between placed lines on the roads driven (speeds.py). Returns the total time and
    distance timed, and whether every stretch between followed lines was."""
    from . import speeds
    drive = speeds.Drive(planner, res.nodes)
    total = 0.0
    every, prev = True, None
    for r in out:
        if r.node is None:
            continue
        here = drive.find(r.node, prev or (0, 0))
        if prev is not None:
            s = speeds.summary(drive.stretch(prev, here))
            if s:
                r.leg_seconds, r.leg_mph, r.posted_share, r.limits = s["seconds"], s["mph"], s["posted_share"], s["limits"]
                total += s["seconds"]
            elif here is None or here[0] != prev[0]:
                every = False
        prev = here
    return total, _timed_miles(out), every and total > 0


def _timed_miles(out):
    """The distance of the timed stretches: each timed line's mileage less the line before it's."""
    total, last = 0.0, None
    for r in out:
        if r.miles is None:
            continue
        if r.leg_seconds is not None and last is not None and r.section == last.section:
            total += max(0.0, r.miles - last.miles)
        last = r
    return total


SNAP_M = 150               # how far a point may be from a road, by default
SNAP_MAX_M = 2000          # at most (a click on a map zoomed out: the page sends about 12 pixels' worth)


def _nearest(roads, lat, lon, within=SNAP_M):
    """The nearest road node to a point, within `within` metres, or None."""
    import math
    from .store import meters as _m
    dlat = within / 111195
    dlon = dlat / max(0.2, math.cos(math.radians(lat)))
    near = [(n, p) for n, p in roads.near(lat, lon, dlat, dlon) if roads.adj.get(n)]
    best = min(near, key=lambda x: _m(x[1], (lat, lon)), default=None)
    return best if best and _m(best[1], (lat, lon)) <= within else None


def measure_to(frm, to, path=None, limit_miles=30, within=SNAP_M):
    """The shortest drive on the map's roads from frm to to (each (lat, lon), snapped to the nearest road):
    {miles, seconds, lat, lon (to, on the road), path}, or None when either isn't near a road or there's no
    drive under limit_miles. For placing a line the map couldn't follow (the preview)."""
    from . import speeds
    roads = StoredMap(path or map_path())
    try:
        a, b = _nearest(roads, *frm), _nearest(roads, *to, within=max(SNAP_M, min(within, SNAP_MAX_M)))
        if a is None or b is None:
            return None
        p = _planner.Planner(roads, _names_for(roads))
        got = p.drive(a[0], b[0], limit=limit_miles * speeds.MILE)
        if got is None:
            return None
        length, nodes = got
        st = speeds.summary(speeds.Drive(p, [nodes]).stretch((0, 0), (0, len(nodes) - 1)))
        return {"miles": length / speeds.MILE, "seconds": st["seconds"] if st else None, "mph": st["mph"] if st else None,
                "lat": b[1][0], "lon": b[1][1], "path": [roads.pos[n] for n in nodes]}
    finally:
        roads.close()


KEEP_M = 75                # a course's own position this far from the map's: the drive goes through it
REACH_FIXED = 90 * 1609.344   # the furthest drive measured to such a line from the line above it with a position


def _meters(a, b):
    from .store import meters
    return meters(a, b)


def _follow(p, roads, pieces, out, start, fixed, deadline, cuts=()):
    """Follow the instructions in parts: from the start, and from each line with a position of its own
    (fixed: placed or moved on the map, or the course's), taking that line's turn there as the first turn
    is taken at the start. The drive to each such line is measured along the roads from the line above it
    with a position, and the mileage goes on from there. Fills `out`; returns the whole drive as one Plan."""
    from . import speeds
    MILE = speeds.MILE
    cuts = sorted(i for i in cuts if 0 < i < len(out) and i in fixed)
    groups, at = [], 0
    for c in cuts + [len(out)]:
        part = [x for x in pieces if at <= x.source < c]
        groups.append((at, c, part))
        at = c
    whole = _planner.Plan(pieces, {}, [], 0.0, [])
    last = None                                   # the last line with a position, for the drive on
    for first, end, part in groups:
        here, offset, section, snap = start, 0.0, 0, None
        if first > 0:
            snap = _nearest(roads, *fixed[first])
            here = snap[1] if snap else None      # off the road map, or no road near: followed as if lost
            got = p.drive(last.node, snap[0], limit=REACH_FIXED) if snap and last is not None and last.node is not None else None
            if got and last.miles is not None:
                length, nodes = got
                offset, section = last.miles + length / MILE, last.section
                whole.path.append([p.pos[n] for n in nodes])
                whole.nodes.append(list(nodes))
            else:
                section = (last.section + 1) if last is not None else 0
        if not part:
            continue
        res = _planner.plan(p, part, here, deadline=deadline)
        whole.spots.update(res.spots)
        whole.path += res.path
        whole.nodes += res.nodes
        whole.cost += res.cost
        for piece in part:
            r = out[piece.source]
            r.turns += sum(1 for a in piece.acts if a.kind in ("TURN", "EXIT", "ENTER", "CROSS"))
            for sp in res.spots.get(piece.number, []):
                for f in sp.flags:
                    if f not in r.notes:
                        r.notes.append(f)
            got = res.of(piece)
            if got and r.miles is None:
                r.miles, r.lat, r.lon, r.node = got.miles + offset, got.lat, got.lon, got.node
                r.section = section + got.section
        if first > 0 and snap is None:
            r = out[first]
            r.miles = r.lat = r.lon = r.node = None
        elif first > 0:                           # the line itself: where it was put, at the drive's mileage
            r = out[first]
            if snap:
                r.lat, r.lon, r.node = snap[1][0], snap[1][1], snap[0]
            else:
                r.lat, r.lon = fixed[first]
            r.miles = offset if (snap and last is not None and section == last.section) else (r.miles if r.miles is not None else 0.0)
            r.section, r.kept = section, "kept"
            r.notes = [n for n in r.notes if n.startswith("this line has")]
        if first > 0:                             # the next line placed is measured from it
            nxt = next((x for x in out[first + 1:end] if x.node is not None), None)
            if nxt is not None and nxt.kept is None:
                nxt.kept = "measured again"
        placed = [x for x in out[first:end] if x.node is not None]
        if placed:
            last = placed[-1]
    return whole


def measure(lines, start=None, path=None, time_limit=TIME_LIMIT, fixed=None, zeros=()) -> Result:
    """Follow the instructions (one per line: 'mileage | text' or just text) from start (lat, lon).
    fixed: {line index: (lat, lon)}, positions of the course's own or placed on the map, which the drive goes
    through (_follow); zeros: indexes of lines
    where the mileage starts again from 0. Raises TooSlow past time_limit seconds."""
    t = time.monotonic()
    roads = StoredMap(path or map_path())
    try:
        names = _names_for(roads)
        p = _planner.Planner(roads, names)
        pieces = _planner.parse("\n".join(lines))
        fixed = fixed or {}
        cuts: set = set()
        for _ in range(2):              # (a third round rarely changed anything: Dec 30, CPU limits)
            # followed whole, then again from each line whose own position is more than KEEP_M from where
            # the map put it (placed or moved, or the course's): those are where the drive goes through
            out = [LineResult(i, text) for i, text in enumerate(lines)]
            res = _follow(p, roads, pieces, out, tuple(start) if start else None, fixed, t + time_limit, cuts)
            far = {i for i, want in fixed.items() if 0 < i < len(out) and i not in cuts and
                   (out[i].lat is None or _meters((out[i].lat, out[i].lon), want) > KEEP_M)}
            if not far:
                break
            cuts |= far
        for r in out:
            if r.turns > 1:
                r.notes.insert(0, MULTI_TURN_NOTE.format(n=r.turns))
        letter, turns, followed = grade(res)
        drive_s, timed, all_timed = _time(p, res, out)
        return Result(out, res.path, letter, turns, followed, time.monotonic() - t, roads.cells_read,
                      drive_s, timed, all_timed)
    finally:
        roads.close()


def warm(path=None):
    """Read what every run shares (store._Shared, the name matcher) in this process. Not done before a run
    any more (Dec 29: on a 512 MB host it stayed in every app process); the child reads it, in 0.3 s."""
    roads = StoredMap(path or map_path())
    try:
        _names_for(roads)
    finally:
        roads.close()


class Busy(Exception):
    """Another run is following a course on this server: one at a time, so two don't need the memory at once."""


LOCK_WAIT = 40                  # seconds a run waits for the one before it


def _one_at_a_time():
    """A lock held while a run's child works: an open file, or None where locks aren't offered."""
    try:
        import fcntl
    except ImportError:
        return None
    import tempfile
    f = open(os.path.join(tempfile.gettempdir(), f"carrallys-map-{os.getuid()}.lock"), "w")
    t = time.monotonic()
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if time.monotonic() - t > LOCK_WAIT:
                f.close()
                raise Busy()
            time.sleep(0.25)


class OutOfRoom(Exception):
    """The run stopped before it finished: most likely the host stopped it for using too much memory."""


def in_child(fn, *args, **kw):
    """fn(*args, **kw) in a forked child process, its answer sent back pickled. A run reads a few hundred
    MB of map, and Python keeps memory it has used, so every app process that ran one would stay that
    big; in a child, it all goes when the child ends. A child stopped by the host (out of memory, say)
    raises OutOfRoom here, where it would otherwise have taken the app process with it. Without fork
    (Windows) or with RALLY_MAP_IN_PROCESS set, fn runs here."""
    if not hasattr(os, "fork") or os.environ.get("RALLY_MAP_IN_PROCESS"):
        return fn(*args, **kw)
    lock = _one_at_a_time()
    try:
        return _forked(fn, *args, **kw)
    finally:
        if lock is not None:
            lock.close()


def _forked(fn, *args, **kw):
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:                                    # the child: run, send the answer, and leave at once
        code = 0
        try:
            os.close(r)
            try:
                out = ("ok", fn(*args, **kw))
            except Exception as e:                  # noqa: BLE001  (sent back to be raised there)
                out = ("error", e)
            try:
                data = pickle.dumps(out)
            except Exception as e:                  # noqa: BLE001
                data = pickle.dumps(("error", RuntimeError(f"the run's answer couldn't be sent back: {e}")))
            with os.fdopen(w, "wb") as f:
                f.write(data)
        except BaseException:                       # noqa: BLE001
            code = 1
        finally:
            os._exit(code)                          # no cleanup of the app's own state (its database etc.)
    os.close(w)
    with os.fdopen(r, "rb") as f:
        data = f.read()
    os.waitpid(pid, 0)
    if not data:
        raise OutOfRoom()
    what, value = pickle.loads(data)
    if what == "error":
        raise value
    return value
