"""Photo rallies (photo.py, positions.py): photo spots and drafts, photos and who sees them,
scoring rules, results, and pin corrections."""
import io
import json
import re
import uuid

import pytest

from conftest import live_state, set_stage  # noqa: F401

from test_route_management import make_route, row  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"not a real image, but it has the PNG signature"
BODY = """[ROUTE]
0.00 | Right onto Main St
4.25 | Left on Carson Rd | C1
[STOPS]
P1 | photo | 38.7421,-120.7987 | | Red barn | A red barn with a quilt block on the end wall, just past the creek
P2 | photo | | | Quilt block
P3 | photo | | | Never placed
"""
D = 0.001          # about 111 m of latitude


def all_rows(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)


@pytest.fixture()
def photo_route(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Photo Rally", BODY, kind="photo")
    return bob, rid


def capture(bob, rid, key, lat, lon, **extra):
    data = {"lat": str(lat), "lon": str(lon), "accuracy_m": "4.5", "spread_m": "2.1", "samples": "18", "note": "", "then": "list"}
    data.update(extra)
    return bob.post(f"/routes/{rid}/photo-spots/{key}", data, content_type="multipart/form-data")


def test_photo_spots_drafts_and_versions(app, client, photo_route):
    bob, rid = photo_route
    assert row(app, "SELECT kind FROM routes WHERE id = ?", rid)["kind"] == "photo"
    page = bob.get(f"/routes/{rid}/photo-spots").data
    assert page.count(b"/photo-spots/P") == 3 and b"Not captured" in page and b"Position typed in the route text" in page
    assert b"Photo spots" in bob.get(f"/routes/{rid}").data
    r = capture(bob, rid, "P2", 38.75, -120.80, note="Driver's side", photo=(io.BytesIO(PNG), "barn.png"))
    assert r.status_code == 302
    d = row(app, "SELECT * FROM stop_drafts")
    assert (d["stop_key"], d["lat"], d["samples"], d["note"]) == ("P2", 38.75, 18, "Driver's side")
    assert re.fullmatch(r"[0-9a-f]{32}\.png", d["photo"])
    assert row(app, "SELECT COUNT(*) n FROM route_stops WHERE lat IS NOT NULL")["n"] == 0   # nothing saved yet
    page = bob.get(f"/routes/{rid}/photo-spots").data
    assert b"1 change</b> not saved" in page and b"Changed" in page
    # problems: half a position, or a file that isn't an image
    assert capture(bob, rid, "P3", 38.7, "").status_code == 400
    r = capture(bob, rid, "P3", 38.7, -120.7, photo=(io.BytesIO(b"GIF89a..."), "x.gif"))
    assert r.status_code == 400 and b"isn&#39;t a JPEG, PNG or WebP image" in r.data
    assert bob.get(f"/routes/{rid}/photo-spots/P9").status_code == 404
    # Save version: one new version for the whole session
    r = bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"}, follow_redirects=True)
    assert b"Saved as version 2 (P2)" in r.data
    v2 = row(app, "SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
    assert row(app, "SELECT lat FROM route_stops WHERE route_version_id = ? AND stop_key = 'P2'", v2)["lat"] == 38.75
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0
    # positions follow the route into later versions, and stay out of copies by other people
    bob.post(f"/routes/{rid}/save", {"title": "Foothills Photo Rally", "data": BODY + "# a note\n", "kind": "photo",
                                     "visibility": "public", "action": "new_version"})
    v3 = row(app, "SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
    assert v3 != v2 and row(app, "SELECT COUNT(*) n FROM route_stops WHERE route_version_id = ? AND lat IS NOT NULL",
                            v3)["n"] == 1
    sue = client().signup("Sue", "sue@example.com")
    sue.post(f"/routes/{rid}/copy")
    copy_vid = row(app, "SELECT current_version_id FROM routes WHERE owner_user_id != 1 AND copied_from_id = ?", rid)
    assert copy_vid is not None and row(app, "SELECT COUNT(*) n FROM route_stops WHERE route_version_id = ?",
                                        copy_vid[0])["n"] == 0
    # discarding
    capture(bob, rid, "P3", 38.76, -120.81)
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "discard"})
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0
    # only the route's editors
    assert sue.get(f"/routes/{rid}/photo-spots").status_code == 403
    assert client().get(f"/routes/{rid}/photo-spots").status_code == 302
    drive = make_route(bob, "Drive", "0.00 | Start", kind="drive")
    assert bob.get(f"/routes/{drive}/photo-spots").status_code == 404


@pytest.fixture()
def photo_event(app, client, make_club, photo_route):
    """A running photo rally: P1 typed, P2 captured with a photo, P3 never placed; two teams on phones."""
    bob, rid = photo_route
    capture(bob, rid, "P2", 38.75, -120.80, photo=(io.BytesIO(PNG), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day"})
    eid = row(app, "SELECT id FROM events")["id"]
    live_state(bob, eid, "running", self_signup="off")
    phones = {}
    for name, car in (("Gravel Travelers", "12"), ("Rally Rookies", "21")):
        bob.post(f"/events/{eid}/teams", {"action": "add", "name": name, "car_no": car})
        p = client()
        p.post(f"/join/{row(app, 'SELECT join_code FROM teams WHERE name = ?', name)['join_code']}")
        phones[name] = p
    return bob, rid, eid, phones


def stop_tokens(phone):
    """{caption: token} from the team page."""
    page = phone.get("/team/").data.decode()
    return dict((cap, tok) for tok, cap in re.findall(r'/team/stop/([0-9a-f]{16})">.*?<span class="name">([^<]+)</span>', page, re.S))


def mark(phone, token, lat, lon):
    body = {"spot": token, "lat": lat, "lon": lon, "accuracy_m": 5, "n_samples": 10, "client_uuid": str(uuid.uuid4())}
    r = phone.c.post("/team/mark", data=json.dumps(body), content_type="application/json")
    assert r.status_code == 200, r.data
    return r


def test_run_page_photos(app, client, photo_event):
    bob, rid, eid, phones = photo_event
    p = phones["Gravel Travelers"]
    toks = stop_tokens(p)
    assert set(toks) == {"Red barn", "Quilt block"}                # P3 has no position, so it isn't listed
    photo = row(app, "SELECT photo FROM route_stops WHERE stop_key = 'P2' AND photo IS NOT NULL")["photo"]
    assert f"/photos/{photo}".encode() in p.get("/team/").data
    assert f"/photos/{photo}".encode() in p.get(f"/team/stop/{toks['Quilt block']}").data
    assert p.get("/team/offline-manifest").get_json()["media"] == [f"/photos/{photo}"]
    # who may see the photo
    assert p.get(f"/photos/{photo}").data == PNG and bob.get(f"/photos/{photo}").status_code == 200
    assert client().get(f"/photos/{photo}").status_code == 404
    assert client().signup("Sue", "sue@example.com").get(f"/photos/{photo}").status_code == 404
    live_state(bob, eid, "closed", self_signup="off")
    assert p.get(f"/photos/{photo}").status_code == 404
    assert bob.get("/photos/../app.py").status_code == 404 and bob.get("/photos/nothere.png").status_code == 404


def test_scoring_results_and_pins(app, client, photo_event):
    bob, rid, eid, phones = photo_event
    gt, rr = phones["Gravel Travelers"], phones["Rally Rookies"]
    toks = stop_tokens(gt)
    # Gravel Travelers: P1 about 111 m off, P2 spot on. Rally Rookies: P1 only, about 22 m off.
    mark(gt, toks["Red barn"], 38.7421 + D, -120.7987)
    mark(gt, toks["Quilt block"], 38.75, -120.80)
    mark(rr, toks["Red barn"], 38.7421 + D / 5, -120.7987)
    page = bob.get(f"/events/{eid}/results").data.decode()
    # defaults: cap 200 m, missed 250 m, rounded to 5 m. GT: 110 + 0 = 110 m; RR: 20 + 250 = 270 m
    assert re.search(r"<strong>1</strong>.*?Gravel Travelers.*?361 ft", page, re.S)
    assert re.search(r"<strong>2</strong>.*?Rally Rookies.*?886 ft", page, re.S)
    assert "P3 has no position yet" in page and "not final" in page
    # each team's spots open in a pop-up, with the spot names
    assert 'data-open-dialog="team-spots-1"' in page and '<dialog class="popup" id="team-spots-2"' in page
    rookies = page[page.index('id="team-spots-2"'):]
    assert re.search(r"Car 21 · Rally Rookies.*?<strong>P1</strong> <span class=\"muted\">Red barn</span>.*?not marked",
                     rookies[:rookies.index("</dialog>")], re.S)
    csv_text = bob.get(f"/events/{eid}/results.csv").data.decode()
    assert "1,12,Gravel Travelers,110.0,0" in csv_text and "2,21,Rally Rookies,270.0,1" in csv_text
    # rules, entered in feet
    bob.post(f"/events/{eid}/photo-rules", {"cap_m": "300", "missing_penalty_m": "500", "round_to_m": "0",
                                            "mark_policy": "best"})
    s = json.loads(row(app, "SELECT settings_json FROM events")[0])["photo"]
    assert s == {"cap_m": 91.44, "missing_penalty_m": 152.4, "round_to_m": 0.0, "mark_policy": "best"}
    assert "Gravel Travelers" in bob.get(f"/events/{eid}/results").data.decode()
    # correct P1's pin for this event: Gravel Travelers' mark becomes exact
    bob.post(f"/events/{eid}/results/pin", {"key": "P1", "action": "set", "lat": 38.7421 + D, "lon": -120.7987})
    csv_text = bob.get(f"/events/{eid}/results.csv").data.decode()
    assert "1,12,Gravel Travelers,0.0,0" in csv_text
    assert "Pin corrected" in bob.get(f"/events/{eid}/results").data.decode()
    # copy it into the route as a new version; the event keeps its own version
    vid_event = row(app, "SELECT route_version_id FROM events")[0]
    r = bob.post(f"/events/{eid}/results/pin", {"key": "P1", "action": "to_route"}, follow_redirects=True)
    assert b"into the course as version 3" in r.data
    cur = row(app, "SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
    p1 = row(app, "SELECT * FROM route_stops WHERE route_version_id = ? AND stop_key = 'P1'", cur)
    assert p1["adj_lat"] == pytest.approx(38.7431) and row(app, "SELECT route_version_id FROM events")[0] == vid_event
    bob.post(f"/events/{eid}/results/pin", {"key": "P1", "action": "clear"})
    assert row(app, "SELECT COUNT(*) n FROM event_stop_overrides")["n"] == 0
    # teams see results only once the event is final
    assert rr.get("/team/results").status_code == 302
    live_state(bob, eid, "final", self_signup="off")
    page = rr.get("/team/results").data.decode()
    assert "Place 2" in page and "Gravel Travelers" in page and "not marked" in page
    assert b"See results" in rr.get("/team/").data
    assert "/team/results" in rr.get("/team/offline-manifest").get_json()["pages"]


def test_who_can_see_and_change_results(app, client, photo_event):
    bob, rid, eid, phones = photo_event
    sue = client().signup("Sue", "sue@example.com")
    assert sue.get(f"/events/{eid}/results").status_code == 404
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    page = sue.get(f"/events/{eid}/results")
    assert page.status_code == 200 and b"Use the suggested pin" not in page.data
    assert sue.post(f"/events/{eid}/results/pin", {"key": "P1", "action": "set", "lat": 1, "lon": 1}).status_code == 403
    assert sue.post(f"/events/{eid}/photo-rules", {"cap_m": "1"}).status_code == 403
    assert sue.get(f"/photos/{row(app, 'SELECT photo FROM route_stops WHERE photo IS NOT NULL')['photo']}").status_code == 200  # helpers see photos


def test_event_page_has_photo_scoring(app, photo_event):
    bob, rid, eid, phones = photo_event
    page = bob.get(f"/events/{eid}").data
    assert b"Save scoring rules" in page and b'value="656"' in page and b'value="820"' in page and b"/results" in page


def test_editor_help_follows_the_route_type(app, client, photo_route):
    bob, rid = photo_route
    page = bob.get(f"/routes/{rid}/edit").data.decode()
    assert 'data-type="photo"' in page and "<span data-type-label>Photo rally</span> sections" in page
    assert "Photo spots ([STOPS])" in page and "Type: <span data-type-label>Photo rally</span>" in page
    drive = make_route(bob, "Drive", "0.00 | Start", kind="drive")
    page = bob.get(f"/routes/{drive}/edit").data.decode()
    assert 'data-type="drive"' in page and "<span data-type-label>Group drive</span> sections" in page


def test_photo_spots_added_renamed_moved_and_deleted(app, client, photo_route):
    """The Photo spots page is a stop editor now: spots are added, named, moved and deleted there."""
    bob, rid = photo_route
    page = bob.get(f"/routes/{rid}/photo-spots/new").data.decode()
    assert 'action="/routes/1/photo-spots/new"' in page and "New photo spot" in page and ">P4<" in page
    r = bob.post(f"/routes/{rid}/photo-spots/new", {"title": "Covered bridge", "details": "Look for the red roof",
                                                    "lat": "38.76", "lon": "-120.81", "then": "list"})
    assert r.status_code == 302
    capture(bob, rid, "P1", 38.7421, -120.7987, title="Red barn, again", details="With the quilt block")
    assert bob.post(f"/routes/{rid}/photo-spots/P2", {"title": "Bad | name"}).status_code == 400
    bob.post(f"/routes/{rid}/photo-spots/P3", {"action": "delete"})
    bob.post(f"/routes/1/stops/order", {"key": "P4", "before": "P1"})
    page = bob.get(f"/routes/{rid}/photo-spots").data.decode()
    assert "Covered bridge" in page and "New" in page and "P3" not in page.split('id="se-list"')[1].split("</ol>")[0]
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    rows = _rows(app, rid)
    assert [(r["stop_key"], r["seq"]) for r in rows] == [("P4", 1), ("P1", 2), ("P2", 3)]
    assert (rows[0]["title"], rows[0]["details"], rows[0]["lat"]) == ("Covered bridge", "Look for the red roof", 38.76)
    assert (rows[1]["title"], rows[1]["details"]) == ("Red barn, again", "With the quilt block")
    text = bob.get(f"/routes/{rid}/download/txt").data.decode()
    assert "P4 | photo | | | Covered bridge | Look for the red roof" in text and "P3 |" not in text


def _rows(app, rid):
    import db
    with app.app_context():
        return db.all("SELECT s.* FROM route_stops s JOIN routes r ON r.current_version_id = s.route_version_id "
                      "WHERE r.id = ? ORDER BY s.seq", rid)


def test_typing_a_spots_position(app, client, photo_route):
    bob, rid = photo_route
    page = bob.get(f"/routes/{rid}/photo-spots/P3").data.decode()
    assert 'name="lat"' in page and 'name="lon"' in page and "Or type it" in page
    assert '<details class="nums"' in page and page.index('name="lat"') < page.index('<details class="nums"')
    r = bob.post(f"/routes/{rid}/photo-spots/P3", {"title": "Never placed", "lat": "38.7431, -120.7962", "lon": "",
                                                   "adj_lat": "38.7432 -120.7963", "then": "list"})
    assert r.status_code == 302
    d = row(app, "SELECT lat, lon, adj_lat, adj_lon, samples FROM stop_drafts WHERE stop_key = 'P3'")
    assert (d["lat"], d["lon"], d["adj_lat"], d["adj_lon"], d["samples"]) == (38.7431, -120.7962, 38.7432, -120.7963, None)
    page = bob.get(f"/routes/{rid}/photo-spots").data.decode()
    assert "Position typed in · pin adjusted" in page
    assert "<b>Typed in</b> · 38.74310, -120.79620" in bob.get(f"/routes/{rid}/photo-spots/P3").data.decode()
