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

- **One price per level:** the Stripe Price on the Prices page. The levels' old free-text price note (a
  placeholder from before payments) is gone: Site admin › Clubs shows each level's Stripe price read-only
  (or Set a price), and About and sign-up say "Price to be set" for a level without one. The column is
  dropped by rebuilding `club_levels` (any SQLite; `DROP COLUMN` needs 3.35).

## Tables and columns

`plan_prices`, `subscriptions`, `billing_settings` (the portal configurations); `club_levels.price` dropped; `users.plan_source` and
`clubs.plan_source` (`admin`, `stripe` or blank), `users.stripe_customer_id`, `clubs.stripe_customer_id`.

## Checked against the Stripe sandbox (Dec 28)

With `stripe listen` forwarding every event (39, each answered 200):
- Prices: Bob's two Premium prices chosen from Stripe's list; the levels and seats made from amounts.
- Premium monthly bought on Stripe Checkout (4242): Premium on, renews in a month; the billing portal
  opened; switching to yearly and cancelling at the period's end were followed; ending it put the account
  back on Free, with the email.
- A Club account (Intermediate) bought for a new club at sign-up: the club made, the buyer its admin, the
  subscription tagged with it; Top tier with two admin seats from the club's page: Stripe's items changed
  and $85 charged at once.
- A failed renewal on a test clock (a card that declines): past due, Premium kept, the email sent; when
  Stripe stopped retrying (day 58) the subscription was cancelled and the account went back to Free.
- Stripe Checkout also offers Cash App Pay, Klarna, Amazon Pay and bank debits with the Dashboard's current
  settings: bank debits take days, during which the plan isn't on yet.

All of this is in 1.8.0.

## Still to do

- Going live: as for event payments (see `event-registration.md`, Still to do), plus live prices and portal
  configurations made again in live mode.
- An existing club taking a paid Club account (only new clubs can now; site admins set existing ones).
