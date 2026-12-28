"""Phase 5 of event registration: online payment with Stripe Connect (payments.py), against a stand-in for
Stripe (stripe_fake.py)."""
import json

import pytest

import stripe_fake
from stripe_fake import FakeStripe, card_fee, sign
from test_registration import _all, club_event, entry, setup, slug_of  # noqa: F401  (fixture)
from test_route_management import row

WHSEC = "whsec_test_snapshot"
THIN = "whsec_test_thin"


@pytest.fixture()
def fake(app, monkeypatch):
    import payments
    f = FakeStripe()
    monkeypatch.setattr(payments, "_fake", f)
    app.config.update(STRIPE_WEBHOOK_SECRET=WHSEC, STRIPE_THIN_WEBHOOK_SECRET=THIN, STRIPE_PUBLISHABLE_KEY="pk_test_x")
    return f


AGREEMENT = "## 1. Payments\nThe club takes entry fees through CarRallys and Stripe Connect. " * 3


def publish(app, body=AGREEMENT, must_accept=1):
    """A site admin has published the Club Payment Services Agreement."""
    import agreements
    with app.app_context():
        import db
        last = agreements.current()
        n = (last["version"] if last else 0) + 1
        db.insert("agreement_versions", kind="club_payments", version=n, title=agreements.TITLE, body=body,
                  body_sha256=agreements.sha(body), must_accept=must_accept, published_at=db.now(), published_by_name="Admin")
        return n


def set_up(app, bob):
    """Bob ticks the agreement and presses Set up payments."""
    import agreements
    with app.app_context():
        v = agreements.current()
    if v is None:
        publish(app)
        with app.app_context():
            v = agreements.current()
    return bob.post("/clubs/gold-country-rc/payments", {"agree": "1", "version": str(v["version"])})


def ready_club(app, bob, fake):
    """Bob sets up the club's Stripe account, and Stripe says it's ready."""
    set_up(app, bob)
    fake.transfers_status = "active"
    bob.get("/clubs/gold-country-rc/payments")
    return row(app, "SELECT * FROM clubs WHERE id = 1")


def online(bob, eid, **extra):
    data = dict(price_entry="45", included_people="2", price_extra="10", pay="online")
    data.update(extra)
    return setup(bob, eid, **data)


def event(app, payload, secret=WHSEC, path="/stripe/webhook", c=None):
    body = json.dumps(payload)
    return app.test_client().post(path, data=body, headers={"Stripe-Signature": sign(body, secret),
                                                            "Content-Type": "application/json"})


def snapshot(kind, obj, account=None):
    ev = {"id": stripe_fake.new_id("evt"), "object": "event", "type": kind, "data": {"object": obj},
          "api_version": "2026-12-16.endive", "created": 1}
    if account:
        ev["account"] = account
    return ev


def paid_car(app, client, club_event, fake, **extra):
    """A car registered and paid online. Returns (bob, eid, team client, registration)."""
    bob, eid = club_event
    ready_club(app, bob, fake)
    online(bob, eid, **extra)
    slug = slug_of(app, eid)
    v = client()
    v.post(f"/e/{slug}/register", entry())
    reg = row(app, "SELECT * FROM registrations")
    v.get(f"/r/{reg['code']}/pay")
    pi = row(app, "SELECT intent_id FROM payments")["intent_id"]
    fake.succeed(pi)
    v.get(f"/r/{reg['code']}/paid?payment_intent={pi}&redirect_status=succeeded")
    return bob, eid, v, row(app, "SELECT * FROM registrations WHERE id = ?", reg["id"])


# ---------------------------------------------------------------- the club's account

def test_account_is_made_exactly_as_agreed(app, client, club_event, fake):
    bob, eid = club_event
    page = bob.get("/clubs/gold-country-rc/payments").get_data(as_text=True)
    assert "Set up payments" in page
    fake.requirements = [("external_account", "past_due")]                  # a new account always needs things
    set_up(app, bob)
    assert not any("Stripe needs more" in m["subject"] for m in app.extensions["outbox"])   # the page says so
    assert "Not finished" in bob.get("/clubs/gold-country-rc/payments").get_data(as_text=True)
    fake.requirements = []
    (params, options), = fake.called("v2.core.accounts.create")
    assert "business_url" not in params["defaults"]["profile"]
    assert params["dashboard"] == "express"
    assert params["defaults"]["responsibilities"] == {"fees_collector": "application", "losses_collector": "application"}
    assert params["configuration"] == {"recipient": {"capabilities": {"stripe_balance": {"stripe_transfers": {"requested": True}}}}}
    assert params["identity"] == {"country": "US"} and params["contact_email"] == "bob@example.com"
    site = row(app, "SELECT id FROM payments_site")["id"]
    assert options["idempotency_key"].startswith(f"carrallys-{site}-club-account-1-")
    club = row(app, "SELECT * FROM clubs WHERE id = 1")
    assert club["stripe_account_id"].startswith("acct_") and not club["stripe_ready"]
    # a second press doesn't make another account
    set_up(app, bob)
    assert len(fake.called("v2.core.accounts.create")) == 1
    # the onboarding's session: always the club's own account, never one the browser names
    r = bob.post("/clubs/gold-country-rc/payments/session", {"account": "acct_someone_else"})
    assert r.get_json()["client_secret"] == "accs_secret_" + club["stripe_account_id"]
    (sp, _), = fake.called("v1.account_sessions.create")
    assert sp["account"] == club["stripe_account_id"]
    assert sp["components"] == {"account_onboarding": {"enabled": True}, "notification_banner": {"enabled": True},
                                "account_management": {"enabled": True}}
    # ready only when stripe_transfers is active
    fake.transfers_status = "active"
    page = bob.get("/clubs/gold-country-rc/payments").get_data(as_text=True)
    assert "Taking payments" in page
    # set up: a summary and a Change button for Stripe's account management, not the onboarding form
    assert 'data-component="account-management"' in page and "Change the club" in page and "The club is set up" in page
    assert row(app, "SELECT stripe_ready FROM clubs WHERE id = 1")["stripe_ready"] == 1
    # club admins only
    other = client()
    other.signup("Eve", "eve@example.com")
    assert other.get("/clubs/gold-country-rc/payments").status_code == 403
    assert other.post("/clubs/gold-country-rc/payments/session").status_code == 403


def test_only_sandbox_keys(app):
    import payments
    with app.test_request_context():
        app.config.update(STRIPE_SECRET_KEY="sk_live_abc", STRIPE_PUBLISHABLE_KEY="pk_live_abc")
        assert not payments.enabled()
        with pytest.raises(payments.PaymentError):
            payments.client()
        app.config.update(STRIPE_SECRET_KEY="sk_test_abc", STRIPE_PUBLISHABLE_KEY="pk_test_abc")
        assert payments.enabled()
        app.config.update(STRIPE_SECRET_KEY="", STRIPE_PUBLISHABLE_KEY="")
        assert not payments.enabled()


def test_setting_needs_a_ready_club(app, client, club_event, fake):
    bob, eid = club_event
    page = setup(bob, eid, price_entry="45").get_data(as_text=True)
    assert "the club needs a Stripe account first" in page and "set up payments" in page
    ready_club(app, bob, fake)
    page = online(bob, eid).get_data(as_text=True)
    assert row(app, "SELECT pay_online FROM event_registration")["pay_online"] == 1
    assert "less CarRallys' 12%" in page


# ---------------------------------------------------------------- paying

def test_register_hold_pay_and_confirm(app, client, club_event, fake):
    bob, eid = club_event
    ready_club(app, bob, fake)
    online(bob, eid, car_limit="1")
    slug = slug_of(app, eid)
    v = client()
    r = v.post(f"/e/{slug}/register", entry())
    reg = row(app, "SELECT * FROM registrations")
    assert r.headers["Location"].endswith(f"/r/{reg['code']}/pay")
    assert (reg["status"], reg["car_no"], reg["team_id"], reg["amount_cents"]) == ("held", None, None, 4500)
    assert reg["held_until"]
    assert not any(m["to"] == "jordan@example.com" for m in app.extensions["outbox"])   # not until it's paid
    assert "Full" in client().get(f"/e/{slug}").get_data(as_text=True)      # the held car counts
    page = v.get(f"/r/{reg['code']}/pay").get_data(as_text=True)
    assert "Pay $45" in page
    assert "pk_test_x" in page and "js.stripe.com" in page
    assert "sk_test" not in page
    (params, options), = fake.called("v1.payment_intents.create")
    club = row(app, "SELECT * FROM clubs WHERE id = 1")
    assert params["amount"] == 4500 and params["currency"] == "usd"
    assert params["application_fee_amount"] == 540                          # 12%
    assert params["transfer_data"] == {"destination": club["stripe_account_id"]}
    assert "on_behalf_of" not in params and params["metadata"]["registration_id"] == str(reg["id"])
    assert "payment_method_types" not in params                              # not taken by this API version
    pay = row(app, "SELECT * FROM payments")
    assert options["idempotency_key"].endswith(f"-payment-{pay['id']}-{reg['id']}") and pay["intent_id"] in page
    # reloading the page reuses the PaymentIntent
    v.get(f"/r/{reg['code']}/pay")
    assert len(fake.called("v1.payment_intents.create")) == 1
    # pressing Pay: the hold is still good
    assert v.post(f"/r/{reg['code']}/pay/check", headers={"X-CSRF-Token": v.token()}).get_json() == {"ok": True}
    # the return page asks Stripe; not paid yet
    r = v.get(f"/r/{reg['code']}/paid?payment_intent={pay['intent_id']}&redirect_status=succeeded")
    assert row(app, "SELECT status FROM registrations")["status"] == "held"
    fake.succeed(pay["intent_id"])
    r = v.get(f"/r/{reg['code']}/paid?payment_intent={pay['intent_id']}&redirect_status=succeeded")
    reg = row(app, "SELECT * FROM registrations")
    assert (reg["status"], reg["car_no"], reg["paid_cents"], reg["paid_how"]) == ("registered", 1, 4500, "online")
    assert reg["team_id"]
    pay = row(app, "SELECT * FROM payments")
    assert pay["status"] == "succeeded" and pay["stripe_fee_cents"] == card_fee(4500) and pay["application_fee_id"]
    mail = next(m for m in app.extensions["outbox"] if m["to"] == "jordan@example.com")
    assert "Paid: $45" in mail["body"] and "Due at check-in" not in mail["body"]
    # Stripe's webhook arrives too: nothing is counted twice
    assert event(app, snapshot("payment_intent.succeeded", {"id": pay["intent_id"], "object": "payment_intent"})).status_code == 200
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 4500
    assert sum(1 for m in app.extensions["outbox"] if m["to"] == "jordan@example.com" and "registered" in m["subject"]) == 1
    mine = v.get(f"/r/{reg['code']}").get_data(as_text=True)
    assert "Paid online" in mine and "Still to pay" not in mine


def test_webhook_alone_registers_the_car(app, client, club_event, fake):
    bob, eid = club_event
    ready_club(app, bob, fake)
    online(bob, eid)
    v = client()
    v.post(f"/e/{slug_of(app, eid)}/register", entry())
    reg = row(app, "SELECT * FROM registrations")
    v.get(f"/r/{reg['code']}/pay")
    pi = row(app, "SELECT intent_id FROM payments")["intent_id"]
    fake.succeed(pi)
    event(app, snapshot("payment_intent.succeeded", {"id": pi, "object": "payment_intent"}))
    assert row(app, "SELECT status FROM registrations")["status"] == "registered"


def test_hold_runs_out(app, client, club_event, fake):
    bob, eid = club_event
    ready_club(app, bob, fake)
    online(bob, eid, car_limit="1")
    slug = slug_of(app, eid)
    v = client()
    v.post(f"/e/{slug}/register", entry())
    reg = row(app, "SELECT * FROM registrations")
    v.get(f"/r/{reg['code']}/pay")
    with app.app_context():
        import db
        db.run("UPDATE registrations SET held_until = '2000-01-01 00:00:00'")
    assert "Register a car" in client().get(f"/e/{slug}").get_data(as_text=True)     # the spot is free again
    reg = row(app, "SELECT * FROM registrations")
    assert reg["status"] == "unpaid"
    assert fake.called("v1.payment_intents.cancel")
    assert any(m["to"] == "jordan@example.com" and "not finished" in m["subject"] for m in app.extensions["outbox"])
    r = v.post(f"/r/{reg['code']}/pay/check", headers={"X-CSRF-Token": v.token()})
    assert r.status_code == 409


def test_late_payment_with_no_room_is_refunded_at_carrallys_cost(app, client, club_event, fake):
    bob, eid = club_event
    ready_club(app, bob, fake)
    online(bob, eid, car_limit="1")
    slug = slug_of(app, eid)
    v = client()
    v.post(f"/e/{slug}/register", entry())
    reg = row(app, "SELECT * FROM registrations")
    v.get(f"/r/{reg['code']}/pay")
    pi = row(app, "SELECT intent_id FROM payments")["intent_id"]
    with app.app_context():
        import db
        db.run("UPDATE registrations SET status = 'unpaid'")
    client().post(f"/e/{slug}/register", entry(driver_email="alex@example.com", driver_name="Alex Rivera", minors="no"))
    fake.succeed(pi)
    event(app, snapshot("payment_intent.succeeded", {"id": pi, "object": "payment_intent"}))
    (rp, _), = fake.called("v1.refunds.create")
    assert rp["amount"] == 4500 and rp["reverse_transfer"] is True
    (fid, fp, _), = fake.called("v1.application_fees.refunds.create")
    assert fp["amount"] == 540                                               # CarRallys' whole fee back
    assert any(m["to"] == "jordan@example.com" and "refunded" in m["subject"] for m in app.extensions["outbox"])


def test_free_entry_and_check_in_events_skip_payment(app, client, club_event, fake):
    bob, eid = club_event
    ready_club(app, bob, fake)
    setup(bob, eid, pay="online")                                            # no price
    client().post(f"/e/{slug_of(app, eid)}/register", entry())
    assert row(app, "SELECT status FROM registrations")["status"] == "registered"
    online(bob, eid, pay="checkin")
    client().post(f"/e/{slug_of(app, eid)}/register", entry(driver_email="alex@example.com", minors="no"))
    assert row(app, "SELECT status FROM registrations WHERE id = 2")["status"] == "registered"
    assert not fake.called("v1.payment_intents.create")


# ---------------------------------------------------------------- refunds

def test_team_cancel_refunds_in_full_club_pays_the_card_fee(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    v.post(f"/r/{reg['code']}/cancel")
    (rp, ro), = fake.called("v1.refunds.create")
    assert rp["amount"] == 4500 and rp["reverse_transfer"] is True and rp["refund_application_fee"] is False
    assert "-refund-" in ro["idempotency_key"]
    (fid, fp, fo), = fake.called("v1.application_fees.refunds.create")
    assert fp["amount"] == 540 - card_fee(4500)                              # the club is out only the card fee
    assert "-fee-refund-" in fo["idempotency_key"]
    reg = row(app, "SELECT * FROM registrations")
    assert reg["status"] == "cancelled" and reg["paid_cents"] == 0
    mail = [m for m in app.extensions["outbox"] if m["to"] == "jordan@example.com" and "cancelled" in m["subject"]][-1]
    assert "$45 is being refunded" in mail["body"]
    # Stripe tells us about the refund: it's ours, so nothing changes
    ch = row(app, "SELECT charge_id FROM payments")["charge_id"]
    event(app, snapshot("charge.refunded", {"id": ch, "object": "charge", "payment_intent": row(app, "SELECT intent_id FROM payments")["intent_id"]}))
    assert row(app, "SELECT COUNT(*) AS n FROM refunds")["n"] == 1


def test_organizer_cancel_carrallys_caused_it(app, client, club_event, fake, master):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    page = master.get(f"/events/{eid}/registrations/{reg['id']}").get_data(as_text=True)
    assert "CarRallys caused this" in page and "refund $45" in page
    assert "CarRallys caused this" not in bob.get(f"/events/{eid}/registrations/{reg['id']}").get_data(as_text=True)
    master.post(f"/events/{eid}/registrations/{reg['id']}/cancel", {"carrallys": "1"})
    (fid, fp, _), = fake.called("v1.application_fees.refunds.create")
    assert fp["amount"] == 540
    assert row(app, "SELECT carrallys_pays FROM refunds")["carrallys_pays"] == 1


def test_organizer_partial_refund_and_limits(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    r = bob.post(f"/events/{eid}/registrations/{reg['id']}/refund", {"amount": "60"}, follow_redirects=True)
    assert b"At most $45" in r.data
    bob.post(f"/events/{eid}/registrations/{reg['id']}/refund", {"amount": "15", "carrallys": "1"})
    (rp, _), = fake.called("v1.refunds.create")
    assert rp["amount"] == 1500
    (fid, fp, _), = fake.called("v1.application_fees.refunds.create")
    assert fp["amount"] == round((540 - card_fee(4500)) * 1500 / 4500)      # Bob isn't a site admin: no CarRallys pays
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 3000


def test_changes_refund_or_owe_the_difference(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    form = entry(adult_name="Casey Lee", adult_email="casey@example.com")
    # a third adult costs $10 more: owed, payable online or at check-in
    data = dict(form)
    v.post(f"/r/{reg['code']}/change", data)
    r = v.c.post(f"/r/{reg['code']}/change", data={**form, "csrf_token": v.token(),
                                                    "adult_name": ["Casey Lee", "Sam Park"],
                                                    "adult_email": ["casey@example.com", "sam@example.com"],
                                                    "adult_phone": ["", ""]}, follow_redirects=True)
    assert b"pay the difference" in r.data
    reg = row(app, "SELECT * FROM registrations")
    assert reg["amount_cents"] == 5500 and reg["paid_cents"] == 4500
    mine = v.get(f"/r/{reg['code']}").get_data(as_text=True)
    assert "Pay $10 now" in mine
    v.get(f"/r/{reg['code']}/pay")
    params = fake.called("v1.payment_intents.create")[-1][0]
    assert params["amount"] == 1000 and params["application_fee_amount"] == 120 and params["metadata"]["kind"] == "difference"
    pi = row(app, "SELECT intent_id FROM payments ORDER BY id DESC")["intent_id"]
    fake.succeed(pi)
    v.get(f"/r/{reg['code']}/paid")
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 5500
    # back to two adults: $10 refunded, from the newest payment
    v.post(f"/r/{reg['code']}/change", form)
    rp = fake.called("v1.refunds.create")[-1][0]
    assert rp["amount"] == 1000 and rp["payment_intent"] == pi
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 4500


def test_refund_made_in_stripe_dashboard_is_recorded(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    pay = row(app, "SELECT * FROM payments")
    fake.refunds.append({"id": "re_dash", "amount": 2000, "status": "succeeded", "payment_intent": pay["intent_id"],
                         "metadata": {}})
    event(app, snapshot("charge.refunded", {"id": pay["charge_id"], "object": "charge", "payment_intent": pay["intent_id"]}))
    event(app, snapshot("charge.refunded", {"id": pay["charge_id"], "object": "charge", "payment_intent": pay["intent_id"]}))
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 2500
    assert row(app, "SELECT source FROM refunds")["source"] == "stripe"


# ---------------------------------------------------------------- disputes, payouts, accounts

def test_dispute_lost_takes_back_the_clubs_share(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    pay = row(app, "SELECT * FROM payments")
    dispute = {"id": "dp_1", "object": "dispute", "amount": 4500, "charge": pay["charge_id"], "reason": "fraudulent",
               "status": "needs_response", "balance_transactions": [{"fee": 1500}]}
    event(app, snapshot("charge.dispute.created", dispute))
    assert any(m["to"] == "bob@example.com" and "disputed" in m["subject"] for m in app.extensions["outbox"])
    assert any(m["to"] == "master@example.com" and "dispute to answer" in m["subject"] for m in app.extensions["outbox"])
    assert "Disputed" in bob.get(f"/events/{eid}/registrations/{reg['id']}").get_data(as_text=True)
    assert not fake.called("v1.transfers.reversals.create")                  # nothing taken while it's challenged
    event(app, snapshot("charge.dispute.closed", dict(dispute, status="lost")))
    (tr, rp, ro), = fake.called("v1.transfers.reversals.create")
    assert tr == pay["transfer_id"] and rp["amount"] == 4500 and ro["idempotency_key"].endswith("-dispute-1")
    assert not fake.called("v1.application_fees.refunds.create")             # the $15 fee eats CarRallys' $3.79
    d = row(app, "SELECT * FROM disputes")
    assert (d["status"], d["recovered_cents"], d["fee_cents"]) == ("lost", 4500, 1500)
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 0
    # closed again (a repeat): nothing more
    event(app, snapshot("charge.dispute.closed", dict(dispute, status="lost")))
    assert len(fake.called("v1.transfers.reversals.create")) == 1


def test_dispute_won_costs_the_club_nothing(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    pay = row(app, "SELECT * FROM payments")
    dispute = {"id": "dp_2", "object": "dispute", "amount": 4500, "charge": pay["charge_id"], "reason": "duplicate",
               "status": "won", "balance_transactions": []}
    event(app, snapshot("charge.dispute.created", dict(dispute, status="needs_response")))
    event(app, snapshot("charge.dispute.closed", dispute))
    assert not fake.called("v1.transfers.reversals.create")
    assert row(app, "SELECT paid_cents FROM registrations")["paid_cents"] == 4500


def test_payout_failed_tells_the_club(app, client, club_event, fake):
    bob, eid = club_event
    club = ready_club(app, bob, fake)
    event(app, snapshot("payout.failed", {"id": "po_1", "object": "payout", "failure_message": "Account closed"},
                        account=club["stripe_account_id"]))
    assert any(m["to"] == "bob@example.com" and "payout" in m["subject"] for m in app.extensions["outbox"])


def test_thin_account_events_refresh_readiness(app, client, club_event, fake):
    bob, eid = club_event
    club = ready_club(app, bob, fake)
    fake.transfers_status = "restricted"
    fake.requirements = [("external_account", "currently_due")]
    note = {"id": "evt_thin_1", "object": "v2.core.event", "type": "v2.core.account[requirements].updated",
            "created": "2026-12-24T00:00:00Z", "livemode": False,
            "related_object": {"id": club["stripe_account_id"], "type": "v2.core.account", "url": "/v2/core/accounts/x"}}
    assert event(app, note, THIN, "/stripe/webhook/thin").status_code == 200
    club = row(app, "SELECT * FROM clubs WHERE id = 1")
    assert (club["stripe_ready"], club["stripe_needs"]) == (0, "due")
    assert any(m["to"] == "bob@example.com" and "Stripe needs more" in m["subject"] for m in app.extensions["outbox"])
    # an event with online payment turned on falls back to check-in until it's fixed
    online(bob, eid)
    client().post(f"/e/{slug_of(app, eid)}/register", entry())
    assert row(app, "SELECT status FROM registrations")["status"] == "registered"
    # the same event again is ignored
    assert event(app, note, THIN, "/stripe/webhook/thin").get_json()["duplicate"] is True


def test_webhooks_fail_closed(app, client, club_event, fake):
    ev = snapshot("payment_intent.succeeded", {"id": "pi_nope", "object": "payment_intent"})
    body = json.dumps(ev)
    c = app.test_client()
    assert c.post("/stripe/webhook", data=body, headers={"Stripe-Signature": sign(body, "whsec_wrong")}).status_code == 400
    assert c.post("/stripe/webhook", data=body).status_code == 400
    assert event(app, ev).status_code == 200
    assert event(app, ev).get_json()["duplicate"] is True
    app.config["STRIPE_WEBHOOK_SECRET"] = ""
    assert event(app, snapshot("payment_intent.succeeded", {"id": "pi_x"})).status_code == 503
    app.config["STRIPE_THIN_WEBHOOK_SECRET"] = ""
    assert c.post("/stripe/webhook/thin", data="{}").status_code == 503


def test_event_with_payments_cant_be_deleted(app, client, club_event, fake):
    bob, eid, v, reg = paid_car(app, client, club_event, fake)
    r = bob.post(f"/events/{eid}/delete", follow_redirects=True)
    assert b"has payments" in r.data
    assert row(app, "SELECT id FROM events WHERE id = ?", eid)


def test_keys_differ_between_sites_sharing_a_stripe_account(app, tmp_path):
    """A test copy and the real site both have a club 1: Stripe must not see the same key from both."""
    import app as app_module
    import payments
    other = app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "other.sqlite3"), "SECRET_KEY": "x"})
    with app.app_context():
        mine = payments._key("club-account", 1, "same")
    with other.app_context():
        theirs = payments._key("club-account", 1, "same")
    assert mine != theirs
    with app.app_context():
        assert payments._key("club-account", 1, "same") == mine          # the same site keeps its key (retries)


def test_while_stripe_checks_the_page_waits_instead_of_showing_the_form(app, client, club_event, fake):
    """After the form is submitted Stripe verifies the details: the page must not put the club back into the
    form (whose Review and confirm would just go round again)."""
    bob, eid = club_event
    set_up(app, bob)
    fake.requirements = [("identity.individual.id_numbers", "currently_due", "stripe")]
    page = bob.get("/clubs/gold-country-rc/payments").get_data(as_text=True)
    assert "Stripe is checking the club" in page and 'data-checking="1"' in page and "Change the club" in page
    assert "id numbers" in page
    club = row(app, "SELECT * FROM clubs WHERE id = 1")
    assert (club["stripe_ready"], club["stripe_needs"]) == (0, "")
    j = bob.get("/clubs/gold-country-rc/payments/status").get_json()
    assert j == {"ready": False, "needs": "", "from_club": [], "checking": ["identity individual id numbers"]}
    # Stripe wants something from the club after all: the form, with what's missing
    fake.requirements = [("external_account", "currently_due")]
    page = bob.get("/clubs/gold-country-rc/payments").get_data(as_text=True)
    assert "Finish with Stripe" in page and "external account" in page and 'data-checking="0"' in page
    # and done
    fake.requirements, fake.transfers_status = [], "active"
    assert bob.get("/clubs/gold-country-rc/payments/status").get_json()["ready"] is True
    other = client()
    other.signup("Eve", "eve@example.com")
    assert other.get("/clubs/gold-country-rc/payments/status").status_code == 403


def test_club_admins_open_stripes_dashboard(app, client, club_event, fake):
    bob, eid = club_event
    club = ready_club(app, bob, fake)
    assert "Open Stripe's dashboard" in bob.get("/clubs/gold-country-rc/payments").get_data(as_text=True)
    r = bob.post("/clubs/gold-country-rc/payments/dashboard")
    assert r.status_code == 302 and r.headers["Location"] == f"https://connect.stripe.com/express/{club['stripe_account_id']}/login_x"
    (acct, *_), = fake.called("v1.accounts.login_links.create")
    assert acct == club["stripe_account_id"]
    other = client()
    other.signup("Eve", "eve@example.com")
    assert other.post("/clubs/gold-country-rc/payments/dashboard").status_code == 403
