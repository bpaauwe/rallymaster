"""The site's version, shown only on the Site admin pages (templates/_admin_head.html).

Raise it with each release deployed to the server: the third number for fixes, the second for new
features, the first for big changes. 1.0.0 is the release with all four kinds of live event (photo
rallies, Q&A rallies, poker runs and course marker rallies) and the Car Rallys name. 1.1.0 adds clue
trails and long lists on My routes & events. 1.1.1 adds the event area (a warning for teams that
leave it), tutorials for each kind of visitor, and Open in the editor on routes anyone can see.
1.1.2 adds join links for NFC tags: each team's in its details, and all of them as a CSV. 1.2.0
adds drive mode for group drives (the route read aloud on each driver's phone, with a map) and
measuring a group drive on a phone, with each instruction's position. 1.2.1 brings measuring on a
phone to every route type but clue trails: each measures its mileages and collects the positions it
needs (TSD checkpoints and out points, with a Checkpoints CSV for Richta; photo spots, with a held
capture and photo; card stops; questions; markers with their direction). 1.2.2 fixes the Copy as and
Change route type pages, which now say what will change before the copy is made. 1.3.0 adds TSD
rallies timed and scored by Car Rallys instead of Richta: checkpoint kinds and messages, the Checkpoints
editor, each team's phone timing its car by GPS, the live board, results by class with ties, throw-outs
and times set by hand, car zero time with CZT out points, and test runs for pre-run teams. 1.3.1
starts Route details closed when editing a saved route, drops the author from the route library
listings, offers only TSD rally and Group drive in the editor to people not in a club, renames "Make
sheets" to "Make routes", removes the editor's Tutorial link, and fixes the stop editors' map, which
jumped into view as a typed position was saved, so the first tap on Save missed.
"""
VERSION = "1.3.1"
