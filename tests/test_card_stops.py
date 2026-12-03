"""Poker runs, step 2: card stops in the [STOPS] format and the Card stops editor (poker.py)."""
import json

import pytest

import kinds
import stops
from test_route_management import make_route, row
from test_stopstore import current_text, stop_rows

POKER_TEXT = """[ROUTE]
0.00 | Start at the grange hall
4.20 | Right at the old mill | MILL
9.10 | Left over the covered bridge
12.80 | Finish at Bear River park
[STOPS]
C1 | card | 38.9312,-121.0587 | shown how=auto r=150ft | Grange hall | By the flagpole
C2 | card | @MILL | shown how=mark | Old mill
C3 | card | | how=auto | Water tower
C4 | card | qr | shown | Finish
"""


@pytest.fixture(autouse=True)
def preview_poker(app):
    """Poker runs are still in preview: offer them, as RALLY_PREVIEW_TYPES=poker does when the app starts."""
    import routeinfo

    def offer(keys):
        kinds.set_preview(keys)
        routeinfo.KIND_LABELS.clear()
        routeinfo.KIND_LABELS.update(kinds.enabled_labels())
    offer(["poker"])
    yield
    offer([])


def setup(client):
    bob = client().signup("Bob", "bob@example.com")
    return bob, make_route(bob, "Foothills Poker Run", POKER_TEXT, kind="poker")


def card(bob, rid, which, **fields):
    data = {"title": "Old mill", "details": "", "how": "auto", "shown": "1", "radius_ft": "150", "then": "list"}
    data.update(fields)
    return bob.post(f"/routes/{rid}/card-stops/{which}", data)


# ---------------------------------------------------------------- the [STOPS] format

def test_card_lines():
    got, errors, _ = stops.parse_lines(list(enumerate(POKER_TEXT.split("[STOPS]\n")[1].splitlines(), 1)), ["card"])
    assert errors == []
    c1, c2, c3, c4 = got
    assert (c1.how, c1.shown, c1.radius_m, c1.details) == ("auto", True, 45.7, "By the flagpole")
    assert (c2.how, c2.place, c3.how, c3.shown) == ("mark", "offset", "auto", False)
    assert (c4.how, c4.place) == ("staff", "qr")                            # a stop placed qr is staffed
    assert stops.to_line(c1) == "C1 | card | 38.9312,-121.0587 | shown r=45.7m how=auto | Grange hall | By the flagpole"
    again, errors, _ = stops.parse_lines([(1, stops.to_line(s)) for s in got], ["card"])
    assert errors == [] and [(s.how, s.shown, s.radius_m) for s in again] == [(s.how, s.shown, s.radius_m) for s in got]
    # and through a table row
    s = stops.stop_from({"seq": 1, "stop_key": "C4", "kind": "card", "title": "Finish", "details": "", "place": "qr",
                         "options_json": json.dumps(stops.options_of(c4))})
    assert (s.how, s.shown) == ("staff", True)


def test_card_line_mistakes():
    _, errors, bad = stops.parse_lines([(1, "C1 | card | | how=mark | Bridge"),             # hidden and I'm here
                                        (2, "C2 | card | qr | how=auto | Finish"),          # qr is staffed
                                        (3, "C3 | card | | how=walk | Mill"),
                                        (4, "Q1 | question | | how=auto | Why?")], ["card", "question"])
    assert bad == {1, 2, 3, 4}
    assert "a hidden card stop can't be how=mark" in errors[0]
    assert "placed qr is staffed, so how= must be staff" in errors[1]
    assert "how must be auto, mark or staff, not 'walk'" in errors[2]
    assert "how= isn't used by question stops" in errors[3]


# ---------------------------------------------------------------- the editor

def test_who_can_open_it(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/card-stops").data.decode()
    assert page.count('class="num"') == 4 and "4 stops · 1 hidden" in page
    assert "Automatic · shown · 150 ft · position typed in" in page          # C1: typed in the text
    assert "I&#39;m here · shown · 150 ft · needs a position" in page            # C2: placed by mileage only
    assert "Staffed · shown" in page
    assert f'href="/routes/{rid}/card-stops">Card stops</a>' in bob.get(f"/routes/{rid}").data.decode()
    sue = client().signup("Sue", "sue@example.com")
    assert sue.get(f"/routes/{rid}/card-stops").status_code == 404           # a private route
    photo = make_route(bob, "Photos", "[ROUTE]\n0.00 | Start\n", kind="photo")
    assert bob.get(f"/routes/{photo}/card-stops").status_code == 404
    assert bob.get(f"/routes/{rid}/card-stops/C9").status_code == 404


def test_a_new_stop_then_save_version(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/card-stops/new").data.decode()
    assert "<span class=\"keyc\">C5</span>" in page and 'value="auto" checked' in page and 'name="shown" value="1" checked' in page
    r = card(bob, rid, "new", title="Covered bridge", details="Stop at the turnout", how="mark", radius_ft="200",
             lat="38.9401, -121.0612")                                       # a pasted pair
    assert r.status_code == 302
    assert row(app, "SELECT COUNT(*) n FROM route_versions")["n"] == 1         # a draft until Save version
    assert "I&#39;m here · shown · 200 ft · position typed in" in bob.get(f"/routes/{rid}/card-stops").data.decode()
    r = bob.post(f"/routes/{rid}/stops/save", {"action": "save", "_kind": "card-stops"})
    assert r.headers["Location"].endswith(f"/routes/{rid}/card-stops")
    five = {x["stop_key"]: x for x in stop_rows(app, rid)}["C5"]
    assert json.loads(five["options_json"]) == {"how": "mark", "shown": True, "radius_m": 61.0}
    assert (five["lat"], five["lon"], five["title"], five["details"]) == (38.9401, -121.0612, "Covered bridge",
                                                                           "Stop at the turnout")
    assert "C5 | card | | shown r=61m how=mark | Covered bridge | Stop at the turnout" in \
        bob.get(f"/routes/{rid}/download/txt").data.decode()


def test_changing_a_stop(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/card-stops/C3").data.decode()
    assert 'name="shown" value="1">' in page and 'value="150"' in page        # hidden; the default radius
    r = card(bob, rid, "C3", title="Water tower", how="staff", shown="")
    assert r.status_code == 302
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    c3 = {x["stop_key"]: x for x in stop_rows(app, rid)}["C3"]
    assert json.loads(c3["options_json"])["how"] == "staff" and "shown" not in json.loads(c3["options_json"])


def test_mistakes_are_shown_and_nothing_is_saved(app, client):
    bob, rid = setup(client)
    for fields, msg in (({"title": ""}, "Give the stop a name"),
                        ({"how": "mark", "shown": ""}, "A hidden stop can&#39;t be I&#39;m here"),
                        ({"radius_ft": "20"}, "The radius must be 50 to 500 ft."),
                        ({"lat": "38.9"}, "Enter both latitude and longitude, or neither.")):
        r = card(bob, rid, "C2", **fields)
        assert r.status_code == 400 and msg in r.data.decode(), msg
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0


def test_a_stop_without_a_position_is_flagged(app, client):
    bob, rid = setup(client)
    r = bob.post(f"/routes/{rid}/card-stops/new", {"title": "Mailbox", "how": "auto", "shown": "1", "radius_ft": "150"},
                 follow_redirects=True)
    assert "It still needs a position before the event." in r.data.decode()
    r = bob.post(f"/routes/{rid}/card-stops/new", {"title": "Lunch", "how": "staff", "radius_ft": "150"},
                 follow_redirects=True)
    assert "needs a position" not in r.data.decode().split("Lunch")[0][-400:]


def test_delete_and_reuse_the_key(app, client):
    bob, rid = setup(client)
    bob.post(f"/routes/{rid}/card-stops/C4", {"action": "delete"})
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    assert "C4" not in {x["stop_key"] for x in stop_rows(app, rid)}
    assert '<span class="keyc">C4</span>' in bob.get(f"/routes/{rid}/card-stops/new").data.decode()


def test_typed_card_lines_merge_into_the_table(app, client):
    bob, rid = setup(client)
    text = current_text(app, rid) + "[STOPS]\nC2 | card | @MILL | shown how=staff | Old mill\n"
    r = bob.post(f"/routes/{rid}/save", {"title": "Foothills Poker Run", "data": text, "kind": "poker", "action": "save"})
    assert r.status_code == 302
    rows_ = {x["stop_key"]: x for x in stop_rows(app, rid)}
    assert json.loads(rows_["C2"]["options_json"])["how"] == "staff" and len(rows_) == 4


def test_qr_code_on_draft_sheets(app, client):
    bob, rid = setup(client)
    form = {"data": POKER_TEXT, "kind": "poker", "mode": "participant", "title": "Foothills Poker Run",
            "editor_qr": str(rid)}
    assert "<b>Edit card stops</b> on your phone" in bob.post("/generate", form).data.decode()
    assert "QR code to edit the card stops on a phone" in bob.get(f"/routes/{rid}").data.decode()
