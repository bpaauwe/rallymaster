"""Example routes: used by the tutorial and by /editor?example=name (which fills the form with them)."""

SAMPLE = r"""[ODOMETER CHECK]
# mileage | instruction | | | suffix | general
0.00 | Start of odometer check at mile marker 0
1.00 | Mile marker 1
2.00 | Mile marker 2
3.00 | Mile marker 3 | | | | End of check
OUTPOINT | 0.00 | Out point: Joe's Diner parking lot | TOD 09:50 | 30 | | Out time is TOD plus car number

[RALLY]
# mileage | instruction | speed | pause | suffix | general
1.20 | **Left** at stop sign onto **Oak Rd** | | | FLR
3.45 | Right at T onto County Rd 5 | 35
@4.20 | Bear left at fork (mileage hidden from participants)
NOTE | Watch for farm equipment on the road. | Note lines have no number or mileage
5.10 | Pass red barn on right | | | | Secret check: barn number
7.80 | Left at Y | 25 | NEXTMIN
8.40 | Checkpoint 1 | | | | CP 1 - hidden
9.50 | Straight at 4-way.\nSpeed zone ahead - watch for signs | 40
12.00 | Enter **transit zone**. No timing. | | | | End of timed section

[TRANSIT]
12.00 | Obey all traffic laws
15.00 | Left at light
NOTE | **No stopping** in the transit zone.
OUTPOINT | 18.00 | Out point: Fire Station | TOD 10:28 | 35

[RALLY]
18.50 | Right at stop sign | | | FLR
22.00 | Checkpoint 2 | | | | CP 2 - hidden

[TRANSIT]
22.50 | Left at the church
25.00 | FINISH | | | | Finish
"""


SIMPLE = r"""0.00 | START: Leave parking lot, turn right on Main St | 30
1.20 | Left at stop sign onto Oak Rd
3.45 | Right at T onto County Rd 5
5.10 | Pass red barn on right
7.80 | Left at Y
9.50 | Straight at 4-way
12.00 | FINISH
"""

EXTRAS = r"""0.00 | START: Leave parking lot, turn right on Main St | 30
1.20 | **Left** at stop sign onto **Oak Rd** | | | FLR
3.45 | Right at T onto County Rd 5 | 35
NOTE | Watch for farm equipment on the road.
5.10 | Pass red barn on right | | | | Secret check: barn number
7.80 | Left at Y | 25 | 30
9.50 | Straight at 4-way.\nSpeed zone ahead - watch for signs | 40
12.00 | FINISH
"""

CHECKPOINT = EXTRAS.replace("9.50 | Straight", "8.40 | Checkpoint 1 | | | | CP 1\n9.50 | Straight")

MEASURE = r""" | START: Leave parking lot, turn right on Main St | 30
 | Left at stop sign onto Oak Rd
 | Right at T onto County Rd 5 | 35
 | Pass red barn on right
 | Left at Y | 25 | 30
 | Checkpoint 1 | | | | CP 1
 | Straight at 4-way
 | FINISH
"""

DRIVE = r"""[BEFORE]
**Start:** Bel Air Market parking lot, 1880 Grass Valley Hwy, Auburn
Coffee and drivers' meeting at 8:30. We leave at **9:00 sharp**.

About 40 miles of easy driving into the foothills, with a regroup stop at the bridge vista (instruction <VISTA>).

Keep the car behind you in your mirror. If you get separated, keep following the instructions: we regroup at every *REGROUP* note.

**Lead car:** 916-555-0142
**Sweep car:** 916-555-0187

[ROUTE]
# mileage (optional) | instruction | label (optional, for <LABEL> references)
0.00 | RIGHT out of the parking lot onto Grass Valley Hwy
0.45 | LEFT at signal onto Bell Rd
2.10 | RIGHT at signal to the freeway on-ramp
| Stay in the right lane. Exit in about 2 miles.
4.30 | EXIT at Foresthill Rd. LEFT at end of ramp
6.05 | RIGHT into the bridge vista parking | VISTA
NOTE | **REGROUP** here. Restrooms at the far end of the lot.
| RIGHT out of vista parking onto Foresthill Rd
17.80 | STRAIGHT at STOP through town (Main St)
18.40 | LEFT onto Mosquito Ridge Rd
29.65 | U-TURN at the turnout.\n*Watch for oncoming traffic.*
40.90 | RIGHT at STOP onto Foresthill Rd
41.35 | RIGHT into the market parking lot

[AFTER]
**Finish:** the market on Main St. Lunch on the patio is reserved for our group from 11:30.

**Heading home:**
- To the freeway: Foresthill Rd west 16 miles.
- To Grass Valley: from Auburn take Hwy 49 north.
"""

PHOTO = r"""[BEFORE]
**Start:** Bel Air Market parking lot, Auburn. Drivers' meeting at 9:30; first car out at 10:00.

Find each photo spot along the route, stop somewhere safe where the photo was taken, and press **Mark** on your phone. The closer your mark, the lower your score. Lowest total wins.

[ROUTE]
0.00 | RIGHT out of the parking lot onto Grass Valley Hwy
0.45 | LEFT at signal onto Bell Rd
3.20 | RIGHT onto Christian Valley Rd | CV
7.85 | LEFT at STOP onto Sugar Pine Rd
11.40 | RIGHT into the Grange hall parking lot
NOTE | **Finish.** Hand in nothing: your marks are already in.

[AFTER]
Lunch at the Grange from 12:30. Results are posted on your phone once every car is in.

[STOPS]
# key | photo | where | options | name (for the list) | description (under the photo)
P1 | photo | 38.9312,-121.0587 | | Red barn | A red barn with a quilt block on the end wall
P2 | photo | 38.9405,-121.0352 | | Water tower | The old water tower, seen from the road
P3 | photo | @CV +1.20 | | Fish mailbox | A mailbox shaped like a fish, on the left
P4 | photo | 38.9588,-121.0019 | | Stone bridge | The stone bridge over the creek
"""

QA = r"""[BEFORE]
**Start:** Bel Air Market parking lot, Auburn. First car out at 10:00.

Answer the questions on your phone as you drive. Highest score wins; nothing is taken off for a wrong answer.

[ROUTE]
0.00 | RIGHT out of the parking lot onto Grass Valley Hwy
0.45 | LEFT at signal onto Bell Rd | CH
3.20 | RIGHT onto Christian Valley Rd
5.10 | Pass the old mill on the right | MILL
7.85 | LEFT at STOP onto Sugar Pine Rd | CHURCH
9.60 | Cross the stone bridge | BRIDGE
11.40 | RIGHT into the Grange hall parking lot

[AFTER]
Lunch at the Grange from 12:30. Results are on your phone once every car is in.

[STOPS]
# key | question | where | options | question | choices (multiple choice)
Q1 | question | @CH | pts=2 ans=red; maroon | What color is the barn at the corner?
Q2 | question | @MILL | pts=3 type=number within=1 ans=1887 | What year is on the mill's sign?
Q3 | question | @CHURCH | ans=Blue | What color is the church door? | Red; Blue; Green; White
Q4 | question | @BRIDGE | pts=5 type=photo | Selfie of your whole team on the stone bridge
Q5 | question | | pts=4 | Bonus: what is painted on the water tower?
"""

POKER = r"""[BEFORE]
**Start:** Bel Air Market parking lot, Auburn. First car out at 10:00.

Keep this event open on a phone in each car: you get a playing card at each card stop, most of them as you drive past. Best poker hand at the finish wins.

[ROUTE]
0.00 | RIGHT out of the parking lot onto Grass Valley Hwy
0.45 | LEFT at signal onto Bell Rd | GRANGE
3.20 | RIGHT onto Christian Valley Rd
5.10 | Pass the old mill on the right | MILL
7.85 | LEFT at STOP onto Sugar Pine Rd
9.60 | Cross the covered bridge, then park at the turnout | BRIDGE
11.40 | RIGHT into Bear River park | FINISH

[AFTER]
Lunch at the park from 12:30, where the best hands win.

[STOPS]
# key | card | where | options | name | what to look for
C1 | card | 38.93124,-121.05871 | shown how=auto | Grange hall | By the flagpole
C2 | card | 38.94310,-121.03130 | shown how=auto | Old mill | The red sign by the water wheel
C3 | card | 38.94610,-121.02090 | how=auto | Water tower
C4 | card | 38.95882,-121.00188 | shown how=mark | Covered bridge | Park at the turnout past the bridge
C5 | card | qr | shown | Finish: Bear River park | A helper at the picnic shelter deals your card
"""

MARKERS = r"""[BEFORE]
**Start:** Bel Air Market parking lot, Auburn. First car out at 10:00.

Keep this event open on a phone in each car. Follow the instructions: course markers on the right roads add points, and markers on the wrong roads take them away. Your phone shows each marker as you pass it. Highest total wins.

[ROUTE]
0.00 | RIGHT out of the parking lot onto Grass Valley Hwy
0.45 | LEFT at signal onto Bell Rd | GRANGE
3.20 | RIGHT onto Christian Valley Rd
5.10 | Pass the old mill on the right | MILL
7.85 | LEFT at STOP onto Sugar Pine Rd
9.60 | Cross the covered bridge | BRIDGE
11.40 | RIGHT into Bear River park | FINISH

[AFTER]
Lunch at the park from 12:30. Results at 1:00.

[STOPS]
# key | marker | where | options | name teams see | message
M1 | marker | 38.93124,-121.05871 | dir=40 | CM 1
M2 | marker | 38.93690,-121.04720 | pts=-3 branch=Bell-Rd | CM 2 | Keep going
M3 | marker | 38.94310,-121.03130 | | CM 3 | Count the water wheels at the mill
M4 | marker | 38.94450,-121.03460 | pts=-3 branch=Mill-Rd | CM 4
M5 | marker | 38.95100,-121.01500 | pts=0 | CM 5 | Halfway there
M6 | marker | 38.95882,-121.00188 | dir=60 | CM 6
M7 | marker | 38.96020,-121.00610 | pts=-3 branch=Sugar-Pine dir=300 | CM 7
M8 | marker | 38.96580,-120.99020 | | CM 8 | Welcome to the finish
"""

TRAIL = r"""[BEFORE]
**Start:** the Grange hall on Lincoln Way, Auburn. Teams start from 10:00.

Keep this event open on a phone in each car. It shows one clue at a time: work out where it points, drive there, park, and look around on foot. When you find the place, press **We've found it** and the next clue appears. Each car gets the places in its own order, so following the car ahead won't help.

Stuck? A hint or the place on a map costs a few points. Lost? Ask for the way to the finish at any time: the places you've found still count.

[AFTER]
Lunch at the park from 1:00. Results at 1:30.

[STOPS]
# key | place | where | options | name | clue | when found | check question | hint
P1 | place | 38.89642,-121.07402 | | Grange hall | Welcome to the Old Auburn clue trail. Your first clue is next.
P2 | place | 38.90118,-121.06855 | ans=1891 | The water tower | Climb the hill to where the town kept its water, high above the rooftops. | Built after the fire of 1889, it held a week's water for the whole town. | What year is painted on the tank? | Look up from the school playground
P3 | place | 38.90561,-121.06120 | found=auto r=120ft | The old mill | Follow the creek upstream to where water once turned stone. | The mill ground flour for the mining camps until 1931. Its sign still hangs by the road.
P4 | place | 38.91203,-121.05487 | ans=6 | The quilt barn | Find the red barn wearing a blue star. | Farm wives painted quilt blocks on barns so travelers could find their way. | How many points does the star have? | It's on the left, past the orchard
P5 | place | 38.91944,-121.04811 | pts=15 | The stone bridge | Three arches carry the old road over the water. | Chinese masons built it in 1868 without mortar; it has never been repaired. | | Where Bell Rd crosses the creek
P6 | place | 38.92402,-121.04276 | | Bear River park | Last one: where the ferry crossed before the bridge. | Welcome to the finish! Lunch is under the oaks.
"""

# A TSD rally timed by Car Rallys (1.3.0): a time check at the start, a TOD out, checkpoints of each kind
# (from the last checkpoint, from the out, off course) with positions and messages, and a NEXTMIN out.
TSDLIVE = r"""[ODOMETER CHECK]
0.00 | Time check at the start | | | | TIME CHECK | 38.89500,-121.06500 | If you see this, your phone is timing. Good luck!
0.00 | START: Leave the Fairgrounds lot, right on Washington St
1.00 | Left at the stop onto Ophir Rd
2.00 | End of odometer check at the Ophir Rd sign
OUTPOINT | 0.00 | Out: Ophir Rd at the old school | TOD 09:50 | 30 | | | 38.90000,-121.06000
[RALLY]
1.50 | Right onto Lozanos Rd
2.80 | Checkpoint 1 | | | | CP 1 | 38.94057,-121.06000 | Nice driving. Next: watch for the red barn.
3.40 | Left at the red barn onto Bell Rd | 35
 | Wrong road: Mill Rd | | | | CP 2 off course | 38.95000,-121.04500 | Wrong road. Turn around, go back to Bell Rd, then turn left.
4.60 | Right at the church to stay on Bell Rd
5.20 | Checkpoint 3 | | | | CP 3 from out | 38.97535,-121.06000
OUTPOINT | 6.00 | Out: Fire Station | NEXTMIN | 30 | | | 38.98694,-121.06000
7.00 | Straight past the pond
8.00 | Checkpoint 4 | | | | CP 4 | 39.01592,-121.06000 | That's the last one. Lunch is at the park.
8.50 | FINISH at Bear River park
"""

EXAMPLES = {
    "drive": {"text": DRIVE, "title": "Fall Colors Drive", "subtitle": "A Group Drive", "start_time": "09:00:00",
              "kind": "drive"},
    "qa": {"text": QA, "title": "Gold Country Q&A Rally", "subtitle": "", "start_time": "10:00:00", "kind": "hunt"},
    "poker": {"text": POKER, "title": "Foothills Poker Run", "subtitle": "", "start_time": "10:00:00", "kind": "poker"},
    "trail": {"text": TRAIL, "title": "Old Auburn Clue Trail", "subtitle": "", "start_time": "10:00:00", "kind": "trail"},
    "markers": {"text": MARKERS, "title": "Gold Country Markers", "subtitle": "", "start_time": "10:00:00",
                "kind": "markers"},
    "photo": {"text": PHOTO, "title": "Foothills Photo Rally", "subtitle": "", "start_time": "10:00:00",
              "kind": "photo"},
    "tsdlive": {"text": TSDLIVE, "title": "Gold Country Loop", "subtitle": "Timed by Car Rallys", "start_time": "09:50:00"},
    "sample": {"text": SAMPLE, "title": "My TSD Rally", "subtitle": "Autumn Classic - Route 2", "start_time": "09:30:00"},
    "simple": {"text": SIMPLE, "title": "Simple Route", "subtitle": "Tutorial example", "start_time": "09:30:00"},
    "extras": {"text": EXTRAS, "title": "Simple Route", "subtitle": "Tutorial example", "start_time": "09:30:00"},
    "checkpoint": {"text": CHECKPOINT, "title": "Simple Route", "subtitle": "Tutorial example", "start_time": "09:30:00"},
    "measure": {"text": MEASURE, "title": "Simple Route", "subtitle": "Tutorial example", "start_time": "09:30:00"},
}
