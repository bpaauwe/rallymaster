"""The Club Payment Services Agreement: publishing versions, accepting on the club's Payments page, and the
evidence kept (agreements.py)."""
import sqlite3

import pytest

from test_payments import AGREEMENT, fake, publish  # noqa: F401  (fixture)
from test_registration import club_event  # noqa: F401  (fixture)
from test_route_management import row

PAGE = "/clubs/gold-country-rc/payments"


def test_no_agreement_no_setup(app, client, club_event, fake):
    bob, eid = club_event
    page = bob.get(PAGE).get_data(as_text=True)
    assert "isn't published yet" in page and "agree-button" not in page
    r = bob.post(PAGE, {"agree": "1", "version": "1"})
    assert b"isn't published yet" in r.data and not fake.called("v2.core.accounts.create")


def test_the_box_must_be_ticked(app, client, club_event, fake):
    import agreements
    bob, eid = club_event
    publish(app)
    page = bob.get(PAGE).get_data(as_text=True)
    assert agreements.STATEMENT.split("CarRallys Club Payment")[0] in page
    assert '<a href="/legal/club-payments-agreement" target="_blank" rel="noopener">CarRallys Club Payment Services Agreement</a>' in page
    assert 'id="agree-button" disabled' in page                                 # off until the box is ticked
    r = bob.post(PAGE, {"version": "1"})                                        # not ticked (no script on the page)
    assert b"Tick the box" in r.data and not fake.called("v2.core.accounts.create")
    assert row(app, "SELECT COUNT(*) AS n FROM agreement_acceptances")["n"] == 0
    # an old page, after a new version came out
    publish(app, AGREEMENT + " Changed.")
    r = bob.post(PAGE, {"agree": "1", "version": "1"})
    assert b"has changed since this page was opened" in r.data


def test_acceptance_is_recorded_with_its_evidence(app, client, club_event, fake):
    import agreements
    bob, eid = club_event
    publish(app)
    bob.post(PAGE, {"agree": "1", "version": "1"}, headers={"User-Agent": "TestBrowser/1.0",
                                                            "X-Forwarded-For": "203.0.113.9"})
    assert fake.called("v2.core.accounts.create")
    a = row(app, "SELECT * FROM agreement_acceptances")
    assert a["statement"] == agreements.STATEMENT and a["statement_sha256"] == agreements.sha(agreements.STATEMENT)
    assert a["agreement_sha256"] == agreements.sha(AGREEMENT) and a["version"] == 1
    assert (a["club_name"], a["club_slug"], a["user_name"], a["user_email"], a["role"]) == (
        "Gold Country RC", "gold-country-rc", "Bob", "bob@example.com", "admin")
    assert a["ip"] and a["forwarded_for"] == "203.0.113.9" and a["device"] == "TestBrowser/1.0"
    assert a["page"].endswith(PAGE) and a["accepted_at"]
    with app.app_context():
        assert agreements.record_hash(a) == a["record_sha256"]
    # an email copy, with the agreement attached
    mail = next(m for m in app.extensions["outbox"] if "you accepted" in m["subject"])
    assert mail["to"] == "bob@example.com" and agreements.STATEMENT in mail["body"]
    assert mail["attachments"] == ["carrallys-club-payments-agreement-v1.txt"]
    # the record: club admins and site admins only
    page = bob.get(PAGE).get_data(as_text=True)
    assert "Version 1 accepted by Bob" in page
    txt = bob.get(f"/clubs/gold-country-rc/payments/agreement/{a['id']}.txt").get_data(as_text=True)
    assert "Accepted by: Bob <bob@example.com>" in txt and a["record_sha256"] in txt and "DOESN'T MATCH" not in txt
    eve = client()
    eve.signup("Eve", "eve@example.com")
    assert eve.get(f"/clubs/gold-country-rc/payments/agreement/{a['id']}.txt").status_code == 404
    assert client().get("/legal/club-payments-agreement").status_code == 200       # the agreement: anyone


def test_records_and_versions_cant_be_changed(app, client, club_event, fake):
    bob, eid = club_event
    publish(app)
    bob.post(PAGE, {"agree": "1", "version": "1"})
    with app.app_context():
        import db
        for sql in ("UPDATE agreement_acceptances SET user_name = 'Someone'", "DELETE FROM agreement_acceptances",
                    "UPDATE agreement_versions SET body = 'other'", "DELETE FROM agreement_versions"):
            with pytest.raises(sqlite3.IntegrityError, match="permanent|FOREIGN KEY"):
                db.run(sql)
        db.insert("agreement_versions", kind="club_payments", version=9, title="t", body="b", body_sha256="x",
                  published_at=db.now())
        with pytest.raises(sqlite3.IntegrityError, match="permanent"):
            db.run("DELETE FROM agreement_versions WHERE version = 9")      # even one nobody accepted
        # nothing ties a record to an account or a club: deleting either keeps it, with the names as they were
        refs = {r["table"] for r in db.all("PRAGMA foreign_key_list(agreement_acceptances)")}
        assert refs == {"agreement_versions"}


def test_a_new_version_pauses_payments_until_accepted(app, client, club_event, fake):
    from test_payments import online, ready_club
    from test_registration import entry, slug_of
    bob, eid = club_event
    ready_club(app, bob, fake)
    online(bob, eid)
    publish(app, AGREEMENT + " Version two.")                                  # clubs must accept it
    page = bob.get(PAGE).get_data(as_text=True)
    assert "Accept the new agreement" in page and "paused" in page
    client().post(f"/e/{slug_of(app, eid)}/register", entry())
    assert row(app, "SELECT status FROM registrations")["status"] == "registered"   # paid at check-in meanwhile
    bob.post(PAGE, {"agree": "1", "version": "2"})
    assert "Accept the new agreement" not in bob.get(PAGE).get_data(as_text=True)
    assert len(fake.called("v2.core.accounts.create")) == 1                    # no second account
    # a small fix that needs no new acceptance
    publish(app, AGREEMENT + " Version two, typo fixed.", must_accept=0)
    assert "Accept the new agreement" not in bob.get(PAGE).get_data(as_text=True)


def test_site_admin_publishes(app, client, master):
    r = master.post("/admin/agreements", {"title": "CarRallys Club Payment Services Agreement", "body": "short"},
                    follow_redirects=True)
    assert b"too short" in r.data
    master.post("/admin/agreements", {"title": "CarRallys Club Payment Services Agreement", "body": AGREEMENT, "confirm": "1"})
    page = client().get("/legal/club-payments-agreement").get_data(as_text=True)
    assert "Version 1" in page and "<h3>1. Payments</h3>" in page
    master.post("/admin/agreements", {"title": "CarRallys Club Payment Services Agreement", "body": AGREEMENT + " More.",
                                      "confirm": "1", "must_accept": "1"})
    assert "version 1" in client().get("/legal/club-payments-agreement").get_data(as_text=True)    # older versions listed
    assert "not the current version" in client().get("/legal/club-payments-agreement?v=1").get_data(as_text=True)
    assert client().signup("Cy", "cy@example.com").get("/admin/agreements").status_code == 404
