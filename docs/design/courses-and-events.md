# Courses and events: design

Status: design agreed Dec 18, 2026 (in conversation with Bob). Branch `course-event-split`. **Phase 1 built Dec 18** (`eventroute.py`, `tests/test_event_copies.py`). Decisions are listed at the end.

On the site, the roads are called a **course** (more descriptive than "route"). The code and tables keep `route` until phase 2 renames them.

## Why

The site was built around **routes**: a route is created, made public, shared, and used by events. That breaks down as soon as a route is used more than once:

- **Several events on one route.** Who can edit it? If each event needs a small change (a different checkpoint, a moved photo spot), every change is made to everyone's route. Versions keep an event's copy stable, but don't let events differ.
- **Joe's reprint.** Free member Joe prints a public route, runs it, and plans to run it again. Before he does, the owner changes it, and Joe's next printing is different.
- **Visibility.** To keep a route secret before an event, the site hides the whole route from everyone else while any event uses it, even a public route, and even from other clubs. Each rule we tried was a compromise.

The cause: a "route" today is two things in one record. It's the **roads** (instructions, mileages, positions) and also **what's laid on the roads for one event** (TSD speeds and checkpoints, photo spots, questions, card stops, answer keys) plus some of the event's details (start times and menus in the [BEFORE] text). The route-o-matic records that were imported are mostly past events, so the library already holds "almost a complete simple event" rather than a course design.

## What the site is for

Make it easier for car club members to **put on events**, starting with the Sacramento Miata Club, and let clubs **see and reuse what other clubs do**.

1. **Visitors** see events and courses presented in a way that makes them want to join and explore.
2. **Free members** can take something they find here and easily put on a simple event.
3. **Premium members** can create original, complex events.
4. **Clubs** give members a community to identify with, more than a set of privileges.
5. **Sharing** across clubs: the Mustang club can see what the Corvette club runs, and the other way round.

## The model

### Course

**The roads.** Reusable, and the thing the library lists.

- The turn-by-turn instructions, with mileages and positions (each line keeps a hidden id from one revision to the next).
- Where it starts and finishes, and the [BEFORE] and [AFTER] text that describes those places.
- The odometer check: a measured stretch of road that an event may choose to use.
- Name, description, credits (author, attribution), photos, regions, towns and counties, distance, driving time, difficulty, tags, when it was measured, and its measured track.
- **Additional information** about the roads, if any (notes for anyone driving it). An event can have its own too.
- **No type.** The same course can carry a TSD rally one year and a photo rally the next.
- **Visibility: private or public.** The owner or a site admin changes it. Courses aren't shared with clubs.
- **A public course is locked.** It changes only when the real world does (a road realigned, a 4-way stop that became a roundabout). Such a change makes a new **revision** with a short reason ("Hwy 49 roundabout, Mar 2027"). Events keep the revision they used; later events, and drafts, are offered the new one.
- **Its events.** A course lists the events that used it, with each one's date and club, for anyone who can see the course. Opening an event needs access to the event (below).

### Event

**One running, and everything laid on the course for it.**

- **Its type:** group drive, TSD rally, photo rally, Q&A rally, poker run, course marker rally, clue trail.
- **The type's layer**, which points at course lines by their hidden ids:
  - TSD rally: speeds, pauses, out points, transit zones, checkpoints (with their positions, kinds and messages), suffixes and general notes, and whether to use the course's odometer check.
  - Photo rally: photo spots. Q&A rally: questions. Poker run: card stops. Course marker rally: markers. Clue trail: places and clues.
  - Group drive: notes such as a regroup stop.
- **Secrets:** answer keys, spot and checkpoint positions, the rally master sheet, the event's own additional information (answers and the like).
- **Running details:** title, subtitle, date, start time and car zero time, sign-in, menu and lunch, contacts, cover page, general instructions, logo, print list, teams and classes, scoring settings (per event, starting from the type's defaults), live settings and results.
- **Course optional.** Clue trails (teams find their own way) and other live-only types can run with just a start place and their stops. These are Premium only, since they need the phones.
- **Lineage:** "Based on Foothills Photo Rally, Oct 2025" when it was started from another event, so reruns show as a line.
- **Owner and club:** an event belongs to the person who organizes it. A club's own events (run with its organizer seats) are held by the club.

### Reuse

- **Run this course:** a new event on a course, with an empty layer to fill in.
- **Run this event again:** a new event with a copy of another event's layer, secrets and settings, on the same course (or its newest revision). Only the running details are left: date, times, contacts, menu. Teams start empty; results stay with the old event. Covers annual events, and Joe rerunning a public event.
- **Change the roads:** a different lunch stop or a detour makes a **derived course**, private to its maker and credited "Based on Gold Country Loop by Bob". Published, it shows under the original as a variation, not as a look-alike.

Copies happen only when something really differs: each running is a real event, and a derived course is a real variation.

## Who can see what

### Courses

| | Private course | Public course |
| --- | --- | --- |
| Owner, site admins | view, edit, copy, publish | view, copy, revise for real-world changes |
| People the owner invites | view or edit, as given | view, copy |
| Signed-in members | — | view, copy, run |
| Visitors | — | view |

### Events

Events are **private**, **shared with clubs**, or **public**.

| | Private | Shared with clubs | Public |
| --- | --- | --- | --- |
| Organizers (and the holding club's admins) | everything | everything | everything |
| Shared clubs' admins | — | details and results | details |
| Shared clubs' members | — | details | details |
| Signed-in members | — | — | details, and secrets once the event has closed |
| Visitors | — | — | details, never secrets |
| The teams that ran it | their results | their results | their results |

- **Results are never public.** Teams see theirs on their team page (through their join code); no account needed.
- **Before an event runs**, everyone but its organizers sees only its **announcement**: title, date, type, description, start place and club. Materials (participant sheets, map, layer) open up once it closes, to whoever may see its details. This replaces today's rule that hides a whole route while an event uses it.
- **Secrets** reach a signed-in member through "Run this event again" (into their own new event) or on a closed public event. Someone could copy the keys before another running; accepted, since a rerun can change its secrets.

### Plans

- **Free:** create courses and paper-only events, on their own courses or anyone's public ones, and rerun public events; share their events with their clubs or make them public. No live phone events, and later no registrations.
- **Premium:** adds live phone events with results, and the live-only types (clue trails, course marker rallies).
- **Club accounts:** seats for the club's admins and organizers, who run the club's events, as now.

## What this replaces

- Route visibility "My club" and "Public after the event": courses are private or public; events carry club sharing; "publish the course after the event" is a step the owner takes.
- The held-back rule (`perms.held_back`): replaced by event announcements in phase 3. It stays until then.
- One text holding roads and layer: phase 2 splits them. A single combined text stays as an import and export format (old route-o-matic and route files still load).

## Moving existing data

- Each route becomes a course, and each route version a revision. Its lines get hidden ids.
- The type layer (TSD fields, `route_stops`, additional information) moves to each event that uses that version. A route with a layer and no event gets a draft event holding its layer, so nothing is lost.
- The imported route-o-matic records (`routes.source_ref`) that carry a date become a course plus a past event on that date, so the Miata club's own history appears first.
- Running details written into [BEFORE] and [AFTER] text (times, menus) stay with the course; organizers move them to the event as they go.
- Event data that already keys on the event (teams, check-ins, answers, awards, TSD times, overrides) is unchanged; stop keys stay the same.

## Phases

### Phase 1: an event's own copy, when it needs one

The small first step. It fixes Joe's reprint and lets events differ without touching anyone else's route, without making copies nobody needs. It fits the final model: in phase 2 the copy's layer becomes the event's.

- **A private route is used directly.** An event on a private route (typically one built for that event) uses the route itself: editing it from the event edits the route, as today.
- **A published route is used as it is, until it needs a change.** Once a route is public or shared with a club, its current version is what was published. An event on it points at that version and needs no copy. The event page says so, hides the route's editing links, and offers **Make this event's own copy**: that copies the version, with its stops, positions and measured track, into a route owned by the event (`routes.event_id`; `copied_from_id` and `source_version_id` point at the source), and the event moves to it. From then on the editors work on the copy. (Built as an explicit button rather than on the first save, so the organizer knows which route a change goes to.) The same applies to a private route the organizer can't edit.
- **Publishing a route an event is using:** the event keeps using the version it has; its next change makes its copy, as above. Nothing is copied at the moment of publishing.
- **Copies are hidden:** event copies never show in Explore, My routes, Featured or counts. Their visibility is the event's: its organizers (and the holding club's admins) see and edit them.
- **Source changes:** when the source route gets a newer version, the event page offers it, as today's "newer version" note does, with what changed. Taking it moves the event to the newer version, or, for an event with a copy, replaces the copy's text with the newer version's, keeping the event's own stop positions where the stop keys match.
- **Change route:** switching an event to another route drops its copy, if it had one.
- **Existing events:** nothing to move. Each keeps pointing at its version; one on a published route gets a copy on its first change.
- **Organizers need only see the route.** The Dec 14 rule (an organizer must be able to edit an event's route) existed so that each event's changes stayed its own. With copies made on the first change, an organizer can make an event on any route they can see; a change makes their copy and never touches the source.
- **Kept until phase 3, narrowed:** the held-back rule, since a private route used directly still holds the event's stops. Only an event made by someone who can edit the route holds it back; an event on someone else's published route doesn't hide that route from anyone.
- **Create an event** is on every route page for anyone who can make events, not only the route's editors.

### Phase 2: split course from event

Everything that reads a route today (sheets, PDFs, the spreadsheet, timing, the phones, drive mode) reads one combined text. So phase 2 keeps the course and the layer apart underneath, and **composes the combined text when it's needed**: nothing downstream changes while the data splits.

**Steps**

1. **Split and compose** (built Dec 18: `course.py`, `tests/test_course_split.py`). `split(text, kind)` gives the course text, its line ids and the layer; `compose()` puts them back. Every example route comes back meaning exactly the same (same header, same rows, same warnings).
   - **Course text** is a group drive's format (`[BEFORE]`, `[ODOMETER CHECK]`, `[ROUTE]`, `[AFTER]`; `mileage | instruction | label | where`; `NOTE | text`), so any course can be driven as a group drive.
   - **A TSD rally's course:** its instructions and out points (as the places they are), with mileages and positions; the odometer check.
   - **A TSD rally's layer:** each line's speed, pause, suffix, general, message, out time and hidden mileage (@); and, in order, everything that isn't a course line: file headers (Title:, Date:...), section headers ([RALLY], [TRANSIT: Lunch stop]), NOTE lines, checkpoint and time check lines, comments. A deleted course line's notes move to the next line.
   - **Group drives and the live types** are already course text; their stops are kept apart (route_stops). Their layer is empty for now.
   - **`flask --app app check-courses`** splits and composes every saved route version and lists any that don't come back the same, with the first row that differs and its line. It changes nothing. Run it on a copy of the real database before step 3.
   - **A TSD line the parser can't read** (free text with no mileage, such as a group drive's [BEFORE] text in a route switched to TSD) stays in the layer as written, and gives the same warning.
2. **Line ids kept across revisions** (built Dec 19: `course.carry`, `course.resplit`). A new revision's lines are matched to the previous one's by their words, not their mileage: a re-measured line, or one with a typo fixed or a road renamed in the same place, keeps its id; added lines get new ids; the layer is relabeled to match, so speeds, notes and checkpoints stay on their lines. Confirmed on the real database (all routes pass `check-courses`, Dec 19).
3. **Store them apart** (built Dec 19). `course_revisions` (the course text and its line ids) and `route_versions.course_revision_id` and `layer_json`. Every version written (`db.insert` or `db.update` of its text) is split and stored, carrying its line ids from the route's previous version, or for an event's own copy from its source version, so the copy shares the source's course revision. A version that changes only the layer shares the previous course revision. Older versions are filled in on start. `route_versions.text` stays the composed text, which everything still reads. `check-courses` also checks that each stored course and layer compose back the same.
4. **Events' layers** (built Dec 19). An event's copy shares its source's course revision and line ids (step 3), so it is the event's own layer on the source's course. When the source's **course** changes (a re-measured mileage, a roundabout), the event page offers **Use the new course**: the copy takes the new instructions and mileages, and its own layer stays on its lines (a TSD rally's speeds, sections, checkpoints and notes; a live type's stops and their positions). A change the source makes to its own layer (its speeds, its stops) isn't offered. Changes the event made to the instructions themselves are replaced by the source's course. (`eventroute.source_update`, `take_source_update`.)
5. **Editors** (built Dec 19; decided with Bob: text stays the main editor; an event's copy changes only its layer; try a table).
   - **Edit as text** stays, for people who write routes that way; saving it stores the course and the layer.
   - **Course** (a TSD rally's route page, `/routes/<id>/course`): the roads alone, as a group drive. Saving it keeps the rally's layer on its lines (a deleted line takes its speed with it; notes before it move to the next line). Read-only in an event's copy.
   - **Table** (`/routes/<id>/table`, `static/tsd-table.js`): a row per instruction, out point, checkpoint, note, section, header or comment, with **+ below** (choose the kind of row), move up and down, and delete on every row; **@** for a mileage on the master sheet only. Saved as the same text (`course.table_text`), so the times are worked out from it and nothing needs fixing when lines come and go; the parser's warnings show after saving.
   - **An event's copy changes only its layer.** Saving a change to its instructions, mileages or positions (as text or in the table) is refused with the first difference; the table fixes those cells and offers only checkpoints, notes and sections to add. Measuring and instruction positions send the organizer to the source route. Changing the roads for an event is phase 4's derived course.
6. **Retire the scratch editor** (built Dec 20). `/editor` no longer edits without saving:
   - **The tutorials' buttons** (now **Make me a copy of this example**, on every tutorial) give the member their own private copy of the example in My routes, with its stops, and open it in the editor. The same copy each time (`routes.source_ref = "example:NAME"`), so clicking again doesn't pile up copies. A type the member's plan can't make goes to Create with the Premium note. Visitors are asked to join first, as before. (A draft event of the example, as first planned, is left for phase 4's Run this event.)
   - **"Open in the editor"** on a route page (a copy in the scratch editor, for people who can't edit the route) is gone: **Copy Route**, beside it, has the same rule and keeps the copy. Old `/routes/<id>/open` links land on the route's page.
   - `/editor` with no example goes to Create.

**Phase 2 is complete** (Dec 20).

Combined text import and export stay, so existing route files and route-o-matic exports still load.

### Phase 3: library of courses, event visibility

**Steps**

1. **Event visibility** (built Dec 20: `audience.py`). An event's **Who can see it** section: private (organizers, helpers, share links), shared with clubs (any of the event's own club and the organizer's clubs), or public, and an optional **announcement**. Before an event closes, its audience sees only the announcement (title, date, type, club, the announcement, where it starts); a draft isn't announced; a cancelled one says so. Once it closes: the participant documents; for a public event, signed-in members see the rest of the print list too (rally master sheet, answer keys), visitors never. Results: organizers and helpers as before, the shared clubs' admins once it has closed, and teams on their team page. The event page opens for visitors when the event is public.
2. **Lists** (built Dec 20). A course's page shows **Events run on it** to anyone who can see the course: each event's date and club, and its name and a link for those who may see it (drafts left out). A club's page lists the events it holds or that are shared with it, for whoever may see them.
3. **Featured counts events** (built Dec 20: `activity.EVENT_WEIGHT = 5`). Each event announced, running or run on a route, or on an event's copy of it, dated within the 90-day window or later, counts 5, alongside its views (1), copies (2) and prints (3).
4. **Courses are private or public, and locked once public** (built Dec 20; decided with Bob: no routes used My club, so nothing loses access).
   - Who can see a course: **Private**, **Public on a date** (private until then, public by itself; each of the owner's events on it moves the date to the day after), or **Public**. **My club** is no longer offered (Route details, bulk actions); club sharing is on events. On start, a dated course whose date has passed becomes public, and any My club course private.
   - **Make the course public** on an event's page once it has run, for whoever manages the course (or the source of the event's copy).
   - **A public course is locked:** changing its roads (as text, in the table, or on the Course page) needs a note saying what changed on the road, or isn't saved; its own layer (speeds, stops) changes freely. The note goes with the version, and events with their own copy see it when offered the new course.
   - **Nothing is held back any more** (`perms.held_back` is gone): an event's audience sees only its announcement until it runs, and a course built for an event stays private until its owner publishes it.
5. **"Course" on the site** (built Dec 20; decided with Bob). Every user-facing "route" is now "course": page titles, headings, buttons, labels, messages, placeholders and the tutorials' text (Course library, My courses, + New course, Print Course, Course details, Course photo, View course). Kept as they were: **route sheets** (the printed instructions), route text and route files, Route-o-matic, the `[ROUTE]` section, URLs (`/routes/...`), code and database names, the old route database importer's messages, and the example routes' own text. Service worker caches bumped (`run-sw.js` v2, `editor-sw.js` v2) so phones pick up the new wording. The tutorial screenshots still show "route" until they're retaken.

### Phase 4: running and rerunning

Decided with Bob (Dec 21): Run this course offers both starting points; others rerun an event only when its organizer allows it; a paper event is for printing and sharing; variations are grouped under their original in Explore.

1. **Paper events.** An event can run **on paper**: no teams, phones, stages of play or results, just its details, cover page, general instructions, print list, PDFs and share links (as a group drive or a Richta-timed TSD rally works today). A Free member's own events ("My own events") are always on paper, for the paper types (group drive, TSD rally timed with Richta, photo rally, Q&A rally, poker run). A Premium member or a club's organizer chooses **On the teams' phones** or **On paper** for a type that can run live. Built Dec 21: `events.paper`; **Run it on** on the New event page and **Runs on** in the event's details (until teams join, before the event is active); a paper event's photo sheet, question sheet or scorecards start ticked in the print list (not the keys); no Live settings, board, joining or drive mode; a paper TSD rally is timed with Richta. Clue trails and course markers can't run on paper. Free members get **+ New event** and My events.
2. **Run this course** (on a course's page, for anyone who can make events). Two starting points:
   - **As published:** the course with its own layer, as **Create an event** does today (its speeds, checkpoints, spots, questions).
   - **Just the roads:** choose the event's type (any type the member's plan allows); the event gets its own copy of the roads with an empty layer, ready for its speeds and checkpoints, spots or questions. The copy shares the course's revision, so **Use the new course** still works. Built Dec 21: **Run this course** on a course's page (`/routes/<id>/run`; it replaces Create an event there). As published shows only when the course has a layer of its own (`eventroute.has_layer`). Just the roads as the course's own type with no layer uses the course directly, as nothing differs; otherwise `eventroute.make_bare_copy` gives the event its copy: a TSD rally's odometer check and rally sections with the mileages and positions, or the drive-layout text, converted to the chosen type (`convert.py`, which now keeps instruction positions both ways). A newer course reaches a copy of another type too (its roads in the copy's type, with the event's speeds kept on their lines). The print list is the event's type's.
3. **Run this event again.** The event's organizers, as **Copy to a new event** does today, renamed. Others only when the organizer ticks **Let others run this event again** (in Who can see it, for an event shared with clubs or public), and only once it has closed. They get its layer, secrets (answer keys, positions) and settings on its course, in their own event, with the running details left empty: date, times, cover page, general instructions, logo, organizers. Teams and results stay with the old event. The new event shows **Based on Foothills Photo Rally, Oct 2025** (`events.based_on_event_id`). Built Dec 21: `events.allow_rerun` (the tick in Who can see it, cleared for a private event), `/events/<id>/rerun` for others (a page of its own: who it's for, title, date, cars, phones or paper; on Free it's on paper, and a live-only type is refused), and the organizers' **Copy to a new event** renamed **Run this event again**. Others' new event gets the earlier event's own copy of the course (`eventroute.make_copy`, its stops with positions and answers), its settings (less thrown-out checkpoints) and which print list items are ticked; not its cover page, general instructions, logo, organizers, visibility, teams or results. The lineage links to the earlier event for anyone who may open it.
4. **Derived courses.** **Copy Course** makes a derived course, credited **Based on Gold Country Loop by Bob**. Once public, it is grouped under its original in Explore (**+2 variations** on the original's card), and the original's page lists its variations. A variation whose original is private or deleted shows on its own. From an event's own copy, **Change the roads** makes a derived course for the organizer and moves the event onto it, keeping its layer. Built Dec 21: the derived course's Details say **Based on** (the original and its author); the original's page has a **Variations** section (those the viewer can see, with who made each); Explore hides a public variation when its public original is in the same results and gives the original's card **+N variations**, so a search for the variation itself, a variation of a private original, and My own courses still show it. **Change the roads** (`eventroute.derive`) turns the event's own copy into a private course of the organizer's, named after the event ("Foothills Photo Rally (Ann's Photo Day)"), with the event's layer, stops, regions and track; the event uses it directly and the copy is dropped.
5. **Tutorials and pictures** for all of the above (built Dec 21): the Events tutorial's **Run a course** section (with a picture of Run this course) and paper events note, **Run this event again** for organizers and others (with a picture), **Change the roads** and variations; Find a course and Your courses explain Based on and variations; the README lists phase 4. Every tutorial picture retaken (`tools/screenshots.py`, new `events_reuse`).

## Decided (Dec 18, 2026)

1. **An event uses a private route directly**, and gets its own copy only when it changes a route that's public or shared with a club (phase 1).
2. **"Course" on the site**, for the roads.
3. **Teams' results:** the team page is enough.
4. **Additional information:** both a course and an event can have it.
5. **Featured:** count the events run on a course (phase 3).
6. **The scratch editor** (`/editor`): retired in phase 2; the tutorials' buttons make the member a copy of the example instead.
7. **Library routes with a layer and no event** (Dec 19; a public TSD or photo rally nobody has run here yet): in phase 2 they keep their layer as the route's own, published with it, so they stay "almost complete events" Joe can run. Phase 3 or 4 turns them into public events on their courses.
8. **File headers** (Dec 19; Title:, Subtitle:, Date:, Start time:) go with the layer: they belong to one running.

## Open questions

1. **Event weight in Featured:** 5 per event (built). To revisit after real use.
2. **Paper events for a club's Free organizers:** a club account's seat holders already run the club's events, live or on paper, whatever their own plan; only a member's own events are limited to paper on Free. Right?
3. **Variations in Explore:** a public variation is hidden only when its public original is in the same results. With many variations, should the original's card list a few by name, or is "+N variations" enough?
4. **What Run this event again copies for others:** settings and which print list items are ticked, but not the cover page (it often has the organizer's phone number) or general instructions (the club's). Should the cover page's schedule come across without contacts, or stay empty?
5. **"Course" back to "route" on the site?** (raised Dec 31, 2026.) "Course" was chosen for clarity while designing the split: talking about splitting a route into a route and an event would have been confusing. With the split built, that reason is gone, and "route" has the stronger tie to driving ("course" has other everyday meanings). The places that kept "route" (route text, route sheets, route files, the `[ROUTE]` section) were probably a mistake either way: "course text" would have lost nothing. Open: go back to "route" everywhere the site says "course", or finish the move to "course" in those places. Either way it's one global change of the wording, the tutorials and their pictures, and the tutorial videos.

