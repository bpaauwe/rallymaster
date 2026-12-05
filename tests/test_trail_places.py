"""Clue trails, step 2: the place stop kind and the Places editor (trail.py)."""
import io
import json

import pytest

import kinds
import stops
from test_route_management import make_route, row
from test_stopstore import stop_rows

TRAIL_TEXT = """[BEFORE]
Meet at Bel Air Market, Auburn, at 10:00.
[AFTER]
Lunch at Bear River park.
[STOPS]
P1 | place | 38.90,-121.00 | | Bel Air Market | Welcome to the Placerville Pioneers trail.
P2 | place | 38.92,-121.02 | pts=15 ans=1831; eighteen thirty-one | Eliza Wren's headstone | She crossed the plains in 1852. Find where she rests under the great oak. | Eliza ran the first school in Placerville. | What year was Eliza born? | The oak is by the back gate
P3 | place | 38.93,-121.03 | r=100ft found=auto | Miners' church | Its bell was cast from the miners' gold pans.
P4 | place | 38.95,-121.05 | | Bear River park | The river's widest bend, where the ferry crossed.
"""


@pytest.fixture(autouse=True)
def preview_trail(app):
    """Clue trails are in preview: offer them, as RALLY_PREVIEW_TYPES=trail does."""
    import routeinfo

    def offer(keys):
        kinds.set_preview(keys)
        routeinfo.KIND_LABELS.clear()
        routeinfo.KIND_LABELS.update(kinds.enabled_labels())
    offer(["trail"])
    yield
    offer([])


def setup(client):
    bob = client().signup("Bob", "bob@example.com")
    return bob, make_route(bob, "Placerville Pioneers", TRAIL_TEXT, kind="trail")


def place(bob, rid, which, **fields):
    data = {"title": "Old Mill wheel", "details": "Where the water turned the stones.", "story": "", "check": "", "answers": "",
            "hint": "", "points": "10", "found": "button", "radius_ft": "60", "then": "list"}
    data.update(fields)
    return bob.post(f"/routes/{rid}/places/{which}", data)


# ---------------------------------------------------------------- the [STOPS] format

def test_place_lines():
    lines = list(enumerate(TRAIL_TEXT.split("[STOPS]\n")[1].splitlines(), 1))
    got, errors, _ = stops.parse_lines(lines, ["place"])
    assert errors == []
    p1, p2, p3, p4 = got
    assert (p1.points, p1.found, p1.radius_m, p1.details) == (10, "button", None, "Welcome to the Placerville Pioneers trail.")
    assert (p2.points, p2.answers, p2.check, p2.hint) == (15, ["1831", "eighteen thirty-one"], "What year was Eliza born?",
                                                            "The oak is by the back gate")
    assert p2.story == "Eliza ran the first school in Placerville."
    assert (p3.found, p3.radius_m) == ("auto", 30.5)
    assert stops.to_line(p2) == ("P2 | place | 38.92,-121.02 | pts=15 ans=1831; eighteen thirty-one | Eliza Wren's headstone | "
                                 "She crossed the plains in 1852. Find where she rests under the great oak. | "
                                 "Eliza ran the first school in Placerville. | What year was Eliza born? | The oak is by the back gate")
    assert stops.to_line(p3) == "P3 | place | 38.93,-121.03 | r=30.5m found=auto | Miners' church | Its bell was cast from the miners' gold pans."
    back = stops.stop_from({"seq": 2, "stop_key": "P2", "kind": "place", "title": p2.text, "details": p2.details,
                            "place": "38.92,-121.02", "options_json": json.dumps(stops.options_of(p2))})
    assert (back.points, back.check, back.story, back.hint, back.found, back.answers) == \
        (15, p2.check, p2.story, p2.hint, "button", p2.answers)
    _, errors, bad = stops.parse_lines([(1, "P1 | place | qr | | Gate"), (2, "P2 | place | 38.9,-121.0 | | "),
                                        (3, "P3 | place | 38.9,-121.0 | ans=7 | Bell"),
                                        (4, "P4 | place | 38.9,-121.0 | | Bell | clue | story | How many bells?"),
                                        (5, "P5 | place | 38.9,-121.0 | found=auto ans=2 | Bell | clue | | How many?"),
                                        (6, "P6 | place | 38.9,-121.0 | found=walk | Bell"), (7, "P7 | place | 38.9,-121.0 | pts=0 | Bell"),
                                        (8, "P8 | place | 38.9,-121.0 | shown | Bell")], ["place"])
    assert bad == {1, 2, 3, 4, 5, 6, 7, 8}
    for want, e in zip(["needs a position, not qr", "has no name", "ans= needs a check question", "give the check question's answer",
                        "needs found=button", "found must be button or auto", "points must be 1 or more", "shown isn't used by places"],
                       errors):
        assert want in e, (want, e)


# ---------------------------------------------------------------- the editor

def test_the_list(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/places").data.decode()
    assert "4 places: the start, 2 to find and the finish" in page
    assert "Start · 60 ft · We&#39;ve found it · position typed in" in page
    assert "15 pts · 60 ft · We&#39;ve found it · check question · hint · position typed in" in page
    assert "10 pts · 100 ft · Automatic · position typed in" in page
    assert "Finish · 60 ft · We&#39;ve found it · position typed in" in page
    assert "write each clue to work from anywhere" in page
    assert f'href="/routes/{rid}/places">Places</a>' in bob.get(f"/routes/{rid}").data.decode()
    assert client().signup("Sue", "sue@example.com").get(f"/routes/{rid}/places").status_code == 404
    form = {"data": TRAIL_TEXT, "kind": "trail", "mode": "participant", "title": "T", "editor_qr": str(rid)}
    assert "<b>Edit places</b> on your phone" in bob.post("/generate", form).data.decode()
    one = bob.get(f"/routes/{rid}/places/P1").data.decode()
    assert "Start · 1 of 4" in one and "What teams read at the start" in one and "Clue photo" not in one
    assert 'name="points"' in one and 'type="hidden" name="points"' in one       # no points for the start
    two = bob.get(f"/routes/{rid}/places/P2").data.decode()
    assert "Place 2 of 4" in two and "Clue to this place" in two and 'value="1831; eighteen thirty-one"' in two


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def test_a_new_place_with_photos_and_a_check_question(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/places/new").data.decode()
    assert '<span class="keyc">P5</span>' in page and "Finish (new, added at the end)" in page
    r = place(bob, rid, "new", title="Old Mill wheel", details="Where the water\nturned the stones.", story="Built 1851.",
              check="How many spokes?", answers="12", hint="Behind the store", points="12", radius_ft="40",
              lat="38.94, -121.04", photo=(io.BytesIO(PNG), "clue.png"), story_photo=(io.BytesIO(PNG + b"x"), "story.png"))
    assert r.status_code == 302
    bob.post(f"/routes/{rid}/stops/save", {"action": "save", "_kind": "places"})
    p5 = {x["stop_key"]: x for x in stop_rows(app, rid)}["P5"]
    assert json.loads(p5["options_json"]) == {"story": "Built 1851.", "check": "How many spokes?", "hint": "Behind the store",
                                              "answers": ["12"], "found": "button", "points": 12, "radius_m": 12.2}
    assert (p5["title"], p5["details"], p5["lat"]) == ("Old Mill wheel", "Where the water\nturned the stones.", 38.94)
    assert p5["photo"].endswith(".png") and p5["story_photo"].endswith(".png") and p5["photo"] != p5["story_photo"]
    # the story photo is shown like the clue photo: to the route's editors
    assert bob.get(f"/photos/{p5['story_photo']}").status_code == 200
    assert client().get(f"/photos/{p5['story_photo']}").status_code in (403, 404)
    txt = bob.get(f"/routes/{rid}/download/txt").data.decode()
    line = "P5 | place | | r=12.2m pts=12 ans=12 | Old Mill wheel | Where the water\\nturned the stones. | Built 1851. | How many spokes? | Behind the store"
    assert line in txt
    got, errors, _ = stops.parse_lines([(1, line)], ["place"])          # and it reads back
    assert errors == [] and got[0].details == "Where the water\nturned the stones." and got[0].check == "How many spokes?"


def test_mistakes(app, client):
    bob, rid = setup(client)
    for fields, msg in (({"title": ""}, "Give the place a name"),
                        ({"points": "0"}, "Points must be a whole number from 1 to 100."),
                        ({"radius_ft": "500"}, "The radius must be 20 to 300 ft."),
                        ({"check": "How many?"}, "Give the check question&#39;s answer"),
                        ({"answers": "3"}, "An answer needs its check question."),
                        ({"found": "auto", "check": "How many?", "answers": "3"}, "needs the button"),
                        ({"details": "a | b"}, "The clue can&#39;t contain |.")):
        r = place(bob, rid, "P2", **fields)
        assert r.status_code == 400 and msg in r.data.decode(), msg
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0


def test_order_sets_the_start_and_finish(app, client):
    bob, rid = setup(client)
    bob.post(f"/routes/{rid}/stops/order", {"key": "P4", "move": "up", "_kind": "places"})
    page = bob.get(f"/routes/{rid}/places").data.decode()
    assert page.index("Bear River park") < page.index("Miners&#39; church")
    assert "Finish · 100 ft · Automatic" in page          # the church is last now


def test_the_event_page_offers_the_editor(app, client, make_club):
    bob, rid = setup(client)
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid})
    eid = row(app, "SELECT id FROM events")["id"]
    assert f'href="/routes/{rid}/places?event={eid}"><b>Places</b>' in bob.get(f"/events/{eid}").data.decode()


def test_not_offered_without_preview(app, client):
    kinds.set_preview([])
    import routeinfo
    routeinfo.KIND_LABELS.clear()
    routeinfo.KIND_LABELS.update(kinds.enabled_labels())
    assert "trail" not in routeinfo.KIND_LABELS
