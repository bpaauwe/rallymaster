"""Paper sheets for photo, Q&A and poker rallies (paper.py): what they hold, who gets them, and their PDFs."""
import io
import re

from examples import EXAMPLES
from test_photo_rally import BODY as PHOTO_BODY, capture
from test_route_management import make_route, row


def real_png():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (640, 420), (180, 60, 40)).save(buf, "PNG")
    return buf.getvalue()


def test_print_form_offers_them_to_editors_only(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Q&A", EXAMPLES["qa"]["text"], kind="hunt", visibility="public")
    page = bob.get(f"/routes/{rid}/print").get_data(as_text=True)
    assert 'value="questions"' in page and 'value="answers"' in page
    assert f'data-url="/routes/{rid}/paper/questions"' in page and f'data-pdf-url="/routes/{rid}/paper/answers.pdf"' in page
    visitor = client().get(f"/routes/{rid}/print").get_data(as_text=True)
    assert 'value="questions"' not in visitor                              # the questions and answers stay with the editors
    assert client().get(f"/routes/{rid}/paper/questions").status_code == 403
    assert client().signup("Cy", "cy@example.com").post(f"/routes/{rid}/paper/answers.pdf").status_code == 403


def test_question_sheet_and_answer_key(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Q&A", EXAMPLES["qa"]["text"], kind="hunt")
    q = bob.post(f"/routes/{rid}/paper/questions", data={"title": "Saturday Hunt", "event_date": "2026-12-19",
                                                         "autoprint": "1"}).get_data(as_text=True)
    assert "<h1>Saturday Hunt</h1>" in q and "December 19, 2026 &middot; Question sheet" in q and "window.print()" in q
    assert "What color is the barn at the corner?" in q and "Near instruction" in q and "2 pts" in q
    assert q.count("&#9744;") == 4 and "Photo answer: show it at the finish." in q      # Q3's choices; Q4 a photo
    assert "maroon" not in q and "1887" not in q                               # no answers on the teams' sheet
    a = bob.get(f"/routes/{rid}/paper/answers").get_data(as_text=True)
    assert "red; maroon" in a and "1887 (±1)" in a and "Judge the photo" in a
    for mode in ("questions", "answers"):
        r = bob.post(f"/routes/{rid}/paper/{mode}.pdf", data={"title": "Saturday Hunt"})
        assert r.status_code == 200 and r.data[:4] == b"%PDF" and r.mimetype == "application/pdf"


def test_photo_sheet_and_key(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills Photo Rally", PHOTO_BODY, kind="photo")
    capture(bob, rid, "P1", 38.7421, -120.7987, photo=(io.BytesIO(real_png()), "barn.png"))
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    s = bob.get(f"/routes/{rid}/paper/photos").get_data(as_text=True)
    assert s.count('class="ph"') == 3 and re.search(r'src="/photos/[0-9a-f]{32}\.png"', s) and "No photo yet" in s
    assert "Red barn" not in s and "Instruction no." in s                     # names only when asked for
    assert "Red barn" in bob.get(f"/routes/{rid}/paper/photos?show_names=1").get_data(as_text=True)
    k = bob.get(f"/routes/{rid}/paper/photo_key").get_data(as_text=True)
    assert "Red barn" in k and "quilt block on the end wall" in k
    for mode in ("photos", "photo_key"):
        r = bob.get(f"/routes/{rid}/paper/{mode}.pdf")
        assert r.status_code == 200 and r.data[:4] == b"%PDF"
        assert len(r.data) > 3000                                              # the photo is in it


def test_poker_scorecards_and_stop_list(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Poker Run", EXAMPLES["poker"]["text"], kind="poker")
    sc = bob.get(f"/routes/{rid}/paper/scorecard").get_data(as_text=True)
    assert sc.count('class="card"') == 2 and "Grange hall" in sc and "Stop 3" in sc and "Water tower" not in sc
    assert "Best hand" in sc and "Car no." in sc
    st = bob.get(f"/routes/{rid}/paper/card_stops").get_data(as_text=True)
    assert "Water tower" in st and "Hidden: not named on the scorecards" in st and "A helper at the stop deals the card" in st
    assert bob.get(f"/routes/{rid}/paper/scorecard.pdf").data[:4] == b"%PDF"
    assert bob.get(f"/routes/{rid}/paper/questions").status_code == 404      # not a poker run's sheet


def test_without_the_forms_script(app, client):
    """The print form posts to /generate and /pdf; a paper sheet is passed on there, keeping the POST."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Poker Run", EXAMPLES["poker"]["text"], kind="poker")
    r = bob.post("/generate", data={"mode": "scorecard", "route_id": str(rid), "data": "x"})
    assert r.status_code == 307 and r.headers["Location"].endswith(f"/routes/{rid}/paper/scorecard")
    r = bob.post("/pdf", data={"mode": "card_stops", "route_id": str(rid), "data": "x"})
    assert r.status_code == 307 and r.headers["Location"].endswith(f"/routes/{rid}/paper/card_stops.pdf")
    assert row(app, "SELECT kind FROM routes WHERE id = ?", rid)["kind"] == "poker"


def _event(app, client, make_club, kind, body, name):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, name, body, kind=kind)
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Saturday Run", "event_date": "2030-10-17",
                             "cars": "5"})
    return bob, row(app, "SELECT id FROM events")["id"], rid


def test_event_print_list_offers_the_paper_sheets(app, client, make_club):
    bob, eid, rid = _event(app, client, make_club, "hunt", EXAMPLES["qa"]["text"], "Foothills Q&A")
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert 'name="include_questions"' in page and 'name="include_answers"' in page
    assert 'name="include_photos"' not in page and 'name="include_scorecard"' not in page
    assert "Paper backup." in page and f"/events/{eid}/doc/questions/print" in page
    assert row(app, f"SELECT include FROM event_documents WHERE event_id = {eid} AND kind = 'questions'")["include"] == 0
    q = bob.get(f"/events/{eid}/doc/questions/print").get_data(as_text=True)
    assert "<h1>Saturday Run</h1>" in q and "What color is the barn at the corner?" in q and "maroon" not in q
    assert "red; maroon" in bob.get(f"/events/{eid}/doc/answers/print").get_data(as_text=True)
    r = bob.get(f"/events/{eid}/doc/answers.pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    # ticked, they go into the one-PDF packet
    form = {f"include_{d}": "1" for d in ("questions", "answers")}
    form.update({f"copies_{d}": "1" for d in ("questions", "answers")})
    r = bob.post(f"/events/{eid}/print-list", data={**form, "action": "packet"})
    assert r.status_code == 200 and r.data[:4] == b"%PDF"


def test_poker_event_gets_scorecards_and_older_events_catch_up(app, client, make_club):
    bob, eid, rid = _event(app, client, make_club, "poker", EXAMPLES["poker"]["text"], "Poker Run")
    page = bob.get(f"/events/{eid}").get_data(as_text=True)
    assert 'name="include_scorecard"' in page and 'name="include_card_stops"' in page
    import db
    with app.app_context():
        db.run("DELETE FROM event_documents WHERE kind IN ('scorecard', 'card_stops')")   # made before the paper sheets
        db.run("INSERT INTO event_documents (event_id, kind, position, include, copies) VALUES (?, 'photos', 20, 0, 1)", eid)
    bob.get(f"/events/{eid}")
    kinds = {r["kind"] for r in [row(app, f"SELECT kind FROM event_documents WHERE event_id = {eid} AND kind = ?", k)
                                 for k in ("scorecard", "card_stops", "photos")] if r}
    assert kinds == {"scorecard", "card_stops"}                                  # added back; the photo sheet dropped
    r = bob.get(f"/events/{eid}/doc/scorecard.pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
