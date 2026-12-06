"""Clue trails, step 4: hints and maps, the board, marking a place found by hand, and results."""
from test_route_management import row
from test_trail_phone import found, order_of, post, trail  # noqa: F401
from test_auto_checkins import rows

RULES = {"order": "same", "lost": "1", "head_at": "", "scoring": "points", "hints": "1", "maps": "1",
         "hint_cost": "2", "map_cost": "6"}


def rules(bob, eid, **kw):
    return bob.post(f"/events/{eid}/trail-rules", {**RULES, **kw})


def team_id(app, name="Gravel Travelers"):
    return row(app, "SELECT id FROM teams WHERE name = ?", name)["id"]


def test_hint_and_map_cost_points(app, trail):
    bob, eid, phone = trail
    rules(bob, eid)
    post(phone, "/team/trail/start")
    page = phone.get("/team/").data.decode()
    assert 'data-help="hint"' in page and "Hint (−2)" in page and "Show on a map (−6)" in page
    assert post(phone, "/team/trail/help", kind="hint") == (200, {"ok": True, "hint": "By the back gate"})
    code, j = post(phone, "/team/trail/help", kind="map")
    assert code == 200 and (j["lat"], j["lon"]) == (38.918, -121.0)
    page = phone.get("/team/").data.decode()
    assert "<b>Hint:</b> By the back gate" in page and "Open the map" in page and 'data-help="hint"' not in page
    assert found(phone, "P2", answer="1831")["status"] == "found"
    assert [(a["stop_key"], a["points"]) for a in rows(app, "SELECT * FROM awards")] == [("P2", 2)]   # 10 − 2 − 6


def test_help_never_takes_all_the_points(app, trail):
    bob, eid, phone = trail
    rules(bob, eid, hint_cost="5", map_cost="9")
    post(phone, "/team/trail/start")
    post(phone, "/team/trail/help", kind="hint")
    post(phone, "/team/trail/help", kind="map")
    found(phone, "P2", answer="1831")
    assert rows(app, "SELECT points FROM awards")[0]["points"] == 1


def test_help_turned_off_or_missing(app, trail):
    bob, eid, phone = trail
    rules(bob, eid, hints="", maps="")
    post(phone, "/team/trail/start")
    assert 'data-help=' not in phone.get("/team/").data.decode()
    assert post(phone, "/team/trail/help", kind="hint")[0] == 403
    assert post(phone, "/team/trail/help", kind="map")[0] == 403
    rules(bob, eid)
    found(phone, "P2", answer="1831")                     # P3 has no hint: only the map is offered
    page = phone.get("/team/").data.decode()
    assert 'data-help="hint"' not in page and 'data-help="map"' in page
    assert post(phone, "/team/trail/help", kind="hint")[0] == 403


def test_no_points(app, trail):
    bob, eid, phone = trail
    rules(bob, eid, scoring="none")
    post(phone, "/team/trail/start")
    page = phone.get("/team/").data.decode()
    assert "0 found" in page and "</b> points" not in page and "(−2)" not in page and "Hint</button>" in page
    found(phone, "P2", answer="1831")
    d = bob.get(f"/events/{eid}/results").data.decode()
    assert "Most places found first" in d and "<th>Points</th>" not in d


def test_rules_are_saved_and_checked(app, trail):
    bob, eid, phone = trail
    rules(bob, eid, scoring="none", hints="", hint_cost="3", map_cost="7")
    import trail_play
    import db
    with app.app_context():
        r = trail_play.rules(db.one("SELECT * FROM events WHERE id = ?", eid))
    assert (r["scoring"], r["hints"], r["maps"], r["hint_cost"], r["map_cost"]) == ("none", False, True, 3, 7)
    rules(bob, eid, hint_cost="-1")
    page = bob.get(f"/events/{eid}").data.decode()
    assert "whole number of points from 0 to 100" in page and "Help for teams that are stuck" in page


def test_board_shows_each_teams_trail(app, trail):
    bob, eid, phone = trail
    rules(bob, eid)
    post(phone, "/team/trail/start")
    post(phone, "/team/trail/help", kind="hint")
    found(phone, "P2", answer="1831")
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert d["kind"] == "trail" and d["counts"]["started"] == 1
    t = next(x for x in d["teams"] if x["label"].endswith("Gravel Travelers") or "12" in x["label"])
    assert [p["state"] for p in t["trail"]] == ["help", "current", "todo", "todo"]
    assert t["looking_for"] == "Old mill" and t["points"] == 8 and t["award_url"].endswith(f"/trail/team/{team_id(app)}")


def test_mark_found_by_hand_and_take_back(app, trail):
    bob, eid, phone = trail
    rules(bob, eid)
    tid = team_id(app, "Dust Devils")
    url = f"/events/{eid}/trail/team/{tid}"
    page = bob.get(url).data.decode()
    assert "not started" in page
    bob.post(url, {"key": "P2", "reason": ""})
    assert not rows(app, "SELECT * FROM awards")                       # a reason is needed
    bob.post(url, {"key": "P2", "reason": "phone died at the oak"})
    a = rows(app, "SELECT a.points, c.source, c.note FROM awards a JOIN checkins c ON c.id = a.checkin_id")
    assert [(x["points"], x["source"], x["note"]) for x in a] == [(10, "staff", "by hand: phone died at the oak")]
    page = bob.get(url).data.decode()
    assert "by hand: phone died at the oak" in page and "Take back P2" in page and order_of(app, "Dust Devils")[1] == "P2"
    bob.post(url, {"key": "P2", "action": "unmark"})
    assert not rows(app, "SELECT * FROM awards")


def test_results_and_place_summary(app, trail, client):
    from test_event_stages import join
    bob, eid, phone = trail
    rules(bob, eid)
    post(phone, "/team/trail/start")
    found(phone, "P2", answer="1831")
    other = join(app, client, "Dust Devils")
    post(other, "/team/trail/start")
    post(other, "/team/trail/help", kind="map")
    found(other, "P2", answer="1831")
    post(other, "/team/trail/lost")
    page = bob.get(f"/events/{eid}/results").data.decode()
    assert "Most points first; time doesn&#39;t count" in page or "Most points first; time doesn't count" in page
    assert page.index("Gravel Travelers") < page.index("Dust Devils") and "asked the way to the finish" in page
    assert "The places" in page and "2 of 2" in page and "Places…" in page
    csv = bob.get(f"/events/{eid}/results.csv").data.decode("utf-8-sig").splitlines()
    assert csv[0].startswith("Place,Car,Team,Points,Places found,Hints,Maps,Ended,P2 Eliza")
    assert csv[1].startswith("1st,12,Gravel Travelers,10,1,0,0,,10") and csv[2].startswith("2nd,5,Dust Devils,4,1,0,1,asked the way,4")
    from conftest import set_stage
    set_stage(bob, eid, "closed")
    mine = phone.c.get("/team/results").get_data(as_text=True)
    assert "1st place · 10 points" in mine and "Eliza Wren" in mine


def test_join_page_says_why_positions_are_sent(app, trail, client):
    code = row(app, "SELECT join_code FROM teams WHERE name = 'Dust Devils'")["join_code"]
    assert "the organizers can see where you are, in case you're lost" in client().get(f"/join/{code}").data.decode()
