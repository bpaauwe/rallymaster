"""The [STOPS] section of a live event route: card stops, course markers, photo spots, questions.

One stop per line:

    key | kind | where | options | text | details

  key      a name for the stop, unique in the route: C1, P4, Q12 (a letter, then letters,
           digits, _ or -)
  kind     what the route type uses: photo, question, card, marker or place
  where    blank (no position yet; captured positions are kept outside the text),
           a position:  38.7421,-120.7987
           a mileage:   18.40
           an offset from a labeled route line:  @C1 +0.40  (C1 in that line's general field,
                        so the stop moves with the line when the route is edited)
           qr or code:  checked in at a staffed stop
  options  shown | hidden (default hidden: teams learn of the stop only when they reach it)
           along: a question with no one place (counting signs along the way, a picture of a
                  windmill): a measuring drive doesn't ask for its position
           r=200ft or r=60m: the check-in radius; a bare number is feet
           pts=5 or pts=-3: points (markers and questions)
           branch=NAME: the trap a marker belongs to (one word: Mill-Rd)
           dir=85: a marker counts only for a car heading this way (degrees from north, give or
                  take 60); left out, from any direction
           unlock=KEY: a question opens when the team reaches that stop
           type=text | number | photo: a question's kind (text if left out; multiple choice when
                  it has choices)
           within=1: a number question also accepts answers this far either side
           ans=red; maroon: accepted answers (questions). It must come last: it takes the rest
                  of the field.
           found=button | auto: how a clue trail place is found (button if left out): the team
                  presses We've found it at the place, or the phone finds it as it comes near
           how=auto | mark | staff: how a card stop's card is got (auto if left out; staff for a
                  stop placed qr or code): automatic as the car passes, the team taps "I'm here"
                  at the stop, or a helper there deals it. A hidden card stop can't be mark.
  text     the marker message, the question, or a photo spot's name: short, for the
           team's list of spots
  details  photo spots and card stops: an optional description (under the photo when a team opens
           the spot; what to look for at a card stop). Markers: the message shown when it's found. Questions: the choices of a multiple-choice question, separated by ;
           (For other kinds a | in the text is kept as part of it.)

A clue trail place takes more fields after its name:

    P4 | place | where | options | name | clue | when found | check question | hint

  clue            what teams read to find this place (shown on finding the place before it)
  when found      shown once they find it: the place's story
  check question  asked at the place; its answer is ans= (any of several, separated by ;)
  hint            for a team that's stuck
A line break in the clue or the story is written \n, so each place stays on one line.
The first place is the start and the last the finish. Places are 10 points unless pts= says.

A question placed @LABEL is shown to teams as "Near instruction N" (no mileage needed); a
question's points default to 1.

Since Dec 2026 a saved route keeps its stops in the route_stops table (stopstore.py), not in its
text: this format is how stops are imported (a [STOPS] section typed or pasted into the route
editor, or in a route file) and exported (route files for the route's editors). parse_lines()
reads lines, resolve() places them against the route's lines, and to_line() writes a stop back
out; Stop <-> table row is options_of() and stop_from(). Any [STOPS] text still in a route is
organizer-only: strip() removes it for everyone else (see routeinfo and library). Distances are
kept in meters, as GPS reports them.
"""
import json
import re
from dataclasses import dataclass, field

import tsd

FT = 0.3048
KEY_RE = re.compile(r"^[A-Za-z][\w-]*$")
COORDS_RE = re.compile(r"^(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)$")
OFFSET_RE = re.compile(r"^@([A-Za-z][\w-]*)\s*(?:([+-])\s*(\d*\.?\d+))?$")
MILEAGE_RE = re.compile(r"^\d*\.?\d+$")
DIST_RE = re.compile(r"^(\d*\.?\d+)\s*(ft|feet|m|meters?|metres?)?$", re.I)
SECTION_RE = re.compile(r"^\s*\[\s*stops\b[^\]]*\]\s*$", re.I)
HEADER_RE = re.compile(r"^\s*\[.*\]\s*$")
MAX_RADIUS_M = 2000
HOWS = ("auto", "mark", "staff")          # card stops: automatic, I'm here, staffed
CARD_RADIUS_M = 45.7                      # a card stop's radius when none is given (150 ft)
MARKER_RADIUS_M = 36.6                    # a course marker's (120 ft)
MARKER_POINTS = 5                         # a marker's points when none are given (on course)
DIR_TOLERANCE = 60                        # a marker's direction counts give or take this many degrees
PLACE_RADIUS_M = 18.3                     # a clue trail place's (60 ft: found on foot)
PLACE_POINTS = 10                         # a place's points when none are given
FOUND = ("button", "auto")                # clue trail places: We've found it, or automatic

# Which options each stop kind takes (shown/hidden and r= are for every kind)
KIND_OPTIONS = {
    "photo": set(),
    "card": {"how"},
    "marker": {"pts", "branch", "dir"},
    "question": {"pts", "unlock", "ans", "type", "within"},
    "place": {"pts", "ans", "found"},
}


@dataclass
class Stop:
    line_no: int
    key: str
    kind: str
    where: str = ""               # as typed
    place: str = ""               # '' | 'coords' | 'mileage' | 'offset' | 'qr' | 'code'
    lat: float | None = None
    lon: float | None = None
    mileage: float | None = None  # a mileage, or an offset worked out from its labeled line
    ref: str = ""                 # offset: the label (upper case)
    offset: float = 0.0           # offset: miles after (+) or before (-) the labeled line
    shown: bool = False
    radius_m: float | None = None
    points: int | None = None
    branch: str = ""
    unlock: str = ""
    answers: list = field(default_factory=list)
    text: str = ""
    details: str = ""             # photo spots: the description under the photo
    qtype: str = ""               # questions: text | number | choice | photo
    within: float | None = None   # number questions: the tolerance either side
    choices: list = field(default_factory=list)   # multiple-choice questions
    near: int | None = None       # @LABEL: the instruction number of the labeled line
    how: str = ""                 # card stops: auto | mark | staff
    direction: float | None = None   # markers: the direction of travel that counts, degrees from north
    story: str = ""               # places: shown when the team finds it
    check: str = ""               # places: the check question (its answers are in answers)
    hint: str = ""                # places: for a team that's stuck
    found: str = ""               # places: button | auto
    along: bool = False           # questions: no one place (Drive & Measure doesn't ask for its position)


def parse_distance(text):
    """'200ft', '200', '60m' -> meters (a bare number is feet). Raises ValueError."""
    m = DIST_RE.match(text.strip())
    if not m:
        raise ValueError(f"can't read distance '{text}' (use feet like 200ft, or meters like 60m)")
    value, unit = float(m.group(1)), (m.group(2) or "ft").lower()
    meters = value if unit.startswith("m") else value * FT
    if not 0 < meters <= MAX_RADIUS_M:
        raise ValueError(f"distance '{text}' is out of range (up to {MAX_RADIUS_M} m)")
    return round(meters, 1)


def _where(stop, text, errors):
    t = text.strip()
    stop.where = t
    if not t:
        return
    low = t.lower()
    if low in ("qr", "code"):
        stop.place = low
        return
    m = COORDS_RE.match(t)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            stop.place, stop.lat, stop.lon = "coords", lat, lon
        else:
            errors.append(f"Line {stop.line_no}: position '{t}' is out of range (latitude, then longitude)")
        return
    m = OFFSET_RE.match(t)
    if m:
        stop.place, stop.ref = "offset", m.group(1).upper()
        if m.group(3):
            stop.offset = float(m.group(3)) * (-1 if m.group(2) == "-" else 1)
        return
    if MILEAGE_RE.match(t):
        stop.place, stop.mileage = "mileage", round(float(t), 2)
        return
    errors.append(f"Line {stop.line_no}: can't read where '{t}' (a position like 38.7421,-120.7987, "
                  f"a mileage, @LABEL +0.40, qr or code)")


def _options(stop, text, errors):
    opts = text.strip()
    m = re.search(r"(?:^|\s)ans=(.*)$", opts, re.I)
    given = set()
    if m:
        stop.answers = [a.strip() for a in m.group(1).split(";") if a.strip()]
        opts = opts[:m.start()]
        given.add("ans")
    for tok in opts.split():
        low = tok.lower()
        if low in ("shown", "hidden"):
            stop.shown = low == "shown"
            continue
        if low == "along":
            if stop.kind != "question":
                errors.append(f"Line {stop.line_no}: along is for questions only")
            stop.along = stop.kind == "question"
            continue
        name, eq, value = tok.partition("=")
        name = name.lower()
        try:
            if not eq or not value:
                raise ValueError(f"unknown option '{tok}'")
            if name == "r":
                stop.radius_m = parse_distance(value)
            elif name == "pts":
                if not re.fullmatch(r"[+-]?\d+", value):
                    raise ValueError(f"pts must be a whole number, not '{value}'")
                stop.points = int(value)
            elif name == "branch":
                if not KEY_RE.match(value):
                    raise ValueError(f"branch name '{value}' should be a letter followed by letters or digits")
                stop.branch = value
            elif name == "unlock":
                stop.unlock = value.upper()
            elif name == "type":
                if value.lower() not in ("text", "number", "photo"):
                    raise ValueError(f"type must be text, number or photo, not '{value}'")
                stop.qtype = value.lower()
            elif name == "dir":
                try:
                    d = float(value)
                except ValueError:
                    raise ValueError(f"dir must be degrees from north (0 to 359), not '{value}'") from None
                if not 0 <= d <= 360:
                    raise ValueError(f"dir must be degrees from north (0 to 359), not '{value}'")
                stop.direction = round(d % 360, 1)
            elif name == "found":
                if value.lower() not in FOUND:
                    raise ValueError(f"found must be button or auto, not '{value}'")
                stop.found = value.lower()
            elif name == "how":
                if value.lower() not in HOWS:
                    raise ValueError(f"how must be auto, mark or staff, not '{value}'")
                stop.how = value.lower()
            elif name == "within":
                try:
                    stop.within = float(value)
                except ValueError:
                    raise ValueError(f"within must be a number, not '{value}'") from None
                if stop.within < 0:
                    raise ValueError("within can't be negative")
            else:
                raise ValueError(f"unknown option '{tok}'")
            given.add(name)
        except ValueError as e:
            errors.append(f"Line {stop.line_no}: {e}")
    for name in sorted(given - {"r"} - KIND_OPTIONS.get(stop.kind, set())):
        errors.append(f"Line {stop.line_no}: {name}= isn't used by {stop.kind} stops")


def _question(stop, errors):
    """A question's kind, choices and answers, checked against each other."""
    n = stop.line_no
    if not stop.text:
        errors.append(f"Line {n}: question {stop.key} has no question text")
    if stop.details:
        stop.choices = [c.strip() for c in stop.details.split(";") if c.strip()]
        stop.details = ""
        if stop.qtype in ("number", "photo"):
            errors.append(f"Line {n}: a {stop.qtype} question can't have choices")
        elif len(stop.choices) < 2:
            errors.append(f"Line {n}: a multiple-choice question needs at least two choices, separated by ;")
        else:
            stop.qtype = "choice"
            low = [c.lower() for c in stop.choices]
            if len(set(low)) != len(low):
                errors.append(f"Line {n}: the same choice is listed twice")
            if len(stop.answers) != 1:
                errors.append(f"Line {n}: give the right choice with ans= (one of: {'; '.join(stop.choices)})")
            elif stop.answers[0].lower() not in low:
                errors.append(f"Line {n}: ans={stop.answers[0]} isn't one of the choices ({'; '.join(stop.choices)})")
    stop.qtype = stop.qtype or "text"
    if stop.qtype == "number":
        for a in stop.answers:
            try:
                float(a)
            except ValueError:
                errors.append(f"Line {n}: a number question's answer must be a number, not '{a}'")
    elif stop.within is not None:
        errors.append(f"Line {n}: within= is only for number questions (add type=number)")
    if stop.qtype == "photo" and stop.answers:
        errors.append(f"Line {n}: a photo question is graded by hand, so it takes no ans=")
    if stop.points is not None and stop.points < 0:
        errors.append(f"Line {n}: a question's points can't be negative (nothing is deducted in a Q&A rally)")
    if stop.points is None:
        stop.points = 1


def _card(stop, errors):
    """A card stop's way of getting the card, checked against where it is and whether it's shown."""
    n = stop.line_no
    if stop.place in ("qr", "code"):
        if stop.how and stop.how != "staff":
            errors.append(f"Line {n}: a card stop placed {stop.place} is staffed, so how= must be staff")
        stop.how = "staff"
    stop.how = stop.how or "auto"
    if stop.how == "mark" and not stop.shown:
        errors.append(f"Line {n}: a hidden card stop can't be how=mark: teams can't tap I'm here at a stop "
                      f"they don't know about (make it shown, or auto or staff)")


def _marker(stop, errors):
    """A course marker: always hidden, +5 unless its points are given."""
    if stop.shown:
        errors.append(f"Line {stop.line_no}: a course marker is always hidden: teams learn of it when they pass it")
    if stop.place in ("qr", "code"):
        errors.append(f"Line {stop.line_no}: a course marker needs a position, not {stop.place}")
    if stop.points is None:
        stop.points = MARKER_POINTS


def _place(stop, errors):
    """A clue trail place: 10 points unless given, found with the button unless auto; a check
    question needs its answer, and an answer needs its question."""
    n = stop.line_no
    if stop.place in ("qr", "code"):
        errors.append(f"Line {n}: a clue trail place needs a position, not {stop.place}")
    if stop.shown:
        errors.append(f"Line {n}: shown isn't used by places: teams see one place's clue at a time")
    if not stop.text:
        errors.append(f"Line {n}: place {stop.key} has no name")
    if stop.points is not None and stop.points < 1:
        errors.append(f"Line {n}: a place's points must be 1 or more")
    stop.points = PLACE_POINTS if stop.points is None else stop.points
    stop.found = stop.found or "button"
    if stop.check and not stop.answers:
        errors.append(f"Line {n}: give the check question's answer with ans=")
    if stop.answers and not stop.check:
        errors.append(f"Line {n}: ans= needs a check question (the 8th field)")
    if stop.check and stop.found == "auto":
        errors.append(f"Line {n}: a check question needs found=button: it's asked when the team presses We've found it")


def parse(lines, stop_kinds, route_rows=()):
    """[STOPS] section lines -> (stops, errors).

    lines: (line number, text) pairs. stop_kinds: the kinds this route type allows.
    route_rows: the route's tsd.Row objects, to place @LABEL offsets (labels are words in a
    line's general field, as for <LABEL> references)."""
    stops, errors, _ = parse_lines(lines, stop_kinds)
    return stops, errors + resolve(stops, route_rows)


def parse_lines(lines, stop_kinds):
    """[STOPS] lines -> (stops, errors, bad): bad is the set of line numbers with a problem of their
    own (a line that isn't a stop, or a stop with a mistake in it). Placing stops on the route,
    and unlock= naming another stop, are resolve()'s."""
    stops, errors, seen, bad = [], [], {}, set()
    for n, raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        parts += [""] * (5 - len(parts))
        key, kind = parts[0], parts[1].lower()
        details = ""
        extra = ["", "", ""]
        if kind == "place" and len(parts) > 5:                  # clue | when found | check question | hint
            details = parts[5].replace("\\n", "\n")
            extra = (parts[6:9] + ["", "", ""])[:3]
            extra[0] = extra[0].replace("\\n", "\n")
            if len(parts) > 9:
                extra[2] = " | ".join(parts[8:])
            parts = parts[:5]
        elif kind in ("photo", "question", "card", "marker") and len(parts) > 5:
            details, parts = " | ".join(parts[5:]), parts[:5]   # name | description, or the choices
        elif len(parts) > 5:
            parts = parts[:4] + [" | ".join(parts[4:])]         # a | in the text is kept
        if not KEY_RE.match(key):
            errors.append(f"Line {n}: a stop line is key | kind | where | options | text, and the key "
                          f"('{key}') should be a letter followed by letters or digits")
            bad.add(n)
            continue
        if kind not in stop_kinds:
            allowed = " or ".join(stop_kinds)
            errors.append(f"Line {n}: '{parts[1]}' stops aren't used in this course type (use {allowed})")
            bad.add(n)
            continue
        if key.upper() in seen:
            errors.append(f"Line {n}: stop {key} is already used on line {seen[key.upper()]}")
            bad.add(n)
            continue
        seen[key.upper()] = n
        stop = Stop(n, key, kind, text=parts[4], details=details, story=extra[0], check=extra[1], hint=extra[2])
        mine = []
        _where(stop, parts[2], mine)
        _options(stop, parts[3], mine)
        if kind == "question":
            _question(stop, mine)
        elif kind == "card":
            _card(stop, mine)
        elif kind == "marker":
            _marker(stop, mine)
        elif kind == "place":
            _place(stop, mine)
        if mine:
            bad.add(n)
            errors += mine
        stops.append(stop)
    return stops, errors, bad


def resolve(stops, route_rows=()):
    """Place stops on the route: an @LABEL stop gets the instruction number (near) and mileage of
    its labeled line. Returns the problems (a label on no line, or on more than one)."""
    errors, seen = [], {s.key.upper() for s in stops}
    numbers, n_ = {}, 0                       # instruction numbers, as the sheets number them
    for r in route_rows:
        if not r.is_note:
            n_ += 1
            numbers[id(r)] = n_
    for s in stops:
        if s.unlock and s.unlock not in seen:
            errors.append(f"Line {s.line_no}: unlock={s.unlock} names no stop")
        if s.place == "offset":
            pat = tsd._label_re(s.ref)
            hits = [r for r in route_rows if pat.search(r.general or "")]
            if not hits:
                errors.append(f"Line {s.line_no}: @{s.ref} refers to no course line - put {s.ref} in the "
                              f"label field of the line it should follow")
            elif len(hits) > 1:
                errors.append(f"Line {s.line_no}: @{s.ref} is ambiguous - {s.ref} is on lines "
                              + ", ".join(str(r.line_no) for r in hits))
            else:
                s.near = numbers.get(id(hits[0]))
                if hits[0].mileage is not None:
                    s.mileage = round(hits[0].mileage + s.offset, 2)
                elif s.kind != "question":       # a question only needs to know which instruction
                    errors.append(f"Line {s.line_no}: @{s.ref}'s line has no mileage yet, so the stop can't be placed")
    return errors


# ---------------------------------------------------------------- a stop as a table row, and as text

def options_of(stop):
    """A stop's own options, for route_stops.options_json (only what's set)."""
    o = {}
    if stop.shown:
        o["shown"] = True
    if stop.along:
        o["along"] = True
    for name in ("radius_m", "points", "within", "direction"):
        if getattr(stop, name) is not None:
            o[name] = getattr(stop, name)
    for name in ("branch", "unlock", "qtype", "how", "story", "check", "hint", "found"):
        if getattr(stop, name):
            o[name] = getattr(stop, name)
    for name in ("answers", "choices"):
        if getattr(stop, name):
            o[name] = list(getattr(stop, name))
    return o


def stop_from(row, n=None):
    """A route_stops (or stop_drafts) row -> Stop. Not placed yet: see resolve()."""
    stop = Stop(n if n is not None else row["seq"], row["stop_key"], row["kind"], text=row["title"] or "",
                details=row["details"] or "")
    _where(stop, row["place"] or "", [])
    o = json.loads(row["options_json"] or "{}")
    stop.shown = bool(o.get("shown"))
    stop.along = bool(o.get("along")) and stop.kind == "question"
    for name in ("radius_m", "points", "within", "branch", "unlock", "qtype", "how", "direction", "story", "check",
                 "hint", "found"):
        if name in o:
            setattr(stop, name, o[name])
    stop.answers, stop.choices = list(o.get("answers") or []), list(o.get("choices") or [])
    if stop.kind == "question":
        stop.qtype = stop.qtype or ("choice" if stop.choices else "text")
        stop.points = 1 if stop.points is None else stop.points
    if stop.kind == "card":
        stop.how = stop.how or ("staff" if stop.place in ("qr", "code") else "auto")
    if stop.kind == "marker":
        stop.points = MARKER_POINTS if stop.points is None else stop.points
    if stop.kind == "place":
        stop.points = PLACE_POINTS if stop.points is None else stop.points
        stop.found = stop.found or "button"
    return stop


def _num(x):
    return f"{x:g}" if isinstance(x, float) else str(x)


def to_line(stop):
    """A stop as a [STOPS] line, in the order parse_lines() reads (ans= last)."""
    opts = ["shown"] if stop.shown else []
    if stop.along:
        opts.append("along")
    if stop.radius_m is not None:
        opts.append(f"r={_num(stop.radius_m)}m")
    if stop.points is not None and not (stop.kind == "question" and stop.points == 1) \
            and not (stop.kind == "place" and stop.points == PLACE_POINTS):
        opts.append(f"pts={stop.points}")
    if stop.branch:
        opts.append(f"branch={stop.branch}")
    if stop.direction is not None:
        opts.append(f"dir={_num(stop.direction)}")
    if stop.unlock:
        opts.append(f"unlock={stop.unlock}")
    if stop.qtype in ("number", "photo"):
        opts.append(f"type={stop.qtype}")
    if stop.within is not None:
        opts.append(f"within={_num(stop.within)}")
    if stop.kind == "card" and stop.how:
        opts.append(f"how={stop.how}")
    if stop.kind == "place" and stop.found == "auto":
        opts.append("found=auto")
    if stop.answers:
        opts.append("ans=" + "; ".join(stop.answers))
    parts = [stop.key, stop.kind, stop.where or "", " ".join(opts), stop.text or ""]
    if stop.kind == "place":
        parts += [(stop.details or "").replace("\n", "\\n"), (stop.story or "").replace("\n", "\\n"),
                  stop.check or "", stop.hint or ""]
    elif stop.choices:
        parts.append("; ".join(stop.choices))
    elif stop.kind in ("photo", "card", "marker") and stop.details:
        parts.append(stop.details)
    while len(parts) > 2 and not parts[-1]:
        parts.pop()
    line = " | ".join(parts)
    while "|  |" in line:
        line = line.replace("|  |", "| |")
    return line


def section(stop_list, heading="[STOPS]"):
    """A [STOPS] section for these stops ('' for none)."""
    if not stop_list:
        return ""
    return "\n".join([heading] + [to_line(s) for s in stop_list]) + "\n"


def take_section(text, stop_kinds):
    """Split the [STOPS] section(s) out of route text. Returns (text, stops, errors): the text
    keeps only lines that couldn't be read (under their [STOPS] heading, so they can be fixed),
    and the stops are the ones that could. Line numbers in errors count lines of `text`."""
    lines = (text or "").splitlines()
    inside, section_lines = False, []
    for n, line in enumerate(lines, 1):
        if HEADER_RE.match(line):
            inside = bool(SECTION_RE.match(line))
            continue
        if inside and line.strip() and not line.strip().startswith("#"):
            section_lines.append((n, line))
    if not section_lines and not has_section(text):
        return text, [], []
    found, errors, bad = parse_lines(section_lines, stop_kinds)
    found = [s for s in found if s.line_no not in bad]
    out, inside = [], False
    for n, line in enumerate(lines, 1):
        if HEADER_RE.match(line):
            inside = bool(SECTION_RE.match(line))
            if inside and not any(b > n and _in_section(lines, n, b) for b in bad):
                continue
            out.append(line)
            continue
        if inside and n not in bad:
            continue
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    kept = "\n".join(out)
    return (kept + "\n" if (text or "").endswith("\n") and out else kept), found, errors


def _in_section(lines, head_n, n):
    """Is line n inside the section whose heading is line head_n (no other heading between)?"""
    return not any(HEADER_RE.match(lines[i - 1]) for i in range(head_n + 1, n))

def strip(text):
    """The route text without its [STOPS] section: what anyone who can't edit the route sees.
    The section runs from its header to the next section header or the end of the text."""
    out, skipping = [], False
    for line in (text or "").splitlines():
        if HEADER_RE.match(line):
            skipping = bool(SECTION_RE.match(line))
        if not skipping:
            out.append(line)
    stripped = "\n".join(out)
    return stripped + "\n" if (text or "").endswith("\n") and out else stripped


def has_section(text):
    return any(SECTION_RE.match(line) for line in (text or "").splitlines())
