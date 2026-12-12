"""Share links for routes and events (share.py)."""
import io
import re

from examples import SIMPLE
from test_route_management import PDF, SAMPLE, event_setup, make_route, row  # noqa: F401 (fixture)


def last_link(app):
    return re.search(r"http://localhost(/s/\S+)", app.extensions["outbox"][-1]["body"]).group(1)


def test_share_private_route_by_email(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Secret Loop", SIMPLE)                       # private
    stranger = client()
    assert stranger.get(f"/routes/{rid}").status_code == 302           # sign in first

    page = bob.get("/dashboard").data
    assert f"/share/route/{rid}".encode() in page
    r = bob.post(f"/share/route/{rid}", {"action": "send", "emails": "pat@example.com, Lee@Example.com\nnot-an-email"},
                 follow_redirects=True)
    assert b"look like email addresses: not-an-email" in r.data
    r = bob.post(f"/share/route/{rid}", {"action": "send", "emails": "pat@example.com, lee@example.com",
                                         "message": "For Saturday."}, follow_redirects=True)
    assert b"Sent a link to pat@example.com, lee@example.com" in r.data
    mail = app.extensions["outbox"][-1]
    assert mail["to"] == "lee@example.com" and mail["reply_to"] is None
    assert mail["subject"] == "Car Rallys: Secret Loop" and "For Saturday." in mail["body"]
    assert "write to Bob at bob@example.com" in mail["body"]
    assert row(app, "SELECT COUNT(*) n FROM share_links WHERE kind = 'route'")["n"] == 2

    link = last_link(app)
    r = stranger.get(link)
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/routes/{rid}")
    page = stranger.get(f"/routes/{rid}").data
    assert b"Secret Loop" in page and b"Bob shared this route with you" in page
    assert stranger.get(f"/routes/{rid}/download/participant.pdf").data.startswith(PDF)
    assert stranger.get(f"/routes/{rid}/download/txt").status_code == 403      # they print; downloads are its editors'
    assert b"Secret Loop" not in stranger.get("/?q=Secret").data           # not added to search results
    assert row(app, "SELECT open_count FROM share_links WHERE email = 'lee@example.com'")["open_count"] == 1

    # turning it off ends access, and the other person's link still works
    lid = row(app, "SELECT id FROM share_links WHERE email = 'lee@example.com'")["id"]
    bob.post(f"/share/route/{rid}", {"action": "off", "link_id": lid})
    assert stranger.get(f"/routes/{rid}").status_code == 302
    assert stranger.get(link).status_code == 410
    assert b"turned off" in stranger.get(link).data
    assert client().get(last_link(app)).status_code == 410                  # last email was lee's
    pat = row(app, "SELECT token FROM share_links WHERE email = 'pat@example.com'")["token"]
    other = client()
    other.get(f"/s/{pat}")
    assert other.get(f"/routes/{rid}").status_code == 200
    assert client().get("/s/no-such-token").status_code == 404


def test_copy_link_and_limits(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", SIMPLE)
    r = bob.post(f"/share/route/{rid}", {"action": "copy"}, follow_redirects=True)
    assert b"Copied link" in r.data and b"/s/" in r.data and b'class="hl"' in r.data
    token = row(app, "SELECT token FROM share_links")["token"]
    c = client()
    c.get(f"/s/{token}")
    assert c.get(f"/routes/{rid}").status_code == 200
    many = ", ".join(f"p{i}@example.com" for i in range(11))
    r = bob.post(f"/share/route/{rid}", {"action": "send", "emails": many}, follow_redirects=True)
    assert b"at most 10 addresses" in r.data
    # an unconfirmed account can copy a link but not send email
    sue = client().signup("Sue", "sue@example.com", verify=False)
    sid = make_route(sue, "Sue's", SIMPLE)
    r = sue.post(f"/share/route/{sid}", {"action": "send", "emails": "x@example.com"}, follow_redirects=True)
    assert b"Confirm your email address before sharing" in r.data
    assert row(app, "SELECT COUNT(*) n FROM share_links WHERE target_id = ?", sid)["n"] == 0


def test_who_can_share_and_deleted_routes(app, client):
    bob = client().signup("Bob", "bob@example.com")
    sue = client().signup("Sue", "sue@example.com")
    rid = make_route(bob, "Loop", SIMPLE)
    assert sue.get(f"/share/route/{rid}").status_code == 403
    assert client().get(f"/share/route/{rid}").status_code == 302
    bob.post(f"/share/route/{rid}", {"action": "copy"})
    bob.post(f"/routes/{rid}/delete")
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 0
    assert row(app, "SELECT COUNT(*) n FROM share_links")["n"] == 0       # removed with the route


def test_share_event(app, client, event_setup):
    from pypdf import PdfReader
    bob, slug, rid, eid = event_setup
    bob.post(f"/events/{eid}/print-list", {"action": "save", "include_cover": "1", "copies_cover": "2",
                                           "cover_text": "Welcome!", "include_general_instructions": "1",
                                           "copies_general_instructions": "1",
                                           "gi_doc": row(app, "SELECT id FROM documents")["id"],
                                           "include_participant": "1", "copies_participant": "3",
                                           "include_master": "1", "copies_master": "1"})
    assert f"/share/event/{eid}".encode() in bob.get("/dashboard").data
    assert f"/share/event/{eid}".encode() in bob.get(f"/events/{eid}").data
    bob.post(f"/share/event/{eid}", {"action": "send", "emails": "entrant@example.com", "scope": "entrant"})
    assert "event page with: what entrants need" in app.extensions["outbox"][-1]["body"]
    guest = client()
    r = guest.get(last_link(app))
    assert r.headers["Location"].endswith(f"/events/{eid}/shared")
    page = guest.get(f"/events/{eid}/shared").data
    assert b"Practice Night" in page and b"Participant route sheets" in page and b"Rally master" not in page
    assert guest.get(f"/events/{eid}/doc/participant.pdf").data.startswith(PDF)
    assert guest.get(f"/events/{eid}/doc/cover/print").status_code == 200
    assert guest.get(f"/events/{eid}/doc/master.pdf").status_code == 404     # outside the link's scope
    assert guest.get(f"/events/{eid}/doc/master/print").status_code == 404
    assert guest.get(f"/events/{eid}").status_code == 302                   # the real event page still needs sign-in
    packet = guest.get(f"/events/{eid}/packet.pdf")
    n = {k: len(PdfReader(io.BytesIO(bob.get(f"/events/{eid}/doc/{k}.pdf").data)).pages)
         for k in ("cover", "general_instructions", "participant")}
    assert len(PdfReader(io.BytesIO(packet.data)).pages) == sum(n.values())   # one copy each, no master sheet
    # a cover-and-instructions link
    bob.post(f"/share/event/{eid}", {"action": "copy", "scope": "info"})
    token = row(app, "SELECT token FROM share_links WHERE scope = 'info'")["token"]
    other = client()
    other.get(f"/s/{token}")
    assert b"Participant route sheets" not in other.get(f"/events/{eid}/shared").data
    assert other.get(f"/events/{eid}/doc/participant.pdf").status_code == 404
    # helpers can't share; the organizer's own view of the shared page is a preview
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert sue.get(f"/share/event/{eid}").status_code == 403
    assert b"what people with a share link see" in bob.get(f"/events/{eid}/shared").data
    bob.post(f"/events/{eid}/delete")
    assert row(app, "SELECT COUNT(*) n FROM share_links")["n"] == 0


def test_share_menu_copy_link(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Private Loop", SIMPLE)
    pub = make_route(bob, "Public Loop", SIMPLE, visibility="public")
    page = bob.get("/dashboard").data
    assert page.count(b"data-share ") == 2 and b"Copy link" in page and b"data-share-native" in page
    assert b"data-share " in bob.get(f"/routes/{rid}").data
    first = bob.post(f"/share/route/{rid}/link").get_json()
    assert "/s/" in first["url"] and first["public"] is False
    assert bob.post(f"/share/route/{rid}/link").get_json()["url"] == first["url"]     # reused, not piled up
    assert bob.post(f"/share/route/{pub}/link").get_json() == {"url": f"http://localhost/routes/{pub}", "public": True}
    c = client()
    c.get(first["url"].replace("http://localhost", ""))
    assert c.get(f"/routes/{rid}").status_code == 200
    # turned off: the menu makes a fresh one
    lid = row(app, "SELECT id FROM share_links")["id"]
    bob.post(f"/share/route/{rid}", {"action": "off", "link_id": lid})
    assert bob.post(f"/share/route/{rid}/link").get_json()["url"] != first["url"]
    sue = client().signup("Sue", "sue@example.com")
    assert sue.post(f"/share/route/{rid}/link").status_code == 403
    assert client().post(f"/share/route/{rid}/link").status_code == 401
