"""The Questions editor (stop_editor.py): drafts, Save version, placing a question on an instruction,
moving questions, checks, reference photos, and reusing a deleted question's key."""
import io

from conftest import set_stage
from test_qa import QA_TEXT, add_team, send, tokens
from test_route_management import make_route, row
from test_stopstore import _all, current_text, stop_rows

JPEG = b"\xff\xd8\xff\xe0" + b"a sign that says 1887"


def setup(client):
    bob = client().signup("Bob", "bob@example.com")
    return bob, make_route(bob, "Gold Country Q&A", QA_TEXT, kind="hunt")


def q(bob, rid, which, **fields):
    data = {"text": "What year is on the mill's sign?", "qtype": "text", "points": "1", "near": "", "then": "list"}
    data.update(fields)
    return bob.post(f"/routes/{rid}/questions/{which}", data)


def test_who_can_open_it(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/questions").data.decode()
    assert page.count('class="num"') == 5 and "Version 1 · 5 questions · 15 points" in page
    assert 'href="/routes/1/questions"' in bob.get(f"/routes/{rid}").data.decode()            # from the route page
    sue = client().signup("Sue", "sue@example.com")
    assert sue.get(f"/routes/{rid}/questions").status_code == 404                              # a private route
    assert client().get(f"/routes/{rid}/questions").status_code in (302, 401)                  # sign in first
    photo = make_route(bob, "Photos", "[ROUTE]\n0.00 | Start\n", kind="photo")
    assert bob.get(f"/routes/{photo}/questions").status_code == 404


def test_drafts_then_one_version(app, client):
    bob, rid = setup(client)
    r = q(bob, rid, "Q2", qtype="number", number="1887", within="2", points="3", near="@MILL")
    assert r.status_code == 302
    assert row(app, "SELECT COUNT(*) n FROM route_versions")["n"] == 1                        # nothing saved yet
    page = bob.get(f"/routes/{rid}/questions").data.decode()
    assert "1 change</b> not saved" in page and "Changed" in page and "number ±2" in page
    q(bob, rid, "Q5", text="Bonus: what's painted on the tower?", answer=["Go Tigers", "tigers"], points="4")
    r = bob.post(f"/routes/{rid}/stops/save", {"action": "save"}, follow_redirects=True).data.decode()
    assert "Saved as version 2 (Q2, Q5)." in r
    rows = {x["stop_key"]: x for x in stop_rows(app, rid)}
    assert '"within": 2.0' in rows["Q2"]["options_json"] and rows["Q5"]["title"] == "Bonus: what's painted on the tower?"
    assert '"answers": ["Go Tigers", "tigers"]' in rows["Q5"]["options_json"]
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0
    # Discard
    q(bob, rid, "Q1", text="Changed my mind", answer=["red"])
    bob.post(f"/routes/{rid}/stops/save", {"action": "discard"})
    assert {x["stop_key"]: x for x in stop_rows(app, rid)}["Q1"]["title"] == "What color is the barn at the corner?"


def test_a_new_choice_question_placed_on_an_unlabeled_line(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/questions?q=new").data.decode()
    assert 'name="key" value="Q6"' in page and 'data-value="n:1"' in page and 'data-value="@MILL"' in page
    r = q(bob, rid, "new", key="Q6", text="How many arches?", qtype="choice", choice=["Two", "Three", "Four"],
          right="1", points="2", near="n:1")
    assert r.status_code == 302
    assert "Near 1 · choice · 2 pts · Three" in bob.get(f"/routes/{rid}/questions").data.decode()
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    assert "0.00 | Start | Q6" in current_text(app, rid)                                        # the line got a label
    rows = {x["stop_key"]: x for x in stop_rows(app, rid)}
    assert rows["Q6"]["place"] == "@Q6" and rows["Q6"]["seq"] == 6 and "label_line" not in rows["Q6"]["options_json"]
    import stopstore
    with app.app_context():
        six = [s for s in stopstore.stops_of(row(app, "SELECT current_version_id FROM routes")[0]) if s.key == "Q6"][0]
    assert six.near == 1 and six.choices == ["Two", "Three", "Four"] and six.answers == ["Three"]


def test_mistakes_are_shown_and_nothing_is_saved(app, client):
    bob, rid = setup(client)
    r = q(bob, rid, "Q3", text="", qtype="choice", choice=["Red", "Red"], points="x")
    page = r.data.decode()
    assert r.status_code == 400 and "Not saved yet" in page
    for msg in ("Write the question.", "Points must be a whole number", "The same choice is listed twice."):
        assert msg in page, msg
    assert q(bob, rid, "Q1", answer=["red; maroon"]).status_code == 400
    assert q(bob, rid, "Q2", qtype="number", number="eighteen").status_code == 400
    r = q(bob, rid, "Q3", qtype="choice", choice=["Red", "Blue"])
    assert r.status_code == 400 and "Tick the right choice." in r.data.decode()
    assert 'value="Blue"' in r.data.decode()                                                    # what was typed stays
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0


def test_moving_changes_only_the_moved_question(app, client):
    bob, rid = setup(client)
    bob.post(f"/routes/{rid}/stops/order", {"key": "Q5", "before": "Q2"})                       # a drag
    bob.post(f"/routes/{rid}/stops/order", {"key": "Q1", "move": "down"})                       # the buttons
    assert sorted(r["stop_key"] for r in _all(app, "SELECT stop_key FROM stop_drafts")) == ["Q1", "Q5"]
    page = bob.get(f"/routes/{rid}/questions").data.decode()
    assert [page.index(f'data-key="{k}"') for k in ("Q5", "Q1", "Q2")] == sorted(
        page.index(f'data-key="{k}"') for k in ("Q5", "Q1", "Q2"))
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    assert [(x["stop_key"], x["seq"]) for x in stop_rows(app, rid)] == [("Q5", 1), ("Q1", 2), ("Q2", 3), ("Q3", 4),
                                                                        ("Q4", 5)]
    assert bob.post(f"/routes/{rid}/stops/order", {"key": "Q9", "before": ""}).status_code == 400


def test_reference_photos(app, client, make_club):
    bob, rid = setup(client)
    r = bob.post(f"/routes/{rid}/questions/Q2", {"text": "What year is on the mill's sign?", "qtype": "number",
                                                  "number": "1887", "within": "1", "points": "3", "near": "@MILL",
                                                  "ref_photo": (io.BytesIO(JPEG), "sign.jpg")})
    assert r.status_code == 302
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    name = row(app, "SELECT ref_photo FROM route_stops WHERE ref_photo IS NOT NULL")["ref_photo"]
    url = f"/photos/{name}"
    assert bob.get(url).status_code == 200 and client().get(url).status_code == 404
    assert url in bob.get(f"/routes/{rid}/questions").data.decode()
    # an event: organizers see it when grading; a team only once the results are out
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Q&A Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    gt = add_team(app, client, bob, eid, "Gravel Travelers", "12")
    send(gt, tokens(gt)[1], "1887")
    assert url in bob.get(f"/events/{eid}/grading?q=Q2").data.decode()
    assert gt.get(url).status_code == 404
    set_stage(bob, eid, "closed")
    assert url in gt.get("/team/results").data.decode() and gt.get(url).status_code == 200


def test_reusing_a_deleted_questions_key(app, client, make_club):
    bob, rid = setup(client)
    import db
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Q&A Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    set_stage(bob, eid, "open")
    with app.app_context():
        for key in ("Q1", "Q3"):
            db.run("INSERT INTO qa_rulings (event_id, question_key, answer_key, verdict, ruled_by, ruled_at) "
                   "VALUES (?, ?, 'crimson', 'right', 1, 'now')", eid, key)
    # delete Q3: its key is free again, and the next new question takes it
    bob.post(f"/routes/{rid}/questions/Q3", {"action": "delete"})
    assert 'data-key="Q3"' not in bob.get(f"/routes/{rid}/questions").data.decode()
    assert 'name="key" value="Q3"' in bob.get(f"/routes/{rid}/questions?q=new").data.decode()
    q(bob, rid, "new", key="Q3", text="What is on the weather vane?", answer=["rooster"])
    assert "New" in bob.get(f"/routes/{rid}/questions").data.decode()
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    old_uid = row(app, "SELECT uid FROM route_stops WHERE stop_key = 'Q3' ORDER BY route_version_id")["uid"]
    new_uid = row(app, "SELECT uid FROM route_stops WHERE stop_key = 'Q3' ORDER BY route_version_id DESC")["uid"]
    assert old_uid != new_uid
    # the event moves to the new version: Q3's old rulings go, Q1's stay
    bob.post(f"/events/{eid}/route", {"action": "latest"})
    assert [r["question_key"] for r in _all(app, "SELECT question_key FROM qa_rulings")] == ["Q1"]


# ---------------------------------------------------------------- step 5: QR codes, working without signal

def test_qr_code_on_draft_sheets(app, client, make_club):
    bob, rid = setup(client)
    form = {"data": QA_TEXT, "kind": "hunt", "mode": "participant", "title": "Gold Country Q&A", "subtitle": "Draft",
            "editor_qr": str(rid)}
    page = bob.post("/generate", form).data.decode()
    assert "<b>Edit questions</b> on your phone" in page and '<svg' in page and 'name="editor_qr" value="1"' in page
    assert "Edit questions" not in client().post("/generate", form).data.decode()          # not for someone signed out
    sue = client().signup("Sue", "sue@example.com")
    assert "Edit questions" not in sue.post("/generate", form).data.decode()               # nor anyone who can't edit
    from test_hidden_stops import pdf_text
    assert b"Edit questions" in pdf_text(bob.post("/pdf", form).data)
    # offered in the editor and on the route page
    assert 'name="editor_qr" value="1" checked' in bob.get(f"/routes/{rid}/edit").data.decode()
    assert 'name="editor_qr" value="1"' in bob.get(f"/routes/{rid}").data.decode()
    # a draft event's print list has it; once the event is open it's gone
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Q&A Day", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    assert "Edit questions" in bob.get(f"/events/{eid}/doc/participant/print").data.decode()
    set_stage(bob, eid, "open")
    assert "Edit questions" not in bob.get(f"/events/{eid}/doc/participant/print").data.decode()


def test_open_on_your_phone_and_the_service_worker(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/questions").data.decode()
    assert 'class="se-phoneqr"' in page and 'id="se-offline"' in page and "editor-offline.js" in page
    r = client().get("/routes/editor-sw.js")
    assert r.status_code == 200 and r.mimetype == "text/javascript" and r.headers["Service-Worker-Allowed"] == "/routes/"
    assert b"stop-editor-v1" in r.data
    # what the worker adds to a form it kept offline (_kind, _offline_next) doesn't get in the way
    r = q(bob, rid, "Q1", answer=["red"], _kind="questions", _offline_next=f"/routes/{rid}/questions?q=new")
    assert r.status_code == 302
    assert bob.post(f"/routes/{rid}/stops/order", {"key": "Q2", "move": "up", "_kind": "questions"}).status_code == 302
