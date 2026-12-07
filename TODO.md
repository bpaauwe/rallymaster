Notes on things to consider doing

- Branding
- Fancy start page.
- Name

- When copying a route as to change it's type:
  - The page that comes up has a "Copy as <type>" button. but the wording on
    the page makes it ambigous if the copy has been made or not. For example
    it says:
       "What changed" not "What will change"
       "3 stops were dropped" not "3 stops will be dropped"
       "The copied route" instead of  "?? "

- New event type: monte carlo rally

- Event registration. On-line registration for events. This needs a lot
  more thought. Teams don't need an account to register.
  - Event schedule. Probably a public and private club calendars

- Create plugins for TSD events. This would have similar functionallity to
  Richta.

- Can we have voice recognision? When testing an initial route, is it 
  possible to have the GPS odo running and when at a control point, tell
  the system to add an instruction at this spot and what the instruction
  should be. I.E. At a stop sign. Hey CR, add instruction Left at stop.

- Simple route creation for non-members. One of the original goals of the
  rallymaster app was to give rallymasters (new rallymasters) a way to
  create a TSD rally route with all the timing data without having to 
  use a complicated spreadsheet. I think I need to make that available
  maybe as a "free" feature.  A person would be able to save and load
  the text file route and print the participant, rallymaster, and measure
  sheets. The other option is go back to the original rallymaster app and
  run it standalone.

LONGER TERM 

At some point, the shared hosting on GoDaddy won't be able to handle the
load. It may not be ideal for integrating a payment system either. I'll have
to look into moving, probably to a VPS server to host this.

- Native apps for IOS and Android

- Subscriptions / how to monitize this

-----------------------------------------------------------------------------

- measure mode for group drive is applicable for all route types. At least
  to get the mileage entered.

- Can we do turn by turn navigation for a group drive?

- Add join URL to team info for NFC
- Generate contenstant list / join URL for NFC programming.

- Tutorial needed specifically for non-members (public) on how to
  find a route, save it, import it into the editor, modify it,
  and generate a new set of route instructions. This replaces the
  existing tutorials that are only really valid for members.

- Is there a way to geofence the event?  That way if a team starts going out
  side the area they are warned and won't get to far off course.

- New event type: hide and seek 
  Route is basically start and finish location. Teams get a clue at the start
  and use that clue to find the location of the next clue. Clue locations are
  GPS coordinates. When team is close, phone displays clue. Clue location 
  may require exiting the vehicle. We did this using historically significant
  locations.  For example: The monument on the hill above Coloma would be
  a good location. 

  Teams find their own way/route to reach each clue.

- On the My Events & Routes page. The event list and route list should
  be independently scrollable. With long route lists (or eventually long
  event lists) the page will be unwieldly.

- stop editor  -- DONE
  Currently stops of various types are included in the route instruction text 
  under a [STOPS] header. Managing this needs to be simplified. There are
  two aspects:
  1) A form based editor that reads/writes the lines in the route text.
     This could look similar to the photo spot editor for photo-rallys.
  2) The editor should be mobile friendly.

  each photo rally stop has two parts, the definition in the route text that
  holds the name and description and a database entry that holds the picture
  link and coordinates. Why do we need text in the route?

- route page from events DONE
  Buttons at top: "open in editor" "markers / stops / spots", "Share", "copy to my routes", "copy as" only
  Remove the the whole "Print ready sheets" section.

- Fix "new route", "new event" on my routes & events. -- DONE
  - New Route opens the route editor.
  - New Event expands the top "New event" header for intial details, then you
    click another button to get to the event editor page.
  Both should behave the same and just open their respective editor pages. The
  expandable "New event" header should just go away.
