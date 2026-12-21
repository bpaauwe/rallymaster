"""Events on paper (phase 4 step 1): a Free member's own events, and the photo, Q&A and poker types'
choice between the teams' phones and paper (events.paper)."""
from conftest import set_stage  # noqa: F401
from test_photo_rally import BODY as PHOTO
from test_route_management import make_route, row

MARKERS = """[ROUTE]
0.00 | Right onto Main St
4.25 | Left on Carson Rd
[STOPS]
M1 | marker | 38.7421,-120.7987 | pts=5 | Red barn
"""


def premium(app, email):
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'premium' WHERE email = ?", email)


def test_free_photo_events_run_on_paper(app, client):
    amy = client().signup("Amy", "amy@example.com", plan="free")
    rid = make_route(amy, "Barns", PHOTO, kind="photo")
    amy.post("/events/new", {"club_id": "personal", "route_id": rid, "run_on": "phones", "car_count": "8"})
    e = row(app, "SELECT * FROM events")
    assert e["paper"] == 1 and e["car_count"] == 8                  # a Free member's own: paper, whatever was asked
    import db
    with app.app_context():
        docs = {d["kind"]: d for d in db.all("SELECT * FROM event_documents WHERE event_id = ?", e["id"])}
    assert docs["photos"]["include"] == 1 and docs["photo_key"]["include"] == 0      # the team sheet, not the key
    assert docs["photos"]["copies"] == 8
    page = amy.get(f"/events/{e['id']}").get_data(as_text=True)
    assert "Live settings" not in page                                               # no teams, phones or sign-up
    assert amy.get(f"/events/{e['id']}/board").status_code == 404
    amy.post(f"/events/{e['id']}/run-on", {"run_on": "phones"})
    assert row(app, "SELECT paper FROM events")["paper"] == 1                       # Free can't switch to phones
    set_stage(amy, e["id"], "open")
    with app.app_context():
        import live
        assert not live.can_join(db.one("SELECT * FROM events"))                    # nobody joins on a phone


def test_free_members_cant_run_live_only_types(app, client):
    amy = client().signup("Amy", "amy@example.com", plan="free")
    premium(app, "amy@example.com")
    rid = make_route(amy, "Markers", MARKERS, kind="markers")
    import db
    with app.app_context():
        db.run("UPDATE users SET plan = 'free' WHERE email = 'amy@example.com'")
    r = amy.post("/events/new", {"club_id": "personal", "route_id": rid})
    assert r.status_code == 403 and "need Premium" in r.get_data(as_text=True)
    assert row(app, "SELECT COUNT(*) n FROM events")["n"] == 0


def test_premium_chooses_phones_or_paper(app, client):
    bob = client().signup("Bob", "bob@example.com", plan="premium")
    premium(app, "bob@example.com")
    rid = make_route(bob, "Barns", PHOTO, kind="photo")
    bob.post("/events/new", {"club_id": "personal", "route_id": rid, "run_on": "paper", "car_count": "6"})
    e = row(app, "SELECT * FROM events")
    assert e["paper"] == 1 and e["car_count"] == 6
    page = bob.get(f"/events/{e['id']}").get_data(as_text=True)
    assert 'name="run_on" value="paper" checked' in page
    bob.post(f"/events/{e['id']}/run-on", {"run_on": "phones"})
    e = row(app, "SELECT * FROM events")
    assert e["paper"] == 0 and e["car_count"] == 1                  # a live event's cars follow its teams
    assert "Live settings" in bob.get(f"/events/{e['id']}").get_data(as_text=True)
    set_stage(bob, e["id"], "open")
    bob.post(f"/events/{e['id']}/teams", {"action": "add", "name": "Road Runners", "car_no": "7"})
    assert row(app, "SELECT COUNT(*) n FROM teams")["n"] == 1
    bob.post(f"/events/{e['id']}/run-on", {"run_on": "paper"})
    assert row(app, "SELECT paper FROM events")["paper"] == 0       # teams have joined: stays on phones


def test_paper_tsd_is_timed_with_richta(app, client):
    from test_convert import TSD
    amy = client().signup("Amy", "amy@example.com", plan="free")
    rid = make_route(amy, "Loop", TSD, kind="tsd")
    amy.post("/events/new", {"club_id": "personal", "route_id": rid})
    e = row(app, "SELECT * FROM events")
    amy.post(f"/events/{e['id']}/timing", {"action": "switch", "timing": "app"})
    with app.app_context():
        import db
        import tsd_live
        assert tsd_live.timing(db.one("SELECT * FROM events")) == "richta"
    assert "runs on paper: it's timed with Richta" in amy.get(f"/events/{e['id']}").get_data(as_text=True)
