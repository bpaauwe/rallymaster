"""The [STOPS] section of a live event route: card stops, course markers, photo spots, questions.

One stop per line:

    key | kind | where | options | text | details

  key      a name for the stop, unique in the route: C1, P4, Q12 (a letter, then letters,
           digits, _ or -)
  kind     what the route type uses: photo, question, card or marker
  where    blank (no position yet; captured positions are kept outside the text),
           a position:  38.7421,-120.7987
           a mileage:   18.40
           an offset from a labeled route line:  @C1 +0.40  (C1 in that line's general field,
                        so the stop moves with the line when the route is edited)
           qr or code:  checked in at a staffed stop
  options  shown | hidden (default hidden: teams learn of the stop only when they reach it)
           r=200ft or r=60m: the check-in radius; a bare number is feet
           pts=5 or pts=-3: points (markers and questions)
           branch=NAME: the trap a marker belongs to
           unlock=KEY: a question opens when the team reaches that stop
           ans=red; maroon: accepted answers (questions). It must come last: it takes the rest
                  of the field.
  text     the marker message, the question, or a photo spot's name: short, for the
           team's list of spots
  details  photo spots only, optional: a longer description, shown under the photo when a
           team opens the spot. (For other kinds a | in the text is kept as part of it.)

The whole section is organizer-only. strip() removes it for everyone else (see routeinfo and
library): entrants never see stop positions or answers, wherever the route is shown or
downloaded. Distances are kept in meters, as GPS reports them.
"""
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

# Which options each stop kind takes (shown/hidden and r= are for every kind)
KIND_OPTIONS = {
    "photo": set(),
    "card": set(),
    "marker": {"pts", "branch"},
    "question": {"pts", "unlock", "ans"},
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
            else:
                raise ValueError(f"unknown option '{tok}'")
            given.add(name)
        except ValueError as e:
            errors.append(f"Line {stop.line_no}: {e}")
    for name in sorted(given - {"r"} - KIND_OPTIONS.get(stop.kind, set())):
        errors.append(f"Line {stop.line_no}: {name}= isn't used by {stop.kind} stops")


def parse(lines, stop_kinds, route_rows=()):
    """[STOPS] section lines -> (stops, errors).

    lines: (line number, text) pairs. stop_kinds: the kinds this route type allows.
    route_rows: the route's tsd.Row objects, to place @LABEL offsets (labels are words in a
    line's general field, as for <LABEL> references)."""
    stops, errors, seen = [], [], {}
    for n, raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        parts += [""] * (5 - len(parts))
        key, kind = parts[0], parts[1].lower()
        details = ""
        if kind == "photo" and len(parts) > 5:
            details, parts = " | ".join(parts[5:]), parts[:5]   # name | description
        elif len(parts) > 5:
            parts = parts[:4] + [" | ".join(parts[4:])]         # a | in the text is kept
        if not KEY_RE.match(key):
            errors.append(f"Line {n}: a stop line is key | kind | where | options | text, and the key "
                          f"('{key}') should be a letter followed by letters or digits")
            continue
        if kind not in stop_kinds:
            allowed = " or ".join(stop_kinds)
            errors.append(f"Line {n}: '{parts[1]}' stops aren't used in this route type (use {allowed})")
            continue
        if key.upper() in seen:
            errors.append(f"Line {n}: stop {key} is already used on line {seen[key.upper()]}")
            continue
        seen[key.upper()] = n
        stop = Stop(n, key, kind, text=parts[4], details=details)
        _where(stop, parts[2], errors)
        _options(stop, parts[3], errors)
        stops.append(stop)

    for s in stops:
        if s.unlock and s.unlock not in seen:
            errors.append(f"Line {s.line_no}: unlock={s.unlock} names no stop")
        if s.place == "offset":
            pat = tsd._label_re(s.ref)
            hits = [r for r in route_rows if pat.search(r.general or "")]
            if not hits:
                errors.append(f"Line {s.line_no}: @{s.ref} refers to no route line - put {s.ref} in the "
                              f"label field of the line it should follow")
            elif len(hits) > 1:
                errors.append(f"Line {s.line_no}: @{s.ref} is ambiguous - {s.ref} is on lines "
                              + ", ".join(str(r.line_no) for r in hits))
            elif hits[0].mileage is None:
                errors.append(f"Line {s.line_no}: @{s.ref}'s line has no mileage yet, so the stop can't be placed")
            else:
                s.mileage = round(hits[0].mileage + s.offset, 2)
    return stops, errors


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
