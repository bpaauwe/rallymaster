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
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Gold Country Q&A", QA_TEXT, kind="hunt")
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Q&A Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": "Gravel Travelers", "car_no": "12"})
    phone = client()
    phone.post(f"/join/{row(app, 'SELECT join_code FROM teams')['join_code']}")
    set_stage(bob, eid, "active", "running")
    return bob, eid, phone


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
    assert "Near instruction 2" in page and "Near instruction 3" in page and "Anywhere on the course" in page
    assert "ans=" not in page and "maroon" not in page and "1887" not in page       # answers never reach the phone
    t = tokens(phone)
    assert len(t) == 5
    q3 = phone.get(f"/team/q/{t[2]}").data.decode()
    assert 'data-choice="Blue"' in q3 and "Question 3 of 5 · 1 point" in q3 and "Pick one." in q3
    q2 = phone.get(f"/team/q/{t[1]}").data.decode()
    assert 'inputmode="decimal"' in q2 and "Next question" in q2
    q4 = phone.get(f"/team/q/{t[3]}").data.decode()
    assert "Take photo" in q4 and 'capture="environment"' in q4 and "No photo yet" in q4
    assert "Only your team and the event's organizers can see this photo. It's deleted 30 days after the event." in q4
    assert phone.get("/team/q/0123456789abcdef").status_code == 404


def test_answers(app, qa_event):
    bob, eid, phone = qa_event
    t = tokens(phone)
    assert send(phone, t[0], "  Red  ").get_json() == {"ok": True, "answer": "Red"}
    assert send(phone, t[2], "blue").get_json()["answer"] == "Blue"                   # the choice as written
    assert send(phone, t[2], "Purple").status_code == 400
    assert send(phone, t[1], "1,887").get_json()["answer"] == "1887"
    assert send(phone, t[1], "about 1890").get_json()["error"] == "The answer to this question is a number."
    assert send(phone, t[3], "here").get_json()["error"] == "Send a photo for this question."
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


# ---------------------------------------------------------------- step 2: scoring, grading, results

def add_team(app, client, bob, eid, name, car):
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "add", "name": name, "car_no": car})
    phone = client()
    phone.post(f"/join/{row(app, 'SELECT join_code FROM teams WHERE name = ?', name)['join_code']}")
    set_stage(bob, eid, "active", "running")
    return phone


@pytest.fixture()
def answered(app, client, qa_event):
    """Three teams' answers: Gravel Travelers (12), Rally Rookies (21), Dust Devils (5)."""
    bob, eid, gt = qa_event
    rr = add_team(app, client, bob, eid, "Rally Rookies", "21")
    dd = add_team(app, client, bob, eid, "Dust Devils", "5")
    t = tokens(gt)
    for phone, answers in ((gt, ["Maroon!", "1888", "Blue", None, "an Eagle"]),
                           (rr, ["crimson", "1885", "Red", None, "An eagle."]),
                           (dd, ["red", "1887", "Blue", None, ""])):
        for tok, a in zip(t, answers):
            if a is not None:
                assert send(phone, tok, a).status_code == 200
    return bob, eid, gt, rr, dd


def test_automatic_scoring(app, answered):
    bob, eid, gt, rr, dd = answered
    import qa_views
    with app.test_request_context():
        e = row(app, "SELECT * FROM events WHERE id = ?", eid)
        _, _, d = qa_views.scored(e)
    cell = lambda name, q: d["cells"][row(app, "SELECT id FROM teams WHERE name = ?", name)["id"]][q]
    assert cell("Gravel Travelers", "Q1")["verdict"] == "right"            # "Maroon!" matches maroon
    assert cell("Rally Rookies", "Q1")["verdict"] == "pending"             # crimson: an organizer decides
    assert cell("Gravel Travelers", "Q2")["verdict"] == "right"            # 1888 is within 1 of 1887
    assert cell("Rally Rookies", "Q2")["verdict"] == "wrong"               # 1885 isn't
    assert cell("Rally Rookies", "Q3")["verdict"] == "wrong" and cell("Dust Devils", "Q3")["points"] == 1
    assert cell("Dust Devils", "Q5")["verdict"] == "none" and cell("Gravel Travelers", "Q5")["verdict"] == "pending"
    assert d["pending"] == 3 and d["points"] == 15
    totals = {r["team"]["name"]: (r["rank"], r["total"]) for r in d["ranked"]}
    assert totals == {"Gravel Travelers": (1, 6), "Dust Devils": (1, 6), "Rally Rookies": (3, 0)}   # a tie shares a place


def test_grading(app, client, answered):
    bob, eid, gt, rr, dd = answered
    page = bob.get(f"/events/{eid}/grading").data.decode()          # opens on the first question with work
    assert "Q1 · What color is the barn at the corner?" in page and "crimson" in page and "To grade" in page
    assert "Accepted: red; maroon." in page
    q5 = bob.get(f"/events/{eid}/grading?q=Q5").data.decode()
    assert re.search(r'<span class="a">an Eagle</span>\s*<span class="teams">2 teams: 12, 21', q5)   # grouped
    assert "(no answer)" in q5
    bob.post(f"/events/{eid}/grading/rule", {"q": "Q5", "key": "an eagle", "verdict": "right"})
    bob.post(f"/events/{eid}/grading/rule", {"q": "Q1", "key": "crimson", "verdict": "right"})
    bob.post(f"/events/{eid}/grading/rule", {"q": "Q2", "key": "1885", "verdict": "right"})      # overturn automatic
    res = bob.get(f"/events/{eid}/results").data.decode()
    assert "still to be graded" not in res
    assert re.search(r"Rally Rookies.*?<strong>9</strong>", res, re.S)                 # 2 + 3 + 4
    assert re.search(r"Gravel Travelers.*?<strong>10</strong>", res, re.S)             # 2 + 3 + 1 + 4
    assert "red; maroon; crimson" in res and "1887 (±1); 1885 (±1)" in res
    # undo puts it back to automatic
    bob.post(f"/events/{eid}/grading/rule", {"q": "Q2", "key": "1885", "verdict": "auto"})
    assert re.search(r"Rally Rookies.*?<strong>6</strong>", bob.get(f"/events/{eid}/results").data.decode(), re.S)
    # rulings carry to a team that gives the same answer later
    t = tokens(dd)
    send(dd, t[0], "Crimson.")
    with app.test_request_context():
        import qa_views
        _, _, d = qa_views.scored(row(app, "SELECT * FROM events WHERE id = ?", eid))
    assert d["cells"][row(app, "SELECT id FROM teams WHERE name = 'Dust Devils'")["id"]]["Q1"]["verdict"] == "right"
    # bad requests
    assert bob.post(f"/events/{eid}/grading/rule", {"q": "Q9", "key": "x", "verdict": "right"}).status_code == 400
    assert bob.post(f"/events/{eid}/grading/rule", {"q": "Q1", "key": "x", "verdict": "maybe"}).status_code == 400


def test_who_grades_and_sees_results(app, client, answered):
    bob, eid, gt, rr, dd = answered
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert sue.get(f"/events/{eid}/results").status_code == 200
    assert "Grading" not in sue.get(f"/events/{eid}/results").data.decode().split("</nav>", 2)[-1].split("<h2")[0]
    assert sue.get(f"/events/{eid}/grading").status_code == 403
    assert sue.post(f"/events/{eid}/grading/rule", {"q": "Q1", "key": "crimson", "verdict": "right"}).status_code == 403
    csv = bob.get(f"/events/{eid}/results.csv").data.decode()
    assert csv.splitlines()[0].endswith("Rank,Car,Team,Points,Right,To grade,Q1,Q2,Q3,Q4,Q5") and "?" in csv
    # the event page links to both
    page = bob.get(f"/events/{eid}").data.decode()
    assert "<b>Grading</b><span>3 answers to grade" in page and "<b>Results</b>" in page
    assert "3 answers are still to be graded." in page                                 # before closing
    # teams see nothing until the event is closed; then results, with the accepted answers
    assert gt.get("/team/results").status_code == 302 and "See results" not in gt.get("/team/").data.decode()
    set_stage(bob, eid, "closed")
    assert bob.post(f"/events/{eid}/grading/rule", {"q": "Q1", "key": "crimson", "verdict": "right"}).status_code == 403
    assert "grading is read-only" in bob.get(f"/events/{eid}/grading").data.decode()
    mine = gt.get("/team/results").data.decode()
    assert "Place 1 (tie) · 6 points" in mine and "not graded" in mine and "accepted: photo" not in mine
    assert "See results" in gt.get("/team/").data.decode()
    closed = bob.get(f"/events/{eid}").data.decode()
    assert "Final · teams can see them" in closed and "6 points" in closed


def test_the_board_shows_answers(app, answered):
    bob, eid, gt, rr, dd = answered
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert d["map"] is False and d["kind"] == "hunt" and d["can_check_in"] is False
    assert d["counts"]["pending"] == 3 and d["counts"]["possible"] == 15 and d["counts"]["reached"] == 11
    a = next(f for f in d["feed"] if f["type"] == "answer")
    assert a["grade_url"].endswith(f"/grading/{a['stop']}/panel")
    page = bob.get(f"/events/{eid}/board").data.decode()
    assert 'id="map"' not in page and 'id="feed-title">Teams' in page
    assert 'class="live-tabs"' in page and '>Grading <span class="badge warn" data-pending-count>3</span></a>' in page
    gt_row = next(t for t in d["teams"] if t["name"] == "Gravel Travelers")
    assert (gt_row["reached"], gt_row["pending"], gt_row["points"]) == (4, 1, 6)
    assert [a["key"] for a in gt_row["answers"]] == ["Q1", "Q2", "Q3", "Q5"] and gt_row["answers"][3]["verdict"] == "pending"
    # the tabs are on results and grading too
    for url in (f"/events/{eid}/results", f"/events/{eid}/grading"):
        assert f'href="/events/{eid}/board"' in bob.get(url).data.decode()


def test_grading_from_the_board(app, client, answered):
    bob, eid, gt, rr, dd = answered
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert [(q["key"], q["pending"]) for q in d["to_grade"]] == [("Q1", 1), ("Q5", 2)]
    waiting = [f for f in d["feed"] if f["type"] == "answer" and f["verdict"] == "pending"]
    assert len(waiting) == 3 and all(f["grade_url"].endswith("/panel") for f in waiting)
    panel = bob.get(f"/events/{eid}/grading/Q5/panel").data.decode()
    assert "<html" not in panel and "data-rule-form" in panel and "an Eagle" in panel
    r = bob.c.post(f"/events/{eid}/grading/rule", data={"csrf_token": bob.token(), "q": "Q5", "key": "an eagle", "verdict": "right"},
                   headers={"Accept": "application/json"})
    assert r.get_json() == {"ok": True}
    d = bob.get(f"/events/{eid}/board.json").get_json()
    assert [q["key"] for q in d["to_grade"]] == ["Q1"]
    assert {f["verdict"] for f in d["feed"] if f["type"] == "answer" and f["stop"] == "Q5" and f["text"] != "cleared the answer"} == {"right"}
    # an answer replaced by a later one says so
    send(gt, tokens(gt)[0], "red")
    q1 = [f for f in bob.get(f"/events/{eid}/board.json").get_json()["feed"] if f["team"] == "Car 12 · Gravel Travelers" and f["stop"] == "Q1"]
    assert [f["verdict"] for f in q1] == ["right", "replaced"]
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert sue.get(f"/events/{eid}/grading/Q5/panel").status_code == 403
    assert sue.get(f"/events/{eid}/board.json").get_json()["to_grade"][0]["url"] == ""
    assert bob.get(f"/events/{eid}/grading/Q9/panel").status_code == 404


def test_clearing_a_pre_run_teams_answers(app, client, qa_event):
    bob, eid, gt = qa_event
    rr = add_team(app, client, bob, eid, "Rally Rookies", "21")
    set_stage(bob, eid, "open")
    import db
    with app.app_context():
        db.run("UPDATE teams SET prerun = 1")
    for phone in (gt, rr):
        for tok, a in zip(tokens(phone), ["red", "1887", "Blue"]):
            assert send(phone, tok, a).status_code == 200
    gid = row(app, "SELECT id FROM teams WHERE name = 'Gravel Travelers'")["id"]
    first = tokens(gt)[0]
    page = bob.get(f"/events/{eid}").data.decode()
    assert f'data-open-dialog="team-edit-{gid}"' in page and f'<dialog class="popup" id="team-edit-{gid}"' in page
    dialog = page[page.index(f'id="team-edit-{gid}"'):]
    dialog = dialog[:dialog.index("</dialog>")]
    assert "3 answers saved from this team's testing" in dialog and 'value="clear_tests"' in dialog
    assert "Clear all test results (6)" in page
    r = bob.post(f"/events/{eid}/teams", {"action": "clear_tests", "team_id": gid}, follow_redirects=True)
    assert "Cleared Gravel Travelers&#39;s test results (3)" in r.data.decode()
    assert row(app, "SELECT COUNT(*) n FROM answers WHERE team_id = ?", gid)["n"] == 0
    assert row(app, "SELECT COUNT(*) n FROM answers")["n"] == 3
    assert "0 of 5 answered" in gt.get("/team/").data.decode()                 # ready for another run
    bob.post(f"/events/{eid}/teams", {"action": "clear_all_tests"})
    assert row(app, "SELECT COUNT(*) n FROM answers")["n"] == 0
    # only pre-run teams, and only while the event is open
    with app.app_context():
        db.run("UPDATE teams SET prerun = 0 WHERE id = ?", gid)
    set_stage(bob, eid, "active", "running")
    send(gt, first, "red")
    set_stage(bob, eid, "open")
    bob.post(f"/events/{eid}/teams", {"action": "clear_tests", "team_id": gid})
    assert row(app, "SELECT COUNT(*) n FROM answers")["n"] == 1
    set_stage(bob, eid, "active", "running")
    assert bob.post(f"/events/{eid}/teams", {"action": "clear_all_tests"}).status_code == 403
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    set_stage(bob, eid, "open")
    assert sue.post(f"/events/{eid}/teams", {"action": "clear_all_tests"}).status_code == 403


# ---------------------------------------------------------------- photo proof (step 3)

JPEG = b"\xff\xd8\xff\xe0" + b"proof photo bytes"


def send_photo(phone, token, data=JPEG, uid=None):
    import base64
    body = {"question": token, "client_uuid": uid or str(uuid.uuid4()),
            "photo": "data:image/jpeg;base64," + base64.b64encode(data).decode()}
    return phone.c.post("/team/answer", data=json.dumps(body), content_type="application/json")


def test_photo_proof(app, client, answered):
    import os
    bob, eid, gt, rr, dd = answered
    t = tokens(gt)
    r = send_photo(gt, t[3]).get_json()
    assert r["ok"] and r["photo_url"].startswith("/proof/")
    name = r["photo_url"].rsplit("/", 1)[1]
    assert os.path.exists(os.path.join(app.config["PROOF_DIR"], name))
    assert "Your answer: <b>a photo</b>" in gt.get("/team/").data.decode()
    q4 = gt.get(f"/team/q/{t[3]}").data.decode()
    assert f'src="{r["photo_url"]}"' in q4 and "Retake photo" in q4 and "Photo sent" in q4
    # only the team that sent it and the event's organizers see it
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert gt.get(r["photo_url"]).status_code == 200 and gt.get(r["photo_url"]).data == JPEG
    assert bob.get(r["photo_url"]).status_code == 200
    assert rr.get(r["photo_url"]).status_code == 404 and sue.get(r["photo_url"]).status_code == 404
    assert client().get(r["photo_url"]).status_code == 404 and client().get("/proof/../x.jpg").status_code == 404
    # what isn't a photo is refused
    bad = lambda photo: gt.c.post("/team/answer", data=json.dumps(
        {"question": t[3], "client_uuid": str(uuid.uuid4()), "photo": photo}), content_type="application/json")
    assert bad("not a data url").status_code == 400
    assert send_photo(gt, t[3], b"GIF89a....").get_json()["error"] == "That isn't a JPEG, PNG or WebP photo."
    # graded one team at a time, in the queue and the board's pop-up
    page = bob.get(f"/events/{eid}/grading?q=Q4").data.decode()
    assert f'<img src="{r["photo_url"]}"' in page and 'value="photo:' + name + '"' in page and "To grade" in page
    assert f'<img src="{r["photo_url"]}"' in bob.get(f"/events/{eid}/grading/Q4/panel").data.decode()
    board = bob.get(f"/events/{eid}/board.json").data.decode()
    assert "sent a photo" in board and name not in board                  # helpers see the board: no photo
    bob.post(f"/events/{eid}/grading/rule", {"q": "Q4", "key": "photo:" + name, "verdict": "right"})
    with app.test_request_context():
        import qa_views
        _, _, d = qa_views.scored(row(app, "SELECT * FROM events WHERE id = ?", eid))
    gid = row(app, "SELECT id FROM teams WHERE name = 'Gravel Travelers'")["id"]
    assert d["cells"][gid]["Q4"]["points"] == 5
    # results: organizers can open it, helpers can't
    assert r["photo_url"] in bob.get(f"/events/{eid}/results").data.decode()
    assert name not in sue.get(f"/events/{eid}/results").data.decode()
    # a new photo needs grading again
    send_photo(gt, t[3], JPEG + b"retake")
    with app.test_request_context():
        _, _, d = qa_views.scored(row(app, "SELECT * FROM events WHERE id = ?", eid))
    assert d["cells"][gid]["Q4"]["verdict"] == "pending"


def test_proof_photos_are_deleted(app, client, answered):
    import os
    from datetime import datetime, timedelta, timezone
    import qa
    bob, eid, gt, rr, dd = answered
    t = tokens(gt)
    name = send_photo(gt, t[3]).get_json()["photo_url"].rsplit("/", 1)[1]
    rname = send_photo(rr, t[3], JPEG + b"rookies").get_json()["photo_url"].rsplit("/", 1)[1]
    path = lambda n: os.path.join(app.config["PROOF_DIR"], n)
    bob.post(f"/events/{eid}/grading/rule", {"q": "Q4", "key": "photo:" + name, "verdict": "right"})
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'name="proof_keep_days"' in page and 'value="30"' in page
    bob.post(f"/events/{eid}/live", {"self_signup": "off", "proof_keep_days": "7"})
    assert 'value="7"' in bob.get(f"/events/{eid}").data.decode()
    assert "deleted 7 days after" in gt.get(f"/team/q/{t[3]}").data.decode()
    with app.app_context():
        assert qa.purge_proofs(now=datetime.now(timezone.utc) + timedelta(days=30)) == 0     # still running
    set_stage(bob, eid, "closed")
    with app.app_context():
        assert qa.purge_proofs(now=datetime.now(timezone.utc) + timedelta(days=6)) == 0
        assert qa.purge_proofs(now=datetime.now(timezone.utc) + timedelta(days=8)) == 2
    assert not os.path.exists(path(name)) and not os.path.exists(path(rname))
    assert gt.get(f"/proof/{name}").status_code == 404
    grading = bob.get(f"/events/{eid}/grading?q=Q4").data.decode()
    assert "a photo (deleted)" in grading and "The photos were deleted after the event" in grading
    mine = gt.get("/team/results").data.decode()
    assert "your photo" not in mine and "a photo" in mine and "11 points" in mine        # the verdict stays


def test_photos_nobody_uses_are_swept(app, client, qa_event):
    import os
    import qa
    bob, eid, gt = qa_event
    db_ = __import__("db")
    with app.app_context():
        db_.run("UPDATE teams SET prerun = 1")
    set_stage(bob, eid, "open")
    t = tokens(gt)
    name = send_photo(gt, t[3]).get_json()["photo_url"].rsplit("/", 1)[1]
    gid = row(app, "SELECT id FROM teams")["id"]
    bob.post(f"/events/{eid}/teams", {"action": "clear_tests", "team_id": gid})
    assert row(app, "SELECT COUNT(*) n FROM answers")["n"] == 0
    with app.app_context():
        assert qa.purge_proofs() == 0                          # a day's grace first
        assert qa.purge_proofs(orphan_age_s=0) == 1
    assert not os.path.exists(os.path.join(app.config["PROOF_DIR"], name))


def test_qa_wording_and_route_change(app, client, qa_event):
    import db
    bob, eid, gt = qa_event
    r = bob.post(f"/events/{eid}/phase", {"phase": "running"}, follow_redirects=True).data.decode()
    assert "Running: Teams are answering." in r
    assert "Teams are answering. Grade as answers come in" in bob.get(f"/events/{eid}").data.decode()
    # an open event with a pre-run team that has answered
    set_stage(bob, eid, "open")
    with app.app_context():
        db.run("UPDATE teams SET prerun = 1")
    for tok, a in zip(tokens(gt), ["red", "1887"]):
        send(gt, tok, a)
    page = bob.get(f"/events/{eid}").data.decode()
    assert "Every team will see the course and questions." in page
    assert "<b>1 pre-run team</b> has <b>2 answers</b>" in page and "Delete the test teams and their answers" in page
    assert "changing it clears test answers" in page
    assert "your answers are a test" in gt.get("/team/").data.decode()
    # switching the event to another route clears the test answers made on the old one
    other = make_route(bob, "Other Q&A", QA_TEXT, kind="hunt")
    bob.post(f"/events/{eid}/route", {"action": "change", "route_id": other})
    assert row(app, "SELECT COUNT(*) n FROM answers")["n"] == 0
