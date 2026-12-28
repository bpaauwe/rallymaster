# Plan subscriptions

Dec 28, 2026. Premium for a person and a Club account for a club, paid through Stripe Billing on CarRallys'
own Stripe account (sandbox for now). The clubs' Connect accounts (event payments, `payments.py`) aren't
involved. Code: `tsd_rally/subscriptions.py`; tests: `tests/test_subscriptions.py` (against
`tests/stripe_fake.py`).

## Decided (Bob, Dec 28)

- **Stripe Checkout** (Stripe's page) to buy, and **Stripe's billing portal** to manage.
- **Periods:** Premium monthly or yearly; Club account levels yearly.
- **Prices:** Premium $0.99 a month or $10.99 a year (one product in Stripe, made by Bob); Basic $50,
  Intermediate $75 and Top tier $150 a year; add-on seats $5 a year each.
- **Club accounts are bought for a new club**, named at checkout and made when the payment goes through,
  with the buyer as its admin. Existing clubs stay as site admins set them.
- **No free trials.**

## How it works

- **Prices** are slots: `premium:month`, `premium:year`, `level:<key>:year` for each club level,
  `seat:admin:year`, `seat:organizer:year`. Site admin › **Prices** points each at a Stripe Price: one from
  Stripe's list (recurring, USD, the right interval) or a new one made there from an amount (with a lookup
  key such as `carrallys_level_basic_year`). A new amount is a new Price; subscribers keep theirs until moved.
  The About page, sign-up and checkout show these prices (the old placeholders until set).
- **Buying:** the checkout page (`/plans/checkout`) offers Premium monthly or yearly, or a Club account level
  with the club's name. Continue goes to Stripe Checkout (subscription mode; the owner in the subscription's
  metadata; promotion codes allowed). The return page (`/plans/done`) and `checkout.session.completed` both
  finish it, whichever is first: for a club, the club is made and the subscription tagged with it.
- **The plan follows the subscription** (`apply`): active, trialing or past due (Stripe retrying) keeps it;
  anything else drops it, to Free, or to "No account" (courses and members, no events, seats or online
  payment; events and registrations kept). A plan set by a site admin (`plan_source = 'admin'`) is never
  changed by Stripe; on the first start, today's Premium accounts and Club accounts became that.
- **Managing:** **Manage billing** on My account, or on the club's page for its admins, opens Stripe's billing
  portal: the card, invoices, the name and address, cancelling (at the period's end), and for Premium,
  monthly or yearly. The app makes the two portal configurations on first use. A paid club's admins change
  its level and add-on seats on the club's page; the difference is charged or credited at once.
- **Emails:** Premium is on; Premium has ended; a club's account has ended; a payment didn't go through
  (with where to fix it). Stripe sends receipts and invoices.
- **Webhooks:** on `/stripe/webhook` (signature checked, each event once): `checkout.session.completed`,
  `customer.subscription.created`, `.updated`, `.deleted`, `invoice.paid`, `invoice.payment_failed`.

## Tables and columns

`plan_prices`, `subscriptions`, `billing_settings` (the portal configurations); `users.plan_source` and
`clubs.plan_source` (`admin`, `stripe` or blank), `users.stripe_customer_id`, `clubs.stripe_customer_id`.

## Still to do

- Going live: as for event payments (see `event-registration.md`, Still to do), plus live prices and portal
  configurations made again in live mode.
- An existing club taking a paid Club account (only new clubs can now; site admins set existing ones).
