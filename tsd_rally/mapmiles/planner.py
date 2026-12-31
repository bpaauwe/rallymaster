"""Follow loosely worded driving instructions on a road map (store.py).

From Bob Paauwe's prototype (prototype/route-mileages/planner.py on the prototype/map-mileages branch).
Changed for the app: the map is read a cell at a time (store.StoredMap), so the name index, the start's
neighbourhood and the far side of a divided road are looked up rather than scanned.

Each instruction may fit several junctions. The planner keeps the most plausible
interpretations side by side and lets later instructions decide between them.

    roads = StoredMap("instance/maps/norcal.sqlite")
    result = plan(Planner(roads, names), parse(text), start=(lat, lon) or None)
"""
from __future__ import annotations

import difflib
import heapq
import html
import math
import re
import time
from dataclasses import dataclass, field

from .store import meters, road_names as map_names
from .words import ROAD_TYPES, SUFFIXES, _core, _turn, normalize

MILE = 1609.344
BEAM = 14               # interpretations kept after each instruction
MAX_LEG = 60 * MILE     # furthest to look for a named road (from the last line placed on the road)
MAX_FOLLOW = 160 * MILE # furthest a road is followed from the turn onto it (lines placed on the way move the start
                        # of the MAX_LEG window along it: Hwy 4 to Hwy 49, 75 mi, past Ebbetts Pass and Lake Alpine)
MAX_BLIND = 12 * MILE   # furthest to look for a turn with no road name
ENTRY_REACH = 9 * MILE  # how far a drive from the last sure position goes to find where a named road starts
SKIP = 9.0              # penalty for giving up on an instruction
PER_MILE = 0.12         # penalty per mile driven, so near matches win

# ------------------------------------------------------------------- parsing


@dataclass
class Act:
    kind: str                       # TURN, CROSS, ENTER, EXIT
    side: str                       # LEFT, RIGHT, STRAIGHT
    roads: list[str] = field(default_factory=list)
    landmark: str | None = None     # STOP, SIGNAL, T, Y
    place: str | None = None
    gentle: bool = False            # bear / veer / stay
    line: int = 0
    near: str | None = None         # a place the turn is at, from a remark: 'L at Hwy 49 (Diamond Springs)'
    or_roads: list = field(default_factory=list)   # 'Straight at Missouri Flat': the road, if no place has the name
    at_roads: list = field(default_factory=list)   # 'STRAIGHT at Fairplay Rd. into park': the junction it's at


@dataclass
class Line:
    number: int
    text: str
    recorded: float | None = None   # mileage already in the database
    acts: list[Act] = field(default_factory=list)
    source: int = 0                 # the line of the text it came from (a line with several turns is split)


LANDMARK = [("STOP", r"(?<!rest )(?<!pit )(?<!potty )\bstop\b(?! in\b)"),
            ("SIGNAL", r"\b(?:signals?|(?:traffic |stop ?)?lights?|stoplights?)\b"),
            ("T", r"\bat (?:the |a )?[\"“”']?(?:T|Tee)\b[\"“”']?"),
            ("Y", r"\bat (?:the |a )?[\"“”']?(?:Y|fork)\b[\"“”']?")]
NOT_A_TURN = re.compile(r"(?:\bon|\bto|\byour|\bfrom|\boff|\bin|\bat)\s+(?:the\s+|your\s+|our\s+)*(?:far\s+)?$", re.I)
TURN_WORD = re.compile(r"\b(left|right|straight)\b", re.I)
ROAD_WORDS = ROAD_TYPES | {"grade", "trail", "cutoff", "bypass", "freeway"}
STOP_WORDS = {"to", "and", "at", "then", "under", "over", "toward", "towards", "for", "until",
              "past", "through", "in", "on", "onto", "into", "where", "when", "which", "that",
              "from", "just", "after", "before", "with", "until", "will", "becomes", "turns",
              "stay", "staying", "follow", "immediately", "but", "near", "if", "is", "it", "we",
              "north", "northbound", "southbound", "eastbound", "westbound", "aka", "quick",
              "watch", "sign", "regroup", "comes", "for", "again", "around", "by", "of", "back"}
LOT = r"(?:lot|park|station|shopping center|driveway|mcdonald.?s?|area|center|school|stop|dennys?|chevron|museum|vista|market)"


def clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]*>", " ", text))
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\(\s*(?:approx\.?\s*)?[\d.]+\s*(?:miles?|mi|yds?)[^)]*\)", " ", text, flags=re.I)
    text = re.sub(r"[\d.]+ miles\)", " ", text)
    text = re.sub(r"\bHyw\b", "Hwy", re.sub(r"(?<=\d)O\b", "0", text))
    text = re.sub(r"\btrn\b", "turn", text, flags=re.I)
    text = re.sub(r"\b(?:junction|jct\.?)\s+(?:of\s+)?(?=\d)", "Hwy ", text, flags=re.I)     # 'R at junction 193'
    text = re.sub(r"^\d+\.(?=[A-Za-z])", "", text.strip())
    return re.sub(r"\s+", " ", text).strip()


def road_name(text: str) -> str | None:
    """The road name at the start of text, or None."""
    text = re.sub(r"^(?:the|a|an)\s+", "", text.strip(" :-\"“”"), flags=re.I)
    out: list[str] = []
    tokens = text.split()
    for at, token in enumerate(tokens):
        bare = re.sub(r"[^\w]", "", token).lower()
        full = SUFFIXES.get(bare, bare)
        if not bare or (bare in STOP_WORDS and not (out == [] and bare in ("north",))):
            break
        if token[0] in "([" and out:
            break
        out.append(token.strip("()[],;:\"“”"))
        if full in ("highway", "route") and at + 1 < len(tokens) and re.match(r"#?\d", tokens[at + 1]):
            continue
        if re.fullmatch(r"(?:hwy|highway|route|rte|state|us|ca|sr|i|road|rd|interstate|county|cr)", bare) and len(out) == 1:
            continue
        if out and len(out) > 1 and re.fullmatch(r"\d+", bare):
            break
        if full in ROAD_WORDS and len(out) > 1 and at + 1 < len(tokens) and re.sub(r"[^\w]", "", tokens[at + 1]).lower() in (
                "cutoff", "bypass", "extension", "spur", "connector") and token[-1] not in ",;:)" and tokens[at + 1][:1].isupper():
            continue                # 'Mosquito Road Cutoff'
        if (full in ROAD_WORDS and len(out) > 1) or token[-1] in ",;:)" or (
                token[-1] in ".!" and len(bare) > 3) or len(out) > 5:
            break
    name = " ".join(out).strip(" .,")
    if not name or not re.match(r"[A-Z0-9]", name) or len(re.sub(r"\W", "", name)) < 3:
        return None
    if normalize(name) in ROAD_WORDS or re.match(r"(?:STOP|SIGNAL|next|first|exit)\b", name, re.I):
        return None
    return name


def road_names(text: str) -> list[str]:
    """Alternatives such as 'Taylor Rd./Hwy 193' or 'Hwy 16 (Jackson Hwy)'."""
    first = road_name(text.split("/")[0])
    found = [first] if first else []
    m = re.search(r"/\s*([^()]*)", text[:70])
    if m and first:
        found.append(road_name(m.group(1)))
    if first:
        m = re.match(re.escape(first) + r"[.,]*\s*[(,]\s*([^)]*)", text)
        if m and re.search(r"\b(?:hwy|highway|rd|road)\b", m.group(1), re.I) and not re.match(
                r"\s*(?:stay|turn|towards?|to|in|just|near|go|over|after|before|cross|if|don)\b", m.group(1), re.I):
            found.append(road_name(m.group(1)))
    return [f for f in dict.fromkeys(found) if f]


def place_named(words, name) -> bool:
    """Does a place's name have these words? Any order; a possessive or a close spelling will do:
    'Black's Station' for 'Black Station Inn', 'Ebbits Pass' for 'Ebbetts Pass'."""
    have = re.findall(r"[a-z0-9]+", re.sub(r"['’]", "", name.lower()))
    for w in words:
        stem = w[:-1] if w.endswith("s") and len(w) > 4 else w
        if not any(h.startswith(w[:6]) or h.startswith(stem[:6]) or (len(w) > 4 and len(h) > 4 and
                   difflib.SequenceMatcher(None, w, h).ratio() >= 0.76) for h in have):
            return False
    return True


def word_fits(w, h) -> bool:
    """place_named's test for one word against one word of a place's name."""
    stem = w[:-1] if w.endswith("s") and len(w) > 4 else w
    return (h.startswith(w[:6]) or h.startswith(stem[:6]) or
            (len(w) > 4 and len(h) > 4 and difflib.SequenceMatcher(None, w, h).ratio() >= 0.76))


class PlaceWords:
    """The map's places by the words in their names, to find those with some words (as place_named does)
    without testing every place: each word is tested against the words in use, once (Dec 30: CPU limits)."""

    def __init__(self, places):
        self.places = places
        self.by_word: dict[str, list[int]] = {}
        for i, (name, _, _) in enumerate(places):
            for h in set(re.findall(r"[a-z0-9]+", re.sub(r"['’]", "", name.lower()))):
                self.by_word.setdefault(h, []).append(i)
        self.by_letter: dict[str, list[str]] = {}
        for h in self.by_word:
            self.by_letter.setdefault(h[0], []).append(h)
        self.matches: dict[str, set] = {}

    def having(self, word) -> set:
        """Indexes of the places with a word that fits `word`."""
        if word not in self.matches:
            got = set()
            # a fitting word starts with its first letters, or (a close spelling) is like it: and close
            # spellings here share the first letter ('ebbits', 'ebbetts')
            for h in self.by_letter.get(word[0], ()):
                if abs(len(h) - len(word)) <= 4 and word_fits(word, h) or h.startswith(word[:6]):
                    got.update(self.by_word[h])
            stem = word[:-1] if word.endswith("s") and len(word) > 4 else word
            if stem != word:
                for h in self.by_letter.get(word[0], ()):
                    if h.startswith(stem[:6]):
                        got.update(self.by_word[h])
            self.matches[word] = got
        return self.matches[word]

    def named(self, words) -> list:
        """The places (name, lat, lon) with all these words (place_named)."""
        if not words:
            return []
        ids = None
        for w in words:
            ids = self.having(w) if ids is None else ids & self.having(w)
            if not ids:
                return []
        return [self.places[i] for i in sorted(ids)]


def renamed(text: str) -> list[str]:
    """Names the road takes later, from a remark: '(into Volcano where it turns into Consolation St)'."""
    out = []
    for m in re.finditer(r"\b(?:turns into|becomes|changes to|changes into|turns to|is now|aka)\s+([^)]*)", text, re.I):
        out += road_names(m[1])
    return out


def parse_acts(text: str) -> list[Act]:
    core = clean(text)
    core = re.sub(r"^([LRS])\s+(?=[A-Z@a-z(])", lambda m: {"L": "Left ", "R": "Right ", "S": "Straight "}[m[1]], core)
    core = re.sub(r"\bVeer ([LR])\b", lambda m: "Veer " + {"L": "left", "R": "right"}[m[1]], core)
    core = re.sub(r"\bImmediate ([LR])\b", lambda m: "Immediate " + {"L": "left", "R": "right"}[m[1]], core)
    m = re.match(r"(.{4,60}?),\s*turn (left|right)\b(.*)", core, re.I)      # 'Bell Rd., turn left'
    if m and road_name(m[1]) and not re.search(r"\b(?:left|right|exit|at|light|stop|follow)\b", m[1], re.I):
        core = f"turn {m[2]} onto {m[1]}. {m[3]}"
    if (re.match(r"(?:note|watch|picture|->|visit)\b", core, re.I) or core.startswith("->") or
            re.match(r"pass\b", core, re.I) and not re.search(r"\b(?:left|right)\s+(?:turn|trn|into|onto|on)\b", core, re.I)):
        return []
    events = []
    outer = re.sub(r"\([^)]*\)", lambda m: " " * len(m[0]), core)    # turns in brackets are remarks
    for m in TURN_WORD.finditer(outer):
        before, after = outer[:m.start()], outer[m.end():]
        if NOT_A_TURN.search(before) and not re.match(r"\s*(?:on|onto|into|at)\b", after):
            continue
        if re.match(r"\s*(?:turn\s+)?(?:lanes?|side|hand|now|away|here|corner)\b", after, re.I) and not re.match(
                r"\s*(?:turn\s+)?lane turn", after, re.I):
            continue
        events.append((m.start(), m.end(), m.group(1).upper()))
    for m in re.finditer(r"\bcross\s+(?!over\b|under\b|the\b)(?=[A-Z])", outer, re.I):
        events.append((m.start(), m.end(), "CROSS"))
    events.sort()
    acts: list[Act] = []
    if not events:
        # freeways: 'Enter Hwy 50 west', 'Exit Missouri Flat Rd.', 'Take the Missouri Flat exit'
        m = re.match(r"(?:enter|get on|merge onto|exit(?:\s+(?:at|onto|to|on))?|take\s+(?:the\s+)?exit"
                     r"(?:\s+(?:for|to|at|onto))?)\s+(?:the\s+)?(.*)", core, re.I) or re.match(
                     r"take\s+(?:the\s+)?(.*?)\s+exit\b", core, re.I)
        if m and road_names(m[1]) and not re.search(rf"\b{LOT}\b", m[1][:40], re.I):
            return [Act("TURN", "ANY", road_names(m[1]))]
        m = re.match(r"(?:[\d.]+\s*)?(?:continue|follow|stay|take|back|get back|proceed|resume|leave|leaving|depart|head out)\b[^(]*?"
                     r"\b(?:on|onto|follow|take)\s+(.*)", core, re.I) or re.match(r"(?:follow|take)\s+(.*)", core, re.I)
        if m and road_names(m[1]):
            return [Act("ON", "", road_names(m[1]))]
        bare = road_names(core)
        if bare and (re.search(r"\d", bare[0]) or normalize(bare[0]).split()[-1] in ROAD_WORDS) and len(core) < len(bare[0]) + 14:
            return [Act("ON", "", bare)]
    for n, (start, end, word) in enumerate(events):
        begin = events[n - 1][1] if n else 0
        stop = events[n + 1][0] if n + 1 < len(events) else len(core)
        before, tail = core[begin:start], core[end:stop]
        if word == "CROSS":
            acts.append(Act("CROSS", "STRAIGHT", road_names(tail)))
            onto = re.search(r"\bonto\s+(.*)", tail)
            if onto and road_names(onto[1]):
                acts[-1] = Act("TURN", "STRAIGHT", road_names(onto[1]))
            continue
        near = before + " " + tail if n == 0 else tail
        bare_tail = outer[end:stop]          # without remarks in brackets: '(into Volcano...)' is not a turn into a lot
        act = Act("TURN", word, gentle=bool(re.search(
            r"\b(?:bear|veer|keep|stay|merge|yield|slight|continue)\s*(?:to the|to|tot the|tot)?\s*$", before, re.I)))
        for name, pattern in LANDMARK:
            if re.search(pattern, near, re.I if name in ("STOP", "SIGNAL") else 0):
                act.landmark = name
                break
        lot = re.search(r"\binto\s+(?:the\s+)?(.*)", bare_tail, re.I)
        out = re.match(r"\s*(?:turn\s+)?(?:out of|from|exiting|back on)", bare_tail, re.I) or (n == 0 and re.search(
            rf"\b(?:exit|leave|leaving|out of|from|after|back)\b.*\b{LOT}\b", before, re.I))
        rest = re.sub(r"\bat\s+(?:the\s+)?(?:stop/)?yield(?:\s+sign)?\b", " ", tail, flags=re.I)
        for _, pattern in LANDMARK:
            rest = re.sub(r"(?:\bat\s+)?(?:the\s+|a\s+)?(?:next\s+\d*\s*(?:or \d+)?)?" + pattern + r"(?:\s+signs?)?(?:\s+intersection)?",
                          " ", rest, flags=re.I if "stop" in pattern or "signal" in pattern else 0)
        rest = re.sub(r"\s+", " ", rest).strip(" .,:;")
        if out:
            act.kind = "EXIT"
        elif lot and not re.search(r"\bonto\b", bare_tail[:lot.start()], re.I) and not re.search(r"\blane", lot[1][:20]):
            act.kind = "ENTER"
            act.place = re.split(r"[.(,;]|\s+(?:to|for|and|after|at)\s", lot[1])[0].strip()
            m = re.search(r"\bat\s+(.*)", bare_tail[:lot.start()], re.I)
            if m:                           # 'STRAIGHT at Fairplay Rd. into park': in at that junction
                act.at_roads = road_names(m[1])
        options = []
        for pattern in (r"\bonto\s+(.*)", r"\bon to\s+(.*)", r"(?<!go )(?<!back )\bon\s+(.*)", r"^\(([^)]*)\)", r"\bat\s+(.*)", r"^(.*)"):
            m = re.search(pattern, rest, re.I)
            if m:
                part = re.sub(r"^\s*(?:stay(?:ing)?|continu\w+|still|go|toward\w*)\s+(?:on\s+|onto\s+)?", "", m[1], flags=re.I)
                options = road_names(part)
                if options:
                    break
        if not options and n == 0 and act.kind == "TURN":     # 'Follow A Rd. to B Rd. and turn left'
            m = re.search(r"\b(?:to|until|at)\s+((?:(?!\bto\b).)*?)[,;]?\s*(?:and\s+|then\s+)*(?:turn|go|make a)?\s*$", before, re.I)
            options = road_names(m[1]) if m else []
        if act.kind != "ENTER":
            act.roads = options + [r for r in renamed(tail) if r not in options] if options else options
        for remark in re.findall(r"\(([^)]*)\)?", tail):
            m = re.fullmatch(r"\s*(?:at|in|near|by)?\s*([A-Z][\w'’. ]{2,40}?)\s*", remark)
            if m and not re.search(r"\d|\b(?:rd|road|st|street|hwy|highway|ave|dr|ln|blvd|way)\b\.?", m[1], re.I) and \
                    not re.match(r"(?:will|stay|turn|towards?|heading|go|watch|regroup|after|before|just|if|don|look)\b", m[1], re.I):
                act.near = m[1].strip(" .")
                break
        if word == "STRAIGHT" and act.kind == "TURN" and not re.search(r"\bon(?:to)?\b", rest, re.I):
            act.kind = "CROSS"
            roadish = lambda r: bool(re.search(r"\d", r)) or normalize(r).split()[-1:] in ([w] for w in ROAD_WORDS)
            if act.roads and not any(roadish(r) for r in act.roads) and re.match(
                    r"\s*(?:past|at|over|through|thru|by)\b", bare_tail, re.I):
                act.roads, act.or_roads = [], act.roads    # 'Straight at Black's Station' is a place, not a road
            if not act.roads and not act.landmark:   # 'Straight past Cook's Station': a named place beside the road
                m = re.match(r"\s*(?:on\s+)?(?:past|at|over|through|thru|by|into)\s+(?:the\s+)?([A-Z0-9][^.,;:(]*)", bare_tail)
                if m:
                    act.place = re.split(r"\s+(?:and|then|to|for|on|at|until|where)\s", m[1])[0].strip(" -")
                    if roadish(act.place) and road_names(act.place):     # 'Straight past Hwy 49': a road crossed
                        act.roads, act.place = road_names(act.place), None
        acts.append(act)
    return acts


def parse(text: str) -> list[Line]:
    from .words import split_instruction
    lines: list[Line] = []
    for source, raw in enumerate(re.split(r"\r?\n", text)):
        raw = raw.strip()
        m = re.match(r"^([\d.,]*|-|#)\s*\|(.*)$", raw)
        recorded, body = None, raw
        if m:
            body = m[2].split("|")[0].strip()
            try:
                recorded = float(m[1].replace(",", "."))
            except ValueError:
                pass
        if not body:
            continue
        pieces = split_instruction(body) if not re.match(r"start\b", body, re.I) else [body]
        for k, piece in enumerate(pieces):
            line = Line(len(lines) + 1, piece, recorded if k == 0 else None, source=source)
            line.acts = [] if m and m[1] in ("-", "#") and not re.search(r"\bturn\b|\bonto\b", piece) else parse_acts(piece)
            for act in line.acts:
                act.line = line.number
            lines.append(line)
    road, paused = None, False
    for line in lines:
        if not line.acts and re.search(r"\b(?:stop|break|swap|lunch|rest|swap)\b", line.text, re.I):
            paused = True
        for act in line.acts:
            if act.kind == "TURN" and act.roads:
                name = _core(normalize(act.roads[0]))
                if paused and name == road and not act.gentle and act.side != "STRAIGHT":
                    act.kind = "EXIT"
                road = name
            if act.kind != "ON":
                paused = False
    return lines


# ----------------------------------------------------------------- road names

def squash(name: str) -> str:
    return re.sub(r"\W|_", "", _core(name))


class Names:
    """Matches written road names to the names in a road map."""

    def __init__(self, roads):
        self.r = roads
        self.ids: dict[int, frozenset] = {}
        self.nodes = roads.name_nodes()         # {name: nodes}: read from the map file as asked (store.py)
        self.known: dict[str, set] = {}
        for name in self.nodes:
            if not name.startswith("#"):
                self.known.setdefault(squash(name), set()).add(name)
        self.tokens = {n: _core(n).split() for n in self.nodes if n[0] != "#"}
        self.by_words: dict[frozenset, set] = {}       # 'Mosquito Road Cutoff' for 'Mosquito Cutoff Road'
        for n in self.nodes:
            if n[0] != "#" and len(n.split()) > 2:
                self.by_words.setdefault(frozenset(n.split()), set()).add(n)
        self.cache: dict[str, tuple] = {}

    def of(self, tags) -> frozenset:
        """Normalised names of a road, with route numbers as '#49'."""
        got = self.ids.get(id(tags))
        if got is None:
            got = self.ids[id(tags)] = map_names(tags)
        return got

    def resolve(self, written: str) -> tuple[frozenset, frozenset, str | None]:
        """(same name, every acceptable name, note about how it was read)."""
        if written in self.cache:
            return self.cache[written]
        name = normalize(re.sub(r"\bAve\b\.?$", "Avenue", written).replace("-", " ").replace("’", "'"))
        name = re.sub(r"^(e|w|n|s) ", lambda m: {"e": "east ", "w": "west ", "n": "north ", "s": "south "}[m[1]], name)
        number = re.search(r"\b(?:highway|route|us|ca|sr|i|interstate)\s*(\d+)\b", name) or re.fullmatch(r"(\d+)", name)
        note, partial = None, set()
        if number:
            exact = {"#" + number[1]}
        else:
            core, words = squash(name), name.split()
            typed = words[-1] in ROAD_WORDS and len(words) > 1
            exact = {name} & self.nodes.keys() if typed else set(self.known.get(core, set()))
            if not exact and len(words) > 2:
                exact = set(self.by_words.get(frozenset(words), set()))
            partial |= self.known.get(core, set())
            stem = words[:-1] if typed else words
            core_known = bool(partial)
            if len(core) > 3 and stem:
                bare = [w for w in stem if w not in ("north", "south", "east", "west", "old", "upper", "lower")] or stem
                for other, tokens in self.tokens.items():
                    # 'Carbondale' for 'Carbondale Plymouth', 'Latrobe Tri' for 'Latrobe Triangle'
                    if not core_known and len(tokens) >= len(stem) and all(t.startswith(w) and (t == w or len(w) > 2)
                                                        for w, t in zip(stem, tokens)):
                        partial.add(other)
                    elif tokens[:len(stem)] == stem or tokens[-len(bare):] == bare and len(tokens) - len(bare) <= 1:
                        partial.add(other)
                for extra in ("springs", "town"):      # 'S. Shingle Springs Rd' for 'South Shingle Road'
                    if core.endswith(extra) and len(core) > len(extra) + 4:
                        partial |= self.known.get(core[:-len(extra)], set())
                if stem[:1] == ["old"] and len(stem) == 2:
                    partial |= {n for n, t in self.tokens.items() if t[:2] == stem}
            if not exact and len(core) > 4:
                close = difflib.get_close_matches(core, self.known, 3, 0.84)
                found = set().union(*(self.known[c] for c in close)) if close else set()
                if found and not partial:
                    note = f"read '{written}' as '{sorted(self.known[close[0]])[0].title()}'"
                partial |= found
        self.cache[written] = frozenset(exact), frozenset(partial | exact), note
        return self.cache[written]


# ------------------------------------------------------------------ geometry

class Leg:
    """The road ahead after a turn, followed lazily as far as needed."""

    def __init__(self, plan, prefix, by_number=None, names=frozenset()):
        self.p, self.path = plan, list(prefix)
        self.odo = [0.0, 0.0]
        for a, b in zip(self.path[1:], self.path[2:]):
            self.odo.append(self.odo[-1] + plan.edge(a, b)[1])
        ids = plan.names.of(plan.edge(self.path[-2], self.path[-1])[0])
        self.road = [names or ids] * len(self.path)
        self.number = by_number
        self.ended = False
        self.seen = {}

    def reach(self, i) -> bool:
        while len(self.path) <= i and not self.ended:
            self.step()
        return len(self.path) > i

    def step(self):
        p, node, prev = self.p, self.path[-1], self.path[-2]
        options = p.exits(prev, node)
        if not options or self.odo[-1] > MAX_FOLLOW or self.seen.get((prev, node), 0) > 1:
            self.ended = True
            return
        self.seen[prev, node] = self.seen.get((prev, node), 0) + 1
        names = self.road[-1]
        if len(options) == 1:
            nxt = options[0]
        else:
            came = p.heading_in(self.path, len(self.path) - 1)
            real = [v for v in options if not p.adj[node][v][0]["highway"].endswith("_link")] or options

            def rank(v):
                ids = p.names.of(p.adj[node][v][0])
                same = 0 if self.number and self.number in ids else 1 if not self.number and names & {
                    i for i in ids if i[0] != "#"} else 2 if names & ids else 3
                return same, abs(_turn(came, p.heading_out(node, v)))
            nxt = min(real, key=rank)
        ids = p.names.of(p.adj[node][nxt][0])
        self.path.append(nxt)
        self.odo.append(self.odo[-1] + p.adj[node][nxt][1])
        self.road.append(ids or names)


@dataclass
class Fit:
    index: int              # where on the leg
    prefix: tuple           # nodes that start the next leg
    cost: float
    flags: tuple = ()
    number: str | None = None
    extra: float = 0.0


@dataclass
class State:
    cost: float
    leg: Leg | None                 # None while position is unknown
    at: int = 2                     # current index on the leg
    miles: float = 0.0              # distance at the start of the leg
    road: tuple = ()                # road last mentioned, while position is unknown
    parked: str | None = None       # side we entered a lot on
    parked_known: bool = True
    broken: bool = True             # mileage does not connect to the start
    log: tuple | None = None        # linked list of records
    section: int = 0
    last: tuple | None = None       # (node, miles) where we were last sure of the position


class Planner:
    def __init__(self, roads, names=None):
        self.r, self.adj, self.pos = roads, roads.adj, roads.pos
        self.names = names or Names(roads)
        self.legs: dict = {}
        self.fits: dict = {}
        self.heads: dict = {}
        self.drives: dict = {}
        self.gaps: dict = {}
        self.place_names: dict = {}
        self.reached: dict = {}
        self._place_words = None

    def edge(self, a, b):
        return self.adj[a].get(b) or self.gaps[a, b]

    # -- small geometry helpers
    def exits(self, prev, node):
        return [v for v in self.adj.get(node, ()) if v != prev]

    def bearing(self, a, b):
        (y1, x1), (y2, x2) = self.pos[a], self.pos[b]
        return math.degrees(math.atan2((x2 - x1) * math.cos(math.radians(y1)), y2 - y1)) % 360

    def heading_out(self, node, nxt):
        got = self.heads.get((node, nxt))
        if got is None:
            a, b = node, nxt
            while meters(self.pos[node], self.pos[b]) < 25:
                on = self.exits(a, b)
                if len(on) != 1:
                    break
                a, b = b, on[0]
            got = self.heads[node, nxt] = self.bearing(node, b)
        return got

    def heading_in(self, path, i):
        for k in range(i - 1, -1, -1):
            if meters(self.pos[path[k]], self.pos[path[i]]) >= 25 or k == 0:
                return self.bearing(path[k], path[i])

    def leg(self, prefix, number=None):
        key = tuple(prefix), number
        if key not in self.legs:
            self.legs[key] = Leg(self, prefix, number)
        return self.legs[key]

    def landmark(self, kind, path, i):
        """Is this kind of junction mapped here? True, False or None (unknown)."""
        node = path[i]
        if kind in ("T", "Y"):
            came = self.heading_in(path, i)
            ahead = min((abs(_turn(came, self.heading_out(node, v))) for v in self.exits(path[i - 1], node)), default=180)
            return ahead > 30 if kind == "T" else ahead <= 45
        tag = {"STOP": "stop", "SIGNAL": "traffic_signals"}[kind]
        for k in range(i, max(-1, i - 12), -1):
            if meters(self.pos[path[k]], self.pos[node]) > 45:
                break
            if self.r.tags.get(path[k]) == tag:
                return True
        todo, seen = [(node, 0.0)], {node}
        while todo:
            n, d = todo.pop()
            if self.r.tags.get(n) == tag:
                return True if kind == "SIGNAL" else False
            for v, (_, length) in self.adj.get(n, {}).items():
                if v not in seen and d + length < 45:
                    seen.add(v)
                    todo.append((v, d + length))
        return None

    @staticmethod
    def side_cost(side, angle, gentle):
        """0 for a clean fit, more for an odd angle, None if it cannot be meant."""
        if side == "STRAIGHT":
            return 0 if abs(angle) < 35 else 1.5 if abs(angle) < 75 else None
        if side == "ANY":               # onto a freeway or off it: whichever way the ramp goes
            return 0.3 if abs(angle) < 150 else None
        a = angle if side == "RIGHT" else -angle
        if gentle:
            return 0 if 4 <= a <= 100 else 1 if -12 <= a <= 150 else None
        return 0 if 28 <= a <= 152 else 0.8 if 12 <= a <= 172 else None

    # -- finding turns
    def turn_fits(self, state, act):
        key = id(state.leg), state.at, act.side, tuple(act.roads), act.landmark, act.gentle, act.near
        if key not in self.fits:
            fits = self._turn_fits(state.leg, state.at, act)
            self.fits[key] = self._near(fits, state.leg, act) if act.near and fits else fits
        return self.fits[key]

    def _near(self, fits, leg, act):
        """A turn at a named place ('L at Hwy 49 (Diamond Springs)'): fits within 1.5 km of a place by that
        name are likelier; if the map has the place nearby, fits far from it less likely."""
        words = [w for w in re.findall(r"[a-z0-9]+", act.near.lower().replace("'", "").replace("’", "")) if w not in
                 {"the", "of", "a"}][:2]
        if not words:
            return fits
        key = tuple(words)
        if key not in self.place_names:
            self.place_names[key] = self.place_words.named(words)
        out = []
        for f in fits:
            here = self.pos[leg.path[f.index]]
            d = min((meters(here, (la, lo)) for _, la, lo in self.place_names[key]), default=None)
            if d is None or d > 25000:
                out.append(f)
            elif d < 1500:
                out.append(Fit(f.index, f.prefix, f.cost - 1.5, f.flags, f.number, f.extra))
            elif d > 2500:
                out.append(Fit(f.index, f.prefix, f.cost + 1.0, f.flags, f.number, f.extra))
            else:
                out.append(f)
        return sorted(out, key=lambda f: f.cost)

    def _wanted(self, act):
        exact, loose, notes = set(), set(), []
        for r in act.roads:
            e, l, note = self.names.resolve(r)
            exact |= e
            loose |= l
            if note:
                notes.append(note)
        return exact, loose, notes

    def _turn_fits(self, leg, at, act):
        exact, loose, notes = self._wanted(act)
        named = bool(act.roads)
        if named and not loose:
            return []
        fits, best_at = [], None
        i = at
        limit = MAX_LEG if named else MAX_BLIND
        while leg.reach(i):
            run = leg.odo[i] - leg.odo[at]
            if run > limit or (best_at is not None and run > best_at + (4 if act.near else 1.5) * MILE) or len(fits) > 14:
                break
            path, node = leg.path, leg.path[i]
            options = self.exits(path[i - 1], node)
            if len(options) > 1 or (named and options and not (leg.road[i] & loose)) or (len(options) == 1 and act.landmark == "T"):
                touches = not leg.road[i] & loose and any(
                    self.names.of(self.adj[node][v][0]) & (exact or loose) for v in options)
                if named:
                    # only a road by that name, a ramp, or (where one touches) a named road can be the turn:
                    # the others' directions aren't needed, which saves reading the map beyond them
                    options = [v for v in options if self.names.of(self.adj[node][v][0]) & loose or
                               self.adj[node][v][0]["highway"].endswith("_link") or
                               (touches and self.names.of(self.adj[node][v][0]))]
                    if not options:
                        i += 1
                        continue
                came = self.heading_in(path, i)
                angles = {v: _turn(came, self.heading_out(node, v)) for v in options}
                ahead = min(abs(a) for a in angles.values())
                for v, angle in angles.items():
                    tags = self.adj[node][v][0]
                    ids = self.names.of(tags)
                    cost = self.side_cost(act.side, angle, act.gentle)
                    link = tags["highway"].endswith("_link")
                    flags = list(notes)
                    if named:
                        if ids & loose:
                            if cost is None:
                                if act.gentle or abs(angle) < 12 and leg.road[i] & loose:
                                    continue
                                if abs(angle) < 12 and ids & leg.road[i]:
                                    continue        # the road carries on, and the one named joins it here (89 onto 88)
                                cost, note = 5, f"the map shows this turn going the other way ({angle:+.0f} degrees)"
                                flags.append(note)
                            if not ids & exact and not notes:
                                same = any(squash(n) == squash(normalize(a)) for n in ids for a in act.roads)
                                cost += 0.4 if same else 1.8
                                flags.append(f"matched '{act.roads[0]}' to '{tags.get('name') or tags.get('ref')}'")
                            # staying on a road is only an instruction where there is a real choice
                            if leg.road[i] & loose & ids and act.gentle:
                                cost += 0.7
                            if leg.road[i] & loose & ids and abs(angle) < 28 and not act.gentle and act.side != "STRAIGHT":
                                cost += 3
                        elif link:
                            fit = self._ramp(node, v, exact | loose, act.side, cost, came)
                            if fit:
                                prefix, c, number = fit
                                fits.append(Fit(i, (path[i - 1], node) + prefix, c + 0.5 + PER_MILE * run / MILE, tuple(notes), number))
                                best_at = run if best_at is None and c < 3 else best_at
                            continue
                        elif touches and cost is not None and ids:
                            cost += 2.5
                            flags.append(f"the map calls '{act.roads[0]}' '{tags.get('name') or tags.get('ref')}' at this turn")
                        else:
                            continue
                    else:
                        if cost is None or (abs(angle) < 12 and not act.gentle) or link:
                            continue
                        cost += 1 + (0 if ids else 1.5)
                        if ahead < 30 and act.landmark != "Y" and act.side != "STRAIGHT":
                            cost += 1.0           # road carries on: why turn here?
                    if act.landmark:
                        seen = self.landmark(act.landmark, path, i)
                        cost += {True: 0, None: 0.6, False: 1.5}[seen]
                        if seen is not True and not named:
                            flags.append(f"placed by guess: no {act.landmark} is mapped here")
                    if not named and not any("guess" in f for f in flags):
                        flags.append("no road name given; junction chosen by best fit")
                    number = next((n for n in ids & (exact | loose) if n[0] == "#"), None) if named else None
                    fits.append(Fit(i, (path[i - 1], node, v), cost + PER_MILE * run / MILE, tuple(flags), number))
                    if named and cost < 3 and best_at is None:
                        best_at = run
                if named and best_at is None and act.side != "STRAIGHT" and any(
                        self.names.of(self.adj[node][v][0]) & loose for v in options) and not leg.road[i] & loose:
                    far = self._far_side(node, came, loose, act)
                    if far:
                        fits.append(Fit(i, (path[i - 1], node) + far, 1.5 + PER_MILE * run / MILE, tuple(notes) + (
                            f"the map shows no gap for this {act.side.lower()} turn on the divided road; measured as if there were one",)))
                        best_at = run
            i += 1
        fits.sort(key=lambda f: f.cost)
        return fits[:7]

    def _far_side(self, node, came, wanted, act):
        """The opposite carriageway of a divided road, where the map has no crossing."""
        here = self.pos[node]
        near = self.r.name_nodes_near(wanted, here[0], here[1], .0009, .0012) - {node}
        best = None
        for n in near:
            for v, (tags, _) in self.adj.get(n, {}).items():
                if self.names.of(tags) & wanted and v != node:
                    cost = self.side_cost(act.side, _turn(came, self.heading_out(n, v)), False)
                    d = meters(here, self.pos[n])
                    if cost == 0 and d < 70 and (best is None or d < best[0]):
                        best = d, n, v, tags
        if best is None:
            return None
        d, n, v, tags = best
        self.gaps[node, n] = tags, d        # kept apart: the map itself must not change
        return n, v

    def _ramp(self, node, first, wanted, side, cost, came=None):
        """Follow ramps from node to a wanted road: (path, cost, route number)."""
        todo = [((first,), self.adj[node][first][1])]
        best = None
        seen = {first}
        while todo:
            path, run = todo.pop(0)
            here = path[-1]
            back = path[-2] if len(path) > 1 else node
            for v, (tags, length) in self.adj.get(here, {}).items():
                if v == back:
                    continue
                ids = self.names.of(tags)
                if ids & wanted and not tags["highway"].endswith("_link"):
                    if came is not None and abs(_turn(came, self.heading_out(here, v))) > 150:
                        continue        # a slip lane back onto the road we came on, the other way
                    turn = _turn(self.bearing(back, here), self.heading_out(here, v))
                    c = self.side_cost(side, turn, False)
                    c = min(x for x in (c, cost, 2.0) if x is not None)
                    if best is None or c < best[1]:
                        best = path + (v,), c, next((n for n in ids & wanted if n[0] == "#"), None)
                elif tags["highway"].endswith("_link") and v not in seen and run + length < 1800:
                    seen.add(v)
                    todo.append((path + (v,), run + length))
        return best

    # -- places
    def place_fits(self, state, act):
        """Named places beside the road ahead: (index, cost, name)."""
        words = [w for w in re.findall(r"[a-z0-9]+", act.place.lower().replace("'", "").replace("’", ""))
                 if w not in {"the", "parking", "lot", "shopping", "center", "station", "area", "park", "for", "a",
                              "entrance", "of", "state", "restaurant", "gas", "mini", "mart", "lots", "driveway", "our"}]
        if not words:
            return []
        out = []
        cells = {}
        key = tuple(words[:2])
        if key not in self.place_names:
            self.place_names[key] = self.place_words.named(words[:2])
        for name, la, lo in self.place_names[key]:
            cells.setdefault((round(la, 2), round(lo, 2)), []).append((name, la, lo))
        if not cells:
            return []
        here = self.pos[state.leg.path[state.at]]
        if not any(meters(here, spot[1:]) < 32 * MILE for spots in cells.values() for spot in spots):
            return []                       # none within reach: don't read 30 miles of road to find out
        leg, i, best = state.leg, state.at, {}
        while leg.reach(i) and leg.odo[i] - leg.odo[state.at] < 30 * MILE:
            la, lo = self.pos[leg.path[i]]
            for dy in (-.01, 0, .01):
                for dx in (-.01, 0, .01):
                    for spot in cells.get((round(round(la, 2) + dy, 2), round(round(lo, 2) + dx, 2)), ()):
                        d = meters((la, lo), spot[1:])
                        score = d / 150 + PER_MILE * (leg.odo[i] - leg.odo[state.at]) / MILE
                        if d < 300 and (spot not in best or score < best[spot][0]):
                            best[spot] = score, i
            i += 1
        for spot, (score, i) in best.items():
            out.append((i, score, spot[0]))
        return sorted(out, key=lambda o: o[1])[:3]

    def drive(self, a, b, limit=16 * MILE):
        """Shortest drive between two points: (metres, nodes) or None."""
        if (a, b) in self.drives:
            return self.drives[a, b]
        goal = self.pos[b]
        best, came, heap, found = {a: 0.0}, {}, [(meters(self.pos[a], goal), a)], None
        done = set()
        while heap and len(done) < 60000:
            _, n = heapq.heappop(heap)
            if n == b:
                path = [b]
                while path[-1] != a:
                    path.append(came[path[-1]])
                found = best[b], path[::-1]
                break
            if n in done:
                continue
            done.add(n)
            for v, (_, length) in self.adj.get(n, {}).items():
                d = best[n] + length
                if d < best.get(v, 1e18) and d + meters(self.pos[v], goal) < limit:
                    best[v], came[v] = d, n
                    heapq.heappush(heap, (d + meters(self.pos[v], goal), v))
        self.drives[a, b] = found
        return found

    def bridge(self, last, fits):
        """Join turns that could not be followed to the last sure position."""
        node, _ = last
        fits = sorted(fits, key=lambda f: f.cost + meters(self.pos[node], self.pos[f.prefix[1]]) / MILE * .5)[:5]
        for f in fits:
            if meters(self.pos[node], self.pos[f.prefix[1]]) < 13 * MILE:
                got = self.drive(node, f.prefix[1])
                if got:
                    # arriving by the expected road is likelier to be right
                    yield f, got[0], got[1], 0 if len(got[1]) > 1 and got[1][-2] == f.prefix[0] else 2

    def reach_road(self, last, act, want=3, nodes_cap=15000):
        """reach_road_, once per place and road: it's asked for again by every way of reaching here."""
        key = last[0], act.side, tuple(act.roads), act.gentle
        if key not in self.reached:
            self.reached[key] = self.reach_road_(last, act, want, nodes_cap)
        return self.reached[key]

    def reach_road_(self, last, act, want=3, nodes_cap=15000):
        """Turns onto the named road where a drive out from the last sure position first reaches it
        (searching outward, so only the roads nearer than it are read): (fit, metres, nodes, extra cost)
        for up to `want` places, the nearest first; a later one costs more for each extra mile."""
        node, _ = last
        _, wanted, notes = self._wanted(act)
        if not wanted:
            return []
        best, came, heap, done, found = {node: 0.0}, {}, [(0.0, node)], set(), []
        on_road = set()                     # the points on the road wanted: only they can be where it starts
        for name in wanted:
            on_road |= set(self.names.nodes.get(name, ()))
        while heap and len(done) < nodes_cap and len(found) < want:
            d, n = heapq.heappop(heap)
            if n in done:
                continue
            done.add(n)
            if found and d > found[0][1] + 1.5 * MILE:
                break
            u = came.get(n)
            if u is not None and n in on_road and not (self.names.of(self.adj[u][n][0]) & wanted):
                fits = []
                # the way the drive comes in, or (as in bridge, for 2 more) another road into the junction:
                # the shortest way in may make a right turn a left one
                for w in [u] + [x for x in self.adj.get(n, {}) if x != u]:
                    into = self.adj.get(w, {}).get(n)          # the road from w into the junction
                    if into is None or self.names.of(into[0]) & wanted:
                        continue
                    for v in self.exits(w, n):
                        ids = self.names.of(self.adj[n][v][0])
                        if ids & wanted:
                            cost = self.side_cost(act.side, _turn(self.bearing(w, n), self.heading_out(n, v)), act.gentle)
                            if cost is not None:
                                fits.append(Fit(0, (w, n, v), cost + 0.5 + (0 if w == u else 2), tuple(notes),
                                                next((x for x in ids & wanted if x[0] == "#"), None)))
                if fits:
                    path = [n]
                    while path[-1] != node:
                        path.append(came[path[-1]])
                    found.append((fits, d, path[::-1]))
                    continue                    # don't search on past the road
            for v, (_, length) in self.adj.get(n, {}).items():
                nd = d + length
                if nd < best.get(v, 1e18) and nd < ENTRY_REACH:
                    best[v], came[v] = nd, n
                    heapq.heappush(heap, (nd, v))
        if not found:
            return []
        nearest = found[0][1]
        return [(f, d, path, 1.5 * (d - nearest) / MILE) for fits, d, path in found for f in fits]

    def join_nearest(self, last, fits, keep=12):
        """Like bridge, for turns onto a road found anywhere near (entries_near): the first place the drive
        reaches the road wins, not a side street or driveway further along it."""
        node, _ = last
        fits = sorted(fits, key=lambda f: meters(self.pos[node], self.pos[f.prefix[1]]))[:keep]
        got = [(f, self.drive(node, f.prefix[1], limit=ENTRY_REACH * 1.6)) for f in fits]
        got = [(f, d) for f, d in got if d]
        if not got:
            return
        nearest = min(d[0] for _, d in got)
        for f, (length, nodes) in got:
            odd = 0 if len(nodes) > 1 and nodes[-2] == f.prefix[0] else 2
            yield f, length, nodes, odd + 1.5 * (length - nearest) / MILE

    # -- starting or resuming where only two road names are known
    def anchors(self, before, act):
        """Junctions where the road `before` meets the road being turned onto."""
        first = set().union(*(self.names.resolve(r)[1] for r in before)) if before else set()
        _, wanted, notes = self._wanted(act)
        if not first or not wanted:
            return []
        nodes_a = set().union(*(self.names.nodes.get(n, set()) for n in first))
        nodes_b = set().union(*(self.names.nodes.get(n, set()) for n in wanted))
        out = []
        back = {}
        for node in nodes_a & nodes_b:
            for u in self.adj.get(node, ()):
                back.setdefault(node, set()).add(u)
        for node in nodes_a & nodes_b:
            sources = {u for u in nodes_a if node in self.adj.get(u, ()) and
                       self.names.of(self.adj[u][node][0]) & first} if len(nodes_a) < 400 else {
                       u for u in back.get(node, ()) if node in self.adj.get(u, ()) and
                       self.names.of(self.adj[u][node][0]) & first}
            for u in sources:
                for v in self.exits(u, node):
                    ids = self.names.of(self.adj[node][v][0])
                    if not ids & wanted:
                        continue
                    cost = self.side_cost(act.side, _turn(self.bearing(u, node), self.heading_out(node, v)), act.gentle)
                    if cost is not None:
                        out.append(Fit(0, (u, node, v), cost, tuple(notes),
                                       next((n for n in ids & wanted if n[0] == "#"), None)))
        return out

    @property
    def place_words(self):
        if self._place_words is None:
            self._place_words = PlaceWords(self.r.places)
        return self._place_words

    def entries_near(self, act, node, within=ENTRY_REACH):
        """Turns onto the named road at junctions within `within` metres of node, whatever road they're from."""
        _, wanted, notes = self._wanted(act)
        if not wanted:
            return []
        la, lo = self.pos[node]
        dlat = within / 111195
        dlon = dlat / max(0.2, math.cos(math.radians(la)))
        out = []
        for n in self.r.name_nodes_near(wanted, la, lo, dlat, dlon):
            if meters(self.pos[n], (la, lo)) > within:
                continue
            for u, (tags, _) in self.adj.get(n, {}).items():
                if self.names.of(tags) & wanted or n not in self.adj.get(u, {}):
                    continue
                for v in self.exits(u, n):
                    ids = self.names.of(self.adj[n][v][0])
                    if not ids & wanted:
                        continue
                    cost = self.side_cost(act.side, _turn(self.bearing(u, n), self.heading_out(n, v)), act.gentle)
                    if cost is not None:
                        out.append(Fit(0, (u, n, v), cost + 0.5, tuple(notes), next((x for x in ids & wanted if x[0] == "#"), None)))
        return out

    def start_legs(self, start, act):
        """Leave a known start point for the nearest suitable road."""
        exact, loose, _ = self._wanted(act)
        near = {}
        for node, (la, lo) in self.r.near(start[0], start[1], .005, .006):
            for v, (tags, _) in self.adj.get(node, {}).items():
                ids = self.names.of(tags)
                if ids and (not loose or ids & loose):
                    d = meters(start, (la, lo))
                    key = min(ids)
                    if key not in near or d < near[key][0]:
                        near[key] = d, node
        out = []
        for d, node in sorted(near.values())[:4]:
            la, lo = self.pos[node]
            away = math.degrees(math.atan2((lo - start[1]) * math.cos(math.radians(la)), la - start[0])) % 360
            for v, (tags, _) in self.adj[node].items():
                if not self.names.of(tags) or (loose and not self.names.of(tags) & loose):
                    continue
                cost = self.side_cost(act.side, _turn(away, self.heading_out(node, v)), False)
                out.append(Fit(0, (v if len(self.adj[node]) == 1 else next((u for u in self.adj[node] if u != v), v), node, v),
                               (cost if cost is not None else 4) + d / 100, (), None, d if d > 120 else 0.0))
        return out


# ---------------------------------------------------------------- the search

@dataclass
class Spot:
    line: int
    act: Act
    miles: float | None
    lat: float | None = None
    lon: float | None = None
    flags: tuple = ()
    section: int = 0
    node: int | None = None     # the map node it's at


@dataclass
class Plan:
    lines: list[Line]
    spots: dict                 # line number -> list of Spot
    path: list                  # driven (lat, lon) sections
    cost: float
    nodes: list = field(default_factory=list)   # the same sections as map nodes (speeds.Drive)

    def of(self, line):
        got = [s for s in self.spots.get(line.number, []) if s.miles is not None]
        return got[0] if got else None


class TooSlow(Exception):
    """The course took longer than the time allowed (plan's deadline)."""


def plan(planner: Planner, lines: list[Line], start=None, deadline=None) -> Plan:
    acts = [a for line in lines for a in line.acts]
    states = [State(0.0, None)]
    begun = False
    for act in acts:
        if deadline and time.monotonic() > deadline:
            raise TooSlow()
        new: list[State] = []
        for s in states:
            new += _advance(planner, s, act, start if not begun else None)
        begun = begun or act.kind != "ON" or any(x.leg is not None for x in new)
        best: dict = {}
        for s in new:
            key = (id(s.leg), s.at, s.road, s.parked)
            if key not in best or s.cost < best[key].cost:
                best[key] = s
        states = sorted(best.values(), key=lambda s: s.cost)[:BEAM if any(x.leg for x in best.values()) else 4]
    final = min(states, key=lambda s: s.cost)
    records = []
    node = final.log
    while node:
        records.append(node[0])
        node = node[1]
    return _finish(planner, lines, records[::-1], final)


def _advance(p, s, act, start):
    out = []
    if act.kind == "ON" and not (start and s.leg is None):   # 'Continue on X': only useful while we are lost
        if s.leg is None and not start:
            return [State(s.cost, None, 2, 0.0, tuple(act.roads), None, True, True, s.log, s.section, s.last)]
        return [s]

    def go(fit, base, leg_from=None, at_index=None, flags=(), section=None, broken=None):
        meters_here = base
        leg = p.leg(fit.prefix, fit.number)
        rec = ("turn", act, s.leg, s.at, fit.index, meters_here, fit.prefix[1], fit.flags + flags,
               s.section if section is None else section, leg)
        return State(s.cost + fit.cost, leg, 2, meters_here, (), None, True,
                     s.broken if broken is None else broken, (rec, s.log),
                     s.section if section is None else section, (fit.prefix[1], meters_here))

    def bridged(before, extra):
        """Turns onto the named road reached by the shortest drive from s.last."""
        near = [f for f in p.anchors(before, act)]
        joins = p.bridge(s.last, near) if s.last and near else ()
        if not near and s.last:
            # the road turned onto doesn't meet the one we're on: where it starts near here, reached by the
            # shortest drive (Rams Horn Grade into Volcano, then on to Volcano Pioneer Rd)
            joins = p.reach_road(s.last, act)
            extra += 1.0
        for f, d, nodes, odd in joins:
            g = Fit(0, f.prefix, f.cost + extra + odd + 0.35 * d / MILE, f.flags, f.number)
            st = go(g, s.last[1] + d, flags=(
                f"the way here could not be followed from the text; joined by the shortest drive ({d / MILE:.2f} mi)",))
            rec = ("bridge", act, nodes)
            out.append(State(**{**st.__dict__, "log": (st.log[0], (rec, s.log))}))

    if act.kind == "ON":
        # 'Leave Placerville on South Hwy. 49' first: from the start pin onto the nearest of that road
        lead = Act("TURN", "ANY", act.roads, line=act.line)
        for f in p.start_legs(start, lead):
            out.append(go(f, f.extra, broken=False))
        return out or [s]
    skip = State(s.cost + SKIP, s.leg, s.at, s.miles, s.road, s.parked, s.parked_known, s.broken,
                 (("skip", act, s.leg, s.at, s.section), s.log), s.section, s.last)
    if start:
        fits = p.start_legs(start, act)
        for f in fits:
            out.append(go(f, f.extra, broken=False))
        if out:
            return out
    if s.leg is None:
        if act.kind == "TURN" and act.roads and s.road:
            bridged(s.road, 1.0)
            for f in () if out else p.anchors(s.road, act):
                f.cost += 2
                if s.last:
                    away = meters(p.pos[s.last[0]], p.pos[f.prefix[1]]) / MILE
                    f.cost += min(6.0, 0.3 * away)
                out.append(go(f, 0.0, flags=("mileage starts again here: the drive up to this turn could not be followed",)
                              if s.section or s.log else (), section=s.section + 1, broken=True))
        road = tuple(act.roads) if act.roads and act.kind in ("TURN", "EXIT") else s.road
        out.append(State(s.cost + (SKIP if s.road and act.kind == "TURN" else 1.0), None, 2, 0.0, road, None, True, True,
                         (("skip", act, None, 0, s.section), s.log), s.section, s.last))
        return out
    here = lambda i: s.miles + s.leg.odo[i] - s.leg.odo[1]
    if act.kind == "CROSS" and act.place and not act.roads:
        # 'Straight past Cook's Station': placed at the named place beside the road ahead, if the map has it;
        # either way the drive carries on along the same road
        for i, cost, name in p.place_fits(s, act):
            rec = ("enter", act, s.leg, s.at, i, here(i), s.leg.path[i], (f"placed at '{name}' on the map",), s.section, None)
            out.append(State(s.cost + cost * 0.5, s.leg, i, s.miles, (), None, True, s.broken, (rec, s.log), s.section,
                             (s.leg.path[i], here(i))))
        if not out and act.or_roads:    # no place by that name: a road crossed, as 'Straight at Missouri Flat'
            act = Act("CROSS", act.side, list(act.or_roads), act.landmark, None, act.gentle, act.line)
        else:
            out.append(State(s.cost + (2.0 if out else 1.0), s.leg, s.at, s.miles, (), None, True, s.broken,
                             (("unplaced", act, s.leg, s.at, s.section), s.log), s.section, s.last))
            return out
    if act.kind == "CROSS":
        cost = 0.0
        if act.roads:
            _, loose, _ = p._wanted(act)
            i, found = s.at, False
            while s.leg.reach(i) and s.leg.odo[i] - s.leg.odo[s.at] < 25 * MILE and loose:
                if any(p.names.of(p.adj[s.leg.path[i]][v][0]) & loose for v in p.exits(s.leg.path[i - 1], s.leg.path[i])):
                    found = True
                    break
                i += 1
            cost = 0.0 if found else 2.0
        return [State(s.cost + cost, s.leg, s.at, s.miles, s.road, None, True, s.broken,
                      (("cross", act, s.leg, s.at, s.miles, s.section), s.log), s.section, s.last)]
    if act.kind == "ENTER" and act.at_roads and s.leg is not None:
        # 'STRAIGHT at Fairplay Rd. into park for a pit stop': the stop is at the junction with that road,
        # across it (or to the side said); the line goes at the junction, and so does the way out
        junction = Act("TURN", "ANY", act.at_roads, line=act.line)
        for f in p.turn_fits(s, junction)[:3]:
            i = f.index
            rec = ("enter", act, s.leg, s.at, i, here(i), s.leg.path[i], (), s.section, None)
            out.append(State(s.cost + f.cost, s.leg, i, s.miles, (), act.side, True, s.broken, (rec, s.log),
                             s.section, (s.leg.path[i], here(i))))
    if act.kind == "ENTER":
        for i, cost, name in p.place_fits(s, act):
            rec = ("enter", act, s.leg, s.at, i, here(i), s.leg.path[i], (), s.section, None)
            out.append(State(s.cost + cost, s.leg, i, s.miles, (), act.side, True, s.broken, (rec, s.log), s.section,
                             (s.leg.path[i], here(i))))
        out.append(State(s.cost + 3.5, s.leg, s.at, s.miles, (), act.side, False, s.broken,
                         (("unplaced", act, s.leg, s.at, s.section), s.log), s.section, s.last))
        return out
    if act.kind == "EXIT" and s.parked == "STRAIGHT" and s.parked_known and s.leg is not None and s.at > 0:
        # out of a stop straight across a junction: you come back to the junction facing the way you came
        # from, so 'RIGHT out of park on Fairplay Rd.' is judged from that side
        node, back = s.leg.path[s.at], s.leg.path[s.at - 1]
        _, wanted, notes = p._wanted(act) if act.roads else (None, None, ())
        came = (p.bearing(back, node) + 180) % 360
        for v in p.adj.get(node, {}):
            ids = p.names.of(p.adj[node][v][0])
            if wanted is not None and not ids & wanted:
                continue
            cost = p.side_cost(act.side, _turn(came, p.heading_out(node, v)), act.gentle)
            if cost is not None:
                number = next((x for x in ids & wanted if x[0] == "#"), None) if wanted else None
                f = Fit(s.at, (back, node, v), cost + (0 if wanted else 1.0), tuple(notes), number)
                out.append(go(f, here(s.at)))
        if out:
            return out + [skip]
    if act.kind == "EXIT":
        side = s.parked
        if side and s.parked_known and side != act.side and side != "STRAIGHT":     # turn back
            i, path = s.at, s.leg.path
            if s.leg.reach(i + 1) and path[i - 1] in p.adj.get(path[i], {}):
                f = Fit(i, (path[i + 1], path[i], path[i - 1]), 0.0)
                out.append(go(f, here(i)))
        elif side and not s.parked_known and side != act.side and "STRAIGHT" not in (side, act.side):
            i, path = s.at, s.leg.path
            if s.leg.reach(i + 1) and path[i - 1] in p.adj.get(path[i], {}):
                f = Fit(i, (path[i + 1], path[i], path[i - 1]), 1.0)
                out.append(go(f, here(i), flags=(
                    "the stop's position is not known: the drive to it and back is missing from the mileage",)))
        elif side is None and act.side != "STRAIGHT" and s.leg.reach(s.at + 1) and \
                s.leg.path[s.at - 1] in p.adj.get(s.leg.path[s.at], {}):
            path = s.leg.path                   # which side the stop was on is not stated
            f = Fit(s.at, (path[s.at + 1], path[s.at], path[s.at - 1]), 3.0)
            out.append(go(f, here(s.at), flags=(
                "read as heading back the way you came after the stop; the drive to it and back is missing from the mileage",)))
        if side == act.side or side is None:                                      # carry on
            rec = (("resume", act, s.leg, s.at, s.at, here(s.at), s.leg.path[s.at], (), s.section, None)
                   if s.parked_known and side else ("unplaced", act, s.leg, s.at, s.section))
            out.append(State(s.cost + (0 if side else 1.5), s.leg, s.at, s.miles, (), None, True, s.broken,
                             (rec, s.log), s.section, s.last))
        if act.roads and side is None or (side and not s.parked_known):
            # we may have stopped on another road, or turned back at an unknown point
            out.append(State(s.cost + 5, None, 2, 0.0, tuple(act.roads) or tuple(
                x.title() for x in sorted(s.leg.road[s.at]) if x[0] != "#")[:1], None, True, True,
                (("skip", act, s.leg, s.at, s.section), s.log), s.section, s.last))
        if act.roads:
            for f in p.turn_fits(s, act):
                out.append(go(f, here(f.index)))
        return out + [skip]
    for f in p.turn_fits(s, act):
        out.append(go(f, here(f.index)))
    if act.roads:
        current = tuple(x.title() if x[0] != "#" else "Hwy " + x[1:] for x in sorted(s.leg.road[s.at]))[:2]
        near = p.pos[s.leg.path[s.at]]
        if not out or min(o.cost for o in out) > s.cost + 4:
            bridged(current, 4.0)
        for f in p.anchors(current, act) if not out else ():
            d = meters(near, p.pos[f.prefix[1]]) / MILE
            if d < 30:
                f.cost += 7 + d * 0.3
                out.append(go(f, 0.0, flags=("mileage starts again here: the drive up to this turn could not be followed",),
                              section=s.section + 1, broken=True))
        lost = State(s.cost + SKIP, None, 2, 0.0, tuple(act.roads), None, True, True,
                     (("skip", act, s.leg, s.at, s.section), s.log), s.section, s.last)
        out.append(lost)
    return out + [skip]


def _finish(p, lines, records, final):
    spots: dict = {}
    path, nodes = [], []

    def add(act, miles, node, flags, section):
        lat, lon = p.pos[node] if node is not None else (None, None)
        spots.setdefault(act.line, []).append(
            Spot(act.line, act, None if miles is None else miles / MILE, lat, lon, tuple(flags), section,
                 node if miles is not None else None))

    waiting = []

    def place(leg, first, last, miles0, section):
        """Put straight-ahead instructions on the finished leg, in order."""
        nonlocal waiting
        spots_at = []
        for i in range(first, last):
            opts = p.exits(leg.path[i - 1], leg.path[i])
            if len(opts) > 1:
                spots_at.append(i)
        for act in waiting:
            pool, flags = [], []
            side = lambda i: [p.names.of(p.adj[leg.path[i]][v][0]) for v in p.exits(leg.path[i - 1], leg.path[i])
                              if v != leg.path[i + 1]]
            if act.roads:
                _, loose, notes = p._wanted(act)
                flags += notes
                pool = [i for i in spots_at if any(n & loose for n in side(i))]
            elif act.landmark in ("STOP", "SIGNAL"):
                seen = {i: p.landmark(act.landmark, leg.path, i) for i in spots_at}
                pool = [i for i in spots_at if seen[i]]
                if not pool and act.landmark == "STOP":
                    pool = [i for i in spots_at if seen[i] is None and sum(1 for n in side(i) if n) >= 2]
                    flags.append("placed by guess: no STOP is mapped on this stretch")
                if len(pool) > 1:
                    flags.append(f"{len(pool)} possible places; the first was used")
            if pool:
                i = pool[0]
                add(act, miles0 + leg.odo[i] - leg.odo[1], leg.path[i], flags, section)
                spots_at = [k for k in spots_at if k > i]
            else:
                add(act, None, None, [f"could not find {act.roads[0] if act.roads else act.landmark or 'this junction'} on this stretch"], section)
        waiting = []

    for r in records:
        kind, act = r[0], r[1]
        if kind == "bridge":
            path.append([p.pos[n] for n in r[2]])
            nodes.append(list(r[2]))
        elif kind == "cross":
            waiting.append(act)
            cross_leg = r
        elif kind in ("turn", "enter", "resume"):
            _, _, leg, at, i, miles, node, flags, section, _ = r
            if leg is not None and i:
                place(leg, at, i, miles - (leg.odo[i] - leg.odo[1]), section)
                if kind != "resume":
                    path.append([p.pos[n] for n in leg.path[max(1, at - 1):i + 1]])
                    nodes.append(list(leg.path[max(1, at - 1):i + 1]))
            for w in waiting:
                add(w, None, None, ["the turn after this one could not be followed"], section)
            waiting = []
            add(act, miles, node, flags, section)
        elif kind == "unplaced":
            what = act.place or "this stop"
            add(act, None, None, [f"the position of {what} is not known"], r[4])
        else:
            add(act, None, None, ["could not be followed on the map" if act.roads or act.kind != "TURN"
                                  else "no road name given and no junction fits"], r[4])
    if final.leg is not None and waiting:
        final.leg.reach(final.at + 400)
        place(final.leg, final.at, len(final.leg.path) - 1, final.miles, final.section)
        nodes.append(list(final.leg.path[max(1, final.at - 1):]))    # for timing the last stretches (speeds.py)
    for w in waiting:
        add(w, None, None, ["could not be placed"], final.section)
    return Plan(lines, spots, path, final.cost, nodes)
