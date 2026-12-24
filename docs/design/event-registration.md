# Event registration (design)

Dec 24, 2026 · Bob Paauwe · status: **draft, for discussion**

Mock-ups: the "Event registration mockups" design canvas (9 screens). Screenshots go in
`docs/design/registration/` once the design settles.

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

## For the person registering

**Public event page** (screen 1), `/e/<slug>`:
- The event's photo, title, type, date and check-in time, start and finish, what's included, classes,
  and the organizers (with a contact form; their addresses aren't shown).
- **Registration card**: open until the close date, cars left, the prices, **Register a car**, and
  "Already registered? Find my registration", which emails the link again.
- The card changes when registration is not open yet ("Email me when it opens"), full ("Join the
  waitlist"), closed, or the event is over (results).
- This page replaces the current announcement for events that use registration. It builds on event
  visibility (`audience.py`): a public event, or one shared with clubs, gets the page.

**The form** (screens 2–3), phone first, three steps:
1. **Car and people:**
   - The driver's name, email and phone.
   - Other adults: name required, email and phone as the organizer sets. An email lets that person
     sign the release on their own phone.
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
   - The charges line by line, a discount code, and the CarRallys service fee.
   - **Pay** goes to Stripe's hosted payment page (cards, Apple Pay, Google Pay); the entry goes to
     the club.
   - "Pay at check-in" appears only if the organizer allows it.

**My registration** (screen 4):
- Shows paid and release status per person, with "Send again" for an unsigned release.
- On the day: add to calendar (.ics), directions.
- Changes: change people, class, car or answers (charging or refunding the difference), change
  meals, the receipt, and cancel (refund by the event's rule) until the change deadline.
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
   - Where the money goes (the club's connected Stripe account), the service fee, and whether to
     allow pay at check-in.
6. **Meals:** one or more meals, each with choices, prices, who they're for (anyone or under 18), and
   an optional limit per choice; a choice per person or a count per car.
7. **Waivers:** the participant and minor releases (the club's, chosen from screen 9); every adult or
   the driver only; signing at check-in allowed.
8. **Questions:** car, emergency contact, T-shirt sizes, and the organizer's own (text, choice,
   yes/no).
9. **Changes and cancelling:** the deadline, and the refund rule (everything but the service fee,
   half, none). After it, the organizer refunds by hand.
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
- "Casey signs on this phone", take payment (mark paid), change class, **Check in** (gives the car its
  number, if not yet set, and its phone code), and **walk-up entry** with the same form.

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

**Payment states:** unpaid, paid, at check-in, refunded, part refunded, waived (a 100% code).
CarRallys' fee is refunded or not per the event's rule. Webhooks record each charge and refund.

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

- **Organizers** set up and see everything. **Helpers** use check-in and see names, status and
  emergency contacts only.
- **Club admins** keep the club's waivers and connect payments.
- **Teams** see only their own registration (by link or account).
- **Plans:** proposed, registration for club events and Premium members' events, with fees only
  where a club has connected payments. To decide.
- **Privacy:** phone numbers and emergency contacts are deleted (or hidden) a set time after the event;
  signatures are kept per the club's retention (7 years by default).

## Phases (proposed)

0. **Payments foundation** (its own project): the CarRallys Stripe account, plan subscriptions, clubs
   connecting Stripe.
1. **Setup, public page, form, confirmation and My registration**, creating teams; free or pay at
   check-in.
2. **Waivers:** the club's waivers and versions, signing in the form and by email link, minors, PDFs.
3. **The registrations list, a car's page, CSV, email teams, messages, reminders.**
4. **Car limit, holds and waitlist; prices, codes and meals.**
5. **Online payment:** Stripe Checkout, the service fee, refunds and cancelling (needs phase 0).
6. **Check-in on a phone**, offline, with walk-up entries.
7. **Tutorial and screenshots.**

## Open questions

1. **Service fee:** a flat amount per car or a percentage? How much? Added for the registrant
   (as mocked up) or taken from the club's share? Charged on free events or pay at check-in? Who pays
   the card fees (mocked up: the club, from its share)?
2. **Plans:** which plans can use registration, and can a Free member's personal event take free
   registrations?
3. **Car numbers:** in order of registration (mocked up as an option), or always at check-in?
4. **Other adults:** is email optional (as mocked up) or required? It's needed for them to sign on their
   own phone.
5. **Children:** a first name and age for each child is needed to sign a release per child. OK, rather
   than only a yes/no?
6. **Member price:** does "club member" mean an active member of the club on CarRallys? Many clubs'
   lists aren't on CarRallys yet.
7. **Refunds:** does the default rule (everything but the service fee) suit? Stripe keeps its card fee
   on a refund, so the club pays that.
8. **Waitlist and holds:** 48 hours to take a spot, and a 20-minute hold while registering?
9. **Retention:** how long to keep signatures (7 years proposed) and contact details (a year after the
   event)?
10. **Walk-ups:** pay on the day by card too (Stripe on the organizer's phone), or cash only for now?

## Suggested additions (beyond the list)

- The **20-minute hold**, so a nearly full event can't be oversold.
- An **emergency contact** and the **car**, for safety and check-in.
- **Check-in** gives the car its number and the team's phone code.
- **Walk-up entries** at check-in.
- **Reminders** with anything unsigned or unpaid.
- **Calendar files.**
- **Meal counts** for the caterer.
- **Workers' discount codes.**
- A **contact form** instead of showing the organizers' addresses.
- **Deleting contact details** after the event.
