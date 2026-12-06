"""Clue trails, step 3: a team's trail on its phone (trail_play.py, run.py's /team/trail/...)."""
import json
import uuid

import pytest

from conftest import set_stage
from test_auto_checkins import checked, rows, send, track
from test_event_stages import add_team, join
from test_route_management import make_route, row
from test_trail_places import preview_trail  # noqa: F401

# The start at C1 (38.9,-121.0); P2 (a check question) 2 km north; P3 found automatically, on the test
# road 600 m east of C1; P4 3 km north; the finish 4 km north.
TRAIL = """[BEFORE]
Meet at the grange hall.
[STOPS]
P1 | place | 38.9,-121.0 | | Grange hall | Welcome to the trail.
P2 | place | 38.918,-121.0 | ans=1831 | Eliza Wren's headstone | She rests under the great oak. | Eliza ran the first school. | What year was Eliza born? | By the back gate
P3 | place | 38.9,-120.993075 | r=120ft found=auto | Old mill | Where the water turned the stones.
P4 | place | 38.927,-121.0 | pts=15 | Miners' church | Its bell was cast from gold pans.
P5 | place | 38.936,-121.0 | | Bear River park | Where the ferry crossed.
"""
WHERE = {"P1": (38.9, -121.0), "P2": (38.918, -121.0), "P3": (38.9, -120.993075), "P4": (38.927, -121.0), "P5": (38.936, -121.0)}


@pytest.fixture()
def trail(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Placerville Pioneers", TRAIL, kind="trail")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Pioneers", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    for name, car in (("Gravel Travelers", 12), ("Dust Devils", 5), ("Map Readers", 7)):
        add_team(bob, eid, name, car)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    import checkins_auto
    checkins_auto.forget()
    return bob, eid, phone


def post(phone, url, **body):
    r = phone.c.post(url, data=json.dumps(body), content_type="application/json")
    return r.status_code, r.get_json()


def found(phone, key, lat=None, lon=None, acc=5, **extra):
    lat, lon = (lat, lon) if lat is not None else WHERE[key]
    return post(phone, "/team/trail/found", key=key, lat=lat, lon=lon, accuracy_m=acc, client_uuid=str(uuid.uuid4()),
                client_ts="2030-12-06T18:00:00Z", **extra)[1]


def order_of(app, name="Gravel Travelers"):
    return json.loads(row(app, "SELECT order_json FROM trail_teams t JOIN teams x ON x.id = t.team_id WHERE x.name = ?",
                          name)["order_json"])


def test_start_and_the_first_clue(app, trail):
    bob, eid, phone = trail
    page = phone.get("/team/").data.decode()
    assert "Grange hall" in page and "Welcome to the trail." in page and 'id="trail-start"' in page
    assert post(phone, "/team/trail/start")[0] == 200
    assert order_of(app)[0] == "P1" and order_of(app)[-1] == "P5"
    page = phone.get("/team/").data.decode()
    first = order_of(app)[1]
    assert "Clue 1 of 4" in page and "0</b> points" in page and "trail.js" in page
    assert ("She rests under the great oak." if first == "P2" else "Where the water turned" if first == "P3"
            else "Its bell was cast") in page


def test_rotated_orders_spread_teams_out(app, trail, client):
    bob, eid, phone = trail
    post(phone, "/team/trail/start")
    others = [join(app, client, n) for n in ("Dust Devils", "Map Readers")]
    for p in others:
        post(p, "/team/trail/start")
    orders = [order_of(app, n) for n in ("Gravel Travelers", "Dust Devils", "Map Readers")]
    assert {o[1] for o in orders} == {"P2", "P3", "P4"}                     # each starts at a different place
    assert all(o[0] == "P1" and o[-1] == "P5" and sorted(o[1:-1]) == ["P2", "P3", "P4"] for o in orders)
    page = bob.get(f"/events/{eid}").data.decode()
    assert "Clue trail rules" in page and "3 places between the start and the finish · rotated · points (hint −2, map −6) · 3 teams started" in page


def same_order(bob, eid):
    bob.post(f"/events/{eid}/trail-rules", {"order": "same", "lost": "1", "head_at": ""})


def test_found_with_the_check_question(app, trail):
    bob, eid, phone = trail
    same_order(bob, eid)
    post(phone, "/team/trail/start")
    assert order_of(app) == ["P1", "P2", "P3", "P4", "P5"]
    assert found(phone, "P2", 38.9, -121.0) == {"ok": True, "status": "not_here"}      # never says how far
    assert found(phone, "P2", 38.91835, -121.0, acc=200)["status"] == "not_here"       # 39 m off; a bad reading helps only 20 m
    assert found(phone, "P2") == {"ok": True, "status": "question", "question": "What year was Eliza born?"}
    assert found(phone, "P2", answer="1832")["status"] == "wrong"
    assert found(phone, "P2", answer=" 1,831 ")["status"] == "found"
    page = phone.get("/team/").data.decode()
    assert "Eliza Wren&#39;s headstone" in page and "Eliza ran the first school." in page and "+10 points" in page
    assert "Where the water turned the stones." in page and "Found as you get near it." in page     # P3 is automatic
    assert "10</b> points" in page and "Clue 2 of 4" in page
    a = rows(app, "SELECT * FROM awards")
    assert [(x["stop_key"], x["points"]) for x in a] == [("P2", 10)]


def test_automatic_place_only_when_current(app, trail):
    bob, eid, phone = trail
    same_order(bob, eid)
    post(phone, "/team/trail/start")
    send(phone, track(-300, 30))                                  # drives past P3 while looking for P2
    assert "P3" not in checked(app)
    found(phone, "P2", answer="1831")
    code, j = send(phone, track(-300, 30, t0=int(__import__("time").time() * 1000) - 1_800_000))
    assert code == 200 and "P3" in checked(app) and {"id": j["dealt"][0]["id"], "kind": "place", "title": "Old mill"} == j["dealt"][0]
    assert [x["stop_key"] for x in rows(app, "SELECT * FROM awards ORDER BY id")] == ["P2", "P3"]


def test_finishing_and_points(app, trail):
    bob, eid, phone = trail
    same_order(bob, eid)
    post(phone, "/team/trail/start")
    found(phone, "P2", answer="1831")
    import db
    with app.app_context():                                       # P3 found by hand-made automatic check-in
        tid = db.one("SELECT id FROM teams WHERE name = 'Gravel Travelers'")["id"]
    send(phone, track(-300, 30))
    assert found(phone, "P5")["status"] == "none"                 # not the current place (P4 is)
    assert found(phone, "P4")["status"] == "found"
    page = phone.get("/team/").data.decode()
    assert "Your clue to the finish" in page and "On the way to the finish" in page
    assert found(phone, "P5")["status"] == "found"
    page = phone.get("/team/").data.decode()
    assert "You've finished!" in page and "35</div>" in page and "3 of 3 places found" in page
    assert row(app, "SELECT end_reason FROM trail_teams WHERE team_id = ?", tid)["end_reason"] == "finish"
    assert {r["stop_key"]: r["points"] for r in rows(app, "SELECT * FROM awards")} == {"P2": 10, "P3": 10, "P4": 15, "P5": 0}


def test_lost_keeps_the_places_found(app, trail, client):
    bob, eid, phone = trail
    same_order(bob, eid)
    post(phone, "/team/trail/start")
    found(phone, "P2", answer="1831")
    page = phone.get("/team/").data.decode()
    assert "Lost? Show us the way to the finish" in page and 'data-finish-lat="38.936000"' in page
    assert post(phone, "/team/trail/lost")[0] == 200
    page = phone.get("/team/").data.decode()
    assert "Head to the finish" in page and "The places you found still count." in page and "1 of 3 places found" in page
    assert found(phone, "P3")["status"] == "none"
    bob.post(f"/events/{eid}/trail-rules", {"order": "same", "head_at": "12:30"})       # lost unticked
    assert row(app, "SELECT settings_json FROM events")["settings_json"].count('"lost": false') == 1
    assert '"head_at": "12:30"' in row(app, "SELECT settings_json FROM events")["settings_json"]
    other = join(app, client, "Dust Devils")
    post(other, "/team/trail/start")
    page = other.get("/team/").data.decode()
    assert "Lost? Show us" not in page and 'data-head-at="12:30"' in page
    assert post(other, "/team/trail/lost")[0] == 403


def test_only_while_running_and_only_trails(app, trail):
    bob, eid, phone = trail
    assert found(phone, "P2") == {"ok": False, "error": "Press Start first."}
    bob.post(f"/events/{eid}/phase", {"phase": "scoring"})
    assert post(phone, "/team/trail/start")[0] == 403
    assert phone.c.post("/team/trail/start", data="{}").status_code == 403


def test_pre_run_trail_is_cleared(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Placerville Pioneers", TRAIL, kind="trail")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Pioneers", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Scouts", 1, prerun="1")
    phone = join(app, client, "Scouts")
    assert post(phone, "/team/trail/start")[0] == 200
    assert row(app, "SELECT COUNT(*) n FROM trail_teams")["n"] == 1
    import db
    import stages
    with app.app_context():
        stages.clear_tests(eid, delete_teams=False)               # what starting the event does
        from flask import g
        g.pop("db").close()
    assert row(app, "SELECT COUNT(*) n FROM trail_teams")["n"] == 0


def test_pre_run_team_that_found_nothing_can_be_cleared(app, client, make_club):
    """A pre-run team that asked the way to the finish before finding anything still has a trail to clear."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Placerville Pioneers", TRAIL, kind="trail")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Pioneers", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Scouts", 1, prerun="1")
    phone = join(app, client, "Scouts")
    post(phone, "/team/trail/start")
    assert post(phone, "/team/trail/lost")[0] == 200
    assert 'id="trail-start"' not in phone.get("/team/").data.decode()
    page = bob.get(f"/events/{eid}").data.decode()
    assert "test trail has started" in page and "Nothing to clear" not in page
    tid = row(app, "SELECT id FROM teams WHERE name = 'Scouts'")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "clear_tests", "team_id": tid})
    assert row(app, "SELECT COUNT(*) n FROM trail_teams")["n"] == 0
    assert 'id="trail-start"' in phone.get("/team/").data.decode()
    assert "Nothing to clear" in bob.get(f"/events/{eid}").data.decode()
