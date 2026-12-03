"""Poker runs, step 3: automatic check-ins from recorded tracks (checkins_auto.py, /team/fixes).

The tracks are made up the way a phone would record them: a fix every 5 s along a road, at a speed,
with an accuracy. The stop C1 sits 10 m off an east-west road, so a car at 50 mph (110 m between
fixes) can pass it with no fix inside its 150 ft (45.7 m) radius."""
import json
import math
import time

import pytest

import checkins_auto
from conftest import set_stage
from test_card_stops import preview_poker  # noqa: F401  (also keeps the type list as each test expects)
from test_event_stages import add_team, join
from test_route_management import make_route, row

LAT, LON = 38.9000, -121.0000                 # C1
R = 6371000.0
MPH50 = 50 * 0.44704

POKER = """[ROUTE]
0.00 | Start at the grange hall
4.20 | Right at the old mill | MILL
12.80 | Finish at Bear River park
[STOPS]
C1 | card | 38.9,-121.0 | shown how=auto | Old mill
C2 | card | 38.9,-120.999 | shown how=mark | Covered bridge
C3 | card | 38.9001,-120.99 | how=auto | Water tower
C4 | card | qr | shown | Finish
"""


def east(m):
    """Longitude change for m meters east at LAT."""
    return math.degrees(m / (R * math.cos(math.radians(LAT))))


def north(m):
    return math.degrees(m / R)


def track(start_m, n, speed=MPH50, every_s=5, road_north_m=10, acc=5, t0=None, heading=1):
    """n fixes driving east (heading=1) or west (-1) from start_m meters east of C1, on a road
    road_north_m north of it."""
    t0 = t0 if t0 is not None else int(time.time() * 1000) - 3_600_000
    return [{"t": t0 + i * every_s * 1000, "lat": LAT + north(road_north_m),
             "lon": LON + east(start_m + heading * i * speed * every_s), "acc": acc, "speed": speed} for i in range(n)]


@pytest.fixture()
def run(app, client, make_club):
    """A running poker run with one team; returns (bob, event id, the team's phone)."""
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Foothills Poker Run", POKER, kind="poker")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Poker Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Gravel Travelers", 12)
    phone = join(app, client, "Gravel Travelers")
    set_stage(bob, eid, "active", "running")
    checkins_auto.forget()
    return bob, eid, phone


def send(phone, fixes):
    r = phone.c.post("/team/fixes", data=json.dumps({"fixes": fixes}), content_type="application/json")
    return r.status_code, r.get_json()


def checked(app):
    """The automatic check-ins, by stop key."""
    return {r["stop_key"]: dict(r) for r in rows(app, "SELECT * FROM checkins WHERE source = 'auto'")}


def rows(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)


# ---------------------------------------------------------------- geometry

def test_closest_approach():
    d, t = checkins_auto.closest_approach((LAT + north(30), LON - east(100)), (LAT + north(30), LON + east(100)), LAT, LON)
    assert abs(d - 30) < 0.5 and abs(t - 0.5) < 0.01
    d, t = checkins_auto.closest_approach((LAT, LON + east(200)), (LAT, LON + east(300)), LAT, LON)
    assert abs(d - 200) < 1 and t == 0                       # the near end of a line that doesn't reach


# ---------------------------------------------------------------- tracks

def test_a_pass_at_50_mph_counts_with_no_fix_inside(app, run):
    bob, eid, phone = run
    fixes = track(-280, 20)                                  # -280 m to +1845 m: past C1, then C3
    assert min(abs(f["lon"] - LON) for f in fixes) > east(45.7)         # no fix inside C1's radius
    code, body = send(phone, fixes)
    assert code == 200 and (body["stored"], body["checked_in"]) == (20, 2)
    assert [d["title"] for d in body["dealt"]] == ["Old mill", "Water tower"]            # each pass deals a card
    got = checked(app)
    assert set(got) == {"C1", "C3"}                         # not the I'm here or staffed stops
    c1 = got["C1"]
    assert abs(c1["lon"] - LON) < east(2) and c1["note"] == "came within 10 m" and c1["client_uuid"] == "auto:1:C1"
    passed_at = fixes[0]["t"] + 280 / MPH50 * 1000           # the closest point's own time
    from datetime import datetime
    assert abs(datetime.fromisoformat(c1["client_ts"]).timestamp() * 1000 - passed_at) < 1500
    assert rows(app, "SELECT COUNT(*) n FROM track_fixes")[0]["n"] == 20


def test_the_closest_point_not_the_first_in_reach(app, run):
    bob, eid, phone = run
    send(phone, track(-300, 26, speed=5))           # 25 m apart: the first pair in reach ends 27 m away
    assert checked(app)["C1"]["note"] == "came within 10 m"


def test_a_batch_sent_twice_is_stored_once(app, run):
    bob, eid, phone = run
    fixes = track(-280, 8)
    send(phone, fixes)
    assert send(phone, fixes)[1] == {"ok": True, "stored": 0, "checked_in": 0, "dealt": []}
    assert len(rows(app, "SELECT * FROM checkins")) == 1


def test_a_dead_zone(app, run):
    bob, eid, phone = run
    fixes = track(-300, 2, every_s=70, speed=600 / 70)       # one fix each side, 70 s apart
    assert send(phone, fixes)[1]["checked_in"] == 0
    fixes = track(-300, 2, every_s=55, speed=600 / 55)       # 55 s apart is close enough
    assert send(phone, fixes)[1]["checked_in"] == 1


def test_a_late_batch_is_slotted_in(app, run):
    bob, eid, phone = run
    fixes = track(-500, 12)                                  # passes C1 at about fix 4.5
    assert send(phone, fixes[6:])[1]["checked_in"] == 0      # after the stop arrives first
    assert send(phone, fixes[:6])[1]["checked_in"] == 1      # then the ones before it, from a dead zone
    assert "C1" in checked(app)


def test_a_u_turn_short_of_the_stop_then_passing_twice(app, run):
    bob, eid, phone = run
    t0 = int(time.time() * 1000) - 3_600_000
    toward = [f for f in track(-600, 6, t0=t0) if f["lon"] < LON - east(130)]   # turn round 130 m short
    back = track(-140, 4, heading=-1, t0=toward[-1]["t"] + 5000)
    assert send(phone, toward + back)[1]["checked_in"] == 0
    again = track(-400, 8, t0=back[-1]["t"] + 60000)
    assert send(phone, again)[1]["checked_in"] == 1
    and_again = track(300, 6, heading=-1, t0=again[-1]["t"] + 60000)
    assert send(phone, and_again)[1]["checked_in"] == 0      # once per stop
    assert len(rows(app, "SELECT * FROM checkins WHERE stop_key = 'C1'")) == 1


def test_poor_accuracy_or_too_far_off_the_road(app, run):
    bob, eid, phone = run
    assert send(phone, track(-280, 8, acc=80))[1]["checked_in"] == 0          # GPS worse than the radius
    assert send(phone, track(-280, 8, road_north_m=60, t0=int(time.time() * 1000) - 1_800_000))[1]["checked_in"] == 0


def test_an_impossible_jump_is_ignored(app, run):
    bob, eid, phone = run
    t0 = int(time.time() * 1000) - 3_600_000
    fixes = [{"t": t0, "lat": LAT + north(10), "lon": LON - east(3000), "acc": 5},
             {"t": t0 + 5000, "lat": LAT, "lon": LON, "acc": 5},                  # 3 km in 5 s
             {"t": t0 + 10000, "lat": LAT + north(10), "lon": LON - east(2900), "acc": 5}]
    assert send(phone, fixes)[1]["checked_in"] == 0
    assert [r["flagged"] for r in rows(app, "SELECT flagged FROM track_fixes ORDER BY at_ms")] == [0, 1, 0]


def test_a_bad_first_fix_is_found_out(app, run):
    bob, eid, phone = run
    t0 = int(time.time() * 1000) - 3_600_000
    wild = [{"t": t0 - 5000, "lat": LAT + 0.5, "lon": LON, "acc": 10}]          # 55 km away
    assert send(phone, wild + track(-280, 8, t0=t0))[1]["checked_in"] == 1
    assert rows(app, "SELECT flagged FROM track_fixes ORDER BY at_ms")[0]["flagged"] == 1


def test_only_while_running(app, run, client):
    bob, eid, phone = run
    assert send(phone, "nope")[0] == 400
    assert phone.c.post("/team/fixes", data="x").status_code == 400                 # JSON only
    set_stage(bob, eid, "active", "scoring")
    assert send(phone, track(-280, 8))[0] == 403
    assert client().c.post("/team/fixes", data="{}", content_type="application/json").status_code == 401


def test_the_phone_is_told_and_tracks(app, run, client):
    bob, eid, phone = run
    page = phone.get("/team/").data.decode()
    assert 'id="track-bar"' in page and "track.js" in page and 'data-track-url="/team/fixes"' in page
    assert "you get a card at each card stop, most of them as you pass" in page
    set_stage(bob, eid, "active", "viewing")
    assert "track.js" not in phone.get("/team/").data.decode()
    code = row(app, "SELECT join_code FROM teams")["join_code"]
    assert "this phone sends where it is every few seconds" in client().get(f"/join/{code}").data.decode()


def test_a_pre_run_team_tracks_and_starts_over(app, run):
    bob, eid, phone = run
    set_stage(bob, eid, "open")
    tid = row(app, "SELECT id FROM teams")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "prerun", "team_id": tid, "prerun_set": "1", "prerun": "1"})
    assert row(app, "SELECT prerun FROM teams")["prerun"] == 1
    assert send(phone, track(-280, 8))[1]["checked_in"] == 1
    import stages
    with app.app_context():
        stages.clear_results([tid])
    assert rows(app, "SELECT COUNT(*) n FROM track_fixes")[0]["n"] == 0


def test_positions_are_deleted_after_the_keep_days(app, run):
    bob, eid, phone = run
    send(phone, track(-280, 8))
    import db
    from datetime import datetime, timedelta, timezone
    with app.app_context():
        db.run("UPDATE events SET status = 'closed', updated_at = ?",
               (datetime.now(timezone.utc) - timedelta(days=29)).isoformat())
        assert checkins_auto.purge() == 0
        db.run("UPDATE events SET updated_at = ?", (datetime.now(timezone.utc) - timedelta(days=31)).isoformat())
        assert checkins_auto.purge() == 8
        assert db.one("SELECT COUNT(*) n FROM checkins")["n"] == 1            # the check-in itself stays
