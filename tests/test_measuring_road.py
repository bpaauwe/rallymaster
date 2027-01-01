"""Changes made on the road while measuring (1.8.1): lines and stops added, lines deleted, speeds changed and
trip meter resets (measuring.edit_body, drive_positions._road_changes)."""
from test_drive_positions import post_measure
from test_measuring import MARKERS, PHOTO, TSD, current, walk_of
from test_route_management import make_route, row

DRIVE = """[ROUTE]
0.00 | Start at the hall
1.00 | Left onto Oak Rd
2.00 | Right onto Elm St
3.00 | Left at the school
"""


def stops_of(app, vid):
    with app.app_context():
        import db
        return {r["stop_key"]: dict(r) for r in db.all("SELECT * FROM route_stops WHERE route_version_id = ?", vid)}


def body_lines(v):
    return [x for x in v["text"].splitlines() if "|" in x or x.startswith("[")]


def test_tsd_checkpoint_instruction_speed_and_delete(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", TSD, kind="tsd")
    vid = current(app)["id"]
    walk, _, _ = walk_of(bob, rid)
    line = {x["text"]: x["line"] for x in walk}
    out2 = line["Out point: Fire Station"]
    assert [x["speed"] for x in walk if x["text"] == "Out point: Fire Station"] == ["35"]
    r = post_measure(bob, rid, {"version": vid, "taps": {}, "track": [], "from_start": False,
                                "adds": [{"id": "N1", "kind": "cp", "after": line["Left at stop sign"], "mileage": 5.1234,
                                          "where": "38.93,-121.01", "note": "behind the oak"},
                                         {"id": "N2", "kind": "line", "after": line["Checkpoint 1"], "mileage": 8.6,
                                          "instruction": "CAS 25 | at the sign", "speed": "25"}],
                                "deletes": [line["Right at the church"]],
                                "speeds": {str(out2): "30"}})
    assert r.status_code == 200, r.get_json()
    v = current(app)
    assert v["note"] == ("Measured with Drive & Measure: 1 instruction added, 1 checkpoint added, 1 line deleted and "
                         "1 speed changed")
    assert body_lines(v)[4:] == [
        "[RALLY]",
        "@1.20 | Left at stop sign | | | FLR",
        "5.123 | Checkpoint | | | | CP - behind the oak | 38.930000,-121.010000",
        "NOTE | Watch for farm equipment",
        "8.40 | Checkpoint 1 | | | | CP 1 - hidden",
        "8.600 | CAS 25 / at the sign | 25",
        "OUTPOINT | 9.00 | Out point: Fire Station | NEXTMIN | 30"]
    import tsd
    _, errors = tsd.parse_input(v["text"].split("\n", 2)[-1])
    assert not errors
    walk2, _, _ = walk_of(bob, rid)                  # the new checkpoint is CP 1, the old one CP 2
    assert [x["tag"] for x in walk2 if x["tag"].startswith("CP")] == ["CP 1", "CP 2"]


def test_drive_reset_starts_a_section_and_adds_lines(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Drive", DRIVE, kind="drive")
    vid = current(app)["id"]
    walk, _, _ = walk_of(bob, rid)
    line = {x["text"]: x["line"] for x in walk}
    taps = {f"L{line['Start at the hall']}": {"where": "38.90,-121.00", "mileage": 0},
            f"L{line['Left onto Oak Rd']}": {"where": "38.91,-121.00", "mileage": 1.012},
            f"L{line['Left at the school']}": {"where": "38.93,-121.00", "mileage": 0.84}}     # after the reset
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [], "from_start": True,
                                "adds": [{"id": "N1", "kind": "line", "after": line["Left onto Oak Rd"], "mileage": 1.5,
                                          "where": "38.915,-121.0", "instruction": "Speed limit 35", "section": False},
                                         {"id": "N2", "kind": "line", "after": line["Right onto Elm St"], "mileage": 0.3,
                                          "where": "38.92,-121.0", "instruction": "Pass the store", "section": True}]})
    assert r.status_code == 200, r.get_json()
    v = current(app)
    assert body_lines(v) == ["[ROUTE]", "0.000 | Start at the hall |  | 38.900000,-121.000000",
                             "1.012 | Left onto Oak Rd |  | 38.910000,-121.000000",
                             "1.500 | Speed limit 35 |  | 38.915000,-121.000000",
                             "2.00 | Right onto Elm St",
                             "[ROUTE]", "0.300 | Pass the store |  | 38.920000,-121.000000",
                             "0.840 | Left at the school |  | 38.930000,-121.000000"]
    assert "1 trip meter reset" in v["note"] and "2 instructions added" in v["note"]
    import drive
    _, errors = drive.parse_input(v["text"].split("\n", 2)[-1], "drive")
    assert not errors


def test_reset_on_a_measured_line_starts_a_section(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Drive", DRIVE, kind="drive")
    vid = current(app)["id"]
    walk, _, _ = walk_of(bob, rid)
    line = {x["text"]: x["line"] for x in walk}
    r = post_measure(bob, rid, {"version": vid, "track": [], "from_start": False, "sections": [line["Right onto Elm St"]],
                                "taps": {f"L{line['Right onto Elm St']}": {"where": "38.9,-121", "mileage": 0.25}}})
    assert r.status_code == 200
    assert body_lines(current(app))[3:5] == ["[ROUTE]", "0.250 | Right onto Elm St |  | 38.900000,-121.000000"]


def test_stops_added_on_the_road(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Photos", PHOTO, kind="photo")
    vid = current(app)["id"]
    walk, _, _ = walk_of(bob, rid)
    line = {x.get("text"): x.get("line") for x in walk if x["type"] == "line"}
    r = post_measure(bob, rid, {"version": vid, "taps": {}, "track": [], "from_start": False, "adds": [
        {"id": "N1", "kind": "stop", "mileage": 1.6, "where": "38.95,-121.03", "title": "Blue door", "note": "Park by the gate",
         "acc": 4},
        {"id": "N2", "kind": "line", "after": line["Right onto Elm St"], "mileage": 0.1, "where": "38.96,-121.03",
         "instruction": "Left at the barn", "section": True},
        {"id": "N3", "kind": "stop", "mileage": 0.35, "where": "38.97,-121.03", "title": "", "restarted": True,
         "anchor": {"add": "N2"}, "anchor_off": 0.25},
        {"id": "N4", "kind": "stop", "mileage": 1.4, "where": "38.98,-121.03", "restarted": True,
         "anchor": {"line": line["Left onto Oak Rd"]}, "anchor_off": 0.4}]})
    assert r.status_code == 200, r.get_json()
    v = current(app)
    got = stops_of(app, v["id"])
    assert (got["P4"]["place"], got["P4"]["title"], got["P4"]["note"], got["P4"]["lat"]) == ("1.600", "Blue door",
                                                                                            "Park by the gate", 38.95)
    assert got["P5"]["place"] == "@P5 +0.250" and got["P6"]["place"] == "@OAK +0.400"     # Oak Rd already has a label
    assert "0.100 | Left at the barn | P5" in v["text"]
    assert "3 stops added" in v["note"]
    walk2, stops2, _ = walk_of(bob, rid)
    assert [x.get("stop") or x.get("text") for x in walk2][-2:] == ["Left at the barn", "P5"]


def test_marker_added_keeps_its_direction(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Markers", MARKERS, kind="markers")
    vid = current(app)["id"]
    r = post_measure(bob, rid, {"version": vid, "taps": {}, "track": [], "from_start": False, "adds": [
        {"id": "N1", "kind": "stop", "mileage": 0.8, "where": "38.95,-121.03", "title": "Green sign", "dir": 271.6}]})
    assert r.status_code == 200
    got = stops_of(app, current(app)["id"])
    assert got["M3"]["options_json"] == '{"direction": 272}' and got["M3"]["kind"] == "marker"


def test_a_line_a_stop_is_placed_from_cant_be_deleted(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Photos", PHOTO, kind="photo")
    vid = current(app)["id"]
    walk, _, _ = walk_of(bob, rid)
    oak = next(x for x in walk if x.get("text") == "Left onto Oak Rd")
    assert oak["anchors"] is True
    r = post_measure(bob, rid, {"version": vid, "taps": {}, "track": [], "deletes": [oak["line"]]})
    assert r.status_code == 400 and "move the stop first" in r.get_json()["error"]
    assert current(app)["id"] == vid


def test_checkpoints_only_on_tsd_and_nothing_bogus(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Drive", DRIVE, kind="drive")
    vid = current(app)["id"]
    r = post_measure(bob, rid, {"version": vid, "taps": {}, "track": [], "adds": [
        {"id": "N1", "kind": "cp", "after": 2, "mileage": 1, "where": "38.9,-121"},
        {"id": "N2", "kind": "stop", "mileage": 1, "where": "38.9,-121"},
        {"id": "N3", "kind": "line", "after": 2, "mileage": 1, "instruction": "  "}], "speeds": {"2": "30"},
        "deletes": [99]})
    assert r.status_code == 400 and r.get_json()["error"] == "Nothing was measured."
    assert row(app, "SELECT COUNT(*) AS n FROM route_versions")["n"] == 1


def test_a_measured_position_replaces_a_moved_pin(app, client):
    """A position set from a map, or a pin moved after a pre-run, is corrected by measuring: Here replaces it."""
    import measuring
    body = "2.80 | Checkpoint 1 | | | | CP 1 | 38.94,-121.06 r=150ft dir=90 pin=38.9405,-121.0601\n"
    out = measuring.set_fields(body, "tsd", {1: ("38.95,-121.07", "2.815")})
    assert out.splitlines()[0] == "2.815 | Checkpoint 1 | | | | CP 1 | 38.950000,-121.070000 r=150ft dir=90"
