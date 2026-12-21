"""Hidden stops stay hidden: the [STOPS] section (stop positions, captions, answers) never reaches
anyone who can't edit the route, through any page, download, search, copy or share link."""
import io
import json
import re

import pytest
from pypdf import PdfReader

from test_route_management import PDF, make_route, row  # noqa: F401

SECRETS = (b"38.74213", b"-120.79871", b"SECRET-CAPTION", b"SECRET-DETAILS", b"[STOPS]")
BODY = """[BEFORE]
Meet at the Grange at 8:30.
[ROUTE]
0.00 | Right onto Main St
4.25 | Left on Carson Rd | C1
6.10 | Right on Larsen Dr
[STOPS]
P1 | photo | 38.74213,-120.79871 | r=200ft | SECRET-CAPTION red barn | SECRET-DETAILS quilt block on the end wall
P2 | photo | @C1 +0.40
[AFTER]
Lunch at the Grange.
"""


def make_live_route(app, owner, name="Foothills Photo Rally", visibility="public"):
    """A photo rally route. Its [STOPS] section is taken into the route's stops when it's saved."""
    return make_route(owner, name, BODY, kind="photo", visibility=visibility, extra_info="Answer key here")


def pdf_text(data):
    assert data.startswith(PDF), data[:200]
    return "".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages).encode()


def assert_hidden(data, where):
    for s in SECRETS:
        assert s not in data, f"{s!r} leaked in {where}"


def entrant_paths(rid):
    return [f"/routes/{rid}", f"/routes/{rid}/v/1", f"/routes/{rid}/download/txt", f"/routes/{rid}/download/csv",
            f"/routes/{rid}/text"]


def check_everything(cl, rid, where):
    """What someone who can't edit the route reaches: its pages (downloads other than the participant sheet
    and additional information are its editors' only, plans.py) never show the hidden stops."""
    for path in entrant_paths(rid):
        r = cl.get(path)
        if "/download/" in path:
            assert r.status_code == 403, (where, path, r.status_code)
            continue
        assert r.status_code == 200, (where, path, r.status_code)
        assert_hidden(r.data, f"{where} {path}")
    page = cl.get(f"/routes/{rid}/print").data                     # the print page carries the route's text
    assert_hidden(page, f"{where} print page")
    assert b"Larsen" in page and b"Lunch at the Grange" in page      # the rest of the route is there
    for fmt in ("participant", "info"):
        text = pdf_text(cl.get(f"/routes/{rid}/download/{fmt}.pdf").data)
        assert_hidden(text, f"{where} {fmt}.pdf")
    assert cl.get(f"/routes/{rid}/download/measure.pdf").status_code == 403
    assert cl.get(f"/routes/{rid}/download/master.pdf").status_code == 403


def test_public_route_hides_stops_from_everyone_but_its_editors(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_live_route(app, bob)
    check_everything(client(), rid, "anonymous")
    sue = client().signup("Sue", "sue@example.com")
    check_everything(sue, rid, "signed in")

    # the route's own editors see the whole route
    for path in (f"/routes/{rid}", f"/routes/{rid}/v/1", f"/routes/{rid}/download/txt", f"/routes/{rid}/text"):
        data = bob.get(path).data
        assert b"SECRET-CAPTION" in data and b"38.74213" in data, path
    assert b"[STOPS]" in bob.get(f"/routes/{rid}/download/csv").data
    # sheets never print stops, even for the organizer
    assert_hidden(pdf_text(bob.get(f"/routes/{rid}/download/participant.pdf").data), "organizer's sheet")
    assert json.loads(bob.get(f"/routes/{rid}/text").data)["text"].count("P1 | photo") == 1


def test_search_does_not_find_hidden_stop_text(app, client):
    bob = client().signup("Bob", "bob@example.com")
    make_live_route(app, bob)
    anon = client().signup("Cy", "cy@example.com")     # signed in: visitors see group drives only
    assert b"Foothills Photo Rally" in anon.get("/?q=Larsen").data
    assert b"Foothills Photo Rally" not in anon.get("/?q=SECRET-CAPTION").data
    assert b"Foothills Photo Rally" not in anon.get("/?q=38.74213").data


def test_copies_leave_stops_behind_unless_the_copier_can_edit(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_live_route(app, bob)
    sue = client().signup("Sue", "sue@example.com")
    sue.post(f"/routes/{rid}/copy")
    copy = row(app, "SELECT r.id, r.kind, v.text FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                    "WHERE r.copied_from_id = ?", rid)
    assert copy["kind"] == "photo" and "Larsen" in copy["text"]
    assert_hidden(copy["text"].encode(), "Sue's copy")
    assert_hidden(sue.get(f"/routes/{rid}/copy-as/drive").data, "Sue's Copy as page")

    assert not _all(app, "SELECT 1 FROM route_stops WHERE route_version_id IN "
                         "(SELECT current_version_id FROM routes WHERE id = ?)", copy["id"])
    bob.post(f"/routes/{rid}/copy")                  # Bob can edit the route, so his copy keeps the stops
    bob_id = row(app, "SELECT id FROM users WHERE email = 'bob@example.com'")["id"]
    titles = [r["title"] for r in _all(
        app, "SELECT s.title FROM routes r JOIN route_stops s ON s.route_version_id = r.current_version_id "
             "WHERE r.copied_from_id = ? AND r.owner_user_id = ?", rid, bob_id)]
    assert any("SECRET-CAPTION" in t for t in titles)


def _all(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)


def test_share_links_get_the_entrant_view(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_live_route(app, bob, visibility="private")
    bob.post(f"/share/route/{rid}", {"action": "copy"})
    token = row(app, "SELECT token FROM share_links WHERE kind = 'route'")["token"]
    guest = client()
    guest.get(f"/s/{token}")
    check_everything(guest, rid, "course share link")

    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Photo Day", "event_date": "2030-12-06",
                             "car_count": "3"})
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/share/event/{eid}", {"action": "copy", "scope": "all"})
    token = row(app, "SELECT token FROM share_links WHERE kind = 'event'")["token"]
    guest = client()
    guest.get(f"/s/{token}")
    assert_hidden(guest.get(f"/events/{eid}/shared").data, "shared event page")
    for kind in ("participant", "measure"):
        assert_hidden(pdf_text(guest.get(f"/events/{eid}/doc/{kind}.pdf").data), f"event {kind}.pdf")
        assert_hidden(guest.get(f"/events/{eid}/doc/{kind}/print").data, f"event {kind} print page")
    assert_hidden(pdf_text(guest.get(f"/events/{eid}/packet.pdf").data), "event packet")


def test_copy_a_group_drive_as_a_tsd_rally(app, client):
    from examples import EXAMPLES
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Lake Loop", EXAMPLES["drive"]["text"], kind="drive")
    page = bob.get(f"/routes/{rid}/copy-as/tsd").data
    assert b"from version 1 of this group drive" in page and b"Speeds will be blank" in page
    bob.post(f"/routes/{rid}/copy-as/tsd")
    got = row(app, "SELECT r.name, r.kind FROM routes r WHERE r.copied_from_id = ?", rid)
    assert (got["name"], got["kind"]) == ("Lake Loop (TSD rally)", "tsd")


@pytest.mark.parametrize("path", ["/routes/{rid}/copy-as/tsd", "/routes/{rid}/copy-as/drive"])
def test_copy_as_page_and_save(app, client, path):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")            # the TSD sample route
    url = path.format(rid=rid)
    if url.endswith("/tsd"):
        assert bob.get(url).status_code == 404         # already a TSD rally
        return
    page = bob.get(url).data
    assert b"What will change" in page and b"will become NOTE lines" in page and b"Copy as a group drive" in page
    assert b"Copy as" in bob.get(f"/routes/{rid}").data
    r = bob.post(url)
    new = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    got = row(app, "SELECT r.name, r.kind, r.copied_from_id, v.text, v.note FROM routes r "
                   "JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", new)
    assert got["kind"] == "drive" and got["copied_from_id"] == rid and got["name"] == "Autumn Classic (group drive)"
    assert got["text"].startswith("Type: Group drive\nTitle: Autumn Classic (group drive)\n")
    assert "OUTPOINT" not in got["text"] and got["note"] == "Copied from Autumn Classic v1 as a group drive"
    assert client().get(url).status_code == 302        # sign in first
    assert bob.get(f"/routes/{rid}/copy-as/nonsense").status_code == 404   # no such type
