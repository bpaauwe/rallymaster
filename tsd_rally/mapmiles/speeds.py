"""Road speeds and driving times for Mileages from the map (docs/design/map-mileages.md, speeds).

A road's speed is its posted limit where OpenStreetMap has one (maxspeed, kept by build.py), else a
usual speed for its type in California, as routing apps assume. A stretch's time is its roads at those
speeds plus a little for each stop sign and signal on it and for the turn it ends with. A rough guide
for planning, not a prediction: traffic, curves and hills change it.
"""
from __future__ import annotations

import re

from .store import meters

MILE = 1609.344

# usual speeds (mph) where nothing is posted: California's 25 mph for streets in town (residence or
# business districts), 55 mph for an unposted two-lane highway, lower than the posted limits on most
# main roads
DEFAULT_MPH = {
    "motorway": 65, "motorway_link": 40, "trunk": 55, "trunk_link": 35, "primary": 50, "primary_link": 30,
    "secondary": 45, "secondary_link": 30, "tertiary": 40, "tertiary_link": 25, "unclassified": 35,
    "road": 30, "residential": 25, "living_street": 15,
}
STOP_S = 10                 # a stop sign: slow, stop, look, go
SIGNAL_S = 15               # a signal: about half are red, waiting around 30 s
TURN_S = 5                  # the turn an instruction makes


def posted_mph(tags):
    """A road's posted limit in mph, or None: '45 mph', '45', '70 km/h' (OpenStreetMap's maxspeed)."""
    raw = (tags.get("maxspeed") or "").split(";")[0].strip().lower()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(mph|km/h|kmh|kph)?$", raw)
    if not m:
        return None
    v = float(m[1])
    if m[2] in ("km/h", "kmh", "kph"):
        v /= 1.609344
    elif m[2] is None and v > 85:                  # a bare number is km/h in OpenStreetMap...
        v /= 1.609344
    return round(v) if 5 <= v <= 85 else None


LOCAL_MIN_MILES = 20.0      # posted miles a road type needs on the map before its typical limit is used
LOCAL_MIN_SHARE = 0.20      # ... and the share of its length that's posted: with fewer, the posted ones are
                            # the bigger roads of the type (5% of back roads posted 50 isn't what the rest are)


def posted_report(adj):
    """[(road type, typical posted mph, share of its length posted, posted miles)] for every type with a
    posted limit: the typical limit is the length-weighted median, to the nearest 5 mph."""
    total, by_kind = {}, {}
    for nbrs in adj.values():
        for tags, length in nbrs.values():
            kind = tags.get("highway")
            if not kind:
                continue
            total[kind] = total.get(kind, 0.0) + length
            p = posted_mph(tags)
            if p:
                by_kind.setdefault(kind, []).append((p, length))
    out = []
    for kind, got in by_kind.items():
        posted = sum(m for _, m in got)
        got.sort()
        run, typical = 0.0, None
        for mph, m in got:
            run += m
            if run >= posted / 2:
                typical = int(min(70, max(15, 5 * round(mph / 5))))
                break
        out.append((kind, typical, posted / total[kind], posted / MILE))
    return sorted(out, key=lambda x: -x[3])


def usable(kind, share, posted_miles):
    """Is a road type's typical posted limit good enough to use for its roads without one? Not for ramps
    (_link: they often carry the road's own limit, not how they're driven), and only where enough of the
    type is posted to be typical of it."""
    return not kind.endswith("_link") and share >= LOCAL_MIN_SHARE and posted_miles >= LOCAL_MIN_MILES


def local_defaults(adj):
    """{road type: its typical posted limit (mph)} on this map, for the types where it's usable. Worked
    out when the map file is built (store.write) and used where a road has no posted limit."""
    return {k: mph for k, mph, share, miles in posted_report(adj) if mph and usable(k, share, miles)}


def mph_of(tags, local=None):
    """(mph, posted?) for a road: its posted limit, else the typical posted limit for its type on this map
    (local), else the usual speed for its type."""
    p = posted_mph(tags)
    if p:
        return p, True
    kind = tags.get("highway")
    return (local or {}).get(kind) or DEFAULT_MPH.get(kind, 30), False


def _join(pieces):
    """The planner reports what it drove leg by leg; a leg starts where the one before ended (or a node or
    two before). Join those into one chain, so a stretch can run across legs."""
    out = []
    for nodes in pieces:
        nodes = list(nodes)
        if not nodes:
            continue
        if out:
            last = out[-1]
            k = next((k for k in (3, 2, 1) if len(nodes) >= k and len(last) >= k and nodes[:k] == last[-k:]), 0)
            if k:
                last.extend(nodes[k:])
                continue
        out.append(nodes)
    return out


class Drive:
    """The roads the planner drove, as one chain of map nodes per piece it followed, with distance and
    time along each piece."""

    def __init__(self, planner, pieces):
        self.p = planner
        self.where = {}             # node -> [(piece, index)]
        self.pieces = []
        local = planner.r.default_speeds() if hasattr(planner.r, "default_speeds") else {}
        for k, nodes in enumerate(_join(pieces)):
            dist, secs, parts = [0.0], [0.0], []
            for a, b in zip(nodes, nodes[1:]):
                tags, length = self._edge(a, b)
                mph, posted = mph_of(tags, local)
                t = length / (mph * MILE / 3600)
                mark = planner.r.tags.get(b)
                t += STOP_S if mark == "stop" else SIGNAL_S if mark == "traffic_signals" else 0
                dist.append(dist[-1] + length)
                secs.append(secs[-1] + t)
                parts.append((length, mph, posted, tags.get("name") or tags.get("ref") or ""))
            self.pieces.append((nodes, dist, secs, parts))
            for i, n in enumerate(nodes):
                self.where.setdefault(n, []).append((k, i))

    def _edge(self, a, b):
        try:
            return self.p.edge(a, b)
        except KeyError:
            pa, pb = self.p.pos[a], self.p.pos[b]
            return {}, meters(pa, pb)

    def find(self, node, after):
        """The first (piece, index) of node at or after `after` (piece, index), or None."""
        for spot in self.where.get(node, ()):
            if spot >= after:
                return spot
        return None

    def stretch(self, a, b):
        """Time and roads from position a to position b (both (piece, index)) on the same piece, or None."""
        if a is None or b is None or a[0] != b[0] or b[1] < a[1]:
            return None
        nodes, dist, secs, parts = self.pieces[a[0]]
        return {"meters": dist[b[1]] - dist[a[1]], "seconds": secs[b[1]] - secs[a[1]] + TURN_S,
                "parts": parts[a[1]:b[1]]}


def summary(st):
    """For a stretch: average mph, the share of its distance with a posted limit, and its posted limits
    by road (name, mph, miles), longest first."""
    if not st or st["meters"] <= 0:
        return None
    posted, by_road = 0.0, {}
    for length, mph, is_posted, name in st["parts"]:
        if is_posted:
            posted += length
            key = (name, mph)
            by_road[key] = by_road.get(key, 0.0) + length
    limits = sorted(((name, mph, m / MILE) for (name, mph), m in by_road.items()), key=lambda x: -x[2])
    return {"mph": round(st["meters"] / MILE / (st["seconds"] / 3600)) if st["seconds"] else None,
            "seconds": st["seconds"], "posted_share": posted / st["meters"], "limits": limits}
