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
    assert ticked == ["3", "4"]           # line 5 has a note (a similar road name): unticked; line 6 wasn't followed
    assert 'data-pick="5" aria-label' in page and 'data-pick="6"' not in page
    back = bob.post(f"/map-mileages/use?rid={rid}", dict(form, results=results_of(page), fill="all", positions="1",
                                                         take=["3", "5"])).get_data(as_text=True)
    text = html.unescape(back.split('id="data"')[1].split("</textarea>")[0])
    assert "| STRAIGHT at Bee Rd.\n" in text and "1.24 | RIGHT on Carbondale Rd. | | " in text   # 4 unticked; '| |'
