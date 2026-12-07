"""Measure mode for every route type (1.2.1, measuring.py): what each type walks and collects, and saving."""
import html
import json

from test_drive_positions import post_measure
from test_route_management import make_route, row

TSD = """[ODOMETER CHECK]
0.00 | Start of odometer check
1.00 | Mile marker 1 | | | | End of check
OUTPOINT | 0.00 | Out point: Joe's Diner | TOD 09:50 | 30
[RALLY]
@1.20 | Left at stop sign | | | FLR
NOTE | Watch for farm equipment
8.40 | Checkpoint 1 | | | | CP 1 - hidden
OUTPOINT | 9.00 | Out point: Fire Station | NEXTMIN | 35
10.00 | Right at the church
"""

PHOTO = """[ROUTE]
0.00 | Start at the hall
1.00 | Left onto Oak Rd | OAK
NOTE | Regroup
2.00 | Right onto Elm St
[STOPS]
P1 | photo | 0.50 | | Red barn
P2 | photo | @OAK +0.20 | | Old mill | The water wheel
P3 | photo | | | Bridge
"""

MARKERS = """[ROUTE]
0.00 | Start
1.00 | Left onto Oak Rd
[STOPS]
M1 | marker | 0.60 | pts=5 | Blue sign
M2 | marker | 1.10 | pts=-3 branch=Mill-Rd | Wrong way
"""


def walk_of(c, rid):
    page = c.get(f"/routes/{rid}/measure").data.decode()
    return (json.loads(html.unescape(page.split('data-walk="')[1].split('"')[0])),
            json.loads(html.unescape(page.split('data-stops="')[1].split('"')[0])), page)


def current(app):
    return row(app, "SELECT * FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")


def test_tsd_walk_and_save(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", TSD, kind="tsd")
    vid = current(app)["id"]
    walk, stops, page = walk_of(bob, rid)
    assert stops == [] and "Checkpoints and out points get their own button" in page
    assert [(x["label"], x["pos"], x["restart"]) for x in walk] == [
        ("Here", False, False), ("Here", False, False), ("Out point here", True, True), ("Here", False, False),
        ("CP 1 here", True, False), ("Out point here", True, False), ("Here", False, False)]       # the NOTE isn't walked
    key = {x["text"]: x["key"] for x in walk}
    taps = {key["Start of odometer check"]: {"where": "38.90,-121.00", "mileage": 0},
            key["Mile marker 1"]: {"where": "38.91,-121.00", "mileage": 1.0123},
            key["Out point: Joe's Diner"]: {"where": "38.92,-121.00", "mileage": 0},
            key["Left at stop sign"]: {"where": "38.93,-121.00", "mileage": 1.2049},
            key["Checkpoint 1"]: {"where": "38.94,-121.01", "mileage": 8.3712},
            key["Out point: Fire Station"]: {"where": "38.95,-121.02", "mileage": 9.004}}
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [[38.9, -121], [38.95, -121.02]], "from_start": True})
    assert r.status_code == 200 and r.get_json()["next"] == f"/routes/{rid}"
    v = current(app)
    assert v["note"] == "Measured on a phone: 6 lines"
    lines = [x for x in v["text"].splitlines() if "|" in x]
    assert lines == ["0.000 | Start of odometer check",                              # no position: not collected
                     "1.012 | Mile marker 1 | | | | End of check",
                     "OUTPOINT | 0.000 | Out point: Joe's Diner | TOD 09:50 | 30 |  |  | 38.920000,-121.000000",
                     "@1.205 | Left at stop sign | | | FLR",
                     "NOTE | Watch for farm equipment",
                     "8.371 | Checkpoint 1 | | | | CP 1 - hidden | 38.940000,-121.010000",
                     "OUTPOINT | 9.004 | Out point: Fire Station | NEXTMIN | 35 |  |  | 38.950000,-121.020000",
                     "10.00 | Right at the church"]
    assert "change the perfect times" in bob.get(f"/routes/{rid}").data.decode()
    # the sheets still build, and positions never print
    assert b"38.94" not in bob.get(f"/routes/{rid}/download/master.pdf").data
    csv_text = bob.get(f"/routes/{rid}/download/checkpoints").data.decode("utf-8-sig")
    assert csv_text.splitlines()[1:] == [
        "Checkpoint,Instruction,Mileage,Latitude,Longitude,Richta checkpoint type,Out time",
        "Out point,Out point: Joe's Diner,0.000,38.920000,-121.000000,CZT,TOD",
        "CP 1,Checkpoint 1,8.371,38.940000,-121.010000,Since last CP,",
        "Out point,Out point: Fire Station,9.004,38.950000,-121.020000,Flying Start Next Minute,NEXTMIN"]
    assert "Checkpoints (CSV, for Richta)" in bob.get(f"/routes/{rid}").data.decode()


def test_tsd_bad_position_is_reported_and_the_line_kept():
    import tsd
    segs, errors = tsd.parse_input("8.40 | Checkpoint 1 | | | | CP 1 | not a place\n9.00 | Left")
    assert [r.line_no for s in segs for r in s.rows] == [1, 2] and "isn't a position" in errors[0]


def test_photo_rally_walks_its_spots(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Photos", PHOTO, kind="photo")
    vid = current(app)["id"]
    walk, stops, page = walk_of(bob, rid)
    assert [x.get("stop") or x["text"] for x in walk] == ["Start at the hall", "P1", "Left onto Oak Rd", "P2", "Right onto Elm St"]
    assert [x["pos"] for x in walk if x["type"] == "line"] == [False, False, False]      # instructions: mileage only
    assert [(s["stop"], s["walk"]) for s in stops] == [("P1", True), ("P2", True), ("P3", False)]
    assert walk[3]["label"] == "Spot P2 here" and walk[3]["details"] == "The water wheel" and "Stops…" in page
    key = {x.get("stop") or x["text"]: x["key"] for x in walk}
    taps = {key["Start at the hall"]: {"where": "38.90,-121.00", "mileage": 0},
            key["P1"]: {"where": "38.905,-121.001", "mileage": 0.512, "acc": 6},
            key["Left onto Oak Rd"]: {"where": "38.91,-121.00", "mileage": 1.034},
            key["P2"]: {"where": "38.912,-121.002", "mileage": 1.251, "acc": 5},
            "S:P3": {"where": "38.93,-121.01", "mileage": 2.5, "acc": 8}}              # from Stops...
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [], "from_start": True})
    assert r.status_code == 200
    v = current(app)
    assert v["note"] == "Measured on a phone: 2 lines and 3 stops"
    assert "0.000 | Start at the hall\n" in v["text"] and "1.034 | Left onto Oak Rd | OAK\n" in v["text"]
    with app.app_context():
        import db
        got = {r_["stop_key"]: dict(r_) for r_ in db.all("SELECT * FROM route_stops WHERE route_version_id = ?", v["id"])}
    assert (got["P1"]["lat"], got["P1"]["lon"], got["P1"]["accuracy_m"], got["P1"]["place"]) == (38.905, -121.001, 6, "0.512")
    assert got["P2"]["place"] == "@OAK +0.217" and got["P2"]["lat"] == 38.912         # 1.251 - the measured 1.034
    assert got["P3"]["place"] == "" and got["P3"]["lat"] == 38.93                       # not placed: stays so


def test_markers_direction_and_traps(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Markers", MARKERS, kind="markers")
    vid = current(app)["id"]
    walk, stops, _ = walk_of(bob, rid)
    assert [x.get("stop") or x["text"] for x in walk] == ["Start", "M1", "Left onto Oak Rd"]   # M2 is on a trap
    assert [(s["stop"], s["trap"], s["walk"]) for s in stops] == [("M1", False, True), ("M2", True, False)]
    r = post_measure(bob, rid, {"version": vid, "taps": {"S:M1": {"where": "38.9,-121", "mileage": 0.6, "dir": 452}}})
    assert r.status_code == 200
    with app.app_context():
        import db
        m1 = db.one("SELECT * FROM route_stops WHERE stop_key = 'M1' AND route_version_id = ?", current(app)["id"])
    assert json.loads(m1["options_json"])["direction"] == 92 and m1["place"] == "0.600"


def test_which_types_measure(app, client):
    bob = client().signup("Bob", "bob@example.com")
    trail = make_route(bob, "Trail", "[ROUTE]\n0.00 | Start\n[STOPS]\nP1 | place | | | Start | clue | story\n"
                       "P2 | place | | | Finish | clue | story", kind="trail")
    assert bob.get(f"/routes/{trail}/measure").status_code == 404
    rid = make_route(bob, "Photos", PHOTO, kind="photo")
    assert f'href="/routes/{rid}/measure"' in bob.get(f"/routes/{rid}").data.decode()
    assert f'href="/routes/{rid}/measure"' in bob.get(f"/routes/{rid}/photo-spots").data.decode()
    assert f'href="/routes/{trail}/measure"' not in bob.get(f"/routes/{trail}").data.decode()
    ann = client().signup("Ann", "ann@example.com")
    assert ann.get(f"/routes/{rid}/measure").status_code == 403
