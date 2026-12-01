"""The team's run page (run.py): stops, route instructions, marks, offline use, and the
RALLY_PREVIEW_TYPES setting that lets a test site try live route types early."""
import json
import os
import re
import shutil
import subprocess
import uuid

import pytest

from test_hidden_stops import make_live_route
from test_route_management import make_route, row  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture()
def running(app, client, make_club):
    """A photo rally with two photo spots; one team, joined on a phone. Returns (bob, phone, event id)."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_live_route(app, bob, visibility="private")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day"})
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/events/{eid}/live", {"live_status": "open", "units": "imperial", "self_signup": "off"})
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Gravel Travelers", "car_no": "12"})
    phone = client()
    phone.post(f"/join/{row(app, 'SELECT join_code FROM teams')['join_code']}")
    return bob, phone, eid


def status(bob, eid, s):
    bob.post(f"/events/{eid}/live", {"live_status": s, "units": "imperial", "self_signup": "off"})


def tokens(page):
    return re.findall(rb'/team/stop/([0-9a-f]{16})"', page)


def mark(phone, token, uid=None, **over):
    body = {"spot": token, "lat": 38.7421, "lon": -120.7987, "accuracy_m": 6.5, "n_samples": 18,
            "client_ts": "2030-12-06T10:00:00Z", "client_uuid": uid or str(uuid.uuid4())}
    body.update(over)
    return phone.c.post("/team/mark", data=json.dumps(body), content_type="application/json")


def test_home_lists_stops_without_giving_anything_away(app, running):
    bob, phone, eid = running
    page = phone.get("/team/").data
    assert b"Gravel Travelers" in page and b"Route instructions" in page
    assert b"SECRET-CAPTION red barn" in page                     # a photo spot's caption is shown
    assert b"Spot 1" in page or b"Spot 2" in page                  # one with no caption gets a number
    assert len(tokens(page)) == 2 and not re.search(rb'[>/"]P[12][<"/ ]', page)   # keys never shown
    for secret in (b"38.7421", b"-120.79", b"[STOPS]"):
        assert secret not in page
    assert b"Marking opens when the event starts" in page
    assert phone.get("/team/").data == page                      # the same order on every visit
    route = phone.get("/team/route").data
    assert b"Larsen" in route and b"Lunch at the Grange" in route and b"38.7421" not in route


def test_stop_page_and_marking(app, client, running):
    bob, phone, eid = running
    t1, t2 = tokens(phone.get("/team/").data)
    t1, t2 = t1.decode(), t2.decode()
    page = phone.get(f"/team/stop/{t1}").data
    assert b"Marking opens when the event starts" in page and b"mark-btn" not in page
    assert phone.get("/team/stop/0123456789abcdef").status_code == 404
    assert mark(phone, t1).status_code == 403                     # not running yet
    assert mark(client(), t1).status_code == 401                 # not in a team

    status(bob, eid, "running")
    assert b'id="mark-btn"' in phone.get(f"/team/stop/{t1}").data
    uid = str(uuid.uuid4())
    r = mark(phone, t1, uid)
    assert r.status_code == 200 and r.get_json() == {"ok": True, "marks": 1}
    assert mark(phone, t1, uid).get_json() == {"ok": True, "marks": 1}        # a resend is harmless
    assert mark(phone, t2, uid).status_code == 409                            # same id, other stop
    assert mark(phone, t1).get_json()["marks"] == 2                           # marking again is kept
    for bad in ({"lat": 91}, {"lon": "x"}, {"accuracy_m": -1}, {"client_uuid": "no spaces allowed"}, {"spot": "nope"}):
        assert mark(phone, t1, **bad).status_code == 400, bad
    assert phone.c.post("/team/mark", data="not json", content_type="application/json").status_code == 400
    r = phone.c.post("/team/mark", data={"spot": t1, "lat": "38", "lon": "-120", "client_uuid": str(uuid.uuid4())})
    assert r.status_code == 400                                   # a plain form post (another site) is refused
    got = row(app, "SELECT * FROM checkins ORDER BY id LIMIT 1")
    assert (got["event_id"], got["source"], got["lat"], got["accuracy_m"], got["n_samples"]) == (eid, "mark", 38.7421, 6.5, 18)
    assert got["stop_key"] in ("P1", "P2") and got["client_ts"] == "2030-12-06T10:00:00Z"
    page = phone.get("/team/").data
    assert page.count(b'data-marked-for') == 2 and page.count(b"hidden>Marked") == 1   # one marked, one not

    status(bob, eid, "scoring")
    assert mark(phone, t1).status_code == 403
    assert b"Marking is closed" in phone.get(f"/team/stop/{t1}").data
    # check-ins go with their team
    bob.post(f"/events/{eid}/teams", {"action": "remove", "team_id": row(app, "SELECT id FROM teams")["id"]})
    assert row(app, "SELECT COUNT(*) n FROM checkins")["n"] == 0


def test_closed_event(app, running):
    bob, phone, eid = running
    t1 = tokens(phone.get("/team/").data)[0].decode()
    status(bob, eid, "closed")
    page = phone.get("/team/").data
    assert b"isn't open yet" in page and not tokens(page)
    assert phone.get(f"/team/stop/{t1}").status_code == 404
    assert b"isn't open yet" in phone.get("/team/route").data
    assert json.loads(phone.get("/team/offline-manifest").data)["pages"] == ["/team/"]


def test_offline_manifest_and_service_worker(app, client, running):
    bob, phone, eid = running
    assert client().get("/team/offline-manifest").status_code == 401
    r = phone.get("/team/offline-manifest")
    m = r.get_json()
    assert r.headers["Cache-Control"] == "no-store" and m["ok"]
    assert m["pages"][:2] == ["/team/", "/team/route"] and len(m["pages"]) == 4
    assert "/static/run.js" in m["assets"] and "/static/gps.js" in m["assets"]
    assert b"38.7421" not in r.data and b"P1" not in r.data
    for page in m["pages"] + m["assets"]:
        assert phone.get(page).status_code == 200, page
    sw = client().get("/team/sw.js")
    assert sw.status_code == 200 and sw.headers["Cache-Control"] == "no-cache" and "javascript" in sw.mimetype
    assert b"run-pages-" in sw.data


def test_each_team_gets_its_own_order(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_live_route(app, bob, visibility="private")
    import db
    import routeinfo
    body = "[ROUTE]\n0.00 | Start\n[STOPS]\n" + "".join(f"P{i} | photo | | | Spot caption {i}\n" for i in range(1, 9))
    with app.app_context():
        db.run("UPDATE route_versions SET text = ? WHERE route_id = ?", routeinfo.compose("photo", "R", body), rid)
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day"})
    eid = row(app, "SELECT id FROM events")["id"]
    status(bob, eid, "open")
    orders = []
    for n in ("A", "B", "C"):
        bob.post(f"/events/{eid}/teams", {"action": "add", "name": n})
        phone = client()
        phone.post(f"/join/{row(app, 'SELECT join_code FROM teams WHERE name = ?', n)['join_code']}")
        page = phone.get("/team/").data.decode()
        orders.append(re.findall(r"Spot caption (\d)", page))
    assert all(sorted(o) == list("12345678") for o in orders)
    assert len({tuple(o) for o in orders}) > 1                    # not every team in route order


def test_preview_types_offer_a_photo_rally(tmp_path, client):
    os.environ["RALLY_DATABASE"] = str(tmp_path / "m.sqlite3")
    import app as app_module
    import routeinfo
    from conftest import Client
    a = app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "p.sqlite3"), "SECRET_KEY": "t",
                               "PREVIEW_TYPES": "photo, nonsense"})
    try:
        assert routeinfo.KIND_LABELS == {"tsd": "TSD rally", "drive": "Group drive", "photo": "Photo rally"}
        bob = Client(a).signup("Bob", "bob@example.com")
        page = bob.get("/routes/new").data
        assert b'value="photo" data-layout="drive" data-label="Photo rally"' in page
        rid = make_route(bob, "Barn Hunt", "[ROUTE]\n0.00 | Start | S\n[STOPS]\nP1 | photo | @S +0.1\n", kind="photo")
        got = row(a, "SELECT r.kind, v.text FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                     "WHERE r.id = ?", rid)
        assert got["kind"] == "photo" and got["text"].startswith("Type: Photo rally")
        editor = bob.get(f"/routes/{rid}/edit").data
        assert b'<body data-kind="drive">' in editor and b">Photo rally</span>" in editor
        # sheets for a photo rally are built with the group drive layout, and check its stops
        r = bob.post("/generate", {"data": "[ROUTE]\n0.00 | Start\n[STOPS]\nP1 | card\n", "kind": "photo",
                                   "mode": "participant", "title": "T"})
        assert b"&#39;card&#39; stops aren&#39;t used in this route type" in r.data
    finally:
        app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "q.sqlite3"), "SECRET_KEY": "t"})
    assert "photo" not in routeinfo.KIND_LABELS                    # the next app without the setting resets it


@pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")
def test_service_worker_logic():
    r = subprocess.run(["node", os.path.join(HERE, "js", "sw_test.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
