"""Drive & Measure for every route type (1.2.1, measuring.py): what each type walks and collects, and saving."""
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
    assert stops == [] and "Checkpoints and out points have their own button" in page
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
    assert v["note"] == "Measured with Drive & Measure: 6 lines"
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
        "Checkpoint,Instruction,Mileage,Latitude,Longitude,Richta checkpoint type,Out time,Message",
        "Out point,Out point: Joe's Diner,0.000,38.920000,-121.000000,CZT,TOD 9:50,",
        "CP 1,Checkpoint 1,8.371,38.940000,-121.010000,\"Timing control, from the last checkpoint\",,",
        "Out point,Out point: Fire Station,9.004,38.950000,-121.020000,Flying Start Next Minute,NEXTMIN,"]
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
    assert v["note"] == "Measured with Drive & Measure: 2 lines and 3 stops"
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


def test_photo_spot_held_capture_and_photo(app, client):
    import io
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Photos", PHOTO, kind="photo")
    vid = current(app)["id"]
    _, _, page = walk_of(bob, rid)
    assert 'id="ms-cap"' in page and "Take the photo" in page and "gps.js" in page
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 200
    up = bob.c.post(f"/routes/{rid}/measure/photo", data={"photo": (io.BytesIO(jpeg), "p.jpg")},
                    content_type="multipart/form-data", headers={"X-CSRF-Token": bob.token()})
    name = up.get_json()["name"]
    assert up.status_code == 200 and name.endswith(".jpg")
    bad = bob.c.post(f"/routes/{rid}/measure/photo", data={"photo": (io.BytesIO(b"nope"), "p.jpg")},
                     content_type="multipart/form-data", headers={"X-CSRF-Token": bob.token()})
    assert bad.status_code == 400
    r = post_measure(bob, rid, {"version": vid, "taps": {
        "S:P1": {"where": "38.9050123,-121.0010456", "mileage": 0.5, "acc": 3.4, "samples": 14, "spread": 1.2, "photo": name},
        "S:P2": {"where": "38.91,-121.0", "mileage": 1.2, "photo": "0" * 32 + ".jpg"}}})       # not uploaded: ignored
    assert r.status_code == 200
    with app.app_context():
        import db
        got = {x["stop_key"]: dict(x) for x in db.all("SELECT * FROM route_stops WHERE route_version_id = ?", current(app)["id"])}
    p1 = got["P1"]
    assert (p1["lat"], p1["lon"], p1["accuracy_m"], p1["samples"], p1["spread_m"], p1["photo"]) == \
        (38.9050123, -121.0010456, 3.4, 14, 1.2, name)
    assert got["P2"]["photo"] is None
    drive_rid = make_route(bob, "Drive", "[ROUTE]\n0.00 | Start", kind="drive")
    assert bob.c.post(f"/routes/{drive_rid}/measure/photo", data={"photo": (io.BytesIO(jpeg), "p.jpg")},
                      content_type="multipart/form-data", headers={"X-CSRF-Token": bob.token()}).status_code == 404


QA = """[ROUTE]
0.00 | Start | START
1.00 | Left onto Oak Rd | OAK
[STOPS]
Q1 | question | @OAK +0.10 | ans=red | What color is the barn?
Q2 | question | @START | along type=number | How many stop signs?
"""


def test_along_the_way_questions(app, client):
    import stops
    found, errors, _ = stops.parse_lines([(1, "Q2 | question | @START | along type=number | How many stop signs?")], ["question"])
    assert not errors and found[0].along and "along" in stops.to_line(found[0])
    _, errors, _ = stops.parse_lines([(1, "P1 | photo | | along | Barn")], ["photo"])
    assert "along is for questions only" in errors[0]
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "QA", QA, kind="hunt")
    walk, all_stops, _ = walk_of(bob, rid)
    assert [s["stop"] for s in all_stops] == ["Q1"] and [x.get("stop") or x["text"] for x in walk] == ["Start", "Left onto Oak Rd", "Q1"]
    page = bob.get(f"/routes/{rid}/questions?q=Q2").data.decode()
    assert 'name="along" value="1" checked' in page and "along the way" in bob.get(f"/routes/{rid}/questions").data.decode()


def test_near_picker_places_spots_cards_and_markers(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Photos", PHOTO, kind="photo")
    page = bob.get(f"/routes/{rid}/photo-spots/P3").data.decode()
    assert 'id="near-picker"' in page and "near-picker.js" in page and 'name="near" id="near" value=""' in page
    assert 'data-value="@OAK"' in page and 'data-value="n:1"' in page          # Oak Rd has a label; the start doesn't
    # P3 near the start (no label yet): the line gets P3 as its label on Save version
    bob.post(f"/routes/{rid}/photo-spots/P3", {"title": "Bridge", "near": "n:1"})
    assert 'value="n:1"' in bob.get(f"/routes/{rid}/photo-spots/P3").data.decode()
    # P1, typed at a mileage, moved near Oak Rd; its typed position isn't lost
    bob.post(f"/routes/{rid}/photo-spots/P1", {"title": "Red barn", "near": "@OAK", "lat": "38.91", "lon": "-121.0"})
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    v = current(app)
    assert "0.00 | Start at the hall | P3" in v["text"]
    with app.app_context():
        import db
        got = {r_["stop_key"]: dict(r_) for r_ in db.all("SELECT * FROM route_stops WHERE route_version_id = ?", v["id"])}
    assert got["P3"]["place"] == "@P3" and "label_line" not in got["P3"]["options_json"]
    assert got["P1"]["place"] == "@OAK" and got["P1"]["lat"] == 38.91
    assert got["P2"]["place"] == "@OAK +0.20"                                     # untouched: keeps its offset
    walk, _, _ = walk_of(bob, rid)
    assert [x.get("stop") or x["text"] for x in walk] == ["Start at the hall", "P3", "Left onto Oak Rd", "P1", "P2", "Right onto Elm St"]
    # Anywhere takes a stop off its line
    bob.post(f"/routes/{rid}/photo-spots/P1", {"title": "Red barn", "near": "", "lat": "38.91", "lon": "-121.0"})
    with app.app_context():
        import db
        assert db.one("SELECT place FROM stop_drafts WHERE stop_key = 'P1'")["place"] == ""


def test_near_on_card_stops_and_markers(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Markers", MARKERS, kind="markers")
    assert 'id="near-picker"' in bob.get(f"/routes/{rid}/markers/M1").data.decode()
    poker = make_route(bob, "Poker", "[ROUTE]\n0.00 | Start\n1.00 | Left | MILL\n[STOPS]\nC1 | card | 38.9,-121 | | Mill", kind="poker")
    assert 'id="near-picker"' in bob.get(f"/routes/{poker}/card-stops/C1").data.decode()
    bob.post(f"/routes/{poker}/card-stops/C1", {"title": "Mill", "near": "@MILL", "how": "auto", "radius_ft": "150"})
    with app.app_context():
        import db
        d = db.one("SELECT place, lat, lon FROM stop_drafts WHERE stop_key = 'C1'")
    assert (d["place"], d["lat"], d["lon"]) == ("@MILL", 38.9, -121.0)          # the typed position kept as its position


TC_TSD = """[ODOMETER CHECK]
0.00 | Time check at the start | | | | TIME CHECK | 38.89500,-121.06500
0.00 | START: leave the lot
OUTPOINT | 0.00 | Out: the old school | CZT +20 | 30 | | | 38.90000,-121.06000
[RALLY]
1.50 | Right onto Lozanos Rd
2.80 | Checkpoint 1 | | | | CP 1 | 38.94057,-121.06000
3.40 | Left at the barn
"""


def test_tsd_time_checks_typed_zero_and_typed_positions(app, client):
    """A time check is a position only; a line typed 0.00 after the start is 0.000 again (even straight
    after the start); a control that already has a position (auto) says how far it is; Here replaces it."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", TC_TSD, kind="tsd")
    vid = current(app)["id"]
    walk, _, page = walk_of(bob, rid)
    got = [(x["text"], x["nomile"], x["restart"], x["auto"], x["mileage"]) for x in walk]
    assert got == [("Time check at the start", True, False, True, ""),          # no mileage, ever
                   ("START: leave the lot", False, False, False, "0.00"),        # the start: sets 0.000
                   ("Out: the old school", False, True, True, "0.00"),           # typed 0.00 again: restarts
                   ("Right onto Lozanos Rd", False, False, False, "1.50"),
                   ("Checkpoint 1", False, False, True, "2.80"),
                   ("Left at the barn", False, False, False, "3.40")]
    key = {x["text"]: x["key"] for x in walk}
    taps = {key["Time check at the start"]: {"where": "38.89510,-121.06510", "mileage": 0.017},   # a mileage is ignored
            key["START: leave the lot"]: {"where": "38.896,-121.065", "mileage": 0}}
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [], "from_start": True})
    assert r.status_code == 200
    lines = [x for x in current(app)["text"].splitlines() if "|" in x]
    assert lines[0] == "0.00 | Time check at the start | | | | TIME CHECK | 38.895100,-121.065100"
    assert lines[1] == "0.000 | START: leave the lot"


def test_drive_typed_zero_restarts():
    import measuring
    ls = measuring.lines("drive", "[ROUTE]\n0.00 | Start\n0.00 | Regroup at the gate\n1.00 | Left\n")
    assert [x["restart"] for x in ls] == [False, True, False]


def test_time_checks_only_on_the_rally_master_sheet():
    import sheet
    for mode, shown in (("participant", False), ("measure", False), ("master", True)):
        model = sheet.build_sheet({"data": TC_TSD, "kind": "tsd", "mode": mode, "start_time": "09:00:00"})
        text = str(model["blocks"])
        assert ("Time check at the start" in text) is shown, mode
        assert ("Checkpoint 1" in text) is (mode != "participant"), mode     # the measure sheet keeps checkpoints
