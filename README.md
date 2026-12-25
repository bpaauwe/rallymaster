# CarRallys

A small Flask web app that turns a time-speed-distance (TSD) rally route, typed or pasted as plain text, into printable **participant instructions**, **rally master sheets** and **measure sheets**. Edit the text, regenerate, and every time recalculates. It also makes untimed instruction sheets for **group drives**.

It doesn't create a route for you. It takes a route you already have and keeps the paperwork in step as the route changes.

## Why

- **Easier route maintenance.** Clubs often keep routes in spreadsheets where the time formulas depend on the mileage difference between rows, so adding or deleting a row means fixing formulas. Here a route is just lines of text: add, move or delete a line and everything recalculates.
- **Easier for first-time rally masters.** Built-in tutorials walk through a TSD rally (from a simple route to a full set of sheets), a group drive, a photo rally (from photo spots to results), a Q&A rally (from questions to results), a poker run, a course marker rally, a clue trail (from places to the place summary), and running an event from draft to closed, plus finding a public route and making it yours, and keeping your routes online. The hub shows each visitor the guides they can use: signed out, the route guides; signed in, also Your routes; club organizers, everything.

## Features

- Plain-text route input, one instruction per line (also load `.txt` / `.csv`, save as text or CSV)
- Participant, rally master and measure outputs, printable or as a **PDF** (US Letter)
- Odometer check, timed rally sections, transit zones and notes
- Speed changes (CAST), pauses, suffix text, checkpoints, and out points (`TOD` + car number, `NEXTMIN`)
- Mileages entered to 1/1000 mile are kept as typed and calculated at 1/100 mile
- Times in seconds or decimal minutes (1/100 min)
- **Spreadsheet download**: a CSV with Excel/Sheets formulas for every calculated value, so a route can be backed up and edited outside the app
- Bold / italic markup, multi-line instructions, large-print layout for reading in a moving vehicle
- Custom section headings (`[TRANSIT: Lunch stop]`) and `<LABEL>` references that print another instruction's number
- An optional club **logo** beside the title on every sheet (PNG or JPEG; not saved with the route)
- **Group drives**: a second event type for untimed drives, with a Before box, a numbered route (mileage optional) and an After box, as a driver sheet or measure sheet
- In-app help and tutorials (`/tutorial`): TSD rally, group drive, photo rally, Q&A rally, poker run, course marker rally, clue trail and events
- **Route library and accounts**: sign up, save routes to a searchable library with versions, share them publicly or with your club, and copy other clubs' public routes (with the original author credited)
- **Clubs and events**: club members and roles, and events that run one version of a course with their own title, date, logo, organizers and print list (cover page, general instructions, route sheets), printed one by one or as one PDF
- **Courses and events** (`docs/design/courses-and-events.md`): **Run this course** (as published, or just the roads as any type), events on the teams' phones or **on paper** (every member's own events on Free), **Run this event again** (for its organizers, and for others when they allow it), and **derived courses** listed as variations of their original

## Quick start

Requires Python 3.10 or newer.

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 for the route library, or http://127.0.0.1:5000/editor to make sheets without an account. Click **Tutorial** for a walkthrough.

The database (SQLite) is created on first use at `tsd_rally/instance/rally.sqlite3`, and a secret key is generated next to it. See **Settings** below.

Run the tests from the repository root with `python -m pytest tests`.

## Input format

One item per line, fields separated by `|` (trailing fields optional):

```
mileage | instruction | speed | pause | suffix | general
```

```
0.00 | START: Leave parking lot, turn right on Main St | 30
1.20 | Left at stop sign onto Oak Rd
3.45 | Right at T onto County Rd 5 | 35
7.80 | Left at Y | 25 | 30
8.40 | Checkpoint 1 | | | | CP 1
12.00 | FINISH
```

`[ODOMETER CHECK]`, `[RALLY]` and `[TRANSIT]` section headers (with an optional printed title, as in `[TRANSIT: Lunch stop]`), `OUTPOINT` and `NOTE` lines, and markers such as `@` (master-only mileage), `**bold**` and `<TZ1>` (replaced by the RI number of the instruction with `TZ1` in its general field) are covered in the in-app **Help** section.

### Group drives

Choose **Group drive** at the top of the page. The route has up to three sections: `[BEFORE]` and `[AFTER]` are free text printed in boxes above and below the route (a blank line starts a paragraph, `- ` starts a bullet), and `[ROUTE]` has one instruction per line:

```
mileage | instruction | label
```

The mileage is optional (`| Stay in the right lane`), `NOTE | text` adds an unnumbered line, and the optional label lets `<LABEL>` elsewhere print that instruction's number. Saved text files start with `Type: Group drive` so they reopen in the right mode.

## Project layout

| File | Purpose |
|---|---|
| `app.py` | Creates the app, settings, the editor without an account, and the sheet, PDF and spreadsheet pages |
| `examples.py` | Example routes used by the tutorials and the editor (including one of each kind of live event) |
| `db.py` | The SQLite database: tables and query helpers |
| `auth.py` | Accounts: sign up, sign in, email confirmation, password reset, form protection |
| `perms.py` | Who can see and change routes, clubs and events |
| `library.py` | The route library, route pages, downloads, and the route editor (save, versions, copy, Copy as…, editors) |
| `routeinfo.py` | Distance, time and counts worked out from a route's text; the text and CSV downloads; `for_viewer()`, which leaves organizer-only parts out of what others see |
| `kinds.py` | Route types and their line layouts (TSD rally, group drive, and the live event types still being built) |
| `convert.py` | Copy as another route type: rewrites the route text and lists what changed |
| `clubs.py` | Clubs, members and roles, general instruction versions |
| `events.py` | The dashboard, events and event printing; Run this course, events on paper, Run this event again |
| `mapmiles/` | Mileages from the map: reading driving instructions, following them on a road map read a cell at a time, and building the map file (`flask --app app road-map`; setting `RALLY_ROAD_MAP`) |
| `eventroute.py`, `course.py`, `audience.py` | Courses and events: an event's own copy of its course (and Just the roads, Change the roads); the course split from what an event lays on it; who can see an event |
| `admin.py` | Site administration: accounts, clubs and routes (site admins only) |
| `bulk.py` | Bulk actions on routes: owning club, visibility, route type, delete, owner |
| `live.py` | Live events: live settings, teams, team cards, join links (each team's in its details, and all of them as a CSV for writing NFC tags), and phones joining or signing a team up |
| `stages.py` | Event stages (draft, open, active, closed, cancelled), the live phase, what each allows, and moving between them |
| `board.py` | The live board: counts, map and check-in feed for organizers and helpers, check-ins by hand, merging duplicate teams |
| `photo.py` | Photo rallies: photo spots, capture on the phone, scoring rules, results and pin corrections (from photo-rally) |
| `poker.py`, `templates/card_stops.html`, `static/card-stop.js` | Poker runs: the Card stops editor (how each card is got, shown or hidden, radius, position) |
| `markers.py`, `templates/markers.html`, `static/marker-stop.js` | Course marker rallies: the Markers editor (kind and points, trap, radius, direction including the phone's own direction of travel) |
| `markers_play.py`, `static/marker-found.js` | Course marker rallies on the day: markers found become awards with their points; the team's phone lists them and shows each new one full screen; the event's Marker rules; award by hand and remove; results, ties and the trap report; warnings for markers found together and traps the pre-run found |
| `checkins_auto.py`, `static/track.js` | Automatic check-ins: the team's phone sends where it is while the event runs, and the server checks the line between each pair of fixes against the automatic stops |
| `poker_hands.py`, `poker_deal.py`, `templates/staffed.html`, `templates/stop_codes.html`, `static/poker-hand.js` | Poker runs: hands and their names, the shoe and dealing from every way of checking in, finishing, the staffed stops page, stop QR codes, and the team's cards on the phone |
| `poker_results.py`, `templates/poker_results.html`, `templates/poker_deal_team.html` | Poker run results, exact ties (the draw-off or an order set by hand), and dealing missed cards by hand |
| `tools/load_test.py` | Load test for a poker run: N phones (60 by default) driving past automatic card stops, posting positions and asking for their hands, organizers watching the board; reports response times and checks the dealing |
| `positions.py` | Stop positions and photos (in each stop's `route_stops` row), drafts, and who may see a photo |
| `photo_scoring.py` | Photo rally scoring and the pin check, pure functions (from photo-rally) |
| `stops.py`, `stopstore.py` | Stops: the `[STOPS]` text format (reading, checking and writing it), and the `route_stops` table that keeps each route version's stops (import, export, copying forward, converting routes saved with stops in their text) |
| `stop_editor.py`, `templates/questions.html`, `static/stop-editor.js`, `static/stop-editor.css`, `static/editor-sw.js`, `static/editor-offline.js` | The stop editors: the phone-first Questions editor for Q&A rallies (drafts, Save version, moving questions, the instruction picker, reference photos and spots), saving without signal (a service worker at `/routes/editor-sw.js`), the QR codes on draft sheets, and the parts the Photo spots and Card stops pages share (`_stop_list.html`, `_stop_savebar.html`, `_stop_position.html`; `EDITORS` lists each route type's editor) |
| `qa.py` | Q&A rallies: questions, answers, automatic scoring, organizers' rulings, results, and proof photos (who may see them, deleting them after the event) |
| `qa_views.py` | Q&A rally pages: grading (the page and the live board's pop-up), results and the CSV, the team's results, and proof photos |
| `run.py` | The team's run page: stops in the team's own order, route instructions, the Mark API, offline use (from photo-rally) |
| `static/run.js`, `static/gps.js`, `static/run-sw.js`, `static/photo-spot.js` | The run page's mark queue and GPS sampling, its service worker, and photo spot capture (from photo-rally) |
| `qr.py` | QR codes as SVG, pure Python (from photo-rally) |
| `throttle.py` | Pauses sign-in after repeated wrong passwords |
| `units.py` | Distances shown in feet and miles, or meters and km |
| `tsd.py` | Parsing and time/speed/distance calculations |
| `drive.py` | Group drive layout parsing (also used by live event routes) and sheet model |
| `sheet.py` | Builds the printable sheet as a data model (shared by HTML and PDF) |
| `pdf_output.py` | PDF output (reportlab) |
| `export.py` | Spreadsheet CSV with formulas |
| `templates/` | Editor, printable output, the tutorials (`templates/tutorial/`), and the library, route, event, club and account pages |
| `tests/` (repository root) | Tests for accounts, the library, clubs, events, sharing, stops, route conversion, live events and the run page; `tests/js/sw_test.js` tests the service worker with Node (run by pytest when Node is installed) |
| `trail.py`, `templates/places.html`, `static/place-stop.js` | Clue trails: the Places editor (clue and photo, what's shown when found, how it's found, check question, hint, points, radius, position; the first place is the start, the last the finish) |
| `trail_play.py`, `templates/play/trail.html`, `static/trail.js` | Clue trails on the day: each team's order, one clue at a time, We've found it (radius and check question), automatic places, the way to the finish, claims held without signal, hints and maps; the event's Clue trail rules (order, points, help costs); the board's trail rows, marking a place found by hand (`templates/trail_team.html`), results and the place summary (`templates/trail_results.html`) |
| `static/lists.js` | My Dashboard: search, filters and the scrolling box for long event and route lists (the filters are remembered per account) |
| `version.py` | The site's version (`VERSION`), shown only on the Site admin pages; raise it with each release you deploy |
| `static/` | Favicon and app icons (regenerate with `python tools/make_icons.py`; source logo in `tools/`) |
| `static/tutorial/`, `tools/screenshots.py` | The tutorials' screenshots, and the script that remakes them (and the design docs' "as built" images) from demo events of each type: `python tsd_rally/tools/screenshots.py` (`--only markers`, `trail`, `area`, `routes`, `drive` or `measure` for one set; `--road-map` with a map file for the Mileages from the map pictures, which are skipped without one). It needs Playwright and Pillow. |
| `fonts/` | Bundled Liberation Sans for the PDF (see `fonts/LICENSE-LiberationSans.txt`) |

## Running a photo rally

1. **Route:** New route, choose **Photo rally**, and write the route as for a group drive. Add a `[STOPS]` section with one line per photo spot, ending with a short name for the team's list and an optional description shown under the photo: `P1 | photo | | | Red barn | A red barn with a quilt block on the end wall`. When you save, the stops are kept apart from the route text (a `[STOPS]` section typed in later is merged in by key), and route files you download write them back in.
2. **Photo spots:** on the route page, **Photo spots**. Add, name, describe, move and delete spots there, or open each spot on your phone at the place itself: take its photo and capture its position (about 30 seconds of GPS). Changes are drafts until you press **Save version**, so a session in the field makes one new version. A position typed on the stop's line (`P1 | photo | 38.7421,-120.7987`) is used until one is captured.
3. **Draft:** create an event from the route. Set its details (including feet or meters), the scoring rules and the print list. Only the event's organizers see a draft.
4. **Open:** press **Open the event**. Add teams and print their cards, or turn on self sign-up. Phones that join see only the event's name and date. Switch on **Pre-run** for a team that should prove the course: it sees the route and photo spots and can mark them, shown as Test. Helpers now see the event's name, date and teams. While the event is open or active, its route is hidden from everyone but its editors and the event's organizers.
5. **Active:** on the day, press **Make active…** (it offers to delete the test teams and their marks). Every team sees the route and photo spots; details, route and print list lock. Use the **Live phase** switch: **Viewing**, then **Running** while teams mark, then **Scoring**. Watch the **Live board**: counts, a map of the spots and where each team last marked, and the check-ins as they arrive. Helpers can use it and **Check in by hand** for a team whose phone failed; organizers can also rename, merge or remove self sign-ups there. A live event's number of cars follows its teams.
6. **Closed:** the **Results** page ranks the teams and checks each pin against where teams marked it; correct a pin if most teams sit off to one side. Press **Close the event** to publish the results to teams. **Reopen for scoring** goes back to fix a result, and **Run this event again** starts next year's as a new draft.

Each stage can go back one step while nothing would be lost: open to draft until a phone has joined, active to open until a team has marked. Every move is logged.

## Running a Q&A rally

Teams answer questions about the route on their phones; the app scores what it can, organizers grade the rest, and the highest total wins. The tutorial's Q&A guide walks through it with screenshots.

1. **Route:** New route, choose **Q&A rally**, and write the route as for a group drive. Add and change questions on the route's **Questions** page (made for a phone, so questions can be written at the place itself), or add a `[STOPS]` section with one line per question: `Q1 | question | @CH | pts=2 ans=red; maroon | What color is the barn at the corner?`. Options are `pts=`, `type=number` (with `within=`) or `type=photo`, and `ans=` last; add choices after the question for multiple choice.
2. **Draft, Open, Active, Closed:** as for a photo rally. A pre-run team tries the questions; its **Edit** pop-up clears its test answers so it can run again.
3. **Grading:** answers that match `ans=` score by themselves. The rest (and every photo) wait on the live board's **To grade** row and the **Grading** page, where identical answers are grouped so one ruling decides every team's. Grade as answers come in or after.
4. **Photos:** only the team and the event's organizers see a photo answer, and photos are deleted a set number of days after the event closes (Live settings, 30 by default).

## The event area

A live event can warn teams that leave the area around its stops. On the event page, **Event area** turns it on: a rectangle around every stop with a position, plus a margin on every side (1 mile by default). With it on, every team's phone sends its position while the event runs, as poker runs and course marker rallies already do. A phone that goes outside shows a red warning (it checks itself, so it needs no signal), and the live board counts and flags teams outside and draws the area (`area.py`, `static/track.js`). The events tutorial covers it.

## Group drive positions

A group drive line can have a fourth field: where the instruction happens, as latitude,longitude (`2.10 | Right at the T | | 38.9412,-121.0360`). It's never printed. The route's **Positions** page places them on a map, and **Measure mode** (`/routes/<id>/measure`) is a measuring drive on a phone: tap **Here** at each instruction to save its position and its mileage from a GPS trip meter, to 1/1000 mile, in place of the typed mileage (`drive_positions.py`, `static/measure.js`). Since 1.2.1, Measure mode works for every route type but clue trails (`measuring.py`). Each type measures every instruction's mileage and collects the positions it needs:
- **TSD rallies:** checkpoints and out points. Their position goes in a field after general, never printed, and **Checkpoints (CSV, for Richta)** lists them with their Richta checkpoint types.
- **Photo rallies:** photo spots, with a held capture (about 30 s of GPS readings averaged, parked where the photo is taken) and the spot's photo if you take it there.
- **Poker runs:** card stops.
- **Q&A rallies:** questions with one place. A question marked **Along the way** isn't asked for.
- **Course marker rallies:** on-course markers, with the direction of travel.

A stop comes up between the instructions, after the instruction it's placed **Near** (every stop editor has the picker). A stop that already has a position also comes up by itself when the car is within 300 m. **Stops…** captures any stop out of order.

**Drive mode** (`drive_mode.py`, `static/drive.js`) uses them: a group drive event's page makes one **drive link** (with printable QR code cards) that participants open on their phones, with no sign-in. It reads each instruction aloud as the car comes up to it and again at it, by position when it has one and by mileage when it doesn't, and shows a map with the car. It works from the event's opening until a week after its date, and nothing is sent back.

## Running a clue trail

Each team's phone shows one clue at a time; finding the place shows its story and the next clue. Time doesn't count: places found earn points, less any help bought. The tutorial's clue trail guide walks through it with screenshots.

1. **Route:** New route, choose **Clue trail**, and write what teams read before they start in `[BEFORE]`. Set up the places on the route's **Places** page (made for a phone): the first is the start and the last the finish. Each has a clue (and photo), what teams learn when they find it, how it's found (**We've found it** within a radius, or automatically), an optional check question and hint, and points (10 by default). As `[STOPS]` lines: `P2 | place | 38.9012,-121.0686 | ans=1891 | The water tower | Climb the hill... | Built after the fire of 1889... | What year is painted on the tank? | Look up from the school playground`.
2. **Clue trail rules** on the event page: the order (rotated by default, the same, or shuffled), points or none, hints and maps and what they cost (2 and 6; a place found with help still earns at least 1), whether teams can ask the way to the finish, and an optional time to head there.
3. **On the day:** the live board shows each team's places, what it's looking for, and flags teams stuck on one clue for 30 minutes or that asked the way. **Places…** marks a place found by hand, with a reason, or takes one back.
4. **Results:** by points (or places found), ties shared, with a summary of each place: who found it, the average time, and the help used. Positions are deleted after the event as for poker runs.

## Design notes

- [Route management](docs/design/route-management.md): a database of routes others can search and reuse, accounts and clubs, and events with their own print list.
- [Live event types](docs/design/live-events.md): poker runs, course marker rallies, photo rallies and scavenger hunts run from phones on one shared engine, starting from photo-rally.

## Deployment

Any WSGI host works. For Passenger (e.g. cPanel "Setup Python App"), use a `passenger_wsgi.py` such as:

```python
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from app import app as application
```

Install `requirements.txt` into the app's virtual environment. If `reportlab` is missing, only PDF downloads are affected; if `pypdf` is missing, only an event's "download selected as one PDF" is affected.

The `instance/` folder next to `app.py` must be writable by the app (it holds the database, photo rally photos, Q&A proof photos and the generated secret key). The database runs in SQLite's WAL mode, which adds `rally.sqlite3-wal` and `rally.sqlite3-shm` files beside it while the app runs; back them up together, or copy the database with `sqlite3 rally.sqlite3 ".backup copy.sqlite3"`. Back up `instance/rally.sqlite3` and `instance/photos/`. Proof photos (`instance/proof/`) are deleted a set number of days after each event closes, so backups that keep them longer than that keep them past what teams were told.

### Settings

Set these as environment variables (in cPanel's "Setup Python App", under Environment variables):

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Signs sessions and email links. If unset, one is generated and kept in `instance/secret_key`. |
| `RALLY_DATABASE` | Path of the SQLite database (default `instance/rally.sqlite3`) |
| `RALLY_MAIL_SERVER`, `RALLY_MAIL_PORT` (587), `RALLY_MAIL_USERNAME`, `RALLY_MAIL_PASSWORD`, `RALLY_MAIL_FROM`, `RALLY_MAIL_TLS` (1) | SMTP for the confirmation and password reset emails. Without a mail server the emails are written to the log instead. |
| `RALLY_PUBLIC_URL` | The https address printed in team card QR codes and in the join links for NFC tags, e.g. `https://example.com/rally` (blank: the address each request came in on). Phone GPS needs https. |
| `RALLY_PHOTOS` | Folder for photo rally photos (default `instance/photos`). Back it up with the database. |
| `RALLY_PROOF` | Folder for Q&A rally proof photos (default `instance/proof`). Only a team and its event's organizers see them; they're deleted after each event (Live settings). |
| `RALLY_PREVIEW_TYPES` | Live route types to offer before they're finished, for a test site (comma separated). Every type is finished now, so it has nothing to offer until a new one is being built. Leave unset on the live site. |
| `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_THIN_WEBHOOK_SECRET` | Online payment for event registration, through Stripe Connect (`payments.py`). Sandbox keys only for now; see [Testing online payment](docs/payments-sandbox-test.md). Without them, events take money at check-in. They can also go in a `.env` file next to `passenger_wsgi.py` (copy `.env.example`; never commit it). |
| `RALLY_FEE_PERCENT` (12) | CarRallys' fee on money taken online. |
| `RALLY_TRUST_PROXY` (0) | `1` only if exactly one proxy in front of the app sets `X-Forwarded-For`. Sign-in pauses after 5 wrong passwords from one address, or 10 against one account, for up to 15 minutes; behind a proxy every visitor can look like the same address. |

On GoDaddy cPanel hosting, outgoing connections to other mail servers (ports 587 and 465) may be blocked. Use GoDaddy's local relay instead: `RALLY_MAIL_SERVER=localhost`, `RALLY_MAIL_PORT=25`, `RALLY_MAIL_TLS=0`, no username or password, and a `RALLY_MAIL_FROM` address on your own domain. Add `include:secureserver.net` to the domain's existing SPF record (one SPF record only) so the emails aren't marked as spam.

### The master account and who can do what

Set `RALLY_ADMIN_EMAIL` (and, for the first start, `RALLY_ADMIN_PASSWORD`, at least 8 characters; optionally `RALLY_ADMIN_NAME`). When the app starts it makes sure that account exists and is a site admin: a new account gets that password and is already confirmed; an existing account keeps its own password. Remove `RALLY_ADMIN_PASSWORD` after the first start; it isn't used again. Use "Forgot password" to change the master's password.

| Who | Can |
| --- | --- |
| Master account | Make or remove site admins, plus everything a site admin can do |
| Site admin | Create clubs, make club admins and organizers, add, disable or delete any account (**Site admin** in the menu) |
| Club admin | Add people to the club (a new account is emailed a link to choose its password) as members or organizers, make members organizers, approve join requests |
| Club organizer | Create the club's events and edit the club's routes |
| Any account | Create courses, ask to join a club, and run events of their own (on paper on Free; on the teams' phones too with Premium) |

The master can't be demoted, disabled or deleted, and only the master can disable or delete another site admin. Deleting an account moves its routes to you or to the club's admin, or (for spam) deletes them; routes an event uses are always kept.

If an email can't be sent, the page says why and names the server and port it tried, and the error is written to the app's log.

## Importing routes from the old route database

A one-off, two-step import (see `tsd_rally/importer.py` for how each field is mapped):

1. On a computer that can reach the old database, export its routes to a JSON file (MySQL needs `pip install pymysql`; the script asks for the password):

   ```bash
   python tsd_rally/tools/export_old_routes.py --host localhost --user ME --database OLDDB --out routes.json
   ```

2. Copy `routes.json` to the server, then in cPanel's Terminal (inside the app's virtual environment, in the `tsd_rally` folder) check it, then import it:

   ```bash
   flask --app app import-routes routes.json --owner you@example.com --dry-run
   flask --app app import-routes routes.json --owner you@example.com
   ```

The old `info` column (question answers and the like) becomes the route's **Additional information**, which prints as its own sheet. A route imported before this mapping had it put in the description: running the import again moves it, unless the description has been edited since.

The old `distance` and `duration` become the route's **Distance** and **Driving time**, which can be edited in Route details; with `--update`, they are also filled in on edited routes where they're still blank.

HTML in the old text (bold, italic, paragraphs, line breaks, lists, links, tables) is turned into the sheets' markup. `--update` imports again every route that hasn't been edited in the app since it was imported, so routes imported before a conversion improved get it too; edited routes are left alone and listed.

Lines with no `|` (older routes) are imported as instructions with no mileage, and a distance of 0 in the old database is left blank. Routes edited in the app since they were imported are left alone by `--update`, except that a blank or 0 distance is set; add `--reimport-edited` to import those again too, each as a new version, so the edited version stays in the route's history (View or Restore it on the route page). `--only 12,15` limits a run to those old database ids, which the report shows as `[old N]`.

The dry run lists every route and anything to check (checkpoint or rally-master-only lines, unreadable mileages or durations) and saves nothing. Routes are matched on their old id, so running the import again skips routes already imported. The owner must already have an account.

## License

MIT: see [LICENSE](LICENSE). The bundled fonts keep their own license in `fonts/`.
