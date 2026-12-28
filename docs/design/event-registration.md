# Event registration (design)

Dec 24, 2026 · Bob Paauwe · status: **decided, ready to build** (Bob's answers of Dec 24 folded in)

Mock-ups: the "Event registration mockups" design canvas (10 screens), with screenshots in
`docs/design/registration/`:

- [1. Public event page](registration/1.%20Public%20event%20page.png)
- [2. Register, car and people](registration/2.%20Register%2C%20car%20and%20people.png)
- [3. Register, waiver and pay](registration/3.%20Register%2C%20waiver%20and%20pay.png)
- [4. My registration](registration/4.%20My%20registration.png)
- [5. Registration setup](registration/5.%20Registration%20setup.png)
- [6. Registrations list](registration/6.%20Registrations%20list.png)
- [7. Email teams](registration/7.%20Email%20teams.png)
- [8. Check-in](registration/8.%20Check-in.png)
- [9. Club waivers](registration/9.%20Club%20waivers.png)
- [10. Premium RSVP](registration/10.%20Premium%20RSVP.png)

## Goals

Bob's requirements, in order:

1. Register a **car**, with one or more people in it, some possibly under 18, who need a minor
   liability release. A registered car becomes one of the event's **teams**.
2. Registration is open only **between two dates**.
3. Each event gets a **public page** with its details and the registration form, shown and active only
   while registration is open.
4. The form asks for at least the driver's name, email and phone. Passengers give the same, except
   children: a yes/no and a few details. TSD events ask for a **class**.
5. **Entry fees**, with a **CarRallys service fee** on top.
6. **Meal choices** for events with a meal.
7. **Electronically signed liability waivers**, which can be specific to a club.
8. Organizers get a **list of registrations**, sortable and filterable, and can **email** selected teams
   or all of them.

Also, the process must be as easy as possible for people registering and for organizers.

## Decided (Dec 24)

- **No account needed to register.** The confirmation email links to a private "My registration" page
  (a long random code in the address) to view, change or cancel. Signed-in members get the form filled
  in, and their registrations show on My Dashboard.
- **Waivers are signed by typing a name and ticking I agree.** Each signature is stored with the time,
  IP address, device and the waiver's exact text, and a PDF copy is emailed to the signer. A parent or
  guardian signs a minor release for each child.
- **First version includes:** a car limit and a waitlist, price options (early bird, member price,
  discount codes, extra people and meals at a price), cancelling and refunds, and check-in at the event.
- **Payments:** Stripe Connect is recommended (see Payments). Online payment depends on a payments
  foundation that the memberships need anyway. Everything else here can be built first, with
  "pay at check-in" until a club has connected payments.
- **CarRallys' fee is 12% of all money CarRallys collects** (entries and meals), taken from the club's
  share; CarRallys pays the card fees from it. Nothing is added for the person registering. No money
  collected, no fee. If a club charges $30 a car, the registrant pays $30, CarRallys keeps $3.60 and
  the club gets $26.40.
- **Refunds are full refunds** of what was paid. The card fee Stripe keeps on a refunded payment comes
  out of the club's share.
- **Children:** a first name and age for each child (needed for a release per child).
- **Other adults' email is required.**
- **Car numbers** in order of registration for now.
- **Full registration is for clubs.** Premium members' own events get a public page and an RSVP only;
  Free members get neither (see Plans).
- **Member price** is the club's: members on the club's list, with the club deciding.
- **The waitlist (48 h to take a spot) and the 20-minute hold** are fine.
- **Contact details stay with the event** and go only when the event is deleted (see Keeping data).
- **Pay at check-in and free events** keep full registration, with no fee, even once a club has
  connected payments. If clubs use that to avoid the fee, it gets addressed then.
- **Cancel, don't delete:** an event with online payments or signed releases can be cancelled but not
  deleted.
- **Premium RSVP** asks for name, email, people in the car and a note: no phone.
- **Every club level** gets full registration.
- **Refunds the club makes, after the event too, cost the club the card fee.** If CarRallys causes an
  event to be cancelled, CarRallys refunds its whole fee and pays the card fees (a site admin refund
  "at CarRallys' cost").
- **No walk-up entries in registration.** CarRallys isn't at the event to take money. A club that takes
  cars on the day does it outside registration, adding them as teams (or with self sign-up) as now.

## For the person registering

**Public event page** (screen 1), `/e/<slug>`:
- The event's photo, title, type, date and check-in time, start and finish, what's included, classes,
  and the organizers (with a contact form; their addresses aren't shown).
- **Registration card**: open until the close date, cars left, the prices, **Register a car**, and
  "Already registered? Find my registration", which emails the link again.
- The card shows no CarRallys fee: the price is the price.
- The card changes when registration is not open yet ("Email me when it opens"), full ("Join the
  waitlist"), closed, or the event is over (results).
- This page replaces the current announcement for events that use registration. It builds on event
  visibility (`audience.py`): a public event, or one shared with clubs, gets the page.

**The form** (screens 2–3), phone first, three steps:
1. **Car and people:**
   - The driver's name, email and phone.
   - Other adults: name and email required (the email is for their release and the event emails);
     phone as the organizer sets.
   - "Anyone under 18?" yes/no; if yes, each child's first name and age.
   - Class (TSD), one meal choice per person, the car (make, model, colour), an emergency contact,
     and the organizer's own questions.
   - The car is **held for 20 minutes** from here, so a full event can't be oversold while people type.
2. **Waiver:**
   - The club's release in a scroll box (full screen and PDF too).
   - Each adult types their name and ticks; or "Email it to Casey", who signs from a link.
   - A minor release for each child, signed by a parent or guardian chosen from the adults in the car.
   - Releases not signed by the event can be signed at check-in.
3. **Review and pay:**
   - The charges line by line and a discount code. No fee is added.
   - **Pay** goes to Stripe's hosted payment page (cards, Apple Pay, Google Pay); the entry goes to
     the club.
   - "Pay at check-in" appears only if the organizer allows it.

**My registration** (screen 4):
- Shows paid and release status per person, with "Send again" for an unsigned release.
- On the day: add to calendar (.ics), directions.
- Changes: change people, class, car or answers (charging or refunding the difference), change
  meals, the receipt, and cancel (a full refund) until the change deadline.
- Offers to make an account with the same email. Waitlisted cars see their place instead.

**Emails:** confirmation (with the link and receipt); a release request for each adult with an email
who hasn't signed; "a spot opened, finish within 48 hours" (waitlist); reminders a week and a day before
(with anything unsigned or unpaid); the team's phone link before a live event.

## For organizers

**Registration setup** (screen 5): a Registration page on the event, in ten short sections, with a
"Ready to open?" checklist:
1. **When:** open and close dates and times; show the page before it opens.
2. **Cars:** the most cars; when full, a waitlist or closed; how long a freed spot is offered (48 h);
   car numbers in order of registration or set by hand.
3. **Who's in the car:** the most people; under 18 allowed (with the minor release) or not; which
   details are required for the driver and other adults.
4. **Classes:** which of the club's classes are offered (TSD and any event with classes).
5. **Prices and payment:**
   - Entry per car and how many people it covers; each extra adult; each child.
   - Early-bird price and date; club member discount; late price.
   - Discount codes (amount or the whole entry, with a use limit).
   - Where the money goes (the club's connected Stripe account), CarRallys' 12%, and whether to
     allow pay at check-in (the club takes that money itself).
6. **Meals:** one or more meals, each with choices, prices, who they're for (anyone or under 18), and
   an optional limit per choice; a choice per person or a count per car.
7. **Waivers:** the participant and minor releases (the club's, chosen from screen 9); every adult or
   the driver only; signing at check-in allowed.
8. **Questions:** car, emergency contact, T-shirt sizes, and the organizer's own (text, choice,
   yes/no).
9. **Changes and cancelling:** the deadline for teams to change or cancel themselves, with a full
   refund. After it, the organizer refunds any amount by hand.
10. **Emails:** a note added to the confirmation; reminders; email the organizers about each
    registration.

**Registrations list** (screen 6):
- **Totals:** cars against the limit, waitlist, people (and children), money paid and due at check-in,
  releases missing, and meal counts for the caterer.
- **Filters:** search, status (registered, waitlist, cancelled), not paid, releases missing, with
  minors, class. **Columns** adds phone, car, emergency contact and each question. Every column sorts.
- **Bulk actions:** email selected or all, set class, mark paid, send release reminders.
- **Other actions:** add a car by hand, download CSV, settings, close now or reopen.
- **A car's page** has everything: answers, the receipt and payments, signed releases as PDFs, change
  or move to the waitlist, set the car number, refund, cancel.

**Email teams** (screen 7):
- **To:** selected cars, all, the waitlist, not paid, releases missing or a class; everyone in each car
  with an email, or drivers only.
- **Message:** subject and message with fill-ins ({first name}, {car number}, {class},
  {registration link}, {unsigned releases}), a test to yourself, and a copy.
- Sent from CarRallys with replies to the event's contact; kept on the event's Messages list.

**Check-in** (screen 8):
- For organizers and helpers on a phone; works without signal like the stop editors.
- Search or filter (not in, needs something, in); each car shows paid and release status.
- "Casey signs on this phone", mark paid (pay at check-in), change class, and **Check in** (gives the
  car its phone code).
- No walk-up entries: cars entering on the day are added as teams, or use self sign-up, as now.

**Club waivers** (screen 9):
- The club's releases (participant, minor, optional others such as photo consent), each with its
  versions and signature count; downloads of every signature.
- **Editing:** text (the route sheets' markup) or an uploaded PDF, with fill-ins; who signs (each adult,
  or a parent or guardian for each child); the signer's relationship to the child.
- Saving makes a new version: everyone who signed keeps the words they signed.
- CarRallys provides no legal text; the page says to have the club's insurer or lawyer check it.

## Payments

**Recommended: Stripe Connect.**
- **Clubs:** each club connects a Stripe account from its club page (Stripe's own short onboarding
  form). Payments go to the club, CarRallys' fee is taken off as an application fee, and the club is
  paid by ACH to its bank.
- **One account for everything:** the same Stripe account takes Premium and club plan subscriptions
  (Stripe Billing).
- **Square** works too, through each club's own Square account (OAuth and an app fee), but every club
  needs a Square account and the fee has limits on small payments.
- **Venmo:** neither pays clubs by Venmo.

**How the money moves** (Stripe destination charges):
- The registrant pays the total. Each payment carries an application fee of 12% for CarRallys; the
  rest goes to the club's Stripe balance and on to its bank.
- With destination charges, Stripe takes its card fee from the platform, so CarRallys pays it out of
  its 12%. Online US card rate: 2.9% + 30¢, so on an $82 payment CarRallys keeps $9.84 and pays about
  $2.68.
- **Refunds:** the registrant gets back everything they paid. Stripe doesn't return its card fee on a
  refund, so CarRallys hands back its 12% less that card fee, and the club's share pays the rest.
  CarRallys neither gains nor loses on a refunded payment, and the club is out the card fee only.
  (Stripe can refund part of an application fee, which is what this needs.)
- A part refund (a person or a meal taken off) works the same way, in proportion.

**Payment states:** unpaid, paid, at check-in, refunded, part refunded, waived (a 100% code).
Webhooks record each charge and refund.

**Before online payment:** an event's fee is "pay at check-in" (or free), and organizers mark cars
paid. Online payment switches on per club once it has connected.

## Data model (proposed)

New tables (SQLite, in `db.py`):

| Table | Holds |
| --- | --- |
| `event_registration` | One row per event: dates, car limit, waitlist rules, numbering, people limits, minors, required fields, classes offered, prices (JSON, in cents), pay at check-in, waiver and minor waiver ids, signing rules, change deadline, refund rule, confirmation note, reminders, the public slug |
| `registrations` | One per car: event, secret code (the email link), status (`held`, `registered`, `waitlist`, `offered`, `cancelled`), held or offered until, team id, class id, car, emergency contact, answers (JSON), discount code, amount due and paid, pay status, account (if signed in), checked in at, timestamps |
| `registrants` | One per person: registration, role (`driver`, `adult`, `child`), name, email, phone, age (children), position, account (if one) |
| `meals`, `meal_choices`, `meal_orders` | Meals per event; choices with price, who for, limit; one order per person (or a count per car) |
| `discount_codes` | Event, code, amount or whole entry, use limit, note |
| `reg_questions` | Event, kind, label, choices, required, position (answers in `registrations.answers`) |
| `waivers`, `waiver_versions` | Per club; versions keep the text (or PDF) and who saved it |
| `signatures` | Waiver version, registration, signer (registrant), for (a child), typed name, relationship, signed at, IP, device, a hash of the text, the PDF |
| `payments` | Registration, provider, provider id, amount, CarRallys fee, kind (charge, refund), status, time |
| `event_messages`, `message_recipients` | What was sent, to whom, by whom |
| `clubs` (new columns) | `stripe_account_id`, payments status |

**Teams:** a registered car creates its team (name = the driver's name, driver and navigator filled in,
class, car number when given), so the board, printing, timing and results work unchanged. Cancelling
removes the team; the waitlist has no team. Self sign-up by event code stays for events without
registration.

## Plans and permissions

**By plan** (Bob, Dec 24). What an event gets follows **whose event it is**: a club event gets the
club's features, whoever organizes it; a personal event gets its owner's plan.

| | Free | Premium (own events) | Club events |
| --- | --- | --- | --- |
| Public event page | No | Yes | Yes |
| Taking names | No | RSVP: name, email, people in the car, a note; open and close dates; a car limit | Full registration |
| Each RSVP or registration becomes a team | | Yes | Yes |
| Fees, discount codes, member price | | No | Yes (once the club connects payments) |
| Meals, waivers, classes, own questions | | No | Yes |
| Emailing teams | | No (confirmation and reminder emails only) | Yes |
| Waitlist, check-in | | No | Yes |

**Changes to existing rules this needs:**
- **Self sign-up and announcements:** a Premium or club event with an event page uses it in place of
  the announcement page; self sign-up by code stays for events without registration or RSVP.
- **Personal events on paper (Free):** unchanged, with no public page.
- **A Premium member who organizes a club event** gets the club's full registration there, not RSVP.
- **A club organizer on the Free plan** (a club seat holder) gets full registration on the club's
  events, as seats already give club features.
- **Club levels:** every club level gets full registration.

**Who can do what:**
- **Organizers** set up and see everything. **Helpers** use check-in and see names, status and
  emergency contacts only.
- **Club admins** keep the club's waivers and connect payments.
- **Teams** see only their own registration (by link or account).
- **Member price:** the club decides who is a member. Club admins keep the member list (the club's
  members on CarRallys, with an optional "member until" date) and turn member prices on per event.
  A member is recognized when signed in, or by an email on the list.

## Keeping data

- No card numbers ever reach CarRallys: Stripe's payment page takes them.
- Names, emails, phone numbers, answers and meal orders stay with the event, for as long as the
  event exists, and go when the event is deleted.
- **Decided:** an event with online payments or signed releases can be cancelled but not deleted, so
  the records for refunds, disputes and the club's accounts survive. Signed releases belong to the club
  (its insurer may need them years later): they stay on the club's Waivers page even if the event goes.

## Built

**Phase 1** (branch `registration`, Dec 24, 2026): `registration.py`, templates `reg_*.html`,
`static/registration.js`, `tests/test_registration.py`.
- **Settings** at `/events/<id>/registration` (organizers): take registrations, open and close dates and
  times (the clubs' time zone, `RALLY_TIMEZONE`, default America/Los_Angeles), show the page before it
  opens, the most cars, the most people a car, under 18 allowed or not, other adults' phone, the classes
  offered, the car and emergency contact questions, the public page's words and the entry fee as text,
  the change deadline, a note for the confirmation, and emails to organizers.
- **The public page** `/e/<slug>`, up while the event is open (or later) and registration is on; the
  card shows not open yet, open (cars left), full, closed or over. Organizers can preview it. The
  audience's event page links to it.
- **The form** `/e/<slug>/register`: no account needed (a signed-in member's name and email are filled
  in). One registration per driver email: a second try emails the link again.
- **Each registration becomes a team**, numbered in order (`teams.source = 'registration'`). A live
  event's number of cars follows its teams; a printed event's grows to the highest car number.
- **My registration** `/r/<code>`: change (people, class, car, answers) or cancel until the deadline;
  cancelling takes the team off. "Find my registration" emails the link again, to the driver or another
  adult in the car.
- **The organizers' list** `/events/<id>/registrations`: totals, registered / cancelled / all, a CSV, and
  cancel a car. A Registration card on the event page.
- **Premium RSVP**: a Premium member's own event gets the same pages in RSVP form (name, email, people
  in the car, a note).
**Phase 2, waivers** (Dec 24): `waivers.py`, templates `waivers.html`, `waiver_sign.html`, `reg_releases.html`,
`tests/test_waivers.py`.
- **The club's waivers** at `/clubs/<slug>/waivers` (club admins, linked from the club page): for adults
  (each signs for themselves) or for minors (a parent or guardian, for each child, with the relationship
  asked). The words use simple markup (paragraphs, `# ` headings, `- ` bullets, `**bold**`) and
  fill-ins ({event} {date} {club} {child} {age}). Changing the words saves a new version. A waiver can be
  put away; its signatures stay. Each waiver's signatures download as a CSV.
- **The event's settings** pick a participant release and a minor release, and every adult or the
  driver only.
- **Signing:** after registering, the car goes to `/r/<code>/sign`. Each adult there types their name as
  registered and ticks I agree; a parent or guardian chosen from the car's adults signs for each child.
  The other adults are emailed their own link, `/sign/<token>`, once (Send again on My registration
  sends it again), which also offers the children's releases. Nothing about signing stops a
  registration.
- **Each signature** keeps the words signed (fill-ins in) and their SHA-256, the typed name, the child
  and age, the relationship, the time, the IP address and the device; the signer is emailed a PDF.
  `/signatures/<id>.pdf` is for the club's admins, the event's organizers and helpers, and the car (with
  its code).
- **Status:** My registration shows each release (with PDFs and Send again); the organizers' list has a
  Releases column, with a page per car. Changing a registration keeps everyone who stays, and their
  signatures.
- **Cancel, don't delete:** an event with signatures can't be deleted.
- Not in yet: an uploaded PDF as a waiver's words, signing at check-in (phase 6).

**Phase 3, the list and emails** (Dec 24): `regmail.py`, templates `reg_car.html`, `reg_email.html`,
`reg_message.html`, `tests/test_regmail.py`.
- **The list:** search (names, emails, phones, car, emergency contact, note), Releases missing, With
  children, a class; every heading sorts; totals include the releases not signed; the CSV follows the
  filters. Tick cars for **Email selected**, **Send release reminders** (each unsigned adult's link
  again, and the driver the list) and **Set class** (the team's too).
- **A car's page** `/events/<id>/registrations/<rid>` for organizers and helpers: everyone in it with
  email and phone, class, car, emergency contact, releases with PDFs; organizers can **Change** it (the
  same form, any time; the driver is emailed), set the car number (no two alike), send the confirmation
  again, email the car and cancel it.
- **Email teams** `/events/<id>/registrations/email`: to the selected cars, all, the cars with releases
  to sign, or a class; everyone in each car with an email or the drivers only. Fill-ins: {first name}
  {car number} {class} {registration link} {unsigned releases} {event} {date}. A test to yourself,
  a copy. The email says it's from the organizer with their address (Reply-To too with
  `RALLY_MAIL_SHARE_REPLY_TO=1`). At most 400 people a send. Each send is kept under **Sent before**.
- **Reminders** a week and a day before (each a setting, on by default), once per car, with any release
  still to sign; a week before also sends unsigned adults their link again. They run from the hourly
  housekeeping check (`qa.purge_now_and_then`), as the host has no scheduler, and show under Sent before.
**Phase 4, prices, meals, questions and the waitlist** (Dec 24): `regextras.py`, `tests/test_reg_phase4.py`.
- **Prices:** an entry per car covering N adults, each extra adult, each child, an early-bird price (until a
  date), a late price (from a date), a club member discount (members on the club's list, signed in or with a
  member's email) and discount codes (an amount or the whole entry, with a most uses). A car's price is
  worked out from when it registered, so a change after the early bird keeps it; a car keeps its code
  through changes. Until online payment it's **due at check-in**: on My registration, the confirmation,
  the list (a Due column and a total) and the CSV. The form shows a running estimate (`registration.js`).
- **Meals:** written as lines (`[Meal]`, then `Choice | price | most | under 18`); each person picks one of
  each meal or none; "most" limits a choice (none left shows on the form); "under 18" is for children
  only. Totals for the caterer head the list. Saving keeps choices that stay; removed ones with orders are
  put away.
- **Questions:** written as lines (`Question | text, choice or yes/no | choices / … | required`); answers
  show on My registration, the car's page and as CSV columns.
- **Car limit and waitlist:** checking the limit and saving happen in one database transaction, so two
  people can't both take the last car. When full, the form puts the car on the **waitlist** (or says it's
  closed). A cancellation offers the spot to the oldest waitlisted car, held for it for `offer_hours`
  (48 by default); **Take the spot** on My registration registers it (team, car number, releases). An offer
  not taken lapses (the hourly check) and goes to the next car. Raising the limit offers spots too.
  Organizers can register a waitlisted car now (even past the limit), offer it the next spot, take it off,
  and email the waitlist. A Waitlist tab on the list.
- The **20-minute hold** while registering came with online payment (phase 5).
- Not yet: the tutorial (phase 7).

**The Club Payment Services Agreement (Dec 26):** `agreements.py`. The club's Payments page shows the
statement (with a link to the agreement) and a checkbox; Set up payments stays off until it's ticked, and the
server refuses it too, and refuses a page opened before a newer version came out. A club takes payments
only while it has accepted the version clubs must accept. Site admins publish the text at Site admin ›
Agreements; each change is a new version (it can say a new acceptance is needed, or not for a small fix), and
anyone can read it at `/legal/club-payments-agreement`. Evidence, kept for California's Uniform Electronic
Transactions Act (Civil Code 1633.7 and 1633.9): the exact statement and agreement text (with SHA-256s), the
signed-in club admin (id, name, email, whether it was confirmed), the club, the UTC time, the network address,
X-Forwarded-For and User-Agent, the page, and a SHA-256 of the whole record. Records and versions can't be
changed or deleted (database triggers) and don't depend on the account or club still existing. The admin is
emailed a copy with the agreement attached; club admins and site admins can download the record.

**After trying it (Dec 25):**
- The emergency contact is asked for but optional.
- Club payments page: once the club is set up it shows a short summary and **Change the club's details**,
  which opens Stripe's account management (each part with its own Edit), not the onboarding form's
  Review and confirm.
- **Events** (`/events`, in the menu): every upcoming event whose public page is up, soonest first, with its
  photo, date, club and where registration stands; search by event, club or town, and by route type. A
  club's page lists its own under **Coming up**, for visitors too.
- The public page follows the mock-up more closely: the event's photo (uploaded in the settings, under The
  public page; otherwise the course's photo when the course is public; organizers see a placeholder),
  About with headings (`## `), lists, bold and italic, Map and directions, the driving time, and
  **Organizers** with **contact the organizers**: a form that emails them with Reply-To the sender, without
  showing their addresses (rate-limited, with a hidden field for scripts).

**Phase 5, online payment** (Dec 24): `payments.py`, `templates/club_payments.html`, `templates/reg_pay.html`,
`static/club-payments.js`, `static/reg-pay.js`, `tests/test_payments.py` (against `tests/stripe_fake.py`),
`tsd_rally/.env.example`. Stripe Connect exactly as agreed with Stripe: Accounts v2, Express dashboard,
the recipient configuration (`stripe_balance.stripe_transfers`), CarRallys collecting fees and covering
losses, destination charges, embedded onboarding. The API version is pinned (`2026-12-16.endive`); only
sandbox keys are accepted for now.
- **The club's account:** club admins, `/clubs/<slug>/payments` (linked from the club page). Set up payments
  makes the account (once, prefilled with the club's name and the admin's email), then Stripe's embedded
  onboarding and notification banner, styled with the site's colours. The club is ready when
  `stripe_transfers` is active; when Stripe needs more, club admins are emailed and the page shows the form
  again. Online payment for the club's events pauses (they fall back to check-in) until it's fixed.
- **The event:** registration settings, Prices: How teams pay, at check-in or online (online only once the
  club is ready).
- **Registering:** a car with money due is held for 20 minutes (`held`, counted toward the car limit) and the
  driver goes to `/r/<code>/pay`: Stripe's Payment Element (the methods turned on in Stripe's Dashboard: keep it to cards and wallets),
  for a PaymentIntent made on the server with the amount, a 12% `application_fee_amount`, the club's account
  as `transfer_data.destination`, and an idempotency key. Pressing Pay checks the hold (and keeps it 10 more
  minutes for the bank's check). The return page asks Stripe whether it went through; so does the
  `payment_intent.succeeded` webhook, whichever is first. Then the car is registered and confirmed. A hold
  not paid in time is released (`unpaid`) and the driver emailed; a payment that arrives after that is
  registered if there's room, otherwise refunded in full at CarRallys' cost.
- **Waitlist:** taking an offered spot means paying first; the offer's own deadline holds the spot.
- **Changes:** one that costs less refunds the difference; one that costs more shows Pay the difference on
  My registration (or it's paid at check-in).
- **Refunds:** cancelling (team or organizers) refunds everything paid online. Each refund reverses the
  transfer, then hands back CarRallys' fee less Stripe's card fee (an application fee refund), so the club is
  out the card fee and CarRallys nets nothing. A site admin can tick "CarRallys caused this": its whole fee
  goes back. Organizers can refund part from the car's page. Refunds made in Stripe's Dashboard are
  recorded from `charge.refunded`.
- **Disputes:** `charge.dispute.created` records it and tells the club admins and the site admin, who answers
  it in Stripe. `charge.dispute.closed` (also handled): if lost, the club's share is taken back (a transfer
  reversal) and Stripe's dispute fee comes out of what CarRallys hands back; won costs the club nothing.
  Since no more than the transfer can be taken back, the club's part of a dispute fee is capped at what
  CarRallys would have handed back: on a $45 entry the club is out $5.40 and CarRallys covers $11.21 of the $15.
- **Webhooks:** `/stripe/webhook` (snapshot events of this account and connected accounts) and
  `/stripe/webhook/thin` (v2 thin events: the club's account is looked up again). Both check Stripe's
  signature and refuse when their secret isn't set; each event is handled once (`stripe_events`).
  `payout.failed` emails the club admins.
- **Tables:** `payments`, `refunds`, `disputes`, `stripe_events`; columns `clubs.stripe_account_id`,
  `stripe_ready`, `stripe_needs`; `event_registration.pay_online`; `registrations.held_until`.
- An event with payments can be cancelled but not deleted.
- `passenger_wsgi.py` reads a `.env` next to it (kept out of git), for the Stripe keys on GoDaddy.
- **Checked against the Stripe sandbox (Dec 24):** with `stripe listen` forwarding both kinds of events, a test
  club onboarded and turned ready from the thin events; a 4242 card payment registered the car (PaymentIntent
  $45, fee $5.40, the club as destination, no `on_behalf_of`); cancelling refunded $45, reversed the $45
  transfer and handed back $3.79 of the fee (the club out the $1.61 card fee); a 0259 card's dispute was
  recorded, and accepting it took back the $45 transfer. Every event got a 200. The run found three things the
  stand-in couldn't: this API version refuses `payment_method_types`, Stripe rejected an unreachable
  `business_url`, and a failed attempt's idempotency key could be reused; all fixed.

 `checkin.py`, `templates/checkin.html`, `static/checkin.js`,
`static/checkin-sw.js`, `tests/test_checkin.py`.
- `/checkin/<event id>` for organizers and helpers (linked from the event page's Registration card and the
  list): search by name or car number; Not in / Needs something / In / All. Tap a car for its car,
  phone, emergency contact, meals and (live events) team code, what it still needs (money due, releases
  to sign), and **Paid**, a class, **Check in** or **Undo check-in**.
- **Without signal:** a service worker (`/checkin/sw.js`, scope `/checkin/`) keeps the page and its
  files; the cars as last seen are kept on the phone; each change is shown at once and queued on the phone,
  then sent in order when there's signal (each says what it sets, so a repeat does no harm). Every 20
  seconds with signal, the page sends what's waiting and fetches the other phones' check-ins.
- **Sign on this phone** opens the car's signing page (needs signal) and comes back to check-in.
- Paying at check-in sets `registrations.paid_cents` (`paid_how` 'at check-in'); the list shows paid and
  what's still due, and the In badge.
- No walk-ups: cars entering on the day are added as teams on the event page, or use self sign-up.

  (phase 3), the waitlist, holds, prices and meals (phase 4), online payment (phase 5), check-in
  (phase 6).

## Phases (proposed)

0. **Payments foundation** (its own project): the CarRallys Stripe account, plan subscriptions, clubs
   connecting Stripe.
1. **Setup, public page, form, confirmation and My registration**, creating teams; free or pay at
   check-in. Premium RSVP comes with it (a subset).
2. **Waivers:** the club's waivers and versions, signing in the form and by email link, minors, PDFs.
3. **The registrations list, a car's page, CSV, email teams, messages, reminders.**
4. **Car limit, holds and waitlist; prices, codes and meals.**
5. **Online payment:** Stripe Connect (embedded onboarding, Payment Element, destination charges), the fee,
   refunds, disputes and cancelling. Built (above); the plan subscriptions of phase 0 are still to do.
6. **Check-in on a phone**, offline.
7. **Tutorial and screenshots.** Built (Dec 28): the Registration guide in How it Works; pictures from
   `screenshots.py --only registration`.

All of phases 1 to 7 are in 1.7.0.

## Still to do

- **Going live with payments** (later, when Bob decides): live Stripe keys; permanent webhook
  endpoints in the Dashboard (Developers › Webhooks, API version `2026-12-16.endive`: snapshot events for
  this account and connected accounts at `/stripe/webhook`, thin events at `/stripe/webhook/thin`) in place
  of `stripe listen`; change `payments.key_ok`, which refuses live keys on purpose; clear test clubs'
  sandbox accounts (`UPDATE clubs SET stripe_account_id = NULL, stripe_ready = 0, stripe_needs = ''`);
  check the Dashboard's payment methods (cards and wallets only) in live mode too.
- **Plan subscriptions** (phase 0): Premium and club plans billed through Stripe, in the same sandbox. Next,
  once registration is merged.
- From the suggestions below, not built yet: **calendar files**, and **deleting contact details** after
  the event (data stays with the event for now).

## Open questions

None left: all answered Dec 24 (see Decided).

## Suggested additions (beyond the list)

- The **20-minute hold**, so a nearly full event can't be oversold.
- An **emergency contact** and the **car**, for safety and check-in.
- **Check-in** gives the car its number and the team's phone code.
- **Reminders** with anything unsigned or unpaid.
- **Calendar files.**
- **Meal counts** for the caterer.
- **Workers' discount codes.**
- A **contact form** instead of showing the organizers' addresses.
- **Deleting contact details** after the event.
