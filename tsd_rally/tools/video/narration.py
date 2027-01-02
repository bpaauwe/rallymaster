"""The Group Drive tutorial's narration, one clip per step, and the route it types. In each clip, @name: before a
word marks the moment that word is spoken (film.py times its actions to it); the rest is what the voice reads,
spelled for the ear. `subtitle()` gives the app's own spelling for the .srt. The editable copy of this script is
the "Create a Group Drive: video script" doc in the Car Rallys project."""
import re

ROUTE_BEFORE = """[BEFORE]
**Start:** McDonald's, 3356 Coach Ln., Cameron Park
Meet at 9:30. We leave at **10:00**.

"""
ROUTE_START = """[ROUTE]
| Start at Cameron Park McDonald's parking lot || 38.65747,-120.97100
"""
ROUTE_TURNS_1 = """0.00 | Right on Cameron Park Dr.
Left at SIGNAL on S. Shingle Rd.
"""
ROUTE_NOTE = """NOTE | Cross over Hwy. 50
"""
ROUTE_TURNS_2 = """Straight at SIGNAL (N. Shingle Rd.)
Left on Meder Rd.
Left at SIGNAL (Cameron Park Dr.)
Right on Coach Ln.
Left into parking lot to finish at Round Table Pizza

"""
ROUTE_AFTER = """[AFTER]
**Finish:** Round Table Pizza, 3370 Coach Ln. Lunch together after the drive."""

# pause after each clip (seconds): short where the same screen carries on, longer at a new step
GAPS = {"intro": .8, "create": .5, "drive": .5, "who": .8, "donts": .8, "after": .6, "editor": .6}
GAP = .35

CLIPS = [
    ("intro", "Welcome to Car Rallies. In this video, we'll create a group drive from scratch: a short loop in "
              "Cameron Park. We'll enter the route using simple driving instructions, give the map a starting "
              "point, and let CarRallys figure out the mileages and positions for us. No measuring every turn by "
              "hand."),
    ("create", "Start from the main menu, at the top of every page, and click @c:Create."),
    ("drive", "Choose the kind of route to build: @c:Group Drive."),
    ("name", "This is the route editor. The only required field is the route name. Let's call this one "
             "@t:Cameron Park Pizza Loop."),
    ("optional", "Everything else is optional, but these details help people find your route in the library and "
                 "decide whether it's something they'd like to drive. Start with a short @t:description."),
    ("tags", "Set the @d:difficulty, and add a few @t:tags."),
    ("where", "Under Where it runs, identify the @s:starting and @f:finishing locations, along with the @w:town "
              "and @c:county. This helps people understand where the drive takes place."),
    ("who", "Routes start out @p:Private, so only you and any editors you add can see them. You can make the "
            "route public whenever you're ready to share it."),
    ("dos", "Before we write the route, let's look at a few tips. Good instructions make the drive easier to "
            "follow, and they help the map recognize each turn. @1:Keep each instruction clear and short. "
            "@2:Make it actionable, starting with what the driver does: right, left, bear, or straight. "
            "@3:And tie it to something easy to recognize, like a road, a sign, or an object."),
    ("controls", "@4:Use the intersection's traffic control, too. Right at STOP, Elm Street, is better than "
                 "right at Elm Street. The driver knows exactly which intersection to look for. Left at T is "
                 "even easier: just drive until the road ends. "
                 "@5:These details help Map & Measure, too. It looks for traffic controls like stop "
                 "signs, signals, and T intersections, along with the road names you provide."),
    ("donts", "Two things to avoid. @1:Don't be wordy. Say right on Elm Street, not make a right turn onto "
              "Elm Street. @2:And don't be vague. Continue on Elm Street doesn't tell the driver anything new, "
              "and gives the map nothing to follow."),
    ("routetext", "Now scroll down to the route text. Group drive is @g:already chosen."),
    ("before", "A group drive can have up to three sections. The first is @t:BEFORE, in square brackets. This is "
               "information for the participants, such as where to meet and when to leave. It prints in a box "
               "above the driving instructions."),
    ("start", "Next comes @r:ROUTE. This is where we put the driving instructions, one per line. The first line "
              "identifies the starting point. Begin with a vertical @b:bar, which tells CarRallys this line "
              "doesn't have a mileage. Then add two more @p:bars, followed by the starting point's latitude and "
              "longitude. You can get these coordinates from Google Maps by right-clicking the starting location "
              "and clicking the coordinates to copy them. This starting position is important. It gives "
              "Map & Measure a known place to begin following the route."),
    ("turns1", "Now the turns. Our @a:first driving instruction gets a mileage of zero. This is where everyone "
               "zeros their odometer, and where CarRallys starts measuring the route. @b:Then, left at the "
               "signal onto South Shingle Road."),
    ("note", "A line that starts with @n:NOTE isn't numbered. It's a heads-up for the driver, such as crossing "
             "over Highway fifty."),
    ("turns2", "Now we can add the rest of the turns. @a:Straight at the signal, with the cross street in "
               "parentheses. @b:Left on Meder Road. @c:Left at the signal, back onto Cameron Park Drive. "
               "@d:Right on Coach Lane. And the @e:last instruction takes us into the parking lot at our finish."),
    ("after", "Finally, @a:AFTER tells participants where the drive ends and what happens next. In our case, "
              "we'll finish at Round Table Pizza and get together for lunch."),
    ("mileages", "Notice that, apart from our starting zero, we haven't entered a single mileage. Now click "
                 "@c:Map & Measure. CarRallys will follow our instructions, turn by turn, and calculate "
                 "the mileages and positions."),
    ("result", "And there it is. CarRallys successfully followed @f:every instruction on the map. Our loop is "
               "about seven miles, with an estimated driving time of about fifteen minutes."),
    ("table", "@m:The route is drawn on the map, with a numbered pin for each instruction. @t:The table shows "
              "the calculated mileage, driving time, and average speed for each point along the route."),
    ("place", "One instruction still needs attention. Left into the parking lot doesn't identify a road, so the "
              "map can't determine exactly where that turn happens. Click @p:Place, then @m:click the map at the "
              "parking lot entrance. CarRallys measures the distance along the roads from the previous "
              "instruction."),
    ("use", "Every instruction is selected, so they'll all be brought into the editor. Their map positions are "
            "included too. These positions are used by Drive mode on the phone, and the driving times come along "
            "as well. Click @u:Use these in the editor."),
    ("editor", "Back in the editor, every instruction now has its @m:mileage and map position, and the "
               "@d:driving times have been filled in. Nothing has been saved yet, so click @s:Save to keep the "
               "changes."),
    ("outro", "And that's a complete group drive. We've created the route, written simple driving instructions, "
              "and let CarRallys calculate the mileages, positions, and driving times. One important reminder: "
              "the map follows road center lines, not your car's odometer. Before the event, drive the route "
              "using Drive & Measure to verify the mileages and make any adjustments. Your route is ready "
              "to share. Thanks for watching!"),
]

MARK = re.compile(r"@(\w+):")
# words the voice says better respelled
SOUNDS = {"CarRallys": "Car Rallies", "Meder": "Meeder", "STOP": "stop", "&": "and"}
KOKORO_SOUNDS = SOUNDS


def spoken(text, sounds=None):
    """(text for the voice, {mark: index of the word it's on})."""
    sounds = SOUNDS if sounds is None else sounds
    marks, words = {}, []
    for w in text.split():
        m = MARK.match(w)
        if m:
            marks[m.group(1)] = len(words)
            w = w[m.end():]
        core = w.strip(".,:;!?")
        if core in sounds:
            w = w.replace(core, sounds[core])
        words.append(w)
    return " ".join(words), marks


def subtitle(text):
    """The subtitle: the spoken text with the app's own spelling."""
    text = MARK.sub("", text)
    for a, b in (("Car Rallies", "CarRallys"), ("South Shingle Road", "S. Shingle Rd."),
                 ("Highway fifty", "Hwy. 50"), ("about fifteen minutes", "about 15 minutes"), ("seven miles", "7 miles"),
                 ("center lines", "centerlines"), ("Right at STOP, Elm Street,", "“Right at STOP (Elm St.)”"),
                 ("right at Elm Street", "“Right at Elm St.”"), ("Left at T", "“Left at T”"),
                 ("say right on Elm Street, not make a right turn onto Elm Street", "say “Right on Elm St.”, not "
                  "“Make a right turn onto Elm St.”"), ("Continue on Elm Street", "“Continue on Elm St.”"),
                 ("right, left, bear, or straight", "Right, Left, Bear or Straight")):
        text = text.replace(a, b)
    return text
