"""A stand-in for Stripe's Python client (payments.py), keeping what it was asked, for the tests. Webhook
signatures are checked with Stripe's own code, so tests sign their events the way Stripe does."""
import hashlib
import hmac
import itertools
import json
import time

import stripe

_ids = itertools.count(1)


def new_id(prefix):
    return f"{prefix}_{next(_ids):06d}"


def card_fee(amount):
    return int(round(amount * 0.029)) + 30


def sign(payload, secret, ts=None):
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


class _Svc:
    def __init__(self, fake, name):
        self._fake, self._name = fake, name

    def __getattr__(self, attr):
        return _Svc(self._fake, f"{self._name}.{attr}")

    def __call__(self, *args):
        return self._fake.dispatch(self._name, *args)


class FakeStripe:
    def __init__(self):
        self.calls = []                    # (name, args)
        self.accounts, self.intents, self.charges, self.transfers = {}, {}, {}, {}
        self.refunds, self.fee_refunds, self.reversals = [], [], []
        self.transfers_status = "restricted"
        self.requirements = []
        self.fail = {}                     # name -> exception to raise once

    def __getattr__(self, attr):
        if attr in ("v1", "v2"):
            return _Svc(self, attr)
        raise AttributeError(attr)

    def called(self, name):
        return [a for n, a in self.calls if n == name]

    # ---- webhooks: Stripe's own signature check
    def construct_event(self, payload, sig, secret):
        return stripe.Webhook.construct_event(payload, sig, secret)

    def parse_event_notification(self, payload, sig, secret):
        payload = payload.decode() if isinstance(payload, bytes) else payload
        stripe.WebhookSignature.verify_header(payload, sig, secret, 300)
        return json.loads(payload)

    # ---- the API
    def dispatch(self, name, *args):
        self.calls.append((name, args))
        if name in self.fail:
            raise self.fail.pop(name)
        handler = getattr(self, "_" + name.replace(".", "_"))
        return handler(*args)

    def account(self, acct_id):
        return {"id": acct_id, "object": "v2.core.account",
                "configuration": {"recipient": {"capabilities": {"stripe_balance": {
                    "stripe_transfers": {"status": self.transfers_status}}}}},
                "requirements": {"entries": [{"description": r[0], "minimum_deadline": {"status": r[1]},
                                              "awaiting_action_from": r[2] if len(r) > 2 else "user"}
                                             for r in self.requirements]}}

    def _v2_core_accounts_create(self, params, options=None):
        acct = new_id("acct")
        self.accounts[acct] = params
        return self.account(acct)

    def _v2_core_accounts_retrieve(self, acct, params=None):
        return self.account(acct)

    def _v1_accounts_login_links_create(self, acct, params=None, options=None):
        return {"url": f"https://connect.stripe.com/express/{acct}/login_x"}

    def _v1_account_sessions_create(self, params, options=None):
        return {"client_secret": "accs_secret_" + params["account"]}

    def _v1_payment_intents_create(self, params, options=None):
        pi = new_id("pi")
        self.intents[pi] = dict(params, id=pi, status="requires_payment_method", client_secret=pi + "_secret_x",
                                latest_charge=None)
        return dict(self.intents[pi])

    def _v1_payment_intents_retrieve(self, pi, params=None):
        p = dict(self.intents[pi])
        if p["latest_charge"]:
            ch = dict(self.charges[p["latest_charge"]])
            p["latest_charge"] = ch
        return p

    def _v1_payment_intents_cancel(self, pi, params=None, options=None):
        if self.intents[pi]["status"] == "succeeded":
            raise stripe.InvalidRequestError("You cannot cancel this PaymentIntent because it has a status of succeeded.",
                                             None, code="payment_intent_unexpected_state")
        self.intents[pi]["status"] = "canceled"
        return dict(self.intents[pi])

    def succeed(self, pi):
        """The card went through: a charge, the transfer to the club and CarRallys' fee."""
        p = self.intents[pi]
        ch, tr, fee = new_id("ch"), new_id("tr"), new_id("fee")
        self.transfers[tr] = {"id": tr, "amount": p["amount"], "amount_reversed": 0,
                              "destination": p["transfer_data"]["destination"]}
        self.charges[ch] = {"id": ch, "amount": p["amount"], "payment_intent": pi, "transfer": tr, "application_fee": fee,
                            "balance_transaction": {"id": new_id("txn"), "fee": card_fee(p["amount"])}}
        p.update(status="succeeded", latest_charge=ch)
        return ch

    def _v1_refunds_create(self, params, options=None):
        r = dict(params, id=new_id("re"), status="succeeded", options=options)
        self.refunds.append(r)
        if params.get("reverse_transfer"):
            ch = self.intents[params["payment_intent"]]["latest_charge"]
            self.transfers[self.charges[ch]["transfer"]]["amount_reversed"] += params["amount"]
        return r

    def _v1_refunds_list(self, params, options=None):
        ch = params["charge"]
        pi = self.charges[ch]["payment_intent"]
        return {"data": [r for r in self.refunds if r.get("payment_intent") == pi or r.get("charge") == ch]}

    def _v1_application_fees_refunds_create(self, fee_id, params, options=None):
        r = dict(params, fee=fee_id, id=new_id("fr"), options=options)
        self.fee_refunds.append(r)
        return r

    def _v1_transfers_retrieve(self, tr, params=None):
        return dict(self.transfers[tr])

    def _v1_transfers_reversals_create(self, tr, params, options=None):
        self.transfers[tr]["amount_reversed"] += params["amount"]
        r = dict(params, transfer=tr, id=new_id("trr"), options=options)
        self.reversals.append(r)
        return r


class FakeBilling:
    """Subscriptions for FakeStripe: prices, Checkout, subscriptions and the billing portal."""

    def billing_init(self):
        self.prices, self.products, self.sessions, self.subs = {}, {}, {}, {}
        self.portals = []

    def add_price(self, amount, interval, product=None, nickname=""):
        pid = new_id("price")
        product = product or new_id("prod")
        self.products.setdefault(product, {"id": product, "name": nickname or product})
        self.prices[pid] = {"id": pid, "unit_amount": amount, "currency": "usd", "active": True, "type": "recurring",
                            "recurring": {"interval": interval, "interval_count": 1}, "product": product, "nickname": nickname}
        return pid

    def _v1_prices_list(self, params, options=None):
        return {"data": [dict(p, product=self.products[p["product"]]) for p in self.prices.values()]}

    def _v1_products_create(self, params, options=None):
        pid = new_id("prod")
        self.products[pid] = {"id": pid, "name": params["name"]}
        return self.products[pid]

    def _v1_prices_create(self, params, options=None):
        pid = self.add_price(params["unit_amount"], params["recurring"]["interval"], params["product"], params.get("nickname", ""))
        return self.prices[pid]

    def _v1_checkout_sessions_create(self, params, options=None):
        sid = new_id("cs_test")
        self.sessions[sid] = dict(params, id=sid, status="open", subscription=None, customer=params.get("customer"),
                                  url=f"https://checkout.stripe.com/c/pay/{sid}")
        return dict(self.sessions[sid])

    def _v1_checkout_sessions_retrieve(self, sid, params=None):
        return dict(self.sessions[sid])

    def pay_checkout(self, sid, status="active"):
        """The buyer paid on Stripe's page: a customer and a subscription."""
        s = self.sessions[sid]
        cus = s.get("customer") or new_id("cus")
        sub = new_id("sub")
        self.subs[sub] = {"id": sub, "object": "subscription", "customer": cus, "status": status,
                          "metadata": dict(s["subscription_data"]["metadata"]), "cancel_at_period_end": False,
                          "items": {"data": [{"id": new_id("si"), "price": {"id": li["price"]}, "quantity": li["quantity"],
                                              "current_period_end": 1900000000} for li in s["line_items"]]}}
        s.update(status="complete", subscription=sub, customer=cus)
        return s

    def _v1_subscriptions_retrieve(self, sub, params=None):
        import copy
        return copy.deepcopy(self.subs[sub])

    def _v1_subscriptions_update(self, sub, params, options=None):
        import copy
        s = self.subs[sub]
        if "metadata" in params:
            s["metadata"].update({k: v for k, v in params["metadata"].items()})
            s["metadata"] = {k: v for k, v in s["metadata"].items() if v != ""}
        for it in params.get("items", []):
            if "id" in it:
                have = next(x for x in s["items"]["data"] if x["id"] == it["id"])
                if it.get("deleted"):
                    s["items"]["data"].remove(have)
                    continue
                if "price" in it:
                    have["price"] = {"id": it["price"]}
                if "quantity" in it:
                    have["quantity"] = it["quantity"]
            else:
                s["items"]["data"].append({"id": new_id("si"), "price": {"id": it["price"]}, "quantity": it.get("quantity", 1),
                                           "current_period_end": 1900000000})
        return copy.deepcopy(s)

    def _v1_billing_portal_configurations_create(self, params, options=None):
        cid = new_id("bpc")
        self.portals.append(dict(params, id=cid))
        return {"id": cid}

    def _v1_billing_portal_sessions_create(self, params, options=None):
        return {"url": f"https://billing.stripe.com/p/session/{params['customer']}"}


for _name, _fn in list(vars(FakeBilling).items()):      # FakeStripe gets these too
    if callable(_fn) and not _name.startswith("__"):
        setattr(FakeStripe, _name, _fn)
_old_init = FakeStripe.__init__


def _init(self):
    _old_init(self)
    self.billing_init()


FakeStripe.__init__ = _init
