# Route management: design

Status: design agreed Nov 29, 2026. Mocked up first on a design canvas (link below), then built.

## Goal

Today the app turns route text into sheets, and the route lives in a text or CSV file on someone's computer. Route management stores routes in a database so that:

- a route, once written, can be found and reused by other clubs or for future events;
- clubs can run events from those routes, with the right people able to edit them;
- older routes can be imported with proper credit to whoever wrote them.

The current page becomes the route editor. It keeps everything it does today, including saving and loading text and CSV files and the spreadsheet with formulas.

## Mockup

The clickable mockup is a design canvas: [Route Library and Accounts mockup](https://claude.ai/artifact/4VXmBXs5n1wd6hM2KMpXyb). It is private to its owner until shared. Its screens:

1. **Route library:** search and filters.
2. **Route page:** details, downloads, printing, version history.
3. **Route editor:** route details, route text, import and export, printing.
4. **My routes and events:** the signed-in home page.
5. **Event page:** event details, the route version it uses, and the event's print list. Since Dec 1, 2026 the page follows the event's stage (draft, open, active, closed); see [Event stages and access](live-events.md#event-stages-and-access).
6. **Club page:** members, roles, join requests, and general instruction versions.
7. **Sign in and create account.**
8. **Data model.**
9. **Site admin: users.**
10. **Site admin: clubs.**
11. **Site admin: routes:** every route on the site, with filters and bulk actions.
12. **Share a route or event:** emailing a link, making a link to copy, the list of links, and what the person sees.

Screenshots of the mockup:

- [1. Route library (search)](1.%20Route%20library%20%28search%29.png)
- [2. Route page (viewer)](2.%20Route%20page%20%28viewer%29.png)
- [3. Route editor](3.%20Route%20editor.png)
- [4. My routes, events and clubs](4.%20My%20routes%2C%20events%20and%20clubs.png)
- [5. Event page](5.%20Event%20page.png) (as built: a TSD event that is open; made by `tsd_rally/tools/screenshots.py`)
- [6. Club members, roles and general instructions](6.%20Club%20members%2C%20roles%20and%20general%20instructions.png)
- [7. Sign in create account](7.%20Sign%20in%20create%20account.png)
- [8. Proposed data model](8.%20Proposed%20data%20model.png)
- [9. Site admin users](9.%20Site%20admin%20users.png)
- [10. Site admin clubs](10.%20Site%20admin%20clubs.png)
- [11. Site admin routes](11.%20Site%20admin%20routes.png)
- [12. Share a route or event](12.%20Share%20a%20route%20or%20event.png)
- [12b. My routes and events today, 48 events and 120 routes](12b.%20My%20routes%20and%20events%20today%2C%2048%20events%20and%20120%20routes.png)
- [13. Long lists, A: scroll boxes with search](13.%20Long%20lists%2C%20A%3A%20scroll%20boxes%20with%20search.png)
- [14. Long lists, B: tabs with search and pages](14.%20Long%20lists%2C%20B%3A%20tabs%20with%20search%20and%20pages.png)
- [15. Long lists, C: upcoming first, the rest folded](15.%20Long%20lists%2C%20C%3A%20upcoming%20first%2C%20the%20rest%20folded.png)
- [16. Long lists on a phone](16.%20Long%20lists%20on%20a%20phone.png)

Tutorials for each kind of visitor (design for 1.1.1, Dec 5, 2026, `sources/tutorial_mockups.py`):

- [17. Tutorials, signed out](17.%20Tutorials%2C%20signed%20out.png)
- [18. Tutorials, signed in](18.%20Tutorials%2C%20signed%20in.png)
- [19. Tutorials, club organizer](19.%20Tutorials%2C%20club%20organizer.png)
- [20. Route page, signed out, Open in the editor](20.%20Route%20page%2C%20signed%20out%2C%20Open%20in%20the%20editor.png)
- [21. Tutorial, Find a route and make it yours](21.%20Tutorial%2C%20Find%20a%20route%20and%20make%20it%20yours.png)
- [Shared top navigation](Shared%20top%20navigation.png)
- [Shared print panel (editor and route page)](Shared%20print%20panel%20%28editor%20and%20route%20page%29.png)

## Routes and events are separate

- **Route:** the reusable part, made of its text, its versions, and details about it (name, author, area, difficulty).
- **Event:** one running of one route version on a date. An event has its own title, subtitle, date, start time, logo, organizers, and print list.

The title, subtitle, date, and logo fields on today's page belong to an event. In the editor, Title becomes the route's **name**, which can differ from any event's title. A route's dates (created, updated, last measured) are separate from an event's date.

## Who can do what

| | Not signed in | Any account | Club member | Club organizer | Club admin |
| --- | --- | --- | --- | --- | --- |
| Search and view public routes, with every download | Yes | Yes | Yes | Yes | Yes |
| Create routes, copy routes they can see | No | Yes | Yes | Yes | Yes |
| See the club's club-only routes | No | No | Yes | Yes | Yes |
| Edit routes the club owns | No | No | No | Yes | Yes |
| Create the club's events | No | No | No | Yes | Yes |
| Upload the club's general instructions | No | No | No | Yes | Yes |
| Add people to the club, make members organizers | No | No | No | No | Yes |
| Make club admins, create clubs | No | No | No | No | No (site admins only) |

Outside the club roles:

- **Route permissions:** every route has an **owner** (who added it) and can have **editors**, so one person can be given one route without a club role. Anyone can ask the owner for edit access.
- **Event permissions:** every event has **organizers**, who edit it, and **helpers**, who view and print it. Club admins can see and edit all of the club's events.
- **Events are never public.** They are only shown to their organizers and helpers and to the club's admins.

### Site administration

Above the clubs are **site admins**, who run the whole site from the **Site admin** pages (screens 9 and 10 on the mockup).

| Who | Can do |
| --- | --- |
| Master account | Make or remove site admins, plus everything a site admin can do |
| Site admin | Create clubs; make club admins and organizers; add, disable or delete any account |
| Club admin | Add people to their club as members or organizers, make members organizers, approve join requests |

- **The master account** is named by the `RALLY_ADMIN_EMAIL` setting. When the app starts, it makes sure that account exists and is a site admin. A new account gets the password in `RALLY_ADMIN_PASSWORD`, already confirmed. An existing account keeps its own password. `RALLY_ADMIN_PASSWORD` should be removed after the first start, because nothing uses it again.
- **Protections:** the master can't be demoted, disabled or deleted. Only the master can disable or delete another site admin.
- **Adding people:** site admins and club admins can add someone by email. A new account gets an email with a link to choose its password, which also confirms the address. Someone added by a club admin is a club member straight away.
- **Joining:** someone who signs up and asks to join a club still waits for a club admin to approve them.
- **Disabling and deleting:** a disabled account can't sign in, and its routes and events stay. Deleting an account moves its routes to the acting admin or the club's admin. For spam or bots, deleting removes everything the account made, except routes an event uses.
- **Creating clubs:** only site admins create clubs. A "Request a new club" button for users is a future feature.

### Visibility of a route

| Setting | Who can see it |
| --- | --- |
| Private | The owner and the route's editors |
| My club | Also the members of the owning club |
| Public after the event | Private until the given date, then public. The date defaults to the day after the last event that uses the route, so entrants can't study it beforehand. |
| Public | Anyone, signed in or not |

Anyone who can see a route can download every format, the rally master sheet included. The route text itself contains the checkpoints, so hiding only the rally master sheet would not keep anything secret. To keep a route from entrants, use Private or Public after the event.

## Route details

- **Name and description.**
- **Author and attribution notes.** The author is who wrote the route. It defaults to the person adding it and can be changed for an imported route. Attribution notes hold anything else, such as "first run as the 1998 Autumn Classic". The **owner** is whoever added the route, so a route can credit its original author and still be managed by someone else.
- **Difficulty and tags.**
- **Last measured date.** Created and updated dates are kept automatically.
- **Where it runs (all optional):** start address, finish address, towns, counties, and an area description such as "Sierra foothills, south of Hwy 50".
- **Visibility, owning club, and editors.**

Search matches the name, description, author, club, towns, counties, area description, tags, and the route text itself, so a road name finds a route. Filters cover route type, distance, driving time, and difficulty. Signed-in users can also filter by who can see a route. A "starts within N miles of a town" filter needs the start address turned into map coordinates, which needs a geocoding service, so it is left for later.

## Versions

- **What a version stores:** each save keeps the route text exactly as **Save as text file** writes it today. Distance, perfect time, and instruction, checkpoint, and transit zone counts are worked out from that text on save, so search results always match the sheets.
- **Saving:** **Save** updates the current version, unless an event uses that version. In that case Save makes a new version, so an event's sheets never change under it. **Save as new version** always makes one, with an optional note.
- **Events:** an event keeps the version it was set up with. When a newer version exists, the event page offers to switch.

## The route editor

- **Route text:** today's text box, help, and tutorial, unchanged.
- **Import:** a text file, a CSV file, or another route from the library. These replace the text in the editor, and nothing is saved until Save is pressed.
- **Export:** a text file, a CSV file, or the spreadsheet with formulas. These are the same files as today's Save buttons, so they still load into older copies of the app.
- **Route type:** TSD rally or group drive is chosen for a new route. It can be changed later with the bulk actions (see below), which save the changed route as a new version.
- **Anonymous use:** making sheets without an account still works.

## Changing many routes at once

Bulk actions are for tidying up many routes at once, such as the routes brought in from the old database. Tick routes in a table, pick an action, and press **Apply**. A box in the heading row ticks every route shown.

They appear in two places:

- **My routes** on the signed-in home page (screen 4), for the routes you own or can edit.
- **Site admin: routes** (screen 11), which lists every route on the site. It filters by name or author, owner, club, type, visibility, and "imported only", so a set of routes can be narrowed down and then all ticked.

| Action | What it does | Who |
| --- | --- | --- |
| Set the owning club | Gives the routes to a club you belong to, or to no club. A route shared with "My club" becomes Private when its club is removed. | Anyone who can manage the route |
| Set who can see them | Private, My club, Public after the event (with a date), or Public | Anyone who can manage the route |
| Change the route type | TSD rally or group drive. Each route is saved as a new version, so the previous text stays in its history. Routes with lines the new type can't read are counted, so they can be checked in the editor. | Anyone who can manage the route |
| Delete | Deletes the routes after a confirmation | Anyone who can manage the route |
| Give them to another owner | Moves the routes to the account with the given email address | Site admins only |

Each route is checked as if it were changed on its own page. A route that can't be changed is skipped, and the message after Apply lists each skipped route with the reason:

- You can't change who owns or sees it.
- An event uses it, so it isn't deleted or given a new type, because an event's sheets must not change under it.
- It has no owning club, so it can't be shared with "My club".
- It is already the chosen type.

Making routes public needs a confirmed email address, the same as for a single route.

Both tables, and **My events**, sort by clicking a column heading. Each person's choice of sort is remembered.

## Sharing a route or event

**Share** emails a link to someone, usually someone without an account. The link opens the route or event read-only, even when it is private (screen 12). Share appears in the My routes and My events tables, on the route page, and on the event page.

**The Share menu for routes.** In My routes and on the route page, Share opens a menu:

- **Copy link** copies the link straight away.
- **Share to…** opens the device's own share sheet (Messages, AirDrop, mail and other apps). It only shows where the browser supports it, which includes phones and tablets.
- **Email a link or manage links…** goes to the share page.

A public route's own address is used. A private route gets a share link, fetched when the menu opens, so Copy and Share work right from the click. Each person reuses their own copied link for a route until it's turned off, so opening the menu again doesn't pile up links. Events keep a plain Share link to the share page, because an event link needs a choice of what it opens.

**Who can share:**

- **A route:** whoever manages it (the owner, the owning club's organizers, site admins). Once a route is public, its editors can share it too.
- **An event:** its organizers and the club's admins. Helpers can't share.

**What a link opens:**

- **A route:** the normal route page, with every download (text, CSV, spreadsheet, every sheet). This follows the rule that hiding only some downloads keeps nothing secret. The route doesn't appear in the person's library searches.
- **An event:** a read-only page with the event's title, date, start time, club, logo and route name, and the documents ticked in its print list. They can open each document as a PDF or a printable page, or get them all as one PDF (one copy each). Each link has a scope, because an event's print list can include the rally master sheet:

| Scope | Documents |
| --- | --- |
| Cover page and general instructions | Cover page, general instructions |
| What entrants need (default) | Also the participant sheets and additional information |
| Everything | Everything in the print list, including the rally master and measure sheets |

**Links:**

- **One link per email:** each address gets its own link, so one person's link can be turned off without the others. **Make a link to copy** makes a link with no email, for a club newsletter or a text message.
- **The list of links:** the share page lists every link for the route or event. It shows who it was sent to, its scope, who made it, and how often and when it was last opened. Each link has **Copy** and **Turn off**. A link that is turned off shows a "This link has been turned off" page.
- **How a link works:** opening a link remembers it for that browser session. The route page, the shared event page and their downloads then work without signing in, until the link is turned off.
- **When the route or event is deleted:** its links are deleted too.
- **Links don't expire:** they last until they're turned off.

**The email:**

- **Sender and reply:** it comes from the site's address, with the subject "Car Rallys: <name>". The body gives the sharer's name and email address so the person can reply. A `Reply-To` header pointing at the sharer is off by default, because GoDaddy's relay rejected the first version as spam. A Reply-To on another domain, together with a "shared … with you" subject, looks like phishing to spam filters. `RALLY_MAIL_SHARE_REPLY_TO=1` turns it back on.
- **Contents:** it includes the sharer's optional message and says what the link opens.
- **Limits:** to keep the site from being used for spam, sending needs a confirmed email address, and allows 10 addresses at a time and 50 a day per person. Making a link to copy has no limit.

## Printing in three places

All three use the existing sheet layout (`sheet.py`) and PDF code (`pdf_output.py`).

| Where | What it prints | Header |
| --- | --- | --- |
| Route editor | The text in the editor, saved or not. Mainly for developing a route. | The route name and "Draft", optionally |
| Route page | A saved version, for someone reusing the route | A title, subtitle, date, and logo the reader types in. Nothing is saved. |
| Event page | The event's print list, one document at a time or all together as one PDF | The event's own title, subtitle, date, logo, and start time |

## Event documents

The event page prints these, in this order, each with a number of copies:

1. **Cover page:** written on the event page (welcome, schedule, contacts) or attached as a PDF. Its title, subtitle, date, and logo come from the event.
2. **General instructions:** definitions and general information. A club keeps up to **5** uploaded PDF versions and marks one as the default for new events. An organizer picks one per event, or uploads a PDF for that event only. An event keeps its version even if the club later replaces or removes it.
3. **Participant route sheets.**
4. **Rally master sheet.**
5. **Measure sheet.**

Checkpoint and out time documents are left out, because Richta handles TSD checkpoint management.

**Supplemental general instructions** (additions for one event) go on the cover page for now.

## Long lists on My routes & events (1.1.0, in design)

Designed Dec 4, 2026. Mock-ups 12b to 16 (`docs/design/sources/dashboard_mockups.py`) are the real page with a demo of 3 clubs, 48 events and 120 routes, reshaped for each option.

**The problem.** My routes & events lists every event and every route in full, events first (12b). With 48 events and 120 routes the page is over 8,000 pixels tall, and a route near the end of the list takes a lot of scrolling to reach.

**Options.**

- **A. Scroll boxes with search (13).** Past a threshold (more than 6 events, more than 12 routes), each list scrolls inside its own box, with its column headings staying in view. Above each list are a search box and filters: Upcoming / Past / All and the club for events; the type and visibility for routes. The heading shows the count ("My routes 120"), and **Show all on the page** turns the box off. The rest of the page (clubs, Waiting for you) stays where it is, close to the top.
- **B. Tabs (14).** Events, Routes, Clubs and Waiting for you as tabs, one at a time, each with its search and filters and pages of 25. The shortest page, but the dashboard no longer shows everything at a glance, and something waiting for you can sit unseen on another tab.
- **C. Upcoming first, the rest folded (15).** Events still to run (draft, open, active) are always listed; closed events fold into one line ("42 past events") with their own search. Routes show the 12 changed most recently, with a search over all of them and **Show all 120**. No boxes inside the page, but a route that's neither recent nor searched for is behind a click.
- **On a phone (16).** A box that scrolls inside a page that scrolls is awkward with a thumb: the page and the list fight over the swipe. On a phone, the lists show a few rows (6 events, 8 routes) as cards, with **Show more**, and the same search and filters.

**Decided Dec 5, 2026: A on a computer, with the phone behavior from 16.**

- **Search** filters the rows already on the page as you type (the name, the club, the route), so it needs no server change and is instant up to several hundred rows. It matches any part of a word and ignores case.
- **Filters** combine with the search. Events: Upcoming (draft, open and active; the default), Past (closed and cancelled) or All, and a club when you're in more than one. Routes: the type, the visibility, and your role when it isn't always Owner. Each filter shows its count.
- **Remembered:** the filters, like the sort order, are saved to your account; the search isn't.
- **Thresholds:** a box starts past 6 events and 12 routes; below that, the lists are as today.
- **Bulk actions** on routes work on the ticked rows, whether or not they're filtered out of view; the bar says so when some are hidden ("3 selected, 1 hidden by the search").
- **Later**, if lists reach thousands of rows, the search and paging can move to the server without changing how the page looks.

**As built (Dec 4, 2026).** `static/lists.js` and the `lt-` styles in `site.css`; the filters are saved by `POST /dashboard/lists` (`events.save_list_filters`) into the user's prefs as `filter_events` and `filter_routes`, beside the sort order.

- The search box and filters appear once a list is longer than its box (6 events, 12 routes). Search matches every word typed, in any order, in the name, the club and the route (or the type).
- Events start on **Upcoming**; the chips count what the search and the club leave. The club list appears when your events are in more than one club; the route filters appear only when your routes differ in that way (more than one type, visibility or role).
- **Show all on the page** (and **Scroll the list in a box** to undo it) is remembered too.
- On a phone (640 px or narrower) a list shows 6 events or 8 routes, with **Show 8 more**; the table itself is as before.
- **Select all** ticks only the routes shown, and the bulk bar says when ticked routes are hidden by the search or filters ("2 selected, 1 hidden by the search or filters"); they're still acted on.
- When nothing matches: "No routes match", with **Show all routes**.

**Open questions.**

- [x] Which option: **A** (decided Dec 5, 2026).
- [x] Events default to **Upcoming**, so closed events are out of the way until asked for (decided Dec 4, 2026).

## Tutorials for each kind of visitor (1.1.1, in design)

Designed Dec 5, 2026. Mock-ups 17 to 21 (`docs/design/sources/tutorial_mockups.py`) are the real pages, reshaped.

**The problem.** The tutorial hub shows every guide to everyone. Most of them (events, and the five kinds of live event) are for club organizers. Someone who isn't in a club, or isn't signed in, can't run an event, and nothing shows them what they can do: find a public route, change it to suit their own event, and print its sheets.

**Three kinds of visitor** (decided Dec 5: by sign-in and role):

| Visitor | Who | Tutorials on the hub |
| --- | --- | --- |
| **Signed out** | Anyone | Find a route and make it yours (new); TSD rally; Group drive |
| **Signed in** | An account that isn't an organizer or admin in any club | The above, and Your routes: save, change and share (new) |
| **Club organizer** | An organizer or admin in a club, or a site admin | Everything, in two groups: **Routes** and **Events** |

- Every visitor gets a **Show all tutorials** link: the event guides aren't secret, only out of the way. A guide opened by its address always works.
- The guides menu at the top of each tutorial lists the same guides as the hub.
- A note under the hub says what comes next: signed out, "Sign up free to save your routes online and come back to them"; signed in, "Running an event (a rally day with teams, live scoring) is for club organizers: ask your club's admin."

**New: Find a route and make it yours (signed out).** Using one of the library's public routes as the start of your own, with no account:

1. **Search the route library:** words, the type, a town or county, near a place, difficulty.
2. **Open a route:** its details (author, distance, where it starts), and its sheets.
3. **Print its sheets as they are:** participant, rally master and measure sheets, on the page or as a PDF, with your own title, date and logo.
4. **Open it in the editor** (new button on a public route's page, and on a route opened from a share link, for anyone; mock-up 20): a copy of the route's text goes into the editor at `/editor`, with its title. Nothing to download first. (Downloading the text file and loading it with **Import** works too.) The editor there never saves to the library: changes are kept by exporting a file, so the original route can't be overwritten. A signed-in visitor who wants it in the library uses **Copy to my routes**, which makes a new route.
5. **Change it:** add, move or delete lines; mileages, times and RI references recalculate.
6. **Print your version and keep it:** the sheets and PDF, and **Export** to a text file (or CSV, or the spreadsheet with formulas) to load again later with **Import**.
7. **Next time:** sign up, and your routes are kept online with their versions (the next tutorial).

**New: Your routes: save, change and share (signed in).**

1. **Make it yours:** **Copy to my routes** on a public route, **+ New route**, or **Import** a text file you kept.
2. **The route editor:** each **Save** makes a version; earlier versions can be viewed and restored.
3. **Route details:** name, description, author and credit, where it starts, difficulty, and who can see it (private, your club, public after the event, public).
4. **Print-ready sheets** from the route's page.
5. **Export** text, CSV or the spreadsheet; **Share** a link, even to a private route.
6. **My routes & events:** search and filter a long list; change many routes at once.

**The TSD rally and group drive tutorials** stay as they are: they teach the route text itself, and need no account. Their hub pictures (and the Events one) still show the old Route Sheets header, so they're retaken with the rest of this work.

**Decided (Dec 5).** **Find a route and make it yours** comes first on a signed-out visitor's hub. **Open in the editor** is offered on public routes and on routes opened from a share link; either way it opens a copy, and the original route can't be overwritten.

**As built (Dec 5, 2026).**

- **Who's looking** (`app.py` `tutorial_audience`): signed out; signed in; or a club organizer or admin, or a site admin. The hub (`templates/tutorial/index.html`) and the guides menu show the guides for each, `?all=1` shows all of them to anyone, and every guide opens by its address. Organizers see two groups, Routes and Events.
- **New guides:** `/tutorial/find` (seven steps, with pictures from the library, a route's page, its print-ready sheets, a copy in the editor and Export) and `/tutorial/routes` (Copy to my routes, Save and Save as new version, version history and Restore, route details and visibility, printing, Export and Share, My routes). The events tutorial's card now mentions the event area.
- **Open in the editor** (`/routes/<id>/open`, `library.open_in_editor`): on a route's page for anyone who can see it but not edit it (public, from a share link, or the club's), except when the page is reached from an event. A copy of the current version's text goes into `/editor` with the route's name, and a note says the library route stays as it is. Signed in, the note points to **Save to the library**, which makes a new route of their own.
- **Pictures:** `tools/screenshots.py --only routes` takes the two guides' pictures and the hub cards for Find a route, Your routes, TSD rally, Group drive and Events (the last three now show the Car Rallys header).

## Data model

```mermaid
erDiagram
    users ||--o{ club_members : "belongs to"
    clubs ||--o{ club_members : has
    users ||--o{ routes : owns
    clubs |o--o{ routes : owns
    routes ||--o{ route_versions : has
    routes ||--o{ route_editors : "edited by"
    users ||--o{ route_editors : edits
    routes o|--o{ routes : "copied from"
    clubs ||--o{ events : runs
    route_versions ||--o{ events : "used by"
    events ||--o{ event_organizers : has
    users ||--o{ event_organizers : organizes
    events ||--o{ event_documents : prints
    clubs |o--o{ documents : keeps
    documents |o--o{ event_documents : "used in"
    users ||--o{ access_requests : makes
    users ||--o{ share_links : makes

    users {
        int id PK
        text email UK
        text name
        text password_hash
        datetime email_verified_at
        bool is_site_admin
        datetime disabled_at
        datetime last_login_at
    }
    clubs {
        int id PK
        text name
        text slug UK
        text region
        blob logo
    }
    club_members {
        int club_id FK
        int user_id FK
        text role "admin, organizer, member"
        text status "pending, active"
    }
    routes {
        int id PK
        text kind "tsd, drive (later: gimmick kinds)"
        text name
        text description
        text author_name
        text attribution_note
        int owner_user_id FK
        int owner_club_id FK
        text visibility "private, club, public_after, public"
        date public_after
        text start_address
        text end_address
        text area_towns
        text area_counties
        text area_note
        text difficulty
        text tags
        date measured_on
        int current_version_id FK
        int copied_from_id FK
    }
    route_versions {
        int id PK
        int route_id FK
        int number
        text text "as Save as text file writes it"
        real distance_mi
        int perfect_time_s
        int n_instructions
        int n_checkpoints
        int n_transit
        text note
    }
    route_editors {
        int route_id FK
        int user_id FK
    }
    events {
        int id PK
        int club_id FK
        int route_version_id FK
        text title
        text subtitle
        date event_date
        text start_time
        int car_count
        text time_resolution
        blob logo
        text status "draft, open, active, closed, cancelled"
    }
    event_organizers {
        int event_id FK
        int user_id FK
        text role "organizer, helper"
    }
    documents {
        int id PK
        int club_id FK
        text kind "general_instructions, cover"
        text name
        blob file "PDF"
        bool is_default
        bool archived
    }
    event_documents {
        int event_id FK
        text kind "cover, general_instructions, participant, master, measure"
        int document_id FK
        text cover_text
        text supplemental_text
        bool include
        int copies
        int position
    }
    access_requests {
        int id PK
        int user_id FK
        text target "route, club"
        int target_id
        text status
    }
    share_links {
        int id PK
        text token UK
        text kind "route, event"
        int target_id
        text scope "info, entrant, all"
        text email "NULL for a copied link"
        int created_by FK
        datetime revoked_at
        datetime last_opened_at
        int open_count
    }
```

**Extensible route types.** `kind` is `tsd` or `drive` today. A gimmick rally would become a new kind with its own parser, alongside `tsd.py` and `drive.py`.

## Open questions

- [ ] **Supplemental general instructions:** decide whether they stay on the cover page or become a document of their own.
- [ ] **Cover page:** decide whether an attached PDF and a cover page written in the app can be combined.

## Future features

- [ ] **Request a new club:** users ask for a club, and a site admin creates it.
- [ ] **Entrant and car number list:** a sign-in sheet with driver, navigator, and car number.
- [ ] **Gimmick rallies:** new route types.
- [ ] **"Starts within N miles of":** needs a geocoding service for the start address.
