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
