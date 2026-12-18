# Courses and events: design

Status: design agreed Dec 18, 2026 (in conversation with Bob). Branch `course-event-split`. Phase 1 is ready to build. The questions still open are at the end.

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
- **Secrets:** answer keys, spot and checkpoint positions, the rally master sheet, additional information such as answers.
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

- **Results are never public.**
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

### Phase 1: each event gets its own copy

The small first step. It fixes Joe's reprint and lets events differ without touching anyone else's route, and fits the final model (the copy becomes the event's layer in phase 2).

- **New event:** creating an event copies the route's current version, with its stops and positions, into a route owned by the event (`routes.event_id`; `copied_from_id` points at the source). The event uses the copy's version. Editing the route from the event edits the copy: the editor, stop editors, checkpoints and measuring all work as now.
- **Hidden from the library:** event copies never show in Explore, My routes, Featured or counts. Their visibility is the event's: its organizers (and the holding club's admins) see and edit them.
- **Source changes:** when the source route gets a newer version, the event page offers it, as today's "newer version" note does, with what changed. Taking it replaces the copy's text with the newer version's, keeping the event's own stop positions where the stop keys match.
- **Change route:** switching an event to another route makes a new copy and drops the old one.
- **Existing events:** each gets its own copy of the version it uses, with that version's stops and positions. Drafts on the source (`stop_drafts`, `tsd_cp_drafts`) stay with the source.
- **Rule from Dec 14 kept:** an organizer still needs to be able to edit the source to make an event on it, until phase 4 lets anyone run a public course.
- **Kept until phase 3:** the held-back rule, since the source route still holds the same stops.

### Phase 2: split course from event

- Tables for courses, revisions and lines (with hidden ids); the event's layer as rows keyed by line id; stops keyed by event.
- The course editor (roads only) and an event editor per type (the TSD layer on the course's lines; the stop editors as now, but on the event).
- A course revision carries through: a new mileage at a roundabout changes every event's times and sheets.
- Combined text import and export, so existing files and the anonymous editor keep working.
- The data move described above.

### Phase 3: library of courses, event visibility

- Explore lists courses, each with its events; club pages list their events.
- Event visibility (private, shared with clubs, public), announcements before an event runs, who sees results and secrets.
- Locked public courses and real-world revisions with a reason.
- Remove the held-back rule, "My club" and "Public after the event" route visibility, and the hide-during-event code.

### Phase 4: running and rerunning

- **Run this course** and **Run this event again** for any signed-in member.
- Paper events for Free members (no live phones).
- Derived courses and variations in the library.

## Open questions

1. **Phase 1, the organizer's own route.** When the organizer owns the route they're making an event on (a route built for this event), should the event still take a copy, so later edits happen on the event's copy and the source stays as it was, with a "Save these changes back to the route" for its editors? Or should the event use the source directly until it's published?
2. **Names on the site.** "Course" and "Event" everywhere (Explore lists courses; My Dashboard has My courses and My events)? Or keep "route" for the course?
3. **Teams' results.** Teams don't have accounts; their results come through their team page (join code). Enough, or should a team member with an account see them on My Dashboard?
4. **Additional information** (answers and the like): always the event's, or can a course carry general notes too?
5. **Featured and activity counts:** count a course's views, prints and copies plus the events run on it?
6. **The anonymous editor** (`/editor`): keeps one combined text (course and layer together), saved as a course plus a draft event when someone signs in?
