"""Compact road map built from an OpenStreetMap extract (.osm.pbf).

    python roadmap.py extract.osm.pbf data/foothills.map --bbox W,S,E,N

Holds named-place positions as well, so stops can be looked up by name."""
import argparse
import math
import pickle
from pathlib import Path

ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
         "residential", "living_street", "road", "motorway_link", "trunk_link",
         "primary_link", "secondary_link", "tertiary_link"}
PLACE_KEYS = ("amenity", "shop", "tourism", "leisure", "historic", "craft")


def meters(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((b[1] - a[1]) * k, b[0] - a[0]) * 111195


class RoadMap:
    """pos: node -> (lat, lon); adj: node -> {neighbour: (tags, metres)}."""

    def __init__(self):
        self.pos, self.adj, self.tags, self.places = {}, {}, {}, []

    def add_way(self, nodes, tags, oneway):
        for a, b in zip(nodes, nodes[1:]):
            if a == b:
                continue
            length = meters(self.pos[a], self.pos[b])
            if oneway != -1:
                self.adj.setdefault(a, {})[b] = (tags, length)
            if oneway != 1:
                self.adj.setdefault(b, {})[a] = (tags, length)

    def save(self, path):
        with open(path, "wb") as f:
            pickle.dump(self.__dict__, f, protocol=5)

    @classmethod
    def load(cls, path):
        # Only open map files this program built; pickle is not safe for others.
        m = cls()
        with open(path, "rb") as f:
            m.__dict__.update(pickle.load(f))
        return m


def build(pbf, bbox):
    import osmium
    west, south, east, north = bbox
    inside = lambda la, lo: south <= la <= north and west <= lo <= east
    m = RoadMap()
    ways = []
    kinds = {}
    fp = (osmium.FileProcessor(str(pbf), osmium.osm.NODE | osmium.osm.WAY)
          .with_locations().with_filter(osmium.filter.KeyFilter("highway", *PLACE_KEYS)))
    for o in fp:
        t = o.tags
        if o.is_node():
            la, lo = o.location.lat, o.location.lon
            if not inside(la, lo):
                continue
            if t.get("highway") in ("stop", "traffic_signals"):
                m.tags[o.id] = t["highway"]
            elif "name" in t:
                m.places.append((t["name"], la, lo))
            continue
        pts = [(n.ref, n.location.lat, n.location.lon) for n in o.nodes if n.location.valid()]
        if not pts or not any(inside(la, lo) for _, la, lo in pts):
            continue
        kind = t.get("highway")
        if kind in ROADS and t.get("access") not in ("private", "no"):
            for n, la, lo in pts:
                m.pos[n] = (la, lo)
            tags = {k: t[k] for k in ("name", "ref", "alt_name", "old_name") if k in t}
            tags["highway"] = kind
            key = tuple(sorted(tags.items()))
            tags = kinds.setdefault(key, tags)
            one = t.get("oneway")
            oneway = (1 if one in ("yes", "1", "true") else -1 if one in ("-1", "reverse") else
                      1 if one is None and (kind == "motorway" or t.get("junction") in
                                            ("roundabout", "circular")) else 0)
            m.add_way([p[0] for p in pts], tags, oneway)
        elif kind is None and "name" in t:
            m.places.append((t["name"], sum(p[1] for p in pts) / len(pts),
                             sum(p[2] for p in pts) / len(pts)))
    m.tags = {n: v for n, v in m.tags.items() if n in m.pos}
    return m


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pbf")
    p.add_argument("out")
    p.add_argument("--bbox", required=True)
    a = p.parse_args()
    built = build(a.pbf, [float(v) for v in a.bbox.split(",")])
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    built.save(a.out)
    print(f"{len(built.pos)} road points, {len(built.tags)} stops/signals, {len(built.places)} places")
