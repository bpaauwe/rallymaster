"""Mileages from the map, phase 1 (tsd_rally/mapmiles; docs/design/map-mileages.md): reading
instructions, the map file read a cell at a time, following a course on it, and building the file.
The reading and grid tests are the prototype's (prototype/route-mileages on prototype/map-mileages)."""
import pickle

import pytest

import mapmiles
from mapmiles import build, planner, store, words

K = 1 / 111195          # degrees of latitude per metre


# ---------------------------------------------------------------- reading instructions (prototype)

def acts(text):
    return [(a.kind, a.side, a.roads, a.landmark) for a in planner.parse_acts(text)]


def test_wording():
    assert acts("RIGHT at STOP (Hwy. 49)") == [("TURN", "RIGHT", ["Hwy. 49"], "STOP")]
    assert acts("L at stop sign, White Rock Rd.") == [("TURN", "LEFT", ["White Rock Rd"], "STOP")]
    assert acts("Bell Rd., turn left") == [("TURN", "LEFT", ["Bell Rd"], None)]
    assert acts("State Route 49, turn right") == [("TURN", "RIGHT", ["State Route 49"], None)]
    assert acts("Leave parking lot, Right on Durock Rd.") == [("EXIT", "RIGHT", ["Durock Rd"], None)]
    assert acts("Pass Lake Wildwood on right") == []


def test_formats():
    want = ["RIGHT on A Rd.", "LEFT at STOP onto B Hwy (quick!)"]
    for text in ("Start here\n1\nRIGHT on A Rd.\n2\nLEFT at STOP onto B Hwy (quick!)",
                 "1 RIGHT on A Rd.\n2 LEFT at STOP onto B Hwy (quick!)",
                 "0.0|RIGHT on A Rd.|\n|LEFT at STOP onto B Hwy (quick!)|"):
        steps = [s for s in words.parse_route(text) if s.number]
        assert [s.text for s in steps] == want
        assert (steps[1].moves[0].side, steps[1].moves[0].landmark, steps[1].moves[0].road) == ("LEFT", "STOP", "B Hwy")


def test_several_moves_in_one_line():
    kinds = lambda text: [(m.kind, m.side, m.road or m.place) for m in words.parse_instruction(text).moves]
    assert kinds("Left out of Joe's parking lot to A St. and left to B Rd.") == [("EXIT", "LEFT", None), ("TURN", "LEFT", "A St")]
    assert kinds("Cross over the freeway and take a left onto C Dr. and then left "
                 "into the Big Store parking lot for a pit stop.") == [("TURN", "LEFT", "C Dr"), ("ENTER", "LEFT", "Big Store")]
    assert kinds("Cross B Rd. Stay on A St. to Hill School parking lot (right turn).") == [
        ("CROSS", "STRAIGHT", "B Rd"), ("ENTER", "RIGHT", "Hill School")]
    assert kinds("Continue on A St. to B Rd.") == []


def test_split():
    assert words.split_instruction(
        "N. Shingle to A Rd.  Left on A Rd.  Cross over the freeway and take a left onto "
        "B Dr. and then left into the Big Store parking lot for a stop.") == [
        "N. Shingle to A Rd.  Left on A Rd.  Cross over the freeway",
        "Take a left onto B Dr.", "Left into the Big Store parking lot for a stop."]
    whole = "LEFT at STOP onto B Hwy (Next. Then right comes up quick!)"
    assert words.split_instruction(whole) == [whole]


def test_names():
    assert words.normalize("White Rock Rd.") == words.normalize("White Rock Road")
    assert store.road_names({"name": "Jackson Road", "ref": "CA 16"}) == {"jackson road", "#16"}
    assert store.road_names({"name": "State Highway 49"}) == {"state highway 49", "#49"}


# ---------------------------------------------------------------- a small map

def grid():
    """Lot at (0,0); A St runs north; B Rd crosses at 1000 m; C Rd ends it at 2000 m (the prototype's)."""
    m = store.MemoryMap()
    m.pos = {1: (0, 0), 2: (1000 * K, 0), 3: (2000 * K, 0), 4: (1000 * K, 900 * K), 5: (1000 * K, -900 * K),
             6: (2000 * K, 900 * K), 7: (2000 * K, -900 * K), 8: (-500 * K, 0)}
    road = lambda n: {"name": n, "highway": "residential"}
    m.add_way([8, 1, 2, 3], road("A Street"), 0)
    m.add_way([5, 2, 4], road("Bee Road"), 0)
    m.add_way([7, 3, 6], road("Carbondale Plymouth Road"), 0)
    m.tags[3] = "stop"
    m.places.append(("Corner Store", 2000 * K, 60 * K))
    return m


@pytest.fixture()
def grid_file(tmp_path):
    path = tmp_path / "grid.sqlite"
    store.write(grid(), path, {"source": "test"})
    return str(path)


def drive(path, text, start=(0, -30 * K)):
    return mapmiles.measure(text.splitlines(), start, path=path)


def metres(result):
    return [None if r.miles is None else round(r.miles * 1609.344, -1) for r in result.lines]


def test_the_prototypes_grid_drives_the_same(grid_file):
    res = drive(grid_file, "LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.\nRIGHT on Carbondale Rd.")
    assert metres(res) == [0, 1000, 2000]
    assert res.grade == "A" and (res.turns, res.followed) == (2, 2)
    assert metres(drive(grid_file, "LEFT out of lot onto A St.\nRIGHT at T")) == [0, 2000]
    assert res.lines[2].lat == pytest.approx(2000 * K) and res.lines[2].lon == pytest.approx(0)
    assert res.path and res.cells >= 1


def test_the_file_and_memory_give_the_same(grid_file):
    text = "LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.\nRIGHT on Carbondale Rd."
    m = grid()
    res = planner.plan(planner.Planner(m, planner.Names(m)), planner.parse(text), (0, -30 * K))
    in_memory = [s and round(s.miles * 1609.344, -1) for s in (res.of(l) for l in res.lines)]
    assert in_memory == metres(drive(grid_file, text))


def test_a_line_with_several_turns_keeps_its_first(grid_file):
    res = drive(grid_file, "LEFT out of lot onto A St.\nRight on Carbondale Rd. and then left into the Corner Store lot.")
    line = res.lines[1]
    assert round(line.miles * 1609.344, -1) == 2000 and line.turns == 2
    assert line.notes[0] == "this line has 2 turns; the mileage and position are its first one's"


def test_a_line_not_followed_has_no_mileage(grid_file):
    res = drive(grid_file, "LEFT out of lot onto A St.\nRIGHT on Nowhere Rd.")
    assert res.lines[1].miles is None and res.lines[1].notes and res.grade != "A"


def test_lines_without_turns_are_kept_in_order(grid_file):
    res = drive(grid_file, "Start at the lot\nLEFT out of lot onto A St.\nRegroup if you need to\nRIGHT on Carbondale Rd.")
    assert len(res.lines) == 4 and [r.index for r in res.lines] == [0, 1, 2, 3]
    assert res.lines[0].miles is None and res.lines[2].miles is None


def test_too_slow(grid_file):
    with pytest.raises(mapmiles.TooSlow):
        mapmiles.measure(["LEFT out of lot onto A St."], (0, -30 * K), path=grid_file, time_limit=0)


def test_reads_only_what_it_needs(tmp_path):
    """A map with a far-off town: driving the grid never reads its cells."""
    m = grid()
    m.pos.update({90: (1.0, 1.0), 91: (1.0 + 500 * K, 1.0)})
    m.add_way([90, 91], {"name": "Far Road", "highway": "residential"}, 0)
    path = tmp_path / "two.sqlite"
    store.write(m, path)
    roads = store.StoredMap(str(path))
    try:
        roads.adj.get(1)
        assert 90 not in roads._pos and roads.cells_read == 1
        assert roads.pos[91] == pytest.approx((1.0 + 500 * K, 1.0))       # read when asked for
        assert roads.covers(0, 0) and not roads.covers(0.5, 0.5)
    finally:
        roads.close()


def test_a_file_of_another_format_is_refused(grid_file):
    import sqlite3
    con = sqlite3.connect(grid_file)
    con.execute("UPDATE meta SET value = '0' WHERE key = 'format'")
    con.commit()
    con.close()
    store._SHARED.clear()
    with pytest.raises(ValueError, match="rebuild it"):
        store.StoredMap(grid_file)


# ---------------------------------------------------------------- building the file

def test_convert_a_prototype_map(app, tmp_path):
    m = grid()
    proto = tmp_path / "foothills.map"
    with open(proto, "wb") as f:
        pickle.dump({"pos": m.pos, "adj": m.adj, "tags": m.tags, "places": m.places}, f)
    (tmp_path / "places.json").write_text('{"Gold Harvest Market": [0.0001, 0.0002]}')
    out = tmp_path / "maps" / "norcal.sqlite"
    r = app.test_cli_runner().invoke(args=["road-map", "convert", str(proto), str(out),
                                           "--places", str(tmp_path / "places.json")])
    assert r.exit_code == 0, r.output
    assert "8 road points, 1 stops and signals, 2 places" in r.output
    assert mapmiles.area(str(out)) == pytest.approx((-900 * K, -500 * K, 900 * K, 2000 * K))
    assert metres(drive(str(out), "LEFT out of lot onto A St.\nRIGHT on Carbondale Rd.")) == [0, 2000]


def test_where_the_map_lives(app):
    with app.app_context():
        assert mapmiles.map_path().endswith("maps/norcal.sqlite") and not mapmiles.available()
        app.config["ROAD_MAP"] = "/elsewhere/map.sqlite"
        assert mapmiles.map_path() == "/elsewhere/map.sqlite"


OSM = """<?xml version='1.0' encoding='UTF-8'?>
<osm version="0.6" generator="test">
 <node id="1" lat="38.6000" lon="-121.0000"/>
 <node id="2" lat="38.6090" lon="-121.0000"><tag k="highway" v="stop"/></node>
 <node id="3" lat="38.6180" lon="-121.0000"/>
 <node id="4" lat="38.6090" lon="-121.0100"/>
 <node id="5" lat="38.6090" lon="-120.9900"/>
 <node id="6" lat="38.6091" lon="-120.9950"><tag k="shop" v="convenience"/><tag k="name" v="Corner Store"/></node>
 <node id="7" lat="40.5000" lon="-121.0000"/>
 <node id="8" lat="40.5100" lon="-121.0000"/>
 <way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/><tag k="highway" v="residential"/><tag k="name" v="A Street"/><tag k="maxspeed" v="35 mph"/></way>
 <way id="11"><nd ref="4"/><nd ref="2"/><nd ref="5"/><tag k="highway" v="tertiary"/><tag k="name" v="Bee Road"/><tag k="ref" v="CA 49"/></way>
 <way id="12"><nd ref="2"/><nd ref="5"/><tag k="highway" v="residential"/><tag k="name" v="Private Lane"/><tag k="access" v="private"/></way>
 <way id="13"><nd ref="7"/><nd ref="8"/><tag k="highway" v="residential"/><tag k="name" v="Far Road"/></way>
</osm>
"""


def test_build_from_an_extract(tmp_path):
    pytest.importorskip("osmium")           # only for building, on a computer: not needed on the server
    src = tmp_path / "test.osm"
    src.write_text(OSM)
    m = build.from_pbf(src, (-121.1, 38.5, -120.9, 38.7))
    assert set(m.pos) == {1, 2, 3, 4, 5}                                # Far Road is outside the box
    assert m.tags == {2: "stop"} and ("Corner Store", 38.6091, -120.995) in m.places
    assert {t.get("name") for nb in m.adj.values() for t, _ in nb.values()} == {"A Street", "Bee Road"}  # not private
    assert {t.get("maxspeed") for nb in m.adj.values() for t, _ in nb.values()} == {"35 mph", None}     # limits kept
    out = tmp_path / "built.sqlite"
    store.write(m, out)
    res = drive(str(out), "RIGHT out of lot onto A St.\nRIGHT at STOP onto Hwy 49", start=(38.6000, -121.0004))
    assert [None if r.miles is None else round(r.miles, 2) for r in res.lines] == [0.0, 0.62]


# ---------------------------------------------------------------- speeds and times

def test_posted_limits():
    from mapmiles import speeds
    assert speeds.posted_mph({"maxspeed": "45 mph"}) == 45
    assert speeds.posted_mph({"maxspeed": "50"}) == 50                       # a bare number under 85: mph here
    assert speeds.posted_mph({"maxspeed": "100"}) == 62                      # ... over it, km/h
    assert speeds.posted_mph({"maxspeed": "80 km/h"}) == 50
    assert speeds.posted_mph({"maxspeed": "signals"}) is None and speeds.posted_mph({}) is None
    assert speeds.mph_of({"highway": "residential"}) == (25, False)
    assert speeds.mph_of({"highway": "tertiary", "maxspeed": "35 mph"}) == (35, True)


def test_each_line_gets_the_time_to_reach_it(grid_file):
    res = drive(grid_file, "LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.\nRIGHT on Carbondale Rd.")
    first, bee, carb = res.lines
    assert first.leg_seconds is None                                        # nothing before it
    assert bee.leg_seconds == pytest.approx(1000 / (25 * 1609.344 / 3600) + 5)       # 25 mph, and the turn
    assert carb.leg_seconds == pytest.approx(1000 / (25 * 1609.344 / 3600) + 5 + 10)  # and a stop sign
    assert bee.leg_mph == 24 and bee.limits == []
    assert res.all_timed and res.drive_seconds == pytest.approx(bee.leg_seconds + carb.leg_seconds)
    assert res.timed_miles == pytest.approx(2000 / 1609.344)


def test_posted_limits_are_reported(tmp_path):
    m = grid()
    for nbrs in m.adj.values():
        for b, (tags, length) in list(nbrs.items()):
            if tags.get("name") == "A Street":
                tags["maxspeed"] = "40 mph"
    path = tmp_path / "posted.sqlite"
    store.write(m, path)
    res = drive(str(path), "LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.")
    bee = res.lines[1]
    assert bee.limits == [("A Street", 40, pytest.approx(1000 / 1609.344))] and bee.posted_share == 1.0
    assert bee.leg_seconds == pytest.approx(1000 / (40 * 1609.344 / 3600) + 5)


def test_typical_posted_limits_fill_in(tmp_path):
    """Where a road has no limit, the typical posted limit for its type on this map, once enough is posted."""
    from mapmiles import speeds
    m = store.MemoryMap()
    m.pos = {i: (i * 2000 * K, 0) for i in range(40)}
    m.pos.update({100 + i: (i * 2000 * K, 0.1) for i in range(5)})
    m.add_way(list(range(40)), {"name": "Long Road", "highway": "tertiary", "maxspeed": "45 mph"}, 0)  # 48 mi posted
    m.add_way([100, 101, 102, 103, 104], {"name": "Short Road", "highway": "tertiary"}, 0)
    assert speeds.local_defaults(m.adj) == {"tertiary": 45}
    assert speeds.mph_of({"highway": "tertiary"}, {"tertiary": 45}) == (45, False)
    path = tmp_path / "local.sqlite"
    store.write(m, path)
    roads = store.StoredMap(str(path))
    try:
        assert roads.default_speeds() == {"tertiary": 45}
    finally:
        roads.close()
    assert mapmiles.local_speeds(str(path)) == {"tertiary": 45}
    few = store.MemoryMap()
    few.pos = {1: (0, 0), 2: (1000 * K, 0)}
    few.add_way([1, 2], {"highway": "tertiary", "maxspeed": "30 mph"}, 0)       # under 20 posted miles: not enough
    assert speeds.local_defaults(few.adj) == {}
    sparse = store.MemoryMap()                                                 # 48 mi posted, but 5% of the type
    sparse.pos = {i: (i * 2000 * K, 0) for i in range(800)}
    sparse.add_way(list(range(40)), {"highway": "unclassified", "maxspeed": "50 mph"}, 0)
    sparse.add_way(list(range(39, 800)), {"highway": "unclassified"}, 0)
    assert speeds.local_defaults(sparse.adj) == {}
    assert speeds.posted_report(sparse.adj)[0][:2] == ("unclassified", 50)
    ramps = store.MemoryMap()                                                  # a ramp: never its posted limit
    ramps.pos = {i: (i * 2000 * K, 0) for i in range(40)}
    ramps.add_way(list(range(40)), {"highway": "motorway_link", "maxspeed": "65 mph"}, 0)
    assert speeds.local_defaults(ramps.adj) == {}


def test_the_courses_own_positions_are_kept(grid_file):
    """A line placed or moved in the preview, then used in the editor, has its position in the course:
    the next run keeps it there (as Move does), and measures the line after it again from it."""
    text = "LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.\nRIGHT on Carbondale Rd.\nRIGHT on Nowhere Rd."
    plain = drive(grid_file, text)
    assert metres(plain) == [0, 1000, 2000, None]
    res = mapmiles.measure(text.splitlines(), (0, -30 * K), path=grid_file,
                           fixed={1: (1000 * K, 900 * K), 3: (2000 * K, 905 * K)})
    assert metres(res) == [0, 1900, 3800, 4700]        # Bee Rd at its east end; Carbondale from there
    assert [r.kept for r in res.lines] == [None, "kept", "measured again", "kept"]
    assert res.lines[1].lat == pytest.approx(1000 * K) and res.lines[1].lon == pytest.approx(900 * K)
    assert not res.lines[3].notes and res.lines[3].leg_seconds > 0
    # the roads drawn go through the lines where they were put (Dec 29: the drive is followed from them)
    pts = [pt for piece in res.path for pt in piece]
    assert min(abs(a - 1000 * K) + abs(b - 900 * K) for a, b in pts) < 1e-9
    near = mapmiles.measure(text.splitlines(), (0, -30 * K), path=grid_file, fixed={2: (2000 * K, 40 * K)})
    assert metres(near) == [0, 1000, 2000, None] and near.lines[2].kept is None     # close enough: as the map has it


def test_a_run_in_a_child_process(grid_file):
    import os
    res = mapmiles.in_child(mapmiles.measure, ["LEFT out of lot onto A St.", "STRAIGHT at Bee Rd."], (0, -30 * K), path=grid_file)
    assert metres(res) == [0, 1000]
    with pytest.raises(mapmiles.TooSlow):
        mapmiles.in_child(_too_slow)
    with pytest.raises(mapmiles.OutOfRoom):              # stopped by the host (out of memory, say)
        mapmiles.in_child(os._exit, 9)


def _too_slow():
    raise mapmiles.TooSlow()


# ---- reading instructions (Dec 29, 2026: the Pony Express, Presidential Run and Sugar Pine Picnic courses)

def read(text):
    from mapmiles import planner as P
    return [(a.kind, a.side, a.roads, a.place, a.landmark, a.near) for a in P.parse_acts(text)]


def test_remarks_in_brackets_dont_make_a_turn_into_a_place():
    assert read("RIGHT Rams Horn Grade (into Volcano where it turns into Consolation St)") == [
        ("TURN", "RIGHT", ["Rams Horn Grade", "Consolation St"], None, None, None)]
    assert read("STRAIGHT on Hwy. 4 South (89 turns into 4)") == [("TURN", "STRAIGHT", ["Hwy. 4"], None, None, None)]
    assert read("RIGHT on Pacific St. (South Hwy. 49)")[0][2] == ["Pacific St", "South Hwy. 49"]
    assert read("LEFT into Cutthroat Tavern parking lot")[0][:4] == ("ENTER", "LEFT", [], "Cutthroat Tavern parking lot")


def test_places_passed_and_places_turned_at():
    assert read("STRAIGHT at Black's Station") == [("CROSS", "STRAIGHT", [], "Black's Station", None, None)]
    assert read("STRAIGHT over Ebbits Pass")[0][3] == "Ebbits Pass"
    assert read("STRAIGHT at STOP") == [("CROSS", "STRAIGHT", [], None, "STOP", None)]
    assert read("STRAIGHT at Elm St")[0][2] == ["Elm St"]
    assert read("STRAIGHT past Hwy 49")[0][2:4] == (["Hwy 49"], None)
    assert read("L at Hwy 49 (Diamond Springs)")[0][5] == "Diamond Springs"
    assert read("RIGHT on Hwy. 89 (at Woodfords)")[0][5] == "Woodfords"
    assert read("Immediate R on Mother Lode Rd. (will regroup after turn)")[0][5] is None


def test_freeways_junctions_and_spellings():
    assert read("Enter Hwy 50 west") == [("TURN", "ANY", ["Hwy 50"], None, None, None)]
    assert read("Exit Missouri Flat Rd. - regroup") == [("TURN", "ANY", ["Missouri Flat Rd"], None, None, None)]
    assert read("R at junction 193 - towards Georgetown")[0][2] == ["Hwy 193"]
    assert read("R at Mosquito Road Cutoff")[0][2] == ["Mosquito Road Cutoff"]
    assert read("Left on Oak Rd. cutoff ahead")[0][2] == ["Oak Rd"]
    assert read("Pass through light at Sutter St., first right trn after light into paved parking lot")[0][:2] == ("ENTER", "RIGHT")
    assert read("Pass the old mill") == []


def test_place_names_allow_possessives_and_close_spellings():
    from mapmiles.planner import place_named
    assert place_named(["blacks"], "Black Station Inn")
    assert place_named(["ebbits", "pass"], "Ebbetts Pass")
    assert place_named(["alpine", "lake"], "Lake Alpine Resort")
    assert not place_named(["bear", "mountain"], "Bear Valley Library")


def test_a_first_line_that_leaves_on_a_road():
    assert read("Leave Placerville on South Hwy. 49") == [("ON", "", ["South Hwy. 49"], None, None, None)]
    assert read("Leave the lot") == []


def test_a_run_keeps_a_bounded_part_of_the_map(grid_file, monkeypatch):
    """Past MAX_NODES road points, the cells read longest ago are dropped, and read again when they're
    needed: the same answer, in bounded memory (Dec 29: 512 MB hosts)."""
    text = "LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.\nRIGHT on Carbondale Rd."
    whole = drive(grid_file, text)
    monkeypatch.setattr(store, "MAX_NODES", 3)
    seen = []
    orig = store.StoredMap.close
    monkeypatch.setattr(store.StoredMap, "close", lambda self: (seen.append((len(self._pos), self.cells_read)), orig(self)))
    small = drive(grid_file, text)
    assert [(r.miles, r.lat, r.lon) for r in small.lines] == [(r.miles, r.lat, r.lon) for r in whole.lines]
    assert seen[-1][1] > 0


def test_a_stop_at_a_junction_is_read_with_its_junction():
    from mapmiles import planner as P
    a = P.parse_acts("STRAIGHT at Fairplay Rd. into park for a pit stop")[0]
    assert (a.kind, a.side, a.place, a.at_roads) == ("ENTER", "STRAIGHT", "park", ["Fairplay Rd"])
    assert P.parse_acts("LEFT into Cutthroat Tavern parking lot")[0].at_roads == []
    b = P.parse_acts("RIGHT out of park on the Fairplay Rd.")[0]
    assert (b.kind, b.side, b.roads) == ("EXIT", "RIGHT", ["Fairplay Rd"])
