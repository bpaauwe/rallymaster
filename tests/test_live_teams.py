"""Live events: settings, teams, team cards, joining and self sign-up (live.py), plus units.py."""
import re

import pytest

from conftest import OLD_LIVE, set_stage

from test_hidden_stops import make_live_route
from test_route_management import make_route, row  # noqa: F401


@pytest.fixture()
def live_event(app, client, make_club):
    """Bob's club runs a photo rally; returns (bob, event id)."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_live_route(app, bob, visibility="private")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")                                  # teams are added once the event is open
    return bob, eid


def settings(bob, eid, live_status=None, units=None, **values):
    """Live settings, then (optionally) the stage matching an old live status (conftest.OLD_LIVE)."""
    if units:
        bob.post(f"/events/{eid}/details", {"title": "Photo Day", "event_date": "2030-12-06", "units": units})
    data = {"live_from": "", "live_until": "", "self_signup": "off"}
    data.update(values)
    r = bob.post(f"/events/{eid}/live", data, follow_redirects=True)
    if live_status:
        set_stage(bob, eid, *OLD_LIVE[live_status])
    return r


def add_team(bob, eid, name, car="", **extra):
    return bob.post(f"/events/{eid}/teams", dict(action="add", name=name, car_no=car, **extra), follow_redirects=True)


def code_of(app, name):
    return row(app, "SELECT join_code FROM teams WHERE name = ?", name)["join_code"]


def test_live_section_only_for_live_events(app, client, live_event, make_club):
    bob, eid = live_event
    page = bob.get(f"/events/{eid}").data
    assert b"Live settings" in page and b"No teams yet" in page and b"Self sign-up" in page
    tsd = make_route(bob, "Timed", kind="tsd")
    bob.post("/events/new", {"club_id": 1, "route_id": tsd, "title": "TSD night"})
    tid = row(app, "SELECT id FROM events WHERE title = 'TSD night'")["id"]
    set_stage(bob, tid, "open")
    assert b"Live settings" not in bob.get(f"/events/{tid}").data
    assert bob.post(f"/events/{tid}/teams", {"action": "add", "name": "X"}).status_code == 404


def test_settings(app, live_event):
    bob, eid = live_event
    r = settings(bob, eid, live_from="8:30", live_until="14:00", units="metric", self_signup="until_live")
    assert b"Live settings saved" in r.data
    e = row(app, "SELECT * FROM events WHERE id = ?", eid)
    assert (e["live_from"], e["live_until"], e["self_signup"]) == ("08:30", "14:00", "until_live")
    assert '"units": "metric"' in e["settings_json"] and re.fullmatch(r"[A-Z2-9]{6}", e["join_code"])
    assert e["join_code"].encode() in r.data and b"Print the sign-up QR code" in r.data
    r = settings(bob, eid, live_status="open", live_from="15:00", live_until="09:00", self_signup="until_live")
    assert b"ends before it starts" in r.data
    assert row(app, "SELECT live_from FROM events WHERE id = ?", eid)["live_from"] == "08:30"
    code = row(app, "SELECT join_code FROM events WHERE id = ?", eid)["join_code"]
    settings(bob, eid, live_status="running", self_signup="off")
    settings(bob, eid, live_status="running", self_signup="open")
    assert row(app, "SELECT join_code FROM events WHERE id = ?", eid)["join_code"] == code     # kept


def test_teams_add_edit_remove(app, client, live_event):
    bob, eid = live_event
    assert b"Added Gravel Travelers" in add_team(bob, eid, "Gravel Travelers", "12", driver="Dana", navigator="Sam").data
    assert b"Car 12 is already in this event" in add_team(bob, eid, "Copycats", "12").data
    assert b"A car number is a whole number" in add_team(bob, eid, "Odd", "12b").data
    assert b"Give the team a name" in add_team(bob, eid, "  ", "3").data
    add_team(bob, eid, "No Number")                                          # car numbers are optional
    add_team(bob, eid, "Also No Number")
    page = bob.get(f"/events/{eid}").data
    assert b"3 teams" in page and code_of(app, "Gravel Travelers").encode() in page
    assert row(app, "SELECT car_count FROM events")["car_count"] == 3                # cars follow the teams
    tid = row(app, "SELECT id FROM teams WHERE name = 'Gravel Travelers'")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "save", "team_id": tid, "name": "Gravel Travelers II", "car_no": "14"})
    assert dict(row(app, "SELECT name, car_no, driver FROM teams WHERE id = ?", tid)) == \
        {"name": "Gravel Travelers II", "car_no": 14, "driver": ""}
    r = bob.post(f"/events/{eid}/teams", {"action": "remove", "team_id": tid}, follow_redirects=True)
    assert b"Removed Gravel Travelers II" in r.data
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 2
    assert row(app, "SELECT car_count FROM events")["car_count"] == 2
    bob.post(f"/events/{eid}/delete")
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 0                # teams go with their event


def test_who_can_change_teams(app, client, live_event):
    bob, eid = live_event
    add_team(bob, eid, "Team A", "1")
    sue = client().signup("Sue", "sue@example.com")
    assert sue.post(f"/events/{eid}/teams", {"action": "add", "name": "X"}).status_code == 404
    assert sue.get(f"/events/{eid}/cards").status_code == 404
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert sue.post(f"/events/{eid}/teams", {"action": "add", "name": "X"}).status_code == 403
    assert sue.post(f"/events/{eid}/live", {"self_signup": "open"}).status_code == 403
    page = sue.get(f"/events/{eid}").data
    assert b"Team A" in page and b"Add team" not in page
    assert b"Team A" in sue.get(f"/events/{eid}/cards").data                 # helpers can print cards


def test_team_cards(app, live_event):
    bob, eid = live_event
    add_team(bob, eid, "Gravel Travelers", "12")
    add_team(bob, eid, "Rally Rookies")
    page = bob.get(f"/events/{eid}/cards").data
    assert page.count(b"<svg") == 2 and b"Car 12" in page and code_of(app, "Rally Rookies").encode() in page
    assert b"localhost/join" in page and b"Sign up your team" not in page
    assert b"no sign-up code to print" in bob.get(f"/events/{eid}/cards?show=event").data
    settings(bob, eid, self_signup="until_live")
    page = bob.get(f"/events/{eid}/cards?show=all&per=2").data
    assert page.count(b"<svg") == 3 and b"Sign up your team" in page and b'class="sheet per-2"' in page
    tid = row(app, "SELECT id FROM teams WHERE name = 'Rally Rookies'")["id"]
    assert bob.get(f"/events/{eid}/cards?team={tid}").data.count(b"<svg") == 1
    app.config["PUBLIC_URL"] = "https://rally.example.com/sheets"
    page = bob.get(f"/events/{eid}/cards").data
    assert b"<strong>rally.example.com/sheets/join</strong>" in page and b"need https" not in page
    import qr
    code = code_of(app, "Gravel Travelers")
    want = str(qr.svg(f"https://rally.example.com/sheets/join/{code}", "QR code to join Gravel Travelers"))
    assert want.encode() in page                                             # the QR code holds that address


def test_join_with_a_team_code(app, client, live_event):
    bob, eid = live_event
    add_team(bob, eid, "Gravel Travelers", "12", driver="Dana")
    code = code_of(app, "Gravel Travelers")
    phone = client()
    set_stage(bob, eid, "draft")
    r = phone.post("/join", {"code": code.lower()[:3] + " " + code[3:]}, follow_redirects=True)
    assert b"isn&#39;t open to teams yet" in r.data                         # a draft
    set_stage(bob, eid, "open")
    r = phone.post("/join", {"code": code.lower()})
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/join/{code}")
    page = phone.get(f"/join/{code}").data
    assert b"Join this team?" in page and b"Car 12 \xc2\xb7 Gravel Travelers" in page
    assert phone.get("/team/").status_code == 302                             # looking doesn't join
    r = phone.post(f"/join/{code}")
    assert r.headers["Location"].endswith("/team/")
    page = phone.get("/team/").data
    assert b"Gravel Travelers" in page and code.encode() in page and b"Not active yet" in page
    assert b"Course instructions" not in page                                  # not before the event is active
    assert b"This phone is in" in phone.get("/join").data
    assert phone.post("/join", {"code": "ZZZZZZ"}).status_code == 404
    phone.post("/team/leave")
    assert phone.get("/team/").status_code == 302
    # a removed team's phone is let go
    phone.post(f"/join/{code}")
    tid = row(app, "SELECT id FROM teams")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "remove", "team_id": tid})
    assert phone.get("/team/").status_code == 302


def test_self_signup(app, client, live_event):
    bob, eid = live_event
    settings(bob, eid, self_signup="until_live")
    add_team(bob, eid, "Organizer's team", "7")
    code = row(app, "SELECT join_code FROM events WHERE id = ?", eid)["join_code"]
    phone = client()
    r = phone.post("/join", {"code": code})
    assert r.headers["Location"].endswith(f"/signup/{code}")
    assert b"Sign up your team" in phone.get(f"/signup/{code}").data
    r = phone.post(f"/signup/{code}", {"car_no": "", "name": "Rookies"})
    assert r.status_code == 400 and b"Enter your car number" in r.data
    r = phone.post(f"/signup/{code}", {"car_no": "7", "name": "Rookies"})
    assert r.status_code == 400 and b"Car 7 has already signed up" in r.data
    r = phone.post(f"/signup/{code}", {"car_no": "21", "name": "Rally Rookies", "navigator": "Lee"})
    assert r.headers["Location"].endswith("/team/?new=1")
    page = phone.get("/team/?new=1").data
    t = row(app, "SELECT * FROM teams WHERE name = 'Rally Rookies'")
    assert t["source"] == "self" and t["car_no"] == 21 and t["navigator"] == "Lee"
    assert b"You're signed up" in page and t["join_code"].encode() in page and b"<svg" in page
    assert b"self sign-up" in bob.get(f"/events/{eid}").data
    # until_live: closes when the event is active; open: stays open while it's active
    settings(bob, eid, live_status="running", self_signup="until_live")
    r = client().get(f"/signup/{code}", follow_redirects=True)
    assert b"Sign-up for this event is closed" in r.data
    assert b"sign-up isn" in client().post("/join", {"code": code}).data
    settings(bob, eid, live_status="running", self_signup="open")
    assert client().get(f"/signup/{code}").status_code == 200
    set_stage(bob, eid, "closed")
    assert client().get(f"/signup/{code}").status_code == 302


def test_sign_in_throttle(app, client):
    client().signup("Bob", "bob@example.com")
    c = client()
    for _ in range(5):
        assert c.login("bob@example.com", "wrong").status_code == 401
    r = c.login("bob@example.com")                                           # right password, still refused
    assert r.status_code == 429 and b"Too many failed sign-in attempts" in r.data
    # another address isn't blocked until the account itself has 10 failures
    other = client()
    other.c.environ_base["REMOTE_ADDR"] = "10.0.0.2"
    assert other.login("bob@example.com").status_code == 302
    for i in range(10):
        far = client()
        far.c.environ_base["REMOTE_ADDR"] = f"10.1.0.{i}"
        far.login("bob@example.com", "wrong")
    late = client()
    late.c.environ_base["REMOTE_ADDR"] = "10.9.9.9"
    assert late.login("bob@example.com").status_code == 429


def test_throttle_window():
    import throttle
    # locked_seconds counts from the Nth most recent failure, so the lock lifts as old ones age out
    assert throttle.lock_message(30) == "Too many failed sign-in attempts. Try again in about 1 minute."
    assert throttle.lock_message(601).endswith("about 11 minutes.")


def test_units():
    import units
    assert units.fmt_distance(200) == "656 ft" and units.fmt_distance(250, "imperial") == "820 ft"
    assert units.fmt_distance(2000) == "1.2 mi" and units.fmt_distance(1609.344) == "1.0 mi"
    assert units.fmt_distance(60, "metric") == "60 m" and units.fmt_distance(1500, "metric") == "1.5 km"
    assert units.fmt_distance(None) == "" and units.system("nonsense") == "imperial"


def test_qr_codes():
    import qr
    assert len(qr.make_matrix("hi")) == 21 and len(qr.make_matrix("x" * 213)) == 57
    with pytest.raises(ValueError):
        qr.make_matrix("x" * 214)
    m = qr.make_matrix("https://example.com/join/K7M2QX")
    n = len(m)
    for ox, oy in ((0, 0), (n - 7, 0), (0, n - 7)):                          # finder patterns
        assert all(m[oy][ox + i] and m[oy + 6][ox + i] for i in range(7))
    s = str(qr.svg("hello", label='a "label" <x>'))
    assert "&lt;x&gt;" in s and "<x>" not in s and 'viewBox="0 0 29 29"' in s


def test_event_page_sections_fold(app, client, live_event):
    bob, eid = live_event[:2]
    page = bob.get(f"/events/{eid}").data.decode()
    import re
    folds = re.findall(r'<details class="card fold" id="(\w+)"( open)?>', page)
    assert [f[0] for f in folds] == ["teams", "live", "area", "details", "audience", "route", "scoring", "print"]   # open: teams first
    assert [f[0] for f in folds if f[1]] == ["teams", "live"]
    set_stage(bob, eid, "draft")
    folds = re.findall(r'<details class="card fold" id="(\w+)"( open)?>', bob.get(f"/events/{eid}").data.decode())
    assert [f[0] for f in folds] == ["details", "audience", "route", "scoring", "area", "print"] and folds[0][1]


def test_join_links_for_nfc_tags(app, live_event, client):
    """The team details show the join link (what its QR code holds), and a CSV lists every team's."""
    bob, eid = live_event
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Gravel Travelers", "car_no": "12", "driver": "Ann"})
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Dust Devils", "car_no": "5"})
    import db
    with app.app_context():
        codes = {r["name"]: r["join_code"] for r in db.all("SELECT name, join_code FROM teams")}
    page = bob.get(f"/events/{eid}").data.decode()
    link = f"http://localhost/join/{codes['Gravel Travelers']}"
    assert f'value="{link}"' in page and f'data-copy="{link}"' in page and "Join links (CSV)" in page
    r = bob.get(f"/events/{eid}/teams.csv")
    assert r.status_code == 200 and "Photo_Day_join_links.csv" in r.headers["Content-Disposition"]
    lines = r.data.decode("utf-8-sig").splitlines()
    assert lines[0] == "Car,Team,Driver,Navigator,Join code,Join link"
    assert lines[1] == f"5,Dust Devils,,,{codes['Dust Devils']},http://localhost/join/{codes['Dust Devils']}"
    assert lines[2] == f"12,Gravel Travelers,Ann,,{codes['Gravel Travelers']},{link}"
    assert client().get(link.replace("http://localhost", "")).status_code == 200              # it opens the join page
    assert client().get(f"/events/{eid}/teams.csv").status_code == 302             # signed out: no
