# Mileages from the map

Dec 21, 2026 · branch `prototype/map-mileages` · prototype in `prototype/route-mileages/`

## Why

Measuring a course means driving it. Two kinds of course would be better off with figures from a map
first:

1. **Courses with no mileages**, such as many of the routes imported from the old route database.
2. **New courses being designed**: the designer wants first mileages and a map view before anyone
   drives it.

Bob's prototype reads written instructions ("Left on Silva Valley Pkwy. to Green Valley Rd.", "RIGHT at
STOP", "at the T") and follows them on an OpenStreetMap road map, giving each line a mileage and a
position.

**A tool the course's editor chooses to run on one course** (decided with Bob, Dec 21), not a batch run
over the library.

## What the prototype does

- **`planner.py`** (the one to build on): parses each instruction into acts (turn, cross, enter a lot,
  exit a lot, with side, road names, and STOP, SIGNAL, T or Y), then follows them on the road map. Where an
  instruction fits several junctions it keeps the likeliest readings side by side (a beam search) and
  lets later instructions decide. It handles loose wording, road names that differ from the map's (with
  a note), divided roads with no mapped gap, ramps, pit stops and turning back after one, and picks up
  again after a stretch it couldn't follow, starting a new section of mileage. Each placed line can carry
  notes ("placed by guess: no STOP is mapped on this stretch").
- **`roadmap.py`**: builds the road map from an OpenStreetMap extract (`.osm.pbf`) for a bounding box, with
  stop signs, signals and named places. Needs `osmium`, only to build.
- **`route_mileage.py`**: the first version (osmnx and networkx, downloading roads as it runs). Not for the
  app; `planner.py` borrows a few text helpers from it.
- **`measure_db.py`**: the batch run over the old database, with review pages. Not wanted in the app, but
  its review page is the model for the tool's preview.

### How well it does (Bob's run over the 70 old routes, Dec 2026)

- **Grades:** 10 A (every turn followed), 23 B (a few to check), 37 C (needs work).
- **Turns followed:** 1257 of 1568 (80%).
- **Recorded mileages:** where a route had them, 449 of 592 legs (76%) agree within 0.15 mi or 4%.
- **The start position matters most.** With a known start: 10 A, 19 B, 7 C. Without: 0 A, 4 B, 30 C.

### Measured here (Dec 21, with Bob's `foothills.map`)

- **The map:** 111 MB on disk, 1,378,024 road points, from 122.0°W to 119.6°W and 38.0°N to 40.0°N
  (the Sacramento valley and the foothills to Tahoe).
- **Memory:** about 1.15 GB once loaded, and 5 s to load and index the names. Too much for GoDaddy's shared
  hosting, and too slow to do on each request (Passenger starts and stops app processes).
- **Speed once loaded:** 3.7 s for the 11-line sample route, 0.4 s for the 6-line Latrobe route.
- **The samples:** the Latrobe route is followed throughout. The sample route is followed to the Gold
  Harvest Market (17.49 mi, matching the earlier `route_mileage.py` output to 0.02 mi), then loses the
  Miller Hill School stop and picks up again at Durock Rd., so its later mileages are short. That's the kind
  of line the tool must flag for the editor rather than fill in.

## The tool

### Where

- **In the course editor**, for anyone who can edit the course: **Mileages from the map** beside the
  text (and on the Table editor for TSD rallies). It works on the text in the editor, saved or not, so the
  same tool serves an existing course and a new one being designed.
- **Not on an event's own copy**: its roads come from its course (phase 2). The organizer runs it on the
  course, or uses Change the roads.

### Steps

1. **Start.** The planner needs to know where the course starts. It uses the first line's position if
   there is one, else asks: tap the start on a map (centred on the course's region or start address).
2. **Run.** The server follows the instructions (a few seconds) and returns, for each line, a mileage, a
   position and any notes.
3. **Preview** (modelled on `measure_db.py`'s review page): the map with the path driven and a numbered pin
   per line (red where there's a note), and a table of lines with the current mileage, the map's mileage,
   the position and the notes. The grade sits at the top ("Every turn followed", "A few lines to check",
   "Needs work").
4. **Choose what to take:** fill in only the lines with no mileage (the default when some lines have one),
   or replace them all; positions too, or not. Lines the map couldn't follow stay as they were.
5. **Back in the editor** with the new figures in the text, not yet saved, so the editor reviews and saves
   as usual. Saving makes a new version with the note "Mileages from the map (OpenStreetMap)". A public
   course still needs its note for a change to the roads (phase 3).

**Lines with several turns** keep one mileage (their first turn's) and get a note in the preview; the
tool doesn't split them.

**Who:** Premium members, and club account seat holders (decided). The button shows for others with the
Premium note.

### Estimated, not measured

Map mileages follow road centrelines and won't match a car's odometer. A TSD rally's times depend on
them. So:

- The version's note says where they came from, and the course's **Last measured** stays blank.
- The course page and editor say "Mileages from the map: drive and measure before an event", until the
  course is measured (Measure mode or Positions page saves) or the mileages are typed over.
- A TSD event on such a course gets the same reminder in its Course section.

## How it runs on the server

The planner needs the whole road graph in memory today. That doesn't fit, so the map is stored for
reading **a piece at a time**:

- **Map file:** a SQLite file (`instance/maps/norcal.sqlite`), built from the `.osm.pbf` extract on a
  computer with `osmium` (the tool `roadmap.py` becomes), and uploaded to the server. Tables for road
  points by grid cell, the road segments between them with their names and one-way rules, stop signs and
  signals, named places, and road names to the cells they pass through.
- **The planner reads cells as it drives into them** and keeps them for the one course, so a 100-mile
  course loads a few MB, not 1.15 GB. Its own code changes little: `pos`, `adj`, `tags` and the name index
  become lookups that load a cell when first asked.
- **Coverage:** the map's area. A course that starts outside it is told so. More areas later are more map
  files, or one bigger file, since only the cells used are read.
- **Updates:** rebuild the file from a fresh extract now and then (roads change), and upload it.
- **Dependencies:** none new on the server; the planner is plain Python. `osmium` is only for building.
- **Credit:** OpenStreetMap's licence asks for attribution: "Road data © OpenStreetMap contributors" on the
  preview, and in the version note.

## Phases

1. **Planner into the app** (`tsd_rally/mapmiles/`): the planner and its parsing, without the osmnx
   version; the map file format and builder; lazy loading; tests on a small built map. Check it gives the
   same results as the prototype on Bob's map for the samples and a few old routes.

   **Built Dec 21** (branch `map-mileages`):
   - `mapmiles/words.py` (reading instructions, from `route_mileage.py` without osmnx), `planner.py`
     (the prototype's, reading the map through lookups), `store.py` (the map file, `StoredMap` read a 0.02°
     cell at a time, `MemoryMap` for tests and building), `build.py` (`flask --app app road-map build` from
     an `.osm.pbf` with osmium, or `convert` from a prototype `.map`), and `measure(lines, start)`, which
     gives each line of the course its first turn's mileage and position, the notes, the grade, and
     `TooSlow` past 25 s. Setting `RALLY_ROAD_MAP` (default `instance/maps/norcal.sqlite`).
   - **Same results:** on the two samples and 14 old routes (A to C), all 575 lines get exactly the
     prototype's mileage, and the grades match Bob's results page.
   - **The file:** Bob's `foothills.map` converts in 22 s to a 262 MB `norcal.sqlite`.
   - **Memory:** 72 MB once the shared parts are read (road names, tags, places); a course adds 150 to
     260 MB while it runs (route 70, 58 turns, reads 855 cells and peaks at 337 MB), against 1.2 GB for the
     prototype. Python keeps what a run used, so a process stays near its largest course; Passenger
     restarts processes, and later runs reuse that memory rather than adding to it.
   - **Time:** 0.6 to 10 s a course (the prototype: 0.5 to 7.6 s with the map already in memory).
   - Tests: `tests/test_mapmiles.py` (the prototype's reading and grid tests, the file, building).
2. **The tool**: the editor button, choosing the start, the preview page with its map and table, choosing
   what to take, filling the editor.

   **Built Dec 21** (`mapmiles/views.py`, `templates/map_mileages.html`, `static/map-mileages.js`):
   - **The button** sits above the editor's text box for Premium members and seat holders (others see it
     greyed out with the Premium note), on new courses and saved ones, when a road map is installed; not on
     an event's own copy. It sends the editor's whole form, saved or not, and every field rides along
     (hidden) through the tool's pages, so nothing typed is lost.
   - **The start:** the first line's position if it has one, else a click on the map (with a place search,
     as on the Positions page); the pin can be dragged and the course followed again. A start outside the
     map's area is refused with a message, as is a course that takes over 25 s.
   - **The preview:** the grade ("Every turn followed", "A few lines to check", "Needs work"), turns
     followed, the roads driven and a pin per line on the map (orange where there's a note), and a table
     of lines with the course's mileage beside the map's, the notes, and a **tick box per line**. Lines
     with a note start unticked (not the note for several turns in one line), so a doubtful figure is only
     used if the editor ticks it. Choices: only lines with no mileage (the default when any line has one)
     or every line; positions too (a TSD checkpoint keeps its radius and direction).
   - **Mileages start again** where the course's do: a TSD rally's out point after its odometer check,
     a later group drive [ROUTE] section, or a 0.00 typed after the start; and where the map picked up
     again after a stretch it couldn't follow.
   - **Back in the editor:** the text with the chosen figures, "Unsaved changes", a notice of how many
     mileages and positions came in, and the version note "Mileages from the map (road data: OpenStreetMap)"
     filled in. Saving works as always (a public course's lock takes that note).
   - The TSD Table editor has no button yet: run the tool from the text editor.

   **Gaps, built Dec 21 before merging:**
   - **The TSD Table editor** has the button (`/routes/<id>/table/map-mileages`): its rows go to the tool as
     text, and **Use these** comes back to the table, unsaved, with the notice; saving it marks the mileages
     as from the map and takes the Driving time.
   - **The start map opens near the course:** on the lines' own positions, else the smallest map box of the
     course's regions (or a parent's), else on the start address's first search result, else the map's
     area. Only the first line's position is taken as the start (another line's was, by mistake).
   - **Place** (Bob): a line with no position has a Place button; click the map where it is and it's
     measured along the roads from the nearest line above with a position (`mapmiles.measure_to`, the
     planner's shortest drive), for its mileage; the click counts within about 12 pixels of a road at the
     map's zoom (150 m to 2 km). A first line without a turn ("Start at the park-n-ride") takes the start
     pin's position.
   - **Move** (Bob, 1.6.1): every line on the map has a Move button, and its pin can be dragged. The moved
     line is measured from the line above it; the next line on the map is measured again from the new spot,
     and the lines after it shift by that difference until a zero line or a new section. The stretch times
     of the two re-measured lines, and the driving time with them, change too; shifted lines keep theirs.
     Ticks: a moved or placed line is ticked; the re-measured and shifted ones keep their ticks.
   - **Kept positions** (Bob, Dec 22): a line with its own position in the course (from Place or Move used
     earlier, or a measuring drive) more than 75 m (`KEEP_M`) from where the map puts it is put back at
     its own position after the run (`mapmiles._keep`), the same way as Move: measured from the line above,
     the next line measured again, later lines shifted. Within 75 m the map's figure stands. Its notes go,
     it's ticked, and the preview says "at the course's own position".
   - **Runs in a child process** (Dec 22): a run reads a few hundred MB of map, and Python keeps memory it
     has used, so on the host each app process that ran one stayed at about 340 MB, and a second one
     could push the account past its memory limit: Passenger's "Incomplete response received from
     application". Each run, and each Place or Move, is now forked off (`mapmiles.in_child`) after the
     parent has read the shared part once (`warm`, about 75 MB); the child's memory goes when it ends. A
     child the host stops shows a message instead. `RALLY_MAP_IN_PROCESS=1` runs in the app process.
   - **Busy veil** (`static/busy.js`, Dec 22): a button with `data-busy` shows a spinner over the page
     until the next one arrives; Place and Move say "Measuring along the roads…".

   **Speeds and driving times** (Bob, Dec 21: all three uses):
   - `build.py` keeps OpenStreetMap's posted limits (`maxspeed`). Bob's converted `foothills.map` has none
     (the prototype didn't keep them), so its times use the usual speed for each road type until the map is
     rebuilt from an extract.
   - `speeds.py`: a road's speed is its posted limit, else a California default by road type (motorway 65,
     trunk 55, primary 50, secondary 45, tertiary 40, unclassified 35, road 30, residential 25, living
     street 15, ramps 25 to 40); a stretch adds 10 s per stop sign, 15 s per signal and 5 s for its turn.
     The planner now reports the nodes it drove (`Plan.nodes`, joined into chains), and each line gets the
     time, average speed and posted limits of the stretch that reaches it.
   - **The preview** shows each line's time and speed ("limit 45" where posted), the course's driving time
     and average, how much of it had posted limits, and a choice to set the course's **Driving time**.
   - **TSD rallies:** a stretch whose rally speed (in effect from the line before) is above a posted limit
     on more than 0.1 mile of it is noted "rally speed 45 mph is over the posted 35 mph on Latrobe Rd."; it
     doesn't untick the line.
   - **Typical posted limits** (Bob, Dec 21): Bob's rebuilt map (1,546,855 road points, 294 MB) has posted
     limits on 16% of its road length: motorways 99%, trunk 96%, primary 72%, secondary 43%, tertiary 25%,
     unclassified and residential 5%. So the build now works out each road type's typical posted limit on
     the map (the length-weighted median, to the nearest 5 mph, once 20 miles of that type are posted:
     `speeds.local_defaults`, saved in the file's meta as `default_mph`, and printed by the build), and a
     road without a limit uses it before the nationwide guess. The TSD flag still uses only real posted
     limits. Bob's first build gave motorway 65, ramps 65, primary 55, trunk 55, unclassified 50, secondary 45,
     tertiary 35, residential 25. Ramps carry their road's limit in OpenStreetMap, and only 5% of
     unclassified roads are posted (the bigger ones), so a typical limit is now used only where at least
     20% of the type's length is posted, and never for ramps (`speeds.usable`). With Bob's map: primary 55,
     secondary 45, tertiary 35, motorway 65 and trunk 55 from the map; unclassified 35, residential 25 and
     ramps 40 the usual speeds. The build prints every type with its posted share and which speed it uses,
     and the file keeps the report (meta `posted`).
   - On Bob's routes (defaults only): Latrobe 16.6 mi in 0:23, route 3 46.2 mi in 1:31, route 61 119.8 mi
     in 2:54. Mileages unchanged: 575 of 575 lines still match the prototype.
   - Tests: `tests/test_mapmiles_tool.py`.
3. **Estimated mileages** on the course, editor and event pages, cleared by measuring.

   **Built Dec 21:** `routes.mileages_from_map`, the date a course was saved with figures from the tool
   (the editor carries a hidden `from_map` back from **Use these**). `mapmiles.estimated(route)` holds
   while the course's **Last measured** date is missing or earlier; setting it in Course details, or a
   measuring drive from the course's start (which now sets Last measured to the day), clears it. A
   measuring drive over part of the course doesn't. Shown on the course page (for everyone; editors also
   see how to clear it), in the editor, and in an event's Course section (every type; a TSD rally adds that
   its times depend on them). Copies and derived courses keep the date; an event's own copy takes the
   course's own when it takes a newer course.
4. **Tutorial** sections (Your courses, TSD rally, group drive) and pictures.

   **Built Dec 21:** Your courses has **8. Mileages from the map** (the steps, the preview, ticking lines,
   estimates until measured) with four pictures; the Group drive guide (after measuring) and the TSD rally
   guide (measuring: the measure sheet) point to it, the TSD one with what it means for times and
   checkpoints. Your courses' "Running an event?" note now says anyone can run this course. The
   pictures come from `tools/screenshots.py --road-map instance/maps/norcal.sqlite` (or `--only mapmiles`),
   on Bob's Latrobe sample; without a map file they're skipped.

## Decided (Dec 21, with Bob)

1. **A tool for one course**, run by its editor; not a batch run over the library.
2. **Lines with several turns aren't split.** A line takes the mileage and position of its first turn,
   and the preview flags it: "this line has 3 turns; the mileage is the first one's". Few courses have
   such lines.
3. **Premium only for now** (and club account seat holders, who get Premium's abilities). Others see the
   button with the Premium note, as for clue trails.
4. **Northern California first:** the current map's area.
5. **Hosting limits** aren't known; the design assumes a few hundred MB and about 30 s a request. The
   lazy map is built so a course reads only what it drives through, and the tool says so plainly if a
   course takes too long.

## Following the text better (1.8.2, Dec 29–30, with Bob)

Bob's three courses, before Mileages from the map and after he fixed the positions by hand, are the answer key
(`tests/map_courses/`, run by `tests/test_mapmiles_courses.py` when `RALLY_TEST_ROAD_MAP` points at the real
map). With his corrected wording, lines within 75 m of where he put them:

| Course | Before | After |
|---|---|---|
| Pony Express (Placerville to Angels Camp) | 14/28 | 23/28 |
| Presidential Run | 7/18 | 13/18 |
| Sugar Pine Picnic | 16/19 | 16/19 |

The 16 older courses (`/home/claude/mm/compare.py`) follow as many turns or more (route 12: 30 → 35 of 41);
runs take up to about twice as long (15 s at most).

What changed (`mapmiles/planner.py`):

1. **Remarks in brackets** no longer change what a line does: "RIGHT Rams Horn Grade (into Volcano where it
   turns into Consolation St)" was a turn *into a place* with no road. Road names in a remark are still other
   names for the road ("Pacific St. (South Hwy. 49)"), and "turns into / becomes X" adds X.
2. **A road that doesn't meet the one we're on** (Rams Horn Grade into Volcano, several unwritten turns, then
   LEFT on Volcano Pioneer Rd): where it starts within 6 mi (`entries_near`), reached by the shortest drive; the
   first place the drive reaches the road wins, not a side street along it (`join_nearest`). The line says
   "joined by the shortest drive".
3. **Long stretches:** a road is followed up to 160 mi from the turn onto it, and the next turn is looked for up
   to 60 mi past the last line placed on it (it was 45 mi from the turn: Hwy 4 to Hwy 49 is 75 mi). A road
   that only joins ours (89 onto 88 at Picketts Junction) isn't a turn onto it, and slip lanes are charged by
   distance like any other turn (one looped back onto 88 at Woodfords).
4. **Places passed:** "STRAIGHT past Cook's Station / over Ebbits Pass / through Arnold" is placed at the map's
   place by that name beside the road ahead (possessives and close spellings allowed); with no such place, a
   name like "Missouri Flat" is a road crossed, as before. A place in a remark steers the turn: "L at Hwy 49
   (Diamond Springs)", "RIGHT on Hwy. 89 (at Woodfords)".
5. Also: "Enter Hwy 50 west", "Exit Missouri Flat Rd." (freeway ramps, either way), "junction 193" (Hwy 193),
   "trn", "Mosquito Road Cutoff" (and the map's "Mosquito Cutoff Road": words in any order), and "Pass through
   the light…, first right turn…" (a line starting "Pass" with a turn in it).

6. **A first line that leaves on a road** ("Leave Placerville on South Hwy. 49", no turn in it) leads from the
   start pin onto the nearest of that road: Bob's original Pony Express wording follows 13 of 13 turns.

7. **Changing the wording in the preview** (`views.apply_edits`, `static/map-mileages.js`): each line has Edit,
   Add after and Delete. They become fields of the start form (`edit_<line>`, `add_<line>_<k>`, `del`), which
   Follow again sends: the server writes them into the course text (the instruction field only; an added line
   is `| text`, or `NOTE | text`) and follows the new wording. The carried text is the new one, so Use these
   takes it back to the editor, unsaved; it waits until Follow again, as its figures are for the old wording.
8. **Placed and moved lines survive Follow again** (Bob, Dec 29: "I have to re-do all the placements"): each
   one goes into the start form's `placed` ({line: [lat, lon]}), renumbered by `apply_edits` when lines are
   added or deleted, and becomes a fixed position for that run (`_keep`), marked "where you put it". The page
   carries them on to the next Follow again.
9. **A click no longer moves the start once it's set** (looking round the map kept moving it): drag the start
   pin, or Move the start and click.
10. **The drive goes through them** (Bob: "it's not routing to those positions"): `_keep` only moved the line
    and shifted the mileages after it, so the roads drawn and the lines after stayed where the map first went.
    Now `measure` follows the course whole, then again in parts (`_follow`), cut at every line whose position
    (placed, moved, or the course's) is more than 75 m from the map's: each part starts at that line, taking
    its turn there as the first turn is taken at the start pin, and the drive into it is measured along the
    roads from the line above with a position (up to 90 mi). Up to three rounds, as a cut can move lines
    after it. Bob's Pony Express with every position kept: each stretch within 0.02 mi of his but one.
11. **Off the road map** (Bob's Davis to Jenner run: everything past Winters is west of the map's 122.01° W
    edge): lines whose own positions are outside the map's box (with 200 m to spare) are noted, unticked,
    and a notice says which and where the map ends; a line with no road near its position isn't given a
    0.00 in a new section any more, and the course is followed on as if lost from it. And a run of lines all
    typed 0.00 (an earlier broken run's 0.00s, used in the editor) is no longer a string of odometer resets.
    To cover Napa, Sonoma and the coast, rebuild the map with a wider `--bbox` (west to about -123.7).
12. **Memory on a 512 MB host** (Bob, Dec 29: memory faults on GoDaddy on almost every run). Measured through
    the app: on main each app process stayed at 127 MB after a run (the map's names and places, read before
    forking the run's child, stayed in every process), and the child added about 45 MB; the changes above made
    the child read 20 to 75% more of the map. Now:
    - nothing of the map is kept in the app processes: the page reads the map's edges and speeds from its meta
      table alone (`_meta`), and the child reads the names (0.3 s): an app process stays at 77 MB;
    - one run at a time (`_one_at_a_time`, a lock file; a second waits up to 40 s, then "try again");
    - a run keeps at most `MAX_NODES` road points (100,000, about 80 MB; `RALLY_MAP_MAX_NODES`): past it the
      cells read longest ago are dropped and read again if needed, so the answer is the same in bounded
      memory, a little slower on long or dense courses (Presidential Run 8 s to 13 s);
    - the search for where a road starts is remembered per place, turns onto a named road skip junctions
      with no road of that name, and places passed are only looked for when one is within reach.
    A run's child now adds about 115 MB (a short course) to 150 MB (Pony Express) while it runs.
13. **A pit stop across a junction** (Bob, Dec 30): "STRAIGHT at Fairplay Rd. into park for a pit stop" then
    "RIGHT out of park on the Fairplay Rd.". The first was a turn into a place called "park", with the junction
    lost. Now an "at <road>" before "into" is the junction the stop is at (`Act.at_roads`): the line goes at the
    junction, parked straight across; and the way out of a stop across a junction is judged facing back the way
    you came, so "RIGHT out of park" is the right turn as you leave it. No new section is needed. Real map:
    Fairplay Rd. to Mt. Aukum Rd., both lines at the junction, Horseshoe Bend Rd. 0.47 mi on (right) or Old
    Outingdale Rd. 0.11 mi on (left) (`tests/map_courses/pit_stop_fairplay.txt`).
    Also: the search outward for where a road starts (`reach_road`) tries every road into a junction, not
    only the way the drive first reached it, as the bridge did (route 12's "RIGHT Nevada City Hwy" was lost).
14. **CPU and disk on shared hosting** (Bob, Dec 30: resource limits while testing). Profiled: matching place
    names letter by letter against every place on the map (for close spellings) was 14 of Pony Express's 30
    CPU seconds; now `PlaceWords` indexes the words of the map's place names once per run and compares each
    word against those words. The road search checks the wanted road's points first. And at 100,000 road points
    Presidential Run read 1,793 cells for 680 (dropping cells it needed again): `MAX_NODES` is 160,000 (about
    35 MB more while a run goes), and Follow again with placed lines follows the course at most twice, not
    three times. Same answers on every course; CPU per run: Pony Express 10.5 s to 4.1 s, Presidential Run
    8.8 s to 4.8 s, the 16 older courses 141 s to 78 s in all.

Still to do: towns (the map has
businesses and landmarks, not town names: rebuilding it with them would place "through Arnold" at the town).
