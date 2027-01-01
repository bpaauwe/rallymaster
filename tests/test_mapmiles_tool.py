"""Mileages from the map, the tool (phase 2; tsd_rally/mapmiles/views.py): from the editor's form to a
start, the preview, and back to the editor with the figures in the text, not yet saved."""
import html
import re

import pytest

from test_mapmiles import K, grid
from test_route_management import make_route, row

import mapmiles  # noqa: F401
from mapmiles import store

COURSE = """[ROUTE]
| Start at the lot
| LEFT out of lot onto A St.
| STRAIGHT at Bee Rd.
| RIGHT on Carbondale Rd.
"""
START = f"0,{-30 * K:.7f}"


@pytest.fixture()
def road_map(app, tmp_path):
    path = tmp_path / "grid.sqlite"
    store.write(grid(), path)
    app.config["ROAD_MAP"] = str(path)
    yield str(path)
    app.config.pop("ROAD_MAP", None)


def premium(app, email):
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = ?", email)


@pytest.fixture()
def bob(app, client, road_map):
    bob = client().signup("Bob", "bob@example.com")
    premium(app, "bob@example.com")
    return bob


def editor_form(page):
    """The editor's form fields as the browser would send them (the text box and the details)."""
    data = {}
    for name, value in re.findall(r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"', page):
        data.setdefault(name, html.unescape(value))
    for name, value in re.findall(r'<textarea[^>]*name="([^"]+)"[^>]*>(.*?)</textarea>', page, re.S):
        data[name] = html.unescape(value)
    return data


def results_of(page):
    return html.unescape(re.search(r'<textarea name="results" hidden>(.*?)</textarea>', page, re.S).group(1))


def test_the_editor_offers_it_to_premium_members(app, client, road_map):
    amy = client().signup("Amy", "amy@example.com", plan="free")
    rid = make_route(amy, "Grid", COURSE, kind="drive")
    page = amy.get(f"/routes/{rid}/edit").get_data(as_text=True)
    assert "Mileages from the map need Premium." in page and 'formaction="/map-mileages' not in page
    assert amy.post(f"/map-mileages?rid={rid}", {"data": COURSE}).status_code == 403
    premium(app, "amy@example.com")
    page = amy.get(f"/routes/{rid}/edit").get_data(as_text=True)
    assert f'formaction="/map-mileages?rid={rid}"' in page and "data-save" in page
    assert 'formaction="/map-mileages"' in amy.get("/routes/new?kind=drive").get_data(as_text=True)   # new ones too


def test_no_map_no_button(app, client):
    bob = client().signup("Bob", "bob@example.com")
    premium(app, "bob@example.com")
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    assert "Mileages from the map" not in bob.get(f"/routes/{rid}/edit").get_data(as_text=True)


def test_from_the_start_to_the_editor(app, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive", description="Round the block")
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    form["description"] = "Round the block, twice"                         # typed in the editor, not saved
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert "Click the map at the start" in page and "Use these in the editor" not in page      # no position yet: the start first
    assert "Round the block, twice</textarea>" in page                           # the editor's fields ride along
    form["start"] = START
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert "Every turn followed" in page and "2 of 2 turns followed" in page
    got = results_of(page)
    assert '"3": ["0.00"' in got and '"4": ["0.62"' in got and '"5": ["1.24"' in got
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=got, fill="all", positions="1", take=["3", "4", "5"]))
    page = back.get_data(as_text=True)
    assert back.status_code == 200 and 'id="from-map-note"' in page and "3 mileages and 3 positions" in page
    text = html.unescape(re.search(r'<textarea name="data" id="data"[^>]*>(.*?)</textarea>', page, re.S).group(1))
    assert "0.62 | STRAIGHT at Bee Rd." in text and "1.24 | RIGHT on Carbondale Rd." in text
    assert "| Start at the lot" in text                                         # no turn: left as it was
    assert "Round the block, twice</textarea>" in page                          # nothing typed was lost
    assert 'value="Mileages from the map (road data: OpenStreetMap)"' in page    # the version's note
    assert row(app, "SELECT COUNT(*) n FROM route_versions WHERE route_id = ?", rid)["n"] == 1   # not saved
    v = row(app, "SELECT text FROM route_versions WHERE route_id = ?", rid)["text"]
    assert "0.62" not in v


def test_only_lines_without_a_mileage(app, bob):
    course = COURSE.replace("| STRAIGHT at Bee Rd.", "0.60 | STRAIGHT at Bee Rd.")
    rid = make_route(bob, "Grid", course, kind="drive")
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start=START)
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert 'name="fill" value="blank" checked' in page                         # some lines have one: only the blanks
    page = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=results_of(page), fill="blank", take=["3", "4", "5"])).get_data(as_text=True)
    assert "0.60 | STRAIGHT at Bee Rd." in page and "1.24 | RIGHT on Carbondale Rd." in page
    assert "38." not in page.split('id="data"')[1].split("</textarea>")[0] and "0.0000" not in page  # no positions asked


def test_a_tsd_rally_starts_again_after_its_odometer_check(app, bob):
    course = ("[ODOMETER CHECK]\n | LEFT out of lot onto A St.\n | STRAIGHT at Bee Rd.\n"
              "[RALLY]\nOUTPOINT | | RIGHT on Carbondale Rd. | TOD 09:50 | 30\n")
    rid = make_route(bob, "Grid TSD", course, kind="tsd")
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start=START)
    got = results_of(bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True))
    assert '"2": ["0.00"' in got and '"3": ["0.62"' in got
    assert '"5": ["0.00"' in got                                               # the out point is the rally's zero


def test_a_start_outside_the_map(app, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start="40.5,-121.0")
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert "outside the area the road map covers" in page and "Use these in the editor" not in page


def test_a_new_course_comes_back_unsaved(app, bob):
    form = {"data": COURSE, "kind": "drive", "title": "Grid sketch", "start": START}
    page = bob.post("/map-mileages", form).get_data(as_text=True)
    back = bob.post("/map-mileages/use", dict(form, results=results_of(page), fill="all", take=["3", "4", "5"])).get_data(as_text=True)
    assert "0.62 | STRAIGHT at Bee Rd." in back and 'value="Grid sketch"' in back
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 0


def test_not_on_an_events_own_copy(app, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive", visibility="public")
    bob.post("/events/new", {"club_id": "personal", "route_id": rid})
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/events/{eid}/route/own-copy")
    copy = row(app, "SELECT id FROM routes WHERE event_id = ?", eid)["id"]
    assert "Mileages from the map" not in bob.get(f"/routes/{copy}/edit").get_data(as_text=True)
    assert bob.post(f"/map-mileages?rid={copy}", {"data": COURSE, "start": START}).status_code == 400


def test_only_its_editors(app, client, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    assert ann.post(f"/map-mileages?rid={rid}", {"data": COURSE, "start": START}).status_code in (403, 404)


def test_only_the_ticked_lines(app, bob):
    course = COURSE + "| LEFT on Nowhere Rd.\n"
    rid = make_route(bob, "Grid", course, kind="drive")
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start=START)
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    ticked = re.findall(r'<input type="hidden" name="take" value="(\d+)"', page)
    assert ticked == ["2", "3", "4"]      # 2: the start line takes the start pin; 5 has a note (a similar road
    assert "the start pin&#39;s position" in page or "the start pin's position" in page   # name): unticked; 6 not followed
    assert 'data-pick="5" aria-label' in page and 'data-pick="6"' not in page
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=results_of(page), fill="all", positions="1",
                                                         take=["3", "5"])).get_data(as_text=True)
    text = html.unescape(back.split('id="data"')[1].split("</textarea>")[0])
    assert "| STRAIGHT at Bee Rd.\n" in text and "1.24 | RIGHT on Carbondale Rd. | | " in text   # 4 unticked; '| |'


# ---------------------------------------------------------------- phase 3: estimated, not measured

def save_from_map(bob, rid):
    """Run the tool on the saved course, use every figure, and save what comes back to the editor."""
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start=START)
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=results_of(page), fill="all",
                                                         take=["3", "4", "5"])).get_data(as_text=True)
    assert 'name="from_map" value="1"' in back
    saved = editor_form(back)
    saved["action"] = "save"
    assert bob.post(f"/routes/{rid}/save", saved).status_code == 302


def test_saved_mileages_from_the_map_are_marked(app, client, bob):
    import perms
    rid = make_route(bob, "Grid", COURSE, kind="drive", visibility="public")
    assert 'id="estimated-note"' not in bob.get(f"/routes/{rid}").get_data(as_text=True)
    save_from_map(bob, rid)
    r = row(app, "SELECT * FROM routes WHERE id = ?", rid)
    with app.app_context():
        assert r["mileages_from_map"] == perms.today()
    assert "0.62 | STRAIGHT at Bee Rd." in row(app, "SELECT text FROM route_versions WHERE id = ?", r["current_version_id"])["text"]
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    for who in (bob, client()):
        page = who.get(f"/routes/{rid}").get_data(as_text=True)
        assert 'id="estimated-note"' in page and "Drive and measure the course before an event." in page
    assert "setting <b>Last measured</b>" in bob.get(f"/routes/{rid}").get_data(as_text=True)          # editors: how
    assert "setting <b>Last measured</b>" not in client().get(f"/routes/{rid}").get_data(as_text=True)
    assert 'id="estimated-note"' in bob.get(f"/routes/{rid}/edit").get_data(as_text=True)


def test_measuring_clears_the_mark(app, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    save_from_map(bob, rid)
    import db
    with app.app_context():
        db.run("UPDATE routes SET measured_on = '2020-01-01' WHERE id = ?", rid)      # measured before: still marked
    assert 'id="estimated-note"' in bob.get(f"/routes/{rid}").get_data(as_text=True)
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    import perms
    with app.app_context():
        today = perms.today()
    bob.post(f"/routes/{rid}/save", dict(form, measured_on=today, action="save"))       # Last measured, set by hand
    assert 'id="estimated-note"' not in bob.get(f"/routes/{rid}").get_data(as_text=True)


def test_a_measuring_drive_from_the_start_clears_it(app, bob):
    from test_drive_positions import post_measure
    from test_measuring import walk_of
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    save_from_map(bob, rid)
    walk = walk_of(bob, rid)[0]
    vid = row(app, "SELECT current_version_id v FROM routes WHERE id = ?", rid)["v"]
    key = {x["text"]: x["key"] for x in walk}
    taps = {key["LEFT out of lot onto A St."]: {"where": "0,0", "mileage": 0},
            key["STRAIGHT at Bee Rd."]: {"where": "0.009,0", "mileage": 0.64}}
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [], "from_start": False})
    assert r.status_code == 200
    assert 'id="estimated-note"' in bob.get(f"/routes/{rid}").get_data(as_text=True)    # part of it: still marked
    vid = row(app, "SELECT current_version_id v FROM routes WHERE id = ?", rid)["v"]
    r = post_measure(bob, rid, {"version": vid, "taps": taps, "track": [], "from_start": True})
    assert r.status_code == 200
    assert 'id="estimated-note"' not in bob.get(f"/routes/{rid}").get_data(as_text=True)


def test_events_say_so(app, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    save_from_map(bob, rid)
    bob.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Grid Day"})
    eid = row(app, "SELECT id FROM events")["id"]
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "The course's mileages are from the map" in page and "this rally's times" not in page
    bob.post(f"/routes/{rid}/copy")
    copy = row(app, "SELECT * FROM routes WHERE copied_from_id = ? AND event_id IS NULL", rid)
    assert copy["mileages_from_map"]                                                   # a copy keeps the mark


# ---------------------------------------------------------------- speeds and driving time

def test_the_preview_times_the_course(app, bob):
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start=START)
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert "About 0:03 to drive" in page and "1.2 mi at 22 mph on average" in page
    assert "No posted limits on these roads in the map" in page
    assert ">1:34<div" in page or "1:34" in page                            # the stretch to Bee Rd.
    assert 'name="set_driving_time" value="1" checked' in page
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=results_of(page), fill="all", take=["3", "4", "5"],
                                                         set_driving_time="1", map_driving_time="0:03")).get_data(as_text=True)
    assert "a Driving time of 0:03 in Course details" in back and 'value="0:03"' in back


def test_a_tsd_speed_over_the_posted_limit_is_flagged(app, bob, tmp_path):
    m = grid()
    for nbrs in m.adj.values():
        for b, (tags, length) in list(nbrs.items()):
            if tags.get("name") == "A Street":
                tags["maxspeed"] = "35 mph"
    path = tmp_path / "posted.sqlite"
    store.write(m, path)
    app.config["ROAD_MAP"] = str(path)
    course = "[RALLY]\nOUTPOINT | 0.00 | LEFT out of lot onto A St. | TOD 09:50 | 45\n | STRAIGHT at Bee Rd.\n"
    rid = make_route(bob, "Fast", course, kind="tsd")
    form = dict(editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True)), start=START)
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert "rally speed 45 mph is over the posted 35 mph on A Street" in page and "limit 35" in page
    assert "1 stretch</b> has a rally speed above the posted limit" in page
    assert 'name="take" value="3"' in page                                  # a speed note doesn't untick the line


# ---------------------------------------------------------------- the gaps: Table editor, start view, Place

TSD_GRID = ("[ODOMETER CHECK]\n | LEFT out of lot onto A St.\n | STRAIGHT at Bee Rd.\n"
            "[RALLY]\nOUTPOINT | | RIGHT on Carbondale Rd. | TOD 09:50 | 30\n")


def test_the_table_editor_has_it_too(app, bob):
    import json
    rid = make_route(bob, "Grid TSD", TSD_GRID, kind="tsd")
    page = bob.get(f"/routes/{rid}/table").get_data(as_text=True)
    assert f'formaction="/routes/{rid}/table/map-mileages"' in page
    rows = json.loads(html.unescape(page.split('id="tt-data" type="application/json">')[1].split("</script>")[0]))
    page = bob.post(f"/routes/{rid}/table/map-mileages", {"rows": json.dumps(rows)}).get_data(as_text=True)
    assert "Click the map at the start" in page and f'href="/routes/{rid}/table">Grid TSD</a>' in page
    form = {"data": html.unescape(re.search(r'<textarea name="data" hidden>(.*?)</textarea>', page, re.S).group(1)),
            "back": "table", "start": START}
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    ticked = re.findall(r'<input type="hidden" name="take" value="(\d+)"', page)
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=results_of(page), fill="all", take=ticked,
                                                         set_driving_time="1", map_driving_time="0:04")).get_data(as_text=True)
    assert 'id="tt-data"' in back and 'id="from-map-note"' in back and 'name="from_map" value="1"' in back
    rows = json.loads(html.unescape(back.split('id="tt-data" type="application/json">')[1].split("</script>")[0]))
    assert [r.get("mileage") for r in rows if r.get("type") in ("line", "out")][:3] == ["0.00", "0.62", ""]   # 3rd: a note
    saved = bob.post(f"/routes/{rid}/table", {"rows": json.dumps(rows), "from_map": "1", "driving_time": "0:04",
                                              "note": "Mileages from the map (road data: OpenStreetMap)"})
    assert saved.status_code == 302
    r = row(app, "SELECT * FROM routes WHERE id = ?", rid)
    assert r["mileages_from_map"] and r["driving_time_s"] == 240


def test_the_start_map_opens_near_the_course(app, bob):
    course = COURSE.replace("| RIGHT on Carbondale Rd.", "| RIGHT on Carbondale Rd. | | 0.018,0.0001")
    rid = make_route(bob, "Grid", course, kind="drive")
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert "Click the map at the start" in page                              # a later line's position isn't the start
    assert 'data-view="[0.0001, 0.018, 0.0001, 0.018]"' in page              # but the map opens on it
    page = bob.post(f"/map-mileages?rid={rid}", dict(form, region=["999999"])).get_data(as_text=True)
    assert 'data-view="[0.0001' in page


def test_a_region_box_opens_the_map(app, bob):
    import db
    import regions
    with app.app_context():
        rid_region = db.one("SELECT id FROM regions WHERE box != '' ORDER BY id LIMIT 1")
        box = db.one("SELECT box FROM regions WHERE id = ?", rid_region["id"])["box"]
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    page = bob.post(f"/map-mileages?rid={rid}", dict(form, region=[str(rid_region["id"])])).get_data(as_text=True)
    s, w, n, e = (float(v) for v in box.split(","))
    assert f'data-view="[{w}, {s}, {e}, {n}]"' in page.replace(".0,", ",").replace(".0]", "]") or f"[{w:g}" in page


def test_place_measures_along_the_roads(app, bob):
    r = bob.c.post("/map-mileages/measure", json={"from": [0, 0], "to": [1990 * K, 20 * K]},
                   headers={"X-CSRF-Token": bob.token()})
    d = r.get_json()
    assert d["ok"] and round(d["miles"] * 1609.344, -1) == 2000 and d["lat"] == pytest.approx(2000 * K, abs=1e-5)
    assert len(d["path"]) == 3 and d["seconds"] > 0
    far = bob.c.post("/map-mileages/measure", json={"from": [0, 0], "to": [0.5, 0.5]}, headers={"X-CSRF-Token": bob.token()})
    assert far.get_json()["ok"] is False and "No road near that point" in far.get_json()["error"]
    assert 'data-place="6"' in bob.post("/map-mileages", {"data": COURSE + "| LEFT on Nowhere Rd.\n", "kind": "drive",
                                                         "start": START}).get_data(as_text=True)


def test_every_line_on_the_map_can_be_moved(app, bob):
    page = bob.post("/map-mileages", {"data": COURSE + "| LEFT on Nowhere Rd.\n", "kind": "drive",
                                      "start": START}).get_data(as_text=True)
    assert re.search(r'data-place="4"[^>]*>Move</button>', page)               # on the map: Move (or drag its pin)
    assert re.search(r'data-place="6"[^>]*>Place</button>', page)              # not on the map: Place
    assert '"section": 0' in html.unescape(page) and '"zero": false' in html.unescape(page)


def test_lines_placed_before_stay_placed(app, bob):
    """Place a line, use it in the editor, change some wording, and run the tool again: the line is where
    it was put (its position is in the course now), not where the map would put it."""
    where = f"{2000 * K:.7f},{900 * K:.7f}"
    page = bob.post("/map-mileages", {"data": COURSE + f"| LEFT on Nowhere Rd. | | {where}\n", "kind": "drive",
                                      "start": START}).get_data(as_text=True)
    got = __import__("json").loads(results_of(page))
    assert got["6"][0] == "1.80"                    # 2,900 m: Carbondale Rd, then 900 m on and "at the course&#39;s own position" in page
    assert 'name="take" value="6"' in page


def test_slow_steps_show_that_they_are_working(app, bob):
    rid = make_route(bob, "Loop", COURSE, kind="drive")
    page = bob.get(f"/routes/{rid}/edit").get_data(as_text=True)
    assert 'data-busy="Following the instructions on the map' in page and "busy.js" in page
    run = bob.post("/map-mileages", {"data": COURSE, "kind": "drive", "start": START}).get_data(as_text=True)
    assert re.search(r'id="mm-run" data-busy=', run)


def test_a_run_the_host_stops_says_so(app, bob, monkeypatch):
    from mapmiles import views
    monkeypatch.setattr(views, "measure", lambda *a, **k: __import__("os")._exit(9))
    page = bob.post("/map-mileages", {"data": COURSE, "kind": "drive", "start": START}).get_data(as_text=True)
    assert "stopped following the course before it finished" in page


def test_the_wording_is_changed_in_the_preview(app, bob):
    """Edit, Add after and Delete (apply_edits): followed again with the new wording, which Use these takes
    back to the editor, unsaved."""
    rid = make_route(bob, "Grid", COURSE + "| LEFT on Nowhere Ln.\n", kind="drive")
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    form["start"] = START
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    assert 'data-raw="STRAIGHT at Bee Rd."' in page and 'data-edit="5"' in page
    edited = dict(form, edit_4="STRAIGHT at Bee Rd. (watch for bikes)", add_4_1="NOTE: Regroup here")
    edited["del"] = "6"
    page = bob.post(f"/map-mileages?rid={rid}", edited).get_data(as_text=True)
    assert "3 changes to the wording" in page and "Every turn followed" in page
    form2 = editor_form(page)
    text = form2["data"]
    assert "| STRAIGHT at Bee Rd. (watch for bikes)" in text and "NOTE | Regroup here" in text and "Nowhere" not in text
    assert "edit_4" not in page.split('id="mm-start-form"')[1].split("</form>")[0]     # used, not sent again
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form2, results=results_of(page), fill="all", positions="1",
                                                        take=["3", "4", "6"])).get_data(as_text=True)
    out = html.unescape(re.search(r'<textarea name="data" id="data"[^>]*>(.*?)</textarea>', back, re.S).group(1))
    assert "0.62 | STRAIGHT at Bee Rd. (watch for bikes)" in out and "NOTE | Regroup here" in out
    assert "1.24 | RIGHT on Carbondale Rd." in out and "Nowhere" not in out
    assert row(app, "SELECT COUNT(*) n FROM route_versions WHERE route_id = ?", rid)["n"] == 1


def test_lines_placed_or_moved_stay_through_follow_again(app, bob):
    """A line placed or moved on the map rides along with Follow again ('placed'), renumbered after edits,
    and stays where it was put, in that run and the ones after."""
    import json
    rid = make_route(bob, "Grid", COURSE, kind="drive")
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    form["start"] = START
    page = bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True)
    got = json.loads(results_of(page))
    lat, lon = got["5"][1]
    moved = [round(lat, 5), round(lon - 0.4 * K, 5)]            # Carbondale Rd., moved along the road
    again = dict(form, placed=json.dumps({"5": moved}), add_3_1="NOTE: Regroup at the corner")
    page = bob.post(f"/map-mileages?rid={rid}", again).get_data(as_text=True)
    got2 = json.loads(results_of(page))
    assert got2["6"][1] == moved                                 # line 5 is line 6 now, still where it was put
    assert "where you put it" in page
    field = html.unescape(re.search(r'name="placed" id="mm-placed" value="([^"]*)"', page).group(1))
    assert json.loads(field) == {"6": moved}                     # and carried on to the next Follow again
    page = bob.post(f"/map-mileages?rid={rid}", dict(editor_form(page), start=START, placed=field)).get_data(as_text=True)
    assert json.loads(results_of(page))["6"][1] == moved


def test_lines_outside_the_road_map_say_so(app, bob):
    """A course that runs off the road map (Bob's Davis to Jenner run, west of 122.0° W): its lines there say
    so and get nothing from the map, and the page says where the map ends."""
    course = COURSE + "| LEFT on Far Away Rd. | | 0.5,-60.0\n| RIGHT on Further Rd. | | 0.6,-61.0\n"
    rid = make_route(bob, "Grid", course, kind="drive")
    form = editor_form(bob.get(f"/routes/{rid}/edit").get_data(as_text=True))
    form["start"] = START
    page = html.unescape(bob.post(f"/map-mileages?rid={rid}", form).get_data(as_text=True))
    assert "Lines 5 to 6 are outside the area the road map covers (it has nothing west of" in page
    assert page.count("outside the road map: it can't follow this part") == 2
    got = results_of(page)
    assert '"6"' not in got and '"7"' not in got


def test_a_run_of_zeros_isnt_a_string_of_odometer_resets():
    import measuring
    from mapmiles.views import zero_lines
    body = "[ROUTE]\n0.00 | Start\n2.10 | LEFT on A St.\n0.00 | RIGHT on B St.\n0.00 | LEFT on C St.\n0.00 | RIGHT on D St.\n"
    assert zero_lines("drive", body, measuring.lines("drive", body)) == set()
    reset = "[ROUTE]\n0.00 | Start\n2.10 | LEFT on A St.\n0.00 | RIGHT on B St.\n0.40 | LEFT on C St.\n"
    assert zero_lines("drive", reset, measuring.lines("drive", reset)) == {4}


def test_a_first_turn_typed_zero_is_where_the_odometer_is_zeroed():
    """After a "Start at..." line without a mileage, a 0.00 on the first turn is the odometer's zero: the map
    counts from there (Bob, Dec 31: the Cameron Park loop's 'Right on Cameron Park Dr.' at 0.00, not 0.11)."""
    import measuring
    from mapmiles.views import zero_lines
    body = "[ROUTE]\n| Start at the lot || 38.65747,-120.97100\n0.00 | Right on A St.\nLeft on B St.\n"
    assert zero_lines("drive", body, measuring.lines("drive", body)) == {3}
    started = "[ROUTE]\n0.00 | Start at the lot\nRight on A St.\n"          # already zero at the start
    assert zero_lines("drive", started, measuring.lines("drive", started)) == set()
    two = "[ROUTE]\n| Start at the lot\n0.00 | Right on A St.\n0.00 | Left on B St.\n"   # a run of 0.00s
    assert zero_lines("drive", two, measuring.lines("drive", two)) == set()
