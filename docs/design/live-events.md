# Live event types: design

Status: design agreed Nov 30, 2026. Phase 1 (the shared engine and photo rally) is ready to build. Mocked up first on a design canvas (link below).

## Goal

Today the app prints sheets for TSD rallies and group drives. Live event types need the server during the event: teams carry phones, the app records when they reach a stop, and it scores the event at the end. Four types are planned:

- **Poker run:** a card dealt at each card stop; the best hand wins.
- **Course marker rally:** hidden on-course and off-course markers; the most points wins.
- **Photo rally:** find where each photo was taken and press **Mark**; the lowest total distance wins.
- **Scavenger hunt / Q&A:** questions and finds along the route, scored automatically where possible.

Build one shared **live event engine** first, then add the four types to it as plug-ins. All four have a route, a set of **stops** (card stops, course markers, photo spots, questions), **teams** carrying phones, **check-ins** when a team reaches a stop, and a **scoring rule** over those check-ins. Only what happens at a check-in and how scores add up differ by type.

## Mockup

Two kinds of pictures. **Concepts** come from the design canvas, [Live event types mock-ups](https://claude.ai/artifact/1W1wRyMPrLtTY2iU9tQPiA) (private to its owner until shared), and show event types not built yet. **As built** are screenshots of the app itself, made by `tsd_rally/tools/screenshots.py` from a demo photo rally; run it again after changing those pages, and it refreshes these images and the tutorial's.

Concepts:

- [1. New event, pick a type](live-events/1.%20New%20event%2C%20pick%20a%20type.png)
- [2. Stop editor](live-events/2.%20Stop%20editor.png) (a map-based editor for poker runs and course markers)
- [4. Phone, poker run](live-events/4.%20Phone%2C%20poker%20run.png)
- [5. Phone, course marker found](live-events/5.%20Phone%2C%20course%20marker%20found.png)
- [7. Phone, scavenger hunt and Q&A](live-events/7.%20Phone%2C%20scavenger%20hunt%20and%20Q%26A.png) (first concept; superseded by 16 to 19)
- [8. Live board](live-events/8.%20Live%20board.png) (poker run)
- [9. Results](live-events/9.%20Results.png) (poker run)
- [10. Q&A grading queue](live-events/10.%20Q%26A%20grading%20queue.png) (first concept; superseded by 18)

Q&A rally (Phase 2 design, Dec 1, 2026; drawn with the app's own styles by `live-events/sources/qa_mockups.py`):

- [16. Phone, Q&A questions](live-events/16.%20Phone%2C%20Q%26A%20questions.png)
- [17. Phone, answering a question](live-events/17.%20Phone%2C%20answering%20a%20question.png)
- [17b. Phone, photo proof](live-events/17b.%20Phone%2C%20photo%20proof.png)
- [18. Q&A grading queue](live-events/18.%20Q%26A%20grading%20queue.png)
- [19. Q&A results](live-events/19.%20Q%26A%20results.png)

As built (photo rally, Phase 1):

- [2b. Organizer phone, capture a photo spot](live-events/2b.%20Organizer%20phone%2C%20capture%20a%20photo%20spot.png)
- [2c. Photo spots page](live-events/2c.%20Photo%20spots%20page%20%28as%20built%29.png)
- [3. Phone, join with a team code](live-events/3.%20Phone%2C%20join%20with%20a%20team%20code.png)
- [3b. Phone, self sign-up](live-events/3b.%20Phone%2C%20self%20sign-up.png)
- [3c. Phone, signed up](live-events/3c.%20Phone%2C%20signed%20up.png)
- [6. Phone, photo rally](live-events/6.%20Phone%2C%20photo%20rally.png)
- [8b. Live board, photo rally](live-events/8b.%20Live%20board%2C%20photo%20rally%20%28as%20built%29.png)
- [9b. Results, photo rally](live-events/9b.%20Results%2C%20photo%20rally%20%28as%20built%29.png)
- [11. Event page, draft](live-events/11.%20Event%20page%2C%20draft.png)
- [12. Event page, open](live-events/12.%20Event%20page%2C%20open.png)
- [12b. Make the event active](live-events/12b.%20Make%20the%20event%20active.png)
- [13. Event page, active](live-events/13.%20Event%20page%2C%20active.png)
- [14. Event page, closed](live-events/14.%20Event%20page%2C%20closed.png)
- [15. Phone, before the event is active](live-events/15.%20Phone%2C%20before%20the%20event%20is%20active.png)

As built (Q&A rally, Phase 2):

- [16b. Phone, Q&A questions](live-events/16b.%20Phone%2C%20Q%26A%20questions%20%28as%20built%29.png)
- [17c. Phone, answering a question](live-events/17c.%20Phone%2C%20answering%20a%20question%20%28as%20built%29.png)
- [17d. Phone, photo proof](live-events/17d.%20Phone%2C%20photo%20proof%20%28as%20built%29.png)
- [8c. Live board, Q&A](live-events/8c.%20Live%20board%2C%20Q%26A%20%28as%20built%29.png)
- [18b. Q&A grading queue](live-events/18b.%20Q%26A%20grading%20queue%20%28as%20built%29.png)
- [19b. Q&A results](live-events/19b.%20Q%26A%20results%20%28as%20built%29.png)

Stop editors (design, Dec 2, 2026; drawn with the app's own styles by `live-events/sources/stop_editor_mockups.py`):

- [20. Phone, question editor list](live-events/20.%20Phone%2C%20question%20editor%20list.png)
- [21. Phone, editing a question](live-events/21.%20Phone%2C%20editing%20a%20question.png)
- [22. Phone, choosing the instruction](live-events/22.%20Phone%2C%20choosing%20the%20instruction.png)
- [23. Phone, photo spot editor](live-events/23.%20Phone%2C%20photo%20spot%20editor.png)
- [24. Draft sheet with editor QR](live-events/24.%20Draft%20sheet%20with%20editor%20QR.png)
- [25. Question editor on a computer](live-events/25.%20Question%20editor%20on%20a%20computer.png)

As built (stop editors, taken by `tsd_rally/tools/screenshots.py`):

- [20b. Phone, question editor list](live-events/20b.%20Phone%2C%20question%20editor%20list%20%28as%20built%29.png)
- [21b. Phone, editing a question](live-events/21b.%20Phone%2C%20editing%20a%20question%20%28as%20built%29.png)
- [22b. Phone, choosing the instruction](live-events/22b.%20Phone%2C%20choosing%20the%20instruction%20%28as%20built%29.png)
- [24b. Draft sheet with editor QR](live-events/24b.%20Draft%20sheet%20with%20editor%20QR%20%28as%20built%29.png)
- [25b. Question editor on a computer](live-events/25b.%20Question%20editor%20on%20a%20computer%20%28as%20built%29.png)
- The Photo spots editor: [2c. Photo spots page](live-events/2c.%20Photo%20spots%20page%20%28as%20built%29.png) and [2b. Organizer phone, capture a photo spot](live-events/2b.%20Organizer%20phone%2C%20capture%20a%20photo%20spot.png), now showing the rebuilt page.

Poker runs (design, Dec 2, 2026; drawn with the app's own styles by `live-events/sources/poker_mockups.py`):

- [26. Phone, card stop editor](live-events/26.%20Phone%2C%20card%20stop%20editor.png)
- [27. Phone, poker run, cards face up](live-events/27.%20Phone%2C%20poker%20run%2C%20cards%20face%20up.png)
- [28. Phone, card dealt](live-events/28.%20Phone%2C%20card%20dealt.png)
- [29. Phone, poker run, cards face down](live-events/29.%20Phone%2C%20poker%20run%2C%20cards%20face%20down.png)
- [30. Phone, staffed stop](live-events/30.%20Phone%2C%20staffed%20stop.png)
- [31. Live board, poker run](live-events/31.%20Live%20board%2C%20poker%20run.png)
- [32. Results, poker run](live-events/32.%20Results%2C%20poker%20run.png)
- [33. Poker rules](live-events/33.%20Poker%20rules.png)

Course marker rallies (design, Dec 3, 2026; drawn with the app's own styles by `live-events/sources/marker_mockups.py`):

- [34. Phone, marker editor](live-events/34.%20Phone%2C%20marker%20editor.png)
- [35. Phone, course marker rally](live-events/35.%20Phone%2C%20course%20marker%20rally.png)
- [36. Phone, marker found](live-events/36.%20Phone%2C%20marker%20found.png)
- [37. Live board, course marker rally](live-events/37.%20Live%20board%2C%20course%20marker%20rally.png)
- [38. Results, course marker rally](live-events/38.%20Results%2C%20course%20marker%20rally.png)
- [39. Marker rules](live-events/39.%20Marker%20rules.png)

As built (Dec 4, 2026, from `tools/screenshots.py`):

- [34b. Markers editor on a computer (as built)](live-events/34b.%20Markers%20editor%20on%20a%20computer%20%28as%20built%29.png)
- [34c. Phone, marker editor (as built)](live-events/34c.%20Phone%2C%20marker%20editor%20%28as%20built%29.png)
- [35b. Phone, course marker rally (as built)](live-events/35b.%20Phone%2C%20course%20marker%20rally%20%28as%20built%29.png)
- [36b. Phone, marker found (as built)](live-events/36b.%20Phone%2C%20marker%20found%20%28as%20built%29.png)
- [37b. Live board, course marker rally (as built)](live-events/37b.%20Live%20board%2C%20course%20marker%20rally%20%28as%20built%29.png)
- [38b. Results, course marker rally (as built)](live-events/38b.%20Results%2C%20course%20marker%20rally%20%28as%20built%29.png)
- [39b. Marker rules (as built)](live-events/39b.%20Marker%20rules%20%28as%20built%29.png)

Clue trails (design for 1.1.0, Dec 4–5, 2026, `sources/clue_mockups.py`):

- [40. Phone, place editor](live-events/40.%20Phone%2C%20place%20editor.png)
- [41. Phone, clue trail, the current clue](live-events/41.%20Phone%2C%20clue%20trail%2C%20the%20current%20clue.png)
- [42. Phone, near the place: check question](live-events/42.%20Phone%2C%20near%20the%20place%3A%20check%20question.png)
- [43. Phone, place found and the next clue](live-events/43.%20Phone%2C%20place%20found%20and%20the%20next%20clue.png)
- [44. Phone, finished](live-events/44.%20Phone%2C%20finished.png)
- [45. Clue trail rules](live-events/45.%20Clue%20trail%20rules.png)
- [46. Live board, clue trail](live-events/46.%20Live%20board%2C%20clue%20trail.png)
- [47. Results, clue trail](live-events/47.%20Results%2C%20clue%20trail.png)
- [40b. Phone, place editor (as built)](live-events/40b.%20Phone%2C%20place%20editor%20%28as%20built%29.png)
- [41b. Phone, clue trail, the current clue (as built)](live-events/41b.%20Phone%2C%20clue%20trail%2C%20the%20current%20clue%20%28as%20built%29.png)
- [43b. Phone, place found and the next clue (as built)](live-events/43b.%20Phone%2C%20place%20found%20and%20the%20next%20clue%20%28as%20built%29.png)
- [44b. Phone, finished (as built)](live-events/44b.%20Phone%2C%20finished%20%28as%20built%29.png)
- [45b. Clue trail rules (as built)](live-events/45b.%20Clue%20trail%20rules%20%28as%20built%29.png)
- [46b. Live board, clue trail (as built)](live-events/46b.%20Live%20board%2C%20clue%20trail%20%28as%20built%29.png)
- [47b. Results, clue trail (as built)](live-events/47b.%20Results%2C%20clue%20trail%20%28as%20built%29.png)

The event area (design for 1.1.1, Dec 5, 2026, `sources/area_mockups.py`):

- [48. Event area on the event page](live-events/48.%20Event%20area%20on%20the%20event%20page.png)
- [49. Phone, outside the event area](live-events/49.%20Phone%2C%20outside%20the%20event%20area.png)
- [50. Live board, a team outside the area](live-events/50.%20Live%20board%2C%20a%20team%20outside%20the%20area.png)

Drive mode for group drives (design for 1.2.0, Dec 6, 2026, `sources/drive_mockups.py`):

- [51. Group drive event, Drive mode](live-events/51.%20Group%20drive%20event%2C%20Drive%20mode.png)
- [52. Phone, drive mode, start](live-events/52.%20Phone%2C%20drive%20mode%2C%20start.png)
- [53. Phone, drive mode, driving](live-events/53.%20Phone%2C%20drive%20mode%2C%20driving.png)
- [54. Phone, drive mode, at the finish](live-events/54.%20Phone%2C%20drive%20mode%2C%20at%20the%20finish.png)
- [55. Phone, measure mode](live-events/55.%20Phone%2C%20measure%20mode.png)
- [56. Positions page](live-events/56.%20Positions%20page.png)
- [51b. Group drive event, Drive mode (as built)](live-events/51b.%20Group%20drive%20event%2C%20Drive%20mode%20%28as%20built%29.png)
- [52b. Phone, drive mode, start (as built)](live-events/52b.%20Phone%2C%20drive%20mode%2C%20start%20%28as%20built%29.png)
- [53b. Phone, drive mode, driving (as built)](live-events/53b.%20Phone%2C%20drive%20mode%2C%20driving%20%28as%20built%29.png)
- [55b. Phone, measure mode (as built)](live-events/55b.%20Phone%2C%20measure%20mode%20%28as%20built%29.png)
- [56b. Positions page (as built)](live-events/56b.%20Positions%20page%20%28as%20built%29.png)
- [57. Phone, measuring a photo rally](live-events/57.%20Phone%2C%20measuring%20a%20photo%20rally.png)
- [58. Phone, photo spot capture](live-events/58.%20Phone%2C%20photo%20spot%20capture.png)
- [59. Phone, measuring a course marker rally](live-events/59.%20Phone%2C%20measuring%20a%20course%20marker%20rally.png)
- [61. Phone, measuring a TSD rally](live-events/61.%20Phone%2C%20measuring%20a%20TSD%20rally.png)
- [62. Questions editor, along the way](live-events/62.%20Questions%20editor%2C%20along%20the%20way.png)
- [63. TSD event, timing and scoring](live-events/63.%20TSD%20event%2C%20timing%20and%20scoring.png)
- [64. Phone, TSD running](live-events/64.%20Phone%2C%20TSD%20running.png)
- [65. Phone, TSD out point](live-events/65.%20Phone%2C%20TSD%20out%20point.png)
- [66. Phone, TSD checkpoint result](live-events/66.%20Phone%2C%20TSD%20checkpoint%20result.png)
- [67. Live board, TSD](live-events/67.%20Live%20board%2C%20TSD.png)
- [68. Results, TSD](live-events/68.%20Results%2C%20TSD.png)
- [69. A team's TSD times, set by hand](live-events/69.%20A%20team%27s%20TSD%20times%2C%20set%20by%20hand.png)
- [70. Phone, TSD off-course checkpoint](live-events/70.%20Phone%2C%20TSD%20off-course%20checkpoint.png)

Names, places, photos and numbers on the screens are placeholders.

## Order of work

1. **Move photo-rally in as the engine.** Its team codes and QR cards, offline pages, mark queue, GPS sampling and scoring become shared code, and photo rally is the first plug-in. Its own sign-in gives way to Car Rallys accounts, clubs and events.
2. **Scavenger hunt / Q&A.** A question page works like a photo spot page, with an answer box in place of the Mark button. Paper answers can be typed in afterwards.
2½. **Stop editors** (designed Dec 2, 2026, before Phase 3 so its types build on them). Stops move from the route text into a table, with a phone-first editor page per route type. See [Stop editors](#stop-editors).
3. **Automatic check-ins + poker run.** The piece neither existing app has: noticing that a moving car passed a point. Poker run is its simplest use. Designed Dec 2, 2026: see [Phase 3](#phase-3-poker-runs-and-automatic-check-ins).
4. **Course marker rally.** Hidden markers, messages and branches on the same automatic check-ins, following vcm's design. Designed Dec 3, 2026: see [Phase 4](#phase-4-course-marker-rallies).
5. **Clue trail** (1.1.0). Each place found shows the clue to the next; teams find their own way, partly on foot. Not a race: places earn points. Designed Dec 4–5, 2026: see [Phase 5](#phase-5-clue-trails-110-in-design).

![Roadmap: four phases, each gated by a real event or test](live-events/Roadmap.png)

Phase 2 needs no GPS, so it can run on real events while the GPS work is in progress.

## What photo-rally and vcm provide

[photo-rally](https://github.com/bpaauwe/photo-rally) already holds most of the shared engine; [vcm](https://github.com/bpaauwe/vcm) (code on its `master` branch) contributes the course marker design. Both are Flask with `sqlite3`, the same style as Car Rallys (blueprints, SQL in one module, tables created at startup).

| | photo-rally | vcm (`master` branch) |
| --- | --- | --- |
| State | Complete, 5 test files, runs under Passenger. Not in active use: one real event, missing many spot coordinates. | Prototype, last change Feb 9, 2026. `main` holds only the README. |
| Teams | Organizer creates teams; each gets a join code and a printable QR card | One event password; user name and car number |
| Check-in | Team stops and presses **Mark**. The phone samples GPS for 8 s, keeps the best 60% of fixes, takes the median, and refuses if the car is moving. | The phone compares every fix with every marker; "found" within 15 ft |
| Who decides | The server stores raw marks and scores them on read, so a rule change re-scores everything | The phone. Every marker's coordinates are sent to the page. |
| Offline | A service worker saves pages and photos. Marks queue on the phone with a unique id and resend safely. | None |
| Results | Every mark stored; ranks with ties; a pin-bias check | Found markers not saved yet |

**Reuse from photo-rally:** team codes and cards (`admin.py`, `cards.py`, `services/qr.py`), offline use (`sw.js` and the queue in `play.js`), GPS sampling (`gps.js`), the mark API that ignores repeats of the same `client_uuid`, each team's own random spot order (`team_order_key`), the status steps, scoring on read, and the login throttle (`throttle.py`).

**Replace in photo-rally:** its user table and login (Car Rallys accounts and clubs), its `rally` table (Car Rallys events), and its instruction table (route versions). Its sheet format came from the TSD tool (`mileage | instruction | note`), and its organizer-only note is the same thing as the TSD general field. Its one real event is re-entered by hand rather than imported.

**From vcm, keep the ideas, not the code:** the marker fields (name, message, on or off course) and the README's plan to check the approach heading. The code isn't carried over because every marker's coordinates are in the page source, a 15 ft radius is smaller than phone GPS error (often 5 to 15 m) and a car at 30 mph covers about 13 m between one-second fixes, `GetEvent` and `GetMarkers` build SQL by string formatting, and the secret key is hard-coded.

## Architecture

![One shared engine, four small plug-ins](live-events/Architecture.png)

A phone's position goes to Check-ins, which hands each accepted check-in to the event's plug-in. Results asks the same plug-in for the ranking. TSD rallies and group drives are untouched; they stay print-only event kinds.

## Data model and plug-in interface

The new tables hang off the existing `events` and route versions. Nothing in TSD or group drive printing changes. All SQL stays in `db.py`, and new columns are added at start-up (`ADDED_COLUMNS`).

As built for Phase 1 (photo rally):

| Table | Key columns | Notes |
| --- | --- | --- |
| `events` (new columns) | `status`, `live_status`, `live_from`, `live_until`, `join_code`, `self_signup`, `settings_json` | `status` is the stage: draft, open, active, closed, cancelled. `live_status` is an active event's phase: viewing, running, scoring. The route type comes from the event's route. Settings hold units and each type's rules. |
| stops | none | Parsed from the route's `[STOPS]` section when needed (`stops.py`), so they are versioned with the text. Moving to the `route_stops` table: see [Stop editors](#stop-editors). |
| `stop_positions` | `route_version_id`, `stop_key`, `lat`, `lon`, `accuracy_m`, `samples`, `spread_m`, `adj_lat`, `adj_lon`, `photo`, `note` | Captured positions and photos, copied forward to each new version. An adjusted pin wins for scoring. |
| `stop_drafts` | `route_id`, `stop_key`, same fields | Captures not yet saved as a version. **Save version** turns a field session into one new version. |
| `event_stop_overrides` | `event_id`, `stop_key`, `lat`, `lon` | Pin corrections from the results page. |
| `teams` | `event_id`, `car_no`, `name`, `driver`, `navigator`, `join_code`, `source`, `prerun`, `joined_at`, `last_seen_at` | `source` = organizer or self (sign-up). `prerun` lets a team run an open event early. No accounts; the phone keeps the team in its session. |
| `checkins` | `event_id`, `team_id`, `stop_key`, `lat`, `lon`, `accuracy_m`, `n_samples`, `source`, `client_ts`, `server_ts`, `client_uuid`, `recorded_by`, `note` | `source` = mark (the team's phone) or staff (by hand on the live board, with who and why). `client_uuid` makes resends safe. Every mark is kept; the event's policy picks first, last or best. |
| `team_merges` | `old_team_id`, `new_team_id` | A duplicate team merged on the live board; its phones follow to the team that was kept. |
| `event_stage_log` | `event_id`, `from_status`, `to_status`, `user_id`, `at` | Every move between stages. |
| `answers` | `event_id`, `team_id`, `question_key`, `text`, `photo`, `answered_at`, `server_ts`, `client_uuid` | A Q&A rally's answers. Every one is kept and the latest given counts. `photo` is a proof photo's file name in `instance/proof`. |
| `qa_rulings` | `event_id`, `question_key`, `answer_key`, `verdict`, `ruled_by`, `ruled_at` | Organizers' verdicts, shared by every team that gave the same answer. A photo's answer key is the photo itself, so each is ruled on its own. |
| `login_failures` | `email`, `ip`, `ts` | From photo-rally's throttle. |

Planned for later types:

| Table | Key columns | Notes |
| --- | --- | --- |
| `awards` | `checkin_id`, `value_json`, `points` | The type's result: a card dealt, marker points, an answer. |
| `positions` (optional) | `team_id`, `at`, `lat`, `lon`, `accuracy_m` | Breadcrumbs for automatic check-ins, the live map and disputes. Deleted after a set number of days. |

Each event type is a Python module with the same small interface:

```python
class EventKind:
    key = "photo"
    stop_kinds = ["photo"]
    columns = ["mileage", "instruction", "general"]       # route line layout
    def validate_stops(self, stops) -> list[Warning]
    def on_checkin(self, event, team, stop, checkin) -> Award
    def team_view(self, event, team) -> dict              # what the phone shows
    def score(self, event) -> list[ResultRow]             # ranked results
```

The engine owns joining, check-ins, duplicates, overrides, the live board and results pages. A plug-in owns only its rules, the way `drive.py` sits beside `tsd.py` today.

## Check-ins, location and offline use

The server decides every check-in. Hidden coordinates never reach the phone, and a team can't read them from the page source.

**Two kinds of check-in.**

- **Mark (manual):** photo-rally's method. The team stops and presses a button; the phone samples GPS for a few seconds and sends the median position. Used by photo rallies, Q&A unlocks and staffed stops. The code exists.
- **Automatic:** for poker runs and course markers, where the car drives past. The phone posts a fix every 10 to 15 seconds or about every 50 m. The server watches fixes near a stop, waits until the distance stops shrinking (the closest approach), and records that fix. A fix whose accuracy is worse than the stop's radius doesn't count. An optional heading check keeps a marker from counting when reached from the wrong direction. New code, Phase 3.

**Offline.** The phone keeps marks and fixes with their timestamps while there is no signal and sends them on reconnecting; the server judges them by their own time. Pages and photos are saved by photo-rally's service worker. Fallbacks: a QR code or short code at a staffed stop, a helper checking a team in, and an organizer override, all logged with their source.

**Phones can't read the odometer.** A stop given only as a mileage needs coordinates: drop a pin on the stop editor's map, or record a measure run (the organizer taps **Mark** at each instruction, and mileage-only stops are placed between the two nearest marks).

**Browser limits.** A web page only gets location while it's on screen. The run page installs as a web app and asks for a screen wake lock, as photo-rally does. Go native only if background tracking turns out to matter for automatic check-ins.

**Joining.**

- **Team codes (default):** the organizer enters teams and prints a card per team. Scanning the card's QR code joins the team with no typing.
- **Self sign-up (optional, per event):** a team scans the event QR code and enters a car number and team name; driver and navigator are optional. Car numbers are unique in the event. The phone then shows the team's own code, so a second phone in the car can join the same team.
- **Organizer control:** new sign-ups appear on the live board, where they can be renamed, merged or removed. Self sign-up closes when the event goes live unless the organizer leaves it open.

## The four event types

### Photo rally (Phase 1)

- **Stops:** `photo` stops with the organizer's captured position (sampled like a mark, with accuracy and scatter kept) and an optional corrected pin that wins for scoring.
- **Marks:** a team can mark again; the event's policy counts the first, last or best mark. Each team sees the spots in its own random order.
- **Scoring (as photo-rally does now):** kept in meters, shown in feet by default. A cap per spot (200 m, about 656 ft), a penalty for an unmarked spot (250 m, about 820 ft), rounding (5 m), and ties broken by fewer missed spots and then the best single spot. The bias check flags a pin most teams' marks sit away from and suggests a corrected one.

### Scavenger hunt and Q&A (Phase 2)

Designed Dec 1, 2026. A **Q&A rally** is its own route type (key `hunt`), not mixed with photo spots or other stops; mixing types may come later. It needs no GPS, so it can run at real events while the GPS types wait. Teams answer on their phones; typing in paper answers is a low priority and comes last, if at all.

**Questions** are lines in the route's `[STOPS]` section:

```
[STOPS]
# key | question | where | options | question | choices (multiple choice only)
Q1 | question | @CH | pts=2 ans=red; maroon | What color is the barn at the corner?
Q2 | question | @MILL | pts=3 type=number within=1 ans=1887 | What year is on the mill's sign?
Q3 | question | | pts=1 ans=Blue | What color is the church door? | Red; Blue; Green; White
Q4 | question | @BRIDGE | pts=5 type=photo | Selfie of your whole team with the giant chicken
Q5 | question | | pts=4 | Bonus: what is painted on the water tower?
```

- **Where:** blank, or `@LABEL` (or a mileage) to place the question along the route. The phone lists questions in route order and shows "Near instruction 12", so teams know when to look. Nothing checks where a team is.
- **Points:** `pts=` on each question, 1 if left out. A bonus question is simply one worth more.
- **Kinds:**
  - **Text** (the default): `ans=` lists accepted answers, separated by `;`. A match ignores case, spacing and punctuation.
  - **Number:** `type=number` with `ans=1887`, and optionally `within=1` to accept 1886 to 1888.
  - **Multiple choice:** a sixth field lists the choices. `ans=` must be one of them, and the phone shows them as buttons.
  - **Photo proof:** `type=photo`. The team takes a picture with the phone's camera, and an organizer grades it.
  - **Text without `ans=`:** every answer goes to the grading queue.
- **Options must come before `ans=`**, which takes the rest of the field, as today.

**Answering.** While the event is running, each team sees its questions and answers them in any order. An answer is saved as soon as it's entered, and it's queued on the phone when there's no signal, like a mark. A team can change an answer until marking closes (the **Scoring** phase); the last one counts. Every phone in the car shares the team's answers.

**Scoring.** Highest total wins. Nothing is deducted for a wrong or missing answer. A correct answer scores the question's points. Teams with the same total share a place.

- **Automatic:** multiple choice, numbers, and text that matches an accepted answer are scored as they arrive.
- **Grading queue:** organizers work through one question at a time, with every team's answer side by side and identical answers grouped. **Correct** or **Wrong** on a group decides it for every team that gave it. A ruling can also overturn an automatic one, for example accepting "crimson" for a red barn. Rulings are stored on the event, so results are worked out again at once, as pin corrections are for photo rallies.
- **Photo answers** are graded one team at a time, from thumbnails that open full size.
- **When to grade:** the grading queue is open from the moment the first answer arrives, so organizers can grade photos (and text) as they come in while the event runs, or all at once after it. A team's own phone never shows whether an answer was ruled right or wrong until the event is closed.

**What teams see.** The same stages as a photo rally: nothing but the name and date until the event is active (pre-run teams excepted), questions while it's active, answers locked from **Scoring**, and once the event is closed their score, place, and each question marked right or wrong with the accepted answer.

**Photo privacy.** Proof photos are often selfies, so they're more private than spot photos. Only the team that took one and the event's organizers can see it; helpers, other teams, share links and results never show it. Proof photos are deleted a set number of days after the event closes (30 by default, an event setting), like the location data.

As built (step 4):

- **On the phone:** a photo question has **Take photo** (the camera) and **Choose from your photos**. The phone redraws the photo at no more than 1600 px as a JPEG before sending it, which keeps uploads small and drops its EXIF data (GPS position, camera details). With no signal the photo waits on the phone (in IndexedDB, since it's too big for the answer queue) and sends when there's signal, like any answer. A team can retake it until scoring; the latest counts.
- **Storage:** proof photos live in `instance/proof`, apart from spot photos, and are served at `/proof/<name>` only to the team's phones and the event's organizers.
- **Grading:** each team's photo is its own group in the grading queue and the live board's pop-up, shown as a thumbnail that opens full size. A retaken photo needs grading again.
- **Results:** organizers can open a team's photo from the results page; helpers see only "a photo". A team sees its own photo on its results.
- **Deleting:** **Keep proof photos for N days after the event closes** is under Live settings (1 to 365). The app has no scheduler on the host, so a check runs at most once an hour as pages are served. It deletes the photos of events closed longer than that, and any proof photo no answer uses any more (a cleared pre-run, a deleted event) once it's a day old. The answers and verdicts stay, so results don't change; the photos show as deleted.

**Live board.** Counts (teams answering, answers in, waiting to grade), and a feed of answers as they arrive. A photo answer appears as "Car 12 sent a photo for Q4" with a **Grade** link for organizers; the photo itself isn't shown on the board, which helpers can also see. There's no map, since nothing is placed.

**Build order:**

1. This design and the mock-ups. Built.
2. The Q&A route type: question lines (kinds, points, choices), editor help, an example route, and the phone's questions and answers, with the offline queue. Built.
3. Automatic scoring, the grading queue, results, and the live board's answer feed. Built.
4. Photo proof: the camera on the phone, uploads, grading photos, and the privacy and retention rules. Built.
5. The tutorial's Q&A guide and its screenshots. Built; the Q&A rally is no longer behind `RALLY_PREVIEW_TYPES`.

### Poker run (Phase 3)

Designed in full on Dec 2, 2026: see [Phase 3: poker runs and automatic check-ins](#phase-3-poker-runs-and-automatic-check-ins). The sketch below is the starting point.


- **Stops:** `card` stops by GPS, by mileage, or a staffed QR stop, each **shown** on the sheet or **hidden** until arrival.
- **Dealing:** the server deals from a cryptographically random shuffle: a **shared shoe** of one or more decks, or a **fresh deck per team**.
- **Options:** number of decks, wild cards, best 5 of N, a buy-an-extra-card stop, discard and redraw at the finish.
- **Scoring:** standard hand ranks, ties broken by kickers; with several decks, five of a kind ranks above a straight flush; exact ties go to a draw-off (see [Phase 3](#phase-3-poker-runs-and-automatic-check-ins)).

### Course marker rally (Phase 4)

- **Stops:** `marker` stops, always hidden, each with points (for example +5 on course, −3 off course), a message shown on arrival, a branch label, and an optional approach heading.
- **Radius:** 100 to 160 ft rather than vcm's 15 ft, with closest-approach detection.
- **Rules to choose:** whether a marker counts once per team (the default), whether off-course points are cancelled by returning, and whether order matters.
- **Scoring:** the sum of points, with a breakdown by marker and a trap report.

Designed in detail Dec 3, 2026: see [Phase 4](#phase-4-course-marker-rallies).

## Route text format

Keep the plain-text approach. Each live type is a group drive route plus a `[STOPS]` section. (Superseded for stops on Dec 2, 2026: stops move to a table, and `[STOPS]` text stays as an import and export format. See [Stop editors](#stop-editors).) A stop line is `key | kind | where | options | text`:

```
Type: Poker run
[BEFORE]
Meet at Placerville Safeway, 8:30. Five card stops today.
[ROUTE]
0.00 | Right out of the lot onto Main St
4.25 | Left on Carson Rd | C1
...
[STOPS]
C1 | card | @C1 +0.40 | shown r=250ft
C2 | card | 38.7421,-120.7987 | hidden r=200ft
C3 | card | qr | shown | Staffed at Apple Hill Grange
[AFTER]
Hands are scored at lunch at the Grange.
```

- **Where:** coordinates, a mileage, an offset from a labeled route line (`@C1 +0.40`, which survives edits the way `<TZ1>` references do), `qr`, or `code`. Captured positions live in `stop_positions`, not the text.
- **Options:** `shown` or `hidden`, `r=` radius (`r=200ft` or `r=60m`; a bare number is feet), `pts=` points, `branch=` trap name, `unlock=` for questions.
- **Text:** the marker message, the question, or a photo spot's name (short, for the team's list). A photo spot can add a description after another `|`, shown under the photo. Accepted answers go in `ans=red; maroon`.

### Common fields and type fields

Every route type shares three common fields, and each type adds its own.

| Field | Used by | Meaning |
| --- | --- | --- |
| `mileage` | All types | Cumulative miles, entered to 1/1000. Optional where the type allows. |
| `instruction` | All types | What entrants read, with bold and italic markup. |
| `general` | All types | Organizer-only notes, and labels for `<LABEL>` references. Never printed for entrants. The TSD general field, the group drive label and photo-rally's note are all this field. |
| `speed`, `pause`, `suffix` | TSD rally | As today. |

Column positions stay as they are, so no saved route changes:

| Route type | Line layout |
| --- | --- |
| TSD rally | `mileage \| instruction \| speed \| pause \| suffix \| general` (unchanged) |
| Group drive | `mileage \| instruction \| general` (unchanged: `drive.py` already stores its third field as `general`) |
| Live types | `mileage \| instruction \| general`, plus `[STOPS]` |

- **One row model in code.** Each type lists its columns; the parser maps them onto one row with the common fields plus an `extra` dict for the type's own.
- **New type fields go after `general`,** so every type except TSD shares its first three columns.
- **Copy as another type:** a **Copy as…** action in the library saves a new route and lists anything dropped before saving. TSD speeds, pauses and suffixes are dropped; out points and checkpoints become `NOTE` lines so the route still reads in order. Copying to TSD leaves speeds blank, shown as warnings until filled in.
- **Stops follow the same rule:** only the options differ by kind. `[STOPS]` carries over between live types where the kind fits.

## Phase 1 decisions

| Decision | Settled Nov 30, 2026 |
| --- | --- |
| Event status | Superseded on Dec 1, 2026 by [Event stages and access](#event-stages-and-access): draft, open, active, closed (and cancelled), with a live phase of viewing, running or scoring while active. |
| Positions and photos | `[STOPS]` text holds each stop's key, kind, options and text. Captured positions and photos go in `stop_positions`, copied forward to each new version. A capture session in the field becomes one new version when the organizer taps **Save version**. Photos are files named by content hash, so versions share them. |
| Pin corrections | Stored on the event, so results re-score at once. The organizer can copy a correction into the route as a new version. |
| Helpers | Can see the live board and do manual check-ins at staffed stops. Can't edit teams or scoring. From Dec 1, 2026 they see an event's route, photos and board only once it is active (see [Event stages and access](#event-stages-and-access)). |
| Units | Stored in meters, as GPS reports them. Shown in feet and miles by default, with metric as an event setting that each phone can also switch for itself. |
| Login throttle | photo-rally's `throttle.py` moves into Car Rallys sign-in. |
| HTTPS | Both apps already run over HTTPS on GoDaddy, which phone GPS and service workers need. |

## Event stages and access

Decided Dec 1, 2026. The event page tried to serve setup and running at once, with two statuses to keep in step (`events.status` and `live_status`). An event now moves through four stages, and the page shows what matters at each one.

| Stage | Who sees it | Teams | What can change | The event page leads with |
| --- | --- | --- | --- | --- |
| **Draft** | The event's organizers and the club's admins | Can't join | Everything | Event details (with distance units), route, scoring rules, print list; **Open the event** |
| **Open** | Also helpers: name, date and teams only | Added by organizers or self sign-up. Phones join and see only the name and date. **Pre-run** teams also see the route and photos and can mark, shown as Test. | Everything; changing the route clears test marks | Teams, live settings, then the setup sections folded; **Make active…** |
| **Active** | Helpers: everything they need (board, check-ins by hand, photos, printing) | Every team sees the route and photos. Joining and self sign-up go on. | Teams, live settings, print copies, scoring rules and pin corrections. Details, route and print list are locked. | The live phase (Viewing, Running, Scoring), live board, results, teams; **Close the event** |
| **Closed** | Organizers and helpers; teams see final results | Results only | Nothing | Results, print downloads, **Copy to a new event** |

**Live phase.** Only an active event has one: *viewing* (teams join and look; nothing is recorded), *running* (marking is on) and *scoring* (marking is off while results are checked). It replaces `live_status`: its *closed* is now Draft or Open, and *final* is now Closed, when teams see results.

**Pre-run teams.** A team can be given pre-run permission while the event is open, so organizers can prove the course. Their marks appear as Test on the live board and results. **Make active** asks whether to delete the test teams and their marks (the default) or keep the teams and delete their marks. A team without permission that joins early sees only the event's name and date: no route, no photos, no stops.

**Number of cars.** For live events it follows the number of teams, so print copies follow as teams sign up. TSD and group drive events keep the number they're given.

**Going back.** One step at a time, confirmed and logged:

- Open to Draft, only while no team's phone has joined (otherwise codes would stop working unnoticed).
- Active to Open, only while no team has a real (non-test) mark.
- Closed to Active (scoring), to fix a result; teams stop seeing results until it is closed again.

**Copy to a new event** makes a new draft from any event, with the same route, rules and print list and no teams.

**Printed-only events** (TSD, group drive) use the same stages without the live parts. **Cancelled** can be chosen from Draft, Open or Active. Existing events map as draft to Draft, scheduled to Open, done to Closed, and cancelled to Cancelled.

### Who sees what

Fairness matters: helpers and club organizers may also enter the event, so nobody gets the route or the photo spots early by holding a role.

| Who | Draft | Open | Active | Closed |
| --- | --- | --- | --- | --- |
| Event organizers, club admins | Everything | Everything | Everything | Everything, read-only |
| Helpers | Not listed | Name, date, teams | Board, check-ins by hand, photos, printing | Results, printing |
| Pre-run teams | Can't join | Route, photos, marking (Test) | As other teams | Results |
| Other teams | Can't join | Name and date | Route and photos; marking while running | Results |
| Route editors | The route, as today | The route | The route | The route |

**The event holds its route back.** While an event is open or active, its route's instructions, photos and stops are shown only to the route's editors and the event's organizers, whatever the route's visibility says. Once the event closes, the route's own visibility applies again, as *Public after the event* does today. This stops a "club" route showing its instructions to every member, and a helper reading the participant sheet early. An event's organizers can always read the route their event uses, even when they aren't its editors.

**Club organizers.** They keep their automatic edit access to every route the club owns, and with it every event's stops and photos (decided Dec 1, 2026). Club organizers are trusted more than club members and helpers. The hold-back above covers everyone else.

## Sharing and packages

Hidden content is filtered by who is looking, in one function, rather than removed for good, so routes and events stay easy to share:

- **Entrant view:** public pages, share links, participant sheets and downloads leave out `[STOPS]`, positions and answers. Photo rally photos appear only while the event is open to teams.
- **Organizer view:** everything, for route managers and the event's organizers.
- **Event package (later):** the organizer view written to one file (route text, stops and positions as JSON, photos, event settings) that another club can import.

Every download and share path gets a test that hidden content stays out of the entrant view.

## Pull requests for Phase 1

1. This design doc and the mock-up screenshots.
2. Common row model and `[STOPS]`: parsing, the viewer filter with a test for every download and share path, and **Copy as…** with `NOTE` lines.
3. Live tables and teams: `live_status`, team codes and cards, self sign-up, the login throttle.
4. Phone run page: offline pages, the mark queue and GPS sampling, ported from photo-rally.
5. Photo rally plug-in: stop editor, organizer capture on the phone, scoring and results, with photo-rally's tests ported.
6. Live board, then a test photo rally with a few cars. The board places teams where they last marked; continuous positions come with automatic check-ins (Phase 3).
7. Event stages and access (added Dec 1, 2026): draft, open, active and closed, pre-run teams, the route hold-back, and the tutorial's photo rally and events guides.

## Hosting, privacy and risks

| Risk | Mitigation |
| --- | --- |
| Shared hosting load (40 cars posting a fix every 15 s is about 3 writes a second) | SQLite in WAL mode, tiny fix posts, and a 60-car load test before the first automatic check-in event. |
| No WebSockets on GoDaddy | The live board and phones poll every 10 to 15 s; a fix post's reply carries any new award. |
| Dead zones | The offline queue, a visible "waiting to send" count, and QR or staff fallbacks at stops in known dead zones. |
| Phone sleeps | Screen wake lock, a "keep this screen on" note, and an organizer override with the reason logged. |
| Cheating | Server-side decisions, the accuracy rule, implausible-speed checks, and the breadcrumb log. A club event needs deterrence, not proof. |
| Location privacy | Positions recorded only between `live_from` and `live_until`, stated when joining, and deleted 30 days after the event (a setting). |
| Hidden stops leak | The single viewer filter, tested on every output. |

## Stop editors

Designed Dec 2, 2026, before Phase 3, so poker runs and course markers build on it instead of on hand-typed lines. Supersedes the note "Planned: a spot editor for each type" (Dec 1).

**Decided (Dec 2, 2026):**

- **Stops move out of the route text into a table.** `[STOPS]` text stays as an import and export format.
- **A page per route type:** a Questions editor for Q&A rallies and a rebuilt Photo spots editor now; card stops and markers get their own in Phase 3. They share their parts.
- **Phone first.** Most stop data is entered on the route: a photo spot's position, a poker stop, and the facts a question's answer depends on, which are best checked standing in front of them. The editors are built for a phone in one hand, and work without signal.
- **A QR code on draft printouts** opens the stop editor for that route on a phone.

Confirmed Dec 2, 2026:

- **Saving:** edits are drafts until **Save version**, as the Photo spots page works today.
- **Placement** is picked from the route's instructions, and a label is added to the line if it has none.
- **Keys** (Q3, P2) never change, and a deleted stop's key can be used again (see Keys below).
- **Reference photos** will be tried on the teams' results after the event.
- **Two people editing the same stop** is for them to sort out: the last change sent wins.

### Why a table

The text was a shortcut: stops got versioning, copying and export for free, with no form to build. It costs more as the editors arrive.

- **A stop is already split.** Captured positions and photos live in `stop_positions`, not the text.
- **Fragile syntax.** Rules like "`ans=` must come last" and `|` meaning two things exist only because stops are typed.
- **Leaks.** Organizer-only data inside the route text has to be stripped from every page and download; a table is private by default.
- **Clumsy round trip.** A form writing text lines has to preserve comments and hand edits.

### Storage

| Table | Key columns | Notes |
| --- | --- | --- |
| `route_stops` | `route_version_id`, `stop_key`, `kind`, `seq`, `place`, `options_json`, `title`, `details`, `lat`, `lon`, `accuracy_m`, `samples`, `spread_m`, `adj_lat`, `adj_lon`, `photo`, `ref_photo`, `note` | One row per stop per route version, copied forward to each new version, replacing `stop_positions`. `seq` is the order teams see. `place` is where, as a `[STOPS]` line has it (blank, a position, a mileage, `@LABEL +0.40`, `qr`), so a placement keeps its label. `options_json` holds the type's own fields: a question's kind, points, accepted answers, tolerance and choices; a card stop's radius and shown or hidden; a marker's points and branch. |
| `stop_drafts` (reshaped) | `route_id`, `stop_key`, the same columns, `deleted`, `updated_by`, `updated_at` | Unsaved edits to whole stops (new, changed, deleted, moved). **Save version** applies them all as one new version. |

- **Versions:** an event stays pinned to its route version, and so to that version's stops. Answers, marks, rulings and pin corrections keep referring to stops by key, as now.
- **Reading stops:** every page that reads stops (the team's phone, scoring, grading, results, the board) reads the rows of the event's version instead of parsing text.
- **Instruction numbers:** "Near instruction 5" is still worked out from the version's route lines, by the label in `place`.

As built (step 2, `stopstore.py`):

- `stops.parse_lines()` reads lines and marks the ones with a mistake. `stops.resolve()` places stops on the route. `to_line()` writes a stop back out. `options_of()` and `stop_from()` turn a stop into a row and back.
- `stopstore.stops_of(version)` is what every page reads: the phone, scoring, grading, results, the board and the Photo spots page.
- Saving the route text merges any `[STOPS]` section by key. A message lists what was added and updated, and any line that couldn't be read stays in the text under `[STOPS]`, with its error shown. The editor says how many stops the route keeps apart from its text.
- Copy, **Copy as…**, restoring a version and changing a route's type copy the rows. **Copy as…** and a type change re-kind or drop stops as the text conversion did, and list what happened.
- Drafts are whole stops (`stop_drafts` gained the definition columns and `deleted`).
- `stop_positions` is kept, unused, for one release.
- **Checked:** the screenshots' demo database (a photo rally and a Q&A rally, with captures, marks, answers and rulings) was built with the old code, then converted. 65 pages (every team's questions and spots, results, result CSVs, the Photo spots page) were identical before and after.

### `[STOPS]` text: import and export

- **Export** (route text, for the route's editors only) writes a `[STOPS]` section from the rows, in today's format, so a route file is still a complete backup.
- **Import:** a route file or pasted text with a `[STOPS]` section is read as today and merged by key into the new version. Listed stops are added or updated, and stops not listed are kept; delete a stop in the editor. Lines that don't read are listed as errors, as now.
- **Route text editor:** it no longer shows the section. In its place is a line such as "6 questions: edit them in the Questions editor".
- **Not stored:** the anonymous editor and the examples still read `[STOPS]` for help and previews, and store nothing.
- **Copy and Copy as…** copy the rows (for **Copy as…**, those whose kind the new type uses).
- **Safety net:** `stops.strip()` stays, for any text that still carries a section.

### Converting existing routes

Done once, when the app starts:

- Each route version with a `[STOPS]` section becomes rows, with its `stop_positions`, and the section is removed from that version's text.
- The original text is kept in `route_versions.text_before_stops` for one release, in case anything needs checking.
- Photo spot drafts become stop drafts.
- A test checks that every converted route gives the same stops as parsing its old text did.

### The editors

One page per route type, built from shared parts:

- **Questions** (Q&A rallies): `/routes/<id>/questions`.
- **Photo spots**: `/routes/<id>/photo-spots`, rebuilt.
- **Card stops and markers**: Phase 3.

Each page lists the type's stops in order. The shared parts are:

- **The list:** drag ⋮⋮ to reorder, with **Move up** and **Move down** in each stop's menu for keyboards and screen readers.
- **Adding a stop**, and a sticky save bar with **Save version** and **Discard**.
- **The instruction picker.**
- **GPS capture:** the photo spot page's sampling, `gps.js`.
- **Photo capture:** shrunk on the phone, with EXIF data removed.
- **The offline queue.**

**Phone first.**

- One column, targets at least 44 px, number keyboards for numbers, and **Save** and **Save & add next** within thumb reach.
- On a computer, the list and the form sit side by side (mock-up 25).

**Questions editor** (mock-ups 20 to 22, 25). Each question card shows its number, question, key, where it is, its kind, its points, and its answers or "graded by hand". A question opens to a form:

- **Question** text.
- **Kind of answer:** Text, Number, Choice or Photo, as buttons. The fields below change with it:
  - **Text:** accepted answers as chips, any number of them; none means every answer is graded by hand.
  - **Number:** the right answer and "give or take", with a live note such as "1886 to 1888 score by themselves".
  - **Choice:** the choices, one per row, with the right one ticked.
  - **Photo:** no answer; every photo is graded.
- **Points:** a − / + stepper (1 by default).
- **Near:** opens the instruction picker (below).
- **At the location** (optional):
  - a **reference photo** (organizers only: the sign, the barn), shown beside the answers when grading;
  - a **captured spot** (position and accuracy). The Q&A rally doesn't use it yet. Later types can unlock a question when a team gets there, or show questions on a map.
- **Delete this question** (a draft until **Save version**, like any change).

The editor checks what the parser checks today, beside the field, as you type. For example: a choice question needs its right answer among the choices, and "give or take" is only for numbers.

**Instruction picker** (mock-up 22). A sheet listing the route's instructions:

- Each row shows the instruction's number, mileage and text, and any label. **Anywhere on the route** is at the top, and the list can be searched.
- Picking a line that has a label uses it. Picking one without a label adds the stop's key (for example `Q3`) to that line's label field when the version is saved, so the route text changes in the same version.
- If a later edit to the route text removes the label, the stop shows **Needs a place** until it's picked again.
- Mileage and offset placement (`@C1 +0.40`) stay in the table for Phase 3's card stops.

**Photo spots editor** (mock-up 23). The same parts with the photo rally's fields:

- name and description;
- the photo (**Retake** or **Choose…**);
- the position, captured standing at the spot (**Capture again**);
- the pin, dragged on a small map (scoring uses it; the capture is kept);
- where exactly to stop (organizers only);
- **Save & next spot** for working down the route.

Spots can now be added, removed and reordered here too. Teams still get them in their own random order.

### Saving: drafts and versions

- **Drafts:** every **Save** stores a draft of that stop on the server. The draft belongs to the route and is shared by its editors, so a phone on the road and a computer at home see the same changes. New, changed, moved and deleted stops are all drafts.
- **On the list:** changed stops are tinted and tagged **New** or **Changed**, and the save bar counts them.
- **Save version** makes one new route version: the current route text (plus any labels added by placement) with the drafts applied to its stops. **Discard** drops them. A day in the field becomes one version, not one per stop.
- **Two editors at once:** the last save of a stop wins. The save bar says when and where the changes were made.
- **Route text edited while drafts wait:** the drafts apply to the newest version by key, as photo spot drafts do now.
- **Events:** an event keeps its pinned version. Its organizers switch it to the new version as today, which clears pre-run teams' test results.

**Keys.** A new stop gets the next free key of its type (Q7, P9), shown small on the card and the form. A key never changes. Teams see stops numbered by their order.

**Reusing keys** (decided Dec 2, 2026). A deleted stop's key can be used again: a new question takes the lowest free key, so deleting Q3 and adding a replacement gives it Q3. This happens mostly during pre-runs (a question replaced by a workable one) or when an event is re-run or copied, which starts over anyway.

An event is pinned to one version, so its answers and marks always mean that version's stop. What isn't pinned is the data kept on the event by key: organizers' rulings (`qa_rulings`) and corrected pins (`event_stop_overrides`). So each stop also has a hidden `uid`, kept as it's copied forward and edited, and new when the stop is new. When an event switches to another version, rulings and corrected pins are cleared for any key whose `uid` differs, which covers a key reused for a different stop. Pre-run teams' test results are cleared on a switch anyway.

### As built: the Questions editor (step 3)

- **The page.** `/routes/<id>/questions`, linked from the route page and the event page for a Q&A rally (`stop_editor.py`, `templates/questions.html`, `static/stop-editor.js` and `.css`). On a phone, it shows the list, or one question's form. On a computer, the list and the form sit side by side.
- **The form**, as in mock-ups 20 to 22:
  - the kind of answer (Text, Number, Choice, Photo), each with only its own fields;
  - answer and choice rows, with **+ Another** and ×;
  - a live note for numbers ("1885 to 1889 score by themselves");
  - the points stepper;
  - the instruction picker, with search;
  - **At the location:** a reference photo (made smaller on the phone) and a spot (10 seconds of GPS, the best fixes kept).
- **Checking.** Plain-language checks run first, such as "Tick the right choice." Then the question is written as a `[STOPS]` line and read back, so a question made here and one typed in the route text follow the same rules. A form with a mistake keeps what was typed.
- **Moving a question.** Dragging the ⋮⋮ grip works with touch or a mouse, and **↑ ↓** buttons work with keyboards. A move changes only the moved question: it gets an order number between its new neighbours', and **Save version** numbers them 1, 2, 3 again.
- **Placement.** Picking a line with a label of its own uses that label. Picking one without a label stores `@Q6` plus the line's number until **Save version**, which adds `Q6` to that line's label field, in the same new version.
- **Reference photos.** Organizers see them on the grading page and the board's pop-up. Teams see them on their results once the results are out ("See the answer's photo"). Helpers never see them. They're stored like spot photos (`instance/photos`), and checked by `positions.can_view_ref_photo`.
- **Saving.** One **Save version** is shared by every stop editor (`/routes/<id>/stops/save`, `stopstore.save_version`). The Photo spots page uses it too.

### As built: the Photo spots editor (step 4)

- **The page.** `/routes/<id>/photo-spots` keeps its address and now works like the Questions page. The list and the save bar are shared templates (`_stop_list.html`, `_stop_savebar.html`). On a phone it shows the list or one spot; on a computer, side by side.
- **Spots can be added, renamed, described, moved and deleted** here, not just captured. **+ Add a photo spot** takes the lowest free key (P5). A spot's card shows its photo and "Captured · ±15 ft · 8 readings · pin adjusted", "Position typed in the route text" or "Not captured".
- **The form**, as in mock-up 23:
  - name and description;
  - the photo (**Take photo** / **Choose…**, made smaller on the phone);
  - **Position:** a summary box with **Capture here** or **Capture again** (15 to 60 seconds of GPS);
  - **Or type it:** latitude and longitude, always shown. A pair pasted into Latitude as a map copies it ("38.7421, -120.7987") is split, and typing by hand clears the old capture's accuracy and readings. Cards then say "Position typed in";
  - the map, with the adjusted pin's latitude and longitude, **Adjust pin** and **Clear pin**;
  - the capture details (accuracy, scatter, readings), folded away;
  - where exactly to stop;
  - **Save** and **Save & next spot**, which goes down the list and then on to a new spot.
- **Checking:** the capture script (`photo-spot.js`) is unchanged apart from updating the summary box. A spot's name is checked, then the spot is read back through the `[STOPS]` rules, as questions are.

### Working without signal

The roads that need checking are often where there's no signal.

- Once opened, the editor page stays saved on the phone, like the teams' pages.
- **Save** while offline keeps the change on the phone (photos in IndexedDB), and the save bar says "3 saved on this phone". The changes are sent as drafts when there's signal.
- **Save version** needs signal, and waits until everything on the phone is sent.
- Only someone signed in can save. If the sign-in has ended while offline, the changes wait on the phone until the editor signs in again.

### Getting to the editor from a phone

- **QR code on draft printouts** (mock-up 24). The code opens that route's stop editor (Questions or Photo spots), with "Edit questions on your phone" beside it. It's printed on:
  - the driver and measure sheets printed with **Draft** on, from the route page or the editor;
  - an event's print list while the event is a draft.

  It's never printed on non-draft sheets, in share links, or in the anonymous editor. The code is only the page's address: it doesn't give anyone access. A phone that isn't signed in signs in first, and only the route's editors get in.
- **Open on your phone:** a QR code on the editor page on a computer (mock-up 25).

### As built: working without signal and the QR codes (step 5)

**Without signal** (`static/editor-sw.js`, a service worker served at `/routes/editor-sw.js` with scope `/routes/`; `static/editor-offline.js` on the editor pages):

- **Keeping the pages.** Opening a route's Questions or Photo spots page with signal keeps that page, every stop's page, the new-stop page, the app files, the spot photos and the map library on the phone. Editor pages are fetched network first, so they're fresh with signal.
- **Saving without signal.** A Save, Delete or move that can't reach the server (no network, or no answer in 45 seconds) is kept on the phone, photos included (IndexedDB). The page then goes back to the list, or on to the next stop for **Save & next**. A newer save of the same stop replaces one still waiting.
- **On the list.** A box says "3 changes saved on this phone. They're sent when there's signal", and each such stop is tagged **On this phone**. The list itself shows the change once it's sent.
- **Sending.** Kept changes are sent in order when the page opens with signal and when the phone comes back online. The list then reloads to show the drafts.
  - A change the server refuses (a mistake the phone couldn't check) is dropped and named with the server's reason.
  - If the sign-in has ended, the changes wait and the box asks the organizer to sign in.
- **Save version needs signal.** Offline, the list says so and keeps everything. With changes still on the phone, they're sent first, then the version is saved.
- Every other page under `/routes/` goes straight to the network.
- **Checked in Chrome, offline:**
  - changed a question;
  - added one with **Save & add next**;
  - moved one;
  - gave a photo spot a new photo and a typed position, with **Save & next spot**;
  - tried **Save version**.

  The server had nothing until the phone came back online; then all four became drafts, the photo included.

**QR codes** (`stop_editor.editor_qr`, drawn by `qr.py` on the page and in the PDF):

- **On draft sheets.** A **QR code to edit the questions (or photo spots) on a phone** option prints the code in the sheet's header, beside any logo, with "Edit questions on your phone" under it. The option is:
  - on by default in the route editor (next to "Print Draft under the title");
  - off by default on the route page's print form;
  - always on for an event's print list while the event is a draft.

  It's added only when whoever is printing may edit the route, so share links, helpers and anyone signed out never get it.
- **Open on your phone:** the editor pages show the code at the top right on a computer (not on a phone).
- The code is the page's address (`RALLY_PUBLIC_URL`, or the request's): the phone signs in, and only the route's editors get in.

### Build order

1. This design and the mock-ups.
2. **The table and the conversion:** `route_stops` and the reshaped drafts, copying forward, every reader moved to the rows, `[STOPS]` import and export, Copy and Copy as…, and the route text editor's change. No new pages yet, and every test passes on the rows.
3. **The shared editor parts and the Questions editor.** Built; see below.
4. **The Photo spots editor**, rebuilt on them. Built; see below.
5. **Working without signal, and the QR codes** on draft sheets and the editor page. Built; see below.
6. **The tutorials' Q&A and photo rally guides,** their screenshots, and the docs. Built: both guides now lead with the editors (a new step 3, "at the places themselves", in each). The `[STOPS]` lines are in a fold-out, "Typing ... as [STOPS] lines instead".

### Open questions

- [x] **Reference photos:** kept with the route and copied forward, like spot photos. Decided Dec 2: try showing them on the teams' results after the event.
- [x] **Drafts from a phone without signal:** last sent wins (decided Dec 2: editing the same stop at once is for the people to sort out).
- [x] **Reusing a deleted stop's key:** allowed (decided Dec 2); see Keys above.

## Phase 3: poker runs and automatic check-ins

Designed Dec 2, 2026. A poker run is a drive where each team collects a card at each **card stop**; the best poker hand wins. It's the first type that needs **automatic check-ins**: noticing that a moving car passed a point, with no one pressing anything.

**Decided (Dec 2, 2026):**

- **The deck:** the organizer chooses per event. A **shared shoe** is the default: every team draws from the same shuffled decks, as at a real table. The other choice is a **fresh deck per team**.
- **Getting a card:** all three ways, chosen per stop:
  - **automatic**, as the car passes;
  - **I'm here**, which the team taps when stopped at the stop, like a photo rally's Mark;
  - **staffed**, where a helper at the stop deals the card, or the team scans the stop's QR code.
- **Showing cards:** the organizer chooses per event. **Face up** (the default) shows each card as it's dealt. **Face down** shows only how many cards a team has, and the hands are turned over when the results are published.
- **Hosting:** stay on GoDaddy. Phones poll and post small batches, SQLite runs in WAL mode, and a 60-car load test comes before the first real event.
- **Missed stops (Dec 2):** filled in at the finish, so a team isn't penalized for poor GPS or a phone problem. A team that skips several stops, or gives up, isn't filled in automatically: that's up to the organizer.
- **Exact ties (Dec 2):** a **draw-off**. Each tied team draws a card, the highest wins, and teams still level draw again.

### Card stops

A poker run route is a group drive plus card stops. Card stops are kept in `route_stops` (`kind = card`) and edited on a **Card stops** page, built from the stop editors' shared parts (mock-up 26). Each card stop has:

- **Name** (for the team's list and the board) and an optional **description** (what to look for).
- **How the card is got:** Automatic, I'm here, or Staffed (`how=auto|mark|staff` on a `[STOPS]` line).
- **Shown or hidden.** A shown stop is listed on the team's phone with its name and where it is. A hidden stop appears only once the card is dealt. A hidden stop must be automatic or staffed, since a team can't tap "I'm here" at a stop it doesn't know about.
- **Where:** captured standing at the stop (**Capture here**), typed or pasted, or dragged on the map, as for photo spots. Automatic and I'm here stops need a position. A staffed stop doesn't: the helper is there.
- **Radius:** how close counts, 150 ft (46 m) by default, from 50 to 500 ft.

A `[STOPS]` line: `C1 | card | 38.9312,-121.0587 | shown how=auto r=150ft | Old mill | The red sign by the water wheel`.

### Automatic check-ins

The server decides every check-in. Stop positions never reach the phone.

**On the phone** (the team's run page, while the event is running):

- **Collecting fixes:** `watchPosition` with high accuracy. A fix is kept every 20 m or 5 s, whichever comes first, with its time, accuracy, speed and heading.
- **Sending:** kept fixes are sent every 15 s in one small post, through the run page's offline queue. Without signal they wait on the phone and go later, and the server judges them by their own time.
- **Staying on:** a browser only gets location while the page is on screen. The run page asks for a screen wake lock and shows a bar: "Tracking on · keep this screen on". If the page is hidden, the bar says tracking paused, and the board flags the team after 5 minutes without fixes.
- **Privacy:** fixes are sent only while the event is running and only between the event's live times, and the phone says so when the team joins. They're deleted a set number of days after the event closes (Live settings, 30 by default, as for proof photos).

**On the server** (`checkins_auto.py`):

- **Breadcrumbs:** fixes are stored in `positions` (`event_id`, `team_id`, `at`, `lat`, `lon`, `accuracy_m`, `speed`, `heading`, `client_uuid`).
- **Closest approach.** A car at 50 mph covers 110 m in 5 s, so a fix may never land inside a 46 m radius even though the car drove right past. So the server checks the **line between each pair of consecutive fixes** and finds the closest point on it to each automatic stop the team hasn't been dealt at.
- **When a pass counts:**
  - the closest point is within the radius;
  - the two fixes are at most 60 s apart;
  - their accuracy is no worse than the radius (or 30 m, whichever is larger).

  The check-in's time and position are those of the closest point, interpolated.
- **Repeats:** a pass counts once per team per stop, and later passes do nothing. Fixes that arrive late are slotted in by time, and each pair is checked once.
- **Implausible fixes:** a jump that would need more than 150 mph is ignored, and logged for the organizer.
- **Load:** 60 cars posting every 15 s is 4 posts a second, each a few rows. Only automatic stops near the latest fixes are checked: a cheap distance test first, then the line test.

**I'm here** uses the photo rally's Mark (8 s of fixes, the median, refused if the car is moving), counting it if it's within the stop's radius. **Staffed**: a helper opens the event's **Staffed stops** page on their phone, picks the stop, and taps the team (mock-up 30). A team can also scan the stop's printed QR code. Its token names the stop, and the scan is accepted only while the event is running.

Every check-in is kept in `checkins` with its `source` (`auto`, `mark`, `staff` or `qr`), and organizers can deal by hand from the live board, with a reason.

### Dealing

- **Shared shoe (default).**
  - The shoe holds enough decks for every team at every stop: decks = ⌈teams × card stops ÷ 52⌉, at least 1, with the organizer able to set more.
  - It's shuffled with a cryptographically random shuffle when the event goes active, and kept on the server (`poker_shoe`: `event_id`, `seq`, `card`, `dealt_to`, `dealt_at`).
  - A deal takes the next card inside one write transaction, so two teams can't get the same card at the same moment.
  - If the shoe runs out (teams added late), a freshly shuffled deck is added and the board says so.
- **Fresh deck per team.** Each team's deck is shuffled on its first deal. A team never gets the same card twice.
- **What a card is:** rank and suit (`QH`, `10S`), stored as the check-in's award (`awards`: `checkin_id`, `value_json`, `points`).
- **Pre-run teams** deal from a separate test shoe, so testing never uses up the event's cards. Clearing test results clears their cards.
- **Missed stops.**
  - **Finishing:** a team has finished when it's dealt at the route's last card stop, or an organizer marks it finished on the board.
  - **Filled in automatically:** when a team finishes, each earlier card stop it has no card for is a missed stop. If it has missed no more than the event's allowance (Live settings, **1** by default, 0 turns it off), those cards are dealt then and there, from the shoe as usual. They're marked "filled in at the finish" (check-in `source = finish`) on the board and the results.
  - **Up to the organizer:** a team over the allowance, or one that never finishes, gets nothing automatically. The board flags it ("Missed 2 stops") with **Deal missed cards…**, which deals all or some of them with a reason.
  - **Evidence for the decision:** beside each missed automatic stop the board shows what the track says: how close the car came ("track passed 400 ft away"), or "no fixes nearby" for a dead zone or a phone that was off.
  - Missed stops are any kind: shown or hidden, automatic, I'm here or staffed.
- **Later, not in the first version:** wild cards, buying an extra card, and discarding and redrawing at the finish. They're event settings, added when someone asks for them.

### Hands and results

- **The best five:** with five or more cards, the best five count, so a sixth stop gives a better chance. With fewer than five, the hand is what it is: a pair still beats a high card.
- **Ranking:** the standard order, high card up to straight flush. With more than one deck, **five of a kind** ranks above a straight flush. A tie is broken by kickers. Suits never break a tie, so hands that are exactly equal (the same five ranks) tie.
- **Draw-off (the default for exact ties).**
  - The results page marks the tie ("4=") and shows a **Draw-off** box. Each tap of **Draw round N** deals one card to every team still tied, from a freshly shuffled draw-off deck kept apart from the shoe, so it works the same with either deck choice and doesn't change the shoe's count.
  - The highest rank wins (ace high; suits don't count). Teams that drew the same top rank draw again, and so on. A tie of three or more is drawn until every team has its own place.
  - One round per tap lets it be run at the awards. The tied teams' phones show their draw-off cards as they're dealt.
  - **Set the order by hand** is there for an organizer who'd rather use a real deck at the awards; it's logged.
  - The draw is kept (`tiebreaks`: `event_id`, `round`, `team_id`, `card`) and shown under the places ("Draw-off: K♠ beat 4♥, after 9♣ and 9♥"). Publishing with a tie not yet drawn asks first.
  - **Share the place** is the other choice in Live settings.
- **Results:** results and the team's phone show each hand with its cards, its name ("Full house, queens over sevens") and its place. Face-down events show the hands only once the results are published.

### Screens (mock-ups 26 to 33)

- **26. Card stop editor (phone).** Name and description, the three-way **How** control, **Shown on the team's list** as a switch, the radius, and the position capture and map shared with photo spots.
- **27. Team phone, running.** The tracking bar ("Tracking on · keep this screen on"). The hand so far (face up) with its name ("Pair of queens"). The shown stops (with **I'm here** where that's how), and "2 hidden stops along the way".
- **28. Card dealt.** A full-screen card for a few seconds: "Old mill: queen of hearts". Then back to the hand.
- **29. Face-down event.** Card backs, "3 cards so far · turned over at the finish".
- **30. Staffed stop (helper's phone).** The stop's name, then the teams by car number, each with **Deal**, or ✓ and the card already dealt.
- **31. Live board, poker run.** The map with each team's last position and the stops. Each team row shows its cards and best hand. A team not heard from for 5 minutes is flagged. A finished team over the missed-stop allowance is flagged with what its track shows and **Deal missed cards…**.
- **32. Results, poker run.** Ranked hands with their cards and names. An exact tie for 4th mid draw-off: both drew a 9, with **Draw round 2** and **Set the order by hand**.
- **33. Poker rules (event page, Live settings).**
  - **Deck:** shared shoe (decks: auto or a number) or a fresh deck per team.
  - **Cards:** face up as dealt, or face down until the finish.
  - **Missed stops:** fill in automatically at the finish, up to N stops (1).
  - **Exact ties:** draw-off, or share the place.
  - **Positions:** keep for N days.

### As built: card stops (step 2)

Built Dec 2, 2026. Poker runs stay in preview (`RALLY_PREVIEW_TYPES=poker`) until dealing and results are built.

- **`[STOPS]` lines:** `how=auto|mark|staff` (auto if left out; a stop placed `qr` or `code` is staffed), and a description after the name, as for photo spots. A hidden stop with `how=mark` is refused. A radius left out means 150 ft (`stops.CARD_RADIUS_M`).
- **The Card stops editor** at `/routes/<id>/card-stops` (`poker.py`, `card_stops.html`, `card-stop.js`), on the shared parts:
  - name and description; **How** as a three-way control with a line on what each means; **Shown on the team's list** as a switch; the radius stepper (50 to 500 ft, by 10), drawn as a ring round the pin on the map; a staffed stop hides the radius and says it needs no position.
  - The position fields (capture, typed or pasted, the optional pin, where exactly to stop) moved into `_stop_position.html` and `stop_editor.read_position`, shared with Photo spots; `photo-spot.js` runs without a photo field.
  - The list shows each stop's way, shown or hidden, radius and position ("needs a position" for an automatic or I'm here stop without one); saving such a stop says it still needs one.
- **One table of editors** (`stop_editor.EDITORS`) now drives the route page and event page buttons, the route editor's notes, the QR codes on draft sheets ("Edit card stops") and where Save version returns. The offline service worker keeps the Card stops pages too.

### As built: automatic check-ins (step 3)

Built Dec 3, 2026.

- **The phone** (`static/track.js`, on every run page while the team may check in and the event has automatic stops):
  - keeps a fix every 20 m or 5 s, and posts up to 300 every 15 s to `/team/fixes`, holding them in `localStorage` without signal (they're sent when it returns, or when the page comes back on screen);
  - asks for a screen wake lock, and shows the tracking bar: "Tracking on · keep this screen on", or why it isn't (before or after the live times, location turned off, the event no longer taking positions);
  - collects only between the live times, read as the event date's local time on the phone.
- **Joining** says what's sent, who sees it, and when it's deleted.
- **The server** (`checkins_auto.py`):
  - fixes go into `track_fixes` (not `positions`, which already names the stop positions module), unique on the team and the phone's time, so a resent batch is stored once;
  - a whole batch is placed first, then its new pairs are checked, so a pass can look ahead along the fixes for its closest point; the check-in notes "came within N m";
  - an impossible jump (over 150 mph after allowing for both fixes' accuracy) is flagged; three fixes in a row flagged against one fix means that fix was the bad one, and it's flagged instead;
  - automatic stops are cached per event for a minute.
- **Check-ins** go into `checkins` with `source = 'auto'` and `client_uuid = auto:<team>:<key>`, which is what makes a stop count once per team. Nothing is dealt yet (step 4).
- **Deleting:** fixes go with the proof photos' hourly check, on the same keep days (Live settings), for events closed or cancelled that long ago; a pre-run team's fixes go when its results are cleared. The check-ins themselves stay.
- **Tests** (`tests/test_auto_checkins.py`) drive made-up tracks: a pass at 50 mph with no fix inside the radius, the closest point rather than the first in reach, a batch sent twice, a dead zone, a late batch, a U-turn short of the stop then passing twice, poor accuracy, an impossible jump, a bad first fix, and deleting. A phone in Chrome with simulated GPS and a dead zone past the stop checked in from the batch sent after.

### As built: dealing (step 4)

Built Dec 3, 2026.

- **Hands** (`poker_hands.py`): the best five of any number of cards; five of a kind above a straight flush; ace-low straights; kickers; suits never break a tie; names such as "Full house, aces over nines". Fewer than five cards still compare (a pair beats a high card; more cards, more kickers).
- **The shoe** (`poker_shoe`, `poker_deal.py`) is built and shuffled (`secrets.SystemRandom`) when the event's first card is dealt, rather than when it goes active: the same thing for teams, and it covers pre-run teams' test shoe too. Deck keys: `main`, `test`, `team:<id>`, `test-team:<id>`. A shared shoe starts with the organizer's number of decks or ⌈teams × card stops ÷ 52⌉; an empty one gets one more deck.
- **Dealing** (`poker_deal.deal`) runs in one `BEGIN IMMEDIATE` write: the award (`awards`, unique on team and stop) and the shoe row together. 40 deals from parallel threads gave 40 different cards.
- **Every way of checking in deals:**
  - automatic: each check-in from `checkins_auto.py`, and the fixes reply carries the cards;
  - I'm here: the stop page's Mark button, which deals only within the radius (plus the fix's accuracy, up to 30 m), and otherwise says how far away the team is;
  - staffed: `/events/<id>/staffed/<key>`, a helper's phone page listing the cars with **Deal** (organizers, and helpers once the event is active);
  - the stop's QR code: `/team/qr/<token>`, a printable page of codes at `/events/<id>/stop-codes` (staffed stops, or every card stop). Opening the link shows the stop; the card is dealt on **Get my card**, so a phone that opens links ahead of time deals nothing.
- **Finishing:** a deal at the route's last card stop fills in the missed stops when there are no more than the allowance (`source = finish`). Over it, the phone says the organizers decide; Deal missed cards on the board is step 5.
- **Pre-run:** a pre-run team deals from the test shoe; clearing its results puts its cards back, and drops a test shoe no one holds a card from.
- **The team's phone:** the hand and its name, the card stops (I'm here where that's how, staffed ones marked, hidden ones once dealt), and a full-screen card when one is dealt (`static/poker-hand.js`, asking `/team/hand` every 20 s and reading the fixes and I'm here replies). Face down shows card backs and "3 cards so far" until the event closes. After it closes, the phone shows the hand face up.
- **Poker rules** on the event page: deck (locked once cards are dealt), cards face up or down, missed stops filled in, exact ties; and Keep positions for N days in Live settings.

### As built: results, the board and ties (step 5)

Built Dec 3, 2026.

- **Results** (`poker_results.py`, the Results tab): places, each team's best five and hand, its other cards, and a CSV. Exact ties show as "3=" until settled. The event page's closed summary, the team's phone ("1st place") and the teams' results page (`/team/results`) use the same standings.
- **The draw-off:** each tie gets a box with **Draw round N**: one card each for the teams still tied, from a draw-off deck (`poker_shoe` key `drawoff`) kept apart from the shoe. Highest rank wins, suits don't count; teams still level draw again, so a three-way tie can settle 1st with one card and draw again for 2nd and 3rd. Draws are kept in `tiebreaks` and shown under the hands. **Set the order by hand** numbers the teams instead (and can be cleared). With **Share the place**, ties stay "3=". Closing the event with a tie not drawn off asks first. Tied teams' phones show their draw-off cards.
- **The live board** for poker runs lists the teams like a Q&A rally's: their cards, best hand, when their phone last sent a position, and flags.
  - **No position for 5 minutes** while the event runs (with automatic stops) flags a team, instead of the 20 minutes not seen.
  - **Missed stops to decide:** a team that finished over the missed-stop allowance is flagged, with each missed stop and what its track shows ("track passed 33 ft away", or "no fixes nearby").
  - The map places teams where their phone last sent a position. The shoe's state (decks, cards left) heads the list.
- **Dealing by hand** (`/events/<id>/poker/team/<team>`, from **Deal missed cards…** or **Deal by hand…** on the board, and **Cards…** on the results): every card stop with the card or what the track shows; tick the ones to deal and give a reason, kept with each card.

### As built: load test, tutorial, out of preview (step 6)

Built Dec 3, 2026. **Poker runs are done**: offered like any route type, without `RALLY_PREVIEW_TYPES`.

- **SQLite in WAL mode** (`db.init`), and a 15 s wait for another request's write, as the hosting decision assumed. A host whose file system can't do WAL keeps SQLite's usual journal.
- **Load test** (`tools/load_test.py`): the real app behind an HTTP server, 60 phones joining, driving past five automatic stops at 50 mph a few seconds apart, posting their fixes every 15 s and asking for their hand every 20 s; two organizers polling the board; a helper dealing all 60 at the staffed finish.
  - **At the real load** (threads, Dec 3): 360 of 360 cards, 300 of them automatic, none twice, no errors. Posting fixes took 14 ms at the median, 211 ms at the 95th percentile, 712 ms at worst; the board 34 ms median.
  - **At 10 times the load** from 4 forked processes sharing the file (as Passenger may run): still 360 of 360, none twice, no errors and no "database is locked"; fixes 224 ms median, 769 ms at the 95th percentile, 1.7 s at worst.
- **Tutorial:** a poker run guide (`/tutorial/poker`, nine steps) with real screenshots from a demo poker run in `tools/screenshots.py` (the shoe and draw-off deck stacked so the pictures don't change), and the example in the editor (`/editor?example=poker`). The screenshot tool now shows phones' tracking bar as a tracking phone shows it.
- The preview setting stays for course marker rallies.

### Build order

1. This design and the mock-ups.
2. **Card stops:** the `poker` route type (in preview), card stop lines (`how=`), and the Card stops editor on the shared parts.
3. **Automatic check-ins:**
   - the phone's fixes, through the offline queue, with the tracking bar and wake lock;
   - `positions`, closest approach on each pair of fixes, and deleting positions after the event;
   - tests with recorded tracks (a pass at 50 mph, a dead zone, a late batch, a wrong-way U-turn).
4. **Dealing:**
   - the shoe and fresh decks, and deals from all three ways of checking in;
   - the team's phone (face up or down), the staffed stops page and stop QR codes;
   - pre-run test shoes;
   - finishing, and filling in missed stops.
5. **Hands, results and the live board** for poker runs, with Deal missed cards and the draw-off.
6. **A 60-car load test** (simulated phones posting fixes), then the poker run tutorial guide and screenshots, and the type out of preview. Done Dec 3, 2026.

### Open questions

- [x] **Missed stops:** decided Dec 2. Filled in at the finish up to an allowance (1); more is up to the organizer. See Dealing.
- [x] **Ties:** decided Dec 2. A draw-off, highest card wins, equal ranks draw again. See Hands and results.

## Phase 4: course marker rallies

Designed Dec 3, 2026. Phase 3's automatic check-ins, stop editors and board carry most of it; this section is what a course marker rally adds. Mock-ups 34 to 39 are listed under Screens below.

### Decided (Dec 3)

- **Scoring:** points per marker. Each marker carries its own points: +5 on course and −3 off course are the defaults, and a marker can have any whole number, including 0 for a marker that only shows a message. The highest total wins.
- **Off course:** the penalty stands. Finding an off-course marker always costs its points, whatever the team does next.
- **Order:** any order. A marker counts whenever the team passes it; order mistakes show up as off-course markers instead.
- **Direction:** optional, per marker. A marker with a direction counts only when the car is travelling within 60° of it; one without counts from any direction.

### How it plays

A course marker rally is the paper course marker rally without the signs. The organizer drives the route and places virtual markers: on-course ones along the right roads, and off-course ones (traps) a little way down the roads a team takes by mistake. Each car keeps the event open on a phone, as in a poker run. When the car passes a marker, the phone shows it full screen: the marker's name as a sign would show it ("CM 7") and its message, if any ("Turn left at the next stop sign"). It doesn't say whether the marker was on or off course, as a paper marker wouldn't. Teams don't see points until the results.

### Markers

- **Always hidden**, and always automatic: no list on the team's phone, no I'm here, no staffed markers.
- **`[STOPS]` lines** keep the format there is: `M7 | marker | 38.9312,-121.0587 | pts=-3 r=120ft dir=85 branch=Mill Rd | CM 7 | Turn left at the next stop sign`. `pts` is the points (+5 if left out), `branch` names the trap a marker belongs to (for the trap report), and `dir` is the direction of travel that counts, in degrees from north (left out: any direction). The text is the name teams see; the description after it is the message.
- **Radius:** 120 ft by default, 50 to 300 ft. Smaller than a card stop's, since a trap is usually close to the right road; closest approach on the line between fixes still catches a car at speed.
- **The Markers editor** (`/routes/<id>/markers`, mock-up 34) is the stop editors' page again, with: the name teams see, the message, **On course / Off course / Message only** (setting +5, −3 or 0, which can then be changed), the points, the trap name for an off-course marker, the radius, the position, and the **direction**:
  - **Any direction** (the default);
  - **Drag the arrow** on the map, or type degrees;
  - **Use my direction of travel:** drive past slowly with the page open, and the phone takes the direction from its GPS course over a few seconds of movement.

  The list shows on-course and off-course markers in different colors, with their points.

### Check-ins

- The same as automatic card stops (Phase 3), with two additions:
  - **Direction:** a pair of fixes counts for a marker with a direction only when the car's travel between them (the bearing from one fix to the next, which a car going 50 mph makes reliable) is within 60° of it.
  - **Points:** the check-in's award holds the marker's points (`awards.points`) and its message (`value_json`).
- **Once per team:** a marker counts once per team (as a card stop does). Passing an off-course marker twice costs its points once.
- **No filling in:** a missed on-course marker isn't filled in at the finish, as a missed card stop is, since missing one is often the team's mistake. The organizer can award it by hand (below), with what the team's track shows beside it.

### The team's phone (mock-ups 35 and 36)

- The tracking bar, as in a poker run.
- **Markers found**, newest first: each one's name, message and time. No points, and nothing about markers not yet found.
- A marker found fills the screen for a few seconds with its name and message, then joins the list.
- After the results are out: the team's total and place, and each marker found with its points.

### Organizers

- **Marker rules** in the event page's scoring section (mock-up 39): **Show points to teams** after the results (default) or as they're found; and **Exact ties**: fewer off-course markers first, then shared (default), or shared.
- **The live board** (mock-up 37): each team's markers found, its total so far (on course and off), and when its phone last sent a position, with the same "no position for 5 minutes" flag. The map shows on-course markers in green and off-course in red.
- **Award by hand** (as Deal by hand): a team's markers, found or not, with what its track shows beside each one not found; tick, give a reason, award. Also **Remove** for a marker found by mistake (a car parked next to a trap at lunch, say), with a reason.
- **Results** (mock-up 38): places by total; each team's on-course found, off-course found and total; a breakdown per team; and the **trap report**: each trap (by branch) with the teams it caught, and each on-course marker with the teams that missed it.

### Screens (mock-ups 34 to 39)

- **34. Phone, marker editor.** Name, message, On course / Off course / Message only, points, trap, radius, direction (arrow on the map, Use my direction of travel), and the position.
- **35. Phone, course marker rally.** The tracking bar and the markers found, newest first.
- **36. Phone, marker found.** The name and message full screen.
- **37. Live board, course marker rally.** Teams with markers found, total and last heard; markers green and red on the map.
- **38. Results, course marker rally.** Places, totals and the trap report.
- **39. Marker rules.**

### As built: markers and the Markers editor (step 2)

Built Dec 3, 2026. Course marker rallies stayed in preview (`RALLY_PREVIEW_TYPES=markers`) until step 5.

- **`[STOPS]` lines:** `dir=` (degrees from north), and the message after the name, as a card stop's description. A marker is +5 unless `pts=` says otherwise, and its radius is 120 ft unless `r=` says otherwise (`stops.MARKER_POINTS`, `MARKER_RADIUS_M`). A marker marked `shown`, or placed `qr`, is refused. A trap name (`branch=`) is one word; the editor turns spaces into hyphens ("Mill Rd" becomes `Mill-Rd`).
- **The Markers editor** at `/routes/<id>/markers` (`markers.py`, `markers.html`, `marker-stop.js`), on the stop editors' parts:
  - name and message; **Kind** (On course, Off course in red, Message only) setting +5, −3 or 0; a points stepper (a sign the other way switches the kind; a message-only marker always saves 0); the trap name, for off-course markers only (an on-course marker drops it);
  - the radius stepper (50 to 300 ft), drawn as a ring;
  - **Direction:** Any, Set (type degrees, or drag the arrow on the map) or **Use my travel**, which averages the phone's course over five readings while it moves (its GPS heading, or the bearing between positions 10 m apart) and then switches to Set for checking. `photo-spot.js` now announces its map and the pin that counts (`spot-pin`), which is what the arrow is drawn from.
  - the list shows each marker's kind, points, trap, radius, direction and position.
- `stop_editor.EDITORS` has the Markers editor, so the route page, the event page's links, the QR codes on draft sheets and Save version all find it, and the offline worker keeps its pages.

### As built: check-ins and the team's phone (step 3)

Built Dec 3, 2026.

- **Finding markers** uses the poker run's automatic check-ins (`checkins_auto.py`): markers are automatic stops, so an event with markers tracks its phones, and closest approach on the segment between fixes decides a pass. A marker with a direction counts only when the car's travel between those two fixes (`bearing`) is within 60° of it (`heading_ok`); a segment under 5 m (stopped or creeping) has no heading to judge, so it doesn't count. Following the fixes to the closest point stops where the heading turns wrong, so a U-turn at a marker doesn't count the way back.
- **Awards** (`markers_play.py`): a marker found becomes an award with its points and its name and message as they were then; each marker counts once per team (the awards table is unique on team and stop).
- **The team's phone:** the home page lists **Markers found**, newest first, each as a small yellow sign with its message and the time the car passed. `marker-found.js` shows a new marker full screen (the sign, its message, and its points when shown) for 8 s or until tapped. It learns of markers from the replies to fixes and by asking `/team/markers` every 30 s (which will also catch markers awarded by hand in step 4). A phone that joins late isn't shown every old marker again.
- **Marker rules** on the event page (Scoring): show points to teams **with the results** (default) or **as they're found**, and exact ties (fewer off-course markers first, then shared; or shared). Points and the running total are hidden from teams until the results are public unless the event shows them as found. Saved to the event settings as `markers`.

### As built: the board, by hand, results and warnings (step 4)

Built Dec 3, 2026.

- **The live board:** for a course marker rally, one row per team: on-course and off-course counts, the total so far, when its phone last sent a position (flagged after 5 minutes without one while running), and each marker found as a small sign (off course underlined in red, message only pale, by hand dashed). The map shows markers green, red or grey. Tiles: teams, phones joined, markers found, off course, no position.
- **A team's markers** (`/events/<id>/markers/team/<team>`, from the board and the results): every marker, found or not, with how it was found, what the track shows for one not found ("track passed 33 ft away") and whether it counts in one direction only. **Award** ticked markers by hand with a reason (a staff check-in), or **Remove** one found by mistake with a reason. A removal is kept (`award_removals`) and shown on the page; the automatic check-in stays, so the marker isn't found again on a later pass. Taking back an award made by hand deletes its check-in. While the event is active, or for a pre-run team while it's open.
- **Results** (`markers_results.html`, CSV, and the teams' page once the event closes): places by total, with on-course and off-course counts and the markers found. Exact ties: fewer off-course markers first, then shared ("fewer off course" shows under a place it decided), or shared. The **trap report** lists each trap (off-course markers grouped by trap name, or a marker on its own) with the cars it caught, and each on-course marker some car missed, with those cars (teams count once their phones joined or they found a marker); markers every car found are listed in one line. A team's markers page, opened from the results, links back to them.
- **Warnings** (`markers_play.overlaps`, `prerun_traps`): in the Markers editor (above the list, and on the form of a marker it names) and in Marker rules on the event page (with a count in the fold's summary):
  - two markers whose rings overlap, unless both have directions more than 120° apart;
  - an off-course marker a pre-run team found, in an event using the route that's open or active. Pre-run finds are cleared when the event goes active, so this warning is for the days before.

### As built: tutorial, screenshots, out of preview (step 5)

Built Dec 4, 2026. Course marker rallies are offered without `RALLY_PREVIEW_TYPES`.

- **Tutorial:** `/tutorial/markers`, nine steps on the **Gold Country Markers** example (`examples.MARKERS`: eight markers, three traps, one message only), listed on the tutorial hub. `/editor?example=markers` opens the example.
- **Screenshots:** `tools/screenshots.py` builds a demo course marker rally with five teams (a clean run, two tied on one wrong road each, one that missed a marker, one whose phone died and got a marker by hand) and takes its pictures. `--only markers` takes just these. As-built pictures 34b to 39b are listed with the mock-ups at the top.
- The join page says "markers are found as you drive past them" for a course marker rally.
- The board's team rows always show the off-course count, so the rows line up.

### Build order

1. **This design and the mock-ups.**
2. **Markers and their editor:** `dir=` in `[STOPS]`, the Markers editor with points, trap, radius and direction (including Use my direction of travel).
3. **Check-ins and the team's phone:** direction on closest approach; points into awards; the markers found list and the full-screen marker; a running total hidden from teams unless the event shows it.
4. **The board, award by hand and remove, results and the trap report.**
   - **Warnings for markers a car can find together** (asked for Dec 3): in the Markers editor's list and on the marker's form, and on the event page beside Marker rules. Two markers whose rings overlap can both be found from one spot. That's a mistake unless their directions rule it out: both set, and more than 120° apart (no direction of travel is within 60° of both). Example: "CM 2 and CM 3 can both be found on one pass. Give them opposite directions or move them apart." Saving still works; it's a warning, not a refusal.
   - **A trap marker that an on-course car can find:** the route has no road shapes, so the editor can't see that a ring reaches across a road. The pre-run catches it instead: if a pre-run team (who drives the course correctly) finds an off-course marker, the event page and the Markers editor warn: "The pre-run found CM 4, an off-course marker. Make its radius smaller or give it a direction." The pre-run team's test finds don't count toward any results.
5. **Tutorial and screenshots**, and course marker rallies out of preview.

### Open questions

- [x] **Ties:** decided Dec 3: fewer off-course markers first, then shared.
- [x] **Message only markers (0 points):** decided Dec 3: kept.

## Phase 5: clue trails (1.1.0, in design)

Designed Dec 4, 2026, and revised Dec 4–5 with the decisions below. Mock-ups 40 to 47 (`sources/clue_mockups.py`).

The club has run these as "hide and seek". Teams start at a place, and the place shows them a clue to the next one. They choose their own roads, and may have to leave the car and walk (through an old cemetery to one headstone, say) to find it. When they find it, the phone tells them about the place and shows the next clue, until the last clue leads to the finish. Places often have some history, and the clue, or what's shown on finding the place, can tell it.

**Decided Dec 5, 2026:**

- **Name:** **Clue trail** (route type key `trail`).
- **Finding a place** is set **per place**: the **We've found it** button, or automatically.
- **Not a race.** Time doesn't count, so nobody hurries through a cemetery. Each place found earns points, and help costs some of them; an event can also have no points at all.
- **Lost?** Any team can be shown the way to the finish at any time. The places it found still count: a team that gives up on the last clue did better than one that gives up on the first.
- **Help costs some points, never all:** a hint −2 and a map −6 on a 10-point place, so a place found with both still earns 2.
- **Order:** rotated by default.

### The route

- Written like a group drive, with `[BEFORE]` (the start: where and when) and `[AFTER]` (the finish: lunch, parking). `[ROUTE]` instructions are optional, since teams find their own way; a route can still have a few (to the start, say).
- The **places** are its stops, in a new **Places** editor (40), phone first like the other stop editors, made to be filled in while walking the course:
  - **Name**, shown to a team once it finds the place ("Eliza Wren's headstone").
  - **Clue to this place**: text, a photo, or both. A place's clue is shown on finding the place before it.
  - **When they find it** (optional): text and a photo about the place and its history.
  - **How it's found**: **We've found it** (the team presses it at the place) or **Automatic** (found as the phone comes within the radius). Automatic suits a place seen from the road; for one found on foot, the button is surer, and the team doesn't have to keep the page open while walking.
  - **Check question** (optional, with the button): asked at the place and answered from something there ("What year was Eliza born?"). It proves the team found the exact spot, which GPS alone can't do in a cemetery.
  - **Hint** (optional), for teams that are stuck.
  - **Points**, 10 unless set.
  - **Radius**, 60 ft by default (20 to 300): on foot, a phone's GPS is good to 15 to 30 ft in the open and worse under trees.
  - **Position**, captured standing there, as for photo spots.
- The **start** and the **finish** are places too, first and last. The start's clue is what teams read when they start; the finish needs none of its own (the last place's clue leads there). Neither earns points.
- `[STOPS]` lines carry the same: `P4 | place | 38.729,-120.798 | r=60ft pts=10 found=button | Eliza Wren's headstone | clue text`, with the rest in further `|` fields.

### On the day (41 to 44)

- A team **starts** at the start: the phone shows its first clue.
- The phone shows one clue at a time (41): the photo, the text, how many places are found and the team's points.
- **We've found it** (a button place): the server checks the phone is within the radius. If the place has a check question, it's asked there (42); a team can answer as often as it likes. Pressed somewhere else, the phone says only "Not here yet", never how far, so it can't be played as hot and cold.
- **Automatic** places are found as the phone comes within the radius, as with course markers, while the page is open.
- **Found** (43): the place's name, its points and its story, then the next clue on the same screen.
- **Stuck?** **Hint** shows the place's hint (−2 points by default), and **Show on a map** shows the place on a map (−6). Both are set per event and can be turned off. Help never takes all of a place's points: with both, a 10-point place still earns 2, and a place worth less keeps at least 1. An organizer can also mark a place found by hand on the board, with a reason.
- **Lost? Show us the way to the finish** (on every clue): shows the finish on a map, with a link to directions. The team's trail ends there: the places it found still count, and the rest stay unfound. The board shows it.
- **Head to the finish at** (optional, a time of day): from then on, every phone shows the way to the finish.
- **Finished** (44): the team's points, its places with when each was found and what it earned, and the help it used.

### Order of places (45)

- **The same** for every team, as listed.
- **Rotated** (the default): each team starts at a different place in the list and goes round, so teams spread out and aren't all hunting the same headstone at once, or following each other.
- **Shuffled**: each team gets its own random order.
- The start and the finish are always first and last, and orders are fixed when the event starts.
- Clues have to work from anywhere when orders differ: "Find where she rests under the great oak", not "From the bridge, go north". The editor says so, and the event page shows each team's order.

### Points and results (47)

- **Points** (the default): each place found earns its points, less any help used on it. Most points wins; exact ties share the place.
- **No points**: just for fun. Results list who found what, with no places.
- Results also show, for each place, how many teams found it, how long it took them on average, and the help it needed. Time doesn't score, but a place that held everyone up is a clue to rewrite.

### The board (46)

One row per team: a dot per place (found, found with help, looking now, or headed to the finish), the place it's looking for, its points, and when its phone was last heard. A team is flagged when it has been on one clue a long time (30 minutes by default) or has asked the way to the finish. The map shows the places and where each phone last was. Positions come from the automatic check-ins' tracking (Phase 3), only while the event runs.

### Without signal

A cemetery or a canyon may have no signal. A team's phone holds only its current clue, so it can't show the next one until the server agrees the place was found. **We've found it** without signal saves the claim with the phone's position and time, and sends it when signal returns, and the next clue appears then. (Sending every clue to the phone at the start would work offline, but would let a team read ahead.) The finish's position is kept on the phone from the start, so **the way to the finish** works without signal.

### As built: the route type and the Places editor (step 2)

Built Dec 4, 2026. Clue trails are in preview (`RALLY_PREVIEW_TYPES=trail`) until step 5.

- **Route type** `trail`, "Clue trail", with `place` stops (`kinds.py`, `stops.py`). A place is 10 points and found with the button unless its line says otherwise, and its default radius is 60 ft.
- **`[STOPS]` lines:** `P2 | place | 38.92,-121.02 | pts=15 ans=1831; eighteen thirty-one | Eliza Wren's headstone | clue | when found | check question | hint`. `found=auto` makes a place automatic. A line break in the clue or the story is written `\n`. A check question needs `ans=` and the button, and `ans=` needs a check question.
- **Places editor** (`trail.py`, `templates/places.html`, `static/place-stop.js`) at `/routes/<id>/places`, built on the shared stop editor parts. Each place has a name, a clue (text and a **clue photo**), what teams learn when they find it (text and a **photo when found**), how it's found, a check question and its answers (hidden for Automatic), a hint, points (1 to 100), a radius (20 to 300 ft) and a position.
  - The list's first place is the **Start** and its last the **Finish**: neither has points, and the start has no clue photo; its text is what teams read when they start.
  - Reordering (drag, or the arrows) moves the start and the finish with the order.
  - With more than two places, the list reminds organizers to write clues that work from anywhere.
- **Photos** are made smaller on the phone (1,600 px), as photo spots' are. The photo when found is a new column, `story_photo` (in `route_stops` and `stop_drafts`), and teams may see it as they may see the clue photo.

### As built: the team's phone (step 3)

Built Dec 5, 2026 (`trail_play.py`, `run.py`'s `/team/trail/...`, `templates/play/trail.html`, `static/trail.js`).

- **Start:** the team's page shows the start place and its text, and **Start**. Starting records the team's **order** in `trail_teams` (start, the places between, finish), which is then fixed. Rotated orders follow the order teams were added, so each of the first teams starts at a different place; shuffled orders are random per team. Start works anywhere: the organizers decide when the event runs.
- **One clue at a time:** the clue's photo and text, **Clue N of M**, the team's points and a progress bar. Above it, the place just found: its name, points, story and photo when found.
- **We've found it:** the phone takes about 5 seconds of GPS (or its latest fresh reading) and posts it. The server counts the place if it is the team's current place and the reading is within the radius, allowing up to 20 m for the reading's accuracy. Otherwise the reply is "Not here yet. Keep looking.", never a distance. A check question is asked then, and the answer is checked ignoring case, spaces and punctuation, and as a number when it is one (1,831 = 1831). Wrong answers can be tried again.
- **Automatic places** are found from the track (`checkins_auto.py`), but only the team's current place; a place passed out of turn isn't checked in, so it can still be found when its turn comes. Clue trails always track while running (for the board).
- **Points:** a place found is a check-in and an award with its points; the start isn't an award, and the finish is one with 0 points. Finding the finish ends the trail (`end_reason 'finish'`).
- **Lost? Show us the way to the finish** (when the event allows it) asks to confirm, then ends the trail (`'lost'`): the places found still count. The page shows **Directions to the finish** (a map link); the finish's position is on the page from the start, so this works without signal.
- **Head to the finish at** (a time of day): from then, the phone shows a banner with the directions.
- **Without signal:** a claim is kept on the phone (with the position and time) and sent when signal returns, and its next clue appears then. If the reply is the check question, it is asked then.
- **Clue trail rules** on the event page: the order (with the first three teams' orders shown), whether teams can ask the way to the finish, and the time to head to the finish. Positions are kept and deleted as for poker runs.
- A pre-run team's trail is cleared when the event starts.

### As built: help, the board and results (step 4)

Built Dec 5, 2026 (`trail_play.py`, `trail.py`, `board.py`, `static/board.js`, `templates/trail_team.html`, `templates/trail_results.html`, `templates/play/trail_results.html`).

- **Help:** under the clue, **Hint (−2)** (only when the place has a hint) and **Show on a map (−6)** (not for the finish). A second tap confirms. Once used, the hint text, or the place's map link, stays on the page until the place is found. Help is kept per team and place in `trail_help`, so asking twice costs once. A place found with help is worth its points less the help's cost, but never less than 1.
- **Points or no points:** with no points, the phone shows places found instead of points, the costs aren't shown, and results rank by places found.
- **Clue trail rules** add points or none, hints and maps on or off, and what each costs (0 to 100). The summary line shows them.
- **The board:** tiles for teams, started, finished, asked the way to the finish, and on one clue 30+ minutes. A row per team: a dot per place in the team's own order (green found, amber found with help, blue looking now, dark after asking the way), the place it's looking for, its points, when its phone was last heard, flags for stuck and for asking the way, and **Places…**.
- **Places… (by hand):** the team's places in its order, how each was found (We've found it, automatically, or by hand with the reason and who), the help used, and for the current place how near its track came. **Mark found** (with a reason) counts a place at full points and moves the team on; it starts the trail if it hadn't. **Take back** removes a find, and reopens a trail ended at the finish. Open from the board or results while the event is active (or for a pre-run team while it's open).
- **Results:** most points (or places found) first; time doesn't count; ties share the place. Columns: points, found, hints, maps, a dot per place, and whether the team asked the way or didn't start. **The places** below: how many started teams found each, the average minutes from the team's start or previous find, and the hints and maps used, to spot a clue that needs work. CSV download with a column per place. Teams see their place and their places once the event is closed.

### As built: tutorial, screenshots, out of preview (step 5)

Built Dec 5, 2026. Clue trails are offered without `RALLY_PREVIEW_TYPES`, and the site's version is 1.1.0.

- **Tutorial:** `/tutorial/trail`, nine steps on the **Old Auburn Clue Trail** example (`examples.TRAIL`: a start, four places and a finish; check questions, an automatic place, hints, and a place worth 15), listed on the tutorial hub. `/editor?example=trail` opens the example.
- **Screenshots:** `tools/screenshots.py` builds a demo clue trail with five teams (a clean run, one that bought a hint, one that asked the way to the finish, one stuck on a clue that bought the map, one whose phone died and got a place by hand) and takes its pictures. `--only trail` takes just these. As-built pictures 40b, 41b and 43b to 47b are listed with the mock-ups at the top. Phone pictures show "GPS ready", as a phone with a fix would.
- The join page says the organizers can see where the team is, in case it's lost, and that some places count as it passes them.
- Board flags shown together (stuck, no position) are spaced apart.

### Build order

1. This design and the mock-ups.
2. The route type and the Places editor (clue, story, photos, how it's found, check question, hint, points, radius, position).
3. The team's phone: start, the current clue, We've found it with the radius and check question, automatic places, found, finished; the orders; the way to the finish; working without signal.
4. Hints and maps, points, the board (progress, stuck and lost teams, mark found by hand), results and the place summary.
5. Tutorial, screenshots, out of preview.

### Open questions

- [x] **Points:** 10 a place, hint −2, map −6, and help never takes all of a place's points (decided Dec 4).
- [x] **Order:** rotated by default (decided Dec 4).
- [x] **The way to the finish:** ends the trail; the places found still count (decided Dec 4).
- [ ] **Places that stay together** (two right next to each other) in a rotated or shuffled order: later, if a route needs it.

## Join links for NFC tags (1.1.2)

Built Dec 5, 2026. A team can join with a tap on an NFC tag as well as with its QR code. The tag holds the same address as the QR code on the team's card: `RALLY_PUBLIC_URL` (or the site's own address) followed by `/join/<team code>`. That address opens "Join this team?" on the phone.

- **The team's details** (Edit on the event page's Teams list) show the **Join link** under the team code, with **Copy**.
- **Join links (CSV)** beside Print team cards downloads every team's car, name, driver, navigator, code and join link (`/events/<id>/teams.csv`), for an NFC writing app that takes a CSV, or a mail merge. Helpers can download it, as they can print the cards.

## Phase 6: the event area (1.1.1, in design)

Design Dec 5, 2026. Mock-ups 48 to 50 (`sources/area_mockups.py`).

A team that misreads an instruction, or a clue, can drive a long way before anyone notices. An event can now have an **event area**: a rectangle around its stops. A team whose phone goes outside it is warned at once, on the phone, and flagged on the live board.

### Decided (Dec 5)

- **A rectangle, worked out from the stops:** no drawing. It's the north–south rectangle that just holds every stop with a position (the start and finish included), widened on every side by a margin. A rectangle rather than a circle, because country roads mostly run north–south and east–west: a circle cuts off the corners a route's roads use, and a long, thin route would get a huge circle.
- **A warning, nothing more:** the phone tells the team it's outside the area; the board flags the team. No map or directions back, and results don't change.
- **Margin:** 1 mile by default; to be revisited once it's been used on a real event.
- **Every live type:** poker runs, course marker rallies and clue trails already send positions while they run. A photo rally or Q&A rally with an event area starts sending them too, while it runs.
- **Group drives** may use the live engine later; not in this version.

### The event area on the event page (48)

A new **Event area** section on a live event's page, under Live settings:

- **Warn teams that leave the event area**, off by default.
- A map of the stops and the rectangle, and a line such as "A rectangle 5.8 by 4.1 mi around 8 stops, with a 1 mi margin."
- **Margin**: how far past the outermost stops teams can go before they're warned, on every side. 1 mile unless changed (¼ to 10 miles). Stops near the edge of the area need room for wrong turns and parking.
- With fewer than two stops that have a position, the area isn't offered: "Give at least two stops a position to use an event area." (A Q&A rally's questions placed by mileage have no position.)
- The rectangle follows the event's route version, so it changes if stops are added or moved; it's fixed once the event is active, as the route is.

### On the team's phone (49)

- The phone already knows its position every few seconds while it tracks. It checks each one against the rectangle itself, so this works without signal.
- **Outside** means past an edge of the rectangle by more than the reading's accuracy (up to 20 m), on two readings in a row, so one jumpy reading doesn't set it off.
- A red banner at the top: **You're outside the event area.** "Turn around and head back toward the route." Nothing to press. The phone buzzes once where it can (Android; iPhones don't allow web pages to vibrate).
- The banner stays until two readings are back inside, and comes back if the team leaves again.
- It's shown only while the event runs and the phone is tracking: a web page can't check position once the phone is locked or the page is closed. Teams are already asked to keep the screen on.
- It gives no distance or direction, so it gives nothing away about a clue trail's places or hidden markers.

### On the live board (50)

- The map draws the rectangle, dashed.
- A tile: **Outside the area**, with the count, highlighted when it's more than 0.
- The team's row: **outside the area · 6 min**, from its latest positions, with the same rule as the phone.
- The team's page (Markers…, Places…, and so on) lists when it left and came back: "Outside the area 10:42 to 10:55".

### Privacy

Positions are kept and deleted as for poker runs: only organizers see them, and they're deleted a set number of days after the event closes. For a photo rally or Q&A rally, the join page says positions are sent once the event has an area, as it does for the tracked types.

### As built: the area and the Event area section (step 2)

Built Dec 5, 2026 (`area.py`, `static/area-map.js`, the Event area section in `templates/event.html`).

- **The rectangle:** `area.shape(e)` takes every stop of the event's route version that has a position (the event's corrected pin, the adjusted pin, the capture, or a position typed on the `[STOPS]` line), and widens their bounds by the margin on every side. It needs two such stops. The positions are cached for a minute, as the automatic stops are; the event page reads them fresh.
- **Stored** in the event's settings as `{"area": {"on": true, "margin_m": 1609.3}}`. `area.of(e)` is the rectangle when it's on.
- **Event area section** on a live event's page in every stage but closed (draft, open and active), after the rules or Live settings. A tick box, the margin in miles or km by the event's units (¼ to 10 mi, or 0.4 to 16.1 km), and a map: the stops, their bounds dotted, the area dashed. Changing the margin redraws the area and its size before saving. With fewer than two stops that have a position, it says so and can't be turned on.
- **Tracking:** an event with an area on tracks (`checkins_auto.tracks`), so a photo or Q&A rally's team pages send positions while the event runs, and Live settings offers how long to keep them. The join page says "your phone warns you if you leave the event area".
- The warning itself, and the board, come in step 3.

### As built: the warning and the board (step 3)

Built Dec 5, 2026 (`static/track.js`, `area.py`, `board.py`, `static/board.js`, `templates/_area_times.html`).

- **The phone:** a run page of an event with an area carries the rectangle (`data-area`). `track.js` checks every reading against it, allowing for the reading's accuracy up to 20 m. Two readings in a row outside show a red banner at the top, which stays in view as the page scrolls: **You're outside the event area. Turn around and head back toward the route.** It buzzes once (`navigator.vibrate`, Android only). Two readings back inside hide it. The rectangle does give a phone a rough idea of where the stops are, a margin's width out; nothing else about the stops reaches it.
- **When a team was outside:** `area.periods(box, fixes)` uses the same rule on the team's stored positions: out from the first of two readings outside, back from the first of two inside. The board looks at the last 400 positions, about 30 minutes.
- **The board:** an **Outside the area** tile; a red **outside the area · N min** flag ("just now" at first) on the team's row for poker runs, course marker rallies, clue trails and Q&A rallies; for a photo rally, a line at the top of the check-ins ("Car 33 · Sidewinders has been outside the event area for 11 min"). The map draws the area dashed, and a team outside gets a red pin. Photo and Q&A rally teams are shown where their phones last were. A Q&A rally with an area gets the map.
- **Team pages:** Markers…, Places… and Deal by hand… list when the team was outside ("Outside the event area 10:42 to 10:55").
- **Tutorial:** the events tutorial's new section 7, with three pictures from `tools/screenshots.py --only area`.

### Build order

1. This design and the mock-ups.
2. The rectangle (the stops' bounds plus the margin), the Event area section and its map; tracking turned on for photo and Q&A rallies with an area.
3. The phone's warning; the board's tile, flag and rectangle; the team page's times outside; tutorial notes and screenshots.

### Open questions

None.

## Phase 7: drive mode for group drives (1.2.0)

Design Dec 6, 2026; decisions the same day. Mock-ups 51 to 56 (`sources/drive_mockups.py`).

On a group drive the driver is often alone in the car, so nobody can read the printed instructions out loud. **Drive mode** is a page on the driver's phone that reads each instruction aloud as the car comes up to it, and again at it. It also shows a map with the car's position. It's not satellite navigation: there's no rerouting, and the route stays the club's own instructions.

### Decided (Dec 6)

- **For the participants of a group drive event**, on their own phones.
- **It speaks each instruction twice:** once when the car is close ("In a quarter mile: left at the stop sign onto Oak Road") and again when it gets there ("Left at the stop sign onto Oak Road"). No Next or Back buttons.
- **A map with the car's position**, and the route's instructions on it where they have a position.
- **No rerouting.**
- **Positions for instructions:** worth exploring, as below. With them, drive mode is much more reliable.
- **One link per event**, with no sign-in (decided Dec 6).
- **Tap to fix stays:** tapping an instruction in the list is the one way to correct the phone.
- **The app is how group drives are measured from now on.** A measuring drive replaces the typed mileages. Older routes were measured with a car's odometer, or have no mileages at all; measuring them once in Measure mode brings them up to date. Mileages are measured to 1/1000 mile, as with the GPS odometer used today.
- **Not for TSD rallies:** no voice help in a timed event. Photo rallies and poker runs may get it later (see below).

### How drive mode knows where the car is along the route

Two ways, used together:

1. **By mileage (works for any group drive):** the phone measures how far it has driven since the last instruction, from GPS, as a trip meter does. It starts that count again from zero at each instruction, so GPS drift (a percent or two) doesn't build up. "Close" is a quarter mile before the instruction's mileage, or 20 seconds at the car's speed if that's farther. "At" is when the mileage is reached.
2. **By position (when the instruction has one):** "close" is a quarter mile from the instruction's position, or 20 seconds away, and "at" is within 150 ft. This doesn't drift, works at a wrong turn and back, and shows the instruction on the map. A line with a position counts by position; the others go by mileage from the last one passed.

The phone moves on to the next instruction when it says "at", or when it passes an instruction's position without saying it (a missed one is said once, briefly). A NOTE line (a regroup stop) is spoken at its place like an instruction. The Before box is shown on the start screen; the After box is spoken at the finish.

**Tap to fix** (not Next and Back): if the phone is clearly on the wrong instruction, a passenger can tap the right one in the list. With positions it rarely matters.

### Positions for instructions

An optional fourth field on a `[ROUTE]` line holds where the instruction happens: `3.45 | Right at T onto County Rd 5 | | 38.9412,-121.0360`. It lives in the route text, so it survives edits, copies and files, and the printed sheets never show it. Three ways to fill it in:

- **Measure the route with a phone (55):** an organizer drives the route with the route open in **Measure mode** and taps **Here** at each instruction. Each tap saves the instruction's position and its mileage, to 1/1000 mile, from the phone's trip meter, and the whole drive is kept as the route's line for the map. The measured mileages replace the typed ones, and fill them in where a route has none. This is now the way to measure a group drive; the measure sheet stays for anyone measuring with a car's odometer. Taps are saved like the stop editors' changes, held without signal and kept as a draft until **Save version**. A second pass can redo single instructions.
- **Drag a pin on a map (56):** the **Positions** page lists the instructions beside a map, and a pin can be placed or moved for each, with search. It's good for fixing one, or for planning a route at a desk.
- **Type or paste** latitude and longitude into the field.

**The route's line:** a measuring drive keeps its GPS track (simplified to about one point every 30 m) with the route version, so drive mode can draw the road ahead. Without a track, the map shows the instructions' positions joined by straight dashed lines, or nothing.

### Getting it onto the participants' phones

A group drive event is printed-only today. It gets a **Drive mode** section (51): one link for the event, with **Copy**, a QR code card to print, and the same link for an NFC tag. Anyone with the link opens drive mode for that event's route version, with no account, no teams and no sign-in. The link works from when the event is open until a week after its date. It can be turned off or replaced.

Drive mode sends nothing back: the car's position stays on the phone. (An event area, or a live board for group drives, could come later with the live engine.)

### On the phone (52 to 54)

- **Start (52):** the route's title and date, the Before box, the voice on or off, and **Start**. The tap is needed for iPhones to allow speaking. It asks for location then, and keeps the screen on.
- **Driving (53):** the map at the top (the route line, instruction pins, the car as a blue arrow, and north up or travel up). Below it, the next instruction in large type with its distance counting down ("0.3 mi"), then the next two or three, smaller. A speaker icon shows when it's speaking. **Mute** and **Repeat** are the only buttons.
- **At the finish (54):** the After box, spoken and shown.
- **Without signal:** the route, the voice and the car's position all work, once the page has been opened with signal. Only the map's background (the roads) needs signal; the route line and pins are drawn without it. The page saves itself on the phone, as the stop editors do.
- **The screen must stay on** with the page open: a web page can't speak once the phone is locked. The page keeps the screen awake while driving and says so at the start, as live events do. Phones should be in a mount.

### Words and voice

- The text is read without its markup (`**Left**` becomes "Left"); `<LABEL>` references read as their RI number ("RI 12"). Abbreviations a club uses (St, Rd, Hwy, CR, SR) are read out in full.
- Distances use the event's units: "In a quarter mile", "In 400 feet" (or meters and km).
- It uses the phone's own voice, in the phone's language. A **Voice** test button on the start screen says a sample.

### As built: positions and the route's line (step 2)

Built Dec 6, 2026 (`drive.py`, `drive_positions.py`, `templates/positions.html`, `static/positions.js`).

- **The fourth field:** `drive.parse_where` reads `lat,lon`. A field that isn't a position is reported as an error on that line. The sheets, the PDF and the spreadsheet never show it. The CSV exports (the library's, and the editor's Export) get a **Position** column. The editor's help for group drives explains the field.
- **Positions page** (`/routes/<id>/positions`, for a group drive's editors; linked from the route page and the editor's save bar):
  - The instructions and NOTE lines are listed beside a map. Pick a line, then click the map or drag its pin; **Remove this position** clears it. The changes stay in the page.
  - **Save version** writes them into the route text as one new version ("Positions: 2 instructions"), carrying the stops forward. If the route was saved elsewhere in the meantime, nothing is saved, and the page says so.
  - Search uses OpenStreetMap's Nominatim, from the browser.
- **The route's line:** `route_tracks` holds one line per route (the last measuring drive), simplified to about one point every 30 m (`drive_positions.save_track`). The Positions page draws it. Measure mode (step 3) records it.
- Positions are only for group drives for now (`drive_positions.KINDS`).

### As built: Measure mode (step 3)

Built Dec 6, 2026 (`drive_positions.measure`, `templates/measure.html`, `static/measure.js`).

- **The page:** `/routes/<id>/measure`, for a group drive's editors, linked from the Positions page. It's a screen of its own, made for a phone in a mount: no menu, no breadcrumbs, and nothing scrolls. It has the trip meter, the next line, a big **Here** filling the middle, then **Skip**, **Undo** and **Done…**, which opens the measured list with **Save version** and **Start again**. **Here** acts as the finger touches it (`pointerdown`), so a tap in a moving car isn't lost to a slip that looks like a scroll; taps within 0.7 s count once. On a computer it shows a QR code to open it on a phone. **Start measuring** turns on GPS and keeps the screen awake.
- **The trip meter** (`static/tripmeter.js`, tested in `tests/js/tripmeter_test.js`): raw GPS positions wander several meters even when parked, and adding up the distance between them counted that as driving (a parked phone read 0.186 mi; a slow half mile read nearly double, on the first build). So the meter doesn't add up raw position changes:
  - With the phone's speed (the GPS chip's Doppler measurement, which doesn't wander), it adds speed × time, and nothing below 1 m/s (about 2 mph), however the position jumps.
  - Without a speed, it keeps an anchor point and averages the readings since. Once the average has moved more than 15 m (or twice the reading's accuracy) from the anchor, it adds the straight distance to the latest reading.
  - It ignores readings less accurate than 25 m and jumps faster than 70 m/s. Across a gap of more than 10 s (a tunnel), it adds the straight distance.
  - In tests: parked for 5 minutes, nothing; 805 m at 9, 29 and 60 mph, within 3% with speed and 5% without.
  - The track keeps a point every 5 m while moving.
- **Here** saves the next line's position and the meter's reading. On a NOTE line it saves the position only. **Skip** moves on without changing the line. **Undo** takes the last tap back. Measure mode can be started at home: until the first **Here**, the screen shows no mileage ("-.---, starts at the first Here") and nothing goes into the route's line. That first **Here** sets 0.000, wherever the meter stood, and starts the line. The first line of a later `[ROUTE]` section starts again from zero, as an odometer reset would.
- **Start at** (on the start screen): measuring can start at any instruction with a mileage, to measure part of the route or measure a part again (added after the first real drive). The first **Here** then sets that instruction's own mileage (the typed or last measured one), and the trip meter carries on from it. Only the lines tapped change. The drive replaces the route's line only when it started at the route's first line (or there's no line yet), so re-measuring a part keeps the whole line from the last full drive.
- **Kept on the phone:** the taps, the meter and the track are stored in the browser (per route and version) until **Save version**, so the drive needs no signal and survives the page being closed or reloaded.
- **Save version** posts it all as JSON, with the CSRF token in a header (`X-CSRF-Token`, now accepted for any POST). The server writes the mileages (`0.452`, keeping a leading `@`) and positions into the route text as one new version ("Measured on a phone: 5 lines"), and keeps the track as the route's line. If the route has been saved since, nothing is written, and the phone keeps the measurements.

### As built: the drive link and drive mode (step 4)

Built Dec 6, 2026 (`drive_mode.py`, `templates/drive_mode.html`, `static/drive.js`).

- **The link:** a group drive event's page has a **Drive mode** section (draft, open, active and closed): **Make the drive link**, then the link with **Copy**, **Print QR code cards** (6 to a page), **Make a new link** (the old one stops working) and **Turn off**. The token is kept in the event's settings (`{"drive": {"token"}}`). It shows how many instructions have a position, with links to Positions and Measure mode. The link works once the event is open, and until 7 days after the event's date; a draft or cancelled event, or an old link, shows a page saying why (404 or 410).
- **The phone page** (`/drive/<token>`): a screen of its own, like Measure mode. The start screen has the Before box, **Read the instructions aloud**, **Test the voice** and **Start**. Start is the tap that lets an iPhone speak; it turns on GPS and keeps the screen awake. The drive screen has a map (north up, following the car, the route's line, numbered pins) above the distance to the next instruction, the instruction, and the whole list; then **Mute** and **Repeat**. The finish shows the After box, and says it.
- **When it speaks:** each instruction once when close ("In a quarter mile: right onto Main Street"): a quarter mile, or 20 seconds at the car's speed if that's further. Then again at it.
  - With a position: "at" is within 150 ft. If the car passes within 150 m but never comes that close, it moves on quietly. Reaching a later instruction's position first moves on to it.
  - Without one, by mileage: a trip meter that starts again at each instruction passed, from its mileage, so GPS error doesn't build up.
  - Lines with neither (a "stay in the right lane", a NOTE) are said right after the one before ("Then: …", "Note: …").
- **The words:** abbreviations are said in full (Rd, St, Hwy, CR as County Road, I-80 as Interstate 80, N as North), and words in capitals aren't spelled out (RIGHT is said as "right"). Distances: "a quarter mile", "half a mile", "0.3 miles", "400 feet", or metric for a metric event. Tested in `tests/js/drive_test.js`.
- **Routes that end where they start** (fixed after the first real drive): the car was within 150 ft of the finish's pin as it set off, so drive mode jumped straight to the finish. Being at a pin now also needs the car to have driven about the distance to it since the last instruction passed: half its mileage gap, or without mileages at least 150 m (unless the pin is well away from the last one). A reading less accurate than 25 m never places the car at a pin. Checked with a quarter-mile square loop, with and without mileages, parked at the start first.
- **Tap to fix:** tapping an instruction in the list makes it the next one, says it, and starts the meter from the mileage before it.
- **Kept on the phone:** where it is in the route, so a reload offers **Continue from instruction N** (for 12 hours) or **Start from the beginning**. Nothing is sent back.
- **Without signal:** a service worker (`/drive/sw.js`) keeps the page and its scripts once opened; the map's roads need signal.
- **Trip meter fix:** without the phone's speed, the jump check divided the distance from the anchor by one reading's time, so a steady 80 mph could read as a jump and count nothing. It now uses the time since the anchor.
- **Checked:** a simulated drive in Chrome at 56 mph (speech recorded) said every instruction at its quarter mile and at it, the untimed line and the note right after, and the finish.

### As built: the tutorial and version 1.2.0 (step 5)

Built Dec 6, 2026.

- **The group drive tutorial** (`/tutorial/drive`) has two new parts: **Measure the route on a phone** (Measure mode and the Positions page) and **Drive mode: the route read aloud** (the drive link and the phone). Its hub card says so.
- **Screenshots:** `tools/screenshots.py --only drive` saves the example with positions and a measuring drive's line, then takes the Positions page, Measure mode partway to instruction 2, the event's Drive mode section, and drive mode before the start and on the way. The phone pages are served from `http://localhost` so they can use a simulated GPS, with speech switched off. The pictures are also the as-built 51b, 52b, 53b, 55b and 56b.
- **A fix found on the way:** drive mode joined the lines of a Before or After paragraph into one; it now keeps them as typed, as the sheets do.
- **`VERSION = "1.2.0"`.**

### Build order

1. This design and the mock-ups.
2. Positions on `[ROUTE]` lines (parsing, kept out of the sheets, files), the Positions page with a map (56), and the route's line.
3. Measure mode (55): Here at each instruction, the trip meter, mileages and positions as a draft, the track.
4. The Drive mode link on group drive events (51), drive mode on the phone (52 to 54), and speaking. Working without signal.
5. Tutorial (the group drive tutorial gets drive mode and measuring), screenshots, version 1.2.0.

### Open questions

None.

### Later

- **Photo rallies and poker runs:** drive mode on their route instructions, alongside the team's page. Not for TSD rallies.

## Phase 8: measuring on a phone for every route type (1.2.1)

Design Dec 6, 2026; decisions the same day. Mock-ups 57, 58, 59, 61 and 62 (`sources/measure_mockups.py`; 60, a detour for off-course markers, was dropped).

Measure mode (Phase 7, step 3) is how group drives are measured: a drive with the phone in a mount, tapping **Here** at each instruction for its mileage, to 1/1000 mile, and its position. 1.2.1 brings it to the other route types. Each one measures its route's mileages the same way, and collects the positions that type needs, and only those.

### What each type measures and collects

| Route type | Mileages | Positions collected |
| --- | --- | --- |
| Group drive | every instruction | every instruction (as now) |
| TSD rally | every instruction, odometer check and out points included | checkpoints and out points |
| Photo rally | every instruction | photo spots only |
| Poker run | every instruction | card stops only |
| Q&A rally | every instruction | questions that have one place, if wanted |
| Course marker rally | every instruction | each on-course marker, with the direction of travel there |
| Clue trail | no change: there's no route to measure | |

### Decided (Dec 6)

- **Photo rallies:** the drive records the mileage at every instruction, as for any route, and the positions of the photo spots only.
- **A photo spot's photo** can be taken at its held capture, as an option.
- **TSD out points** get positions as well as checkpoints. The Checkpoints CSV gives each one's Richta checkpoint type.
- **No detour for off-course markers** for now: they're placed on the Markers editor, as today.
- **How a stop's position is captured:**
  - Most stops get **one tap** from the moving car, which is good to about 5 to 15 m: card stops, checkpoints, markers and questions. They all have a radius of 120 ft or more, and a pin can be moved later on the stop's editor.
  - Photo spots are different: a team's score is its distance from the pin, so a photo spot takes a **held capture**. The driver parks where the photo is taken and lets the phone average its GPS readings (about 30 s, as on the Photo spots page).

### The measuring drive with stops (57)

- **One list, in route order.** The screen walks through the route's instructions as now, with the stops that need a position between them, each where it's placed: a stop placed `@LABEL +0.40` comes 0.40 mi after that instruction, and a stop placed at a mileage comes at that mileage.
- **The button says what's next:** **Here** for an instruction, **Spot P3 here**, **Card stop C2 here**, **CP 1 here**, **Marker M4 here** or **Question Q6 here** for a stop. A stop is shown in its own color, with its name and what's there ("Old mill: the water wheel"), so it isn't mistaken for an instruction. A stop's tap saves its position and its mileage. An instruction's tap saves its mileage, and its position only for a group drive.
- **Skip** passes over anything, as now.
- **Stops out of order:** **Stops…** opens a list of the route's stops, so any stop can be captured as the car reaches it, even one placed out of order or not placed at all.
- **Saving:**
  - **Save version** writes the mileages into the route text, as now, and the positions into the stops.
  - A stop placed at a mileage gets the measured one. One placed `@LABEL +0.40` keeps its label, with the offset measured.
  - A stop's adjusted pin, if it had one, is cleared, since the new capture replaces it.
- **The route's line** is kept for every type, as for group drives.

### Photo spots: a held capture (58)

- **Spot P3 here** opens a capture panel. Park where the photo is taken. It shows the readings building up (±4 m · 14 readings), as on the Photo spots page, and **Save the spot**. Leaving early saves what it has, with its accuracy.
- The trip meter keeps running underneath. A parked car adds nothing to it, so the mileages after the stop aren't changed.
- **Take the photo** (optional) opens the camera, as on the Photo spots page. The photo is shrunk on the phone and kept there with the measurements until **Save version**, which uploads it as the spot's photo. A spot can also be captured without one and photographed later on the Photo spots page.
- **Where it's kept:** the phone's browser storage (IndexedDB), since photos are too big for the storage the measurements use now.

### TSD rallies: checkpoints (61)

- **Everything is measured:** the odometer check, the rally and transit sections, out points, and hidden (`@`) mileages, which stay hidden. A section that starts again from 0.00 (the out point after the odometer check, say) starts the meter again from zero, as a later `[ROUTE]` section does now.
- **Checkpoints and out points:** a checkpoint line's button is **CP 1 here**, and an out point's is **Out point here**. Each saves its mileage and its position.
- **Where positions are kept:** a TSD line gets a seventh field for its position (`8.40 | Checkpoint 1 | | | | CP 1 - hidden | 38.9412,-121.0360`), like a group drive's fourth. It never prints, and it's in the CSV's Position column.
- **Checkpoints (CSV):** a new download on the route and event pages, for setting up checkpoints in Richta or giving checkpoint workers directions. It has one row per out point and checkpoint, in route order, with its number, instruction, mileage, position and Richta checkpoint type:
  - an out point with `TOD`: CZT;
  - an out point with `NEXTMIN`: Flying Start Next Minute;
  - a checkpoint: Since last CP.
- **Times change:** new mileages change the perfect times, out times and checkpoint times. **Save version** says so, and the rally master sheet should be checked before printing.

### Poker runs: card stops

- Each card stop gets **Card stop C2 here** at its place in the route: one tap for its position, which automatic dealing and I'm here need. Staffed stops get a position too, for the board's map.

### Q&A rallies: questions with one place (62)

- **Some questions have no one place:** "How many stop signs between the bridge and the store?" or "Take a picture of a windmill". The Questions editor gets a new choice for a question: **One place** (the default) or **Along the way**.
- **Only one-place questions are asked for** in Measure mode, and capturing them is optional: **Skip** is as normal as **Question Q6 here**. Along-the-way questions never appear there.

### Course marker rallies: direction (59)

- **On-course markers:** **Marker M4 here** saves the marker's position and its mileage, and the direction of travel there, to set `dir=` (it counts for a car heading within 60° of it).
  - The direction comes from the phone's own course when the car is moving at 7 mph or more. Otherwise it's taken from the last 30 m of the drive.
  - The saved list shows each direction as an arrow, and the Markers editor can change it or set it to Any.
- **Off-course markers (traps)**, the markers on a trap's branch (`branch=Mill-Rd`), aren't asked for, since the measuring drive stays on the route. They're placed as now: on the Markers editor's map, or standing at the marker with Capture here. They're still in **Stops…**, for a driver who goes to one anyway. A detour mode (mock-up 60) was considered and left out for now (decided Dec 6).

### Where Measure mode is opened

- **Measure on a phone** is on the route page for every type but clue trails, and on each stop editor (Photo spots, Card stops, Questions, Markers). For a group drive it's on the Positions page, as now.
- It's for the route's editors. On a computer it shows a QR code to open it on a phone, as now.

### As built: Measure mode for every type (step 2)

Built Dec 6, 2026 (`measuring.py`; `drive_positions.measure` serves the page; `static/measure.js`).

- **What's walked:**
  - `measuring.items()` lists the route's lines, with each stop placed on the route after the line it follows. A stop placed `@LABEL +0.40` follows its labeled line and any lines up to its mileage. A stop placed at a mileage follows the last line at or before it, in the first section.
  - Notes are walked only on a group drive, since they have no mileage.
  - On a TSD rally the odometer check, rally and transit lines and out points are all walked. A line whose mileage drops back starts the meter again at 0.000, like the out point after the odometer check.
- **The buttons:**
  - **Here** for an instruction; **CP 1 here** and **Out point here** in orange; **Spot P1 here**, **Card stop C2 here**, **Question Q6 here** and **Marker M7 here** in purple, with the stop's name and description.
  - A marker's button shows the direction of travel. It comes from the phone's course at 7 mph or more, otherwise from the last 30 m driven, and is saved as its `dir=`.
- **Stops…** lists every stop of the route's kind: on the route, not placed, staffed, or on a trap. Each has **Here**, to capture it out of order. A stop captured there is passed over when the drive reaches it.
- **Saved as one version** ("Measured on a phone: 2 lines and 3 stops"):
  - Each line gets its measured mileage. Only a group drive line, a checkpoint or an out point gets its position. Only the measured fields change, so the rest of the line keeps its spacing.
  - A stop gets its position and accuracy, and its adjusted pin is cleared. A stop placed at a mileage gets the measured one, and `@LABEL +0.40` gets the offset measured from that line.
  - A stop editor's draft of the same stop is given the new position too.
  - On a TSD rally, the saved message says the times have changed.
- **TSD positions:**
  - A position field after general: seventh on a line, eighth on an out point. It never prints, and it's in the CSV's new Position column.
  - Something that isn't a position is reported and ignored, and the line is kept.
- **Checkpoints (CSV, for Richta):**
  - In the route page's Download menu, and in a TSD event's Route section (the event's version).
  - One row per out point and checkpoint: Checkpoint, Instruction, Mileage, Latitude, Longitude, Richta checkpoint type (CZT, Flying Start Next Minute, Since last CP), and Out time (TOD or NEXTMIN).
- **Measure on a phone** is on the route page and in the route editor for every type but clue trails, and on the Photo spots, Card stops, Questions and Markers pages. Leaving Measure mode goes back to the Positions page for a group drive, and to the route page otherwise.
- The phone keeps a drive under a new storage key (`measure3:`), since an item is now a line or a stop.
- **Checked:**
  - In Chrome, with a simulated GPS:
    - A photo rally's spot P1 came up between its instructions.
    - P2 was captured from Stops… and passed over later.
    - The saved version had the measured mileages and the stops' positions, with P1's place at its measured 0.503.
    - A TSD drive restarted at 0.000 at the out point after the odometer check, then reached CP 1.
  - 340 tests pass.


### As built: held capture, the photo, and Along the way (step 3)

Built Dec 6, 2026.

- **Held capture:** on a photo rally, **Spot P1 here** opens the capture panel, and so does **Here** for a photo spot in Stops….
  - While it's open, GPS readings no worse than 50 m are collected for up to 30 s, with a bar, the accuracy and the readings so far. **Save the spot** is ready after 3 readings.
  - The position is worked out as on the Photo spots page (`gps.js`): the best 60% of readings by accuracy, and their median. Its accuracy, readings and scatter are saved with it, so the Photo spots page shows them.
  - The mileage is the meter's reading when the panel opened.
- **The photo:** **Take the photo** (optional) opens the camera.
  - The photo is shrunk on the phone to 1600 px, as on the Photo spots page, and kept in IndexedDB until **Save version**.
  - At Save version each photo is uploaded first (`POST /routes/<id>/measure/photo`, photo rallies only). The drive then names it, and it becomes the spot's photo.
  - A photo that didn't upload is reported, and everything stays on the phone.
- **Along the way:** a question's **Where** is **One place** or **Along the way**, in the Questions editor and as the `along` option on a `[STOPS]` line (questions only). Along-the-way questions are left out of Measure mode, Stops… included, and their card says "along the way".
- **Checked in Chrome:** a held capture of 12 readings and a 3000 px photo saved P1 with its averaged position (±4.5 m, 8 readings used, 1.6 m scatter) and a 1600 px photo. 342 tests pass.


### As built: stops that weren't placed (step 3b)

Built Dec 6, 2026, after the tutorial work showed the gap. Only questions had a placement on the route (the Questions editor's **Near**). Photo spots, card stops and markers made in their editors had none, so Measure mode asked for them only in Stops…. Decided Dec 6: both of these.

- **Near in every stop editor:**
  - The Photo spots, Card stops and Markers editors get the Questions editor's **Near** field and instruction picker (`templates/_stop_near.html`, `static/near-picker.js`; `stop_editor.near_picker()` and `apply_near()`).
  - A line with its own label is picked by it (`@OAK`). One without gets the stop's key as its label on Save version, as with questions.
  - Choosing the line a stop is already on keeps its offset (`@OAK +0.20`). **Anywhere on the route** takes it off its line.
  - A position typed in a stop's `where` (`38.9,-121`) is kept as its position when it's placed on a line.
- **Nearby stops come up by themselves:**
  - In Measure mode, a stop that already has a position comes up when the car is within 300 m of it, even without a placement. That position can be captured, adjusted, or typed in the route text.
  - It shows as the next item ("Card stop C2 · 120 ft away · Skip if not now"), with its own button. **Skip** puts it aside for the rest of the drive, and it goes again past 400 m.
  - Traps, stops already captured, and the walk's own next stop don't come up this way.
- **Checked in Chrome** on the poker run example, whose card stops have typed positions only: C1 came up at the start and was captured, C2 came up as the car reached it, and Skip put it aside. 344 tests pass.


### As built: the tutorials (step 4)

Built Dec 6, 2026.

- **Each type's guide gets measuring:**
  - TSD rally: "Or measure it on a phone", in step 9, with the Checkpoints CSV and its Richta types. The old Richta note now mentions Measure on a phone.
  - Photo rally: "Measure the route, and capture the spots on the way".
  - Poker run: "… and the card stops on the way".
  - Q&A rally: "… and the questions' places", with Along the way.
  - Course marker rally: "… and the markers on the way", with the direction of travel and traps.
  - Each is a short section at the end of the guide's step 3 (step 9 for TSD), so the step numbers stay as they were.
- **Screenshots:** `tools/screenshots.py --only measure` (also part of a full run) measures each example on a phone served from `http://localhost` with a simulated GPS. It takes `measure-tsd`, `measure-photo`, `measure-capture`, `measure-poker`, `measure-markers` and `measure-along`.
- **A fix found on the way:** the Questions editor's Where choice sat in a four-column control, so Along the way wrapped. It's two columns now.


### Build order

1. This design and the mock-ups.
2. Measure mode for every type:
   - TSD sections, out points and restarts;
   - stops between the instructions, with one-tap capture and the **Stops…** list;
   - saving mileages and stop positions;
   - the seventh field for TSD positions (checkpoints and out points), and the **Checkpoints (CSV)** download with Richta types.
3. Held capture and the optional photo for photo spots, and **Along the way** questions. (Markers' direction was built in step 2.)
4. Tutorials (each type's guide gets measuring) and screenshots.
5. Version 1.2.1, in its own PR.

### Open questions

None. All five were answered on Dec 6.

## Phase 9: TSD rallies timed by Car Rallys (1.3.0, in design)

Design Dec 6, 2026; decisions Dec 6 and 8. Mock-ups 63 to 70 (`sources/tsd_live_mockups.py`).

TSD rallies run on Richta today: the app makes the sheets, and Richta's app does the timing and scoring. 1.3.0 lets a TSD event be timed and scored by Car Rallys instead, using the live engine the other types use: teams join on their phones, the phones work without signal, and there's a live board and results. Richta stays: switching clubs over will be slow, so **every TSD event can still be timed by Richta**, exactly as today.

### Decided (Dec 6)

- **An event setting, not a new route type.** The route stays a plain TSD rally, so routes and their sheets are shared as now. Each TSD event chooses **Timing: Richta** (the default, today's event) or **Car Rallys**.
- **Timing can be switched on an existing event**, both ways, until the results are published. Nothing is deleted:
  - Switching to Richta hides the phones' timing (the phones say "Timing for this event is by Richta").
  - Switching back to Car Rallys shows it again.
  - Times recorded before a switch are kept.
- **Scoring is set per event:**
  - points per second or per 1/100 minute early or late;
  - a maximum per checkpoint;
  - **a missed checkpoint's score, set separately.**
- **When teams see a timing control's result** is the organizer's choice per event: at the checkpoint, at the next out point, or only after the event.
- **Times are taken by GPS on the phone.** There are no staffed checkpoints; an organizer can set a time by hand instead.
- **Ties are shown as ties** (2=). Within a tie, cars are listed by most checkpoints on time (zeros) first. If that's even too, the car with the worse single checkpoint score is listed lower.
- **No throw-outs per car.** The organizer can **throw out a checkpoint** for everyone (a misplaced checkpoint, say), with a reason, and the results recalculate.
- **Classes are a club setting.** The club keeps a list of classes (equipment, or novice and expert). Each team in a live TSD event is given one, and each class has its own results.
- **The phone never shows which instruction the car is on.**
- **Defaults** (Dec 8):
  - 1 point a second;
  - at most 60 a checkpoint;
  - a missed checkpoint 60;
  - an off-course checkpoint 60;
  - a NEXTMIN minimum wait of 30 s.
- **Results by class and for all cars** (Dec 8).
- **A checkpoint counts once** (Dec 8). Once a car has passed a checkpoint of any kind, passing it again is ignored. An off-course checkpoint passed into a trap and back out is one penalty; a timing control driven past twice keeps its first time.

### Out points

- **TOD**: the out time is the time of day plus the car number in minutes (Richta's CZT). Car numbers are unique in an event, so so are TOD out times.
- **NEXTMIN**: the next whole minute after the car arrives (Richta's Flying Start Next Minute). The phone takes the arrival time as the car passes the out point's position. Two rules make it fair:
  - **A minimum wait**, set per event (none, 15, 30, 45 or 60 s; default 30 s). The out time is the first whole minute at least that long after arriving. With 15 s, arriving at 10:24:50 gives 10:26:00.
  - **No two cars get the same out time**, as long as the phone has signal.
    - At arrival the phone asks the server for its out time. The server gives the first minute that meets the minimum and isn't already given to another car at that out point, in one locked write, as card deals are.
    - Without signal within a few seconds, the phone works it out itself and shows it. The server keeps that time, even if it matches another car's, and the board flags it.
    - Once shown, an out time never changes: the team is relying on it.
- The out time starts the section's timing for that car.

### Timing controls and time checks

The route's checkpoints are what Richta calls **timing controls**, plus two kinds that aren't timed the usual way:

| Kind | Scored | Due | General field |
| --- | --- | --- | --- |
| **Timed from the last checkpoint** | yes | the car's own time at the last checkpoint, plus the leg's perfect time | `CP 2` (today's meaning; Richta's Since last CP) |
| **Timed from the out** | yes | the car's out time (CZT or NEXTMIN), plus the perfect time from the out point to here | `CP 3 from out` |
| **Off course** | a penalty, set per event (default the missed checkpoint score) | none | `CP 4 off course` |
| **Time check** | no | as from the last checkpoint, shown for the team to compare | `TIME CHECK` |

- **"The last checkpoint"** is the last scored or time-check checkpoint the car passed, or the out point if there's none in the section yet. Off-course checkpoints aren't counted for it, since the car shouldn't be there at all.
- **Off-course checkpoints** sit on a wrong turn (a trap). A car that passes one gets the penalty, and its message.
- **Time checks** let a team check that the phone is timing and that their own clock agrees. The phone shows the time passed and how early or late the car was, marked **not scored**.
- **A message for any checkpoint** (optional) is shown on the phone when the car passes it. That's useful on an off-course checkpoint: "Wrong road. Turn around and go back to Oak Rd, then left." It's never printed.
- **The Checkpoints page:** a new page for a TSD route, like the stop editors.
  - Each out point and checkpoint is listed with its kind, its message, and its position on a map, with Capture here and Measure on a phone.
  - It saves to the route text: the kind as the general field's words, and the message as a field after the position (`8.40 | Checkpoint 1 | | | | CP 1 | 38.94,-121.01 | Nice work so far`).
  - Typing the words in the editor works too.
- **Richta:** the Checkpoints CSV gives each one's Richta wording: "Timing control, from the last checkpoint", "Timing control, from the out", "Off-course checkpoint", "Time check".
- **Positions:** every checkpoint and out point needs a position, from Measure mode or the Checkpoints page. The event page lists them (63), and the event can't go active while one is missing.

### The team's phone (64 to 66, 70)

- **Joining:** teams join as for the other live types (code, QR card, NFC link). Every team needs a **car number** and a **class**. A team signing up for itself picks its class.
- **The run page:**
  - It shows the **rally time** large: the phone's clock, corrected by the server's whenever there's signal ("Your phone's clock is corrected by 2 s").
  - It shows the car number, team and class, and the section the car is in with its out time and the next out point.
  - It keeps the **checkpoint log**: each checkpoint passed, the time, and (when results are shown) early, late or on time, and the points.
  - Everything is kept on the phone and sent when there's signal.
- **No map, no instruction, no hint of where a checkpoint is.** The phone has the positions it needs to time, but never shows them. (Richta's app is the same.)
- **Coming to an out point (65):**
  - Within about 400 m of an out point, a card shows its out time. For TOD that's "09:50 + car 7 = 09:57:00". For NEXTMIN it's "You arrived at 11:01:41; out at 11:03:00".
  - A countdown runs to the out time.
- **Passing a checkpoint (66, 70):**
  - The phone works out the moment the car was closest to the checkpoint's position, between the two GPS readings either side, at about one a second.
  - It shows the result full screen with a sound:
    - **CP 2 · 3 s late · 3 points**, or only "passed at 10:31:14" if results come later;
    - **Time check · 2 s early · not scored**;
    - **Off-course checkpoint · 60 points** (70).
  - Any of them also shows its message.
- **Timing needs the screen on:** the phone keeps it awake, as the other types do. A phone that was off at a checkpoint has no time there; the organizer sets one by hand, or it's missed (69).

### The live board (67)

- **The map:** each car's last position, with the checkpoints shown to organizers only.
- **The tiles:** cars, checkpoint passes, the rally time, and cars not heard from in 5 minutes.
- **A row per car:** its class, last checkpoint, points so far, section, and when it was last heard from.
- **Flags:**
  - more than 30 s off at a checkpoint;
  - an off-course checkpoint passed;
  - a shared NEXTMIN out time (given without signal);
  - no position for 5 minutes.

### Results (68, 69)

- **Per class**, each with its own places, and **All cars** together. A grid of cars by checkpoints shows the points for each, the number on time, and the total.
  - Lowest total wins.
  - Ties are shown as ties (2=), ordered within the tie as decided above.
  - Time checks aren't in the grid.
  - Off-course checkpoints add their penalty in a column of their own.
- **Throw out a checkpoint** (organizer, with a reason): it's shown struck through and counts for no one. The results recalculate. Its times still serve as "the last checkpoint" for the next one, since that's how the cars were timed.
- **A missed checkpoint** (no time from the phone) scores the missed checkpoint score.
- **The CSV and the teams' results page**, as for the other types.
- **A team's page (69):** every checkpoint with its kind, the due time, the time passed, the difference and the points.
  - **Set by hand…** enters a time, or marks it missed, with a reason.
  - The car's track around the checkpoint is shown as evidence.
- **Pre-run teams** prove the course as for the other types, and their times are cleared when the route changes.

### How it's built

- **The event setting:** `settings.timing = "richta" | "app"`, and `settings.tsd = {unit, cap, missed, off_course, show, min_wait, thrown_out: {line: reason}}`. `live.is_live()` takes the event, so a TSD event timed by the app is live.
- **Classes:** a `club_classes` table, and a class on each team.
- **Due times:** per car, from `tsd.compute()` with the car's number and its own out times. A NEXTMIN out time comes from the car's arrival, so each section is computed as the car reaches its out point.
- **Two new tables:**
  - `tsd_times`: event, team, line, kind (checkpoint, or out point arrival), the official time, the source (gps or hand), a reason, and the evidence (the two readings).
  - `tsd_outs`: the NEXTMIN out time given to each car at each out point, unique per out point when given by the server.
- **Scores are worked out when shown**, so changing a setting, throwing out a checkpoint or setting a time by hand needs no recalculation.
- **Timing on the phone:** a new `static/tsd-run.js`, alongside `track.js`, which keeps sending positions for the board. It computes times with the same closest-approach maths as `checkins_auto.closest_approach`, but between every reading rather than the stored ones (every 20 m or 5 s). Those are too far apart for timing to the second.

### As built: timing controls in the route (step 2)

Built Dec 8, 2026.

- **Kinds** (`tsd.py`): a checkpoint line's general field gives its `cp_kind`:
  - `CP 2` is `last`;
  - `CP 3 from out` is `out`;
  - `CP 4 off course` is `off`;
  - `TIME CHECK` (or `TC`) is `check`, hidden from participants like every checkpoint.
  - `tsd.set_cp_kind()` rewrites the words and keeps the rest of the field.
- **Timing:**
  - A from-out checkpoint's `cp_sec` is the time since the section's out.
  - An off-course checkpoint is never timed and needs no mileage, so it doesn't break the mileage order.
  - The rally master sheet marks each one: (CP), (CP from out), (TC), or "off course".
- **The message** is a field after the position: the eighth on a line, the ninth on an out point. It's never printed.
- **The formula spreadsheet:**
  - The Checkpoint column takes Y, OUT or TC, and off-course checkpoints are written as notes.
  - In LibreOffice, it gave the same checkpoint times as the app.
- **Measure mode and the Checkpoints CSV:**
  - Checkpoints are numbered by kind: timing controls and off-course checkpoints CP 1, CP 2…; time checks TC 1….
  - Off-course checkpoints aren't in a measuring drive's walk.
  - The CSV gives Richta's wording and a Message column.
- **Each car's due times** (`tsd_timing.py`):
  - `due_times(segments, car, outs, passed)`: TOD out plus the car number. NEXTMIN out times are given per car, and a section has no due times until the car is out.
  - From the last checkpoint means the car's own time there. A missed one counts as on time, so one miss doesn't spoil the next.
  - From the out means the out time plus the perfect time.
  - `nextmin_out(arrived, min_wait, taken)`: the first whole minute at least the minimum wait after arriving, not already taken.
- **The Checkpoints page** (`/routes/<id>/checkpoints`, `tsd_checkpoints.py`, `static/tsd-checkpoints.js`):
  - Each out point and checkpoint has its kind, message and position: pick one and click the map, drag its pin, type it, or **Capture here** (about 15 s of readings averaged).
  - **Save version** changes only those fields of the lines.
  - It's linked from the route page and the editor.
- **Moved to step 3:** club classes, since they go with teams.
- 351 tests pass.


### As built: the event's timing, scoring and classes (step 3)

Built Dec 9, 2026 (`tsd_live.py`).

- **Timing and scoring**, a section on a TSD event's page in every stage:
  - **Timing: Richta / Car Rallys** with **Switch**. It's `settings.timing`, Richta by default, and can be switched either way until the event closes. Switching to Richta hides the live sections, with the teams and anything recorded kept; switching back shows them again.
  - The scoring settings (`settings.tsd`): points per second or per 1/100 minute, the cap, the missed and off-course scores, the NEXTMIN minimum wait, and when teams see their result. The defaults are 1, second, 60, 60, 60, 30 s, and at the checkpoint. Nonsense values keep the old ones.
  - The route's out points and checkpoints: kind, message, and whether each has a position. Links to the Checkpoints page, Measure on a phone, and the Checkpoints CSV.
- **Live when timed by Car Rallys:** `live.event_is_live(e, kind)` replaces `is_live(kind)` wherever an event is at hand, so a TSD event timed by Car Rallys has teams, sign-up, the board and the stages' live rules.
- **Going active** is blocked, with the reasons on the page and in the message, until:
  - the route has a checkpoint, and every out point and checkpoint has a position;
  - every team has a car number;
  - every team has a class, if the club has classes.
- **Club classes:**
  - A Classes section on the club's page. Club admins add, rename, move up and remove; others see the list.
  - A removed class is taken off its teams.
  - Table `club_classes`; `teams.class_id`.
- **A team's class:**
  - A Class field in the event page's add and edit team forms, shown when the event is timed by Car Rallys and the club has classes.
  - Self sign-up asks for it ("Choose your class").
  - The live board's team form leaves it as it is.
- **The team's phone** (`play/tsd.html`), for now:
  - its car number and class;
  - "Timing for this event is by Richta" when switched to Richta;
  - otherwise what the phone will do on the day. The timing itself is step 4.
- **A fix on the way:** the Checkpoints page now leaves a checkpoint's position or message alone when the form doesn't send it.
- 356 tests pass.


### As built: the team's phone (step 4)

Built Dec 9, 2026 (`static/tsd-run.js`, `templates/play/tsd.html`, the phone's half of `tsd_live.py`).

- **The page:** while timing is on (the event is running, or a pre-run team while it's open) it shows:
  - the car, team and class;
  - the **rally time**: the phone's clock, corrected by `GET /team/tsd/time` every minute, with the round trip halved and only if it's under 3 s;
  - the section, with its out point, out time and the next out point;
  - the **checkpoint log** and the total so far.
  - Otherwise it says why: timed by Richta, paused, not yet, or over.
  - `track.js` runs too, so the board has positions (`checkins_auto.tracks` counts a TSD event timed by Car Rallys).
- **Timing:**
  - Every GPS reading no worse than 30 m is checked against each out point and checkpoint not yet passed, in the car's current section or earlier.
  - The time is the moment of closest approach on the line between two readings (at most 60 s apart) within 60 m. It's taken once the car is out of the 60 m, or 25 m further than its closest.
  - A reading's own time is used, unless it's more than 10 s from the phone's clock (then the clock's).
  - The **first time counts**; a checkpoint passed again is ignored.
- **A checkpoint passed:**
  - A full-screen card with a sound and a buzz: its tag, early or late, the points, the time passed and the due time, and its message.
  - An off-course checkpoint shows its penalty, and a time check says "not scored".
  - With results "at the next out point" it shows only the time until the car reaches the next out point. With "after the event", the phone isn't even sent the perfect times.
- **Due times on the phone** are worked out as `tsd_timing.due_times` does, from the car's own times, and the points as `tsd_live.points()` does: per unit, rounded half up, capped.
- **Out points:**
  - Within 400 m, an out card shows the out time and counts down: "Your out time (car 7): 09:57:00, Leave in 0:27".
  - A NEXTMIN out time comes from `POST /team/tsd/out`, which picks the minute in one locked write; a repeat gets the same answer. With no answer in 5 s the phone works it out ("Worked out on this phone (no signal)") and sends it with its times; the server keeps it as source `phone`.
- **Sending:** times are kept in localStorage and sent every 10 s, and when the phone comes back online, to `POST /team/tsd/times`. Sending twice is harmless.
- **Tables:** `tsd_times` (one per car and line) and `tsd_outs` (unique per out point when given by the server: a partial unique index).
- **A time check at the start** (fixed after the first real test). One before the car leaves shows the team the phone is timing. It never reached the phone, because the phone only timed rally sections, and the odometer check refused checkpoints. Now:
  - A **time check** is allowed in an odometer check or transit zone, and before any section.
  - Other checkpoints are still refused there.
  - It's untimed: no due time.
  - The phone gets such sections ("At the start", or the section's title) with their time checks, and shows "TC 1 · not scored · the phone is timing" and the message.
  - Put it on its own line (`0.00 | Time check | | | | TIME CHECK`), since a checkpoint's line is hidden from participants.
- Rally sections on the phone are named "Rally section N", or by their own title.
- **Waiting at the start** (fixed after the second test): a checkpoint is timed once the car moves away from it, so a team parked by the start time check never saw it count. Now:
  - An untimed time check also counts after 8 s within 60 m: a new closest reading has to be a metre closer, so a parked car's wandering readings don't keep resetting it.
  - Timed checkpoints still wait for the car to move away, so a car stopped near one is timed at its closest.
  - The phone shows the GPS accuracy, and warns when it's too rough to time (worse than 30 m).
  - At the start it shows how far the time check is ("TC 1: 150 m away: come within 60 m"), which gives nothing away, since it isn't scored.
- **Out points** (fixed after review): a car waiting at a NEXTMIN out point wasn't recorded as arrived until it drove off, so it had no out time while it waited, and the first section's out point wasn't watched at all. Now:
  - Every out point is watched. A car **arrives** once it has been within 60 m for 5 s, or when it passes through, at the moment it was closest.
  - A NEXTMIN out time is also at least 10 s after the phone saw the arrival (`nextmin_out(..., not_before=now)`), so a short minimum wait can't give a minute that's already gone.
  - **The out card:**
    - On the way in it shows the distance ("Out point · Fire Station · 300 m"; out points are on the sheets) and "Stop at the out point".
    - For NEXTMIN it adds that the out time is given on arrival, at least the minimum wait after it.
    - At the out point it shows "You're at the out point: arrived 10:25:19", the out time and the countdown, until 30 s after the out time.
- **Checked in Chrome**, with a fake clock and simulated GPS:
  - the TOD out card at 09:57:00 (car 7);
  - CP 1 at 10:01:04, due 10:01:00: 4 s late, 4 points, with its message;
  - the NEXTMIN out point reached at 10:24:52, out at 10:26:00 from the server (30 s wait), and again from the phone with no signal;
  - CP 2 due 10:28:00, timed from that out;
  - the log and total, and the server's copy.
  - 361 tests pass.

### As built: the board, results, throw-outs and set by hand (step 5)

- **`tsd_results.py`** works out every car's points when a page is shown, so nothing needs recalculating after a setting, a time or a throw-out changes.
  - `team_card()`: for each checkpoint, its due time (`tsd_timing.due_times` with the car's out times and checkpoint times), the time passed, the difference and the points.
    - Timing control: `tsd_live.points()`.
    - Off course: the penalty if passed, else nothing.
    - Time check: shown, never scored.
    - **Missed:** no time once the event is scoring or closed, or marked missed by hand. While the event runs, a checkpoint not reached yet isn't counted.
    - Passed but its section's out time unknown: shown, not scored.
  - `ranked()`: lowest total first; equal totals share a place ("2="); within one, more checkpoints on time first, then the better worst checkpoint, then the next worst.
  - `standings()`: All cars, and one list per club class (plus "No class" when some teams have none).
- **Results page** (`/events/<eid>/results`, through `photo.results`):
  - a tab per class and All cars;
  - a column per timing control, an Off course column, On time and Total;
  - green for on time, shaded for times set by hand, struck through for thrown out;
  - the CSV (place, class place, class, car, team, total, on time, a column per scored checkpoint).
- **Throw out a checkpoint** (`POST /events/<eid>/tsd/throw`), with a reason, or put it back.
  - Stored in `settings.tsd.thrown_out` `{line: reason}`. Saving the scoring keeps it; switching the event's route clears it, since lines may then name other checkpoints.
  - It counts for no car. Its times still time the next checkpoint.
- **A car's times** (`/events/<eid>/tsd/team/<tid>`): every checkpoint with how it's timed, due, passed, the difference and the points.
  - **Set by hand…** (`POST …/set`): a time (hh:mm:ss) or missed, with a reason (required). Stored with source `hand`; the phone's own time is kept in the evidence, so **Go back to the phone's time** restores it (or removes the row if there was none).
  - The evidence shown: the phone's closest position to the checkpoint, and the positions either side (a long gap means it lost signal).
  - A late phone sending a time for a checkpoint set by hand doesn't change it (the first time counts).
- **The live board** for a TSD event timed by Car Rallys:
  - tiles: Cars, Phones joined, Checkpoint passes, Flagged, No position 5+ min;
  - a row per car: its last checkpoint and how it went, points so far, when its phone was last heard, and Times…;
  - flags: more than 30 s off at its last checkpoint; passed an off-course checkpoint (not one thrown out); shares a NEXTMIN out time (given by a phone without signal); no position for 5 minutes;
  - the map shows the checkpoints and each car's last position. No check-in by hand.
- **Teams' results** (`/team/results`, once the event is closed): their place in their class and of all cars, their class's list, their checkpoints, and All cars. The phone's closed page links to them.
- **Pre-run teams:** their TSD times and out times are cleared with their other results (`stages.clear_results`), including when the route changes.
- **Checked in Chrome:** five cars in one class with a tie (2=, ordered by the worst checkpoint), a thrown-out off-course checkpoint, CP 2 set missed by hand with the track evidence, the board's rows and flags, and the results on a team's phone.
  - 370 tests pass.

### As built: the tutorial (step 6)

- **A new guide**, `/tutorial/tsdlive` ("TSD rally, timed by Car Rallys"), in the Events group after Events, with a hub card. The TSD rally tutorial's Next section links to it.
- **The Gold Country Loop example** (`examples.TSDLIVE`, `/editor?example=tsdlive`):
  - a time check at the start, before the odometer check;
  - a TOD out;
  - CP 1 from the last checkpoint, CP 2 off course, CP 3 from the out;
  - a NEXTMIN out at the Fire Station;
  - CP 4.
  - Every checkpoint has a position, and some have messages.
- **Ten steps:**
  1. what you need;
  2. the four checkpoint kinds and messages;
  3. the Checkpoints page;
  4. club classes;
  5. Timing and scoring;
  6. the phone (the time check, out points, checkpoints, off course, NEXTMIN, the log);
  7. the live board;
  8. set by hand;
  9. results, ties and throw-outs;
  10. closing, switching back to Richta, and privacy.
- **Screenshots:** `tools/screenshots.py --only tsdlive`.
  - One car (Sidewinders, car 33) is driven on a phone, with a fake clock and simulated GPS (`Camera.timed_phone`, `Camera.snap`).
  - The other cars' times, out times and last positions are seeded.
  - It writes 17 tutorial pictures and the as-built 63b–70b (not 64b's mock-up layout: the as-built phone shows the log).
- **A fix in the results:** the Off course column is struck through when every off-course checkpoint is thrown out.

### As built: fixes from testing (after step 6)

- **The Checkpoints page is a stop editor now** (`tsd_checkpoints.py`). It has a list with a map of every out point and checkpoint; one is opened at a time.
  - It has the markers editor's parts:
    - kind and message;
    - **radius** (200 ft by default, 30–600);
    - **direction** (Any, Set with a draggable arrow, Use my travel);
    - **position**: capture, typed, or pasted as a pair and split; or a map to click for one with no position;
    - an **adjusted pin**.
  - Changes are drafts (`tsd_cp_drafts`) until **Save version**. Drafts made on an older version are dropped.
  - They're written into the line's position field: `38.940570,-121.060000 r=150ft dir=45 pin=38.9406,-121.0601` (`tsd.parse_position`, `tsd.fmt_position`). Every part is optional.
  - The pin, when set, is the point the phones time against.
  - Measure mode keeps the radius, direction and pin when it writes a new position.
- **The phone** uses each checkpoint's radius. With a direction, it times a checkpoint only while the car is heading within 60° of it (checked in Chrome: a car going the other way isn't timed).
  - The "Checkpoints are found by GPS…" line is gone.
- **NEXTMIN in a line's pause field** is an out point for live timing, as an `OUTPOINT … NEXTMIN` line is:
  - `tsd_timing.timed_route` splits the section there and counts the times after it from it;
  - it's listed on the Checkpoints page and in Timing and scoring, and Measure mode captures it.
- **Pasting a position:** a pair pasted into Latitude is split at once. One typed a key at a time is split when the field is left, so it no longer splits at "38.9, -1" (`photo-spot.js`, every stop editor).
- **Event page buttons:**
  - **Results** for course marker rallies, clue trails and TSD events timed by Car Rallys, as for the other types;
  - **Checkpoints** for TSD;
  - a closed TSD event's results summary.
- **The event area** of a TSD event is the rectangle around its out points and checkpoints.

### Car zero time and test runs (design, Dec 10)

**The problem.** A TOD out point holds a clock time (`TOD 09:50`): car N leaves at 09:50 + N minutes. The event's start time ("First car out") isn't used for it. So moving the start means editing every out point in the route, and a route run at another event carries the old times. A TOD time is really an offset from car zero's start.

**Car zero time.**
- The event's "First car out" becomes **Car zero time** (the same stored value, `events.start_time`).
- Car N leaves the start at car zero time + N minutes. The event page shows car 1's and the last car's times beside it.
- The editor's and route page's **Start time** (for printing sheets) is renamed **Car zero time** too.
- **Existing events:** the value is kept as it is. Before, it meant car 1's time only to people (the app didn't use it for TOD out points), so nothing changes on the sheets or phones.

**CZT out points** (mock-up 71).
- `OUTPOINT | 0.00 | Out: Ophir Rd | CZT +20 | 30` means car N's out time is car zero time + 20 minutes + N minutes. `CZT` alone is +0.
- `tsd.parse_out_time` gains the kind `czt`, holding the offset.
- The minutes can be fractional (`CZT +20.5`), as TOD clock times can have seconds.
- Where each kind gets car zero time from:
  - the rally master sheet: the Car zero time field (the event's, on an event's print list);
  - the phones and results: the event's.
- `TOD 09:50` and `NEXTMIN` stay as they are.
- In Richta's terms a CZT out point is a CZT checkpoint. The Checkpoints CSV gives its time as car zero time + offset when it comes from an event, and "CZT +20" from a route.
- The Timing and scoring table gets an **Out times** column.
  - For a `TOD` clock time it warns that it doesn't move with the car zero time, and offers **Make it CZT +N**, which saves a new route version with the offset worked out.
  - For an event that uses an older route version, it offers that on the route's current version.

**Test runs: a pre-run team starts when it's ready** (mock-ups 72, 73).
- While the event is open, a pre-run team's phone shows **Start when ready** at the first out point of the first timed section, if that out point is TOD or CZT.
- Pressing it gives the team the next whole minute as its out time there, with a countdown. There's no least lead: pressed a second before the minute, the team just leaves (it isn't timed until its first checkpoint).
- That minute minus the event's own out time for the team's car is the team's **shift**. Every TOD, CZT and fixed out time and every due time for that team moves by the shift.
  - NEXTMIN out points work as always, from the arrival.
  - The team's checkpoint times are real clock times, so its results come out as they would on the day.
- The shift is set by the server (`teams.tsd_shift`, seconds), or by the phone when it has no signal and sent later. It shows on the board and the team's times page.
- **Start again** (on the phone, and on the team's times page) clears the team's times, out times and shift for another run.
- Real teams never see Start when ready, and a pre-run team doesn't see it once the event is active. Pre-run teams' results are still cleared when the event goes active.

**Decided Dec 10:**
- A participant sheet printed from an event shows a CZT out point's actual time ("Out time 09:50 + car number"); the rally master sheet adds "CZT +20".
- Start when ready has no least lead: the next whole minute, however close.

### As built: car zero time and CZT out points (step 2)

- **Parsing and timing:**
  - `tsd.parse_out_time("CZT +20")` returns `("czt", None, 1200)`. `CZT` alone is +0, and fractional minutes work.
  - `tsd.compute(..., start)` treats `start` as the car zero time: a CZT out point's `out_time` is start + offset, and car N leaves at it + N minutes.
  - `tsd_timing.timed_route(body, czt)` takes the event's car zero time (`tsd_live.car_zero(e)`), so the phones, due times and results use it.
- **Sheets:**
  - Participants see "Out time 9:50 + car number". The rally master sheet's banner adds "CZT +20: 9:50 + car number 7".
  - The formula spreadsheet has an out type `CZT` (M = minutes), and its B4 is labeled "Car zero time". Checked in LibreOffice: the same times as the app.
- **The Checkpoints CSV:**
  - Its Out time column reads "CZT +20". From an event it adds that event's time: "CZT +20 (9:50 + car)".
  - Richta's type is CZT.
- **Labels:** "First car out" and "Start time" are now **Car zero time** on the new event page, the event page, the editor, the route page's print form and the shared event page.
  - A `Car zero time:` header line is read as the start time. Saved files still write `Start time:`.
  - The event page shows "Car 1 leaves at 09:31:00, car 12 at 09:42:00", from the teams' car numbers.
- **The Timing table's Out times column:**
  - It shows each out point's times.
  - A `TOD` clock time is flagged, with **Make it CZT +N** (`POST /events/<eid>/tsd/czt`). It works for the route's editors while the event is a draft or open and uses the route's current version. It saves a new version, which the event then uses.
- **Tutorials:** the TSD rally guide documents CZT, and the Gold Country Loop example uses `CZT +20` with a car zero time of 09:30.

### As built: test runs (step 3)

- **Server:**
  - `teams.tsd_shift` holds a test run's shift in seconds; empty means not started.
  - `POST /team/tsd/start {out}` (a whole minute) sets it to out − the event's out time for the car at the first out point. The first start counts.
  - It's only for a pre-run team while the event is open, and only when the first timed section starts at a TOD, CZT or fixed out point (`tsd_timing.first_out`).
  - `tsd_timing.due_times(..., shift)` moves every TOD, CZT and fixed out time by it, and the results use it.
  - `POST /team/tsd/restart`, and the organizer's **Start again** on the team's times page (`/events/<eid>/tsd/team/<tid>/restart`), clear the team's times, out times and shift. Clearing a pre-run team's results clears the shift too.
- **Phone** (`tsd-run.js`):
  - Until started, the first out point's card is **Start when ready** and shows the event's own time for the car.
  - Pressed, the next whole minute is the out time, with no minimum lead.
  - The shift is kept on the phone and sent when there's signal. The server's wins.
  - A line under the out card gives the shift, with **Start again** (which needs signal).
- **Board and times page:** they say "test run". The times page says how far the run moved the times.
- **Checked in Chrome:** a pre-run car 99 with car zero time 09:30 (its own time 11:29:00) started at 13:41:00. CP 1 was then due at 13:45:00 and timed against that. Start again cleared the run on the phone and the server.
- **Tutorial:** the TSD-timed-by-Car-Rallys guide covers test runs, with the as-built 72b and 73b.

**Build order.**
1. This design and mock-ups 71–73.
2. Car zero time and CZT out points:
   - parser, sheets, phones, results and the Checkpoints CSV;
   - the Out times column and Make it CZT;
   - the renamed fields;
   - the tutorials' wording.
3. Test runs: Start when ready, the shift, and Start again.
4. Then version 1.3.0, in its own PR.


### Build order

1. This design and the mock-ups.
2. Timing controls in the route:
   - the kinds, the message field, and the Checkpoints page;
   - the CSV with Richta's wording;
   - due times per car;
   - club classes.
3. The event setting and switching, the scoring settings, and teams' car numbers and classes.
4. The team's phone: rally time, out points (with the minimum wait and server-given NEXTMIN times), timing, messages, the log, working without signal.
5. The live board, results by class, ties, throw-outs, set by hand, and pre-run teams.
6. A TSD live tutorial and screenshots.
7. Version 1.3.0, in its own PR.

### Open questions

None. All were answered by Dec 8.

## Open questions

- [x] **Poker deck:** the organizer chooses per event; a shared shoe is the default (decided Dec 2, 2026).
- [x] **Course marker rules:** decided Dec 3, 2026: points per marker, once per team, off-course penalties stand, any order, an optional direction per marker. See [Phase 4](#phase-4-course-marker-rallies).
- [x] **Hosting for automatic check-ins:** stay on GoDaddy, with polling and a load test (decided Dec 2, 2026).
- [ ] **Native app:** acceptable to start as a web page, given tracking pauses when the screen locks?
