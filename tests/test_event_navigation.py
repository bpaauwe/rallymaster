"""Getting around an event: the stop editor sits with the event's other big links, above Live
settings, and the route's pages lead back to the event when you came from it (returnto.py)."""
from conftest import set_stage
from test_auto_checkins import POKER
from test_card_stops import preview_poker  # noqa: F401  (also keeps the type list as each test expects)
from test_route_management import make_route, row


def setup(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Foothills Poker Run", POKER, kind="poker")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Poker Day", "event_date": "2030-12-06"})
    return bob, rid, row(app, "SELECT id FROM events")["id"]


def test_the_stop_editor_is_with_the_big_links(app, client, make_club):
    bob, rid, eid = setup(app, client, make_club)
    page = bob.get(f"/events/{eid}").data.decode()                      # a draft: the editor, no board yet
    link = f'href="/routes/{rid}/card-stops?event={eid}"><b>Card stops</b>'
    assert link in page and "<b>Live board</b>" not in page
    assert page.index(link) < page.index('id="details"')
    set_stage(bob, eid, "open")
    page = bob.get(f"/events/{eid}").data.decode()
    assert page.index("<b>Live board</b>") < page.index("<b>Staffed stops</b>") < page.index("<b>Stop QR codes</b>") \
        < page.index(link) < page.index('id="live"')                     # the editor last, all above Live settings
    assert page.count("/card-stops") == 1                               # not in Live settings any more
    set_stage(bob, eid, "closed")
    assert link not in bob.get(f"/events/{eid}").data.decode()


def test_back_to_the_event_from_the_routes_pages(app, client, make_club):
    bob, rid, eid = setup(app, client, make_club)
    back = f'href="/events/{eid}">&larr; Back to the event: Poker Day</a>'
    assert back in bob.get(f"/routes/{rid}/card-stops?event={eid}").data.decode()
    assert back in bob.get(f"/routes/{rid}/card-stops/C1").data.decode()          # and the pages within
    r = bob.post(f"/routes/{rid}/card-stops/C1", {"title": "Old mill", "how": "auto", "shown": "1", "radius_ft": "150"},
                 follow_redirects=True)
    assert back in r.data.decode()                                                 # after saving too
    assert back in bob.get(f"/routes/{rid}").data.decode()
    assert back in bob.get(f"/routes/{rid}/edit").data.decode()
    # the event page's own links carry the event
    page = bob.get(f"/events/{eid}").data.decode()
    assert f"/routes/{rid}?event={eid}" in page and f"/routes/{rid}/edit?event={eid}" in page


def test_working_on_the_route_leads_back_to_the_route(app, client, make_club):
    bob, rid, eid = setup(app, client, make_club)
    bob.get(f"/routes/{rid}/card-stops?event={eid}")
    bob.get("/dashboard")                                                          # moved on
    page = bob.get(f"/routes/{rid}/card-stops").data.decode()
    assert "Back to the event" not in page and f'href="/routes/{rid}">Foothills Poker Run</a> / card stops' in page
    other = make_route(bob, "Another", POKER, kind="poker")
    bob.get(f"/routes/{rid}?event={eid}")
    assert "Back to the event" not in bob.get(f"/routes/{other}").data.decode()    # only this event's route
    sue = client().signup("Sue", "sue@example.com")
    assert "Back to the event" not in sue.get(f"/routes/{rid}?event={eid}").data.decode()   # not her event


def test_a_newer_version_is_offered(app, client, make_club):
    bob, rid, eid = setup(app, client, make_club)
    assert 'id="newer-version"' not in bob.get(f"/events/{eid}").data.decode()
    bob.get(f"/routes/{rid}/card-stops?event={eid}")
    bob.post(f"/routes/{rid}/card-stops/C1", {"title": "The old mill", "how": "auto", "shown": "1", "radius_ft": "150"})
    page = bob.post(f"/routes/{rid}/stops/save", {"action": "save", "_kind": "card-stops"}, follow_redirects=True).data.decode()
    assert "Poker Day</strong> still uses version 1 of this course. The newest is version 2." in page
    assert "Use version 2 for the event" in page
    assert "Use version 2 for the event" in bob.get(f"/routes/{rid}/edit").data.decode()        # the route editor too
    page = bob.get(f"/events/{eid}").data.decode()
    assert 'id="newer-version"' in page and page.index('id="newer-version"') < page.index('<div class="big-links">')
    r = bob.post(f"/events/{eid}/route", {"action": "latest"}, follow_redirects=True).data.decode()
    assert 'id="newer-version"' not in r and "The event now uses the latest version" in r
    assert "still uses version" not in bob.get(f"/routes/{rid}/card-stops").data.decode()
    set_stage(bob, eid, "active", "viewing")                               # locked: nothing to offer
    bob.post(f"/routes/{rid}/card-stops/C1", {"title": "Mill", "how": "auto", "shown": "1", "radius_ft": "150"})
    bob.post(f"/routes/{rid}/stops/save", {"action": "save", "_kind": "card-stops"})
    assert 'id="newer-version"' not in bob.get(f"/events/{eid}").data.decode()
    assert "still uses version" not in bob.get(f"/routes/{rid}/card-stops").data.decode()
