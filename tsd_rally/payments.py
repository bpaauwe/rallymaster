"""Online payment: phase 5 of event registration (docs/design/event-registration.md), with Stripe Connect.

Each club that takes money online has a Stripe connected account, set up by a club admin on
/clubs/<slug>/payments with Stripe's embedded onboarding. The account is made exactly as agreed with
Stripe (Accounts v2): the Express dashboard, the recipient configuration with stripe_balance.stripe_transfers,
and CarRallys (the platform) collecting fees and covering losses. A club is ready when that
stripe_transfers capability is active.

A team pays with a destination charge: the PaymentIntent is made on CarRallys' account, sends the money to
the club's account (transfer_data.destination) and keeps CarRallys' fee (application_fee_amount, FEE_PERCENT
of the amount: 12%). CarRallys pays Stripe's card fees. Amounts are worked out here, in cents, never taken
from the browser; every create call has an idempotency key.

Refunds go back to the team in full. The club's share is taken back (reverse_transfer), and CarRallys
hands back its fee less Stripe's card fee, which Stripe doesn't return: so the club is out the card fee
and CarRallys nets nothing. When CarRallys caused the cancellation (a site admin ticks it) its whole fee
goes back and the club is out nothing. A dispute: Stripe takes the money and its dispute fee from
CarRallys straight away; if the dispute is lost (or accepted), the club's share is taken back and the
dispute fee comes out of what CarRallys hands back, the same as a refund. Won disputes cost the club
nothing.

Registering with online payment: the form holds the car for HOLD_MINUTES ('held', counted toward the car
limit), then /r/<code>/pay takes the card (Stripe's Payment Element). When Stripe says the payment
succeeded (the return page or the payment_intent.succeeded webhook, whichever comes first) the car is
registered: team, car number, confirmation. A hold not paid in time is released ('unpaid').

Settings (environment variables; sandbox keys only for now):
  STRIPE_SECRET_KEY           sk_test_... or rk_test_... (any other key is refused: payments stay off)
  STRIPE_PUBLISHABLE_KEY      pk_test_..., the only key sent to browsers
  STRIPE_WEBHOOK_SECRET       whsec_... for /stripe/webhook (snapshot events: payments, refunds, disputes,
                              payouts of connected accounts)
  STRIPE_THIN_WEBHOOK_SECRET  whsec_... for /stripe/webhook/thin (v2 thin events: connected accounts)
  RALLY_FEE_PERCENT           CarRallys' fee (default 12)
Without the keys, online payment is simply off and events take money at check-in, as before.
"""
import json
import logging
import uuid
from datetime import timedelta

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request,
                   url_for)

import auth
import db
import perms

bp = Blueprint("payments", __name__)
log = logging.getLogger(__name__)

API_VERSION = "2026-12-16.endive"       # pinned; webhook endpoints are made on the same version
HOLD_MINUTES = 20                       # a car held while its driver pays
CHECK_MINUTES = 10                      # pressing Pay keeps the hold at least this long (for 3-D Secure)
TEST_PREFIXES = ("sk_test_", "rk_test_")

_fake = None                            # tests put a stand-in for Stripe's client here
_clients = {}


class PaymentError(Exception):
    """Something Stripe wouldn't do; the message is for people."""


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    registration_id INTEGER REFERENCES registrations(id) ON DELETE SET NULL,
    event_id INTEGER REFERENCES events(id) ON DELETE SET NULL,
    club_id INTEGER REFERENCES clubs(id) ON DELETE SET NULL,
    account_id TEXT NOT NULL,                 -- the club's connected account when paid
    intent_id TEXT UNIQUE,                    -- the PaymentIntent
    kind TEXT NOT NULL DEFAULT 'entry',       -- entry | difference (a change that costs more)
    status TEXT NOT NULL DEFAULT 'open',      -- open | succeeded | cancelled
    amount_cents INTEGER NOT NULL,
    fee_cents INTEGER NOT NULL DEFAULT 0,     -- CarRallys' application fee
    stripe_fee_cents INTEGER,                 -- Stripe's card fee (from the balance transaction)
    charge_id TEXT, transfer_id TEXT, application_fee_id TEXT,
    refunded_cents INTEGER NOT NULL DEFAULT 0,
    fee_refunded_cents INTEGER NOT NULL DEFAULT 0,
    disputed_cents INTEGER NOT NULL DEFAULT 0,  -- lost disputes
    error TEXT NOT NULL DEFAULT '',           -- the last failed attempt's message
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    paid_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_payments_reg ON payments(registration_id);
CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY,
    payment_id INTEGER NOT NULL REFERENCES payments(id) ON DELETE CASCADE,
    registration_id INTEGER REFERENCES registrations(id) ON DELETE SET NULL,
    refund_id TEXT UNIQUE,
    amount_cents INTEGER NOT NULL,
    fee_refund_cents INTEGER NOT NULL DEFAULT 0,  -- CarRallys' fee handed back to the club
    carrallys_pays INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | done | failed
    reason TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'carrallys', -- carrallys | stripe (made in Stripe's Dashboard)
    by_user INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS disputes (
    id INTEGER PRIMARY KEY,
    payment_id INTEGER REFERENCES payments(id) ON DELETE CASCADE,
    dispute_id TEXT NOT NULL UNIQUE,
    amount_cents INTEGER NOT NULL,
    fee_cents INTEGER NOT NULL DEFAULT 0,     -- Stripe's dispute fee
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    recovered_cents INTEGER NOT NULL DEFAULT 0,  -- taken back from the club
    fee_back_cents INTEGER NOT NULL DEFAULT 0,   -- CarRallys' fee handed back
    created_at TEXT NOT NULL,
    closed_at TEXT
);
CREATE TABLE IF NOT EXISTS payments_site (
    id TEXT NOT NULL                          -- random, made once: starts every idempotency key from this site
);
CREATE TABLE IF NOT EXISTS stripe_events (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    received_at TEXT NOT NULL
);
""")
    if con.execute("SELECT COUNT(*) FROM payments_site").fetchone()[0] == 0:
        con.execute("INSERT INTO payments_site (id) VALUES (?)", (uuid.uuid4().hex[:12],))
    for table, col, decl in (("clubs", "stripe_account_id", "TEXT"), ("clubs", "stripe_ready", "INTEGER NOT NULL DEFAULT 0"),
                             ("clubs", "stripe_needs", "TEXT NOT NULL DEFAULT ''"),   # '' | due | past_due
                             ("clubs", "stripe_checked_at", "TEXT"),
                             ("clubs", "stripe_was_ready", "INTEGER NOT NULL DEFAULT 0"),   # ready at least once
                             ("event_registration", "pay_online", "INTEGER NOT NULL DEFAULT 0"),
                             ("registrations", "held_until", "TEXT")):
        if col not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


# ---------------------------------------------------------------- settings and the client

def _cfg(name):
    return (current_app.config.get(name) or "").strip()


def key_ok(key):
    return bool(key) and key.startswith(TEST_PREFIXES)


def enabled():
    """Online payment is on: a sandbox secret key and a publishable key are set."""
    key = _cfg("STRIPE_SECRET_KEY")
    if key and not key_ok(key):
        log.error("STRIPE_SECRET_KEY isn't a sandbox key (sk_test_ or rk_test_): online payment is off")
        return False
    return _fake is not None or (key_ok(key) and _cfg("STRIPE_PUBLISHABLE_KEY").startswith("pk_test_"))


def client():
    if _fake is not None:
        return _fake
    key = _cfg("STRIPE_SECRET_KEY")
    if not key_ok(key):
        raise PaymentError("Online payment isn't set up on this site.")
    if key not in _clients:
        import stripe
        _clients[key] = stripe.StripeClient(key, stripe_version=API_VERSION, max_network_retries=3)
    return _clients[key]


def _key(*parts):
    """An idempotency key: the same request from this site (a retry, a double click) gets the same key, and no
    other site or database sharing the Stripe account (a test copy, a rebuilt database) can collide with it."""
    row = db.one("SELECT id FROM payments_site")
    return "-".join(["carrallys", row["id"] if row else "x"] + [str(p) for p in parts])


def fee_percent():
    try:
        return float(current_app.config.get("FEE_PERCENT") or 12)
    except (TypeError, ValueError):
        return 12.0


def fee_for(cents):
    """CarRallys' fee on an amount, rounded to the nearest cent."""
    return int(cents * fee_percent() / 100 + 0.5)


def _d(obj):
    """A Stripe object (or a dict) as plain dicts and lists."""
    if obj is None:
        return {}
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return obj


def _at(d, *path):
    for p in path:
        if isinstance(d, dict):
            d = d.get(p)
        else:
            return None
    return d


def _call(what, fn, *args, **kwargs):
    """Call Stripe. Card errors and connection troubles become PaymentError with words for people; an
    invalid request is logged as a bug."""
    import stripe
    try:
        return fn(*args, **kwargs)
    except stripe.CardError as err:
        raise PaymentError(err.user_message or "The card was declined.") from err
    except (stripe.APIConnectionError, stripe.RateLimitError) as err:
        log.warning("Stripe unreachable (%s): %s", what, err)
        raise PaymentError("We couldn't reach Stripe, the payment service. Try again in a minute.") from err
    except stripe.InvalidRequestError as err:
        log.error("Stripe refused %s (a bug?): %s", what, err)
        raise PaymentError("Stripe refused that. The site's admin has been told.") from err
    except stripe.StripeError as err:
        log.error("Stripe error (%s): %s", what, err)
        raise PaymentError("Stripe couldn't do that just now. Try again in a minute.") from err


# ---------------------------------------------------------------- clubs: the connected account

def club_ready(club):
    """Can the club take money online: Stripe says its account is ready, and a club admin has accepted the
    Club Payment Services Agreement (the version clubs must accept)."""
    import agreements
    return (bool(club) and enabled() and bool(club["stripe_account_id"]) and bool(club["stripe_ready"])
            and agreements.accepted(club) is not None)


def club_of_event(e):
    return db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])


def online_for(e, s):
    """Does this event take money online now: turned on, and the club's account ready?"""
    return bool(s) and bool(s["pay_online"]) and club_ready(club_of_event(e))


def ensure_account(club, user):
    """The club's connected account, made once with the agreed configuration."""
    if club["stripe_account_id"]:
        return club["stripe_account_id"]
    params = {                             # (no business_url: Stripe rejects addresses it can't check, and asks itself)
        "display_name": club["name"][:100],
        "contact_email": user["email"],
        "dashboard": "express",
        "identity": {"country": "US"},
        "configuration": {"recipient": {"capabilities": {"stripe_balance": {"stripe_transfers": {"requested": True}}}}},
        "defaults": {"currency": "usd", "locales": ["en-US"],
                     "responsibilities": {"fees_collector": "application", "losses_collector": "application"},
                     "profile": {"product_description": f"Entry fees and meals for {club['name'][:80]}'s car rally events, "
                                                        "taken through CarRallys."}},
        "include": ["configuration.recipient", "requirements", "identity", "defaults"],
        "metadata": {"club_id": str(club["id"]), "club_slug": club["slug"]},
    }
    acct = _d(_call("create account", client().v2.core.accounts.create, params,
                    {"idempotency_key": _key("club-account", club["id"], _digest(params))}))
    db.update("clubs", "id = ?", [club["id"]], stripe_account_id=acct["id"])
    _save_status(club["id"], acct)
    return acct["id"]


def _digest(params):
    import hashlib
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]


def account_details(acct):
    """What Stripe says about a v2 account: the stripe_transfers status, what it needs from the club now, and
    what it is checking itself."""
    status = _at(acct, "configuration", "recipient", "capabilities", "stripe_balance", "stripe_transfers", "status")
    from_club, checking, deadlines = [], [], []
    for r in _at(acct, "requirements", "entries") or []:
        when = _at(r, "minimum_deadline", "status")
        if when not in ("currently_due", "past_due"):
            continue
        words = (r.get("description") or "").replace("_", " ").replace(".", " ")
        if r.get("awaiting_action_from") == "stripe":
            checking.append(words)           # submitted: Stripe is verifying it
        else:
            from_club.append(words)
            deadlines.append(when)
    return {"status": status or "", "from_club": from_club, "checking": checking, "name": acct.get("display_name") or "",
            "needs": "past_due" if "past_due" in deadlines else "due" if deadlines else ""}


def account_status(acct):
    """(ready, needs) from a v2 account: ready when stripe_transfers is active; needs is 'past_due' or 'due'
    when Stripe is waiting for the club, '' otherwise (nothing due, or only Stripe's own checks)."""
    d = account_details(acct)
    return d["status"] == "active", d["needs"]


def _save_status(club_id, acct):
    ready, needs = account_status(acct)
    before = db.one("SELECT * FROM clubs WHERE id = ?", club_id)
    db.update("clubs", "id = ?", [club_id], stripe_ready=1 if ready else 0, stripe_needs=needs,
              stripe_checked_at=db.now(), stripe_was_ready=1 if ready or (before and before["stripe_was_ready"]) else 0)
    # a club that was taking payments and now needs something (while it's onboarding, the page says it)
    if before and before["stripe_ready"] and (not ready or (needs and needs != before["stripe_needs"])):
        _tell_club_admins(before, "Stripe needs more from the club",
                          "Stripe needs more information about the club before it can keep paying out entry fees"
                          + (" (online payment is paused until then)" if not ready else "") + ".\n\nFinish it here:\n"
                          + _payments_link(before))
    return ready, needs


def refresh_account(club):
    if not club["stripe_account_id"]:
        return False, ""
    acct = _d(_call("retrieve account", client().v2.core.accounts.retrieve, club["stripe_account_id"],
                    {"include": ["configuration.recipient", "requirements"]}))
    _save_status(club["id"], acct)
    d = account_details(acct)
    log.info("Stripe account %s of club %s: stripe_transfers %s, from the club %s, Stripe checking %s",
             club["stripe_account_id"], club["id"], d["status"], d["from_club"], d["checking"])
    return d


def account_session(club):
    s = _call("create account session", client().v1.account_sessions.create,
              {"account": club["stripe_account_id"],
               "components": {"account_onboarding": {"enabled": True}, "notification_banner": {"enabled": True},
                              "account_management": {"enabled": True}}},
              {"idempotency_key": _key("account-session", uuid.uuid4().hex)})
    return _d(s)["client_secret"]


def _payments_link(club):
    import registration
    return registration.public_url(url_for("payments.club_page", slug=club["slug"]))


def _club_admin_emails(club):
    return [r["email"] for r in db.all("SELECT u.email FROM club_members m JOIN users u ON u.id = m.user_id "
                                       "WHERE m.club_id = ? AND m.role = 'admin' AND m.status = 'active'", club["id"])]


def _tell_club_admins(club, subject, body):
    for to in _club_admin_emails(club):
        auth.send_mail(to, f"{club['name']}: {subject}", body + "\n\nCarRallys")


def _tell_site_admin(subject, body):
    to = current_app.config.get("ADMIN_EMAIL")
    if to:
        auth.send_mail(to, f"CarRallys payments: {subject}", body)


@bp.route("/clubs/<slug>/payments", methods=["GET", "POST"])
@auth.login_required
def club_page(slug):
    club = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if club is None:
        abort(404)
    if not perms.is_club_admin(g.user, club["id"]):
        abort(403)
    import agreements
    problem, details = None, None
    if request.method == "POST" and enabled():
        # the agreement first: ticked, and for the version that was on the page
        version = agreements.current()
        if version is None:
            problem = "The Club Payment Services Agreement isn't published yet, so payments can't be set up."
        elif request.form.get("agree") != "1":
            problem = "Tick the box to accept the Club Payment Services Agreement first."
        elif request.form.get("version", type=int) != version["version"]:
            problem = "The agreement has changed since this page was opened: read the new version, then accept it."
        else:
            if agreements.accepted(club) is None or agreements.accepted(club)["version"] != version["version"]:
                agreements.accept(club, g.user, version)
            if club["stripe_account_id"]:     # an account made before the agreement: accepting is all it needed
                return redirect(url_for("payments.club_page", slug=slug))
            try:
                ensure_account(club, g.user)
            except PaymentError as err:
                problem = str(err)
            else:
                return redirect(url_for("payments.club_page", slug=slug, setup=1))
    elif club["stripe_account_id"] and enabled():
        try:
            details = refresh_account(club)
        except PaymentError as err:
            problem = str(err)
    club = db.one("SELECT * FROM clubs WHERE id = ?", club["id"])
    totals = db.one("SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents - refunded_cents - disputed_cents), 0) AS net, "
                    "COALESCE(SUM(fee_cents - fee_refunded_cents), 0) AS fees FROM payments "
                    "WHERE club_id = ? AND status = 'succeeded'", club["id"])
    import regextras
    return render_template("club_payments.html", club=club, on=enabled(), problem=problem, totals=totals,
                           money=regextras.money, pct=fee_percent(), setup=request.args.get("setup"),
                           publishable=_cfg("STRIPE_PUBLISHABLE_KEY"), details=details,
                           agreement=agreements.current(), acceptance=agreements.accepted(club),
                           acceptances=db.all("SELECT * FROM agreement_acceptances WHERE club_id = ? ORDER BY id DESC",
                                              club["id"]), statement=agreements.STATEMENT)


@bp.route("/clubs/<slug>/payments/status")
@auth.login_required
def club_status(slug):
    """After the onboarding form closes: where the club stands now, asked of Stripe (the page waits on this
    rather than reloading straight into the form while Stripe is still checking)."""
    club = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if club is None or not perms.is_club_admin(g.user, club["id"]):
        abort(403)
    if not club["stripe_account_id"] or not enabled():
        return jsonify(error="The club has no Stripe account yet."), 400
    try:
        d = refresh_account(club)
    except PaymentError as err:
        return jsonify(error=str(err)), 502
    return jsonify(ready=d["status"] == "active", needs=d["needs"], from_club=d["from_club"], checking=d["checking"])


@bp.route("/clubs/<slug>/payments/dashboard", methods=["POST"])
@auth.login_required
def club_dashboard(slug):
    """Into the club's Stripe Express dashboard (payouts, balances, the bank account): a one-time sign-in
    link, made on the click (they last a few minutes and work once)."""
    club = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if club is None or not perms.is_club_admin(g.user, club["id"]):
        abort(403)
    if not club["stripe_account_id"] or not enabled():
        abort(404)
    try:
        link = _d(_call("create login link", client().v1.accounts.login_links.create, club["stripe_account_id"]))
    except PaymentError as err:
        flash(f"Stripe's dashboard couldn't be opened: {err}")
        return redirect(url_for("payments.club_page", slug=slug))
    return redirect(link["url"])


@bp.route("/clubs/<slug>/payments/session", methods=["POST"])
@auth.login_required
def club_session(slug):
    """A fresh Account Session's client secret for the embedded onboarding (the account comes from the club,
    never from the browser)."""
    club = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if club is None or not perms.is_club_admin(g.user, club["id"]):
        abort(403)
    if not club["stripe_account_id"] or not enabled():
        return jsonify(error="The club has no Stripe account yet."), 400
    try:
        return jsonify(client_secret=account_session(club))
    except PaymentError as err:
        return jsonify(error=str(err)), 502


# ---------------------------------------------------------------- paying

def held_until():
    return (db.parse_ts(db.now()) + timedelta(minutes=HOLD_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")


def due_of(reg):
    return max((reg["amount_cents"] or 0) - (reg["paid_cents"] or 0), 0)


def payments_of(reg_id):
    return db.all("SELECT * FROM payments WHERE registration_id = ? ORDER BY id", reg_id)


def refundable(reg_id):
    """What's been paid online and not yet refunded or lost to a dispute."""
    row = db.one("SELECT COALESCE(SUM(amount_cents - refunded_cents - disputed_cents), 0) AS n FROM payments "
                 "WHERE registration_id = ? AND status = 'succeeded'", reg_id)
    return row["n"]


def has_payments(eid):
    return bool(db.one("SELECT 1 FROM payments WHERE event_id = ? AND status = 'succeeded'", eid))


def start_payment(e, reg):
    """(payment row, client secret) for what the car owes now, reusing an open PaymentIntent for the same
    amount."""
    import registration
    club = club_of_event(e)
    if not club_ready(club):
        raise PaymentError("The club can't take payments online right now: pay at check-in instead.")
    due = due_of(reg)
    if due <= 0:
        raise PaymentError("Nothing is due.")
    c = client()
    for p in db.all("SELECT * FROM payments WHERE registration_id = ? AND status = 'open'", reg["id"]):
        pi = _d(_call("retrieve payment", c.v1.payment_intents.retrieve, p["intent_id"]))
        if pi.get("status") == "succeeded":
            settle(p["intent_id"])
            raise PaymentError("This was already paid.")
        if p["amount_cents"] == due and p["account_id"] == club["stripe_account_id"] and pi.get("status") in (
                "requires_payment_method", "requires_confirmation", "requires_action"):
            return p, pi["client_secret"]
        try:
            _call("cancel payment", c.v1.payment_intents.cancel, p["intent_id"])
        except PaymentError:
            pi = _d(_call("retrieve payment", c.v1.payment_intents.retrieve, p["intent_id"]))
            if pi.get("status") == "succeeded":
                settle(p["intent_id"])
                raise PaymentError("This was already paid.")
        db.update("payments", "id = ?", [p["id"]], status="cancelled", updated_at=db.now())
    driver = next((x for x in registration.people_of(reg["id"]) if x["role"] == "driver"), None)
    kind = "entry" if reg["status"] != "registered" else "difference"
    stamp = db.now()
    pid = db.insert("payments", registration_id=reg["id"], event_id=e["id"], club_id=club["id"],
                    account_id=club["stripe_account_id"], kind=kind, amount_cents=due, fee_cents=fee_for(due),
                    created_at=stamp, updated_at=stamp)
    params = {
        "amount": due, "currency": "usd",
        # which payment methods are offered is set in Stripe's Dashboard (Settings > Payment methods): this API
        # version doesn't take payment_method_types. Keep it to cards and wallets, which are paid at once.
        "application_fee_amount": fee_for(due),
        "transfer_data": {"destination": club["stripe_account_id"]},
        "description": f"{e['title']}: " + ("entry" if kind == "entry" else "change to the entry")
                       + (f", car {reg['car_no']}" if reg["car_no"] else ""),
        "metadata": {"registration_id": str(reg["id"]), "event_id": str(e["id"]), "club_id": str(club["id"]),
                     "payment_id": str(pid), "kind": kind},
    }
    if driver and driver["email"]:
        params["receipt_email"] = driver["email"]
    try:
        pi = _d(_call("create payment", c.v1.payment_intents.create, params, {"idempotency_key": _key("payment", pid, reg["id"])}))
    except PaymentError as err:            # kept (not deleted), so its id and idempotency key are never reused
        db.update("payments", "id = ?", [pid], status="cancelled", error=str(err)[:300], updated_at=db.now())
        raise
    db.update("payments", "id = ?", [pid], intent_id=pi["id"])
    return db.one("SELECT * FROM payments WHERE id = ?", pid), pi["client_secret"]


def settle(intent_id, pi=None):
    """Stripe says (or may say) a payment went through: check with Stripe, then record it and register the
    car. Safe to call more than once."""
    pay = db.one("SELECT * FROM payments WHERE intent_id = ?", intent_id)
    if pay is None:
        return None
    if pay["status"] == "succeeded":
        return pay
    pi = _d(_call("retrieve payment", client().v1.payment_intents.retrieve, intent_id,
                  {"expand": ["latest_charge.balance_transaction"]}))
    if pi.get("status") != "succeeded":
        return None
    charge = pi.get("latest_charge") or {}
    bt = charge.get("balance_transaction") if isinstance(charge, dict) else None
    con = db.get()
    con.execute("BEGIN IMMEDIATE")
    try:
        n = con.execute("UPDATE payments SET status = 'succeeded', paid_at = ?, updated_at = ?, charge_id = ?, "
                        "transfer_id = ?, application_fee_id = ?, stripe_fee_cents = ?, error = '' "
                        "WHERE id = ? AND status != 'succeeded'",
                        (db.now(), db.now(), charge.get("id"), _id_of(charge.get("transfer")),
                         _id_of(charge.get("application_fee")), bt.get("fee") if isinstance(bt, dict) else None,
                         pay["id"])).rowcount
        if n:
            con.execute("UPDATE registrations SET paid_cents = paid_cents + ?, paid_at = ?, paid_how = 'online', "
                        "updated_at = ? WHERE id = ?", (pay["amount_cents"], db.now(), db.now(), pay["registration_id"]))
        con.commit()
    except Exception:
        con.rollback()
        raise
    pay = db.one("SELECT * FROM payments WHERE id = ?", pay["id"])
    if n:
        _after_paid(pay)
    return pay


def _id_of(v):
    if isinstance(v, dict):
        return v.get("id")
    return v


def _after_paid(pay):
    """A car's payment went through: register a held (or offered) car, or tell the team it's paid."""
    import registration
    import waivers
    reg = db.one("SELECT * FROM registrations WHERE id = ?", pay["registration_id"])
    if reg is None:
        return
    e = db.one("SELECT * FROM events WHERE id = ?", reg["event_id"])
    s = registration.settings(e["id"])
    if reg["status"] in ("held", "offered"):
        reg = registration._seat(e, reg["id"])
    elif reg["status"] in ("unpaid", "lapsed", "cancelled"):
        # paid after the hold ran out: register it if there's still room, otherwise give the money back
        room = not s["car_limit"] or registration.cars_taken(e["id"]) < s["car_limit"]
        import stages
        if room and reg["status"] != "cancelled" and stages.status(e) == "open":
            reg = registration._seat(e, reg["id"])
        else:
            try:
                refund(reg, refundable(reg["id"]), "Paid after the car was released", carrallys_pays=True)
            except PaymentError:
                _tell_site_admin("a late payment needs refunding",
                                 f"Registration {reg['id']} paid after its hold ran out and couldn't be refunded.")
            d = next((p for p in registration.people_of(reg["id"]) if p["role"] == "driver"), None)
            if d:
                auth.send_mail(d["email"], f"{e['title']}: your payment is being refunded",
                               f"Your payment for {e['title']} came through after the car you were registering was "
                               "released, and the event has no room now, so the whole amount is being refunded to your "
                               "card. It takes a few days to show.\n\nCarRallys")
            return
    if reg["status"] != "registered":
        return
    if pay["kind"] == "entry":
        registration.send_confirmation(e, s, reg)
        waivers.email_others(e, s, reg)
    else:
        d = next((p for p in registration.people_of(reg["id"]) if p["role"] == "driver"), None)
        if d:
            import regextras
            auth.send_mail(d["email"], f"{e['title']}: payment received",
                           f"Thanks: we've received {regextras.money(pay['amount_cents'])} for the change to car "
                           f"{reg['car_no']}.\n\n{registration.public_url(url_for('reg.mine', code=reg['code']))}\n\nCarRallys")


def expire_holds():
    """Cars held for payment and not paid in time are released (and their spots go to the waitlist)."""
    import registration
    stamp = db.now()
    rows = db.all("SELECT * FROM registrations WHERE status = 'held' AND held_until < ?", stamp)
    for reg in rows:
        paid = False
        for p in db.all("SELECT * FROM payments WHERE registration_id = ? AND status = 'open'", reg["id"]):
            try:
                _call("cancel payment", client().v1.payment_intents.cancel, p["intent_id"])
                db.update("payments", "id = ?", [p["id"]], status="cancelled", updated_at=db.now())
            except PaymentError:
                paid = bool(settle(p["intent_id"])) or paid
                if not paid and _d(_call("retrieve payment", client().v1.payment_intents.retrieve,
                                         p["intent_id"])).get("status") == "processing":
                    # a slower method (a bank debit) is under way: keep the car held until Stripe decides
                    db.update("registrations", "id = ?", [reg["id"]], held_until=held_until())
                    paid = True
        reg = db.one("SELECT * FROM registrations WHERE id = ?", reg["id"])
        if paid or reg["status"] != "held":
            continue
        db.update("registrations", "id = ? AND status = 'held'", [reg["id"]], status="unpaid", held_until=None,
                  updated_at=db.now())
        e = db.one("SELECT * FROM events WHERE id = ?", reg["event_id"])
        s = registration.settings(e["id"]) if e else None
        d = next((p for p in registration.people_of(reg["id"]) if p["role"] == "driver"), None)
        if e and s and d:
            auth.send_mail(d["email"], f"{e['title']}: registration not finished",
                           f"Your registration for {e['title']} wasn't paid within {HOLD_MINUTES} minutes, so the car we "
                           "were holding has been released. Nothing was charged. To register, start again here:\n"
                           + registration.public_url(url_for("reg.register", slug=s["slug"])) + "\n\nCarRallys")
        if e:
            registration.promote(e)
    return len(rows)


def _by_code(code):
    import registration
    e, s, reg = registration._by_code(code)
    return e, s, reg


@bp.route("/r/<code>/pay")
def pay(code):
    e, s, reg = _by_code(code)
    expire_holds()
    reg = db.one("SELECT * FROM registrations WHERE id = ?", reg["id"])
    if reg["status"] not in ("held", "offered", "registered") or due_of(reg) <= 0:
        return redirect(url_for("reg.mine", code=code))
    if reg["status"] == "offered" and reg["offered_until"] and reg["offered_until"] < db.now():
        return redirect(url_for("reg.mine", code=code))
    try:
        p, secret = start_payment(e, reg)
    except PaymentError as err:
        flash(str(err))
        return redirect(url_for("reg.mine", code=code))
    import registration
    import regextras
    return render_template("reg_pay.html", e=e, s=s, reg=reg, pay=p, client_secret=secret,
                           club_name=(club_of_event(e) or {"name": ""})["name"],
                           publishable=_cfg("STRIPE_PUBLISHABLE_KEY"), money=regextras.money,
                           lines=registration._lines_of(e, s, reg)[0] if p["kind"] == "entry" else [],
                           until=registration._pretty_utc(reg["held_until"] or reg["offered_until"]),
                           return_url=registration.public_url(url_for("payments.paid", code=code)))


@bp.route("/r/<code>/pay/check", methods=["POST"])
def pay_check(code):
    """Pressing Pay: is the car still held for us? (It's kept at least CHECK_MINUTES more for 3-D Secure.)"""
    e, s, reg = _by_code(code)
    if reg["status"] == "held":
        if reg["held_until"] < db.now():
            expire_holds()
            return jsonify(ok=False, error=f"Sorry: the car was held for {HOLD_MINUTES} minutes and has been released."), 409
        least = (db.parse_ts(db.now()) + timedelta(minutes=CHECK_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
        if reg["held_until"] < least:
            db.update("registrations", "id = ?", [reg["id"]], held_until=least)
        return jsonify(ok=True)
    if reg["status"] == "offered" and (not reg["offered_until"] or reg["offered_until"] >= db.now()):
        return jsonify(ok=True)
    if reg["status"] == "registered" and due_of(reg) > 0:
        return jsonify(ok=True)
    return jsonify(ok=False, error="There's nothing to pay here now."), 409


@bp.route("/r/<code>/paid")
def paid(code):
    """Where Stripe sends the driver back. We ask Stripe, not the address, whether it went through."""
    e, s, reg = _by_code(code)
    done = False
    for p in db.all("SELECT * FROM payments WHERE registration_id = ? AND status IN ('open', 'succeeded') "
                    "ORDER BY id DESC", reg["id"]):
        try:
            if settle(p["intent_id"]) is not None:
                done = True
                break
        except PaymentError as err:
            flash(str(err))
            break
    reg = db.one("SELECT * FROM registrations WHERE id = ?", reg["id"])
    if not done:
        if request.args.get("redirect_status") == "failed":
            flash("The payment didn't go through. Try again, or use another card.")
            return redirect(url_for("payments.pay", code=code))
        flash("We haven't heard from Stripe yet. We'll email you as soon as the payment is through.")
        return redirect(url_for("reg.mine", code=code))
    import waivers
    if reg["status"] == "registered" and waivers.needed(reg, s) and any(not x["signature"] for x in waivers.needed(reg, s)):
        flash("Paid, thanks. You're registered: car " + str(reg["car_no"]) + ".")
        return redirect(url_for("waivers.sign_car", code=code, new=1))
    flash("Paid, thanks." + (f" You're registered: car {reg['car_no']}." if reg["car_no"] else ""))
    return redirect(url_for("reg.mine", code=code, new=1))


# ---------------------------------------------------------------- refunds

def refund(reg, amount, reason, by_user=None, carrallys_pays=False):
    """Give back `amount` cents of what the car paid online (newest payment first). The club's share comes
    back from its account; CarRallys hands back its fee less Stripe's card fee (all of it when CarRallys
    pays). Returns the amount refunded."""
    left = min(int(amount), refundable(reg["id"]))
    done = 0
    c = client()
    for p in db.all("SELECT * FROM payments WHERE registration_id = ? AND status = 'succeeded' ORDER BY id DESC", reg["id"]):
        if left <= 0:
            break
        avail = p["amount_cents"] - p["refunded_cents"] - p["disputed_cents"]
        x = min(left, avail)
        if x <= 0:
            continue
        p = _fill_charge(p)
        share = p["fee_cents"] if carrallys_pays else p["fee_cents"] - (p["stripe_fee_cents"] or 0)
        fee_back = max(min(int(share * x / p["amount_cents"] + 0.5), p["fee_cents"] - p["fee_refunded_cents"]), 0)
        rid = db.insert("refunds", payment_id=p["id"], registration_id=reg["id"], amount_cents=x,
                        fee_refund_cents=fee_back, carrallys_pays=1 if carrallys_pays else 0, reason=reason[:200],
                        by_user=by_user, created_at=db.now())
        try:
            r = _d(_call("refund", c.v1.refunds.create,
                         {"payment_intent": p["intent_id"], "amount": x, "reverse_transfer": True,
                          "refund_application_fee": False,
                          "metadata": {"carrallys_refund": str(rid), "registration_id": str(reg["id"])}},
                         {"idempotency_key": _key("refund", rid)}))
        except PaymentError:
            db.update("refunds", "id = ?", [rid], status="failed")
            raise
        db.update("refunds", "id = ?", [rid], refund_id=r["id"], status="done")
        db.run("UPDATE payments SET refunded_cents = refunded_cents + ?, updated_at = ? WHERE id = ?", x, db.now(), p["id"])
        db.run("UPDATE registrations SET paid_cents = MAX(paid_cents - ?, 0), updated_at = ? WHERE id = ?",
               x, db.now(), reg["id"])
        if fee_back and p["application_fee_id"]:
            try:
                _call("refund fee", c.v1.application_fees.refunds.create, p["application_fee_id"],
                      {"amount": fee_back, "metadata": {"carrallys_refund": str(rid)}},
                      {"idempotency_key": _key("fee-refund", rid)})
                db.run("UPDATE payments SET fee_refunded_cents = fee_refunded_cents + ? WHERE id = ?", fee_back, p["id"])
            except PaymentError:
                db.update("refunds", "id = ?", [rid], fee_refund_cents=0)
                _tell_site_admin("a fee refund failed",
                                 f"Refund {r['id']} went back to the team, but handing back CarRallys' fee "
                                 f"({fee_back} cents, application fee {p['application_fee_id']}) failed. Do it in the Dashboard.")
        done += x
        left -= x
    return done


def _fill_charge(p):
    """The charge, transfer, application fee and Stripe's fee of a payment, if not recorded yet."""
    if p["charge_id"] and p["application_fee_id"] and p["stripe_fee_cents"] is not None:
        return p
    pi = _d(_call("retrieve payment", client().v1.payment_intents.retrieve, p["intent_id"],
                  {"expand": ["latest_charge.balance_transaction"]}))
    charge = pi.get("latest_charge") or {}
    bt = charge.get("balance_transaction") if isinstance(charge, dict) else None
    db.update("payments", "id = ?", [p["id"]], charge_id=charge.get("id"), transfer_id=_id_of(charge.get("transfer")),
              application_fee_id=_id_of(charge.get("application_fee")),
              stripe_fee_cents=bt.get("fee") if isinstance(bt, dict) else p["stripe_fee_cents"])
    return db.one("SELECT * FROM payments WHERE id = ?", p["id"])


def refund_text(cents):
    import regextras
    return f"{regextras.money(cents)} is being refunded to the card it was paid with (it takes a few days to show)."


# ---------------------------------------------------------------- webhooks

def _seen(event_id, kind):
    """Record an event; False if it was already handled (Stripe sends some more than once)."""
    try:
        db.run("INSERT INTO stripe_events (id, type, received_at) VALUES (?, ?, ?)", event_id, kind, db.now())
        return False
    except Exception:                      # noqa: BLE001  (the primary key: already there)
        return True


def _forget(event_id):
    db.run("DELETE FROM stripe_events WHERE id = ?", event_id)


@bp.route("/stripe/webhook", methods=["POST"])
def webhook():
    """Snapshot events: payments, refunds and disputes on CarRallys' account, payouts of clubs' accounts."""
    secret = _cfg("STRIPE_WEBHOOK_SECRET")
    if not secret or (_fake is None and not key_ok(_cfg("STRIPE_SECRET_KEY"))):
        log.error("A Stripe webhook arrived, but STRIPE_WEBHOOK_SECRET or a sandbox key isn't set: refused")
        return jsonify(error="not configured"), 503
    try:
        event = client().construct_event(request.get_data(), request.headers.get("Stripe-Signature"), secret)
    except Exception:                      # noqa: BLE001  (a bad signature or body)
        log.warning("A Stripe webhook with a bad signature was refused")
        return jsonify(error="bad signature"), 400
    ev = _d(event)
    if _seen(ev["id"], ev["type"]):
        return jsonify(ok=True, duplicate=True)
    try:
        handle_event(ev)
    except PaymentError as err:            # Stripe will send it again later
        _forget(ev["id"])
        log.warning("Handling %s failed: %s", ev["type"], err)
        return jsonify(error=str(err)), 500
    except Exception:
        _forget(ev["id"])
        raise
    return jsonify(ok=True)


@bp.route("/stripe/webhook/thin", methods=["POST"])
def webhook_thin():
    """Thin (v2) events: a club's connected account changed. We look the account up ourselves."""
    secret = _cfg("STRIPE_THIN_WEBHOOK_SECRET")
    if not secret or (_fake is None and not key_ok(_cfg("STRIPE_SECRET_KEY"))):
        log.error("A Stripe thin webhook arrived, but STRIPE_THIN_WEBHOOK_SECRET or a sandbox key isn't set: refused")
        return jsonify(error="not configured"), 503
    body = request.get_data()
    try:
        client().parse_event_notification(body, request.headers.get("Stripe-Signature"), secret)
    except Exception:                      # noqa: BLE001
        log.warning("A Stripe thin webhook with a bad signature was refused")
        return jsonify(error="bad signature"), 400
    note = json.loads(body)
    if _seen(note["id"], note["type"]):
        return jsonify(ok=True, duplicate=True)
    try:
        handle_thin(note)
    except PaymentError as err:
        _forget(note["id"])
        return jsonify(error=str(err)), 500
    except Exception:
        _forget(note["id"])
        raise
    return jsonify(ok=True)


def handle_thin(note):
    if not note["type"].startswith("v2.core.account"):
        return
    acct = _at(note, "related_object", "id")
    club = db.one("SELECT * FROM clubs WHERE stripe_account_id = ?", acct) if acct else None
    if club is not None:
        refresh_account(club)


def handle_event(ev):
    kind, obj = ev["type"], _at(ev, "data", "object") or {}
    import subscriptions
    if kind in subscriptions.EVENTS:           # plan subscriptions (Stripe Billing on CarRallys' own account)
        subscriptions.handle_event(ev)
        return
    if kind == "payment_intent.succeeded":
        settle(obj["id"])
    elif kind == "payment_intent.payment_failed":
        msg = _at(obj, "last_payment_error", "message") or "The payment failed."
        db.run("UPDATE payments SET error = ?, updated_at = ? WHERE intent_id = ?", msg[:300], db.now(), obj["id"])
    elif kind == "charge.refunded":
        _charge_refunded(obj)
    elif kind == "charge.dispute.created":
        _dispute_created(obj)
    elif kind == "charge.dispute.closed":
        _dispute_closed(obj)
    elif kind == "payout.failed":
        club = db.one("SELECT * FROM clubs WHERE stripe_account_id = ?", ev.get("account")) if ev.get("account") else None
        if club is not None:
            _tell_club_admins(club, "a payout to the club's bank failed",
                              "Stripe couldn't send entry fees to the club's bank account"
                              + (f" ({obj.get('failure_message')})" if obj.get("failure_message") else "")
                              + ". Check the bank details here:\n" + _payments_link(club))


def _charge_refunded(charge):
    """A refund made in Stripe's Dashboard (ours are recorded as they're made)."""
    pay = db.one("SELECT * FROM payments WHERE intent_id = ?", _id_of(charge.get("payment_intent")))
    if pay is None:
        return
    refunds = _d(_call("list refunds", client().v1.refunds.list, {"charge": charge["id"], "limit": 100}))
    for r in refunds.get("data") or []:
        if (r.get("metadata") or {}).get("carrallys_refund") or r.get("status") in ("failed", "canceled"):
            continue
        if db.one("SELECT 1 FROM refunds WHERE refund_id = ?", r["id"]):
            continue
        amount = r["amount"]
        db.insert("refunds", payment_id=pay["id"], registration_id=pay["registration_id"], refund_id=r["id"],
                  amount_cents=amount, status="done", source="stripe", reason="Refunded in Stripe's Dashboard",
                  created_at=db.now())
        db.run("UPDATE payments SET refunded_cents = refunded_cents + ?, updated_at = ? WHERE id = ?", amount, db.now(), pay["id"])
        if pay["registration_id"]:
            db.run("UPDATE registrations SET paid_cents = MAX(paid_cents - ?, 0), updated_at = ? WHERE id = ?",
                   amount, db.now(), pay["registration_id"])


def _dispute_fee(d):
    return sum(abs(b.get("fee") or 0) for b in (d.get("balance_transactions") or []) if isinstance(b, dict))


def _dispute_created(d):
    pay = db.one("SELECT * FROM payments WHERE charge_id = ?", _id_of(d.get("charge")))
    if pay is None:
        pi = _id_of(d.get("payment_intent"))
        pay = db.one("SELECT * FROM payments WHERE intent_id = ?", pi) if pi else None
    if db.one("SELECT 1 FROM disputes WHERE dispute_id = ?", d["id"]):
        return
    if pay is not None and pay["status"] != "succeeded":   # the dispute can arrive before payment_intent.succeeded
        settle(pay["intent_id"])
        pay = db.one("SELECT * FROM payments WHERE id = ?", pay["id"])
    db.insert("disputes", payment_id=pay["id"] if pay else None, dispute_id=d["id"], amount_cents=d["amount"],
              fee_cents=_dispute_fee(d), reason=d.get("reason") or "", status=d.get("status") or "",
              created_at=db.now())
    import regextras
    what = f"{regextras.money(d['amount'])} ({(d.get('reason') or 'no reason given').replace('_', ' ')})"
    if pay is not None:
        e = db.one("SELECT * FROM events WHERE id = ?", pay["event_id"])
        reg = db.one("SELECT * FROM registrations WHERE id = ?", pay["registration_id"]) if pay["registration_id"] else None
        club = db.one("SELECT * FROM clubs WHERE id = ?", pay["club_id"])
        car = f"car {reg['car_no']}" if reg and reg["car_no"] else "a car"
        if club and e:
            _tell_club_admins(club, f"a card payment for {e['title']} is disputed",
                              f"The card holder who paid for {car} in {e['title']} has disputed {what} with their bank. "
                              "CarRallys answers the dispute with Stripe; if it's lost, the club's share is taken back, "
                              "with Stripe's dispute fee, the same as a refund. Nothing is needed from the club unless we "
                              "ask for evidence (the signed releases and check-in help).")
    _tell_site_admin("a dispute to answer", f"Dispute {d['id']}: {what}. Answer it in Stripe's Dashboard.")


def _dispute_closed(d):
    row = db.one("SELECT * FROM disputes WHERE dispute_id = ?", d["id"])
    if row is None:
        _dispute_created(d)
        row = db.one("SELECT * FROM disputes WHERE dispute_id = ?", d["id"])
    if row["closed_at"]:
        return
    db.update("disputes", "id = ?", [row["id"]], status=d.get("status") or "", closed_at=db.now(),
              fee_cents=_dispute_fee(d) or row["fee_cents"])
    row = db.one("SELECT * FROM disputes WHERE id = ?", row["id"])
    if d.get("status") != "lost" or not row["payment_id"]:
        return
    pay = _fill_charge(db.one("SELECT * FROM payments WHERE id = ?", row["payment_id"]))
    amount = min(row["amount_cents"], pay["amount_cents"] - pay["refunded_cents"] - pay["disputed_cents"])
    c = client()
    recovered = 0
    if pay["transfer_id"] and amount > 0:
        t = _d(_call("retrieve transfer", c.v1.transfers.retrieve, pay["transfer_id"]))
        back = min(amount, t["amount"] - (t.get("amount_reversed") or 0))
        if back > 0:
            _call("reverse transfer", c.v1.transfers.reversals.create, pay["transfer_id"],
                  {"amount": back, "metadata": {"dispute": d["id"]}}, {"idempotency_key": _key("dispute", row["id"])})
            recovered = back
    share = (pay["fee_cents"] - (pay["stripe_fee_cents"] or 0)) * amount / pay["amount_cents"] if pay["amount_cents"] else 0
    fee_back = max(min(int(share + 0.5) - row["fee_cents"], pay["fee_cents"] - pay["fee_refunded_cents"]), 0)
    if fee_back and pay["application_fee_id"]:
        _call("refund fee", c.v1.application_fees.refunds.create, pay["application_fee_id"],
              {"amount": fee_back, "metadata": {"dispute": d["id"]}}, {"idempotency_key": _key("dispute-fee", row["id"])})
        db.run("UPDATE payments SET fee_refunded_cents = fee_refunded_cents + ? WHERE id = ?", fee_back, pay["id"])
    db.update("disputes", "id = ?", [row["id"]], recovered_cents=recovered, fee_back_cents=fee_back)
    db.run("UPDATE payments SET disputed_cents = disputed_cents + ?, updated_at = ? WHERE id = ?", amount, db.now(), pay["id"])
    if pay["registration_id"]:
        db.run("UPDATE registrations SET paid_cents = MAX(paid_cents - ?, 0), updated_at = ? WHERE id = ?",
               amount, db.now(), pay["registration_id"])
    club = db.one("SELECT * FROM clubs WHERE id = ?", pay["club_id"])
    if club:
        import regextras
        _tell_club_admins(club, "a disputed payment was lost",
                          f"The bank decided dispute {d['id']} for the card holder, so {regextras.money(recovered)} of the "
                          f"club's share was taken back, and Stripe's dispute fee ({regextras.money(row['fee_cents'])}) "
                          "came out of CarRallys' fee as for a refund.")


# ---------------------------------------------------------------- organizers: refunds by hand

@bp.route("/events/<int:eid>/registrations/<int:rid>/refund", methods=["POST"])
@auth.login_required
def organizer_refund(eid, rid):
    import registration
    import regextras
    e = registration._event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    reg = registration._reg_of(eid, rid)
    amount = regextras.cents(request.form.get("amount"))
    most = refundable(rid)
    ours = bool(request.form.get("carrallys")) and bool(g.user["is_site_admin"])   # CarRallys caused it
    if not amount or amount <= 0:
        flash("Give the amount to refund, like 20 or 20.50.")
    elif amount > most:
        flash(f"At most {regextras.money(most)} can be refunded online.")
    else:
        try:
            n = refund(reg, amount, (request.form.get("reason") or "Refunded by the organizers").strip(),
                       by_user=g.user["id"], carrallys_pays=ours)
        except PaymentError as err:
            flash(f"The refund didn't go through: {err}")
        else:
            d = next((p for p in registration.people_of(rid) if p["role"] == "driver"), None)
            if d:
                auth.send_mail(d["email"], f"{e['title']}: a refund", refund_text(n) + "\n\nCarRallys")
            flash(f"Refunded {regextras.money(n)}: the driver is emailed.")
    return redirect(url_for("reg.car", eid=eid, rid=rid) + "#money")
