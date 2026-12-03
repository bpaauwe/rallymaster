"""Poker runs, step 4: hands, the shoe, dealing from every way of checking in, finishing, pre-run
test shoes, face-down events and the poker rules (poker_hands.py, poker_deal.py, poker.py, run.py)."""
import json
import re
import uuid

import pytest

import poker_hands as hands
from conftest import set_stage
from test_auto_checkins import LAT, LON, east, north, run, send, track  # noqa: F401  (fixture)
from test_card_stops import preview_poker  # noqa: F401
from test_event_stages import add_team, join
from test_route_management import row


def rows(app, sql, *args):
    import db
    with app.app_context():
        return [dict(r) for r in db.all(sql, *args)]


def awards(app):
    return {(r["team_id"], r["stop_key"]): json.loads(r["value_json"])["card"] for r in rows(app, "SELECT * FROM awards")}


def staff_deal(bob, eid, team_id, key="C4"):
    return bob.post(f"/events/{eid}/staffed/{key}", {"team_id": team_id}, follow_redirects=True)


def stop_token(phone):
    return re.findall(r'/team/stop/([0-9a-f]{16})"', phone.get("/team/").data.decode())[0]


def im_here(phone, lat, lon, acc=5, uid=None, token=None):
    body = {"spot": token or stop_token(phone), "lat": lat, "lon": lon, "accuracy_m": acc,
            "client_uuid": uid or str(uuid.uuid4())}
    r = phone.c.post("/team/mark", data=json.dumps(body), content_type="application/json")
    return r.status_code, r.get_json()


def rules(bob, eid, **values):
    data = {"deck": "shared", "decks": "0", "face": "up", "missed": "1", "ties": "drawoff"}
    data.update(values)
    return bob.post(f"/events/{eid}/poker-rules", data, follow_redirects=True)


# ---------------------------------------------------------------- hands

@pytest.mark.parametrize("cards,name", [
    (["QH", "7S", "QC"], "Pair of queens"),
    (["8D", "8S", "3C", "3H"], "Two pair, eights and threes"),
    (["KS", "5S"], "King high"),
    (["AH", "AD", "AC", "9S", "9D"], "Full house, aces over nines"),
    (["AS", "2D", "3C", "4H", "5S", "KD"], "Straight, five high"),               # ace low, best five of six
    (["10H", "JH", "QH", "KH", "AH"], "Royal flush"),
    (["7C", "7C", "7H", "7D", "7S"], "Five sevens"),                             # two decks
    (["2H", "5H", "9H", "JH", "KH"], "Flush, king high"),
    (["6S", "6H", "6D", "6C"], "Four sixes"),
    ([], "No cards yet"),
])
def test_hand_names(cards, name):
    assert hands.describe(cards) == name


def test_hand_order():
    def s(*c):
        return hands.best(list(c))[0]
    assert s("7C", "7C", "7H", "7D", "7S") > s("9H", "10H", "JH", "QH", "KH")      # five of a kind tops a straight flush
    assert s("QH", "QC", "KS", "4D", "2D") > s("QD", "QS", "JS", "4H", "2H")     # kickers
    assert s("QH", "QC", "7S", "4D", "2D") == s("QD", "QS", "7C", "4H", "2H")    # suits never break a tie
    assert s("QH", "QC") < s("QD", "QS", "7C")                                   # more cards, more kickers
    assert s("2C", "2D") > s("AS", "KS", "QD", "JD", "9C")                       # a pair beats a high card
    assert hands.card_name("10D") == "ten of diamonds" and hands.short("QC") == "Q♣"
    with pytest.raises(ValueError):
        hands.parse("1X")


# ---------------------------------------------------------------- the shoe

def test_a_shared_shoe_deals_each_card_once(app, run, client):
    bob, eid, phone = run
    set_stage(bob, eid, "open")
    for i in range(13):                                    # 14 teams x 4 card stops = 56: more than a deck
        add_team(bob, eid, f"Team {i}", 20 + i)
    set_stage(bob, eid, "active", "running")
    teams = rows(app, "SELECT id FROM teams ORDER BY id")
    for t in teams:
        for key in ("C1", "C2", "C3", "C4"):
            if key == "C4":
                staff_deal(bob, eid, t["id"])
            else:
                with app.test_request_context():
                    import poker_deal
                    from flask import g
                    import db
                    e = db.one("SELECT * FROM events WHERE id = ?", eid)
                    team = db.one("SELECT * FROM teams WHERE id = ?", t["id"])
                    poker_deal.deal(e, team, key, "staff", finish=False)
                    g.pop("db").close()
    shoe = rows(app, "SELECT * FROM poker_shoe WHERE deck_key = 'main'")
    assert len(shoe) == 104                              # 14 teams x 4 stops: 2 decks
    dealt = [r for r in shoe if r["dealt_at"]]
    assert len(dealt) == 56 and len({r["id"] for r in dealt}) == 56
    assert len(awards(app)) == 56


def test_the_shoe_starts_with_enough_decks(app, run):
    bob, eid, phone = run
    rules(bob, eid, decks="3")
    staff_deal(bob, eid, row(app, "SELECT id FROM teams")["id"])
    assert len(rows(app, "SELECT id FROM poker_shoe")) == 156
    assert "cards have been dealt, so this is set" in bob.get(f"/events/{eid}").data.decode()
    rules(bob, eid, deck="fresh", decks="1", face="down")
    assert '"deck": "shared"' in row(app, "SELECT settings_json FROM events")["settings_json"]       # the deck stays
    assert '"face": "down"' in row(app, "SELECT settings_json FROM events")["settings_json"]


def test_a_fresh_deck_per_team(app, run, client):
    bob, eid, phone = run
    rules(bob, eid, deck="fresh")
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Dust Devils", 5)
    set_stage(bob, eid, "active", "running")
    for t in rows(app, "SELECT id FROM teams"):
        staff_deal(bob, eid, t["id"])
    keys = {r["deck_key"]: r["n"] for r in rows(app, "SELECT deck_key, COUNT(*) n FROM poker_shoe GROUP BY deck_key")}
    assert keys == {f"team:{t['id']}": 52 for t in rows(app, "SELECT id FROM teams")}


# ---------------------------------------------------------------- ways of checking in

def test_once_per_stop_and_the_team_sees_it(app, run):
    bob, eid, phone = run
    tid = row(app, "SELECT id FROM teams")["id"]
    assert "Dealt Car 12 a card." in staff_deal(bob, eid, tid).data.decode()
    assert "Car 12 already has its card from here." in staff_deal(bob, eid, tid).data.decode()
    card = awards(app)[(tid, "C4")]
    hand = phone.get("/team/hand").get_json()
    assert hand["n"] == 1 and hand["cards"][0]["card"] == card and hand["cards"][0]["title"] == "Finish"
    assert hand["hand"] == hands.describe([card])
    page = phone.get("/team/").data.decode()
    assert hand["hand"] in page and f'aria-label="{hands.card_name(card)}"' in page


def test_im_here_must_be_close(app, run):
    bob, eid, phone = run
    c2 = (LAT, LON + 0.001)
    token = stop_token(phone)
    code, body = im_here(phone, c2[0] + north(120), c2[1], token=token)
    assert code == 422 and "Not close enough to Covered bridge: about 394 ft away" in body["error"]
    uid = str(uuid.uuid4())
    code, body = im_here(phone, c2[0] + north(20), c2[1], uid=uid, token=token)
    assert code == 200 and body["dealt"][0]["title"] == "Covered bridge"
    again = im_here(phone, c2[0] + north(20), c2[1], uid=uid, token=token)[1]   # sent twice from the queue
    assert again["dealt"][0]["card"] == body["dealt"][0]["card"] and len(awards(app)) == 1
    stop_page = phone.get("/team/stop/" + token)
    assert "Your card from here" in stop_page.data.decode()


def test_driving_past_deals(app, run):
    bob, eid, phone = run
    body = send(phone, track(-280, 20))[1]
    assert [d["title"] for d in body["dealt"]] == ["Old mill", "Water tower"]
    page = phone.get("/team/").data.decode()
    assert "Water tower" in page and "Hidden stop" in page                  # a hidden stop shows once dealt


def test_the_stop_qr_code(app, run, client):
    bob, eid, phone = run
    page = bob.get(f"/events/{eid}/stop-codes").data.decode()
    assert "Finish" in page and "<svg" in page and "Old mill" not in page          # staffed stops only
    assert "Old mill" in bob.get(f"/events/{eid}/stop-codes?all=1").data.decode()
    import run as run_mod
    with app.test_request_context():
        url = "/team/qr/" + run_mod.qr_token(eid, "C4")
    assert "Get my card" in phone.get(url).data.decode()
    assert phone.post(url, {}).status_code == 302
    assert len(awards(app)) == 1 and rows(app, "SELECT source FROM checkins")[0]["source"] == "qr"
    assert "already have your card" in phone.get(url).data.decode()
    assert phone.get("/team/qr/0000000000000000000a").status_code == 404
    assert client().get(url).status_code == 302                             # not joined: off to join
    with app.test_request_context():
        url3 = "/team/qr/" + run_mod.qr_token(eid, "C1")
    set_stage(bob, eid, "active", "scoring")
    phone.post(url3, {})
    assert len(awards(app)) == 1                                            # nothing dealt once it stops running


def test_helpers_and_the_staffed_page(app, run, client):
    bob, eid, phone = run
    assert bob.get(f"/events/{eid}/staffed").headers["Location"].endswith("/staffed/C4")   # one stop: straight there
    page = bob.get(f"/events/{eid}/staffed/C4").data
    assert b"Car 12" in page and b"Deal" in page
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert b"Deal" in sue.get(f"/events/{eid}/staffed/C4").data
    assert "Dealt Car 12 a card." in staff_deal(sue, eid, row(app, "SELECT id FROM teams")["id"]).data.decode()
    assert rows(app, "SELECT recorded_by FROM checkins")[0]["recorded_by"] is not None
    set_stage(bob, eid, "active", "scoring")
    set_stage(bob, eid, "open")
    add_team(bob, eid, "Dust Devils", 5)
    set_stage(bob, eid, "active", "scoring")
    late = row(app, "SELECT id FROM teams WHERE name = 'Dust Devils'")["id"]
    assert "Cards are dealt only while the event is running" in staff_deal(bob, eid, late).data.decode()
    assert client().signup("Ann", "ann@example.com").get(f"/events/{eid}/staffed").status_code in (403, 404)


# ---------------------------------------------------------------- finishing

def test_one_missed_stop_is_filled_in_at_the_finish(app, run):
    bob, eid, phone = run
    tid = row(app, "SELECT id FROM teams")["id"]
    send(phone, track(-280, 20))                                            # C1 and C3; C2 missed
    staff_deal(bob, eid, tid)                                               # the finish
    got = {r["stop_key"]: r["source"] for r in rows(app, "SELECT stop_key, source FROM checkins")}
    assert got == {"C1": "auto", "C3": "auto", "C4": "staff", "C2": "finish"}
    assert "at the finish (missed)" in phone.get("/team/").data.decode()


def test_more_missed_stops_wait_for_the_organizer(app, run):
    bob, eid, phone = run
    tid = row(app, "SELECT id FROM teams")["id"]
    staff_deal(bob, eid, tid)                                               # finished, missing all three
    assert set(awards(app)) == {(tid, "C4")}
    page = phone.get("/team/").data.decode()
    assert "You finished with 3 stops missed: the organizers decide" in page and "I'm here</a>" not in page
    rules(bob, eid, missed="0")
    assert rows(app, "SELECT settings_json FROM events")[0]["settings_json"].count('"missed": 0') == 1


def test_a_bigger_allowance(app, run):
    bob, eid, phone = run
    rules(bob, eid, missed="3")
    staff_deal(bob, eid, row(app, "SELECT id FROM teams")["id"])
    assert len(awards(app)) == 4


# ---------------------------------------------------------------- pre-run and face down

def test_pre_run_teams_use_a_test_shoe(app, run):
    bob, eid, phone = run
    set_stage(bob, eid, "open")
    tid = row(app, "SELECT id FROM teams")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "prerun", "team_id": tid, "prerun_set": "1", "prerun": "1"})
    staff_deal(bob, eid, tid)
    assert {r["deck_key"] for r in rows(app, "SELECT deck_key FROM poker_shoe")} == {"test"}
    import stages
    with app.app_context():
        stages.clear_results([tid])
    assert rows(app, "SELECT COUNT(*) n FROM poker_shoe")[0]["n"] == 0 and awards(app) == {}


def test_face_down_until_the_results(app, run):
    bob, eid, phone = run
    rules(bob, eid, face="down")
    staff_deal(bob, eid, row(app, "SELECT id FROM teams")["id"])
    hand = phone.get("/team/hand").get_json()
    assert hand["cards"][0]["card"] == "back" and hand["hand"] is None and hand["face"] is False
    page = phone.get("/team/").data.decode()
    assert "1 card so far" in page and "A card, face down" in page
    set_stage(bob, eid, "closed")
    hand = phone.get("/team/hand").get_json()
    assert hand["face"] is True and hand["cards"][0]["card"] != "back" and hand["hand"]


def test_the_team_page_lists_the_stops(app, run):
    bob, eid, phone = run
    page = phone.get("/team/").data.decode()
    assert "Old mill" in page and "Covered bridge" in page and "Finish" in page
    assert "Water tower" not in page and "There may be more hidden stops" in page
    assert "I'm here</a>" in page and "Staffed: a helper there deals your card" in page
    assert "poker-hand.js" in page
