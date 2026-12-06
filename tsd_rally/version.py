"""The site's version, shown only on the Site admin pages (templates/_admin_head.html).

Raise it with each release deployed to the server: the third number for fixes, the second for new
features, the first for big changes. 1.0.0 is the release with all four kinds of live event (photo
rallies, Q&A rallies, poker runs and course marker rallies) and the Car Rallys name. 1.1.0 adds clue
trails and long lists on My routes & events. 1.1.1 adds the event area (a warning for teams that
leave it), tutorials for each kind of visitor, and Open in the editor on routes anyone can see.
1.1.2 adds join links for NFC tags: each team's in its details, and all of them as a CSV. 1.2.0
adds drive mode for group drives (the route read aloud on each driver's phone, with a map) and
measuring a group drive on a phone, with each instruction's position.
"""
VERSION = "1.2.0"
