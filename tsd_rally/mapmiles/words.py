"""Reading driving instructions: road names, turns, landmarks, and where one instruction holds
several turns (split_instruction). From Bob Paauwe's prototype (prototype/route-mileages/route_mileage.py
on the prototype/map-mileages branch), without its osmnx road walker; planner.py follows the
instructions on the road map (docs/design/map-mileages.md)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

METERS_PER_MILE = 1609.344
LANDMARK_RADIUS_M = 45      # stop line / signal to the centre of the junction
BEARING_REACH_M = 25        # distance over which a road's heading is measured
MAX_LEG_MILES = 60          # give up on an instruction after this far
LOOSE_GRACE_M = 1609        # how far past a near-match to look for an exact one

# ---------------------------------------------------------------- parsing

SUFFIXES = {
    "rd": "road", "st": "street", "hwy": "highway", "blvd": "boulevard",
    "ave": "avenue", "av": "avenue", "dr": "drive", "ln": "lane", "ct": "court",
    "pkwy": "parkway", "cir": "circle", "pl": "place", "ter": "terrace",
    "trl": "trail", "wy": "way", "rte": "route", "expy": "expressway",
}
ROAD_TYPES = set(SUFFIXES.values()) | {"way", "loop", "grade"}
DIRECTIONS = {"n": "north", "s": "south", "e": "east", "w": "west",
              "mt": "mount"}
LANDMARKS = {"STOP": r"(?<!pit )\bstop\b", "SIGNAL": r"\b(signal|traffic light|light)s?\b"}
LANDMARK_TAGS = {"STOP": "stop", "SIGNAL": "traffic_signals"}


@dataclass
class Move:
    """One thing the driver does. kind is TURN, CROSS, ENTER (a lot) or EXIT."""
    kind: str
    side: str | None = None        # RIGHT, LEFT or STRAIGHT
    road: str | None = None        # road turned onto, or crossed
    toward: str | None = None      # road the instruction says to continue to
    landmark: str | None = None    # STOP or SIGNAL
    place: str | None = None       # business or lot name for ENTER


@dataclass
class Step:
    number: int                    # 0 for the 'Start at ...' line
    text: str
    moves: list[Move] = field(default_factory=list)


EVENT = re.compile(r"\b(left|right|straight)\b|\bcross\s+(?!over\b|under\b)", re.I)
NAME_ENDS = {"to", "and", "at", "then", "under", "over", "toward", "towards", "for",
             "until", "past", "through", "in", "on", "onto"}


def _road_after(words: str, text: str) -> str | None:
    """Road name following one of the given words, e.g. 'onto|on'."""
    m = re.search(rf"\b(?:{words})\s+(?:the\s+)?(.*)", text, re.I | re.S)
    if not m:
        return None
    out = []
    for token in m.group(1).split():
        bare = re.sub(r"[^\w]", "", token).lower()
        if bare in NAME_ENDS:
            break
        out.append(token.strip(",;"))
        full = SUFFIXES.get(bare, bare)
        if full in ("highway", "route") and len(out) == 1:
            continue
        if (full in ROAD_TYPES and len(out) > 1) or token[-1] in ",;" or (
                token[-1] == "." and len(bare) > 3):
            break
    return " ".join(out).strip(" .") or None


def parse_instruction(text: str, number: int = 0, toward: str | None = None) -> Step:
    """toward is the road the previous instruction was heading for, if any."""
    step = Step(number, text.strip())
    # 'to X parking lot (right turn)' means 'right into X parking lot'
    core = re.sub(r"\b(?:to|at)\s+((?:(?!\bto\b)[^.(]|\.(?=\S))+?parking lot)\s*\(\s*(right|left)[^)]*\)",
                  r"\2 into \1", text, flags=re.I)
    core = re.sub(r"\((at [^)]*)\)", r"\1", core, flags=re.I)
    core = re.sub(r"\([^)]*\)", " ", core)
    events = list(EVENT.finditer(core))
    for m, following in zip(events, events[1:] + [None]):
        tail = core[m.end():following.start() if following else len(core)]
        if not m.group(1):
            step.moves.append(Move("CROSS", "STRAIGHT", _road_after("x", "x " + tail)))
            continue
        move = Move("TURN", m.group(1).upper(), _road_after("onto|on", tail),
                    _road_after("to", tail))
        for name, pattern in LANDMARKS.items():
            if re.search(pattern, tail, re.I):
                move.landmark = name
                break
        lot = re.search(r"\binto\s+(?:the\s+)?(.+?)\s*(?:parking\s+)?\blot\b", tail, re.I | re.S)
        if re.match(r"\s*(?:turn\s+)?out of\b", tail, re.I):
            move.kind = "EXIT"
        elif lot:
            move.kind, move.place, move.road = "ENTER", lot.group(1), None
        elif re.match(r"\s*lane\b", tail, re.I) and not move.road:
            continue
        elif move.side == "STRAIGHT" and not move.road:
            move.kind = "CROSS"
        elif not move.road and not move.landmark:
            move.road = step.moves[-1].toward if step.moves else toward      # 'to A St. and left to B St.'
        step.moves.append(move)
    return step


# Places where one instruction ends and the next begins: a sentence end (but not
# an abbreviation such as 'N. Shingle' or 'St. Helena'), or 'and then left ...'.
SENTENCE = re.compile(r"(?<=[.!?])(?<!\b\w\.)(?<!\bSt\.)(?<!\bMt\.)\s+(?=[A-Z])")
JOINER = re.compile(r"[,;]?\s+(?:and\s+then|and|then)\s+(?=(?:(?:take|make|turn|bear|go)\s+)?"
                    r"(?:an?\s+|the\s+)?(?:(?:first|next|immediate|quick)\s+)?"
                    r"(?:left|right|straight|cross)\b)", re.I)


def split_instruction(text: str) -> list[str]:
    """Divide an instruction so that each piece holds one turn. Wording with no
    turn stays with the turn before it, or with the next one if it comes first."""
    cuts = sorted((m.start(), m.end()) for rule in (SENTENCE, JOINER) for m in rule.finditer(text)
                  if text.count("(", 0, m.start()) == text.count(")", 0, m.start()))
    pieces, at = [], 0
    for start, end in cuts + [(len(text), len(text))]:
        if start >= at:
            pieces.append((text[at:start], text[start:end]))
            at = end
    out: list[str] = []
    glue, has_turn = "", False
    for piece, gap in pieces:
        turns = bool(parse_instruction(piece).moves)
        if out and not (turns and has_turn):
            out[-1] += glue + piece
            has_turn = has_turn or turns
        else:
            out.append(piece)
            has_turn = turns
        glue = gap
    return [t[0].upper() + t[1:] for t in (o.strip() for o in out) if t]


def parse_route(text: str, split: bool = True) -> list[Step]:
    """Accept 'N text' lines, a number on its own line followed by the text,
    or existing database lines of the form 'mileage|text|position'.
    With split, a line holding several turns becomes one step per turn."""
    steps: list[Step] = []
    count, toward = 0, None
    for raw in text.splitlines():
        line = raw.strip()
        if "|" in line:
            line = line.split("|")[1].strip()
        line = re.sub(r"^\d+[.)]?(\s+|$)", "", line)
        if not line:
            continue
        if re.match(r"start\b", line, re.I) and not steps:
            steps.append(Step(0, line))
            continue
        for piece in split_instruction(line) if split else [line]:
            count += 1
            steps.append(parse_instruction(piece, count, toward))
            toward = steps[-1].moves[-1].toward if steps[-1].moves else None
    return steps


def normalize(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", name.lower().replace("'", "")).split()
    out = []
    for i, w in enumerate(words):
        if i == 0 and len(words) > 1 and w == "st":
            out.append("saint")
        else:
            out.append(SUFFIXES.get(w) or (DIRECTIONS.get(w, w) if i == 0 else w))
    return " ".join(out)


def _core(name: str) -> str:
    words = name.split()
    return " ".join(words[:-1]) if len(words) > 1 and words[-1] in ROAD_TYPES else name


def _turn(before: float, after: float) -> float:
    """Signed turn in degrees; positive is clockwise (right)."""
    return (after - before + 180) % 360 - 180
