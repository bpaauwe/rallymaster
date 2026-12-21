"""Add mileages and GPS positions to written driving instructions.

Library use:
    steps  = parse_route(text)
    graph  = load_graph(cache_path, bbox)
    result = walk_route(graph, steps, (lat, lon))
    print(result.to_text())

Mileage is zero at the first instruction (normally the parking-lot exit).
Every figure is measured along OpenStreetMap road centrelines.
"""
from __future__ import annotations

import argparse
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx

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


def _as_list(value) -> list[str]:
    if value is None:
        return []
    return [str(v) for v in value] if isinstance(value, (list, tuple, set)) else [str(value)]


def edge_names(data) -> set[str]:
    return {normalize(n) for n in _as_list(data.get("name"))}


def match_road(data, target: str, aliases: dict[str, str] | None = None) -> int:
    """2 = same name or route number, 1 = same name but another road type, 0 = no."""
    wanted = normalize((aliases or {}).get(target, target))
    names = edge_names(data)
    if wanted in names:
        return 2
    number = re.fullmatch(r"(?:(?:us|ca|state|county|sr|highway|route|interstate|i) ?)+(\d+)", wanted)
    if number:
        refs = [r for v in _as_list(data.get("ref")) for r in v.split(";")]
        if any(re.findall(r"\d+", r) == [number.group(1)] for r in refs):
            return 2
    return 1 if _core(wanted) in {_core(n) for n in names} else 0


# ------------------------------------------------------------------ map data

def load_graph(cache: str | Path, bbox=None):
    """Load a cached road graph, or download bbox (west, south, east, north)."""
    import osmnx as ox
    cache = Path(cache)
    if cache.exists():
        return ox.load_graphml(cache)
    if bbox is None:
        raise ValueError(f"{cache} does not exist and no bounding box was given")
    cache.parent.mkdir(parents=True, exist_ok=True)
    ox.settings.cache_folder = str(cache.parent / "osm_cache")
    graph = ox.graph_from_bbox(tuple(bbox), network_type="drive_service",
                               simplify=False, retain_all=True)
    ox.save_graphml(graph, cache)
    return graph


# ------------------------------------------------------------------- walking

@dataclass
class Spot:
    move: Move
    label: str
    miles: float
    lat: float
    lon: float


@dataclass
class StepResult:
    step: Step
    miles: float | None = None
    lat: float | None = None
    lon: float | None = None
    flags: list[str] = field(default_factory=list)
    moves: list["Spot"] = field(default_factory=list)   # every turn in the step

    def to_line(self) -> str:
        if self.miles is None:
            return f"|{self.step.text}|"
        return f"{self.miles:.2f}|{self.step.text}|{self.lat:.5f},{self.lon:.5f}"


@dataclass
class RouteResult:
    steps: list[StepResult]
    path: list[tuple[float, float]]
    notes: list[str]

    def to_text(self) -> str:
        return "\n".join(s.to_line() for s in self.steps)


    def details(self) -> str:
        """Every single turn, for checking."""
        return "\n".join(f"  {r.step.number:>2}  {m.miles:6.2f}  {m.lat:.5f},{m.lon:.5f}  {m.label}"
                         for r in self.steps for m in r.moves)


class RouteError(Exception):
    pass


def _turn(before: float, after: float) -> float:
    """Signed turn in degrees; positive is clockwise (right)."""
    return (after - before + 180) % 360 - 180


def _angle_ok(action: str | None, angle: float) -> bool:
    if action == "RIGHT":
        return 30 <= angle <= 150
    if action == "LEFT":
        return -150 <= angle <= -30
    if action == "STRAIGHT":
        return abs(angle) < 30
    return True


class Walker:
    def __init__(self, graph, aliases=None):
        self.g = graph
        self.aliases = aliases or {}

    # geometry helpers
    def pos(self, n):
        d = self.g.nodes[n]
        return d["y"], d["x"]

    def bearing(self, a, b) -> float:
        (y1, x1), (y2, x2) = self.pos(a), self.pos(b)
        return math.degrees(math.atan2(
            (x2 - x1) * math.cos(math.radians((y1 + y2) / 2)), y2 - y1)) % 360

    def dist(self, a, b) -> float:
        (y1, x1), (y2, x2) = self.pos(a), self.pos(b)
        k = math.cos(math.radians((y1 + y2) / 2))
        return math.hypot((x2 - x1) * k, y2 - y1) * 111195

    def edge(self, u, v):
        return min(self.g[u][v].values(), key=lambda d: float(d["length"]))

    def exits(self, prev, node):
        return [v for v in self.g.successors(node) if v not in (prev, node)]

    def heading_out(self, node, nxt) -> float:
        """Heading of an exit, measured a little way along it to ignore kinks."""
        a, b = node, nxt
        while self.dist(node, b) < BEARING_REACH_M:
            onward = self.exits(a, b)
            if len(onward) != 1:
                break
            a, b = b, onward[0]
        return self.bearing(node, b)

    def heading_in(self, path) -> float:
        node = path[-1]
        for i in range(len(path) - 2, -1, -1):
            if self.dist(path[i], node) >= BEARING_REACH_M or i == 0:
                return self.bearing(path[i], node)
        raise RouteError("no approach direction")

    def at_map_edge(self, node) -> bool:
        if not hasattr(self, "_extent"):
            ys, xs = zip(*(self.pos(n) for n in self.g.nodes))
            self._extent = min(ys), max(ys), min(xs), max(xs)
        (y, x), (s, n, w, e) = self.pos(node), self._extent
        return min(y - s, n - y, x - w, e - x) < 0.005

    # landmarks
    def landmark(self, landmark, path) -> str | None:
        """'yes' if tagged for our approach, 'near' if only on another arm."""
        tag, node = LANDMARK_TAGS[landmark], path[-1]
        tagged = lambda n: self.g.nodes[n].get("highway") == tag
        for n in reversed(path):
            if self.dist(n, node) > LANDMARK_RADIUS_M:
                break
            if tagged(n):
                return "yes"
        reach = nx.single_source_dijkstra_path_length(
            self.undirected, node, cutoff=LANDMARK_RADIUS_M, weight="length")
        if any(tagged(n) for n in reach):
            return "yes" if landmark == "SIGNAL" else "near"
        return None

    @property
    def undirected(self):
        if not hasattr(self, "_und"):
            self._und = self.g.to_undirected(as_view=True)
        return self._und

    # following a road
    def follow(self, path, names, notes, since_turn=1e9):
        """Next node when no instruction applies, and the road names there."""
        prev, node = path[-2], path[-1]
        options = self.exits(prev, node)
        if not options:
            raise RouteError("reached the edge of the downloaded map; use a larger area"
                             if self.at_map_edge(node) else "the road ends")
        if len(options) == 1:
            data = self.edge(node, options[0])
            return options[0], edge_names(data) or names
        came = self.heading_in(path)
        proper = [v for v in options if self.edge(node, v).get("highway") != "service"]
        options = proper or options
        ranked = sorted((abs(_turn(came, self.heading_out(node, v))), v) for v in options)
        same = [r for r in ranked if names & edge_names(self.edge(node, r[1]))]
        angle, nxt = (same or ranked)[0]
        new = edge_names(self.edge(node, nxt))
        where = "%.5f,%.5f" % self.pos(node)
        if not same and names and new:
            notes.append((new, f"{'/'.join(names).title()} becomes "
                               f"{'/'.join(new).title()} at {where}"))
        if angle > 50 and since_turn > 60:     # not the kink inside a junction
            notes.append((set(), f"followed the road through a {angle:.0f} degree turn at {where}"))
        return nxt, new or names

    def find_turn(self, path, move):
        """Exit at this node that fits the move: (strength, angle, next node).

        Strength 2 is the named road, 1 the same name with another road type, and
        0.5 a junction the named road touches, but where the road on the stated
        side has another name (roads often change name at a junction)."""
        prev, node = path[-2], path[-1]
        came, found, fits, touches = self.heading_in(path), [], [], False
        for v in self.exits(prev, node):
            data = self.edge(node, v)
            strength = match_road(data, move.road, self.aliases) if move.road else 2
            touches = touches or strength == 2
            angle = _turn(came, self.heading_out(node, v))
            if _angle_ok(move.side, angle):
                (found if strength else fits).append((strength, angle, v))
        if not found and touches:
            found = [(0.5, a, v) for _, a, v in fits if edge_names(self.edge(node, v))]
        ideal = {"RIGHT": 90, "LEFT": -90}.get(move.side, 0)
        return min(found, key=lambda f: (-f[0], abs(f[1] - ideal)), default=None)

    def lot_exits(self, start, move):
        """Ways out of the start lot, nearest first: (path, next node)."""
        lat, lon = start
        k = math.cos(math.radians(lat))
        gap = lambda n: math.hypot(self.pos(n)[0] - lat, (self.pos(n)[1] - lon) * k) * 111195
        near = sorted((gap(n), n) for n in self.g.nodes if abs(self.pos(n)[0] - lat) < .01)
        if not near or near[0][0] > 400:
            raise RouteError("start point is not near any mapped road")
        lanes = [n for d, n in near if d < 200 and any(
            self.edge(n, v).get("highway") == "service" and not edge_names(self.edge(n, v))
            for v in self.g.successors(n))] or [near[0][1]]
        seen = set()
        for origin in lanes:
            costs, paths = nx.single_source_dijkstra(self.g, origin, cutoff=400, weight="length")
            for n in sorted(costs, key=costs.get):
                way = paths[n]
                if len(way) < 2 or n in seen or any(
                        edge_names(self.edge(a, b)) for a, b in zip(way, way[1:])):
                    continue
                hit = self.find_turn(paths[n], move)
                if hit and edge_names(self.edge(n, hit[2])):
                    seen.add(n)
                    yield paths[n], hit[2]


class _Drive:
    """The car: the current leg, plus everything driven so far."""

    def __init__(self, walker, text, places, crossroads):
        self.w, self.places, self.crossroads = walker, places, crossroads
        self.text = " " + normalize(text) + " "
        self.trace: list = []
        self.waiting: list = []

    def set_off(self, behind, node, nxt, meters):
        data = self.w.edge(node, nxt)
        self.path = [behind, node, nxt]
        self.odo = [meters, meters, meters + float(data["length"])]
        self.names, self.leg = edge_names(data), 1
        self.trace += [node, nxt]

    def advance(self, notes):
        nxt, self.names = self.w.follow(self.path, self.names, notes,
                                          self.odo[-1] - self.odo[self.leg])
        self.odo.append(self.odo[-1] + float(self.w.edge(self.path[-1], nxt)["length"]))
        self.path.append(nxt)

    def record(self, res, move, node, meters, label):
        lat, lon = self.w.pos(node)
        res.moves.append(Spot(move, label, meters / METERS_PER_MILE, lat, lon))

    def finish_leg(self, res, move, size, notes):
        """Trim the leg to its end, report on it, and place crossings along it."""
        w = self.w
        del self.path[size:], self.odo[size:]
        path = self.path
        self.trace += path[self.leg + 2:]
        # A name change that the route itself mentions is expected.
        res.flags += [t for new, t in notes
                      if not any(f" {_core(n)} " in self.text for n in new)]
        gap = longest = 0.0
        for a, b in zip(path[self.leg:], path[self.leg + 1:]):
            piece = w.edge(a, b)
            gap = 0.0 if edge_names(piece) else gap + float(piece["length"])
            longest = max(longest, gap)
        if longest > 400:
            res.flags.append(f"{longest / METERS_PER_MILE:.2f} mi of this leg is on unnamed road")
        _place_crossings(self)
        self.waiting = []

    def turn(self, res, move, limit_miles=MAX_LEG_MILES):
        w, notes, loose = self.w, [], None
        begin = self.odo[-1]
        while True:
            hit = w.find_turn(self.path, move)
            if hit and not move.road and move.landmark:
                hit = hit if w.landmark(move.landmark, self.path) == "yes" else None
            if hit and hit[0] == 2:
                break
            if hit and (loose is None or hit[0] > loose[1][0]):
                loose = (len(self.path), hit, len(notes))
            try:
                if loose and self.odo[-1] - self.odo[loose[0] - 1] > LOOSE_GRACE_M:
                    raise RouteError("exact road name not found")
                if self.odo[-1] - begin > limit_miles * METERS_PER_MILE:
                    raise RouteError(f"{move.road or 'turn'} not found within {limit_miles} miles")
                self.advance(notes)
            except RouteError:
                if loose is None:
                    raise
                size, hit, count = loose
                del self.path[size:], self.odo[size:], notes[count:]
                break
        node, nxt = self.path[-1], hit[2]
        road = w.edge(node, nxt)
        if hit[0] < 2:
            res.flags.append(f"the map calls '{move.road}' '{road.get('name')}' at this turn"
                             + (f" ({road['ref']})" if road.get("ref") else ""))
        self.finish_leg(res, move, len(self.path), notes)
        if move.landmark and w.landmark(move.landmark, self.path) != "yes":
            res.flags.append(f"no {move.landmark} is mapped at {move.road or 'this turn'}")
        self.record(res, move, node, self.odo[-1],
                    f"{move.side} onto {road.get('name') or 'unnamed road'}")
        behind = self.path[-2]
        history, odo = self.path[-12:], self.odo[-1]
        self.trace.append(nxt)
        self.path = history + [nxt]
        self.odo = self.odo[-12:] + [odo + float(road["length"])]
        self.names, self.leg = edge_names(road), len(history) - 1

    def enter(self, res, move):
        """Drive to the driveway nearest the named place, on the stated side."""
        w = self.w
        wanted = normalize(move.place)
        spot = next((v for k, v in self.places.items()
                     if normalize(k) in wanted or wanted in normalize(k)), None)
        if spot is None:
            raise RouteError(f"no position given for '{move.place}'")
        k = math.cos(math.radians(spot[0]))
        gap = lambda n: math.hypot(w.pos(n)[0] - spot[0], (w.pos(n)[1] - spot[1]) * k) * 111195
        notes, best, gate, begin = [], None, None, self.odo[-1]
        while True:
            here = gap(self.path[-1])
            if best is None or here < best[0]:
                best = (here, len(self.path), len(notes))
            came = w.heading_in(self.path)
            for v in w.exits(self.path[-2], self.path[-1]):
                if not edge_names(w.edge(self.path[-1], v)) and _angle_ok(
                        move.side, _turn(came, w.heading_out(self.path[-1], v))):
                    if gate is None or here < gate[0]:
                        gate = (here, len(self.path), len(notes))
            if here > best[0] + 600 and best[0] < 400:
                break
            try:
                if self.odo[-1] - begin > MAX_LEG_MILES * METERS_PER_MILE:
                    raise RouteError("too far")
                self.advance(notes)
            except RouteError:
                break
        if best[0] > 400:
            raise RouteError(f"this road does not pass '{move.place}'")
        if gate and gate[0] <= best[0] + 150:
            _, size, count = gate
        else:
            _, size, count = best
            res.flags.append(f"no driveway is mapped on the {move.side.lower()} for "
                             f"{move.place}; used the nearest point on the road")
        ahead = self.path[size] if size < len(self.path) else None
        self.finish_leg(res, move, size, notes[:count])
        self.record(res, move, self.path[-1], self.odo[-1], f"{move.side} into {move.place}")
        self.parked = move.side, self.path[-2], self.path[-1], ahead, self.odo[-1]
        self.path = None

    def leave(self, res, move):
        """Leaving by the side we came in continues; the other side turns back."""
        side, behind, node, ahead, meters = self.parked
        nxt, back = (ahead, behind) if side == move.side else (behind, ahead)
        if nxt is None or not self.w.g.has_edge(node, nxt):
            raise RouteError(f"cannot turn {move.side.lower()} out of the lot on this road")
        self.set_off(back if back is not None else nxt, node, nxt, meters)
        self.record(res, move, node, meters,
                    f"{move.side} out of lot onto {'/'.join(self.names).title() or 'road'}")


def walk_route(graph, steps: list[Step], start: tuple[float, float],
               aliases: dict[str, str] | None = None,
               crossroads: dict[int, str] | None = None,
               places: dict[str, tuple[float, float]] | None = None) -> RouteResult:
    """Drive the graph.

    aliases maps a road name as written to its map name; crossroads maps a
    STRAIGHT step's number to the road it crosses; places gives the position of
    each lot the route stops at. Distance inside lots is not counted."""
    w = Walker(graph, aliases)
    results = [StepResult(s) for s in steps]
    todo = [(res, move) for res in results for move in res.step.moves]
    if not todo:
        return RouteResult(results, [], [])
    car = _Drive(w, " ".join(s.text for s in steps), places or {}, crossroads or {})

    # Of the ways out of the start lot, take the nearest that reaches the next turn.
    first_res, first = todo[0]
    following = next((m for _, m in todo[1:] if m.kind != "CROSS"), None)
    chosen, fallback = None, None
    for approach, nxt in w.lot_exits(start, first):
        fallback = fallback or (approach, nxt)
        if first.road or following is None or following.kind != "TURN":
            break
        trial = _Drive(w, car.text, {}, {})
        trial.set_off(approach[-2], approach[-1], nxt, 0.0)
        try:
            trial.turn(StepResult(first_res.step), following, limit_miles=2)
            chosen = approach, nxt
            break
        except RouteError:
            continue
    if chosen is None:
        chosen = fallback
    if chosen is None:
        raise RouteError(f"could not find a way out of the start point matching '{first_res.step.text}'")
    approach, nxt = chosen
    car.set_off(approach[-2], approach[-1], nxt, 0.0)
    car.record(first_res, first, approach[-1], 0.0,
               f"{first.side} out of start onto {'/'.join(car.names).title()}")

    for n, (res, move) in enumerate(todo[1:], 1):
        try:
            if move.kind == "CROSS":
                car.waiting.append((res, move))
            elif move.kind == "EXIT":
                car.leave(res, move)
            elif move.kind == "ENTER":
                car.enter(res, move)
            else:
                car.turn(res, move)
        except RouteError as err:
            res.flags.append(f"{err}; this and later turns were not measured")
            break
    for res, _ in car.waiting:
        res.flags.append("not placed because the next turn was not found")

    here = w.pos(approach[-1]) + (0.0,)
    for res in results:
        res.moves.sort(key=lambda m: m.miles)
        if res.step.number == 0:
            res.miles, (res.lat, res.lon) = 0.0, start
        elif res.moves:
            res.miles, res.lat, res.lon = res.moves[0].miles, res.moves[0].lat, res.moves[0].lon
            here = res.moves[-1].lat, res.moves[-1].lon, res.moves[-1].miles
        elif not res.step.moves and here:
            res.lat, res.lon, res.miles = here       # 'Continue on ...': no turn of its own
        if res.step.moves and len(res.moves) < len(res.step.moves):
            here = None
    return RouteResult(results, [w.pos(n) for n in car.trace], [])


def _place_crossings(car):
    """Put STRAIGHT steps on the driven leg, in order.

    Preference: a landmark mapped on our approach; then a named four-way crossing
    with nothing mapped; last, a crossing where only the other road has the
    landmark, since that suggests our road does not stop there."""
    w, path, odo, first = car.w, car.path, car.odo, car.leg
    last = len(path) - 1
    crossings = [i for i in range(first, last) if len(w.exits(path[i - 1], path[i])) > 1]

    def side_names(i):
        found = [edge_names(w.edge(path[i], v)) for v in w.exits(path[i - 1], path[i])
                 if v != path[i + 1]]
        return [n for n in found if n]

    def describe(i):
        road = "/".join(sorted(set().union(*side_names(i)))) or "unnamed road"
        return f"{odo[i] / METERS_PER_MILE:.2f} mi at {road.title()}"

    for res, move in car.waiting:
        want, pinned = move.landmark, move.road or car.crossroads.get(res.step.number)
        if pinned:
            pool = [i for i in crossings if any(
                match_road(w.edge(path[i], v), pinned, w.aliases)
                for v in w.exits(path[i - 1], path[i]) if v != path[i + 1])]
            if not pool:
                res.flags.append(f"{pinned} does not cross this leg; not placed")
                continue
        else:
            ranked = {"yes": [], None: [], "near": []}
            for i in crossings:
                seen = w.landmark(want, path[:i + 1]) if want else None
                if seen == "yes" or len(side_names(i)) >= 2:
                    ranked[seen].append(i)
            pool = ranked["yes"] or ranked[None] or ranked["near"]
            if not pool:
                res.flags.append(f"no likely {want or 'crossing'} on this leg; not placed")
                continue
            if want and not ranked["yes"]:
                res.flags.append(f"no {want} is mapped on this leg; placed at a crossroad by guess")
            if len(pool) > 1:
                res.flags.append(f"{len(pool)} possible places; first one used. Others: "
                                 + "; ".join(describe(i) for i in pool[1:6]))
        names = "/".join(sorted(set().union(*side_names(pool[0])))).title()
        car.record(res, move, path[pool[0]], odo[pool[0]], f"STRAIGHT across {names or 'road'}")
        crossings = [i for i in crossings if i > pool[0]]


# -------------------------------------------------------------------- output

def write_map(result: RouteResult, filename: str | Path) -> None:
    import folium
    from html import escape
    # USGS tiles need no key and, unlike OpenStreetMap's, load in a page opened from disk.
    usgs = "https://basemap.nationalmap.gov/arcgis/rest/services/{}/MapServer/tile/{{z}}/{{y}}/{{x}}"
    m = folium.Map(tiles=None)
    for label, service in (("Map", "USGSTopo"), ("Satellite", "USGSImageryOnly")):
        folium.TileLayer(usgs.format(service), name=label, attr="USGS The National Map",
                         max_native_zoom=16, max_zoom=19, show=label == "Map").add_to(m)
    folium.PolyLine(result.path, color="#1565c0", weight=5, opacity=.8).add_to(m)
    for r in result.steps:
        for m_ in r.moves[1:]:
            folium.CircleMarker((m_.lat, m_.lon), radius=6, color="#1565c0", fill=True,
                                fill_color="#fff", fill_opacity=1, popup=folium.Popup(escape(
                                    f"step {r.step.number}: {m_.label}, {m_.miles:.2f} mi"),
                                    max_width=300)).add_to(m)
    for r in result.steps:
        if r.miles is None or not r.moves:
            continue
        colour = "#c62828" if r.flags else "#2e7d32"
        body = f"<b>{r.step.number}. {escape(r.step.text)}</b><br>{r.miles:.2f} mi"
        body += "".join(f"<br><i>{escape(f)}</i>" for f in r.flags)
        folium.Marker((r.lat, r.lon), popup=folium.Popup(body, max_width=320),
                      icon=folium.DivIcon(icon_size=(26, 26), icon_anchor=(13, 13), html=(
                          f'<div style="background:{colour};color:#fff;border-radius:50%;width:26px;'
                          f'line-height:26px;text-align:center;font-weight:bold">{r.step.number}</div>'
                      ))).add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    lats, lons = zip(*result.path)
    m.fit_bounds([(min(lats), min(lons)), (max(lats), max(lons))])
    m.save(str(filename))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Add mileages and positions to a written route.")
    p.add_argument("route", help="text file with one instruction per line")
    p.add_argument("--start", required=True, help="start point as lat,lon")
    p.add_argument("--graph", required=True, help="cached road graph (.graphml)")
    p.add_argument("--bbox", help="west,south,east,north to download if the cache is missing")
    p.add_argument("--alias", action="append", default=[], metavar="WRITTEN=MAPPED",
                   help="road name on the map for a name in the route")
    p.add_argument("--cross", action="append", default=[], metavar="STEP=ROAD",
                   help="crossroad where a STRAIGHT step happens, e.g. '4=Old Sacramento Rd'")
    p.add_argument("--place", action="append", default=[], metavar="NAME=LAT,LON",
                   help="position of a lot the route stops at")
    p.add_argument("--no-split", action="store_true",
                   help="keep lines with several turns whole, measured at their first turn")
    p.add_argument("--details", action="store_true", help="also list every single turn")
    p.add_argument("--out", help="write the result lines to this file")
    p.add_argument("--map", help="write an HTML map to this file")
    a = p.parse_args(argv)
    bbox = [float(v) for v in a.bbox.split(",")] if a.bbox else None
    lat, lon = (float(v) for v in a.start.split(","))
    steps = parse_route(Path(a.route).read_text(), split=not a.no_split)
    result = walk_route(load_graph(a.graph, bbox), steps, (lat, lon),
                        dict(x.split("=", 1) for x in a.alias),
                        {int(k): v for k, v in (x.split("=", 1) for x in a.cross)},
                        {k: tuple(float(n) for n in v.split(","))
                         for k, v in (x.split("=", 1) for x in a.place)})
    print(result.to_text())
    if a.details:
        print("\nEvery turn (step, miles, position):\n" + result.details())
    flagged = [r for r in result.steps if r.flags]
    if flagged:
        print("\nCheck these steps:")
        for r in flagged:
            for f in r.flags:
                print(f"  step {r.step.number}: {f}")
    if a.out:
        Path(a.out).write_text(result.to_text() + "\n")
    if a.map and result.path:
        write_map(result, a.map)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
