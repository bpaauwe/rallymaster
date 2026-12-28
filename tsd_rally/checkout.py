"""Choosing a plan. Sign-up offers Free, Premium and a Club account (at one of the offered levels); the
About page offers the same to people already signed in.

Choosing Premium or a Club account leads to the checkout page: Premium monthly or yearly, or a Club account
(a level, yearly) for a new club, named here. Continue goes to Stripe Checkout (subscriptions.py). Until
Stripe is set up with prices, the page says plans can't be bought yet and the account stays on Free.
"""
from flask import Blueprint, g, redirect, render_template, request, url_for

import auth
import plans
import seats

bp = Blueprint("checkout", __name__)

PAID = ("premium", "club")


def choice(values):
    """The plan (and, for a Club account, the level) asked for in a form or query: ('free', None),
    ('premium', None), ('club', level row) or ('club', None) when the level isn't offered."""
    plan = (values.get("plan") or "free").strip()
    if plan not in PAID:
        return "free", None
    if plan == "club":
        return "club", seats.offered(values.get("level", "")) or (seats.levels(offered=True) or [None])[0]
    return plan, None


def url(plan, level=None, nxt=None):
    args = {"plan": plan}
    if plan == "club" and level:
        args["level"] = level
    if nxt:
        args["next"] = nxt
    return url_for("checkout.checkout", **args)


@bp.route("/plans/checkout")
@auth.login_required
def checkout():
    plan, level = choice(request.args)
    nxt = auth.safe_next(request.args.get("next")) or url_for("events.dashboard")
    if plan == "free":
        return redirect(nxt)
    import subscriptions
    return render_template("checkout.html", plan=plan, level=level, next=nxt, on=subscriptions.on(),
                           already=plan == "premium" and plans.is_premium(g.user),
                           month=subscriptions.price("premium:month"), year=subscriptions.price("premium:year"),
                           levels=[(lv, subscriptions.price(f"level:{lv['key']}:year")) for lv in seats.levels(offered=True)],
                           money=subscriptions.money)
