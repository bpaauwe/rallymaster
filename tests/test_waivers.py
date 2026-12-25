"""Waivers, phase 2 of event registration (waivers.py)."""
import pytest

from conftest import set_stage
from test_registration import _all, club_event, entry, setup, slug_of  # noqa: F401  (fixture)
from test_route_management import row

ADULT = "# Participant release\n\nI ride in **{event}** on {date} at my own risk.\n\n- I release {club}\n- I carry insurance"
MINOR = "I am the parent or guardian of {child} (age {age}) and agree that {child} may ride in {event}."


def make_waivers(bob, app):
    bob.post("/clubs/gold-country-rc/waivers", {"name": "Participant release", "kind": "adult", "body": ADULT})
    bob.post("/clubs/gold-country-rc/waivers", {"name": "Minor release", "kind": "minor", "body": MINOR,
                                                 "ask_relationship": "1"})
    return [r["id"] for r in _all(app, "SELECT id FROM waivers ORDER BY id")]


@pytest.fixture()
def signing(app, client, club_event):
    """Club waivers on Bob's event, and Jordan's car registered (Jordan, Casey, Maya 12)."""
    bob, eid = club_event
    aw, mw = make_waivers(bob, app)
    setup(bob, eid, waiver_id=str(aw), minor_waiver_id=str(mw))
    slug = slug_of(app, eid)
    v = client()
    app.extensions["outbox"].clear()
    r = v.post(f"/e/{slug}/register", entry())
    return bob, eid, v, r


def test_club_admin_keeps_waivers_with_versions(app, client, club_event):
    bob, eid = club_event
    page = bob.get("/clubs/gold-country-rc").get_data(as_text=True)
    assert "The club&#39;s waivers" in page or "The club's waivers" in page
    aw, mw = make_waivers(bob, app)
    page = bob.get(f"/clubs/gold-country-rc/waivers?w={aw}").get_data(as_text=True)
    assert "<h3>Participant release</h3>" in page and "<b>[the event]</b>" in page and "<li>I release Gold Country RC</li>" in page
    bob.post(f"/clubs/gold-country-rc/waivers?w={aw}", {"name": "Participant release", "kind": "adult", "body": ADULT + "\n\nMore."})
    assert row(app, "SELECT COUNT(*) AS n FROM waiver_versions WHERE waiver_id = ?", aw)["n"] == 2
    bob.post(f"/clubs/gold-country-rc/waivers?w={aw}", {"name": "Participant release", "kind": "adult", "body": ADULT + "\n\nMore."})
    assert row(app, "SELECT COUNT(*) AS n FROM waiver_versions WHERE waiver_id = ?", aw)["n"] == 2   # unchanged words
    eve = client().signup("Eve", "eve@example.com")
    assert eve.get("/clubs/gold-country-rc/waivers").status_code == 403


def test_registering_leads_to_signing(app, signing):
    bob, eid, v, r = signing
    assert "/sign" in r.headers["Location"]
    page = v.get(r.headers["Location"]).get_data(as_text=True)
    assert "Gold Country Classic" in page and "Maya (12)" in page and "age 12" in page
    # Casey (another adult) is emailed her own link
    mails = app.extensions["outbox"]
    casey = next(m for m in mails if m["to"] == "casey@example.com")
    assert "/sign/" in casey["body"]
    jordan = next(m for m in mails if m["to"] == "jordan@example.com" and "registered" in m["subject"])
    assert "Releases still to sign" in jordan["body"]


def test_sign_for_self_and_child(app, signing):
    bob, eid, v, r = signing
    code = row(app, "SELECT code FROM registrations")["code"]
    ppl = {p["name"]: p["id"] for p in _all(app, "SELECT * FROM registrants")}
    jk, mk = f"a{ppl['Jordan Lee']}", f"m{ppl['Maya']}"
    app.extensions["outbox"].clear()
    bad = v.post(f"/r/{code}/sign", {f"{jk}_name": "Someone Else", f"{jk}_agree": "1"})
    assert bad.status_code == 400 and b"Type the name as registered" in bad.data
    bad = v.post(f"/r/{code}/sign", {f"{jk}_name": "Jordan Lee"})
    assert bad.status_code == 400 and b"Tick the box" in bad.data
    bad = v.post(f"/r/{code}/sign", {f"{mk}_name": "Jordan Lee", f"{mk}_agree": "1", f"{mk}_guardian": ppl["Jordan Lee"]})
    assert bad.status_code == 400 and b"related to Maya" in bad.data
    ok = v.post(f"/r/{code}/sign", {f"{jk}_name": "jordan lee", f"{jk}_agree": "1",
                                    f"{mk}_name": "Jordan Lee", f"{mk}_agree": "1", f"{mk}_guardian": ppl["Jordan Lee"],
                                    f"{mk}_rel": "Parent"})
    assert ok.status_code == 302
    sigs = _all(app, "SELECT * FROM signatures ORDER BY id")
    assert len(sigs) == 2
    assert "ride in **Gold Country Classic** on" in sigs[0]["text"] and "{event}" not in sigs[0]["text"]
    assert sigs[1]["for_name"] == "Maya" and sigs[1]["for_age"] == 12 and sigs[1]["relationship"] == "Parent"
    assert "guardian of Maya (age 12)" in sigs[1]["text"] and len(sigs[1]["text_sha256"]) == 64
    pdfs = [m for m in app.extensions["outbox"] if m["attachments"]]
    assert len(pdfs) == 2 and pdfs[0]["attachments"][0].endswith(".pdf")
    mine = v.get(f"/r/{code}").get_data(as_text=True)
    assert "2 of 3 signed" in mine and "Send again" in mine
    pdf = v.get(f"/signatures/{sigs[0]['id']}.pdf?code={code}")
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"
    assert v.get(f"/signatures/{sigs[0]['id']}.pdf").status_code == 403


def test_other_adult_signs_from_their_link(app, client, signing):
    bob, eid, v, r = signing
    token = row(app, "SELECT sign_code FROM registrants WHERE name = 'Casey Lee'")["sign_code"]
    casey = client()
    page = casey.get(f"/sign/{token}").get_data(as_text=True)
    assert "Hi Casey" in page and "Maya (12)" in page        # she may sign Maya's too, as a guardian
    cid = row(app, "SELECT id FROM registrants WHERE name = 'Casey Lee'")["id"]
    casey.post(f"/sign/{token}", {f"a{cid}_name": "Casey Lee", f"a{cid}_agree": "1"})
    sig = row(app, "SELECT * FROM signatures")
    assert sig["signer_name"] == "Casey Lee" and sig["typed_name"] == "Casey Lee"
    assert b"Signed" in casey.get(f"/sign/{token}").data


def test_organizers_see_releases_and_event_cannot_be_deleted(app, client, signing):
    bob, eid, v, r = signing
    code = row(app, "SELECT code FROM registrations")["code"]
    jid = row(app, "SELECT id FROM registrants WHERE name = 'Jordan Lee'")["id"]
    v.post(f"/r/{code}/sign", {f"a{jid}_name": "Jordan Lee", f"a{jid}_agree": "1"})
    lst = bob.get(f"/events/{eid}/registrations").get_data(as_text=True)
    assert "1 of 3" in lst
    rid = row(app, "SELECT id FROM registrations")["id"]
    rel = bob.get(f"/events/{eid}/registrations/{rid}/releases").get_data(as_text=True)
    assert "Participant release" in rel and "Not signed" in rel and "PDF" in rel
    sid = row(app, "SELECT id FROM signatures")["id"]
    assert bob.get(f"/signatures/{sid}.pdf").status_code == 200
    csv = bob.get("/clubs/gold-country-rc/waivers/1/signatures.csv").get_data(as_text=True)
    assert "Jordan Lee" in csv and "Gold Country Classic" in csv
    r = bob.post(f"/events/{eid}/delete", follow_redirects=True)
    assert b"can&#39;t be deleted" in r.data or b"can't be deleted" in r.data
    assert row(app, "SELECT COUNT(*) AS n FROM events")["n"] == 1


def test_changing_people_keeps_signatures(app, signing):
    bob, eid, v, r = signing
    code = row(app, "SELECT code FROM registrations")["code"]
    jid = row(app, "SELECT id FROM registrants WHERE name = 'Jordan Lee'")["id"]
    v.post(f"/r/{code}/sign", {f"a{jid}_name": "Jordan Lee", f"a{jid}_agree": "1"})
    v.post(f"/r/{code}/change", entry(car="Green Outback"))
    assert row(app, "SELECT id FROM registrants WHERE name = 'Jordan Lee'")["id"] == jid
    assert "1 of 3 signed" in v.get(f"/r/{code}").get_data(as_text=True)


def test_driver_only_and_no_waivers(app, client, club_event):
    bob, eid = club_event
    aw, mw = make_waivers(bob, app)
    setup(bob, eid, waiver_id=str(aw), signers="driver")
    slug = slug_of(app, eid)
    v = client()
    v.post(f"/e/{slug}/register", entry(minors="no"))
    code = row(app, "SELECT code FROM registrations")["code"]
    assert "0 of 1 signed" in v.get(f"/r/{code}").get_data(as_text=True)
    setup(bob, eid)                                             # no waivers: straight to My registration
    r = client().post(f"/e/{slug}/register", entry(driver_email="alex@example.com", driver_name="Alex Rivera"))
    assert "/sign" not in r.headers["Location"]


def test_retired_waiver_stops_being_asked(app, signing):
    bob, eid, v, r = signing
    aw = row(app, "SELECT id FROM waivers WHERE kind = 'adult'")["id"]
    bob.post(f"/clubs/gold-country-rc/waivers/{aw}/retire")
    assert row(app, "SELECT waiver_id FROM event_registration")["waiver_id"] is None
