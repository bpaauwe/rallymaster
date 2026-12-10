"""Live TSD, step 5: scoring each car, results by class and for all cars with ties, throwing out a checkpoint,
setting a time by hand, the board, the CSV, the teams' results, and pre-run times cleared (tsd_results.py)."""
import json

from conftest import set_stage
from test_route_management import row
from test_tsd_live import post_json, running

T = lambda h, m, s=0: h * 3600 + m * 60 + s          # noqa: E731


def team_id(app, car):
    return row(app, f"SELECT id FROM teams WHERE car_no = {car}")["id"]


def drive(p7, p12):
    """Car 7: out 09:57:00, CP 1 (due 10:01:00) 2 s late; NEXTMIN out 10:26:00; CP 2 (due 10:28:00) on time.
    Car 12: out 10:02:00, CP 1 (due 10:06:00) on time; nothing after."""
    post_json(p7, "/team/tsd/times", {"times": [{"line": 3, "at": T(10, 1, 2)}]})
    assert post_json(p7, "/team/tsd/out", {"line": 4, "arrived": T(10, 24, 50)}).get_json()["out"] == T(10, 26)
    post_json(p7, "/team/tsd/times", {"times": [{"line": 5, "at": T(10, 28)}]})
    post_json(p12, "/team/tsd/times", {"times": [{"line": 3, "at": T(10, 6)}]})


def test_ranked_ties():
    import tsd_results
    cards = [{"total": 6, "zeros": 2, "worst": [5, 1], "n": "a"}, {"total": 6, "zeros": 2, "worst": [4, 2], "n": "b"},
             {"total": 3, "zeros": 1, "worst": [3], "n": "c"}, {"total": 6, "zeros": 3, "worst": [6], "n": "d"},
             {"total": 9, "zeros": 0, "worst": [9], "n": "e"}]
    got = [(r["place"], r["n"]) for r in tsd_results.ranked(cards)]
    assert got == [("1", "c"), ("2=", "d"), ("2=", "b"), ("2=", "a"), ("5", "e")]


def test_scores_missed_and_results(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    drive(p7, p12)
    import tsd_results
    with app.app_context():
        import db
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        d = tsd_results.standings(e)
    c7, c12 = d["cards"][team_id(app, 7)], d["cards"][team_id(app, 12)]
    assert [(r["state"], r["points"]) for r in c7["rows"]] == [("late", 2), ("ontime", 0)]
    assert [(r["state"], r["points"]) for r in c12["rows"]] == [("ontime", 0), ("", None)]   # still driving
    assert [r["team"]["car_no"] for r in d["all"]] == [12, 7]
    page = bob.get(f"/events/{eid}/results").data.decode()
    assert "Lowest total wins" in page and "Not final" in page and "Map Readers" in page
    set_stage(bob, eid, "active", "scoring")                                                  # now unreached is missed
    page = bob.get(f"/events/{eid}/results").data.decode()
    with app.app_context():
        d = tsd_results.standings(db.one("SELECT * FROM events WHERE id = ?", eid))
    assert d["cards"][team_id(app, 12)]["total"] == 60 and [r["team"]["car_no"] for r in d["all"]] == [7, 12]
    csv = bob.get(f"/events/{eid}/results.csv").data.decode("utf-8-sig")
    lines = csv.strip().splitlines()
    assert lines[0].startswith("Place,Class place,Class,Car,Team,Total,On time,CP 1,CP 2")
    assert lines[1].startswith("1,,,7,Map Readers,2,1,2,0") and lines[2].startswith("2,,,12,Gravel Travelers,60,1,0,60")


def test_throw_out_a_checkpoint(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    drive(p7, p12)
    set_stage(bob, eid, "active", "scoring")
    assert "Give a reason" in bob.post(f"/events/{eid}/tsd/throw", {"line": 5, "action": "throw"}, follow_redirects=True).data.decode()
    bob.post(f"/events/{eid}/tsd/throw", {"line": 5, "action": "throw", "reason": "Sign on the wrong side"})
    assert json.loads(row(app, "SELECT settings_json FROM events")["settings_json"])["tsd"]["thrown_out"] == {"5": "Sign on the wrong side"}
    page = bob.get(f"/events/{eid}/results").data.decode()
    assert "Thrown out: Sign on the wrong side" in page and "Put back" in page
    import tsd_results
    with app.app_context():
        import db
        d = tsd_results.standings(db.one("SELECT * FROM events WHERE id = ?", eid))
    assert d["cards"][team_id(app, 12)]["total"] == 0 and d["cards"][team_id(app, 7)]["total"] == 2
    bob.post(f"/events/{eid}/timing", {"action": "scoring", "missed": "30"})                  # the scoring is kept
    assert json.loads(row(app, "SELECT settings_json FROM events")["settings_json"])["tsd"]["thrown_out"] == {"5": "Sign on the wrong side"}
    bob.post(f"/events/{eid}/tsd/throw", {"line": 5, "action": "restore"})
    assert json.loads(row(app, "SELECT settings_json FROM events")["settings_json"])["tsd"]["thrown_out"] == {}
    assert bob.post(f"/events/{eid}/tsd/throw", {"line": 2, "action": "throw", "reason": "x"}).status_code == 400   # an out point


def test_set_by_hand_and_back(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    drive(p7, p12)
    t7 = team_id(app, 7)
    page = bob.get(f"/events/{eid}/tsd/team/{t7}?line=3").data.decode()
    assert "CP 1 · set by hand" in page and "Set by hand…" in page and "10:01:02" in page
    r = bob.post(f"/events/{eid}/tsd/team/{t7}/set", {"line": 3, "at": "10:01:00"}, follow_redirects=True)
    assert "Give a reason" in r.data.decode()
    bob.post(f"/events/{eid}/tsd/team/{t7}/set", {"line": 3, "at": "10:01:00", "reason": "Worker's watch"})
    got = row(app, "SELECT at, source, reason, evidence FROM tsd_times WHERE team_id = ? AND line = 3".replace("?", str(t7)))
    assert (got["at"], got["source"], got["reason"]) == (T(10, 1), "hand", "Worker's watch")
    assert json.loads(got["evidence"])["phone_at"] == T(10, 1, 2)
    page = bob.get(f"/events/{eid}/tsd/team/{t7}").data.decode()
    assert "by hand: Worker&#39;s watch" in page
    bob.post(f"/events/{eid}/tsd/team/{t7}/set", {"line": 3, "action": "phone"})            # back to the phone's
    got = row(app, f"SELECT at, source FROM tsd_times WHERE team_id = {t7} AND line = 3")
    assert (got["at"], got["source"]) == (T(10, 1, 2), "gps")
    t12 = team_id(app, 12)                                                                   # missed, with no phone time
    bob.post(f"/events/{eid}/tsd/team/{t12}/set", {"line": 5, "missed": "1", "reason": "Never came through"})
    got = row(app, f"SELECT at, source FROM tsd_times WHERE team_id = {t12} AND line = 5")
    assert (got["at"], got["source"]) == (None, "hand")
    import tsd_results
    with app.app_context():
        import db
        d = tsd_results.standings(db.one("SELECT * FROM events WHERE id = ?", eid))
    assert d["cards"][t12]["by"][5]["state"] == "missed" and d["cards"][t12]["total"] == 60   # missed while running
    post_json(p12, "/team/tsd/times", {"times": [{"line": 5, "at": T(10, 40)}]})              # a late phone doesn't undo it
    assert row(app, f"SELECT source FROM tsd_times WHERE team_id = {t12} AND line = 5")["source"] == "hand"
    bob.post(f"/events/{eid}/tsd/team/{t12}/set", {"line": 5, "action": "phone"})
    assert row(app, f"SELECT COUNT(*) n FROM tsd_times WHERE team_id = {t12} AND line = 5")["n"] == 0
    assert bob.post(f"/events/{eid}/tsd/team/{t12}/set", {"line": 4, "at": "10:00", "reason": "x"}).status_code == 400


def test_board_and_team_results(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    drive(p7, p12)
    post_json(p12, "/team/tsd/times", {"times": [{"line": 5, "at": T(10, 40)}]})              # no out time: can't score
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert d["kind"] == "tsd" and d["counts"]["reached"] == 4 and [s["key"] for s in d["stops"]] == ["CP 1", "CP 2"]
    t7 = next(t for t in d["teams"] if t["car"] == 7)
    assert (t7["tsd_last"], t7["tsd_last_state"], t7["tsd_points"], t7["tsd_far"]) == ("CP 2", "ontime", 2, False)
    assert "Results" in bob.get(f"/events/{eid}/board").data.decode()
    assert p7.get("/team/results").status_code == 302                                          # not yet
    set_stage(bob, eid, "closed")
    page = p7.get("/team/results").data.decode()
    assert "Your checkpoints" in page and "2 s late" in page and "of all cars" in page
    assert "See results" in p7.get("/team/").data.decode()


def test_results_by_class(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    slug = row(app, "SELECT slug FROM clubs")["slug"]
    for name in ("Equipped", "Novice"):
        bob.post(f"/clubs/{slug}/classes", {"action": "add", "name": name})
    eq = row(app, "SELECT id FROM club_classes WHERE name = 'Equipped'")["id"]
    with app.app_context():
        import db
        db.run("UPDATE teams SET class_id = ? WHERE car_no = 7", eq)
    drive(p7, p12)
    page = bob.get(f"/events/{eid}/results").data.decode()
    assert 'aria-current="page">Equipped' in page and ">No class<" in page and ">All cars<" in page
    page = bob.get(f"/events/{eid}/results?class=all").data.decode()
    assert 'aria-current="page">All cars' in page and "Gravel Travelers" in page


def test_prerun_times_cleared(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    drive(p7, p12)
    with app.app_context():
        import db
        import stages
        db.run("UPDATE teams SET prerun = 1 WHERE car_no = 7")
        stages.clear_results([team_id(app, 7)])
    assert row(app, f"SELECT COUNT(*) n FROM tsd_times WHERE team_id = {team_id(app, 7)}")["n"] == 0
    assert row(app, "SELECT COUNT(*) n FROM tsd_outs")["n"] == 0
    assert row(app, f"SELECT COUNT(*) n FROM tsd_times WHERE team_id = {team_id(app, 12)}")["n"] == 1


def test_event_page_area_and_phone(app, client, make_club):
    """Fixes from testing: the event page's Results and Checkpoints buttons, the event area from a TSD route's
    out points and checkpoints, and the phone's radius and direction (and no help line taking up the screen)."""
    bob, eid, (p7, p12) = running(app, client, make_club)
    page = bob.get(f"/events/{eid}").data.decode()
    rid = row(app, "SELECT id FROM routes")["id"]
    assert f'href="/events/{eid}/results"' in page and f'href="/routes/{rid}/checkpoints?event={eid}"' in page
    import area
    with app.app_context():
        import db
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
        area.forget()
        sh = area.shape(e, fresh=True)
    assert sh and sh["n"] == 4                                    # the two out points and two checkpoints
    import html
    phone = p7.get("/team/").data.decode()
    assert "Checkpoints are found by GPS" not in phone
    data = json.loads(html.unescape(phone.split('data-data="')[1].split('"')[0]))
    assert data["sections"][0]["controls"][0]["radius_m"] is None and data["sections"][0]["controls"][0]["dir"] is None


def test_results_buttons_for_other_types(app, client, make_club):
    from test_route_management import make_route
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    from examples import MARKERS
    rid = make_route(bob, "Markers", MARKERS, kind="markers")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "M", "event_date": "2030-10-17"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    assert f'href="/events/{eid}/results"' in bob.get(f"/events/{eid}").data.decode()
