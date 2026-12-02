"""Q&A rallies (qa.py, Phase 2 step 1): question lines, the phone's questions and answers, and when
teams may answer."""
import json
import re
import uuid

import pytest

from conftest import set_stage
from test_route_management import make_route, row

import stops

QA_TEXT = """[ROUTE]
0.00 | Start
0.45 | LEFT onto Bell Rd | CH
NOTE | Regroup
5.10 | Pass the old mill | MILL

[STOPS]
Q1 | question | @CH | pts=2 ans=red; maroon | What color is the barn at the corner?
Q2 | question | @MILL | pts=3 type=number within=1 ans=1887 | What year is on the mill's sign?
Q3 | question | | ans=Blue | What color is the church door? | Red; Blue; Green; White
Q4 | question | | pts=5 type=photo | Selfie with the giant chicken
Q5 | question | | pts=4 | Bonus: what is on the water tower?
"""


def test_question_lines():
    import drive
    _, got, errors = drive.parse_route(QA_TEXT, "hunt")
    assert errors == []
    q = {s.key: s for s in got}
    assert (q["Q1"].qtype, q["Q1"].points, q["Q1"].answers, q["Q1"].near) == ("text", 2, ["red", "maroon"], 2)
    assert (q["Q2"].qtype, q["Q2"].within, q["Q2"].answers, q["Q2"].near) == ("number", 1.0, ["1887"], 3)   # the note isn't numbered
    assert (q["Q3"].qtype, q["Q3"].choices, q["Q3"].points) == ("choice", ["Red", "Blue", "Green", "White"], 1)
    assert (q["Q4"].qtype, q["Q5"].qtype, q["Q5"].answers) == ("photo", "text", [])
    bad = [(1, "Q1 | question | | ans=Pink | Door? | Red; Blue"), (2, "Q2 | question | | within=1 ans=4 | x"),
           (3, "Q3 | question | | type=photo ans=x | Selfie"), (4, "Q4 | question | | type=number ans=abc | Year?"),
           (5, "Q5 | question | | pts=-2 | Bad"), (6, "Q6 | question | | | Door? | Red"),
           (7, "Q7 | question | | type=number | Count? | One; Two"), (8, "Q8 | question | | type=video | x"),
           (9, "Q9 | question | | |")]
    _, errors = stops.parse(bad, ["question"])
    assert len(errors) == 9, errors
    assert "ans=Pink isn't one of the choices" in errors[0] and "within= is only for number questions" in errors[1]


@pytest.fixture()
def qa_event(app, client, make_club):
    """A Q&A rally, active and running, with one team's phone joined."""
    app.config["PREVIEW_TYPES"] = "hunt"
    import kinds
    kinds.set_preview(["hunt"])
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Gold Country Q&A", QA_TEXT, kind="drive")
    import db
    with app.app_context():
        db.run("UPDATE routes SET kind = 'hunt' WHERE id = ?", rid)
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Q&A Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Gravel Travelers", "car_no": "12"})
    phone = client()
    phone.post(f"/join/{row(app, 'SELECT join_code FROM teams')['join_code']}")
    set_stage(bob, eid, "active", "running")
    yield bob, eid, phone
    kinds.set_preview([])


def tokens(phone):
    page = phone.get("/team/").data.decode()
    return re.findall(r'href="/team/q/([0-9a-f]{16})"', page)


def send(phone, token, text, ts=None, uid=None):
    body = {"question": token, "text": text, "client_uuid": uid or str(uuid.uuid4())}
    if ts:
        body["client_ts"] = ts
    return phone.c.post("/team/answer", data=json.dumps(body), content_type="application/json")


def test_the_phone_lists_questions_in_route_order(app, qa_event):
    bob, eid, phone = qa_event
    page = phone.get("/team/").data.decode()
    assert "<h2 class=\"list-head\">Questions</h2>" in page and "0 of 5 answered · 15 points in play" in page
    assert page.index("barn at the corner") < page.index("mill&#39;s sign") < page.index("church door")
    assert "Near instruction 2" in page and "Near instruction 3" in page and "Anywhere on the route" in page
    assert "ans=" not in page and "maroon" not in page and "1887" not in page       # answers never reach the phone
    t = tokens(phone)
    assert len(t) == 5
    q3 = phone.get(f"/team/q/{t[2]}").data.decode()
    assert 'data-choice="Blue"' in q3 and "Question 3 of 5 · 1 point" in q3 and "Pick one." in q3
    q2 = phone.get(f"/team/q/{t[1]}").data.decode()
    assert 'inputmode="decimal"' in q2 and "Next question" in q2
    assert "later version" in phone.get(f"/team/q/{t[3]}").data.decode()            # photo proof comes later
    assert phone.get("/team/q/0123456789abcdef").status_code == 404


def test_answers(app, qa_event):
    bob, eid, phone = qa_event
    t = tokens(phone)
    assert send(phone, t[0], "  Red  ").get_json() == {"ok": True, "answer": "Red"}
    assert send(phone, t[2], "blue").get_json()["answer"] == "Blue"                   # the choice as written
    assert send(phone, t[2], "Purple").status_code == 400
    assert send(phone, t[1], "1,887").get_json()["answer"] == "1887"
    assert send(phone, t[1], "about 1890").get_json()["error"] == "The answer to this question is a number."
    assert send(phone, t[3], "here").status_code == 400                               # photo: not yet
    assert send(phone, "0123456789abcdef", "x").status_code == 400
    # the latest given counts, even when an older one arrives late from the offline queue
    from datetime import datetime, timedelta, timezone
    ago = lambda m: (datetime.now(timezone.utc) - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")
    send(phone, t[4], "an eagle", ts=ago(2))
    send(phone, t[4], "a hawk", ts=ago(9))
    page = phone.get("/team/").data.decode()
    assert "Your answer: <b>an eagle</b>" in page and "4 of 5 answered" in page
    # resending is harmless; a reused id for another question isn't
    uid = str(uuid.uuid4())
    send(phone, t[0], "maroon", uid=uid)
    assert send(phone, t[0], "maroon", uid=uid).status_code == 200
    assert send(phone, t[2], "Red", uid=uid).status_code == 409
    assert row(app, "SELECT COUNT(*) n FROM answers WHERE question_key = 'Q1'")["n"] == 2
    # clearing an answer
    send(phone, t[0], "")
    assert "3 of 5 answered" in phone.get("/team/").data.decode()
    assert phone.c.post("/team/answer", data="text=x").status_code == 400            # JSON only


def test_when_teams_may_answer(app, client, qa_event):
    bob, eid, phone = qa_event
    t = tokens(phone)
    set_stage(bob, eid, "active", "viewing")
    assert send(phone, t[0], "red").status_code == 403
    assert "Answering opens when the event starts" in phone.get(f"/team/q/{t[0]}").data.decode()
    set_stage(bob, eid, "active", "scoring")
    assert send(phone, t[0], "red").status_code == 403
    assert "Answers are closed" in phone.get(f"/team/q/{t[0]}").data.decode()
    set_stage(bob, eid, "open")
    assert "/team/q/" not in phone.get("/team/").data.decode()                       # not before it's active
    assert phone.get(f"/team/q/{t[0]}").status_code == 404
    with app.app_context():
        import db
        db.run("UPDATE teams SET prerun = 1")
    assert send(phone, t[0], "red").status_code == 200                                  # a pre-run team may
    assert phone.c.post("/team/answer", data="{}", content_type="application/json").status_code == 400


def test_questions_stay_hidden_from_entrants(app, client, qa_event):
    bob, eid, phone = qa_event
    page = phone.get("/team/route").data.decode()
    assert "Bell Rd" in page and "maroon" not in page and "What color" not in page
    manifest = phone.get("/team/offline-manifest").get_json()
    assert sum("/team/q/" in p for p in manifest["pages"]) == 5
