"""Phase 4 of event registration: prices, discount codes, meals, the organizer's questions, the car limit
and the waitlist (regextras.py, registration.py)."""
import json

import pytest

from test_registration import _all, club_event, entry, setup, slug_of  # noqa: F401  (fixture)
from test_route_management import row

MEALS = "[Lunch at the Old Mill]\nTri-tip sandwich | $18\nVegetarian pasta | $16 | 1\nKids' grilled cheese | $8 | | under 18"
QUESTIONS = "Is this your first rally? | choice | Yes, first one / A few / Lots | required\nBringing a dog? | yes/no"
CODES = "WORKER | entry | 1 | Course workers\nNEWBIE10 | $10"


def priced(bob, eid, **extra):
    data = dict(price_entry="45", included_people="2", price_extra="10", price_child="0", price_member_off="5",
                meals=MEALS, questions=QUESTIONS, codes=CODES)
    data.update(extra)
    return setup(bob, eid, **data)


def choice_ids(app):
    return {c["name"]: c["id"] for c in _all(app, "SELECT * FROM meal_choices")}


def q_ids(app):
    return [q["id"] for q in _all(app, "SELECT * FROM reg_questions ORDER BY position")]


def with_extras(app, **extra):
    c, q = choice_ids(app), q_ids(app)
    data = entry(**{f"meal_1_driver": str(c["Tri-tip sandwich"]), f"meal_1_adult": str(c["Vegetarian pasta"]),
                    f"meal_1_child": str(c["Kids' grilled cheese"]), f"q{q[0]}": "A few"})
    data.update(extra)
    return data


def test_settings_lines_round_trip(app, client, club_event):
    bob, eid = club_event
    r = priced(bob, eid)
    assert b"Registration saved" in r.data
    page = bob.get(f"/events/{eid}/registration").get_data(as_text=True)
    assert "Vegetarian pasta | $16 | 1" in page and "Kids&#39; grilled cheese | $8 | | under 18" in page
    assert "Is this your first rally? | choice | Yes, first one / A few / Lots | required" in page
    assert "WORKER | entry | 1 | Course workers" in page and 'value="45"' in page
    bad = priced(bob, eid, meals="[Lunch]\nSoup | lots")
    assert b"isn&#39;t an amount" in bad.data or b"isn't an amount" in bad.data
    bad = priced(bob, eid, questions="Size? | choice | Small")
    assert b"give the choices" in bad.data
    bad = priced(bob, eid, codes="WORKER | free\nWORKER | $5")
    assert b"is there twice" in bad.data
    bad = priced(bob, eid, price_early="40")
    assert b"early-bird price" in bad.data


def test_public_page_shows_prices(app, client, club_event):
    bob, eid = club_event
    priced(bob, eid)
    page = client().get(f"/e/{slug_of(app, eid)}").get_data(as_text=True)
    assert "Entry, per car (2 adults)" in page and "$45" in page and "Each extra adult" in page
    assert "Club members" in page and "Lunch at the Old Mill" in page and "$8–$18" in page


def test_price_meals_and_answers(app, client, club_event):
    bob, eid = club_event
    priced(bob, eid)
    slug = slug_of(app, eid)
    form = client().get(f"/e/{slug}/register").get_data(as_text=True)
    assert "Tri-tip sandwich, $18" in form and "Is this your first rally?" in form and 'name="code"' in form
    assert 'data-entry="4500"' in form
    v = client()
    r = v.post(f"/e/{slug}/register", with_extras(app))
    assert r.status_code == 302
    reg = row(app, "SELECT * FROM registrations")
    assert reg["amount_cents"] == 4500 + 1800 + 1600 + 800                  # 2 adults covered, child free
    assert json.loads(reg["answers"]) == {str(q_ids(app)[0]): "A few"}
    orders = _all(app, "SELECT o.*, p.name FROM meal_orders o JOIN registrants p ON p.id = o.registrant_id ORDER BY p.position")
    assert [o["name"] for o in orders] == ["Jordan Lee", "Casey Lee", "Maya"]
    mine = v.get(f"/r/{reg['code']}").get_data(as_text=True)
    assert "Due at check-in" in mine and "$87" in mine and "Vegetarian pasta" in mine and "A few" in mine
    mail = next(m for m in app.extensions["outbox"] if m["to"] == "jordan@example.com")
    assert "Due at check-in: $87" in mail["body"]
    lst = bob.get(f"/events/{eid}/registrations").get_data(as_text=True)
    assert "$87" in lst and "Tri-tip sandwich <b>1</b>" in lst
    csv = bob.get(f"/events/{eid}/registrations?format=csv").get_data(as_text=True)
    assert "Is this your first rally?" in csv.splitlines()[0] and "87.00" in csv
    car = bob.get(f"/events/{eid}/registrations/{reg['id']}").get_data(as_text=True)
    assert "Bringing a dog?" not in car and "A few" in car


def test_meal_limit_child_only_and_required_answer(app, client, club_event):
    bob, eid = club_event
    priced(bob, eid)
    slug = slug_of(app, eid)
    c, q = choice_ids(app), q_ids(app)
    r = client().post(f"/e/{slug}/register", with_extras(app, **{f"q{q[0]}": ""}))
    assert r.status_code == 400 and b"Answer: Is this your first rally?" in r.data
    r = client().post(f"/e/{slug}/register", with_extras(app, meal_1_driver=str(c["Kids' grilled cheese"])))
    assert r.status_code == 400 and b"for children only" in r.data
    client().post(f"/e/{slug}/register", with_extras(app))                    # takes the only pasta
    r = client().post(f"/e/{slug}/register", with_extras(app, driver_email="alex@example.com", driver_name="Alex Rivera"))
    assert r.status_code == 400 and b"Only 0 Vegetarian pasta left" in r.data
    form = client().get(f"/e/{slug}/register").get_data(as_text=True)
    assert "Vegetarian pasta, $16 (none left)" in form


def test_codes_members_extra_people_and_early_bird(app, client, club_event, monkeypatch):
    bob, eid = club_event
    import registration
    monkeypatch.setattr(registration, "local_now", lambda: "2030-02-10 10:00")
    priced(bob, eid, price_early="40", early_date="2030-02-15", meals="")
    slug = slug_of(app, eid)
    q = q_ids(app)
    # early bird, a third adult, NEWBIE10
    d = entry(adult_name=["Casey Lee", "Sam Lee"], adult_email=["casey@example.com", "sam@example.com"],
              adult_phone=["", ""], minors="no", code="newbie10", **{f"q{q[0]}": "Lots"})
    assert client().post(f"/e/{slug}/register", d).status_code == 302
    r1 = row(app, "SELECT * FROM registrations WHERE id = 1")
    assert r1["amount_cents"] == 4000 + 1000 - 1000
    # WORKER: the whole entry; one use only
    d2 = entry(driver_email="w@example.com", driver_name="Wes Worker", minors="no", code="WORKER", **{f"q{q[0]}": "Lots"})
    client().post(f"/e/{slug}/register", d2)
    assert row(app, "SELECT amount_cents FROM registrations WHERE id = 2")["amount_cents"] == 0
    d3 = entry(driver_email="x@example.com", driver_name="Xi Other", minors="no", code="WORKER", **{f"q{q[0]}": "Lots"})
    r = client().post(f"/e/{slug}/register", d3)
    assert r.status_code == 400 and b"used up" in r.data
    r = client().post(f"/e/{slug}/register", {**d3, "code": "NOPE"})
    assert b"isn&#39;t one of this event" in r.data or b"isn't one of this event" in r.data
    # a club member (Bob is one), after the early bird: the price stays as when registered
    monkeypatch.setattr(registration, "local_now", lambda: "2030-02-20 10:00")
    bob.post(f"/e/{slug}/register", entry(driver_name="Bob", driver_email="bob@example.com", adult_name="", adult_email="",
                                          minors="no", **{f"q{q[0]}": "Lots"}))
    assert row(app, "SELECT amount_cents, member FROM registrations WHERE id = 3")["amount_cents"] == 4500 - 500
    # Jordan changes after the early bird: still the early-bird price, and keeps the code
    v = client()
    code = r1["code"]
    v.post(f"/r/{code}/change", {**d, "code": ""})
    assert row(app, "SELECT amount_cents FROM registrations WHERE id = 1")["amount_cents"] == 4000


def test_waitlist_offer_and_accept(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid, car_limit="1", offer_hours="24")
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    page = client().get(f"/e/{slug}").get_data(as_text=True)
    assert "Join the waitlist" in page
    form = client().get(f"/e/{slug}/register").get_data(as_text=True)
    assert "Every car is taken" in form
    alex = client()
    r = alex.post(f"/e/{slug}/register", entry(driver_name="Alex Rivera", driver_email="alex@example.com", minors="no"))
    assert r.status_code == 302
    a = row(app, "SELECT * FROM registrations WHERE id = 2")
    assert (a["status"], a["car_no"], a["team_id"]) == ("waitlist", None, None)
    assert "number 1 on the waitlist" in alex.get(f"/r/{a['code']}").get_data(as_text=True)
    assert any("on the waitlist" in m["subject"] for m in app.extensions["outbox"])
    assert row(app, "SELECT COUNT(*) AS n FROM teams")["n"] == 1
    # car 1 cancels: Alex is offered the spot, held for him
    j = row(app, "SELECT code FROM registrations WHERE id = 1")["code"]
    client().post(f"/r/{j}/cancel")
    a = row(app, "SELECT * FROM registrations WHERE id = 2")
    assert a["status"] == "offered" and a["offered_until"]
    assert any(m["to"] == "alex@example.com" and "a spot is yours" in m["subject"] for m in app.extensions["outbox"])
    assert "Full" in client().get(f"/e/{slug}").get_data(as_text=True)          # the offered spot is held
    assert "Take the spot" in alex.get(f"/r/{a['code']}").get_data(as_text=True)
    alex.post(f"/r/{a['code']}/accept")
    a = row(app, "SELECT * FROM registrations WHERE id = 2")
    assert a["status"] == "registered" and a["car_no"] == 1 and a["team_id"]


def test_offer_lapses_to_the_next(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid, car_limit="1")
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    client().post(f"/e/{slug}/register", entry(driver_name="Alex Rivera", driver_email="alex@example.com", minors="no"))
    client().post(f"/e/{slug}/register", entry(driver_name="Pat Kim", driver_email="pat@example.com", minors="no"))
    bob.post(f"/events/{eid}/registrations/1/cancel")
    assert row(app, "SELECT status FROM registrations WHERE id = 2")["status"] == "offered"
    import registration
    with app.test_request_context():
        import db
        db.run("UPDATE registrations SET offered_until = '2000-01-01 00:00:00' WHERE id = 2")
        assert registration.expire_offers() == 1
    assert row(app, "SELECT status FROM registrations WHERE id = 2")["status"] == "lapsed"
    assert row(app, "SELECT status FROM registrations WHERE id = 3")["status"] == "offered"


def test_raising_the_limit_and_organizer_seat(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid, car_limit="1")
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    client().post(f"/e/{slug}/register", entry(driver_name="Alex Rivera", driver_email="alex@example.com", minors="no"))
    client().post(f"/e/{slug}/register", entry(driver_name="Pat Kim", driver_email="pat@example.com", minors="no"))
    lst = bob.get(f"/events/{eid}/registrations?status=waitlist").get_data(as_text=True)
    assert "Alex Rivera" in lst and "Pat Kim" in lst and "Jordan Lee" not in lst
    setup(bob, eid, car_limit="2")                         # one more car: Alex is offered it
    assert row(app, "SELECT status FROM registrations WHERE id = 2")["status"] == "offered"
    car = bob.get(f"/events/{eid}/registrations/3").get_data(as_text=True)
    assert "Register now (even past 2 cars)" in car
    bob.post(f"/events/{eid}/registrations/3/seat", {"how": "seat"})
    p = row(app, "SELECT * FROM registrations WHERE id = 3")
    assert p["status"] == "registered" and p["car_no"] == 2


def test_full_and_closed(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid, car_limit="1", when_full="closed")
    slug = slug_of(app, eid)
    client().post(f"/e/{slug}/register", entry())
    assert "Join the waitlist" not in client().get(f"/e/{slug}").get_data(as_text=True)
    r = client().post(f"/e/{slug}/register", entry(driver_email="alex@example.com"))
    assert r.status_code == 302 and row(app, "SELECT COUNT(*) AS n FROM registrations")["n"] == 1


def test_removed_choice_with_orders_is_put_away(app, client, club_event):
    bob, eid = club_event
    priced(bob, eid)
    client().post(f"/e/{slug_of(app, eid)}/register", with_extras(app))
    priced(bob, eid, meals="[Lunch at the Old Mill]\nTri-tip sandwich | $18")
    names = {c["name"]: c["retired"] for c in _all(app, "SELECT * FROM meal_choices")}
    assert names == {"Tri-tip sandwich": 0, "Vegetarian pasta": 1, "Kids' grilled cheese": 1}
