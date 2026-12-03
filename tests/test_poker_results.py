"""Poker runs, step 5: results and exact ties (poker_results.py), the board, and dealing by hand."""
import json
import time

from conftest import set_stage
from test_auto_checkins import run, send, track  # noqa: F401  (fixture)
from test_card_stops import preview_poker  # noqa: F401
from test_event_stages import add_team
from test_route_management import row


def q(app, sql, *args):
    import db
    with app.app_context():
        r = db.all(sql, *args)
        db.get().commit()
        return [dict(x) for x in r]


def give(app, eid, tid, key, card):
    """Deal a chosen card (the shoe is random, so tests put cards straight in)."""
    import db
    with app.app_context():
        cid = db.run("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, source, server_ts, client_uuid) "
                     "VALUES (?, ?, ?, 0, 0, 'staff', ?, ?)", eid, tid, key, db.now(), f"t-{tid}-{key}")
        db.run("INSERT INTO awards (event_id, team_id, stop_key, checkin_id, value_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
               eid, tid, key, cid, json.dumps({"card": card}), db.now())


def stack(app, eid, cards):
    """The draw-off deck, in this order."""
    import db
    with app.app_context():
        for i, c in enumerate(cards, 1):
            db.run("INSERT INTO poker_shoe (event_id, deck_key, seq, card) VALUES (?, 'drawoff', ?, ?)", eid, i, c)


def teams(app, bob, eid, *names):
    set_stage(bob, eid, "open")
    for i, n in enumerate(names):
        add_team(bob, eid, n, 20 + i)
    set_stage(bob, eid, "active", "scoring")
    return {t["name"]: t["id"] for t in q(app, "SELECT id, name FROM teams")}


def hands(app, ids, spec):
    for name, cards in spec.items():
        for key, c in zip(("C1", "C2", "C3", "C4"), cards):
            give(app, 1, ids[name], key, c)


def places(bob, eid):
    page = bob.get(f"/events/{eid}/results").data.decode()
    import re
    return re.findall(r"<td><strong>([^<]+)</strong></td><td>(\d*)</td>", page), page


def test_hands_rank_and_ties_share_a_place_until_drawn(app, run):
    bob, eid, phone = run
    ids = teams(app, bob, eid, "Dust Devils", "Map Readers", "Sidewinders")
    hands(app, ids, {"Gravel Travelers": ["QH", "QC", "7S", "4D"], "Sidewinders": ["QD", "QS", "7C", "4H"],
                     "Dust Devils": ["8D", "8S", "8C", "3H"], "Map Readers": ["KS", "2D"]})
    got, page = places(bob, eid)
    assert got == [("1st", "20"), ("2=", "12"), ("2=", "22"), ("4th", "21")]
    assert "1 exact tie to draw off" in page and "Draw round 1" in page and "Three eights" in page
    stack(app, eid, ["9C", "9H", "KS", "4H"])                      # round 1 equal, round 2 Gravel Travelers
    r = bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "draw"}, follow_redirects=True).data.decode()
    assert "Round 1: Car 12 9♣, Car 22 9♥." in r and "Draw round 2" in r
    bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "draw"})
    got, page = places(bob, eid)
    assert got == [("1st", "20"), ("2nd", "12"), ("3rd", "22"), ("4th", "21")]
    assert "Settled by the draw-off" in page and "Draw round" not in page
    assert q(app, "SELECT COUNT(*) n FROM tiebreaks")[0]["n"] == 4


def test_three_tied_only_the_still_tied_draw_again(app, run):
    bob, eid, phone = run
    ids = teams(app, bob, eid, "A", "B")
    hands(app, ids, {"Gravel Travelers": ["5H"], "A": ["5D"], "B": ["5C"]})
    stack(app, eid, ["KS", "9C", "9H", "2S", "JD"])
    bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "draw"})                # K, 9, 9
    page = bob.get(f"/events/{eid}/results").data.decode()
    assert "One card each for 2 teams" in page
    bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "draw"})                # 2, J for the nines
    got, _ = places(bob, eid)
    assert got == [("1st", "12"), ("2nd", "21"), ("3rd", "20")]


def test_share_the_place_or_set_it_by_hand(app, run):
    bob, eid, phone = run
    ids = teams(app, bob, eid, "Dust Devils")
    hands(app, ids, {"Gravel Travelers": ["AH"], "Dust Devils": ["AS"]})
    bob.post(f"/events/{eid}/poker-rules", {"deck": "shared", "decks": "0", "face": "up", "missed": "1", "ties": "share"})
    got, page = places(bob, eid)
    assert got == [("1=", "12"), ("1=", "20")] and "They share the place" in page and "Draw round" not in page
    r = bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "order", f"pos_{ids['Dust Devils']}": "1",
                                                f"pos_{ids['Gravel Travelers']}": "1"}, follow_redirects=True)
    assert "Number the teams 1 to 2, each once." in r.data.decode()
    bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "order", f"pos_{ids['Dust Devils']}": "1",
                                            f"pos_{ids['Gravel Travelers']}": "2"})
    got, page = places(bob, eid)
    assert got == [("1st", "20"), ("2nd", "12")] and "Order set by hand" in page
    bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "unset"})
    assert places(bob, eid)[0] == [("1=", "12"), ("1=", "20")]


def test_closing_warns_and_teams_see_results(app, run, client):
    bob, eid, phone = run
    ids = teams(app, bob, eid, "Dust Devils")
    hands(app, ids, {"Gravel Travelers": ["AH", "AD"], "Dust Devils": ["AS", "AC"]})
    assert "Close the event?" in bob.get(f"/events/{eid}").data.decode()
    assert "1 exact tie hasn" in bob.get(f"/events/{eid}").data.decode()
    stack(app, eid, ["QH", "3C"])
    bob.post(f"/events/{eid}/results/tie", {"tie": "0", "action": "draw"})
    page = phone.get("/team/").data.decode()
    assert "Tie: a draw-off decides your place" in page and "Place now: 1st" in page
    set_stage(bob, eid, "closed")
    page = phone.get("/team/").data.decode()
    assert "1st place" in page and "/team/results" in page
    res = phone.get("/team/results").data.decode()
    assert "1st place · Pair of aces" in res and "draw-off: Q♥" in res
    ev = bob.get(f"/events/{eid}").data.decode()
    assert "Pair of aces" in ev and "Best five" in ev
    csv = bob.get(f"/events/{eid}/results.csv").data.decode()
    assert "Place,Car,Team,Hand" in csv and "1st,12,Gravel Travelers,Pair of aces,AH AD" in csv


def test_the_board(app, run):
    bob, eid, phone = run
    send(phone, track(-280, 8, t0=int(time.time() * 1000) - 60000))           # C1 as the car passed, a minute ago
    data = bob.get(f"/events/{eid}/board.json").get_json()
    t = data["teams"][0]
    assert data["kind"] == "poker" and data["counts"]["reached"] == 1 and data["counts"]["possible"] == 4
    assert len(t["cards"]) == 1 and t["cards"][0]["stop"] == "C1" and t["lat"] is not None and t["last_fix"]
    assert t["stale"] is False and data["shoe"].startswith("shoe: 1 deck, 51 cards left")
    bob.post(f"/events/{eid}/staffed/C4", {"team_id": t["id"]})                # finished, two missed: over 1
    t = bob.get(f"/events/{eid}/board.json").get_json()["teams"][0]
    assert t["finished"] and t["missed_flag"] and t["missed"] == 2
    assert {v["key"]: v["what"] for v in t["evidence"]} == {"C2": "track passed 33 ft away", "C3": "track passed 1,191 ft away"}
    assert t["deal_url"].endswith(f"/poker/team/{t['id']}")
    import db
    with app.app_context():                                                     # an hour later, still running
        db.run("UPDATE track_fixes SET at_ms = at_ms - 3600000")
        db.run("DELETE FROM awards WHERE stop_key = 'C4'")
    t = bob.get(f"/events/{eid}/board.json").get_json()["teams"][0]
    assert t["stale"] and t["idle_min"] >= 60


def test_dealing_missed_cards_by_hand(app, run):
    bob, eid, phone = run
    send(phone, track(-280, 8, t0=int(time.time() * 1000) - 60000))
    tid = row(app, "SELECT id FROM teams")["id"]
    bob.post(f"/events/{eid}/staffed/C4", {"team_id": tid})
    page = bob.get(f"/events/{eid}/poker/team/{tid}").data.decode()
    assert "Finished with 2 stops missed" in page and "Track passed 33 ft away" in page and "Track passed 1,191 ft away" in page
    r = bob.post(f"/events/{eid}/poker/team/{tid}", {"stop": ["C2", "C3"]}, follow_redirects=True).data.decode()
    assert "Give a reason" in r
    r = bob.post(f"/events/{eid}/poker/team/{tid}", {"stop": ["C3"], "reason": "phone died"}, follow_redirects=True).data.decode()
    assert "Dealt Car 12 1 card." in r and "by hand: phone died" in r
    assert {a["stop_key"] for a in q(app, "SELECT stop_key FROM awards")} == {"C1", "C3", "C4"}
    assert phone.get(f"/events/{eid}/poker/team/{tid}").status_code in (302, 403, 404)    # organizers only


def test_no_fixes_nearby(app, run):
    bob, eid, phone = run
    import checkins_auto
    with app.app_context():
        assert checkins_auto.evidence(row(app, "SELECT id FROM teams")["id"], 38.9, -121.0) is None
