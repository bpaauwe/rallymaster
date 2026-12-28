# Testing online payment on GoDaddy (Stripe sandbox)

These steps run Stripe's "done when" checks for phase 5 on the GoDaddy site, with sandbox keys. Nothing here
charges real money: sandbox payments use Stripe's test cards.

**Which site:** this works on the live site. Nothing changes for anyone until a club admin sets up payments
and an event turns on "Online, by card". While the sandbox keys are in, though, any club that sets up payments
would be setting up a test account. So do it on a quiet day, or on a copy of the site if you have one, and take
the keys out afterwards (step 8) until you switch to live keys.

You need: cPanel for the site, the Stripe Dashboard in **sandbox** mode, and (for step 4) the Stripe CLI on
your own computer: <https://docs.stripe.com/stripe-cli>.

## 1. Put the code on the site

1. Deploy the `registration` branch the way you usually do.
2. Install the new package into the app's virtual environment. In cPanel, open **Setup Python App**, copy the
   "Enter to the virtual environment" command at the top, and run it in cPanel's **Terminal**. Then:

   ```
   cd ~/PATH-TO-THE-APP          # the folder with passenger_wsgi.py
   pip install -r requirements.txt
   python -c "import stripe; print(stripe.VERSION)"     # 17.2.0
   ```

## 2. The keys

In the Stripe Dashboard (sandbox), go to **Developers › API keys**. Then put the keys in **one** of two places:

- **cPanel › Setup Python App › Environment variables** (the same place as the mail settings), or
- a file called `.env` next to `passenger_wsgi.py`, copied from `.env.example`. It's ignored by git, so it
  won't be committed. Make it readable by you only: `chmod 600 .env`.

```
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...
```

The app refuses any key that isn't a sandbox key (`sk_test_`/`rk_test_`). The webhook secrets come in step 4.

**Payment methods:** in the Dashboard, **Settings › Payment methods**, keep cards, Apple Pay, Google Pay and
Link, and turn off bank debits and other slow methods. The app no longer chooses them itself (this API version
doesn't allow it), and a slow method keeps a car held for days while the bank decides.

## 3. Restart

In **Setup Python App**, press **Restart** (or `touch tmp/restart.txt`). As a club admin, open your club's page:
a **Payments** card appears, with **Set up payments**.

## 4. Webhooks with `stripe listen`

On your own computer, sign in to the CLI (`stripe login`, then choose the sandbox). Then run two listeners in
two terminal windows, one for snapshot events and one for thin events. Stripe no longer lets both kinds share
one destination:

```
stripe listen --events payment_intent.succeeded,payment_intent.payment_failed,charge.refunded,charge.dispute.created,charge.dispute.closed,payout.failed,checkout.session.completed,customer.subscription.created,customer.subscription.updated,customer.subscription.deleted,invoice.paid,invoice.payment_failed \
  --forward-to https://car-rallys.com/stripe/webhook --forward-connect-to https://car-rallys.com/stripe/webhook

stripe listen --all-thin --forward-to https://car-rallys.com/stripe/webhook/thin
```

Each listener prints **"Your webhook signing secret is whsec_…"**. Put them in the settings as follows, then
restart the app again (step 3):

```
STRIPE_WEBHOOK_SECRET=whsec_...         (from the first listener)
STRIPE_THIN_WEBHOOK_SECRET=whsec_...    (from the second; often the same one)
```

**Check:** `stripe trigger payment_intent.succeeded`. The first listener shows `[200]` next to the event. A
`[400]` means the secret doesn't match; `[503]` means the secret isn't set yet. (The test event isn't one of
ours, so the app records it and does nothing else.)

> The older single command in Stripe's prompt (`--forward-thin-to … --thin-events '*'`) still runs, but the CLI
> now says those flags are deprecated.

## 5. A test club completes onboarding

1. As the club admin, go to **Club › Payments › Set up payments**. Stripe's form opens on the page.
2. Use Stripe's test values:
   - Phone: any; the code is `000000`.
   - Business type: Individual (or Company with EIN `000000000`).
   - Date of birth: **1901-01-01**.
   - Address line 1: **address_full_match** (any city, CA, any ZIP).
   - SSN (last 4 or full): **0000** / **000000000**.
   - Bank: routing **110000000**, account **000123456789**.
3. Finish. The page reloads and shows **Taking payments**.

**Check:** the second listener shows `v2.core.account…` events with `[200]`. Stripe's Dashboard › Connected
accounts lists the club. The account details show **Express** dashboard and **Recipient** configuration,
with *Stripe balance transfers* **Active**.

## 6. One payment, one refund, one dispute

Use an open club event with an entry price.

1. **Turn it on:** the event's **Registration settings › 4. Prices › How teams pay: Online, by card**. Save.
2. **A payment:** in a private window, register a car. The form goes to **Pay to register**, and the car is
   held for 20 minutes. Pay with card **4242 4242 4242 4242**, any future date, any CVC and any ZIP.
   - **Check:** you land on the release signing page or My registration with "You're registered: car N". The
     first listener shows `payment_intent.succeeded [200]`. In the Dashboard, the payment shows a 12%
     application fee and a transfer to the club's account.
3. **A refund:** on My registration, press **Cancel my registration**.
   - **Check:** the email and the page say the amount is being refunded. In the Dashboard:
     - the payment is refunded in full;
     - the transfer to the club is reversed;
     - the application fee shows a part refund: the fee minus Stripe's card fee. On $45 that's $5.40 −
       $1.61 = $3.79 back to the club.
   - The listener shows `charge.refunded [200]`.
4. **A dispute:** register another car and pay with **4000 0000 0000 0259**.
   - **Check:** it registers. Shortly after, `charge.dispute.created [200]` arrives, the club admins and
     the site admin are emailed, and the car's page (organizers) shows **Disputed**.
   - Stripe's $15 dispute fee is more than CarRallys hands back on a $45 refund. So on a lost dispute the club
     is out $5.40, and CarRallys covers the rest.
   - To finish it, open the dispute in the Dashboard and **Accept** it (or submit evidence with the text
     `losing_evidence`). Then `charge.dispute.closed [200]` arrives. The transfer to the club is reversed,
     and the club admins are emailed that the dispute was lost.
   - (With `winning_evidence` the dispute is won and nothing is taken from the club.)

## 6b. Plan subscriptions

1. **Prices:** Site admin › **Prices**. For Premium monthly and yearly, choose your two Premium prices from the
   list and press **Use**. For each club level and the two add-on seats, enter the amount and press **Make in
   Stripe**: Basic 50, Intermediate 75, Top tier 150, each seat 5.
2. **Premium:** sign in as a Free account, go to About › Premium (or My account › Get Premium), choose monthly,
   and pay with **4242 4242 4242 4242** on Stripe's page.
   - **Check:** back on My account it says Premium, $0.99 a month, renews… The listener shows
     `checkout.session.completed`, `customer.subscription.created` and `invoice.paid`, each `[200]`.
   - **Manage billing** opens Stripe's portal: switch to yearly, then cancel. My account says "ends …".
3. **A club:** About › Club account, choose a level, name a new club, and pay.
   - **Check:** you land on the new club's page as its admin, with a **Club account** card. Change the level
     and add a seat there; Stripe's invoice for the difference shows in Manage billing.
4. **A failed renewal:** in the Dashboard, open the Premium subscription's customer and replace the card with
   **4000 0000 0000 0341** (attaches, then declines), then use a **test clock** to move time past the renewal
   (Billing › Subscriptions › the subscription › Advance time is only for subscriptions made on a test clock;
   simplest is to make a customer on a test clock in the Dashboard and subscribe it there). The listener shows
   `invoice.payment_failed`; the account stays Premium and is emailed. When Stripe gives up, Premium ends.

## 7. Other things worth a look

- **A hold running out:** register, then leave the pay page for 20 minutes. The car is released, the driver
  is emailed, and nothing is charged.
- **Card errors:** the card **4000 0000 0000 0002** is declined. The message shows on the pay page, and the
  car stays held.
- **Changes:** add an adult to a paid car. My registration shows **Pay $10 now**. Take them off again, and
  $10 is refunded.
- **Part refund by organizers:** on the car's page, under **Paid online**, enter an amount and press
  **Refund**.

## 8. Afterwards

Stop the two listeners. Then remove the four `STRIPE_…` settings and restart, unless you're moving straight
on. Online payment switches off, and events take money at check-in again. Test clubs keep their (sandbox)
account IDs.

**Going live** is a separate, deliberate step. You'll need:
- live keys;
- permanent webhook endpoints in the Dashboard (Developers › Webhooks), on API version `2026-12-16.endive`;
- a change to `payments.key_ok`, which refuses live keys today.

Test clubs' sandbox account IDs need clearing then too (`UPDATE clubs SET stripe_account_id = NULL,
stripe_ready = 0`).
