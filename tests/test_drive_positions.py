"""Drive mode, step 2: positions on group drive lines (drive.py), the Positions page and the route's
line (drive_positions.py)."""
import json

from test_route_management import make_route, row

DRIVE = """[BEFORE]
Meet at the Grange hall.
[ROUTE]
0.00 | Start at the Grange hall | | 38.9312,-121.0587
0.45 | Right onto Main St
NOTE | Regroup at the store
2.10 | **Right** at the T onto County Rd 5 | CR5
[AFTER]
Lunch at the park.
"""


def test_the_fourth_field_is_a_position():
    import drive
    sections, errors = drive.parse_input(DRIVE)
    rows = [r for s in sections for r in s.rows]
    assert errors == [] and rows[0].where == (38.9312, -121.0587) and rows[1].where is None
    _, errors = drive.parse_input("1.0 | Left | | north of here\n2.0 | Right | | 38.9,-121.0 | extra")
    assert any("isn't latitude,longitude" in e for e in errors) and any("extra fields" in e for e in errors)
    assert drive.parse_where("38.9412, -121.036") == (38.9412, -121.036) and drive.parse_where("95,10") is None


def test_positions_never_print(app, client):
    bob = client().signup("Bob", "bob@example.com")
    page = bob.post("/generate", {"data": DRIVE, "kind": "drive", "mode": "participant", "title": "Drive"}).data.decode()
    import re
    shown = re.sub(r"<textarea.*?</textarea>|<input[^>]*>", "", page, flags=re.S)     # the form to make the PDF keeps the text
    assert "Start at the Grange hall" in shown and "38.9312" not in shown and "-121.0587" not in shown


def test_set_fields():
    import drive_positions as dp
    body = "0.00 | Start\n0.45 | Right onto Main St | MAIN\nNOTE | Regroup\nLeft at the light"
    out = dp.set_fields(body, {1: "38.900000,-121.000000", 2: "38.910000,-121.010000", 3: "38.92,-121.02",
                               4: "38.93,-121.03"})
    assert out.split("\n") == ["0.00 | Start |  | 38.900000,-121.000000", "0.45 | Right onto Main St | MAIN | 38.910000,-121.010000",
                               "NOTE | Regroup |  | 38.92,-121.02", "| Left at the light |  | 38.93,-121.03"]
    assert dp.set_fields(out, {1: "", 2: ""}).split("\n")[:2] == ["0.00 | Start", "0.45 | Right onto Main St | MAIN"]
    assert dp.set_fields(body, {1: ("38.9,-121.0", "0.012")}).split("\n")[0] == "0.012 | Start |  | 38.9,-121.0"


def test_positions_page_saves_a_version(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", DRIVE, kind="drive")
    assert f'href="/routes/{rid}/positions"' in bob.get(f"/routes/{rid}").data.decode()
    page = bob.get(f"/routes/{rid}/positions").data.decode()
    assert "1 of 4 lines have a position" in page and "Right at the T onto County Rd 5" in page and "positions.js" in page
    vid = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    rows = json.loads(__import__("html").unescape(page.split('data-rows="')[1].split('"')[0]))
    lines = {r["text"]: r["line"] for r in rows}
    bob.post(f"/routes/{rid}/positions", {"version": vid, "positions": json.dumps(
        {lines["Right onto Main St"]: "38.934,-121.0551", lines["Start at the Grange hall"]: "", "999": "1,1"})})
    v = row(app, "SELECT * FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")
    assert v["number"] == 2 and v["note"] == "Positions: 2 instructions"
    assert "0.45 | Right onto Main St |  | 38.934000,-121.055100" in v["text"] and "0.00 | Start at the Grange hall\n" in v["text"]
    assert "Saved as version 2." in bob.get(f"/routes/{rid}/positions").data.decode()
    bob.post(f"/routes/{rid}/positions", {"version": vid, "positions": json.dumps({lines["Right onto Main St"]: "38.9,-121"})})
    assert row(app, "SELECT COUNT(*) AS n FROM route_versions")["n"] == 2          # an old version: refused
    assert "was saved somewhere else" in bob.get(f"/routes/{rid}/positions").data.decode()


def test_positions_page_is_for_editors_of_group_drives(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", DRIVE, kind="drive")
    tsd = make_route(bob, "Autumn Classic")
    assert bob.get(f"/routes/{tsd}/positions").status_code == 404
    ann = client().signup("Ann", "ann@example.com")
    assert ann.get(f"/routes/{rid}/positions").status_code == 403


def test_the_routes_line(app, client):
    import drive_positions as dp
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", DRIVE, kind="drive")
    pts = [(38.9 + i * 0.00005, -121.0) for i in range(200)]          # about 5.5 m apart, 1.1 km
    with app.app_context():
        kept = dp.save_track(rid, 1, pts, 1)
        assert 35 <= len(kept) <= 40 and kept[-1] == [round(pts[-1][0], 6), -121.0]
        assert dp.track_of(rid) == kept
    assert "The blue line is the route" in bob.get(f"/routes/{rid}/positions").data.decode()


# ---------------------------------------------------------------- step 3: Drive & Measure

TWO = """[ROUTE]
0.00 | Start at the Grange hall
@0.45 | Right onto Main St
NOTE | Regroup at the store
2.10 | Right at the T
[ROUTE: After lunch]
0.00 | Left out of the park
1.20 | Finish
"""


def post_measure(c, rid, body):
    import json as _json
    return c.c.post(f"/routes/{rid}/measure", data=_json.dumps(body), content_type="application/json",
                    headers={"X-CSRF-Token": c.token()})


def test_measure_page(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", TWO, kind="drive")
    page = bob.get(f"/routes/{rid}/measure").data.decode()
    assert "Start measuring" in page and "measure.js" in page and "tripmeter.js" in page and "<svg" in page
    assert "My Dashboard</a> /" not in page and "Breadcrumb" not in page     # a screen of its own
    rows = json.loads(__import__("html").unescape(page.split('data-walk="')[1].split('"')[0]))
    assert [r["restart"] for r in rows] == [False, False, False, False, True, False]
    assert f'href="/routes/{rid}/measure"' in bob.get(f"/routes/{rid}/positions").data.decode()


def test_measuring_drive_saves_mileages_positions_and_line(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", TWO, kind="drive")
    vid = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    page = bob.get(f"/routes/{rid}/measure").data.decode()
    rows = json.loads(__import__("html").unescape(page.split('data-walk="')[1].split('"')[0]))
    ln = [r["line"] for r in rows]
    taps = {ln[0]: {"where": "38.93,-121.05", "mileage": 0}, ln[1]: {"where": "38.935,-121.05", "mileage": 0.4521},
            ln[2]: {"where": "38.94,-121.05", "mileage": 1.0}, ln[4]: {"where": "38.95,-121.04", "mileage": 0},
            ln[5]: {"where": "38.96,-121.04", "mileage": 1.234}}           # line 4 (2.10) skipped
    track = [[38.93 + i * 0.0003, -121.05] for i in range(100)]
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": track})
    assert r.status_code == 200 and r.get_json()["ok"] is True
    v = row(app, "SELECT * FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")
    assert v["number"] == 2 and v["note"] == "Measured with Drive & Measure: 5 lines"
    lines = [x for x in v["text"].splitlines() if "|" in x]
    assert lines == ["0.000 | Start at the Grange hall |  | 38.930000,-121.050000",
                     "@0.452 | Right onto Main St |  | 38.935000,-121.050000",
                     "NOTE | Regroup at the store |  | 38.940000,-121.050000",
                     "2.10 | Right at the T",
                     "0.000 | Left out of the park |  | 38.950000,-121.040000",
                     "1.234 | Finish |  | 38.960000,-121.040000"]
    import drive_positions as dp
    with app.app_context():
        assert len(dp.track_of(rid)) > 30
    assert "Saved as version 2: 5 lines measured." in bob.get(f"/routes/{rid}/positions").data.decode()
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": []})        # the old version
    assert r.status_code == 409 and "still on this phone" in r.get_json()["error"]


def test_measure_is_for_editors(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", TWO, kind="drive")
    ann = client().signup("Ann", "ann@example.com")
    assert ann.get(f"/routes/{rid}/measure").status_code == 403
    vid = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    assert post_measure(ann, rid, {"version": vid, "taps": {}}).status_code == 403
    assert bob.c.post(f"/routes/{rid}/measure", data="{}", content_type="application/json").status_code == 400   # no token


def test_trip_meter_ignores_gps_wander():
    """tests/js/tripmeter_test.js: a parked car adds nothing; drives at 9 to 60 mph read within a few percent."""
    import os
    import shutil
    import subprocess
    import pytest
    if shutil.which("node") is None:
        pytest.skip("Node isn't installed")
    r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "js", "tripmeter_test.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr + r.stdout


def test_measuring_part_of_the_route(app, client):
    """Start at a later instruction: only the lines tapped change, and the route keeps its line."""
    import drive_positions as dp
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", TWO, kind="drive")
    with app.app_context():
        full = dp.save_track(rid, 1, [(38.9 + i * 0.001, -121.0) for i in range(50)], 1)
    vid = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    page = bob.get(f"/routes/{rid}/measure").data.decode()
    assert 'id="ms-from"' in page and "Start at" in page
    rows = json.loads(__import__("html").unescape(page.split('data-walk="')[1].split('"')[0]))
    ln = [r["line"] for r in rows]
    taps = {ln[1]: {"where": "38.935,-121.05", "mileage": 0.45}, ln[3]: {"where": "38.94,-121.05", "mileage": 2.163}}
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [[38.935, -121.05], [38.94, -121.05]], "from_start": False})
    assert r.status_code == 200
    v = row(app, "SELECT * FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")
    lines = [x for x in v["text"].splitlines() if "|" in x]
    assert lines[0] == "0.00 | Start at the Grange hall" and lines[1] == "@0.450 | Right onto Main St |  | 38.935000,-121.050000"
    assert lines[3] == "2.163 | Right at the T |  | 38.940000,-121.050000" and lines[5] == "1.20 | Finish"
    with app.app_context():
        assert dp.track_of(rid) == full                     # the whole line from the full drive stays
