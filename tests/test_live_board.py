"""The live board (board.py): who may see it, what it reports, check-ins by hand, and merging a
duplicate team."""
import pytest

from test_photo_rally import D, mark, photo_event, photo_route, stop_tokens  # noqa: F401
from test_route_management import row


def board(client, eid):
    r = client.get(f"/events/{eid}/board.json")
    assert r.status_code == 200, r.status_code
    return r.get_json()


def team_id(app, name):
    return row(app, "SELECT id FROM teams WHERE name = ?", name)["id"]


@pytest.fixture()
def helper(app, client, photo_event):
    bob, rid, eid, phones = photo_event
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    return sue


def test_who_sees_the_board(app, client, photo_event, helper):
    bob, rid, eid, phones = photo_event
    assert b"Live board" in bob.get(f"/events/{eid}").data           # linked from the event page
    page = bob.get(f"/events/{eid}/board")
    assert page.status_code == 200 and b'id="board-data"' in page.data and b"Rename team" in page.data
    sue_page = helper.get(f"/events/{eid}/board")
    assert sue_page.status_code == 200 and b"Rename team" not in sue_page.data   # helpers can't edit teams
    assert board(helper, eid)["can_edit"] is False and board(bob, eid)["can_edit"] is True
    stranger = client().signup("Max", "max@example.com")
    assert stranger.get(f"/events/{eid}/board").status_code == 404
    assert client().get(f"/events/{eid}/board.json").status_code == 302          # sign in first
    assert phones["Gravel Travelers"].get(f"/events/{eid}/board.json").status_code == 302


def test_board_counts_feed_and_positions(app, client, photo_event):
    bob, rid, eid, phones = photo_event
    gt = phones["Gravel Travelers"]
    toks = stop_tokens(gt)                                    # visiting the run page marks the team as seen
    mark(gt, toks["Red barn"], 38.7421 + D, -120.7987)        # about 111 m (365 ft) north of the pin
    d = board(bob, eid)
    assert d["counts"] == {"teams": 2, "joined": 2, "reached": 1, "possible": 4, "finished": 0, "stale": 0}
    assert [s["key"] for s in d["stops"] if s["lat"] is not None] == ["P1", "P2"]
    gt_row = next(t for t in d["teams"] if t["name"] == "Gravel Travelers")
    assert (gt_row["lat"], gt_row["last_stop"], gt_row["label"]) == (38.7421 + D, "P1", "Car 12 · Gravel Travelers")
    item = d["feed"][0]
    assert (item["type"], item["team"], item["stop"], item["stop_name"], item["source"]) == \
        ("checkin", "Car 12 · Gravel Travelers", "P1", "Red barn", "mark")
    assert item["distance"] == "365 ft" and item["accuracy"] == "16 ft" and item["can_remove"] is False


def test_quiet_teams_are_flagged(app, photo_event):
    bob, rid, eid, phones = photo_event
    import db
    with app.app_context():
        db.run("UPDATE teams SET last_seen_at = datetime('now', '-45 minutes') WHERE name = 'Rally Rookies'")
    d = board(bob, eid)
    assert d["counts"]["stale"] == 1 and d["stale"][0]["name"] == "Rally Rookies" and d["stale"][0]["idle_min"] >= 45
    bob.post(f"/events/{eid}/live", {"live_status": "scoring", "units": "imperial", "self_signup": "off"})
    assert board(bob, eid)["counts"]["stale"] == 0                   # only while the event runs


def test_check_in_by_hand(app, client, photo_event, helper):
    bob, rid, eid, phones = photo_event
    rr = team_id(app, "Rally Rookies")
    r = helper.post(f"/events/{eid}/board/checkin", {"team_id": rr, "stop": "p2", "distance": "50", "note": "Phone died"})
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/events/{eid}/board")
    c = row(app, "SELECT * FROM checkins WHERE team_id = ?", rr)
    assert (c["source"], c["stop_key"], c["note"]) == ("staff", "P2", "Phone died")
    item = board(bob, eid)["feed"][0]
    assert (item["source"], item["by"], item["distance"], item["can_remove"]) == ("staff", "Sue", "50 ft", True)
    assert board(helper, eid)["feed"][0]["can_remove"] is False
    # it counts for scoring like a mark, and the team's phone shows the spot as marked
    assert "Rally Rookies" in bob.get(f"/events/{eid}/results").data.decode()
    import photo
    with app.app_context():
        e = row(app, "SELECT * FROM events WHERE id = ?", eid)
        res = photo.compute(e)["results"][rr]
    assert next(o for o in res["objects"] if o["object_id"] == "P2")["missing"] is False
    page = phones["Rally Rookies"].get("/team/").data
    assert page.count(b"hidden>Marked") == 1                     # one of two spots marked
    # bad requests are refused, and only organizers can undo it
    for bad in ({"team_id": rr, "stop": "P3"}, {"team_id": rr, "stop": "NOPE"}, {"team_id": rr, "stop": "P2", "distance": "x"},
                {"team_id": 999, "stop": "P2"}):
        before = row(app, "SELECT COUNT(*) n FROM checkins")["n"]
        helper.post(f"/events/{eid}/board/checkin", bad)
        assert row(app, "SELECT COUNT(*) n FROM checkins")["n"] == before, bad
    assert helper.post(f"/events/{eid}/board/checkin/{c['id']}/remove").status_code == 403
    assert bob.post(f"/events/{eid}/board/checkin/{c['id']}/remove").status_code == 302
    assert row(app, "SELECT COUNT(*) n FROM checkins")["n"] == 0
    # a team's own marks can't be removed
    gt = phones["Gravel Travelers"]
    mark(gt, stop_tokens(gt)["Red barn"], 38.7421, -120.7987)
    m = row(app, "SELECT id FROM checkins")["id"]
    assert bob.post(f"/events/{eid}/board/checkin/{m}/remove").status_code == 403
    # not before the event runs
    bob.post(f"/events/{eid}/live", {"live_status": "open", "units": "imperial", "self_signup": "off"})
    bob.post(f"/events/{eid}/board/checkin", {"team_id": rr, "stop": "P1"})
    assert row(app, "SELECT COUNT(*) n FROM checkins")["n"] == 1


def test_merge_a_duplicate_sign_up(app, client, photo_event, helper):
    bob, rid, eid, phones = photo_event
    bob.post(f"/events/{eid}/live", {"live_status": "running", "units": "imperial", "self_signup": "open"})
    code = row(app, "SELECT join_code FROM events WHERE id = ?", eid)["join_code"]
    dup = client()
    dup.post(f"/signup/{code}", {"car_no": "13", "name": "Gravel Travellers"})    # a second phone, a typo
    dup_id = team_id(app, "Gravel Travellers")
    mark(dup, stop_tokens(dup)["Quilt block"], 38.75, -120.80)
    d = board(bob, eid)
    signup = next(f for f in d["feed"] if f["type"] == "signup")
    assert signup["team"] == "Car 13 · Gravel Travellers"
    keep = team_id(app, "Gravel Travelers")
    assert helper.post(f"/events/{eid}/board/merge", {"team_id": dup_id, "into": keep}).status_code == 403
    r = bob.post(f"/events/{eid}/board/merge", {"team_id": dup_id, "into": keep})
    assert r.status_code == 302
    assert row(app, "SELECT COUNT(*) n FROM teams WHERE id = ?", dup_id)["n"] == 0
    assert row(app, "SELECT team_id FROM checkins")["team_id"] == keep               # its mark moved over
    page = dup.get("/team/").data.decode()                                            # the phone followed
    assert "Car 12 · Gravel Travelers" in page and "Quilt block" in page
    assert page.count("hidden>Marked") == 1
    # rename from the board comes back to the board
    r = bob.post(f"/events/{eid}/teams", {"action": "save", "team_id": keep, "name": "Gravel Travelers II",
                                          "car_no": "12", "next": "board"})
    assert r.headers["Location"].endswith(f"/events/{eid}/board")
    assert team_id(app, "Gravel Travelers II") == keep
