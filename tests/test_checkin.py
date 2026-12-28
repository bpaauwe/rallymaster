"""Check-in on a phone, phase 6 of event registration (checkin.py)."""
import json

import pytest

from test_registration import _all, club_event, entry, setup, slug_of  # noqa: F401  (fixture)
from test_route_management import row
from test_waivers import make_waivers


@pytest.fixture()
def ready(app, client, club_event):
    bob, eid = club_event
    aw, mw = make_waivers(bob, app)
    setup(bob, eid, waiver_id=str(aw), minor_waiver_id=str(mw), price_entry="45")
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    client().post(f"/e/{slug}/register", entry(driver_name="Alex Rivera", driver_email="alex@example.com", adult_name="",
                                                adult_email="", minors="no", class_id="3"))
    return bob, eid


def act(c, eid, **body):
    return c.c.post(f"/checkin/{eid}/act", json=body, headers={"X-CSRF-Token": c.token()})


def test_page_lists_cars_with_what_they_need(app, ready):
    bob, eid = ready
    page = bob.get(f"/checkin/{eid}").get_data(as_text=True)
    assert "Check-in" in page and "checkin.js" in page
    cars = json.loads(bob.get(f"/checkin/{eid}/data").data)["cars"]
    j = next(c for c in cars if c["driver"] == "Jordan Lee")
    assert j["car"] == 1 and j["due"] == 4500 and j["due_text"] == "$45" and not j["in"]
    assert [u["name"] for u in j["unsigned"]] == ["Jordan Lee", "Casey Lee", "Maya (12)"]
    assert j["sign"].endswith("/sign?back=checkin") and j["emergency"] == "Robin Lee 916 555 0199"
    assert "Check-in" in bob.get(f"/events/{eid}").get_data(as_text=True)


def test_check_in_pay_class_and_undo(app, ready):
    bob, eid = ready
    rid = row(app, "SELECT id FROM registrations WHERE car_no = 1")["id"]
    r = act(bob, eid, id=rid, action="paid")
    assert r.status_code == 200 and r.json["car"]["paid"] and r.json["car"]["due"] == 0
    act(bob, eid, id=rid, action="class", value=2)
    act(bob, eid, id=rid, action="in")
    reg = row(app, "SELECT * FROM registrations WHERE id = ?", rid)
    assert reg["checked_in_at"] and reg["paid_cents"] == 4500 and reg["paid_how"] == "at check-in" and reg["class_id"] == 2
    assert row(app, "SELECT class_id FROM teams WHERE id = ?", reg["team_id"])["class_id"] == 2
    first = reg["checked_in_at"]
    act(bob, eid, id=rid, action="in")                        # sent twice from an offline queue: no harm
    assert row(app, "SELECT checked_in_at FROM registrations WHERE id = ?", rid)["checked_in_at"] == first
    act(bob, eid, id=rid, action="out")
    assert row(app, "SELECT checked_in_at FROM registrations WHERE id = ?", rid)["checked_in_at"] is None
    lst = bob.get(f"/events/{eid}/registrations").get_data(as_text=True)
    assert "paid" in lst
    assert act(bob, eid, id=rid, action="class", value=999).status_code == 400
    assert act(bob, eid, id=12345, action="in").status_code == 404


def test_helpers_check_in_and_strangers_cannot(app, client, ready):
    bob, eid = ready
    helper = client().signup("Hal", "hal@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "hal@example.com", "role": "helper"})
    assert helper.get(f"/checkin/{eid}").status_code == 200
    rid = row(app, "SELECT id FROM registrations WHERE car_no = 2")["id"]
    assert act(helper, eid, id=rid, action="in").status_code == 200
    eve = client().signup("Eve", "eve@example.com")
    assert eve.get(f"/checkin/{eid}").status_code == 403
    assert act(eve, eid, id=rid, action="out").status_code == 403


def test_signing_from_check_in_comes_back(app, client, ready):
    bob, eid = ready
    code = row(app, "SELECT code FROM registrations WHERE car_no = 2")["code"]
    aid = row(app, "SELECT id FROM registrants WHERE name = 'Alex Rivera'")["id"]
    page = bob.get(f"/r/{code}/sign?back=checkin").get_data(as_text=True)
    assert "Back to check-in" in page
    r = bob.post(f"/r/{code}/sign?back=checkin", {f"a{aid}_name": "Alex Rivera", f"a{aid}_agree": "1"})
    assert r.headers["Location"].endswith(f"/checkin/{eid}")


def test_service_worker_scope(app, client):
    r = client().get("/checkin/sw.js")
    assert r.status_code == 200 and r.headers["Service-Worker-Allowed"] == "/checkin/"
