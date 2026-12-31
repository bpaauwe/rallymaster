"""Real courses with the positions their owner placed by hand (the answer key): Mileages from the map must
put at least as many lines within 75 m of them as it did when these were added (Dec 29, 2026).

They need the real road map (about 260 MB, not in the repository): set RALLY_TEST_ROAD_MAP to its path, or
they're skipped."""
import math
import os
import pathlib

import pytest

import measuring
import mapmiles

MAP = os.environ.get("RALLY_TEST_ROAD_MAP")
HERE = pathlib.Path(__file__).parent / "map_courses"
WITHIN_M = 75
COURSES = {"pony_express.txt": 23, "presidential_run.txt": 13, "sugar_pine_picnic.txt": 16}

pytestmark = pytest.mark.skipif(not MAP or not os.path.exists(MAP), reason="RALLY_TEST_ROAD_MAP isn't set")


def meters(a, b):
    return 6371000 * math.hypot(math.radians(a[0] - b[0]), math.radians(a[1] - b[1]) * math.cos(math.radians(a[0])))


@pytest.mark.parametrize("name,at_least", sorted(COURSES.items()))
def test_lines_land_where_the_owner_put_them(name, at_least):
    lines = measuring.lines("drive", (HERE / name).read_text())
    truth = [l["where"] for l in lines]
    start = next(t for t in truth if t)
    res = mapmiles.measure(["| " + l["text"] for l in lines], tuple(start), path=MAP, time_limit=120)
    good = [l["text"] for r, l, t in zip(res.lines, lines, truth)
            if t and r.lat is not None and meters((r.lat, r.lon), t) <= WITHIN_M]
    assert len(good) >= at_least, f"{len(good)} of {sum(1 for t in truth if t)} lines within {WITHIN_M} m"


def test_a_pit_stop_across_a_junction():
    """'STRAIGHT at Mt. Aukum Rd. into park for a pit stop', then 'RIGHT out of park on Mt. Aukum Rd.': both at
    the junction (Fairplay Rd. comes into it from the southeast), and right out of the stop is southwest, so
    the drive reaches Horseshoe Bend Rd. 0.47 mi on (Bob, Dec 30)."""
    lines = measuring.lines("drive", (HERE / "pit_stop_fairplay.txt").read_text())
    res = mapmiles.measure(["| " + l["text"] for l in lines], (38.60189, -120.69872), path=MAP, time_limit=60)
    into, out, on = res.lines[2], res.lines[3], res.lines[4]
    assert (into.lat, into.lon) == (out.lat, out.lon) and into.miles == out.miles
    assert meters((into.lat, into.lon), (38.6100827, -120.7034641)) < 5
    assert abs(on.miles - out.miles - 0.47) < 0.02
