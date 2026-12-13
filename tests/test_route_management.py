"""Route management: accounts, the library, versions, clubs, events and event printing.

Run from the repository root:  python -m pytest tests
"""
import io
import re

import pytest

from examples import DRIVE, SAMPLE, SIMPLE

PDF = b"%PDF-"


def one_page_pdf():
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, "General instructions")
    c.showPage()
    c.save()
    return buf.getvalue()


def make_route(cl, name="Autumn Classic", text=SAMPLE, kind="tsd", **extra):
    data = {"title": name, "data": text, "kind": kind, "visibility": "private", "action": "save"}
    data.update(extra)
    r = cl.post("/routes/new", data)
    assert r.status_code == 302, r.data
    return int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))


def row(app, sql, *args):
    import db
    with app.app_context():
        return db.one(sql, *args)


# ---------------------------------------------------------------- accounts

def test_signup_verify_login_logout(app, client):
    bob = client().signup("Bob", "bob@example.com", verify=False)
    assert row(app, "SELECT email_verified_at FROM users WHERE email = 'bob@example.com'")[0] is None
    assert b"Confirm your email" in bob.get("/dashboard").data
    link = re.search(r"http://localhost(/verify/\S+)", app.extensions["outbox"][-1]["body"]).group(1)
    bob.get(link)
    assert row(app, "SELECT email_verified_at FROM users WHERE email = 'bob@example.com'")[0] is not None
    bob.logout()
    assert bob.get("/dashboard").status_code == 302
    assert bob.login("bob@example.com", "wrong").status_code == 401
    assert bob.login("bob@example.com").status_code == 302
    assert bob.get("/dashboard").status_code == 200


def test_signup_problems(client):
    c = client()
    r = c.post("/signup", {"name": "", "email": "nope", "password": "short"})
    assert r.status_code == 400
    assert b"valid email" in r.data and b"at least 8" in r.data and b"Tick the box" in r.data
    c.signup("Bob", "bob@example.com")
    r = client().post("/signup", {"name": "B", "email": "BOB@example.com", "password": "password123", "terms": "1"})
    assert b"already has an account" in r.data


def test_password_reset_once(app, client):
    client().signup("Bob", "bob@example.com")
    c = client()
    c.post("/forgot", {"email": "bob@example.com"})
    link = re.search(r"http://localhost(/reset/\S+)", app.extensions["outbox"][-1]["body"]).group(1)
    assert c.post(link, {"password": "newpassword1"}).status_code == 302
    c.logout()
    assert c.login("bob@example.com", "newpassword1").status_code == 302
    assert b"already been used" in client().get(link, follow_redirects=True).data
    assert client().post("/forgot", {"email": "nobody@example.com"}).status_code == 302   # no hint


def test_csrf_required_but_not_for_sheets(client):
    c = client().signup("Bob", "bob@example.com")
    assert c.post("/routes/new", {"title": "X", "data": SIMPLE}, csrf=False).status_code == 400
    anon = client()
    assert anon.post("/generate", {"data": SIMPLE}, csrf=False).status_code == 200
    assert anon.post("/pdf", {"data": SIMPLE}, csrf=False).data.startswith(PDF)
    assert anon.post("/export", {"data": SIMPLE}, csrf=False).status_code == 200


def test_next_redirect_only_on_site(client):
    c = client().signup("Bob", "bob@example.com")
    c.logout()
    r = c.post("/login", {"email": "bob@example.com", "password": "password123", "next": "https://evil.example/"})
    assert r.headers["Location"].endswith("/dashboard")


# ---------------------------------------------------------------- routes and the library

def test_route_stats_and_saved_text(app, client):
    c = client().signup("Bob", "bob@example.com")
    rid = make_route(c, description="A first rally", area_towns="Placerville", tags="Scenic, scenic, night")
    v = row(app, "SELECT * FROM route_versions WHERE route_id = ?", rid)
    assert v["text"].startswith("Type: TSD rally\nTitle: Autumn Classic\n\n[ODOMETER CHECK]")
    assert v["distance_mi"] == 28.0          # 3.00 odometer check + 25.00 from the out point
    assert v["n_checkpoints"] == 2 and v["n_transit"] == 2 and v["n_instructions"] > 10
    assert v["perfect_time_s"] > 0
    assert row(app, "SELECT tags FROM routes")["tags"] == "scenic, night"
    page = c.get(f"/routes/{rid}/edit").data
    assert b"[ODOMETER CHECK]" in page and b"Title: Autumn" not in page   # the text box has no header lines


def test_drive_route_stats(app, client):
    c = client().signup("Bob", "bob@example.com")
    rid = make_route(c, "Fall Colors", DRIVE, kind="drive")
    v = row(app, "SELECT * FROM route_versions WHERE route_id = ?", rid)
    assert v["text"].startswith("Type: Group drive")
    assert v["distance_mi"] == pytest.approx(41.35) and v["perfect_time_s"] is None
    r = client().get(f"/routes/{rid}")
    assert r.status_code == 302     # private: sign in first


def test_visibility_and_search(app, client):
    bob = client().signup("Bob", "bob@example.com")
    pub = make_route(bob, "Public Loop", SIMPLE, visibility="public", area_counties="El Dorado")
    priv = make_route(bob, "Secret Night", SIMPLE)
    later = make_route(bob, "Future Rally", SIMPLE, visibility="public_after", public_after="2999-01-01")
    past = make_route(bob, "Last Year", SIMPLE, visibility="public_after", public_after="2000-01-01")
    anon = client()
    cy = client().signup("Cy", "cy@example.com")     # signed in, no club: sees what anyone may see
    page = cy.get("/").data
    assert b"Public Loop" in page and b"Last Year" in page
    assert b"Secret Night" not in page and b"Future Rally" not in page
    assert b"Public Loop" not in anon.get("/?q=").data   # visitors' library: group drives only
    assert anon.get(f"/routes/{pub}").status_code == 200
    assert anon.get(f"/routes/{priv}").status_code == 302
    assert anon.get(f"/routes/{later}").status_code == 302
    sue = client().signup("Sue", "sue@example.com")
    assert sue.get(f"/routes/{priv}").status_code == 404
    assert b"Public Loop" in cy.get("/?area=dorado").data
    assert b"Public Loop" not in cy.get("/?area=placer").data
    assert b"Public Loop" in cy.get("/?q=County+Rd").data          # words in the route text
    # the route type filter, sent with the rest of the filter form, stays on the library
    form = "q=&sort=&area=&min_mi=&max_mi=&tag="
    r = cy.get("/?" + form + "&type=drive")
    assert r.status_code == 200 and b"Route library" in r.data and b"Public Loop" not in r.data
    r = cy.get("/?" + form + "&type=tsd")
    assert r.status_code == 200 and b"Public Loop" in r.data
    assert cy.get("/?type=drive").status_code == 200
    # older links into the editor still work
    assert cy.get("/?kind=drive").headers["Location"].endswith("/editor?kind=drive")
    assert cy.get("/?example=simple").headers["Location"].endswith("/editor?example=simple")
    assert b"Secret Night" in bob.get("/?scope=mine").data


def test_unverified_cannot_publish(app, client):
    c = client().signup("Bob", "bob@example.com", verify=False)
    rid = make_route(c, "Loop", SIMPLE, visibility="public")
    assert row(app, "SELECT visibility FROM routes WHERE id = ?", rid)["visibility"] == "private"


def test_downloads(app, client):
    c = client().signup("Bob", "bob@example.com")
    rid = make_route(c, visibility="public")
    anon = client()                                     # visitors: the participant sheet only (plans.py)
    assert anon.get(f"/routes/{rid}/download/participant.pdf").data.startswith(PDF)
    for fmt in ("txt", "csv", "sheet", "master.pdf", "measure.pdf", "checkpoints"):
        assert anon.get(f"/routes/{rid}/download/{fmt}").status_code == 403, fmt
    anon = c                                            # the route's owner gets everything
    txt = anon.get(f"/routes/{rid}/download/txt")
    assert txt.data.decode().startswith("Type: TSD rally\nTitle: Autumn Classic")
    csv_text = anon.get(f"/routes/{rid}/download/csv").data.decode("utf-8-sig")
    assert csv_text.startswith("Type,TSD rally\r\nTitle,Autumn Classic\r\nMileage,Instruction,Speed,Pause,Suffix,General,Position\r\n")
    assert "[ODOMETER CHECK]" in csv_text
    assert b"=" in anon.get(f"/routes/{rid}/download/sheet").data      # formulas
    for m in ("participant", "master", "measure"):
        r = anon.get(f"/routes/{rid}/download/{m}.pdf")
        assert r.status_code == 200 and r.data.startswith(PDF), m


def test_csv_download_reloads_to_same_route(app, client):
    """The CSV the route page downloads has the editor's CSV layout: parse it back the way the
    editor's Load file does (header rows skipped) and the route lines match."""
    import csv
    import routeinfo
    c = client().signup("Bob", "bob@example.com")
    rid = make_route(c, visibility="public")
    rows = list(csv.reader(io.StringIO(c.get(f"/routes/{rid}/download/csv").data.decode("utf-8-sig"))))
    lines = []
    for cells in rows[3:]:
        while cells and cells[-1] == "":
            cells.pop()
        lines.append(" | ".join(x.replace("\n", "\\n") for x in cells) if cells else "")
    original = [l.strip() for l in routeinfo.body(SAMPLE).splitlines() if l.strip()]
    got = [l for l in lines if l]
    norm = lambda l: re.sub(r"\s*\|\s*", "|", l).rstrip("|")
    assert [norm(l) for l in got] == [norm(l) for l in original]


def test_versions_and_events_keep_their_version(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", SIMPLE)
    bob.post(f"/routes/{rid}/save", {"title": "Loop", "data": SIMPLE + "13.00 | Extra line\n"})
    assert row(app, "SELECT COUNT(*) n FROM route_versions WHERE route_id = ?", rid)["n"] == 1   # updated in place
    bob.post(f"/routes/{rid}/save", {"title": "Loop", "data": SIMPLE, "action": "new_version", "note": "Remeasured"})
    assert row(app, "SELECT number, note FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")["number"] == 2
    # an event on version 2, then a change: version 3 is made and the event stays on 2
    make_club("Example SCC", "bob@example.com")
    club = row(app, "SELECT id FROM clubs")["id"]
    bob.post("/events/new", {"club_id": club, "route_id": rid, "title": "Practice"})
    v2 = row(app, "SELECT route_version_id FROM events")["route_version_id"]
    bob.post(f"/routes/{rid}/save", {"title": "Loop", "data": SIMPLE + "14.00 | Later change\n"})
    assert row(app, "SELECT number FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")["number"] == 3
    assert row(app, "SELECT route_version_id FROM events")["route_version_id"] == v2
    eid = row(app, "SELECT id FROM events")["id"]
    assert b"Version 3 is available" in bob.get(f"/events/{eid}").data
    bob.post(f"/events/{eid}/route", {"action": "latest"})
    assert row(app, "SELECT v.number FROM events e JOIN route_versions v ON v.id = e.route_version_id")["number"] == 3
    # restore v1 as v4
    bob.post(f"/routes/{rid}/v/1/restore")
    assert row(app, "SELECT number, note FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")["note"] \
        == "Restored from version 1"


def test_copy_keeps_author_and_link(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Old Rally", SIMPLE, visibility="public", author_name="J. Founder",
                     attribution_note="First run in 1998")
    sue = client().signup("Sue", "sue@example.com")
    r = sue.post(f"/routes/{rid}/copy")
    new = int(re.search(r"/routes/(\d+)/edit", r.headers["Location"]).group(1))
    c = row(app, "SELECT * FROM routes WHERE id = ?", new)
    assert c["author_name"] == "J. Founder" and c["copied_from_id"] == rid and c["visibility"] == "private"
    page = bob.get(f"/routes/{rid}").data                           # the author shows in its editors' Details
    assert b"J. Founder" in page and b"J. Founder" not in client().get(f"/routes/{rid}").data


def test_edit_requests_and_editors(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", SIMPLE, visibility="public")
    sue = client().signup("Sue", "sue@example.com")
    assert sue.get(f"/routes/{rid}/edit").status_code == 403
    sue.post(f"/routes/{rid}/request-edit")
    q = row(app, "SELECT id FROM access_requests")["id"]
    assert b"asked to edit" in bob.get("/dashboard").data
    assert sue.post(f"/requests/{q}", {"decision": "allow"}).status_code == 403
    bob.post(f"/requests/{q}", {"decision": "allow"})
    assert sue.get(f"/routes/{rid}/edit").status_code == 200
    # editors can edit the text but not change who can see it
    sue.post(f"/routes/{rid}/save", {"title": "Loop", "data": SIMPLE, "visibility": "private"})
    assert row(app, "SELECT visibility FROM routes")["visibility"] == "public"
    bob.post(f"/routes/{rid}/editors", {"remove": row(app, "SELECT id FROM users WHERE name='Sue'")["id"]})
    assert sue.get(f"/routes/{rid}/edit").status_code == 403


def test_import_from_library_endpoint(client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", SIMPLE, author_name="J. Founder")
    j = bob.get(f"/routes/{rid}/text").get_json()
    assert j["name"] == "Loop" and j["author"] == "J. Founder" and not j["text"].startswith("Type:")
    assert client().get(f"/routes/{rid}/text").status_code == 302


def test_delete_route_only_without_events(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", SIMPLE)
    make_club("Example SCC", "bob@example.com")
    bob.post("/events/new", {"club_id": 1, "route_id": rid})
    bob.post(f"/routes/{rid}/delete")
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 1
    eid = row(app, "SELECT id FROM events")["id"]
    bob.post(f"/events/{eid}/delete")
    bob.post(f"/routes/{rid}/delete")
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 0


# ---------------------------------------------------------------- clubs

def test_club_roles_and_club_routes(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com", "Sacramento")
    slug = row(app, "SELECT slug FROM clubs")["slug"]
    sue = client().signup("Sue", "sue@example.com")
    sue.post(f"/clubs/{slug}/join")
    sue_id = row(app, "SELECT id FROM users WHERE name = 'Sue'")["id"]
    rid = make_route(bob, "Club Night", SIMPLE, visibility="club", owner_club_id="1")
    assert sue.get(f"/routes/{rid}").status_code == 404                       # pending: not yet a member
    assert sue.post(f"/clubs/{slug}/members", {"user_id": sue_id, "action": "approve"}).status_code == 403
    bob.post(f"/clubs/{slug}/members", {"user_id": sue_id, "action": "approve"})
    assert sue.get(f"/routes/{rid}").status_code == 200                       # member: sees club routes
    assert sue.get(f"/routes/{rid}/edit").status_code == 403                  # but can't edit them
    assert b"Club Night" in sue.get("/").data
    assert b"Club Night" not in client().get("/").data
    bob.post(f"/clubs/{slug}/members", {"user_id": sue_id, "action": "role", "role": "organizer"})
    assert sue.get(f"/routes/{rid}/edit").status_code == 200                  # organizer: edits club routes
    # the last admin can't step down or leave
    bob_id = row(app, "SELECT id FROM users WHERE name = 'Bob'")["id"]
    bob.post(f"/clubs/{slug}/members", {"user_id": bob_id, "action": "role", "role": "member"})
    assert row(app, "SELECT role FROM club_members WHERE user_id = ?", bob_id)["role"] == "admin"


def test_general_instructions_limit_and_archiving(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    slug = row(app, "SELECT slug FROM clubs")["slug"]
    pdf = one_page_pdf()
    for i in range(6):
        bob.post(f"/clubs/{slug}/documents", {"action": "upload", "name": f"GI {i}", "file": (io.BytesIO(pdf), "gi.pdf")},
                 content_type="multipart/form-data")
    assert row(app, "SELECT COUNT(*) n FROM documents WHERE archived = 0")["n"] == 5
    assert row(app, "SELECT name FROM documents WHERE is_default = 1")["name"] == "GI 0"
    r = bob.post(f"/clubs/{slug}/documents", {"action": "upload", "name": "Bad", "file": (io.BytesIO(b"hello"), "x.pdf")},
                 content_type="multipart/form-data", follow_redirects=True)
    assert b"keeps up to 5" in r.data
    first = row(app, "SELECT id FROM documents WHERE name = 'GI 0'")["id"]
    bob.post(f"/clubs/{slug}/documents", {"action": "replace", "doc_id": first, "file": (io.BytesIO(pdf), "new.pdf")},
             content_type="multipart/form-data")
    assert row(app, "SELECT archived FROM documents WHERE id = ?", first)["archived"] == 1
    assert row(app, "SELECT COUNT(*) n FROM documents WHERE name = 'GI 0' AND archived = 0 AND is_default = 1")["n"] == 1
    assert bob.get(f"/documents/{first}.pdf").data.startswith(PDF)
    assert client().signup("Sue", "sue@example.com").get(f"/documents/{first}.pdf").status_code == 404


# ---------------------------------------------------------------- events

@pytest.fixture()
def event_setup(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    slug = row(app, "SELECT slug FROM clubs")["slug"]
    bob.post(f"/clubs/{slug}/documents", {"action": "upload", "name": "Club GI", "file": (io.BytesIO(one_page_pdf()), "gi.pdf")},
             content_type="multipart/form-data")
    rid = make_route(bob, "Autumn Classic", SAMPLE, visibility="public_after")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Practice Night", "event_date": "2030-12-06",
                             "car_count": "3"})
    eid = row(app, "SELECT id FROM events")["id"]
    return bob, slug, rid, eid


def test_only_organizers_create_events(app, client, event_setup):
    bob, slug, rid, eid = event_setup
    sue = client().signup("Sue", "sue@example.com")
    sue.post("/events/new", {"club_id": 1, "route_id": rid})
    assert row(app, "SELECT COUNT(*) n FROM events")["n"] == 1
    assert sue.get(f"/events/{eid}").status_code == 404          # events are never public
    assert client().get(f"/events/{eid}").status_code == 302


def test_event_defaults_and_public_after(app, event_setup):
    bob, slug, rid, eid = event_setup
    import db
    with app.app_context():
        docs = {d["kind"]: d for d in db.all("SELECT * FROM event_documents WHERE event_id = ? ORDER BY position", eid)}
    assert list(docs) == ["cover", "general_instructions", "participant", "master", "measure", "info"]
    assert docs["general_instructions"]["document_id"] is not None and docs["general_instructions"]["include"] == 1
    assert docs["participant"]["copies"] == 3 and docs["measure"]["include"] == 0
    assert row(app, "SELECT public_after FROM routes")["public_after"] == "2030-12-07"
    bob.post(f"/events/{eid}/details", {"title": "Practice Night", "event_date": "2031-01-10", "status": "scheduled"})
    assert row(app, "SELECT public_after FROM routes")["public_after"] == "2031-01-11"


def test_event_printing(app, client, event_setup):
    from pypdf import PdfReader
    bob, slug, rid, eid = event_setup
    page = bob.get(f"/events/{eid}").data
    assert b"Print for the event" in page and b"Club GI" in page
    form = {"action": "save", "include_cover": "1", "copies_cover": "2", "cover_text": "Welcome!\n\n- Bring a pencil",
            "supplemental_text": "Speeds are in mph.", "include_general_instructions": "1", "copies_general_instructions": "1",
            "gi_doc": row(app, "SELECT id FROM documents")["id"], "include_participant": "1", "copies_participant": "3",
            "include_master": "1", "copies_master": "1", "master_car": "4", "copies_measure": "1"}
    bob.post(f"/events/{eid}/print-list", form)
    cover = bob.get(f"/events/{eid}/doc/cover/print").data
    assert b"Welcome!" in cover and b"Supplemental instructions" in cover and b"Practice Night" in cover
    master = bob.get(f"/events/{eid}/doc/master/print").data
    assert b"car number 4" in master and b"Practice Night" in master
    pages = {k: len(PdfReader(io.BytesIO(bob.get(f"/events/{eid}/doc/{k}.pdf").data)).pages)
             for k in ("cover", "general_instructions", "participant", "master")}
    r = bob.post(f"/events/{eid}/print-list", dict(form, action="packet"))
    assert r.mimetype == "application/pdf"
    want = pages["cover"] * 2 + pages["general_instructions"] + pages["participant"] * 3 + pages["master"]
    assert len(PdfReader(io.BytesIO(r.data)).pages) == want
    # a helper can view and print, but not change anything
    sue = client().signup("Sue", "sue@example.com")
    bob.post(f"/events/{eid}/organizers", {"email": "sue@example.com", "role": "helper"})
    assert sue.get(f"/events/{eid}").status_code == 404                   # helpers don't see a draft
    from conftest import set_stage
    set_stage(bob, eid, "open")
    page = sue.get(f"/events/{eid}")
    assert page.status_code == 200 and b"open to you when the event is active" in page.data
    assert sue.get(f"/events/{eid}/packet.pdf").status_code == 404        # nor its sheets before it's active
    set_stage(bob, eid, "active")
    assert sue.get(f"/events/{eid}/packet.pdf").data.startswith(PDF)
    assert sue.post(f"/events/{eid}/details", {"title": "Hacked"}).status_code == 403
    assert sue.get(f"/events/{eid}/doc/general_instructions.pdf").data.startswith(PDF)


def test_event_uploads(app, client, event_setup):
    bob, slug, rid, eid = event_setup
    pdf = one_page_pdf()
    bob.post(f"/events/{eid}/upload", {"target": "cover", "file": (io.BytesIO(pdf), "cover.pdf")},
             content_type="multipart/form-data")
    assert bob.get(f"/events/{eid}/doc/cover.pdf").data == pdf
    bob.post(f"/events/{eid}/upload", {"target": "cover", "action": "remove"})
    assert bob.get(f"/events/{eid}/doc/cover.pdf").data != pdf
    bob.post(f"/events/{eid}/upload", {"target": "general_instructions", "file": (io.BytesIO(pdf), "Our GI.pdf")},
             content_type="multipart/form-data")
    assert b"Our GI (this event only)" in bob.get(f"/events/{eid}").data
    # the club replaces its version: the event still offers what it used
    bob.post(f"/events/{eid}/print-list", {"action": "save", "gi_doc": row(app, "SELECT id FROM documents WHERE name='Club GI'")["id"],
                                           "include_general_instructions": "1"})
    old = row(app, "SELECT id FROM documents WHERE name='Club GI'")["id"]
    bob.post(f"/clubs/{slug}/documents", {"action": "replace", "doc_id": old, "file": (io.BytesIO(pdf), "v2.pdf")},
             content_type="multipart/form-data")
    assert b"(replaced at the club)" in bob.get(f"/events/{eid}").data
    assert row(app, "SELECT document_id FROM event_documents WHERE kind = 'general_instructions'")["document_id"] == old


def test_drive_event_has_no_master_sheet(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive")
    bob.post("/events/new", {"club_id": 1, "route_id": rid})
    kinds = row(app, "SELECT group_concat(kind) AS k FROM event_documents")["k"]
    assert "master" not in kinds
    eid = row(app, "SELECT id FROM events")["id"]
    assert b"Driver sheets" in bob.get(f"/events/{eid}").data
    assert bob.get(f"/events/{eid}/doc/participant.pdf").data.startswith(PDF)


def test_pages_render(app, client, event_setup):
    bob, slug, rid, eid = event_setup
    for url in ("/", "/dashboard", f"/routes/{rid}", f"/routes/{rid}/edit", f"/routes/{rid}/v/1", f"/clubs/{slug}",
                f"/events/{eid}", "/routes/new", "/routes/new?kind=drive", "/routes/new?example=drive", "/editor",
                "/tutorial"):
        assert bob.get(url).status_code == 200, url
    anon = client()
    for url in ("/", "/login", "/login?tab=signup", "/forgot", f"/clubs/{slug}"):
        assert anon.get(url).status_code == 200, url
    assert anon.get("/editor").status_code == 302              # the editor is for members


def test_save_from_scratch_editor(app, client):
    bob = client().signup("Bob", "bob@example.com")
    r = bob.post("/routes/new", {"title": "From the old page", "data": "Title: Ignored\n\n" + SIMPLE, "kind": "tsd",
                                 "subtitle": "x"})
    assert r.status_code == 302
    v = row(app, "SELECT text FROM route_versions")["text"]
    assert v.startswith("Type: TSD rally\nTitle: From the old page\n\n0.00 | START")


# ---------------------------------------------------------------- email settings

def test_mail_failure_is_reported(app, client):
    app.config.update(MAIL_SERVER="127.0.0.1", MAIL_PORT=1)      # nothing listens there
    c = client()
    r = c.post("/signup", {"name": "Bob", "email": "bob@example.com", "password": "password123", "terms": "1"},
               follow_redirects=True)
    assert b"couldn&#39;t send the email" in r.data and b"127.0.0.1:1" in r.data
    r = c.post("/verify", follow_redirects=True)
    assert b"couldn&#39;t send the confirmation email" in r.data and b"127.0.0.1:1" in r.data
    assert b"Send the email again" in c.get("/routes/new").data      # the notice is on every page
    assert b"Send the email again" in c.get("/editor").data


def test_relay_without_tls_or_login(app, client, monkeypatch):
    """GoDaddy's hosting relay: localhost:25, no STARTTLS, no login."""
    import auth
    calls, sent = [], []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls.append(("connect", host, port))
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def starttls(self):
            calls.append(("starttls",))
        def login(self, *a):
            calls.append(("login",))
        def send_message(self, msg):
            calls.append(("send", msg["From"], msg["To"]))
            sent.append(msg)

    monkeypatch.setattr(auth.smtplib, "SMTP", FakeSMTP)
    app.config.update(MAIL_SERVER="localhost", MAIL_PORT=25, MAIL_TLS=False, MAIL_USERNAME="",
                      MAIL_FROM="Car Rallys <noreply@example.org>")
    c = client()
    r = c.post("/signup", {"name": "Bob", "email": "bob@example.com", "password": "password123", "terms": "1"},
               follow_redirects=True)
    assert b"We&#39;ve sent you an email" in r.data
    assert calls == [("connect", "localhost", 25), ("send", "Car Rallys <noreply@example.org>", "bob@example.com")]
    # spam filters expect these; a message without them looks hand-made
    assert sent[0]["Date"] and sent[0]["Message-ID"].endswith("@example.org>") and sent[0]["Reply-To"] is None



# ---------------------------------------------------------------- description and additional information

INFO = "**Answers**\n\n- 1. The red barn\n- 2. *Seven* cows"


def test_description_markup_and_additional_information(app, client):
    from pypdf import PdfReader
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Quiz Drive", DRIVE, kind="drive", visibility="public",
                     description="A **scenic** drive.\n\n- Lunch stop\n- Two regroups", extra_info=INFO)
    v = row(app, "SELECT extra_info FROM route_versions WHERE route_id = ?", rid)
    assert v["extra_info"] == INFO
    page = client().get(f"/routes/{rid}").data
    assert b"<strong>scenic</strong>" in page and b"<li>Lunch stop</li>" in page     # description formatted
    assert b"<em>Seven</em> cows" not in page                       # visitors: the description only
    assert b"Additional information" in bob.get(f"/routes/{rid}").data and b"<em>Seven</em> cows" in bob.get(f"/routes/{rid}").data
    assert b'value="info"' in client().get(f"/routes/{rid}/print").data      # it prints as its own sheet
    assert "A scenic drive. · Lunch stop · Two regroups" in client().get("/").data.decode()   # library: plain summary
    # the sheet: on the route page, from the editor's form, and as a PDF
    r = client().post("/generate", {"mode": "info", "title": "Quiz Drive", "extra_info": INFO}, csrf=False)
    assert b"Additional Information" in r.data and b"<em>Seven</em> cows" in r.data
    pdf = client().get(f"/routes/{rid}/download/info.pdf").data
    assert "The red barn" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    # the editor shows it, and a change to it alone is saved
    assert b"The red barn" in bob.get(f"/routes/{rid}/edit").data
    body = row(app, "SELECT text FROM route_versions WHERE route_id = ?", rid)["text"]
    import routeinfo
    bob.post(f"/routes/{rid}/save", {"title": "Quiz Drive", "data": routeinfo.body(body), "extra_info": "Changed"})
    assert row(app, "SELECT extra_info FROM route_versions WHERE route_id = ?", rid)["extra_info"] == "Changed"
    # a form without the box (the editor without an account) doesn't wipe it
    bob.post(f"/routes/{rid}/save", {"title": "Quiz Drive", "data": routeinfo.body(body)})
    assert row(app, "SELECT extra_info FROM route_versions WHERE route_id = ?", rid)["extra_info"] == "Changed"


def test_additional_information_on_the_event(app, client, make_club):
    from pypdf import PdfReader
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Quiz Drive", DRIVE, kind="drive", extra_info=INFO)
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Quiz Night"})
    eid = row(app, "SELECT id FROM events")["id"]
    assert row(app, "SELECT include FROM event_documents WHERE kind = 'info'")["include"] == 0
    assert b"question answers" in bob.get(f"/events/{eid}").data
    pdf = bob.get(f"/events/{eid}/doc/info.pdf").data
    assert "Quiz Night" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    # an event made before the item existed gets it
    import db
    with app.app_context():
        db.run("DELETE FROM event_documents WHERE kind = 'info'")
    assert b"Additional information" in bob.get(f"/events/{eid}").data
    # included in the one-PDF packet; skipped (not an empty page) when the route has none
    bob.post(f"/events/{eid}/print-list", {"action": "save", "include_info": "1", "copies_info": "2"})
    packet = bob.get(f"/events/{eid}/packet.pdf").data
    texts = [p.extract_text() for p in PdfReader(io.BytesIO(packet)).pages]
    assert sum("Seven cows" in t for t in texts) == 2



def test_distance_and_driving_time_in_route_details(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", "[ROUTE]\n| Left at the oak\n| Right at the barn\n", kind="drive", visibility="public",
                     distance="23.4", driving_time="1:15")
    assert dict(row(app, "SELECT distance, driving_time_s FROM routes")) == {"distance": 23.4, "driving_time_s": 4500}
    page = bob.get(f"/routes/{rid}/edit").data
    assert b'inputmode="decimal" value="23.4"' in page and b'value="1:15"' in page
    lib = client().get("/").data
    assert b"23 mi" in lib                                          # the list rounds to whole miles
    assert b"1 h 15 min" in client().get(f"/routes/{rid}").data     # the time is on the route page
    assert b"Loop" in client().get("/?min_mi=20&max_mi=25").data and b"Loop" not in client().get("/?max_mi=10").data
    assert b"Loop" in client().get("/?time=1to2").data
    # bad input is reported and left blank
    r = bob.post(f"/routes/{rid}/save", {"title": "Loop", "data": "[ROUTE]\n| Left\n", "distance": "far", "driving_time": "soon"},
                 follow_redirects=True)
    assert b"isn&#39;t a number of miles" in r.data and b"couldn&#39;t be read" in r.data
    assert dict(row(app, "SELECT distance, driving_time_s FROM routes")) == {"distance": None, "driving_time_s": None}
    # a TSD route: the worked-out values are the hints
    t = make_route(bob, "Rally", SIMPLE, distance="", driving_time="")
    page = bob.get(f"/routes/{t}/edit").data
    assert b"Leave blank to use 12.00" in page and b"perfect time of the timed sections (0:" in page


def test_dashboard_sorting_is_remembered(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    a = make_route(bob, "Alpha", SIMPLE, distance="30")
    b = make_route(bob, "Bravo", SIMPLE, distance="10")
    make_route(bob, "Charlie", SIMPLE)                       # no distance entered: 12.00 from the mileages
    for title, day, rid in (("Spring", "2027-04-01", a), ("Autumn", "2026-10-01", b), ("Undated", "", a)):
        bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": title, "event_date": day})

    def order(page, names):
        text = page.decode()
        return sorted(names, key=lambda n: text.index(f"<strong>{n}</strong>"))

    events, routes = ["Spring", "Autumn", "Undated"], ["Alpha", "Bravo", "Charlie"]
    page = bob.get("/dashboard").data                        # defaults: newest event first, last updated route first
    assert order(page, events) == ["Spring", "Autumn", "Undated"]
    assert b'aria-sort="descending"' in page
    page = bob.get("/dashboard?events_sort=title&events_dir=asc").data
    assert order(page, events) == ["Autumn", "Spring", "Undated"]
    page = bob.get("/dashboard?routes_sort=miles&routes_dir=desc").data
    assert order(page, routes) == ["Alpha", "Charlie", "Bravo"]
    assert order(page, events) == ["Autumn", "Spring", "Undated"]   # the other table keeps its sort
    # the header link flips the direction
    assert b"routes_sort=miles&amp;routes_dir=asc#my-routes" in page
    # remembered after signing out and in again, and per user
    bob.logout()
    bob.login("bob@example.com")
    page = bob.get("/dashboard").data
    assert order(page, routes) == ["Alpha", "Charlie", "Bravo"] and order(page, events) == ["Autumn", "Spring", "Undated"]
    sue = client().signup("Sue", "sue@example.com")
    assert "routes_sort" not in row(app, "SELECT prefs FROM users WHERE email = 'sue@example.com'")["prefs"]
    # nonsense is ignored
    assert bob.get("/dashboard?routes_sort=evil&routes_dir=up").status_code == 200
    assert order(bob.get("/dashboard").data, routes) == ["Alpha", "Charlie", "Bravo"]


def test_car_count_updates_per_car_copies(app, event_setup):
    bob, slug, rid, eid = event_setup
    copies = lambda: {d["kind"]: d["copies"] for d in
                      app_rows(app, "SELECT kind, copies FROM event_documents WHERE event_id = ?", eid)}
    assert copies()["participant"] == 3 and copies()["cover"] == 3
    import db
    with app.app_context():
        db.run("UPDATE event_documents SET copies = 5 WHERE event_id = ? AND kind = 'cover'", eid)
    r = bob.post(f"/events/{eid}/details", {"title": "Practice Night", "event_date": "2030-12-06", "car_count": "12"})
    assert r.status_code == 302
    got = copies()
    assert got["participant"] == 12 and got["general_instructions"] == 12
    assert got["cover"] == 5 and got["master"] == 1          # set by hand, and once per event, stay as they were
    assert "Copies of 2 print list items changed to 12." in bob.get(f"/events/{eid}").data.decode()
    bob.post(f"/events/{eid}/details", {"title": "Practice Night", "event_date": "2030-12-06"})
    assert copies()["participant"] == 12                     # no car_count field: nothing changes


def app_rows(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)
