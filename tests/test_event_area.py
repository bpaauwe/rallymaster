"""The event area, step 2 (area.py): the rectangle around the stops, the Event area section, and
tracking for a photo or Q&A rally that has one."""
import json
import time

import pytest

from conftest import set_stage
from test_auto_checkins import send
from test_event_stages import add_team, join
from test_route_management import make_route, row

# Three photo spots: 2 km apart north-south, 1.3 km east-west; one not placed.
PHOTO = """[ROUTE]
0.00 | Right onto Main St
[STOPS]
P1 | photo | 38.9,-121.0 | | Red barn
P2 | photo | 38.918,-121.0 | | Water tower
P3 | photo | 38.91,-120.985 | | Covered bridge
P4 | photo | | | Never placed
"""
MI = 1609.344


@pytest.fixture()
def photo(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Foothills Photo Rally", PHOTO, kind="photo")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Foothills", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    import area
    area.forget()
    return bob, eid


def event(app, eid):
    import db
    with app.app_context():
        return db.one("SELECT * FROM events WHERE id = ?", eid)


def with_app(app, fn, *args):
    with app.test_request_context():
        return fn(*args)


def test_the_rectangle_holds_the_stops_plus_the_margin(app, photo):
    import area
    bob, eid = photo
    sh = with_app(app, area.shape, event(app, eid))
    assert sh["n"] == 3 and sh["inner"] == (38.9, -121.0, 38.918, -120.985)
    s, w, n, e = sh["outer"]
    assert abs((38.9 - s) * area.M_PER_DEG - MI) < 1 and abs((n - 38.918) * area.M_PER_DEG - MI) < 1
    assert abs(sh["height_m"] - (2003.8 + 2 * MI)) < 5 and abs(sh["width_m"] - (1300 + 2 * MI)) < 15
    assert with_app(app, area.of, event(app, eid)) is None                 # not turned on yet


def test_outside_allows_for_accuracy():
    import area
    box = (38.9, -121.0, 38.918, -120.985)
    assert area.past_edge_m(box, 38.91, -120.99) == 0
    assert abs(area.past_edge_m(box, 38.918 + 30 / area.M_PER_DEG, -120.99) - 30) < 0.01
    assert area.is_outside(box, 38.918 + 30 / area.M_PER_DEG, -120.99, 5)
    assert not area.is_outside(box, 38.918 + 15 / area.M_PER_DEG, -120.99, 50)         # within 20 m of accuracy
    assert area.is_outside(box, 38.918 + 25 / area.M_PER_DEG, -120.99, 50)


def test_event_area_section_and_saving(app, photo):
    bob, eid = photo
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'id="area"' in page and "Warn teams that leave the event area" in page and "around the <b>3 photo spots</b>" in page
    assert "leaflet.js" in page and "area-map.js" in page and "<b>1 mi</b> margin" in page
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "0.5"})
    import area
    with app.app_context():
        r = area.rules(event(app, eid))
    assert r == {"on": True, "margin_m": pytest.approx(MI / 2, abs=0.1)}
    page = bob.get(f"/events/{eid}").data.decode()
    assert "Event area saved." in page and "on · " in page and 'value="0.5"' in page
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "30"})
    assert "The margin must be from 0.25 to 10" in bob.get(f"/events/{eid}").data.decode()
    with app.app_context():
        assert area.rules(event(app, eid))["margin_m"] == pytest.approx(MI / 2, abs=0.1)
    bob.post(f"/events/{eid}/area", {"margin": "0.5"})
    with app.app_context():
        assert area.rules(event(app, eid))["on"] is False


def test_needs_two_stops_with_a_position(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "One spot", "[ROUTE]\n0.00 | Start\n[STOPS]\nP1 | photo | 38.9,-121.0 | | Red barn\nP2 | photo\n",
                     kind="photo")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "One", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    page = bob.get(f"/events/{eid}").data.decode()
    assert "Give at least two photo spots a position to use an event area." in page and "leaflet.js" not in page
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "1"})
    import area
    with app.app_context():
        assert area.rules(event(app, eid))["on"] is False


def test_closed_event_cant_change_it(app, photo):
    bob, eid = photo
    set_stage(bob, eid, "closed")
    assert bob.post(f"/events/{eid}/area", {"on": "1", "margin": "1"}).status_code == 403


def test_a_photo_rally_with_an_area_tracks(app, photo, client):
    bob, eid = photo
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    assert "track.js" not in phone.get("/team/").data.decode()
    assert send(phone, [])[0] == 403
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "1"})
    assert "track.js" in phone.get("/team/").data.decode()
    t = int(time.time() * 1000) - 60_000
    code, j = send(phone, [{"t": t, "lat": 38.91, "lon": -120.99, "acc": 5, "speed": 10}])
    assert code == 200 and j["stored"] == 1
    page = bob.get(f"/events/{eid}").data.decode()
    assert "Keep positions for" in page


def test_join_page_mentions_the_area(app, photo, client):
    bob, eid = photo
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "1"})
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    code = row(app, "SELECT join_code FROM teams")["join_code"]
    page = client().get(f"/join/{code}").data.decode()
    assert "<b>Your position:</b> your phone warns you if you leave the event area, so while the event runs" in page


# ---------------------------------------------------------------- step 3: warnings and the board

def fix(t, lat, lon=-120.99, acc=5):
    return {"t": t, "lat": lat, "lon": lon, "acc": acc, "speed": 10}


@pytest.fixture()
def running(app, photo, client):
    """The photo rally with an area (a quarter mile past the spots), active and running, one phone."""
    bob, eid = photo
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "0.25"})
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    add_team(bob, eid, "Dust Devils", 5)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    return bob, eid, phone


NORTH = 38.918 + 600 / 111320           # 600 m north of the northernmost spot: 200 m outside


def test_periods_need_two_readings():
    import area
    box = (38.9, -121.0, 38.918, -120.985)
    F = lambda t, lat, acc=5: {"at_ms": t, "lat": lat, "lon": -120.99, "accuracy_m": acc}  # noqa: E731
    fx = [F(0, 38.91), F(1, 38.93), F(2, 38.91), F(3, 38.93), F(4, 38.93), F(5, 38.91), F(6, 38.93),
          F(7, 38.91), F(8, 38.91), F(9, 38.93)]
    assert area.periods(box, fx) == [(3, 7)]
    assert area.periods(box, fx + [F(10, 38.93)]) == [(3, 7), (9, None)]
    assert area.periods(box, [F(0, 38.918 + 15 / 111320, 50), F(1, 38.918 + 15 / 111320, 50)]) == []   # accuracy


def test_phone_gets_the_area_and_the_warning(app, running):
    bob, eid, phone = running
    page = phone.get("/team/").data.decode()
    assert 'id="area-warn"' in page and "outside the event area</b><span>Turn around and head back toward the course." in page
    import re
    box = [float(v) for v in re.search(r'data-area="([^"]+)"', page).group(1).split(",")]
    assert len(box) == 4 and box[0] < 38.9 and box[2] > 38.918


def test_no_area_no_warning(app, photo, client):
    bob, eid = photo
    bob.post(f"/events/{eid}/area", {"margin": "0.25"})          # off
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    page = phone.get("/team/").data.decode()
    assert 'id="area-warn"' not in page and 'data-area=""' in page


def test_board_flags_a_team_outside(app, running):
    bob, eid, phone = running
    t0 = int(time.time() * 1000) - 7 * 60_000
    send(phone, [fix(t0, 38.91), fix(t0 + 60_000, NORTH), fix(t0 + 120_000, NORTH)])
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert d["area"] and d["counts"]["outside"] == 1 and d["map"] is True
    t = next(x for x in d["teams"] if x["name"] == "Gravel Travelers")
    assert t["outside"] is True and t["outside_min"] == 6 and t["lat"] == pytest.approx(NORTH)
    other = next(x for x in d["teams"] if x["name"] == "Dust Devils")
    assert other["outside"] is False
    send(phone, [fix(t0 + 180_000, 38.91), fix(t0 + 240_000, 38.91)])
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert d["counts"]["outside"] == 0


def test_board_without_an_area(app, photo):
    bob, eid = photo
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert d["area"] is None and d["counts"]["outside"] == 0


def test_team_page_lists_times_outside(app, client, make_club):
    from test_trail_phone import trail as _  # noqa: F401
    from test_trail_phone import TRAIL
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Pioneers", TRAIL, kind="trail")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Pioneers", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/events/{eid}/area", {"on": "1", "margin": "0.25"})
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    tid = row(app, "SELECT id FROM teams")["id"]
    url = f"/events/{eid}/trail/team/{tid}"
    assert "Outside the event area" not in bob.get(url).data.decode()
    far = 38.936 + 900 / 111320
    t0 = int(time.time() * 1000) - 20 * 60_000
    send(phone, [fix(t0, 38.92, -121.0), fix(t0 + 60_000, far, -121.0), fix(t0 + 120_000, far, -121.0),
                 fix(t0 + 600_000, 38.92, -121.0), fix(t0 + 660_000, 38.92, -121.0)])
    page = bob.get(url).data.decode()
    assert "<b>Outside the event area</b>" in page and page.count("<time data-local") == 2
