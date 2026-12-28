"""Phase 3 of event registration: the list's filters and bulk actions, a car's page, emailing teams and
reminders (registration.py, regmail.py)."""
from datetime import date

import pytest

from test_registration import _all, club_event, entry, setup, slug_of  # noqa: F401  (fixture)
from test_route_management import row
from test_waivers import make_waivers


@pytest.fixture()
def three_cars(app, client, club_event):
    """Jordan (Novice, with Maya), Alex (Unlimited) and Pat (Novice) registered; waivers on."""
    bob, eid = club_event
    aw, mw = make_waivers(bob, app)
    setup(bob, eid, waiver_id=str(aw), minor_waiver_id=str(mw))
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    client().post(f"/e/{slug}/register", entry(driver_name="Alex Rivera", driver_email="alex@example.com", adult_name="Sam Rivera",
                                                adult_email="sam@example.com", minors="no", class_id="3", car="Red Miata"))
    client().post(f"/e/{slug}/register", entry(driver_name="Pat Kim", driver_email="pat@example.com", adult_name="", adult_email="",
                                                minors="no", class_id="1"))
    ids = {r["car_no"]: r["id"] for r in _all(app, "SELECT * FROM registrations")}
    app.extensions["outbox"].clear()
    return bob, eid, ids


def test_filters_search_and_sort(app, three_cars):
    bob, eid, ids = three_cars
    page = bob.get(f"/events/{eid}/registrations").get_data(as_text=True)
    assert page.index("Jordan Lee") < page.index("Alex Rivera") < page.index("Pat Kim")
    page = bob.get(f"/events/{eid}/registrations?sort=driver").get_data(as_text=True)
    assert page.index("Alex Rivera") < page.index("Jordan Lee") < page.index("Pat Kim")
    page = bob.get(f"/events/{eid}/registrations?sort=driver&desc=1").get_data(as_text=True)
    assert page.index("Pat Kim") < page.index("Jordan Lee")
    page = bob.get(f"/events/{eid}/registrations?q=miata").get_data(as_text=True)
    assert "Alex Rivera" in page and "Jordan Lee" not in page
    page = bob.get(f"/events/{eid}/registrations?minors=1").get_data(as_text=True)
    assert "Jordan Lee" in page and "Alex Rivera" not in page
    page = bob.get(f"/events/{eid}/registrations?cls=1").get_data(as_text=True)
    assert "Jordan Lee" in page and "Pat Kim" in page and "Alex Rivera" not in page
    page = bob.get(f"/events/{eid}/registrations?missing=1").get_data(as_text=True)
    assert "Pat Kim" in page                                     # nobody has signed yet
    assert "releases not signed, in 3 cars" in page
    csv = bob.get(f"/events/{eid}/registrations?format=csv&cls=3").get_data(as_text=True)
    assert "Alex Rivera" in csv and "Jordan Lee" not in csv


def test_bulk_class_and_reminders(app, three_cars):
    bob, eid, ids = three_cars
    bob.post(f"/events/{eid}/registrations/bulk", {"action": "class", "class_id": "2", "id": [str(ids[1]), str(ids[3])]})
    assert [r["class_id"] for r in _all(app, "SELECT class_id FROM registrations ORDER BY car_no")] == [2, 3, 2]
    assert [t["class_id"] for t in _all(app, "SELECT class_id FROM teams ORDER BY car_no")] == [2, 3, 2]
    bob.post(f"/events/{eid}/registrations/bulk", {"action": "remind", "id": [str(ids[2])]})
    to = [m["to"] for m in app.extensions["outbox"]]
    assert "sam@example.com" in to and "alex@example.com" in to and "jordan@example.com" not in to
    r = bob.post(f"/events/{eid}/registrations/bulk", {"action": "email", "id": [str(ids[1]), str(ids[2])]})
    assert "to=selected" in r.headers["Location"] and f"ids={ids[1]},{ids[2]}" in r.headers["Location"]


def test_car_page_number_and_resend(app, client, three_cars):
    bob, eid, ids = three_cars
    page = bob.get(f"/events/{eid}/registrations/{ids[1]}").get_data(as_text=True)
    assert "Car 1: Jordan Lee" in page and "Maya</b>, 12" in page and "Robin Lee" in page and "Not signed" in page
    r = bob.post(f"/events/{eid}/registrations/{ids[1]}/number", {"car_no": "2"}, follow_redirects=True)
    assert b"Car 2 is taken" in r.data
    bob.post(f"/events/{eid}/registrations/{ids[1]}/number", {"car_no": "7"})
    assert row(app, "SELECT car_no FROM teams WHERE id = (SELECT team_id FROM registrations WHERE id = ?)", ids[1])["car_no"] == 7
    bob.post(f"/events/{eid}/registrations/{ids[1]}/resend")
    assert app.extensions["outbox"][-1]["to"] == "jordan@example.com"
    eve = client().signup("Eve", "eve@example.com")
    assert eve.get(f"/events/{eid}/registrations/{ids[1]}").status_code == 403


def test_organizer_changes_a_car_after_the_deadline(app, three_cars, monkeypatch):
    bob, eid, ids = three_cars
    import registration
    monkeypatch.setattr(registration, "local_now", lambda: "2031-01-01 10:00")      # long after
    with app.app_context():
        import db
        db.run("UPDATE event_registration SET change_until = '2030-01-01 00:00'")
    form = bob.get(f"/events/{eid}/registrations/{ids[2]}/edit").get_data(as_text=True)
    assert "Change car 2" in form and 'value="Sam Rivera"' in form
    r = bob.post(f"/events/{eid}/registrations/{ids[2]}/edit", entry(driver_name="Alex Rivera", driver_email="alex@example.com",
                                                                    adult_name="Lou Rivera", adult_email="lou@example.com",
                                                                    minors="no", class_id="3", car="Red Miata"))
    assert r.status_code == 302 and f"/registrations/{ids[2]}" in r.headers["Location"]
    assert row(app, "SELECT navigator FROM teams WHERE car_no = 2")["navigator"] == "Lou Rivera"


def test_email_selected_with_fillins(app, three_cars):
    bob, eid, ids = three_cars
    page = bob.get(f"/events/{eid}/registrations/email?to=selected&ids={ids[1]},{ids[2]}").get_data(as_text=True)
    assert "4 people in 2 cars" in page
    page = bob.get(f"/events/{eid}/registrations/email?to=selected&ids={ids[1]},{ids[2]}&who=drivers").get_data(as_text=True)
    assert "2 people in 2 cars" in page
    data = {"to": "selected", "ids": f"{ids[1]},{ids[2]}", "who": "everyone", "subject": "Start moved: car {car number}",
            "body": "Hi {first name},\n\nYour class: {class}. Still to sign: {unsigned releases}.\n{registration link}"}
    bob.post(f"/events/{eid}/registrations/email", {**data, "action": "test"})
    test = app.extensions["outbox"][-1]
    assert test["to"] == "bob@example.com" and test["subject"].startswith("[Test] Start moved: car 1")
    app.extensions["outbox"].clear()
    r = bob.post(f"/events/{eid}/registrations/email", {**data, "action": "send"})
    assert r.status_code == 302
    mails = {m["to"]: m for m in app.extensions["outbox"]}
    assert set(mails) == {"jordan@example.com", "casey@example.com", "alex@example.com", "sam@example.com"}
    assert mails["casey@example.com"]["subject"] == "Start moved: car 1"
    assert "Hi Casey," in mails["casey@example.com"]["body"] and "Your class: Novice" in mails["casey@example.com"]["body"]
    assert "Maya (by a parent or guardian)" in mails["jordan@example.com"]["body"]
    assert "Sent by Bob (bob@example.com)" in mails["sam@example.com"]["body"]
    m = row(app, "SELECT * FROM event_messages")
    assert m["recipients"] == 4 and "selected cars (2), everyone" in m["audience"]
    assert b"Start moved" in bob.get(f"/events/{eid}/registrations/email").data
    assert b"Your class" in bob.get(f"/events/{eid}/messages/{m['id']}").data


def test_email_a_class_and_the_unsigned(app, three_cars):
    bob, eid, ids = three_cars
    assert "2 people in 1 car" in bob.get(f"/events/{eid}/registrations/email?to=class:3").get_data(as_text=True)
    assert b"Releases to sign (3)" in bob.get(f"/events/{eid}/registrations/email").data
    bob.post(f"/events/{eid}/registrations/email", {"to": "missing", "who": "drivers", "subject": "Sign please",
                                                     "body": "{unsigned releases}", "action": "send"})
    assert {m["to"] for m in app.extensions["outbox"] if m["subject"] == "Sign please"} == \
        {"jordan@example.com", "alex@example.com", "pat@example.com"}


def test_only_organizers_email(app, client, three_cars):
    bob, eid, ids = three_cars
    eve = client().signup("Eve", "eve@example.com")
    assert eve.get(f"/events/{eid}/registrations/email").status_code == 403
    assert eve.post(f"/events/{eid}/registrations/bulk", {"action": "class", "class_id": "2", "id": [str(ids[1])]}).status_code == 403


def test_reminders_a_week_and_a_day_before(app, three_cars):
    bob, eid, ids = three_cars                   # the event is on 2030-03-14
    import regmail
    with app.test_request_context():
        with app.app_context():
            import db
            db.run("UPDATE registrations SET created_at = '2030-01-01T00:00:00'")
        assert regmail.send_reminders(date(2030, 3, 1)) == 0                  # too early
        assert regmail.send_reminders(date(2030, 3, 8)) == 3                  # a week before
        assert regmail.send_reminders(date(2030, 3, 9)) == 0                  # once only
        week = [m for m in app.extensions["outbox"] if "is on" in m["subject"]]
        assert len(week) == 3 and any("Releases still to sign" in m["body"] for m in week)
        assert any(m["to"] == "casey@example.com" for m in app.extensions["outbox"])   # her own link again
        assert regmail.send_reminders(date(2030, 3, 13)) == 3                 # the day before
        assert any("is tomorrow" in m["subject"] for m in app.extensions["outbox"])
        msgs = _all(app, "SELECT * FROM event_messages WHERE automatic = 1")
        assert len(msgs) == 2


def test_reminders_can_be_turned_off(app, three_cars):
    bob, eid, ids = three_cars
    setup(bob, eid, remind_week="", remind_day="")
    import regmail
    with app.test_request_context():
        assert regmail.send_reminders(date(2030, 3, 8)) == 0
        assert regmail.send_reminders(date(2030, 3, 13)) == 0
