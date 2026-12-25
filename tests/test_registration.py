"""Event registration, phase 1 (registration.py, docs/design/event-registration.md)."""
import re

import pytest

from conftest import set_stage
from test_route_management import make_route, row


@pytest.fixture()
def club_event(app, client, make_club):
    """Bob's club runs a TSD rally (open), with classes. Returns (bob, event id)."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Gold Country RC", "bob@example.com")
    with app.app_context():
        import db
        for i, n in enumerate(("Novice", "Equipped", "Unlimited")):
            db.insert("club_classes", club_id=1, name=n, position=i)
    rid = make_route(bob, "Gold Country Classic")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Gold Country Classic", "event_date": "2030-03-14"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    return bob, eid


def setup(bob, eid, **extra):
    data = {"enabled": "1", "opens_date": "", "closes_date": "", "max_people": "4", "minors": "allowed",
            "adult_phone": "optional", "ask_car": "1", "ask_emergency": "1", "show_before": "1",
            "notify_organizers": "1", "entry": "$45 a car, at check-in", "about": "Our spring classic.",
            "remind_week": "1", "remind_day": "1"}
    data.update(extra)
    return bob.post(f"/events/{eid}/registration", data, follow_redirects=True)


def slug_of(app, eid):
    return row(app, "SELECT slug FROM event_registration WHERE event_id = ?", eid)["slug"]


def entry(**extra):
    data = {"driver_name": "Jordan Lee", "driver_email": "jordan@example.com", "driver_phone": "(916) 555-0142",
            "adult_name": "Casey Lee", "adult_email": "casey@example.com", "adult_phone": "",
            "minors": "yes", "child_name": "Maya", "child_age": "12", "class_id": "1",
            "car": "Blue Outback", "emergency": "Robin Lee 916 555 0199"}
    data.update(extra)
    return data


def test_setup_and_the_public_page(app, client, club_event):
    bob, eid = club_event
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert "Set up registration" in page
    r = setup(bob, eid)
    assert b"Registration saved" in r.data and b"Registration open" in r.data
    slug = slug_of(app, eid)
    assert slug == "gold-country-classic"
    visitor = client()
    page = visitor.get(f"/e/{slug}").get_data(as_text=True)
    assert "Register a car" in page and "Our spring classic." in page and "$45 a car" in page
    assert "Novice · Equipped · Unlimited" in page
    # the audience's view of a public event links to it
    bob.post(f"/events/{eid}/audience", {"visibility": "public"})
    assert f"/e/{slug}".encode() in visitor.get(f"/events/{eid}").data


def test_register_a_car_makes_a_team(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    slug = slug_of(app, eid)
    v = client()
    form = v.get(f"/e/{slug}/register").get_data(as_text=True)
    assert "Anyone under 18" in form and "Emergency contact" in form and 'name="class_id"' in form
    r = v.post(f"/e/{slug}/register", entry())
    assert r.status_code == 302 and "/r/" in r.headers["Location"]
    reg = row(app, "SELECT * FROM registrations")
    assert (reg["car_no"], reg["status"], reg["class_id"], reg["people"]) == (1, "registered", 1, 3)
    team = row(app, "SELECT * FROM teams WHERE id = ?", reg["team_id"])
    assert (team["name"], team["driver"], team["navigator"], team["car_no"], team["source"]) == \
        ("Jordan Lee", "Jordan Lee", "Casey Lee", 1, "registration")
    people = [(p["role"], p["name"], p["age"]) for p in _all(app, "SELECT * FROM registrants ORDER BY position")]
    assert people == [("driver", "Jordan Lee", None), ("adult", "Casey Lee", None), ("child", "Maya", 12)]
    mail = app.extensions["outbox"]
    to_driver = next(m for m in mail if m["to"] == "jordan@example.com")
    assert "Car 1" in to_driver["body"] and f"/r/{reg['code']}" in to_driver["body"] and "$45 a car" in to_driver["body"]
    assert any(m["to"] == "bob@example.com" and "car 1 registered" in m["subject"] for m in mail)
    mine = v.get(f"/r/{reg['code']}?new=1").get_data(as_text=True)
    assert "You're registered" in mine and "Maya</b>, 12" in mine and "Novice" in mine
    # the next car is car 2
    client().post(f"/e/{slug}/register", entry(driver_email="alex@example.com", driver_name="Alex Rivera", minors="no"))
    assert row(app, "SELECT car_no FROM registrations WHERE id = 2")["car_no"] == 2


def _all(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)


@pytest.mark.parametrize("change,problem", [
    ({"driver_phone": ""}, "driver's mobile phone"),
    ({"adult_email": ""}, "Casey Lee's email"),
    ({"child_age": "19"}, "Maya's age"),
    ({"child_name": "", "child_age": ""}, "or answer No"),
    ({"class_id": ""}, "Choose your class"),
    ({"emergency": ""}, "emergency contact"),
])
def test_form_problems(app, client, club_event, change, problem):
    bob, eid = club_event
    setup(bob, eid)
    r = client().post(f"/e/{slug_of(app, eid)}/register", entry(**change))
    assert r.status_code == 400 and problem in r.get_data(as_text=True).replace("&#39;", "'")
    assert row(app, "SELECT COUNT(*) AS n FROM registrations")["n"] == 0


def test_people_limit_and_no_minors(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid, max_people="2", minors="no")
    slug = slug_of(app, eid)
    form = client().get(f"/e/{slug}/register").get_data(as_text=True)
    assert "Anyone under 18" not in form
    r = client().post(f"/e/{slug}/register", entry())              # children ignored when not allowed
    assert r.status_code == 302
    assert row(app, "SELECT people FROM registrations")["people"] == 2
    r = client().post(f"/e/{slug}/register", entry(driver_email="x@example.com", adult_name=["A", "B"],
                                                   adult_email=["a@x.io", "b@x.io"], adult_phone=["", ""]))
    assert r.status_code == 400 and b"At most 2 people a car" in r.data


def test_dates_limit_and_states(app, client, club_event, monkeypatch):
    bob, eid = club_event
    import registration
    monkeypatch.setattr(registration, "local_now", lambda: "2030-01-15 10:00")
    setup(bob, eid, opens_date="2030-02-01", opens_time="9:00", closes_date="2030-03-07", car_limit="1")
    slug = slug_of(app, eid)
    v = client()
    page = v.get(f"/e/{slug}").get_data(as_text=True)
    assert "Not open yet" in page and "Opens Fri, Feb 1 at 9:00 am" in page
    assert v.post(f"/e/{slug}/register", entry()).status_code == 302
    assert row(app, "SELECT COUNT(*) AS n FROM registrations")["n"] == 0
    monkeypatch.setattr(registration, "local_now", lambda: "2030-02-10 10:00")
    assert v.post(f"/e/{slug}/register", entry()).status_code == 302
    assert row(app, "SELECT COUNT(*) AS n FROM registrations")["n"] == 1
    assert "All 1 cars are taken" in v.get(f"/e/{slug}").get_data(as_text=True)
    monkeypatch.setattr(registration, "local_now", lambda: "2030-03-08 10:00")
    assert "Registration closed" in v.get(f"/e/{slug}").get_data(as_text=True)
    # without "show before", the page isn't up before it opens
    monkeypatch.setattr(registration, "local_now", lambda: "2030-01-15 10:00")
    setup(bob, eid, opens_date="2030-02-01", show_before="")
    assert client().get(f"/e/{slug}").status_code == 404
    # a closes-before-opens mistake
    r = setup(bob, eid, opens_date="2030-02-01", closes_date="2030-01-01")
    assert b"closes before it opens" in r.data


def test_page_needs_the_event_open(app, client, club_event):
    bob, eid = club_event
    set_stage(bob, eid, "draft")
    setup(bob, eid)
    slug = slug_of(app, eid)
    assert client().get(f"/e/{slug}").status_code == 404
    assert b"isn't up yet" in bob.get(f"/e/{slug}").data                 # organizers preview it
    set_stage(bob, eid, "active")
    assert b"Registration closed" in client().get(f"/e/{slug}").data


def test_change_and_cancel(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    slug = slug_of(app, eid)
    v = client()
    v.post(f"/e/{slug}/register", entry())
    reg = row(app, "SELECT * FROM registrations")
    form = v.get(f"/r/{reg['code']}/change").get_data(as_text=True)
    assert 'value="Casey Lee"' in form and 'value="Maya"' in form and 'value="12"' in form
    r = v.post(f"/r/{reg['code']}/change", entry(adult_name="Sam Lee", class_id="2", minors="no"))
    assert r.status_code == 302
    reg2 = row(app, "SELECT * FROM registrations")
    assert (reg2["class_id"], reg2["people"]) == (2, 2)
    assert row(app, "SELECT navigator FROM teams WHERE id = ?", reg["team_id"])["navigator"] == "Sam Lee"
    v.post(f"/r/{reg['code']}/cancel")
    assert row(app, "SELECT status FROM registrations")["status"] == "cancelled"
    assert row(app, "SELECT COUNT(*) AS n FROM teams")["n"] == 0
    assert b"is cancelled" in v.get(f"/r/{reg['code']}").data


def test_change_deadline(app, client, club_event, monkeypatch):
    bob, eid = club_event
    import registration
    monkeypatch.setattr(registration, "local_now", lambda: "2030-02-10 10:00")
    setup(bob, eid, change_date="2030-02-20")
    slug = slug_of(app, eid)
    v = client()
    v.post(f"/e/{slug}/register", entry())
    code = row(app, "SELECT code FROM registrations")["code"]
    assert b"Change my registration" in v.get(f"/r/{code}").data
    monkeypatch.setattr(registration, "local_now", lambda: "2030-02-21 10:00")
    assert b"Changes are closed" in v.get(f"/r/{code}").data
    v.post(f"/r/{code}/cancel")
    assert row(app, "SELECT status FROM registrations")["status"] == "registered"


def test_duplicate_and_find(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    r = client().post(f"/e/{slug}/register", entry(), follow_redirects=True)
    assert b"already registered" in r.data
    assert row(app, "SELECT COUNT(*) AS n FROM registrations")["n"] == 1
    app.extensions["outbox"].clear()
    client().post(f"/e/{slug}/find", {"email": "casey@example.com"})      # another adult in the car finds it too
    assert app.extensions["outbox"][-1]["to"] == "casey@example.com"
    client().post(f"/e/{slug}/find", {"email": "nobody@example.com"})
    assert all(m["to"] != "nobody@example.com" for m in app.extensions["outbox"])


def test_organizer_list_csv_and_cancel(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    page = bob.get(f"/events/{eid}/registrations").get_data(as_text=True)
    assert "Jordan Lee" in page and "Maya (12)" in page and "Robin Lee" in page and "Novice" in page
    csv = bob.get(f"/events/{eid}/registrations?format=csv").get_data(as_text=True)
    assert csv.splitlines()[0].startswith("Car,Status,Driver") and "Jordan Lee,jordan@example.com" in csv
    assert "Maya (12)" in csv
    stranger = client().signup("Eve", "eve@example.com")
    assert stranger.get(f"/events/{eid}/registrations").status_code == 403
    rid = row(app, "SELECT id FROM registrations")["id"]
    bob.post(f"/events/{eid}/registrations/{rid}/cancel")
    assert row(app, "SELECT status FROM registrations")["status"] == "cancelled"
    assert "1 registered" not in bob.get(f"/events/{eid}").get_data(as_text=True)


def test_signed_in_member_gets_details_filled_in(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    m = client().signup("Pat Morgan", "pat@example.com", plan="free")
    page = m.get(f"/e/{slug_of(app, eid)}/register").get_data(as_text=True)
    assert 'value="Pat Morgan"' in page and 'value="pat@example.com"' in page


def test_premium_own_event_gets_rsvp(app, client):
    pat = client().signup("Pat", "pat@example.com")                     # Premium (conftest default)
    rid = make_route(pat, "Wildflower Drive", kind="drive", text="[ROUTE]\n| Start at the park\n1.2 | RIGHT on Main St.\n")
    pat.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Wildflower Drive", "event_date": "2030-04-05"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(pat, eid, "open")
    page = pat.get(f"/events/{eid}/registration").get_data(as_text=True)
    assert "RSVP" in page and "Classes" not in page and "Under 18" not in page
    pat.post(f"/events/{eid}/registration", {"enabled": "1", "max_people": "6", "car_limit": "15", "show_before": "1"})
    slug = slug_of(app, eid)
    v = client()
    assert "I&#39;m coming" in v.get(f"/e/{slug}").get_data(as_text=True)
    r = v.post(f"/e/{slug}/register", {"name": "Lee Santos", "email": "lee@example.com", "people": "3", "note": "With the dog"})
    assert r.status_code == 302
    reg = row(app, "SELECT * FROM registrations")
    assert (reg["kind"], reg["people"], reg["note"], reg["car_no"]) == ("rsvp", 3, "With the dog", 1)
    assert row(app, "SELECT name FROM teams")["name"] == "Lee Santos"
    lst = pat.get(f"/events/{eid}/registrations").get_data(as_text=True)
    assert "RSVPs" in lst and "Lee Santos" in lst and "With the dog" in lst


def test_free_own_event_gets_none(app, client):
    fred = client().signup("Fred", "fred@example.com", plan="free")
    rid = make_route(fred, "Fred's Drive", kind="drive", text="[ROUTE]\n| Start\n")
    fred.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Fred's Drive"})
    eid = row(app, "SELECT id FROM events")["id"]
    assert "Set up registration" not in fred.get(f"/events/{eid}").get_data(as_text=True)
    page = fred.get(f"/events/{eid}/registration").get_data(as_text=True)
    assert "upgrade to Premium" in page
    fred.post(f"/events/{eid}/registration", {"enabled": "1"})
    assert row(app, "SELECT COUNT(*) AS n FROM event_registration")["n"] == 0


def test_only_organizers_set_it_up(app, client, club_event):
    bob, eid = club_event
    eve = client().signup("Eve", "eve@example.com")
    assert eve.get(f"/events/{eid}/registration").status_code == 403
    assert eve.post(f"/events/{eid}/registration", {"enabled": "1"}).status_code == 403


def test_printed_event_car_count_grows(app, client, club_event):
    bob, eid = club_event                                    # a TSD rally timed with Richta: printed sheets
    with app.app_context():
        import db
        db.run("UPDATE events SET car_count = 1 WHERE id = ?", eid)
    setup(bob, eid)
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    client().post(f"/e/{slug}/register", entry(driver_email="alex@example.com", driver_name="Alex Rivera"))
    assert row(app, "SELECT car_count FROM events WHERE id = ?", eid)["car_count"] == 2
