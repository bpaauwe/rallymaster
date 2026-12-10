"""TSD rally calculations. Distances in miles, speeds in mph, pauses in seconds."""
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from dataclasses import dataclass, field

def _r(x):
    """Round half up, like Excel's ROUND (Python's round() rounds halves to even)."""
    return int(math.floor(x + 0.5))


CP_RE = re.compile(r"\b(cp|checkpoint|check point)\b", re.I)
# Checkpoint kinds (1.3.0), from the general field's words: Richta's timing controls, timed from the last
# checkpoint (CP 2, the default) or from the out (CP 3 from out); off-course checkpoints on a trap (a
# penalty, never timed); and time checks (timed like CP 2, never scored).
TIME_CHECK_RE = re.compile(r"\b(time[ -]?check|TC)\b", re.I)
FROM_OUT_RE = re.compile(r"\bfrom[ -](the[ -])?out\b", re.I)
OFF_COURSE_RE = re.compile(r"\boff[ -]course\b", re.I)
CP_KINDS = ("last", "out", "off", "check")
CP_KIND_NAMES = {"last": "Timing control, from the last checkpoint", "out": "Timing control, from the out",
                 "off": "Off-course checkpoint", "check": "Time check (not scored)"}
UNTIMED = ("odo", "transit")                      # sections with no speeds, timing or checkpoints
TITLES = {"odo": "Odometer Check", "transit": "Transit Zone", "rally": "Rally"}
NEXTMIN = {"NEXTMIN", "NM", "NEXT MINUTE", "NEXT-MINUTE"}


@dataclass
class Row:
    line_no: int
    mileage: float | None   # rounded to 1/100 mile (what is shown and calculated); None = left blank
    instruction: str = ""
    speed: float | None = None
    pause: float = 0.0           # seconds (computed for NEXTMIN)
    mileage_raw: str = ""        # mileage exactly as entered (e.g. 3.456); kept for saving/export
    suffix: str = ""             # participant-visible text appended after pause and CAST (e.g. FLR)
    general: str = ""            # rally master notes / checkpoint flag (never on participant output)
    leg_dist: float = 0.0
    leg_sec: float = 0.0         # time from the previous instruction to this one
    cp_sec: float | None = None  # checkpoints only: time since the previous CP (or the segment start)
    arrive: float = 0.0          # elapsed seconds since segment start, at arrival
    depart: float = 0.0          # elapsed seconds after any pause
    arrive_clock: float = 0.0    # absolute clock seconds
    depart_clock: float = 0.0
    is_cp: bool = False             # any checkpoint: hidden from participants
    cp_kind: str = ""               # last | out | off | check (CP_KINDS)
    message: str = ""               # shown on a team's phone when the car passes it (live timing); never printed
    master_only: bool = False
    hide_mileage: bool = False   # mileage shown on rally master output only
    hide_leg: bool = False
    next_min: bool = False       # next-minute out (Richta: Flying Start Next Minute): wait for the next whole minute
    is_note: bool = False        # text-only line: no number, mileage, time, speed, pause or suffix
    is_out: bool = False         # out point that starts a timed leg
    heading: str = ""            # a title printed above this line (from a [RALLY: title] header that
                                 # continues the rally before it, so the timing runs on)
    out_kind: str = ""              # 'tod' | 'czt' | 'nextmin' | 'fixed' | 'rel'
    out_time: float | None = None   # clock seconds: the TOD, the arrival to assume, or a fixed time
    out_rel: float | None = None    # legacy '+N': seconds after the start of the preceding section
    where: tuple | None = None      # (lat, lon) where the instruction happens: a group drive's for drive mode,
                                    # a TSD checkpoint's or out point's from a measuring drive (never printed);
                                    # for TSD, the pin when one is set (what the phones time against)
    captured: tuple | None = None   # TSD: the position as captured or typed, when a pin replaces it
    pin: tuple | None = None        # TSD: a pin set by hand (pin=lat,lon), used instead of the captured position
    radius_ft: int | None = None    # TSD: how close counts (r=150ft); None: the phones' default
    direction: float | None = None  # TSD: counts only for a car heading this way, give or take 60 (dir=45)


@dataclass
class Segment:
    kind: str                    # 'odo' | 'transit' | 'rally'
    rows: list = field(default_factory=list)
    has_out: bool = False
    base: float = 0.0            # absolute clock seconds at the start of a timed segment
    out_note: str = ""           # rally master banner: how the out time was worked out
    out_arrival: float | None = None
    ends_route: bool = False     # a transit zone that runs to the finish (no out point needed)
    line_no: int = 0
    label: str = ""              # the section's own title, from a header like [TRANSIT: Lunch stop]

    @property
    def title(self):
        """The standard name of the section type (used in messages)."""
        return TITLES[self.kind]

    @property
    def heading(self):
        """The title printed on the sheets: the section's own title, if it has one."""
        return self.label or TITLES[self.kind]


def parse_pause(text: str) -> float:
    """Accepts seconds ('30'), 'mm:ss', or '30s' / '2m'."""
    t = text.strip().lower()
    if not t:
        return 0.0
    if ":" in t:
        m, s = t.split(":", 1)
        return int(m) * 60 + float(s)
    if t.endswith("m"):
        return float(t[:-1]) * 60
    return float(t.rstrip("s"))


def parse_clock(text: str) -> float:
    parts = [float(p) for p in (text or "00:00:00").split(":")]
    parts += [0] * (3 - len(parts))
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


HEADER_RE = re.compile(r"^\s*(title|subtitle|date|start(?:\s*time)?|car\s*zero(?:\s*time)?|type)\s*:\s*(.*?)\s*$", re.I)
# Group drive free-text sections: a line like 'Start: Bel Air Market' there is text, not a header
TEXT_SECTION_RE = re.compile(r"^\s*\[\s*(before|after)\b[^\]]*\]\s*$", re.I)


def extract_header(text: str):
    """Pull 'Title: ...', 'Subtitle: ...', 'Date: ...', 'Start time: ...' and 'Type: ...' lines out
    of the text (but not out of a group drive's [BEFORE] or [AFTER] text).
    Returns (meta, text). Header lines are blanked (not removed) so error line numbers stay right."""
    meta, out = {}, []
    in_text = False
    for line in text.splitlines():
        if re.fullmatch(r"\s*\[.*\]\s*", line):
            in_text = bool(TEXT_SECTION_RE.match(line))
        m = None if in_text else HEADER_RE.match(line)
        if m and "|" not in line:
            key = "start" if m.group(1).lower().startswith(("start", "car zero")) else m.group(1).lower()
            meta[key] = m.group(2)
            out.append("")
        else:
            out.append(line)
    return meta, "\n".join(out)


def parse_time_text(s: str) -> float:
    """'09:30', '09:30:15', '9:30 AM', '9:30pm' -> clock seconds. Raises ValueError."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(am|pm)?\s*", s, re.I)
    if not m:
        raise ValueError(f"can't read time '{s}'")
    h, mi, se = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    ap = (m.group(4) or "").lower()
    if ap == "pm" and h < 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    return h * 3600 + mi * 60 + se


def parse_out_time(text: str):
    """Out time of an OUTPOINT. Returns (kind, clock_seconds, relative_seconds).

      CZT +20         car zero time plus 20 minutes plus car number: the out time moves with the event's car
                      zero time (relative_seconds = the 20 minutes; `CZT` alone is +0)
      TOD 09:50       time of day plus car number: out time = 09:50 + car number (minutes)
                      (also written 'TOD + car number 09:50' or '09:50 + car')
      NEXTMIN [t]     Flying Start Next Minute (Richta): the next whole minute after arrival; optional t =
                      the arrival time to assume for the master's times
      09:51:00        fixed clock time for every car (older form)
      +20             minutes after the preceding section starts (older form)"""
    s = text.strip()
    bad = ValueError(f"can't read out time '{text}' (use CZT +20, TOD 09:50 or NEXTMIN)")
    try:
        m = re.fullmatch(r"CZT\s*(?:\+\s*(\d+(?:\.\d+)?))?", s.upper())
        if m:
            return "czt", None, float(m.group(1) or 0) * 60
        if s.startswith("+"):
            return "rel", None, float(s[1:]) * 60
        up = s.upper()
        m = re.match(r"(NEXTMIN|NEXT[ -]MINUTE|NM)\b\s*(.*)$", up)
        if m:
            rest = m.group(2).strip()
            return "nextmin", (parse_time_text(rest) if rest else None), None
        rest = re.sub(r"\b(TOD|CAR|NUMBER|NO)\b\.?|[+#]", " ", up).strip()
        clock = parse_time_text(rest)
        return ("tod" if re.search(r"\b(TOD|CAR)\b", up) else "fixed"), clock, None
    except ValueError:
        raise bad from None


def _mile(text):
    """'4.256' -> (4.26, False, '4.256'); '@4.256' -> (4.26, True, '4.256'); '' -> (None, False, '').

    Mileages may be entered to 1/1000 mile; they are displayed and calculated rounded
    (half up) to 1/100 mile. The entered text is returned too so it can be saved unchanged."""
    t = text.strip()
    hide = t.startswith("@")
    num = t.lstrip("@").strip()
    if not num:
        return None, hide, ""
    try:
        d = Decimal(num)
        if not d.is_finite():
            raise InvalidOperation
        return float(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), hide, num
    except InvalidOperation:
        raise ValueError(f"can't read mileage '{num}'") from None


def _finish(row):
    g = row.general
    if g.startswith("@"):                 # legacy marker; general is master-only anyway
        row.master_only, g = True, g[1:].strip()
    row.is_cp = bool(CP_RE.search(g) or TIME_CHECK_RE.search(g))
    if row.is_cp:
        row.cp_kind = ("check" if TIME_CHECK_RE.search(g) else "off" if OFF_COURSE_RE.search(g)
                       else "out" if FROM_OUT_RE.search(g) else "last")
    row.general = g
    return row


def set_cp_kind(general, kind):
    """The general field with its checkpoint words changed to `kind` (CP_KINDS), keeping the rest of it:
    'CP 2 - hidden' as 'out' is 'CP 2 from out - hidden'; as 'check' it's 'TIME CHECK - hidden'."""
    g = OFF_COURSE_RE.sub("", FROM_OUT_RE.sub("", general or ""))
    g = re.sub(r"\s{2,}", " ", g).strip()
    if kind == "check":
        if not TIME_CHECK_RE.search(g):
            g = CP_RE.sub("TIME CHECK", g, count=1) if CP_RE.search(g) else ("TIME CHECK " + g).strip()
        return re.sub(r"(TIME CHECK)\s+\d+\b", r"\1", g)            # a time check has no CP number
    g = TIME_CHECK_RE.sub("CP", g, count=1)
    if not CP_RE.search(g):
        g = ("CP " + g).strip()
    word = {"out": " from out", "off": " off course"}.get(kind, "")
    if word:
        m = re.search(r"\b(cp|checkpoint|check point)\b(\s*\d+)?", g, re.I)
        g = g[:m.end()] + word + g[m.end():]
    return g.strip()


WHERE_RE = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def parse_where(s):
    """'38.9412,-121.0360' -> (38.9412, -121.036); None if it isn't a position."""
    m = WHERE_RE.match(s or "")
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None


def _where(text, n, errors):
    """A line's position field: blank, or latitude,longitude (from a measuring drive; never printed).
    Anything else is reported, and the line is kept without a position."""
    if not text:
        return None
    p = parse_where(text)
    if p is None:
        errors.append(f"Line {n}: '{text}' isn't a position (latitude,longitude, like 38.9412,-121.0360), so it's ignored")
    return p


RADIUS_FT = (30, 600)                  # a TSD checkpoint's radius, when set
POS_RE = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)(?=\s|$)")


def parse_position(text):
    """A TSD line's position field: `38.9412,-121.0360 r=150ft dir=45 pin=38.9413,-121.0362`, every part
    optional. -> ({where, pin, radius_ft, direction}, problems)."""
    out, problems = {"where": None, "pin": None, "radius_ft": None, "direction": None}, []
    rest = text or ""
    m = POS_RE.match(rest)
    if m:
        out["where"] = parse_where(f"{m.group(1)},{m.group(2)}")
        if out["where"] is None:
            problems.append(f"'{m.group(0).strip()}' isn't a position")
        rest = rest[m.end():]
    elif rest.strip() and "=" not in rest.split()[0]:
        return out, [f"'{rest.strip()}' isn't a position (latitude,longitude, like 38.9412,-121.0360)"]
    for tok in rest.split():
        k, _, v = tok.partition("=")
        k = k.lower()
        if k == "pin" and parse_where(v):
            out["pin"] = parse_where(v)
        elif k == "r" and re.fullmatch(r"\d+(\.\d+)?(ft)?", v.lower()):
            ft = int(round(float(v.lower().removesuffix("ft"))))
            if RADIUS_FT[0] <= ft <= RADIUS_FT[1]:
                out["radius_ft"] = ft
            else:
                problems.append(f"the radius must be {RADIUS_FT[0]} to {RADIUS_FT[1]} ft")
        elif k == "dir" and re.fullmatch(r"\d+(\.\d+)?", v) and float(v) <= 360:
            out["direction"] = round(float(v) % 360, 1)
        else:
            problems.append(f"'{tok}' isn't understood (a position, r=150ft, dir=45 or pin=lat,lon)")
    return out, problems


def fmt_position(where=None, pin=None, radius_ft=None, direction=None):
    """The position field for parse_position()'s parts ('' if none)."""
    parts = [f"{where[0]:.6f},{where[1]:.6f}"] if where else []
    if radius_ft:
        parts.append(f"r={int(radius_ft)}ft")
    if direction is not None:
        parts.append(f"dir={direction:g}")
    if pin:
        parts.append(f"pin={pin[0]:.6f},{pin[1]:.6f}")
    return " ".join(parts)


def _position(row, text, n, errors):
    """Fill a TSD row's position fields from its position field."""
    if not text:
        return
    p, problems = parse_position(text)
    for x in problems:
        errors.append(f"Line {n}: in the position field, {x}, so it's ignored")
    row.captured, row.pin, row.radius_ft, row.direction = p["where"], p["pin"], p["radius_ft"], p["direction"]
    row.where = p["pin"] or p["where"]


def parse_input(text: str):
    """Returns (segments, errors).

    Sections: [ODOMETER CHECK], [TRANSIT], [RALLY]  (lines before any header are rally lines)
               A title after a colon replaces the printed heading: [TRANSIT: Lunch stop]
    Line:      mileage | instruction | speed | pause | suffix | general | position | message
    Note:      NOTE | text | general   (text in the instruction column only)
    Out point: OUTPOINT | mileage | instruction | out time | speed | suffix | general | position | message

    position and message are for live timing (1.3.0): where the line is, and what a team's phone shows when
    the car passes it. Neither is printed.
               out time = clock time (09:51:00) or +minutes after the section starts (+20)
    A leading @ on a mileage shows it on the rally master output only.
    Mileages may have up to 3 decimals; calculations and displays use them rounded to 0.01.
    Blank lines and lines starting with # are skipped."""
    segments, errors = [], []
    cur = None
    pending = ""                          # title for the next line of a continued rally

    def begin(kind, n, label=""):
        nonlocal cur, pending
        if kind == "rally" and cur is not None and cur.kind == "rally":
            # Consecutive rally headers continue the same timed run. A title goes on the segment
            # if nothing but its out point is in it yet, otherwise above the next line.
            if label:
                if any(not r.is_out for r in cur.rows):
                    pending = label
                else:
                    cur.label = label
            return
        pending = ""
        cur = Segment(kind, line_no=n, label=label)
        segments.append(cur)

    def add(row):
        nonlocal pending
        if pending:
            row.heading, pending = pending, ""
        cur.rows.append(row)

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(r"\[(.*)\]", line)
        if m:
            head, _, label = m.group(1).partition(":")
            name, label = head.lower(), label.strip()
            if "odo" in name:
                begin("odo", n, label)
            elif "transit" in name:
                begin("transit", n, label)
            elif "rally" in name:
                begin("rally", n, label)
            else:
                errors.append(f"Line {n}: unknown section '{line}'")
            continue
        parts = [p.strip() for p in line.split("|")]
        try:
            if parts[0].upper() == "NOTE":
                parts += [""] * (3 - len(parts))
                if cur is None:
                    begin("rally", n)
                add(Row(n, 0.0, parts[1], general=parts[2], is_note=True))
                continue
            if parts[0].upper() == "OUTPOINT":
                parts += [""] * (9 - len(parts))
                if not parts[3] or not parts[4]:
                    raise ValueError("OUTPOINT needs an out time and a speed")
                speed = float(parts[4])
                if speed <= 0:
                    raise ValueError("speed must be > 0")
                mile, hide, mtext = _mile(parts[1])
                kind, t, rel = parse_out_time(parts[3])
                out = _finish(Row(n, mile, parts[2], speed=speed, suffix=parts[5], general=parts[6],
                                  is_out=True, out_kind=kind, out_time=t, out_rel=rel,
                                  hide_mileage=hide, mileage_raw=mtext, message=parts[8]))
                _position(out, parts[7], n, errors)
                if cur is not None and cur.kind in UNTIMED:
                    cur.has_out = True
                cur = Segment("rally", rows=[out], line_no=n, label=pending)   # an out point always starts a timed leg
                pending = ""
                segments.append(cur)
                continue
            parts += [""] * (8 - len(parts))
            if cur is None:
                begin("rally", n)
            mile, hide, mtext = _mile(parts[0])
            row = Row(n, mile, parts[1], suffix=parts[4], general=parts[5], hide_mileage=hide,
                      mileage_raw=mtext, message=parts[7])
            _position(row, parts[6], n, errors)
            if cur.kind in UNTIMED:
                if parts[2] or parts[3]:
                    errors.append(f"Line {n}: speed/pause ignored in {cur.title.lower()}")
                _finish(row)
                if row.is_cp and row.cp_kind != "check":     # a time check may be anywhere (one at the start
                    errors.append(f"Line {n}: checkpoints are not allowed in a {cur.title.lower()}")  # shows a
                    row.is_cp, row.cp_kind = False, ""      # phone is timing); it's untimed here
                add(row)
                continue
            if parts[3].upper() in NEXTMIN:
                row.next_min = True
            else:
                row.pause = parse_pause(parts[3])
            row.speed = float(parts[2]) if parts[2] else None
            if row.speed is not None and row.speed <= 0:
                raise ValueError("speed must be > 0")
            _finish(row)
            if row.is_cp and (row.speed is not None or row.pause or row.next_min or row.suffix):
                errors.append(f"Line {n}: checkpoint lines are hidden from participants, so its "
                              f"speed/pause/suffix will not be printed for them")
            add(row)
        except ValueError as e:
            errors.append(f"Line {n}: {e} -> '{raw}'")
    segments = [s for s in segments if s.rows or s.kind in UNTIMED]
    for i, seg in enumerate(segments):
        if seg.kind in UNTIMED and not seg.has_out:
            if seg.kind == "transit" and i == len(segments) - 1:
                seg.ends_route = True        # a transit zone can run on to the finish
            else:
                errors.append(f"Line {seg.line_no}: {seg.title} has no OUTPOINT to end it")
    return segments, errors


def compute(segments, errors, start=0.0, car=0):
    """Fill in leg and clock times for each timed (rally) segment. Odometer checks and
    transit zones are never calculated; their OUTPOINT sets the next timed segment's clock.
    `start` is the car zero time (seconds): CZT out points count from it, and so do relative out times in
    the first section;
    `car` is the car number added to 'TOD + car number' out times."""
    ref = start
    for seg in segments:
        if seg.kind != "rally":
            continue
        first = seg.rows[0]
        if first.is_out:
            k = first.out_kind
            if k == "czt":                # car zero time (`start`) + minutes + car number
                first.out_time = start + first.out_rel
                seg.base = first.out_time + car * 60
            elif k == "tod":              # time of day + car number (minutes)
                seg.base = first.out_time + car * 60
            elif k == "nextmin":          # next whole minute after arrival
                seg.out_arrival = first.out_time if first.out_time is not None else ref
                seg.base = (_r(seg.out_arrival) // 60 + 1) * 60
            elif k == "rel":
                seg.base = ref + first.out_rel
            else:
                seg.base = first.out_time
        else:
            seg.base = ref
        speed, elapsed, prev, last_cp = None, 0.0, None, 0.0
        for r in seg.rows:
            if r.cp_kind == "off" or (r.cp_kind == "check" and speed is None and r.speed is None):
                # an off-course checkpoint is on a trap, off the route: never timed, mileage optional; a
                # time check before any speed (at the start, say) only shows the phone is timing
                r.arrive = r.depart = elapsed
                r.arrive_clock = r.depart_clock = seg.base + elapsed
                continue
            if r.mileage is None and not r.is_note:   # needed for timed output only
                errors.append(f"Line {r.line_no}: mileage is required for participant and rally master output")
                if r.speed is not None:
                    speed = r.speed
                r.arrive = r.depart = elapsed
                r.arrive_clock = r.depart_clock = seg.base + elapsed
                continue
            if r.is_note:                 # notes have no mileage and take no time
                r.arrive = r.depart = elapsed
                r.arrive_clock = r.depart_clock = seg.base + elapsed
                continue
            if prev is not None:
                if r.mileage < prev:
                    errors.append(f"Line {r.line_no}: mileage {r.mileage} is less than previous {prev}")
                r.leg_dist = max(_r((r.mileage - prev) * 100) / 100, 0)   # exact hundredths
                if r.leg_dist and speed:
                    r.leg_sec = int(r.leg_dist / speed * 3600)
            elapsed += r.leg_sec
            r.arrive = elapsed
            r.arrive_clock = seg.base + elapsed
            if r.is_cp:                   # time for this checkpoint: from the previous CP, or from
                # the start / out time if it is the first in the segment; a 'from out' timing control
                # always from the start / out time
                r.cp_sec = elapsed if r.cp_kind == "out" else elapsed - last_cp
                last_cp = elapsed
            if r.speed is not None:
                speed = r.speed
            elif speed is None:
                errors.append(f"Line {r.line_no}: no speed set yet")
            if r.next_min:                # Flying Start Next Minute: next whole minute after arrival
                arr = _r(r.arrive_clock)
                r.pause = ((arr // 60) + 1) * 60 - r.arrive_clock
            elapsed += r.pause
            r.depart = elapsed
            r.depart_clock = seg.base + elapsed
            prev = r.mileage
        ref = seg.base + elapsed          # next section's relative times count from here
    return segments, errors


def number_rows(segments):
    """Instruction numbers run on through every section. Out points are 'OUT', checkpoints 'CP'
    and notes get none."""
    n = 0
    for seg in segments:
        for r in seg.rows:
            if r.is_note:
                r.num = ""
            elif r.is_out:
                r.num = "OUT"
            elif r.is_cp:
                r.num = "CP"
            else:
                n += 1
                r.num = n


# A reference to another instruction: <TZ1> is replaced by the RI number of the line whose
# general (rally master notes) field has the word TZ1. Labels are not case-sensitive.
REF_RE = re.compile(r"<([A-Za-z][\w-]*)>")


def _label_re(label):
    """The label as a whole word in a general field (not the <label> reference itself)."""
    return re.compile(r"(?<![\w<-])" + re.escape(label) + r"(?![\w>-])", re.I)


def ref_targets(segments, errors):
    """{LABEL: row} for every <label> used in an instruction, suffix or general field that
    points at exactly one numbered instruction. Problems are added to errors. Call
    number_rows() first."""
    rows = [r for seg in segments for r in seg.rows]
    used = {}                                   # LABEL -> line number of its first use
    for r in rows:
        for text in (r.instruction, r.suffix, r.general):
            for m in REF_RE.finditer(text):
                used.setdefault(m.group(1).upper(), r.line_no)
    targets = {}
    for label, line in used.items():
        pat = _label_re(label)
        hits = [r for r in rows if pat.search(r.general)]
        if not hits:
            errors.append(f"Line {line}: <{label}> refers to no instruction - put {label} "
                          f"in the general field of the instruction it should point to")
        elif len(hits) > 1:
            errors.append(f"Line {line}: <{label}> is ambiguous - {label} is in the general field "
                          f"of lines " + ", ".join(str(r.line_no) for r in hits))
        elif not isinstance(hits[0].num, int):
            what = {"OUT": "an out point", "CP": "a checkpoint"}.get(hits[0].num, "a note")
            errors.append(f"Line {line}: <{label}> points to {what} (line {hits[0].line_no}), "
                          f"which has no RI number")
        else:
            targets[label] = hits[0]
    return targets


def fill_refs(text, targets):
    """Replace each <label> with its RI number; unknown labels are left as typed."""
    def sub(m):
        r = targets.get(m.group(1).upper())
        return str(r.num) if r is not None else m.group(0)
    return REF_RE.sub(sub, text)


def _hundredths(sec: float) -> int:
    """Seconds -> hundredths of a minute (1/100 min = 0.6 s), rounded half up."""
    return _r(sec * 100 / 60)


def fmt_clock(t: float, decimal=False) -> str:
    """Clock time: hh:mm:ss, or hh:mm.hh with decimal minutes (hundredths of a minute)."""
    if decimal:
        v = _hundredths(t) % 144000            # hundredths of a minute in a day
        return f"{v // 6000:02d}:{(v // 100) % 60:02d}.{v % 100:02d}"
    t = _r(t) % 86400
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def fmt_czt(rel_sec: float) -> str:
    """A CZT out time as written: 'CZT +20' (minutes after car zero time)."""
    return "CZT +%g" % round(rel_sec / 60, 2)


def fmt_tod(sec: float) -> str:
    """Time of day as typed on a sheet: '9:50' (seconds only if not zero)."""
    h, rem = divmod(_r(sec) % 86400, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}" + (f":{s:02d}" if s else "")


def fmt_ms(sec: float, decimal=False) -> str:
    """Duration for checkpoint legs: '20:00' (min:sec) or '20.00' (decimal minutes)."""
    if decimal:
        v = _hundredths(sec)
        return f"{v // 100}.{v % 100:02d}"
    m, s = divmod(_r(sec), 60)
    return f"{m}:{s:02d}"


def fmt_elapsed(sec: float, decimal=False) -> str:
    """Duration: h:mm:ss, or decimal minutes ('9.73')."""
    if decimal:
        return fmt_ms(sec, True)
    t = _r(sec)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def split_lines(text: str):
    """Instruction text -> list of lines. A literal backslash-n starts a new line;
    two in a row leave a blank line (paragraph break)."""
    return [p.strip() for p in text.split("\\n")]
