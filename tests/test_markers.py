"""Course marker rallies, step 2: markers in the [STOPS] format and the Markers editor (markers.py)."""
import json

import pytest

import kinds
import stops
from test_route_management import make_route, row
from test_stopstore import stop_rows

MARKER_TEXT = """[ROUTE]
0.00 | Start at the grange hall
4.20 | Right at the old mill | MILL
12.80 | Finish at Bear River park
[STOPS]
M1 | marker | 38.9,-121.0 | | CM 1
M2 | marker | 38.91,-121.01 | pts=-3 dir=85 branch=Mill-Rd | CM 2 | Turn left at the next stop sign
M3 | marker | 38.92,-121.02 | pts=0 r=200ft | CM 3 | Count the bridges
"""


@pytest.fixture(autouse=True)
def preview_markers(app):
    """Course marker rallies are in preview: offer them, as RALLY_PREVIEW_TYPES=markers does."""
    import routeinfo

    def offer(keys):
        kinds.set_preview(keys)
        routeinfo.KIND_LABELS.clear()
        routeinfo.KIND_LABELS.update(kinds.enabled_labels())
    offer(["markers"])
    yield
    offer([])


def setup(client):
    bob = client().signup("Bob", "bob@example.com")
    return bob, make_route(bob, "Gold Country Markers", MARKER_TEXT, kind="markers")


def marker(bob, rid, which, **fields):
    data = {"title": "CM 9", "details": "", "kind": "on", "points": "5", "branch": "", "radius_ft": "120",
            "dir_mode": "any", "direction": "", "then": "list"}
    data.update(fields)
    return bob.post(f"/routes/{rid}/markers/{which}", data)


# ---------------------------------------------------------------- the [STOPS] format

def test_marker_lines():
    got, errors, _ = stops.parse_lines(list(enumerate(MARKER_TEXT.split("[STOPS]\n")[1].splitlines(), 1)), ["marker"])
    assert errors == []
    m1, m2, m3 = got
    assert (m1.points, m1.direction, m1.shown, m1.details) == (5, None, False, "")          # +5 unless given
    assert (m2.points, m2.direction, m2.branch, m2.details) == (-3, 85.0, "Mill-Rd", "Turn left at the next stop sign")
    assert (m3.points, m3.radius_m) == (0, 61.0)
    assert stops.to_line(m2) == "M2 | marker | 38.91,-121.01 | pts=-3 branch=Mill-Rd dir=85 | CM 2 | Turn left at the next stop sign"
    back = stops.stop_from({"seq": 1, "stop_key": "M2", "kind": "marker", "title": "CM 2", "details": "x", "place": "38.91,-121.01",
                            "options_json": json.dumps(stops.options_of(m2))})
    assert (back.points, back.direction, back.branch) == (-3, 85.0, "Mill-Rd")
    _, errors, bad = stops.parse_lines([(1, "M1 | marker | 38.9,-121.0 | shown | CM 1"), (2, "M2 | marker | qr | | CM 2"),
                                        (3, "M3 | marker | 38.9,-121.0 | dir=north | CM 3"), (4, "M4 | marker | 38.9,-121.0 | dir=400 | CM 4"),
                                        (5, "C1 | card | 38.9,-121.0 | dir=85 | Mill")], ["marker", "card"])
    assert bad == {1, 2, 3, 4, 5}
    assert "always hidden" in errors[0] and "needs a position, not qr" in errors[1]
    assert "dir must be degrees from north" in errors[2] and "dir must be degrees from north" in errors[3]
    assert "dir= isn't used by card stops" in errors[4]


# ---------------------------------------------------------------- the editor

def test_the_list(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/markers").data.decode()
    assert "1 on course · 1 off course · 1 message only" in page
    assert "On course · +5 · 120 ft · any direction · position typed in" in page
    assert "Off course · −3 · Mill-Rd · 120 ft · heading east (85°)" in page
    assert "Message only · 0 points · 200 ft" in page
    assert f'href="/routes/{rid}/markers">Markers</a>' in bob.get(f"/routes/{rid}").data.decode()
    assert client().signup("Sue", "sue@example.com").get(f"/routes/{rid}/markers").status_code == 404
    form = {"data": MARKER_TEXT, "kind": "markers", "mode": "participant", "title": "T", "editor_qr": str(rid)}
    assert "<b>Edit markers</b> on your phone" in bob.post("/generate", form).data.decode()


def test_an_off_course_marker_with_a_direction(app, client):
    bob, rid = setup(client)
    page = bob.get(f"/routes/{rid}/markers/new").data.decode()
    assert '<span class="keyc">M4</span>' in page and 'value="on" data-points="5" checked' in page
    r = marker(bob, rid, "new", title="CM 12", details="Bear right at the fork", kind="off", points="-3", branch="Mill Rd",
               dir_mode="travel", direction="267.4", radius_ft="100", lat="38.93, -121.03")
    assert r.status_code == 302
    bob.post(f"/routes/{rid}/stops/save", {"action": "save", "_kind": "markers"})
    m4 = {x["stop_key"]: x for x in stop_rows(app, rid)}["M4"]
    assert json.loads(m4["options_json"]) == {"points": -3, "branch": "Mill-Rd", "radius_m": 30.5, "direction": 267.4}
    assert (m4["title"], m4["details"], m4["lat"]) == ("CM 12", "Bear right at the fork", 38.93)
    assert "M4 | marker | | r=30.5m pts=-3 branch=Mill-Rd dir=267.4 | CM 12 | Bear right at the fork" in \
        bob.get(f"/routes/{rid}/download/txt").data.decode()


def test_message_only_scores_nothing_and_on_course_drops_the_trap(app, client):
    bob, rid = setup(client)
    marker(bob, rid, "M1", kind="msg", points="5", branch="X")
    marker(bob, rid, "M2", kind="on", points="5", branch="Mill-Rd", dir_mode="any", direction="85")
    bob.post(f"/routes/{rid}/stops/save", {"action": "save"})
    got = {x["stop_key"]: json.loads(x["options_json"]) for x in stop_rows(app, rid)}
    assert got["M1"] == {"points": 0, "radius_m": 36.6} and got["M2"] == {"points": 5, "radius_m": 36.6}


def test_mistakes(app, client):
    bob, rid = setup(client)
    for fields, msg in (({"title": ""}, "Give the marker the name teams see"),
                        ({"points": "lots"}, "Points must be a whole number"),
                        ({"kind": "off", "points": "-3", "branch": "9th St"}, "The trap name is one word"),
                        ({"radius_ft": "500"}, "The radius must be 50 to 300 ft."),
                        ({"dir_mode": "set", "direction": ""}, "Set the direction"),
                        ({"details": "a | b"}, "The message can&#39;t contain |.")):
        r = marker(bob, rid, "M1", **fields)
        assert r.status_code == 400 and msg in r.data.decode(), msg
    assert row(app, "SELECT COUNT(*) n FROM stop_drafts")["n"] == 0


def test_the_event_page_offers_the_editor(app, client, make_club):
    bob, rid = setup(client)
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid})
    eid = row(app, "SELECT id FROM events")["id"]
    assert f'href="/routes/{rid}/markers?event={eid}"><b>Markers</b>' in bob.get(f"/events/{eid}").data.decode()
