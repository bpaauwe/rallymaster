"""Plan subscriptions (subscriptions.py): prices, buying Premium and a new club's account through Stripe Checkout,
the billing portal, changing a club's level and seats, and what Stripe's events do to plans."""
import json

from stripe_fake import sign
from test_payments import WHSEC, fake  # noqa: F401  (fixture)
from test_route_management import row


def prices(app, fake):
    """Bob's sandbox prices: Premium $0.99 a month or $10.99 a year (one product), the club levels yearly, seats $5."""
    import db
    prod = "prod_premium"
    slots = {"premium:month": fake.add_price(99, "month", prod, "Premium monthly"),
             "premium:year": fake.add_price(1099, "year", prod, "Premium yearly"),
             "level:basic:year": fake.add_price(5000, "year", nickname="Basic"),
             "level:intermediate:year": fake.add_price(7500, "year", nickname="Intermediate"),
             "level:top:year": fake.add_price(15000, "year", nickname="Top tier"),
             "seat:admin:year": fake.add_price(500, "year", nickname="Admin seat"),
             "seat:organizer:year": fake.add_price(500, "year", nickname="Organizer seat")}
    with app.app_context():
        for slot, pid in slots.items():
            p = fake.prices[pid]
            db.run("INSERT OR REPLACE INTO plan_prices (slot, price_id, product_id, amount_cents, interval, updated_at) "
                   "VALUES (?, ?, ?, ?, ?, ?)", slot, pid, p["product"], p["unit_amount"], p["recurring"]["interval"], db.now())
    return slots


_n = [0]


def post_event(app, kind, obj):
    _n[0] += 1
    ev = {"id": f"evt_{_n[0]}_{obj['id']}", "object": "event", "type": kind, "data": {"object": obj}}
    body = json.dumps(ev)
    return app.test_client().post("/stripe/webhook", data=body, headers={"Stripe-Signature": sign(body, WHSEC)})


def sid_of(r):
    return r.headers["Location"].rsplit("/", 1)[1]


def test_site_admin_sets_prices(app, client, master, fake):
    pid = fake.add_price(99, "month", "prod_p", "Premium monthly")
    fake.add_price(1099, "year", "prod_p", "Premium yearly")
    page = master.get("/admin/prices").get_data(as_text=True)
    assert "Premium, monthly" in page and "Add-on organizer seat, yearly" in page and "$0.99 a month" in page
    master.post("/admin/prices", {"slot": "premium:month", "action": "use", "price_id": pid})
    assert row(app, "SELECT price_id, amount_cents FROM plan_prices WHERE slot = 'premium:month'")["amount_cents"] == 99
    r = master.post("/admin/prices", {"slot": "premium:year", "action": "use", "price_id": pid}, follow_redirects=True)
    assert b"charged once a year" in r.data                               # a monthly price for the yearly slot
    master.post("/admin/prices", {"slot": "level:basic:year", "action": "create", "amount": "50"})
    p = row(app, "SELECT * FROM plan_prices WHERE slot = 'level:basic:year'")
    assert p["amount_cents"] == 5000 and p["interval"] == "year"
    (params, _), = fake.called("v1.prices.create")
    assert params["recurring"] == {"interval": "year"} and params["lookup_key"] == "carrallys_level_basic_year"
    # the prices show where plans are chosen
    about = client().get("/about").get_data(as_text=True)
    assert "$0.99 a month" in about and "$50 a year" in about
    assert "$50 a year" in about.split("Club account</h3>")[1][:200]            # the card's "from" line too
    assert client().get("/admin/prices").status_code in (302, 404)


def test_buy_premium(app, client, fake):
    prices(app, fake)
    ann = client().signup("Ann", "ann@example.com", plan="free")
    page = ann.get("/plans/checkout?plan=premium").get_data(as_text=True)
    assert "$0.99 a month" in page and "$10.99 a year" in page and "saves $0.89" in page
    r = ann.post("/plans/buy", {"plan": "premium", "period": "year"})
    assert r.status_code == 303 and r.headers["Location"].startswith("https://checkout.stripe.com/")
    (params, opts), = fake.called("v1.checkout.sessions.create")
    assert params["mode"] == "subscription" and params["line_items"] == [{"price": fake_price(app, "premium:year"), "quantity": 1}]
    assert params["customer_email"] == "ann@example.com" and params["subscription_data"]["metadata"]["owner_kind"] == "user"
    assert "{CHECKOUT_SESSION_ID}" in params["success_url"] and opts["idempotency_key"].startswith("carrallys-")
    sid = sid_of(r)
    # back before paying: nothing changes
    ann.get(f"/plans/done?session_id={sid}")
    assert row(app, "SELECT plan FROM users WHERE email = 'ann@example.com'")["plan"] == "free"
    fake.pay_checkout(sid)
    ann.get(f"/plans/done?session_id={sid}")
    u = row(app, "SELECT * FROM users WHERE email = 'ann@example.com'")
    assert (u["plan"], u["plan_source"]) == ("premium", "stripe") and u["stripe_customer_id"].startswith("cus_")
    assert any(m["to"] == "ann@example.com" and "Premium is on" in m["subject"] for m in app.extensions["outbox"])
    # the webhook too: nothing twice
    post_event(app, "checkout.session.completed", fake.sessions[sid])
    assert row(app, "SELECT COUNT(*) AS n FROM subscriptions")["n"] == 1
    acct = ann.get("/account").get_data(as_text=True)
    assert "Premium" in acct and "$10.99 a year" in acct and "Manage billing" in acct
    r = ann.post("/plans/billing")
    assert r.headers["Location"] == f"https://billing.stripe.com/p/session/{u['stripe_customer_id']}"
    (conf, _), = fake.called("v1.billing_portal.configurations.create")
    assert conf["features"]["subscription_update"]["products"][0]["prices"] == [
        fake_price(app, "premium:month"), fake_price(app, "premium:year")]       # switch month and year there
    # someone else's checkout isn't theirs to finish
    other = client().signup("Eve", "eve@example.com", plan="free")
    assert other.get(f"/plans/done?session_id={sid}").status_code == 404
    # already Premium: no second subscription
    r = ann.post("/plans/buy", {"plan": "premium", "period": "month"}, follow_redirects=True)
    assert b"already has Premium" in r.data and len(fake.called("v1.checkout.sessions.create")) == 1


def fake_price(app, slot):
    return row(app, "SELECT price_id FROM plan_prices WHERE slot = ?", slot)["price_id"]


def lifecycle_sub(app, fake, client):
    prices(app, fake)
    ann = client().signup("Ann", "ann@example.com", plan="free")
    sid = sid_of(ann.post("/plans/buy", {"plan": "premium", "period": "month"}))
    s = fake.pay_checkout(sid)
    ann.get(f"/plans/done?session_id={sid}")
    return ann, fake.subs[s["subscription"]]


def test_premium_lapses_and_retries(app, client, fake):
    ann, sub = lifecycle_sub(app, fake, client)
    # a renewal fails: Stripe retries; Premium stays; Ann is emailed
    post_event(app, "invoice.payment_failed", {"id": "in_1", "object": "invoice",
                                              "parent": {"subscription_details": {"subscription": sub["id"]}}})
    assert any(m["to"] == "ann@example.com" and "didn't go through" in m["subject"] for m in app.extensions["outbox"])
    post_event(app, "customer.subscription.updated", dict(sub, status="past_due"))
    assert row(app, "SELECT plan FROM users WHERE email = 'ann@example.com'")["plan"] == "premium"
    assert "The last payment didn" in ann.get("/account").get_data(as_text=True)
    # cancelled at the period's end: still Premium till then
    post_event(app, "customer.subscription.updated", dict(sub, status="active", cancel_at_period_end=True))
    assert "Ends Mar 17, 2030" in ann.get("/account").get_data(as_text=True)
    # it ends: back to Free
    post_event(app, "customer.subscription.deleted", dict(sub, status="canceled"))
    u = row(app, "SELECT * FROM users WHERE email = 'ann@example.com'")
    assert (u["plan"], u["plan_source"]) == ("free", "")
    assert any("Premium has ended" in m["subject"] for m in app.extensions["outbox"])


def test_a_plan_set_by_hand_isnt_changed_by_stripe(app, client, fake, master):
    ann, sub = lifecycle_sub(app, fake, client)
    uid = row(app, "SELECT id FROM users WHERE email = 'ann@example.com'")["id"]
    master.post(f"/admin/users/{uid}", {"action": "plan", "plan": "premium"})
    assert row(app, "SELECT plan_source FROM users WHERE id = ?", uid)["plan_source"] == "admin"
    post_event(app, "customer.subscription.deleted", dict(sub, status="canceled"))
    assert row(app, "SELECT plan FROM users WHERE id = ?", uid)["plan"] == "premium"


def test_existing_paid_plans_become_set_by_hand():
    """On the first start with subscriptions, today's Premium accounts and Club accounts are comped."""
    import sqlite3
    import subscriptions
    con = sqlite3.connect(":memory:")
    con.executescript("""CREATE TABLE users (id INTEGER PRIMARY KEY, plan TEXT);
        CREATE TABLE clubs (id INTEGER PRIMARY KEY, plan TEXT, personal_user_id INTEGER);
        INSERT INTO users VALUES (1, 'premium'), (2, 'free');
        INSERT INTO clubs VALUES (1, 'club', NULL), (2, 'none', NULL), (3, 'personal', 1);""")
    subscriptions.migrate(con)
    assert [r[0] for r in con.execute("SELECT plan_source FROM users ORDER BY id")] == ["admin", ""]
    assert [r[0] for r in con.execute("SELECT plan_source FROM clubs ORDER BY id")] == ["admin", "", ""]


def buy_club(app, fake, client, name="River City Rally Club", level="intermediate"):
    prices(app, fake)
    cy = client().signup("Cy", "cy@example.com", plan="free")
    page = cy.get(f"/plans/checkout?plan=club&level={level}").get_data(as_text=True)
    assert "$75 a year" in page and "The club&#39;s name" in page or "The club's name" in page
    r = cy.post("/plans/buy", {"plan": "club", "club_name": name, "level": level})
    s = fake.pay_checkout(sid_of(r))
    return cy, s


def test_buy_a_club_account_for_a_new_club(app, client, fake):
    cy, s = buy_club(app, fake, client)
    (params, _), = fake.called("v1.checkout.sessions.create")
    assert params["subscription_data"]["metadata"] == {"owner_kind": "club", "new_club": "River City Rally Club", "buyer": str(
        row(app, "SELECT id FROM users WHERE email = 'cy@example.com'")["id"])}
    # the webhook arrives first: the club is made, Cy its admin
    post_event(app, "checkout.session.completed", fake.sessions[s["id"]])
    c = row(app, "SELECT * FROM clubs WHERE name = 'River City Rally Club'")
    assert (c["plan"], c["plan_source"], c["level"]) == ("club", "stripe", "intermediate")
    assert row(app, "SELECT role FROM club_members WHERE club_id = ?", c["id"])["role"] == "admin"
    assert fake.subs[s["subscription"]]["metadata"]["owner_id"] == str(c["id"])     # Stripe's record names it too
    # then the return page: no second club
    r = cy.get(f"/plans/done?session_id={s['id']}")
    assert r.headers["Location"].endswith(f"/clubs/{c['slug']}")
    assert row(app, "SELECT COUNT(*) AS n FROM clubs WHERE name LIKE 'River City%'")["n"] == 1
    page = cy.get(f"/clubs/{c['slug']}").get_data(as_text=True)
    assert "Club account" in page and "Manage billing" in page and "Intermediate" in page
    # a taken name is refused before paying
    r = cy.post("/plans/buy", {"plan": "club", "club_name": "river city rally club", "level": "basic"}, follow_redirects=True)
    assert b"already a club called" in r.data


def test_club_changes_level_and_seats(app, client, fake):
    cy, s = buy_club(app, fake, client, level="basic")
    cy.get(f"/plans/done?session_id={s['id']}")
    c = row(app, "SELECT * FROM clubs WHERE name = 'River City Rally Club'")
    cy.post(f"/clubs/{c['slug']}/account", {"level": "top", "extra_admins": "2", "extra_organizers": "0"})
    (sub_id, params, _), = fake.called("v1.subscriptions.update")[-1:]
    assert params["proration_behavior"] == "always_invoice"
    c = row(app, "SELECT * FROM clubs WHERE id = ?", c["id"])
    assert (c["level"], c["extra_admins"], c["extra_organizers"]) == ("top", 2, 0)
    prices_now = {i["price"]["id"]: i["quantity"] for i in fake.subs[sub_id]["items"]["data"]}
    assert prices_now == {fake_price(app, "level:top:year"): 1, fake_price(app, "seat:admin:year"): 2}
    # seats back to none: the item goes
    cy.post(f"/clubs/{c['slug']}/account", {"level": "top", "extra_admins": "0"})
    assert len(fake.subs[sub_id]["items"]["data"]) == 1
    # only the club's admins
    eve = client().signup("Eve", "eve@example.com", plan="free")
    assert eve.post(f"/clubs/{c['slug']}/account", {"level": "basic"}).status_code == 403
    # the club's account ends
    post_event(app, "customer.subscription.deleted", dict(fake.subs[sub_id], status="canceled"))
    assert row(app, "SELECT plan FROM clubs WHERE id = ?", c["id"])["plan"] == "none"


def test_without_stripe_nothing_can_be_bought(app, client):
    ann = client().signup("Ann", "ann@example.com", plan="free")
    assert "Not available yet" in ann.get("/plans/checkout?plan=premium").get_data(as_text=True)
    r = ann.post("/plans/buy", {"plan": "premium", "period": "month"})
    assert r.status_code == 302 and "/about" in r.headers["Location"]
