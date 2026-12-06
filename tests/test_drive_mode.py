"""Drive mode, step 4: the drive link on a group drive event, and the drive mode page (drive_mode.py)."""
import html
import json
import os
import shutil
import subprocess

import pytest

from conftest import set_stage
from test_route_management import make_route, row

DRIVE = """[BEFORE]
Meet at the **Grange hall**, 9:30.
- Fuel up first
[ROUTE]
0.00 | Start at the Grange hall | | 38.9312,-121.0587
0.45 | Right onto Main St | MAIN
| Stay in the right lane
NOTE | Regroup at the store
2.10 | Left onto Oak Rd; back to <MAIN> later
[AFTER]
Lunch at the park.
"""


@pytest.fixture()
def drive_event(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Fall Colors Drive", DRIVE, kind="drive")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Fall Colors", "event_date": "2030-10-17"})
    eid = row(app, "SELECT id FROM events")["id"]
    return bob, eid, rid


def token(app):
    return json.loads(row(app, "SELECT settings_json FROM events")["settings_json"] or "{}").get("drive", {}).get("token")


def test_drive_section_and_link(app, drive_event, client):
    bob, eid, rid = drive_event
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'id="drive"' in page and "Make the drive link" in page and "1 of 4 instructions have a position" in page
    bob.post(f"/events/{eid}/drive-link", {"action": "make"})
    t = token(app)
    assert t and len(t) >= 8
    page = bob.get(f"/events/{eid}").data.decode()
    assert f'value="http://localhost/drive/{t}"' in page and "It works once the event is open." in page
    assert client().get(f"/drive/{t}").status_code == 410                         # a draft: not yet
    set_stage(bob, eid, "open")
    r = client().get(f"/drive/{t}")
    assert r.status_code == 200
    p = r.data.decode()
    data = json.loads(html.unescape(p.split('data-route="')[1].split('"')[0]))
    assert [x["text"] for x in data["rows"]] == ["Start at the Grange hall", "Right onto Main St", "Stay in the right lane",
                                                  "Regroup at the store", "Left onto Oak Rd; back to 2 later"]
    assert [x["mileage"] for x in data["rows"]] == [0.0, 0.45, None, None, 2.1]
    assert data["rows"][0]["where"] == [38.9312, -121.0587] and data["rows"][3]["note"] is True
    assert data["before"][0]["paras"] == ["Meet at the Grange hall, 9:30.", "• Fuel up first"]
    assert "Lunch at the park." in p and "drive.js" in p and "tripmeter.js" in p
    assert "My routes" not in p                                                     # a phone screen of its own
    bob.post(f"/events/{eid}/drive-link", {"action": "make"})
    assert client().get(f"/drive/{t}").status_code == 404 and token(app) != t        # replaced
    bob.post(f"/events/{eid}/drive-link", {"action": "off"})
    assert token(app) is None and "Make the drive link" in bob.get(f"/events/{eid}").data.decode()


def test_link_works_for_a_week_after(app, drive_event, client):
    bob, eid, rid = drive_event
    bob.post(f"/events/{eid}/drive-link", {"action": "make"})
    t = token(app)
    set_stage(bob, eid, "closed")
    assert client().get(f"/drive/{t}").status_code == 200                         # 2030: well within the week
    import db
    with app.app_context():
        db.run("UPDATE events SET event_date = '2020-01-01'")
    r = client().get(f"/drive/{t}")
    assert r.status_code == 410 and "more than 7 days ago" in r.data.decode()


def test_cards_and_service_worker(app, drive_event, client):
    bob, eid, rid = drive_event
    assert bob.get(f"/events/{eid}/drive-cards").status_code == 404                # no link yet
    bob.post(f"/events/{eid}/drive-link", {"action": "make"})
    page = bob.get(f"/events/{eid}/drive-cards").data.decode()
    assert page.count("<svg") == 6 and f"/drive/{token(app)}" in page
    sw = client().get("/drive/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.headers["Content-Type"] and "caches.match" in sw.data.decode()


def test_only_for_group_drives_and_organizers(app, client, make_club):
    from test_event_area import PHOTO
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Photo", PHOTO, kind="photo")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photos", "event_date": "2030-10-17"})
    eid = row(app, "SELECT id FROM events")["id"]
    assert 'id="drive"' not in bob.get(f"/events/{eid}").data.decode()
    assert bob.post(f"/events/{eid}/drive-link", {"action": "make"}).status_code == 404
    assert client().get("/drive/not-a-real-token-x").status_code == 404


def test_spoken_words():
    if shutil.which("node") is None:
        pytest.skip("Node isn't installed")
    r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "js", "drive_test.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr + r.stdout
