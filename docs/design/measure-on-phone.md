# Drive & Measure: changes on the road (1.8.1)

Drive & Measure (`static/measure.js`, `templates/measure.html`, `measuring.py`, `drive_positions.measure`) was a
straight walk: Here at each instruction in order, Skip, Undo. Bob's list (Dec 28, 2026) of what happens on a
real measuring drive, and what each became:

| Need | On the phone | Saved as |
|---|---|---|
| Not in order, not all at once | **Go to an instruction…** (More): the next Here there sets the meter to its mileage, measured on this drive or typed; *Keep the trip meter running* passes over a few instead. Start at is still on the first screen, and the phone keeps everything until saved | only the lines tapped change |
| A break, or looking for another road | **Pause** / **Resume**: the meter stops counting; Resume more than 150 m from where it paused asks first | nothing extra: the paused miles never count, and the drive's line skips them |
| Checkpoints found on the road | **Add a checkpoint here** (TSD): position and mileage taken as the form opens, an optional note for the rally master | `5.123 \| Checkpoint \| \| \| \| CP - by the red gate \| lat,lon` before the instruction shown; numbered with the rest |
| Photo spots and the like found on the road | **Add a photo spot / card stop / question / marker here** | a new `route_stops` row, the next free key (P4), its mileage as its place (or `@LABEL +off` from the line before it after a restart, labelling that line) |
| A new instruction, like a speed change | **Add an instruction here**, with a speed on a TSD rally | `1.402 \| CAS 25 at the school zone \| 25` |
| An instruction that isn't there | **Delete** the instruction shown (not one a stop is placed from) | the line is dropped |
| A speed too fast or too slow | **Change the speed** (TSD): the speed in effect, changed on the line that set it (in its timed leg) | that line's speed field |
| Odometer to 0 | **Reset the trip meter to 0**: the instructions after get mileages from there | group drives and live-event routes: a `[ROUTE]` line before the next line, a new section; TSD: just the mileages (it only restarts at out points, so the save reports the drop) |

## After the first look (Dec 28)

- **Positions are corrected, not kept.** A checkpoint, out point or time check that already has a position (from
  a map, the Checkpoints page or a pre-run) used to be taken by itself as the car passed it, keeping that
  position. Now the phone only says how far away it is: Here replaces it with where the car is (and drops a
  pin moved on the map), Skip keeps it.
- **Set the starting mileage…** (More, before the meter is set: at the start or after Go to): what the next Here
  sets the meter to, in place of a typed mileage that's wrong, with Start at 0.000.
- The route's start (0.000) is its first line with a mileage: a time check before it no longer makes the
  first instruction take its typed mileage.
- The first screen's text is shorter, with a How it works link to the tutorial.

## How it works

- The phone's state is a log (`st.log`): tap, skip, add, del, speed, reset, jump. Each entry keeps the cursor as
  it was before it (`snap`: the next item's key, the meter's offset, whether the next Here anchors, whether a
  restart or reset came before, whether a section is due), so **Undo** takes back the last entry, whatever it
  was. Lines added on the road join the walk (`walkNow`) before the item that was next. Stored as `measure4:`
  in localStorage (a drive in progress under 1.8 isn't carried over).
- Pause keeps the trip meter running underneath (so its readings stay sane) and subtracts what it counted:
  driven = meters − paused meters.
- The save adds `adds`, `deletes`, `speeds` and `sections` to the old taps. `drive_positions._road_changes`
  checks them against the version's own lines (unknown lines, checkpoints on a non-TSD route, a stop kind
  the route doesn't have and blank instructions are dropped), and `measuring.edit_body` writes the text by
  the version's line numbers: speeds and labels in place, then lines out, `[ROUTE]` lines and added lines in.
  The version note lists it all: "Measured with Drive & Measure: 3 lines, 1 instruction added, 1 checkpoint added and
  1 line deleted".
- Tests: `tests/test_measuring_road.py`; the phone was driven in headless Chrome (simulated GPS) on a TSD
  route and a photo rally.

## Tutorial

**Drive & Measure** (`templates/tutorial/measure.html`, under Managing Routes & Events), with pictures from
`tools/screenshots.py --only measure`. The group drive, TSD and live-event guides link to it.

## The trip meter's GPS errors (Dec 31, after GPS.ultra's "Sources of error")

Bob asked which of the methods in GPS.ultra's technical overview apply. Already done: distance from the GPS
chip's speed (Doppler) x time, not from positions; nothing added below walking speed; Here acts as the finger
touches; Pause and Undo. Added (`static/tripmeter.js`, `static/measure.js`, tests in `tests/js/tripmeter_test.js`):

1. **The moment of the touch:** a reading can be a second old when Here is touched (44 ft at 30 mph). A tap's
   mileage is the meter carried on from the last reading, at its speed, to the touch's own time
   (`TripMeter.at`, `drvAt`): only while moving, and not from a reading over 2 s old. The GPS chip's own lag
   inside the phone isn't seen by a web page.
2. **Dropouts** (tree cover, a tunnel): for a gap of 10 s to 2 min with the car moving on both sides, speed x
   time, which follows the road's curves, between the straight distance and 1.5 times it. Longer gaps (the page
   asleep) keep the straight distance. A 30 s gap on a 400 m curve: within 1%.
3. **False speeds** (reflections): a speed change of more than 1 g in a reading is set aside for the last good
   speed, not more than twice in a row, so a real change comes through.
4. **Precise Location off:** readings rougher than 500 m three times running mean the phone is blurring the
   position; the screen says how to turn Precise Location on (iPhone and Android).

Not done: hills (GPS speed is horizontal; web pages can't read the barometer, and GPS height is too noisy:
an optional setting to test against a measured climb, later); fusing the motion sensors (a few hundredths of a
percent in normal driving, and they stop when the screen goes off); calibration and the bumper offset (the
phone is the route's own reference, and the offset cancels between instructions).

