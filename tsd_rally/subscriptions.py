"""Plan subscriptions: Premium for a person, and a Club account (a level, plus add-on seats) for a club, paid
through Stripe Billing on CarRallys' own Stripe account (not the clubs' Connect accounts, payments.py).
See docs/design/plan-subscriptions.md.

Prices are "slots" (plan_prices): premium:month, premium:year, level:<key>:year for each club level, and
seat:admin:year and seat:organizer:year. A site admin points each slot at a Stripe Price, choosing one made
in Stripe's Dashboard or having the app make it (Site admin › Prices). Stripe never changes a Price's
amount: a new amount is a new Price, and subscribers stay where they are until moved.

Buying is Stripe Checkout (Stripe's page) in subscription mode: Premium monthly or yearly for the signed-in
person; a Club account (a level, yearly) for a new club, which is made when the payment goes through, with
the buyer as its admin. Managing is Stripe's billing portal (Manage billing: the card, invoices, cancelling,
and Premium's month or year); a paid club's level and seats change on its page here.

What Stripe says decides the plan: the subscription's status and its prices (apply()). Active or past due
(Stripe retrying a failed payment) keeps the plan; cancelled, unpaid or never paid drops it, to Free or to
"No account". Cancelling in the portal keeps it to the end of the paid period. A plan a site admin set by
hand (plan_source 'admin') is never changed here.
"""
import logging
import re
import uuid

from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for

import auth
import db
import payments
import perms
import seats

bp = Blueprint("subscriptions", __name__)
log = logging.getLogger(__name__)

ENTITLED = ("active", "trialing", "past_due")
PERIOD_WORDS = {"month": "a month", "year": "a year"}


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS plan_prices (
    slot TEXT PRIMARY KEY,             -- premium:month, premium:year, level:<key>:year, seat:admin:year, seat:organizer:year
    price_id TEXT NOT NULL,
    product_id TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL,
    interval TEXT NOT NULL,            -- month | year
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY,
    stripe_id TEXT NOT NULL UNIQUE,
    customer_id TEXT NOT NULL DEFAULT '',
    owner_kind TEXT NOT NULL,          -- user | club
    owner_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT '',
    slots TEXT NOT NULL DEFAULT '',    -- the slots it pays for, with quantities: premium:year or level:basic:year,seat:admin:year*2
    period_end TEXT,                   -- UTC: paid up to
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_subscriptions_owner ON subscriptions(owner_kind, owner_id);
CREATE TABLE IF NOT EXISTS billing_settings (
    key TEXT PRIMARY KEY,              -- portal_premium, portal_club: Stripe billing portal configurations
    value TEXT NOT NULL
);
""")
    for table in ("users", "clubs"):
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if "plan_source" not in have:
            # 'admin': set by a site admin (comped; never changed by Stripe); 'stripe': paid; '': Free / none
            con.execute(f"ALTER TABLE {table} ADD COLUMN plan_source TEXT NOT NULL DEFAULT ''")
            paid = "plan = 'premium'" if table == "users" else "plan = 'club' AND personal_user_id IS NULL"
            con.execute(f"UPDATE {table} SET plan_source = 'admin' WHERE {paid}")
        if "stripe_customer_id" not in have:
            con.execute(f"ALTER TABLE {table} ADD COLUMN stripe_customer_id TEXT")


# ---------------------------------------------------------------- prices

def slots():
    """[(slot, label)] every price the site needs, in order."""
    out = [("premium:month", "Premium, monthly"), ("premium:year", "Premium, yearly")]
    out += [(f"level:{lv['key']}:year", f"Club account, {lv['name']}, yearly") for lv in seats.levels()]
    out += [("seat:admin:year", "Add-on administrator seat, yearly"), ("seat:organizer:year", "Add-on organizer seat, yearly")]
    return out


def day(stamp):
    """'2027-01-28 20:41:05' (UTC) as 'Jan 28, 2027'."""
    from datetime import datetime
    try:
        d = datetime.strptime((stamp or "")[:10], "%Y-%m-%d")
    except ValueError:
        return ""
    return f"{d:%b} {d.day}, {d.year}"


def price(slot):
    return db.one("SELECT * FROM plan_prices WHERE slot = ?", slot)


def money(cents):
    if cents is None:
        return ""
    return f"${cents // 100:,}" if cents % 100 == 0 else f"${cents / 100:,.2f}"


def price_words(slot):
    """'$0.99 a month' for a slot with a price, else ''."""
    p = price(slot)
    return f"{money(p['amount_cents'])} {PERIOD_WORDS.get(p['interval'], '')}".strip() if p else ""


def premium_words():
    """'$0.99 a month or $10.99 a year', or the placeholder until prices are set."""
    import plans
    words = [w for w in (price_words("premium:month"), price_words("premium:year")) if w]
    return " or ".join(words) if words else plans.PREMIUM_PRICE


def level_words(level):
    return price_words(f"level:{level['key']}:year") or "Price to be set"


def club_from_words():
    """'$50 a year and up': the cheapest offered level with a price ('' when none has one)."""
    priced = [p for p in (price(f"level:{lv['key']}:year") for lv in seats.levels(offered=True)) if p]
    if not priced:
        return ""
    low = min(priced, key=lambda p: p["amount_cents"])
    return f"{money(low['amount_cents'])} a year" + (" and up" if len(priced) > 1 else "")


def on():
    """Can people buy plans now: Stripe is set up and Premium has a price."""
    return payments.enabled() and price("premium:month") is not None or (
        payments.enabled() and price("premium:year") is not None)


def _slot_of_price(price_id):
    row = db.one("SELECT slot FROM plan_prices WHERE price_id = ?", price_id)
    return row["slot"] if row else None


# ---------------------------------------------------------------- applying what Stripe says

def _period_end(sub):
    end = sub.get("current_period_end")
    if not end:                         # newer API versions keep it on each item
        ends = [i.get("current_period_end") for i in payments._at(sub, "items", "data") or [] if i.get("current_period_end")]
        end = max(ends) if ends else None
    if not end:
        return None
    from datetime import datetime, timezone
    return datetime.fromtimestamp(int(end), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def apply(sub):
    """Record a Stripe subscription and set its owner's plan from it. Safe to call again with the same one."""
    sub = payments._d(sub)
    meta = sub.get("metadata") or {}
    kind, owner = meta.get("owner_kind"), meta.get("owner_id")
    row = db.one("SELECT * FROM subscriptions WHERE stripe_id = ?", sub["id"])
    if row is not None:
        kind, owner = row["owner_kind"], row["owner_id"]
    if kind not in ("user", "club") or not str(owner or "").isdigit():
        log.warning("Subscription %s has no owner we know", sub["id"])
        return None
    owner = int(owner)
    items = []
    for it in payments._at(sub, "items", "data") or []:
        slot = _slot_of_price(payments._id_of(it.get("price")) if not isinstance(it.get("price"), dict) else it["price"]["id"])
        if slot:
            items.append((slot, int(it.get("quantity") or 1)))
    slots_text = ",".join(f"{s}*{q}" if q != 1 else s for s, q in items)
    values = dict(customer_id=payments._id_of(sub.get("customer")) or "", status=sub.get("status") or "",
                  slots=slots_text, period_end=_period_end(sub), cancel_at_period_end=1 if sub.get("cancel_at_period_end") else 0,
                  updated_at=db.now())
    if row is None:
        db.insert("subscriptions", stripe_id=sub["id"], owner_kind=kind, owner_id=owner, created_at=db.now(), **values)
    else:
        db.update("subscriptions", "id = ?", [row["id"]], **values)
    entitled = values["status"] in ENTITLED
    if kind == "user":
        _apply_user(owner, entitled, values["customer_id"])
    else:
        _apply_club(owner, entitled, items, values["customer_id"])
    return db.one("SELECT * FROM subscriptions WHERE stripe_id = ?", sub["id"])


def _apply_user(uid, entitled, customer):
    u = db.one("SELECT * FROM users WHERE id = ?", uid)
    if u is None or u["plan_source"] == "admin":
        return
    if customer and not u["stripe_customer_id"]:
        db.update("users", "id = ?", [uid], stripe_customer_id=customer)
    # another of their subscriptions may still pay for it
    still = entitled or db.one("SELECT 1 FROM subscriptions WHERE owner_kind = 'user' AND owner_id = ? AND status IN "
                               "('active', 'trialing', 'past_due')", uid)
    if still and (u["plan"] != "premium" or u["plan_source"] != "stripe"):
        db.update("users", "id = ?", [uid], plan="premium", plan_source="stripe")
        auth.send_mail(u["email"], "CarRallys: Premium is on",
                       f"Hi {u['name'].split()[0]},\n\nThanks: your account has Premium. Your own events, live on the "
                       "teams' phones, clue trails and course marker rallies are all yours now.\n\nManage billing (the "
                       "card, invoices, monthly or yearly, cancelling) from My account:\n"
                       + _url(url_for("avatar.account")) + "\n\nCarRallys")
    elif not still and u["plan_source"] == "stripe":
        db.update("users", "id = ?", [uid], plan="free", plan_source="")
        auth.send_mail(u["email"], "CarRallys: Premium has ended",
                       f"Hi {u['name'].split()[0]},\n\nYour Premium subscription has ended, so your account is on Free. "
                       "Your courses and events are all still there. To take Premium again:\n"
                       + _url(url_for("checkout.checkout", plan="premium")) + "\n\nCarRallys")


def _apply_club(cid, entitled, items, customer):
    c = db.one("SELECT * FROM clubs WHERE id = ?", cid)
    if c is None or c["plan_source"] == "admin":
        return
    if customer and not c["stripe_customer_id"]:
        db.update("clubs", "id = ?", [cid], stripe_customer_id=customer)
    level = next((s.split(":")[1] for s, q in items if s.startswith("level:")), None)
    extra = {"admin": 0, "organizer": 0}
    for s, q in items:
        if s.startswith("seat:"):
            extra[s.split(":")[1]] = q
    if entitled and level:
        db.update("clubs", "id = ?", [cid], plan="club", plan_source="stripe", level=level,
                  extra_admins=extra["admin"], extra_organizers=extra["organizer"])
    elif not entitled and c["plan_source"] == "stripe":
        db.update("clubs", "id = ?", [cid], plan="none", plan_source="", extra_admins=0, extra_organizers=0)
        for to in payments._club_admin_emails(c):
            auth.send_mail(to, f"{c['name']}: the Club account has ended",
                           f"The {c['name']} Club account has ended, so the club has its courses and members but no "
                           "events, seats or online payment. Its events and registrations are kept. To take a Club "
                           "account again, ask CarRallys.\n\nCarRallys")


def _url(path):
    import registration
    return registration.public_url(path)


# ---------------------------------------------------------------- buying

def _checkout(line_items, meta, customer=None, email=None):
    params = {
        "mode": "subscription",
        "line_items": line_items,
        "success_url": _url(url_for("subscriptions.done")) + "?session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": _url(url_for("checkout.checkout", plan="premium" if meta["owner_kind"] == "user" else "club")),
        "metadata": meta,
        "subscription_data": {"metadata": meta},
        "allow_promotion_codes": True,
    }
    if customer:
        params["customer"] = customer
    elif email:
        params["customer_email"] = email
    s = payments._d(payments._call("create checkout", payments.client().v1.checkout.sessions.create, params,
                                   {"idempotency_key": payments._key("checkout", meta["owner_kind"], meta.get("owner_id", "new"),
                                                                     uuid.uuid4().hex[:12])}))
    return s["url"]


@bp.route("/plans/buy", methods=["POST"])
@auth.login_required
def buy():
    """From the checkout page: off to Stripe Checkout for Premium (month or year) or a new club's account."""
    f = request.form
    if not on():
        flash("Plans can't be bought here yet.")
        return redirect(url_for("about") + "#membership")
    try:
        if f.get("plan") == "premium":
            if db.one("SELECT 1 FROM subscriptions WHERE owner_kind = 'user' AND owner_id = ? AND status IN "
                      "('active', 'trialing', 'past_due')", g.user["id"]) or g.user["plan_source"] == "admin":
                flash("Your account already has Premium.")
                return redirect(url_for("avatar.account"))
            p = price(f"premium:{'year' if f.get('period') == 'year' else 'month'}")
            if p is None:
                flash("That isn't on offer.")
                return redirect(url_for("checkout.checkout", plan="premium"))
            go = _checkout([{"price": p["price_id"], "quantity": 1}],
                           {"owner_kind": "user", "owner_id": str(g.user["id"]), "buyer": str(g.user["id"])},
                           customer=g.user["stripe_customer_id"], email=g.user["email"])
        elif f.get("plan") == "club":
            name = re.sub(r"\s+", " ", (f.get("club_name") or "").strip())[:80]
            lv = seats.offered(f.get("level") or "")
            p = price(f"level:{lv['key']}:year") if lv else None
            if len(name) < 3:
                flash("Give the club's name.")
                return redirect(url_for("checkout.checkout", plan="club", level=f.get("level")))
            if db.one("SELECT 1 FROM clubs WHERE name = ?", name):
                flash(f"There's already a club called {name}. If it's yours, ask its admins; otherwise choose another name.")
                return redirect(url_for("checkout.checkout", plan="club", level=f.get("level")))
            if p is None:
                flash("That level isn't on offer.")
                return redirect(url_for("checkout.checkout", plan="club"))
            go = _checkout([{"price": p["price_id"], "quantity": 1}],
                           {"owner_kind": "club", "new_club": name, "buyer": str(g.user["id"])}, email=g.user["email"])
        else:
            abort(400)
    except payments.PaymentError as err:
        flash(str(err))
        return redirect(url_for("checkout.checkout", plan=f.get("plan") or "premium"))
    return redirect(go, code=303)


def complete(session):
    """A Checkout Session finished: for a new club, make the club (the buyer its admin); then apply its
    subscription. Safe to call more than once (the return page and the webhook both do)."""
    session = payments._d(session)
    if session.get("mode") != "subscription" or session.get("status") != "complete":
        return None
    meta = session.get("metadata") or {}
    sub_id = payments._id_of(session.get("subscription"))
    if not sub_id:
        return None
    if db.one("SELECT 1 FROM subscriptions WHERE stripe_id = ?", sub_id):
        return db.one("SELECT * FROM subscriptions WHERE stripe_id = ?", sub_id)
    c = payments.client()
    sub = payments._d(payments._call("retrieve subscription", c.v1.subscriptions.retrieve, sub_id))
    if meta.get("owner_kind") == "club" and meta.get("new_club"):
        buyer = db.one("SELECT * FROM users WHERE id = ?", int(meta.get("buyer") or 0))
        if buyer is None:
            log.error("Checkout %s: the buyer is gone", session.get("id"))
            return None
        cid = _new_club(meta["new_club"], buyer, payments._id_of(session.get("customer")))
        sub["metadata"] = dict(sub.get("metadata") or {}, owner_kind="club", owner_id=str(cid))
        try:                                # so Stripe's records name the club too
            payments._call("tag subscription", c.v1.subscriptions.update, sub_id,
                           {"metadata": {"owner_kind": "club", "owner_id": str(cid), "new_club": ""}})
        except payments.PaymentError:
            pass
    return apply(sub)


def _new_club(name, buyer, customer):
    """The club a Club account was bought for, with the buyer as its admin (a name taken meanwhile gets a number)."""
    import clubs
    base, n = name, 2
    while db.one("SELECT 1 FROM clubs WHERE name = ?", name):
        name = f"{base} ({n})"
        n += 1
    slug = clubs.slugify(name)
    cid = db.insert("clubs", name=name, slug=slug, plan="none", plan_source="", stripe_customer_id=customer,
                    created_at=db.now())
    db.insert("club_members", club_id=cid, user_id=buyer["id"], role="admin", status="active", joined_at=db.now())
    auth.send_mail(buyer["email"], f"{name} is on CarRallys",
                   f"Hi {buyer['name'].split()[0]},\n\nThanks: {name} has a Club account, and you're its admin. Add your "
                   "members and organizers, and set up the club's events, from its page:\n"
                   + _url(url_for("clubs.club", slug=slug)) + "\n\nCarRallys")
    return cid


@bp.route("/plans/done")
@auth.login_required
def done():
    """Back from Stripe Checkout: ask Stripe how it went (the address isn't trusted)."""
    sid = request.args.get("session_id") or ""
    if not sid.startswith("cs_"):
        return redirect(url_for("events.dashboard"))
    try:
        s = payments._d(payments._call("retrieve checkout", payments.client().v1.checkout.sessions.retrieve, sid))
    except payments.PaymentError as err:
        flash(str(err))
        return redirect(url_for("events.dashboard"))
    meta = s.get("metadata") or {}
    if meta.get("buyer") != str(g.user["id"]):
        abort(404)
    row = complete(s)
    if row is None:
        flash("We haven't heard from Stripe yet. We'll email you as soon as it's through.")
        return redirect(url_for("events.dashboard"))
    if row["owner_kind"] == "club":
        club = db.one("SELECT * FROM clubs WHERE id = ?", row["owner_id"])
        flash(f"Thanks: {club['name']} has a Club account, and you're its admin.")
        return redirect(url_for("clubs.club", slug=club["slug"]))
    flash("Thanks: your account has Premium.")
    return redirect(url_for("avatar.account"))


# ---------------------------------------------------------------- managing

def subscription_of(kind, owner_id):
    """The owner's current (or latest) subscription row."""
    return db.one("SELECT * FROM subscriptions WHERE owner_kind = ? AND owner_id = ? ORDER BY "
                  "(status IN ('active', 'trialing', 'past_due')) DESC, id DESC LIMIT 1", kind, owner_id)


def _portal_config(kind):
    """Our billing portal configuration for people (Premium: switch month and year) or clubs (no switching
    there: a club's level and seats change on its page), made in Stripe on first use."""
    key = f"portal_{kind}"
    row = db.one("SELECT value FROM billing_settings WHERE key = ?", key)
    if row:
        return row["value"]
    features = {"payment_method_update": {"enabled": True}, "invoice_history": {"enabled": True},
                "customer_update": {"enabled": True, "allowed_updates": ["email", "address", "name"]},
                "subscription_cancel": {"enabled": True, "mode": "at_period_end",
                                        "cancellation_reason": {"enabled": True, "options": [
                                            "too_expensive", "missing_features", "unused", "other"]}}}
    if kind == "premium":
        m, y = price("premium:month"), price("premium:year")
        if m and y and m["product_id"] and m["product_id"] == y["product_id"]:
            features["subscription_update"] = {"enabled": True, "default_allowed_updates": ["price"],
                                               "proration_behavior": "create_prorations",
                                               "products": [{"product": m["product_id"], "prices": [m["price_id"], y["price_id"]]}]}
    conf = payments._d(payments._call("create portal configuration", payments.client().v1.billing_portal.configurations.create,
                                      {"business_profile": {"headline": "CarRallys: manage your plan"}, "features": features},
                                      {"idempotency_key": payments._key("portal", kind, uuid.uuid4().hex[:8])}))
    db.run("INSERT OR REPLACE INTO billing_settings (key, value) VALUES (?, ?)", key, conf["id"])
    return conf["id"]


@bp.route("/plans/billing", methods=["POST"])
@auth.login_required
def billing():
    """Manage billing: Stripe's billing portal for the person's Premium, or a club's account (its admins)."""
    club = None
    if request.form.get("club"):
        club = db.one("SELECT * FROM clubs WHERE slug = ?", request.form["club"])
        if club is None or not perms.is_club_admin(g.user, club["id"]):
            abort(403)
        customer, back, kind = club["stripe_customer_id"], url_for("clubs.club", slug=club["slug"]), "club"
    else:
        customer, back, kind = g.user["stripe_customer_id"], url_for("avatar.account"), "premium"
    if not customer or not payments.enabled():
        flash("There's no billing to manage yet.")
        return redirect(back)
    try:
        s = payments._d(payments._call("open billing portal", payments.client().v1.billing_portal.sessions.create,
                                       {"customer": customer, "return_url": _url(back), "configuration": _portal_config(kind)}))
    except payments.PaymentError as err:
        flash(str(err))
        return redirect(back)
    return redirect(s["url"], code=303)


@bp.route("/clubs/<slug>/account", methods=["POST"])
@auth.login_required
def change_club(slug):
    """A paid club's admin changes its level or add-on seats: the subscription changes, and the difference is
    charged (or credited) now."""
    club = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if club is None or not perms.is_club_admin(g.user, club["id"]):
        abort(403)
    row = subscription_of("club", club["id"])
    if row is None or row["status"] not in ENTITLED or club["plan_source"] != "stripe":
        flash("The club's account isn't paid through CarRallys, so it can't be changed here.")
        return redirect(url_for("clubs.club", slug=slug) + "#account")
    f = request.form
    want = {}
    lv = seats.offered(f.get("level") or club["level"])
    if lv is None or price(f"level:{lv['key']}:year") is None:
        flash("That level isn't on offer.")
        return redirect(url_for("clubs.club", slug=slug) + "#account")
    want[f"level:{lv['key']}:year"] = 1
    for role in ("admin", "organizer"):
        try:
            n = max(0, min(99, int(f.get(f"extra_{role}s") or 0)))
        except ValueError:
            n = 0
        if n and price(f"seat:{role}:year") is None:
            flash("Add-on seats aren't on offer yet.")
            return redirect(url_for("clubs.club", slug=slug) + "#account")
        if n:
            want[f"seat:{role}:year"] = n
    c = payments.client()
    try:
        sub = payments._d(payments._call("retrieve subscription", c.v1.subscriptions.retrieve, row["stripe_id"]))
        items = []
        have = {}
        for it in payments._at(sub, "items", "data") or []:
            pid = it["price"]["id"] if isinstance(it.get("price"), dict) else it.get("price")
            have[_slot_of_price(pid) or pid] = it
        # the level: swap the old level's item for the new price
        old_level = next((s for s in have if str(s).startswith("level:")), None)
        new_level = next(s for s in want if s.startswith("level:"))
        if old_level != new_level:
            if old_level:
                items.append({"id": have[old_level]["id"], "price": price(new_level)["price_id"], "quantity": 1})
            else:
                items.append({"price": price(new_level)["price_id"], "quantity": 1})
        for role in ("admin", "organizer"):
            s = f"seat:{role}:year"
            n = want.get(s, 0)
            if s in have and n == 0:
                items.append({"id": have[s]["id"], "deleted": True})
            elif s in have and int(have[s].get("quantity") or 1) != n:
                items.append({"id": have[s]["id"], "quantity": n})
            elif s not in have and n:
                items.append({"price": price(s)["price_id"], "quantity": n})
        if not items:
            flash("Nothing changed.")
            return redirect(url_for("clubs.club", slug=slug) + "#account")
        sub = payments._call("change subscription", c.v1.subscriptions.update, row["stripe_id"],
                             {"items": items, "proration_behavior": "always_invoice"},
                             {"idempotency_key": payments._key("club-change", club["id"], uuid.uuid4().hex[:12])})
    except payments.PaymentError as err:
        flash(f"The change didn't go through: {err}")
        return redirect(url_for("clubs.club", slug=slug) + "#account")
    apply(sub)
    flash("The club's account is changed. The difference for the rest of the year is charged (or credited) now.")
    return redirect(url_for("clubs.club", slug=slug) + "#account")


# ---------------------------------------------------------------- webhooks (payments.webhook passes these on)

EVENTS = ("checkout.session.completed", "customer.subscription.created", "customer.subscription.updated",
          "customer.subscription.deleted", "invoice.paid", "invoice.payment_failed")


def handle_event(ev):
    kind, obj = ev["type"], payments._at(ev, "data", "object") or {}
    if kind == "checkout.session.completed":
        complete(obj)
    elif kind.startswith("customer.subscription."):
        if (obj.get("metadata") or {}).get("owner_kind") or db.one("SELECT 1 FROM subscriptions WHERE stripe_id = ?", obj["id"]):
            apply(obj)
    elif kind == "invoice.payment_failed":
        _payment_failed(obj)
    elif kind == "invoice.paid":
        sub_id = _invoice_subscription(obj)
        if sub_id and db.one("SELECT 1 FROM subscriptions WHERE stripe_id = ?", sub_id):
            apply(payments.client().v1.subscriptions.retrieve(sub_id))


def _invoice_subscription(inv):
    return (payments._id_of(inv.get("subscription"))
            or payments._at(inv, "parent", "subscription_details", "subscription"))


def _payment_failed(inv):
    row = db.one("SELECT * FROM subscriptions WHERE stripe_id = ?", _invoice_subscription(inv) or "")
    if row is None:
        return
    if row["owner_kind"] == "user":
        u = db.one("SELECT * FROM users WHERE id = ?", row["owner_id"])
        to, what, where = ([u["email"]] if u else []), "Premium", url_for("avatar.account")
    else:
        c = db.one("SELECT * FROM clubs WHERE id = ?", row["owner_id"])
        to = payments._club_admin_emails(c) if c else []
        what, where = (f"{c['name']}'s Club account" if c else "The Club account"), url_for("clubs.club", slug=c["slug"]) if c else "/"
    for addr in to:
        auth.send_mail(addr, f"CarRallys: a payment for {what} didn't go through",
                       f"The card payment for {what} didn't go through. Stripe will try again over the next couple of "
                       "weeks; to fix it now, update the card with Manage billing:\n" + _url(where)
                       + "\n\nIf it can't be paid, the plan ends.\n\nCarRallys")


# ---------------------------------------------------------------- site admin: prices

@bp.route("/admin/prices", methods=["GET", "POST"])
@auth.login_required
def admin_prices():
    """Point each slot at a Stripe Price: one already in Stripe (from the list), or a new one made here."""
    if not perms.is_site_admin(g.user):
        abort(404)
    stripe_prices, problem = [], None
    if payments.enabled():
        try:
            got = payments._d(payments._call("list prices", payments.client().v1.prices.list,
                                             {"active": True, "type": "recurring", "limit": 100, "expand": ["data.product"]}))
            stripe_prices = [p for p in got.get("data") or [] if p.get("currency") == "usd"]
        except payments.PaymentError as err:
            problem = str(err)
    if request.method == "POST" and payments.enabled():
        f = request.form
        slot = f.get("slot") or ""
        known = dict(slots())
        if slot not in known:
            abort(400)
        interval = slot.rsplit(":", 1)[1]
        try:
            if f.get("action") == "create":
                from regextras import cents
                amount = cents(f.get("amount"))
                if not amount or amount < 50:
                    raise payments.PaymentError("Give an amount of at least $0.50, like 10.99.")
                product = _product_for(slot, known[slot])
                p = payments._d(payments._call("create price", payments.client().v1.prices.create,
                                               {"product": product, "unit_amount": amount, "currency": "usd",
                                                "recurring": {"interval": interval},
                                                "lookup_key": "carrallys_" + slot.replace(":", "_"), "transfer_lookup_key": True,
                                                "nickname": known[slot]},
                                               {"idempotency_key": payments._key("price", slot, amount, uuid.uuid4().hex[:8])}))
            else:
                pid = (f.get("price_id") or "").strip()
                p = next((x for x in stripe_prices if x["id"] == pid), None)
                if p is None:
                    raise payments.PaymentError("Choose one of the prices from Stripe.")
                if payments._at(p, "recurring", "interval") != interval or (payments._at(p, "recurring", "interval_count") or 1) != 1:
                    raise payments.PaymentError(f"That price isn't charged once a {interval}.")
            db.run("INSERT OR REPLACE INTO plan_prices (slot, price_id, product_id, amount_cents, interval, updated_at) "
                   "VALUES (?, ?, ?, ?, ?, ?)", slot, p["id"], payments._id_of(p.get("product")) or "", p["unit_amount"],
                   interval, db.now())
            if slot.startswith("premium:"):
                db.run("DELETE FROM billing_settings WHERE key = 'portal_premium'")   # remade with the new prices
            flash(f"{known[slot]}: {money(p['unit_amount'])} {PERIOD_WORDS[interval]}.")
        except payments.PaymentError as err:
            flash(str(err))
        return redirect(url_for("subscriptions.admin_prices"))
    import admin
    return render_template("admin_prices.html", nav="admin", rows=[(s, l, price(s)) for s, l in slots()],
                           stripe_prices=stripe_prices, problem=problem, on=payments.enabled(), money=money,
                           counts={"premium": db.one("SELECT COUNT(*) AS n FROM users WHERE plan_source = 'stripe'")["n"],
                                   "clubs": db.one("SELECT COUNT(*) AS n FROM clubs WHERE plan_source = 'stripe'")["n"]},
                           **admin._site_version())


def _product_for(slot, label):
    """The Stripe Product a new price goes on: the slot's current one, Premium's other price's, or a new one."""
    p = price(slot)
    if p and p["product_id"]:
        return p["product_id"]
    if slot.startswith("premium:"):
        other = price("premium:year" if slot == "premium:month" else "premium:month")
        if other and other["product_id"]:
            return other["product_id"]
        name = "CarRallys Premium"
    elif slot.startswith("level:"):
        name = "CarRallys " + label.split(", yearly")[0]
    else:
        name = "CarRallys " + label.split(", yearly")[0]
    prod = payments._d(payments._call("create product", payments.client().v1.products.create, {"name": name},
                                      {"idempotency_key": payments._key("product", slot, uuid.uuid4().hex[:8])}))
    return prod["id"]
