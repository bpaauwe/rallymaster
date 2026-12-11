"""The team's run page (run.py): stops, route instructions, marks, offline use, and the
RALLY_PREVIEW_TYPES setting that lets a test site try live route types early."""
import json
import os
import re
import shutil
import subprocess
import uuid

import pytest

from conftest import live_state, set_stage  # noqa: F401
from test_hidden_stops import make_live_route
from test_route_management import make_route, row  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture()
def running(app, client, make_club):
    """A photo rally with two photo spots; one team, joined on a phone. Returns (bob, phone, event id)."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_live_route(app, bob, visibility="private")
    place(app, rid, "P2", 38.7425, -120.7990)                     # P1's position is typed on its line
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day"})
    eid = row(app, "SELECT id FROM events")["id"]
    live_state(bob, eid, "open", self_signup="off")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Gravel Travelers", "car_no": "12"})
    phone = client()
    phone.post(f"/join/{row(app, 'SELECT join_code FROM teams')['join_code']}")
    return bob, phone, eid


def place(app, rid, key, lat, lon, photo=None):
    """Give a stop of the route's current version a captured position (as the photo spot page does)."""
    import db
    with app.app_context():
        vid = db.one("SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
        db.run("UPDATE route_stops SET lat = ?, lon = ?, photo = ? WHERE route_version_id = ? AND stop_key = ?",
               lat, lon, photo, vid, key.upper())


def status(bob, eid, s):
    live_state(bob, eid, s, self_signup="off")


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
    assert b"<h1>Photo Day</h1>" in page and b'<h2 class="list-head">Photo spots</h2>' in page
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
    assert b"&larr; Photo spots</a>" in page                        # back to the list, not "the team"
    pages = [page, phone.get(f"/team/stop/{t2}").data]
    named = next(p for p in pages if b"SECRET-CAPTION" in p)
    assert re.search(rb"<h1>SECRET-CAPTION red barn</h1>.*SECRET-DETAILS quilt block", named, re.S)
    assert b"SECRET-DETAILS" not in phone.get("/team/").data      # the list shows names only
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
    assert b"appear here when the event starts" in page and not tokens(page)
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
    body = "[ROUTE]\n0.00 | Start\n[STOPS]\n" + "".join(f"P{i} | photo | 38.7{i},-120.7 | | Spot caption {i}\n" for i in range(1, 9))
    with app.app_context():
        import stopstore
        vid = db.one("SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
        db.run("DELETE FROM route_stops WHERE route_version_id = ?", vid)
        text, _, _, _ = stopstore.take_in(vid, "photo", routeinfo.compose("photo", "R", body))
        db.run("UPDATE route_versions SET text = ? WHERE id = ?", text, vid)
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


def test_preview_types_offer_a_course_marker_rally(tmp_path, client, monkeypatch):
    """Every type is finished now, so this treats course marker rallies as not yet finished to check
    RALLY_PREVIEW_TYPES still offers such a type."""
    import dataclasses
    import kinds
    monkeypatch.setitem(kinds.KINDS, "markers", dataclasses.replace(kinds.KINDS["markers"], enabled=False))
    os.environ["RALLY_DATABASE"] = str(tmp_path / "m.sqlite3")
    import app as app_module
    import routeinfo
    from conftest import Client
    a = app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "p.sqlite3"), "SECRET_KEY": "t",
                               "PREVIEW_TYPES": "markers, nonsense"})
    try:
        assert routeinfo.KIND_LABELS == {"tsd": "TSD rally", "drive": "Group drive", "photo": "Photo rally", "hunt": "Q&A rally",
                                         "poker": "Poker run", "markers": "Course marker rally", "trail": "Clue trail"}
        bob = Client(a).signup("Bob", "bob@example.com")
        assert b'value="markers"' not in bob.get("/routes/new").data            # not in a club: TSD and group drives
        with a.app_context():                                                   # a club member gets every type
            import db
            db.run("INSERT INTO clubs (name, slug, created_at) VALUES ('C', 'c', ?)", db.now())
            db.run("INSERT INTO club_members (club_id, user_id, role, status, joined_at) VALUES (1, "
                   "(SELECT id FROM users WHERE email = 'bob@example.com'), 'member', 'active', ?)", db.now())
        page = bob.get("/routes/new").data
        assert b'value="markers" data-layout="drive" data-label="Course marker rally"' in page
        rid = make_route(bob, "Marker Run", "[ROUTE]\n0.00 | Start | S\n[STOPS]\nM1 | marker | @S +0.1\n", kind="markers")
        got = row(a, "SELECT r.kind, v.text FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                     "WHERE r.id = ?", rid)
        assert got["kind"] == "markers" and got["text"].startswith("Type: Course marker rally")
        editor = bob.get(f"/routes/{rid}/edit").data
        assert b'<body data-kind="drive" data-type="markers">' in editor and b">Course marker rally</span>" in editor
        # sheets for a marker rally are built with the group drive layout, and check its stops
        r = bob.post("/generate", {"data": "[ROUTE]\n0.00 | Start\n[STOPS]\nP1 | photo\n", "kind": "markers",
                                   "mode": "participant", "title": "T"})
        assert b"&#39;photo&#39; stops aren&#39;t used in this route type" in r.data
    finally:
        app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "q.sqlite3"), "SECRET_KEY": "t"})
    assert "markers" not in routeinfo.KIND_LABELS                  # the next app without the setting resets it
    assert "poker" in routeinfo.KIND_LABELS                        # poker runs are out of preview
    monkeypatch.undo()                                             # course marker rallies are finished after all
    app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "r.sqlite3"), "SECRET_KEY": "t"})
    assert "markers" in routeinfo.KIND_LABELS


@pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")
def test_service_worker_logic():
    r = subprocess.run(["node", os.path.join(HERE, "js", "sw_test.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
