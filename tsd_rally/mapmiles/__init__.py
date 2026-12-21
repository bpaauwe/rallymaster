"""Mileages from the map: follow a course's written instructions on a road map, giving each line a
mileage and a position (docs/design/map-mileages.md; Bob Paauwe's prototype on prototype/map-mileages).

    result = mapmiles.measure(["0.00 | Left out of the lot onto Main St.", " | Right on Oak Rd."], start)

The map file (store.py) is built on a computer (build.py) and uploaded to RALLY_ROAD_MAP, by default
instance/maps/norcal.sqlite. measure() reads only the cells a course drives through.
"""
from __future__ import annotations

import os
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


def map_path():
    from flask import current_app
    return current_app.config.get("ROAD_MAP") or os.path.join(current_app.instance_path, "maps", "norcal.sqlite")


def available(path=None):
    return os.path.exists(path or map_path())


def area(path=None):
    """(west, south, east, north) the map covers."""
    from .store import shared
    return shared(path or map_path()).bbox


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


@dataclass
class Result:
    lines: list                     # LineResult, one per line of the text given
    path: list                      # [[(lat, lon), ...], ...] the roads driven, in pieces
    grade: str                      # A: every turn followed; B: a few to check; C: needs work
    turns: int
    followed: int
    seconds: float
    cells: int = 0                  # map cells read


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


def measure(lines, start=None, path=None, time_limit=TIME_LIMIT) -> Result:
    """Follow the instructions (one per line: 'mileage | text' or just text) from start (lat, lon).
    Raises TooSlow past time_limit seconds."""
    t = time.monotonic()
    roads = StoredMap(path or map_path())
    try:
        names = _names_for(roads)
        p = _planner.Planner(roads, names)
        pieces = _planner.parse("\n".join(lines))
        res = _planner.plan(p, pieces, tuple(start) if start else None, deadline=t + time_limit)
        out = [LineResult(i, text) for i, text in enumerate(lines)]
        for piece in pieces:
            r = out[piece.source]
            r.turns += sum(1 for a in piece.acts if a.kind in ("TURN", "EXIT", "ENTER", "CROSS"))
            spots = res.spots.get(piece.number, [])
            for s in spots:
                for f in s.flags:
                    if f not in r.notes:
                        r.notes.append(f)
            got = res.of(piece)
            if got and r.miles is None:
                r.miles, r.lat, r.lon, r.section = got.miles, got.lat, got.lon, got.section
        for r in out:
            if r.turns > 1:
                r.notes.insert(0, MULTI_TURN_NOTE.format(n=r.turns))
        letter, turns, followed = grade(res)
        return Result(out, res.path, letter, turns, followed, time.monotonic() - t, roads.cells_read)
    finally:
        roads.close()
