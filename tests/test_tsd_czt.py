"""Car zero time and CZT out points (1.3.0; live-events.md Phase 9, "Car zero time and test runs"):
`CZT +20` is car zero time + 20 minutes + car number, on the sheets, the spreadsheet, the Checkpoints CSV, the
phones and the results; TOD clock times are flagged on the event, with Make it CZT +N."""
import json

from conftest import set_stage
from test_route_management import make_route, row
from test_tsd_live import post_json

import tsd
import tsd_timing

T = lambda h, m, s=0: h * 3600 + m * 60 + s          # noqa: E731

CZT_ROUTE = """[RALLY]
OUTPOINT | 0.00 | Out: Joe's Diner | CZT +20 | 30 |  |  | 38.80,-121.10
2.00 | Left at the Y | | | | CP 1 | 38.90,-121.00
OUTPOINT | 3.00 | Out: Lunch | CZT +75 | 30 |  |  | 38.92,-121.00
4.00 | Left at the church | | | | CP 2 | 38.95,-121.02
"""


def test_parse_and_compute():
    assert tsd.parse_out_time("CZT +20") == ("czt", None, 1200)
    assert tsd.parse_out_time("czt+7.5") == ("czt", None, 450)
    assert tsd.parse_out_time("CZT") == ("czt", None, 0)
    assert tsd.fmt_czt(1200) == "CZT +20" and tsd.fmt_czt(450) == "CZT +7.5"
    segs, errors = tsd.parse_input(CZT_ROUTE)
    tsd.compute(segs, errors, T(9, 30), 7)
    assert errors == [] and segs[0].base == T(9, 57) and segs[1].base == T(10, 52)
    segs, _ = tsd_timing.timed_route(CZT_ROUTE, T(9, 30))
    assert tsd_timing.due_times(segs, 7) == {3: T(10, 1), 5: T(10, 54)}
    segs, _ = tsd_timing.timed_route(CZT_ROUTE, T(13, 0))               # moved with the car zero time
    assert tsd_timing.due_times(segs, 7)[3] == T(13, 31)
    meta, _ = tsd.extract_header("Car zero time: 09:30:00\n" + CZT_ROUTE)
    assert meta["start"] == "09:30:00"


def test_sheets_and_csvs(app, client):
    bob = client().signup("Bob", "bob@example.com")
    form = {"data": CZT_ROUTE, "mode": "participant", "title": "Loop", "start_time": "09:30:00", "car": "7"}
    page = bob.post("/generate", data=form).data.decode()
    assert "Out time 9:50 + car number" in page and "Out time 10:45 + car number" in page
    page = bob.post("/generate", data=dict(form, mode="master")).data.decode()
    assert "CZT +20: 9:50 + car number 7" in page and "09:57:00" in page
    sheet = bob.post("/export", data=form).data.decode("utf-8-sig")
    assert "Car zero time" in sheet and ",CZT,20," in sheet
    rid = make_route(bob, "Loop", CZT_ROUTE, kind="tsd")
    cps = bob.get(f"/routes/{rid}/download/checkpoints").data.decode("utf-8-sig")
    assert ",CZT,CZT +20," in cps
    cps = bob.get(f"/routes/{rid}/download/checkpoints?czt=09:30:00").data.decode("utf-8-sig")
    assert ",CZT,CZT +20 (9:50 + car)," in cps


def event(app, client, make_club, route):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Loop", route, kind="tsd")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Loop", "event_date": "2030-10-17", "start_time": "09:30:00"})
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "app"})
    return bob, rid, eid


def test_phone_and_results_use_the_events_car_zero_time(app, client, make_club):
    bob, rid, eid = event(app, client, make_club, CZT_ROUTE)
    page = bob.get(f"/events/{eid}").data.decode()
    assert "<span>Car zero time</span>" in page and "Car 1 leaves at 09:31:00" in page
    assert "9:50 + car number · car 1 09:51:00" in page
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Map Readers", "car_no": "7"})
    assert "Car 7 leaves at 09:37:00" in bob.get(f"/events/{eid}").data.decode()
    code = row(app, "SELECT join_code FROM teams")["join_code"]
    phone = client()
    phone.post(f"/join/{code}")
    set_stage(bob, eid, "active", "running")
    import html
    p = phone.get("/team/").data.decode()
    data = json.loads(html.unescape(p.split('data-data="')[1].split('"')[0]))
    assert data["sections"][0]["out"]["kind"] == "czt" and data["sections"][0]["out"]["clock"] == T(9, 57)
    post_json(phone, "/team/tsd/times", {"times": [{"line": 3, "at": T(10, 1, 3)}]})
    import tsd_results
    with app.app_context():
        import db
        d = tsd_results.standings(db.one("SELECT * FROM events WHERE id = ?", eid))
    assert d["all"][0]["by"][3]["diff"] == 3


def test_make_it_czt(app, client, make_club):
    route = CZT_ROUTE.replace("CZT +75", "TOD 10:45")
    bob, rid, eid = event(app, client, make_club, route)
    page = bob.get(f"/events/{eid}").data.decode()
    assert "A clock time: it doesn't move with the car zero time." in page and "Make it CZT +75" in page
    bob.post(f"/events/{eid}/tsd/czt", {"line": 4})
    text = row(app, "SELECT text FROM route_versions WHERE id = (SELECT route_version_id FROM events)")["text"]
    assert "OUTPOINT | 3.00 | Out: Lunch | CZT +75 | 30" in text
    assert row(app, "SELECT route_version_id v FROM events")["v"] == row(app, "SELECT current_version_id v FROM routes")["v"]
    assert "Make it CZT" not in bob.get(f"/events/{eid}").data.decode()
    assert bob.post(f"/events/{eid}/tsd/czt", {"line": 4}).status_code == 400          # not a TOD one now
    ann = client().signup("Ann", "ann@example.com")
    assert ann.post(f"/events/{eid}/tsd/czt", {"line": 4}).status_code in (403, 404)


def test_a_pre_run_teams_test_run(app, client, make_club):
    """Start when ready: a pre-run team's out time at the first out point is the minute it chose, and every
    out time and due time for it moves with it; Start again clears the run. Real teams don't get it."""
    bob, rid, eid = event(app, client, make_club, CZT_ROUTE)
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Course Crew", "car_no": "99", "prerun": "1"})
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Map Readers", "car_no": "7"})
    crew_id = row(app, "SELECT id FROM teams WHERE car_no = 99")["id"]
    phones = {}
    for car in (99, 7):
        phones[car] = client()
        phones[car].post(f"/join/{row(app, f'SELECT join_code FROM teams WHERE car_no = {car}')['join_code']}")
    import html
    data = lambda p: json.loads(html.unescape(p.get("/team/").data.decode().split('data-data="')[1].split('"')[0]))  # noqa: E731
    assert data(phones[99])["test"]["line"] == 2 and data(phones[99])["test"]["shift"] is None
    assert post_json(phones[99], "/team/tsd/start", {"out": T(13, 41, 30)}).status_code == 400     # not a whole minute
    r = post_json(phones[99], "/team/tsd/start", {"out": T(13, 41)}).get_json()
    planned = T(9, 30) + 20 * 60 + 99 * 60                                                   # 11:29:00
    assert r == {"ok": True, "shift": T(13, 41) - planned}
    assert post_json(phones[99], "/team/tsd/start", {"out": T(14, 0)}).get_json()["shift"] == r["shift"]  # the first counts
    assert data(phones[99])["test"]["shift"] == r["shift"]
    post_json(phones[99], "/team/tsd/times", {"times": [{"line": 3, "at": T(13, 45, 2)}]})          # CP 1 due 13:45:00
    import tsd_results
    with app.app_context():
        import db
        d = tsd_results.standings(db.one("SELECT * FROM events WHERE id = ?", eid))
    assert d["cards"][crew_id]["by"][3]["diff"] == 2 and d["cards"][crew_id]["by"][3]["points"] == 2
    page = bob.get(f"/events/{eid}/tsd/team/{crew_id}").data.decode()
    assert "Test run: every out time and due time is moved 2 h 12 min after the event&#39;s time for car 99." in page
    assert "Start again" in page
    assert "data-data" not in phones[7].get("/team/").data.decode()                           # a real team: not timing yet
    assert post_json(phones[7], "/team/tsd/start", {"out": T(13, 41)}).status_code == 403
    assert post_json(phones[99], "/team/tsd/restart", {}).get_json() == {"ok": True}
    assert row(app, f"SELECT tsd_shift s FROM teams WHERE id = {crew_id}")["s"] is None
    assert row(app, f"SELECT COUNT(*) n FROM tsd_times WHERE team_id = {crew_id}")["n"] == 0
    post_json(phones[99], "/team/tsd/start", {"out": T(15, 0)})
    bob.post(f"/events/{eid}/tsd/team/{crew_id}/restart")                                      # the organizer's Start again
    assert row(app, f"SELECT tsd_shift s FROM teams WHERE id = {crew_id}")["s"] is None
    post_json(phones[99], "/team/tsd/start", {"out": T(15, 0)})
    set_stage(bob, eid, "active", "running")                                                   # no test runs once active
    assert post_json(phones[7], "/team/tsd/restart", {}).status_code == 403


def test_measure_sheet_with_a_czt_out_point():
    """The measure sheet does no calculations, but a CZT out point still shows its time (it crashed)."""
    import re
    import sheet
    from examples import EXAMPLES
    for mode in ("measure", "participant"):
        model = sheet.build_sheet({"data": EXAMPLES["tsdlive"]["text"], "kind": "tsd", "mode": mode, "start_time": "09:00:00"})
        assert "Out time 9:20 + car number" in str(model["blocks"]), mode
