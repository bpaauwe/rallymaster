"""The site's version, shown only on the Site admin pages (templates/_admin_head.html).

Raise it with each release deployed to the server: the third number for fixes, the second for new
features, the first for big changes. 1.0.0 is the release with all four kinds of live event (photo
rallies, Q&A rallies, poker runs and course marker rallies) and the CarRallys name. 1.1.0 adds clue
trails and long lists on My routes & events. 1.1.1 adds the event area (a warning for teams that
leave it), tutorials for each kind of visitor, and Open in the editor on routes anyone can see.
1.1.2 adds join links for NFC tags: each team's in its details, and all of them as a CSV. 1.2.0
adds drive mode for group drives (the route read aloud on each driver's phone, with a map) and
measuring a group drive on a phone, with each instruction's position. 1.2.1 brings measuring on a
phone to every route type but clue trails: each measures its mileages and collects the positions it
needs (TSD checkpoints and out points, with a Checkpoints CSV for Richta; photo spots, with a held
capture and photo; card stops; questions; markers with their direction). 1.2.2 fixes the Copy as and
Change route type pages, which now say what will change before the copy is made. 1.3.0 adds TSD
rallies timed and scored by CarRallys instead of Richta: checkpoint kinds and messages, the Checkpoints
editor, each team's phone timing its car by GPS, the live board, results by class with ties, throw-outs
and times set by hand, car zero time with CZT out points, and test runs for pre-run teams. 1.3.1
starts Route details closed when editing a saved route, drops the author from the route library
listings, offers only TSD rally and Group drive in the editor to people not in a club, renames "Make
sheets" to "Make routes", removes the editor's Tutorial link, and fixes the stop editors' map, which
jumped into view as a typed position was saved, so the first tap on Save missed. 1.4.0 is the site
redesign: the new look and CarRallys branding, a new home page with Featured routes chosen by how much
they're used, Explore with regions, route pages with photos, the Create page, a new print page (map
sheet, Download PDF, printing straight to the print dialog), My Dashboard, plans (Free, Premium and
Club accounts with levels and seats, chosen at sign-up), profile pictures and My account, paper
photo, Q&A and poker rally sheets, the checkpoint positions report for TSD events, and every
tutorial retaken. 1.5.0 separates courses from events: "course" for the roads everywhere on the site;
an event's own copy of a published course, with newer courses offered to it; courses split from what
an event lays on them, with a Course view and a Table editor for TSD rallies; event visibility
(private, shared with clubs, public) with announcements; public courses locked to road changes with a
note; Run this course (as published, or just the roads as any type); events on paper (every member's
own events on Free); Run this event again, for others too when its organizer allows; and derived
courses, listed as variations of their original. The editor without an account is retired. 1.6.0
adds Mileages from the map for Premium members: a course's written instructions followed on an
OpenStreetMap road map (Northern California for now) for a first mileage and position on each line,
from the course editor or a TSD rally's Table editor, with a preview to check and tick lines, Place to
click a line the map couldn't follow, each stretch's time and speed from posted limits or the typical
speed for its road, the course's driving time, and TSD rally speeds above a posted limit flagged.
Courses saved with them say so until they're measured; a measuring drive from the start now sets Last
measured. The road map is built on a computer with flask road-map and uploaded (RALLY_ROAD_MAP).
1.6.1 adds Move in Mileages from the map: any line on the map can be moved, or its pin dragged, and
the line after it is measured again, with the lines after that shifted by the difference.
1.6.2 runs each map run in a child process (no more "Incomplete response" from the host's memory limit),
shows a spinner while the map is followed, and keeps lines placed or moved earlier where they were put.
1.7.0 adds event registration: a public page for each event (its photo, formatted About, organizers and
a contact form, check-in time, how it runs) and an Events list to find them; registering a car without
an account (people, children, class, car, meals, questions, prices with early, late, member and code
discounts), My registration to change or cancel, a car limit with a waitlist and offered spots, and
RSVPs for Premium members' own events; the club's releases, signed online with every version kept and
PDFs; the organizers' list, a page per car, emails with fill-ins, and reminders; check-in on a phone
that works offline; online payment through Stripe Connect (sandbox keys only for now): the club's
account set up on its Payments page after accepting the Club Payment Services Agreement (kept as
permanent evidence), a 20-minute hold while paying, refunds, disputes and CarRallys' fee; and the
Registration tutorial.
1.8.0 adds paid plans through Stripe Billing (sandbox keys only for now): Premium monthly or yearly and
Club accounts yearly, bought on Stripe's Checkout page from sign-up, About or My account; a Club account
for a new club, made on payment with the buyer as admin; a paid club's level and add-on seats changed
on its page, with the difference charged; Manage billing (Stripe's billing portal) to change the card,
see invoices, switch Premium between monthly and yearly, or cancel at the end of what's paid for;
emails for failed renewals, with the plan kept while Stripe retries and Free after that; plans set by a
site admin left alone by Stripe; a Prices page for site admins, choosing or creating each plan's Stripe
price, which About, sign-up and the club levels show (the old price note on levels is gone); and the
Getting started and Events tutorials updated for it.
1.8.1 makes Measure on a phone flexible on the road: Go to any instruction (the next Here sets the meter to
its mileage, or keep the meter running), Pause and Resume for a break or a detour, add a TSD checkpoint, a
stop or an instruction (with a speed) where the car is, delete an instruction, change a TSD speed, reset the
trip meter to 0 (a new [ROUTE] section on a group drive or live-event course), and set the starting mileage
in place of a wrong typed one, with Undo for each. Here now replaces a position that's already set (and a
moved pin) instead of the phone taking it by itself; a time check is no longer the course's start; the first
screen is shorter; and a Measure on a phone tutorial.
1.8.2 makes Mileages from the map follow more of the text and fit a small host: remarks in brackets (another
name, the next name, the town a turn is at), roads that start off the road ahead (found by the shortest
drive), long highway stretches, places passed ("past Cook's Station"), freeway ramps, a first "Leave on X"
line, and pit stops across a junction; Edit, Add after and Delete a line in the preview (each undoable), then
Follow again with the new wording; lines placed or moved stay where they were put and the drive goes through
them; a click no longer moves the start; lines off the road map say so; a run of 0.00s isn't a string of
odometer resets; and a run uses bounded memory (nothing kept in app processes, one run at a time, at most
160,000 road points) and about half the CPU.
1.8.3 makes Measure on a phone's trip meter handle GPS errors better: a tap is measured at the moment of the
touch (carried on from the last reading at its speed), a dropout under trees or in a tunnel is measured by
speed x time along the road's curves, a false speed reading (a reflection) is set aside, and the screen says
when Precise Location is off. 1.8.4 renames Mileages from the map to Map & Measure and Measure on a phone to
Drive & Measure, lets a 0.00 typed on the first turn zero the odometer for Map & Measure, and says "route"
again where the site said "course" (the rally terms keep "course": course marker rally, on and off course).
"""
VERSION = "1.8.4"
