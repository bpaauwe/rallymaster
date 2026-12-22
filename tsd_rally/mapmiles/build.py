"""Building the road map file (store.py), on a computer, to upload to the server.

    flask --app app road-map build north-california-latest.osm.pbf instance/maps/norcal.sqlite \\
        --bbox=-122.01,37.98,-119.59,39.97 [--places places.json]
    flask --app app road-map convert foothills.map instance/maps/norcal.sqlite

`build` reads an OpenStreetMap extract (from download.geofabrik.de), keeping each road's names, type and
posted speed limit (maxspeed, for driving times: speeds.py), and needs the osmium package
(pip install osmium), which the server doesn't. `convert` turns a map built by the prototype's roadmap.py
into a map file, so it needn't be rebuilt; it has no speed limits (the prototype didn't keep them), so
times use the usual speed for each road type. A places file adds named places the map lacks:
{"Gold Harvest Market": [38.66218, -120.93639]}.
"""
from __future__ import annotations

import json
import pickle
import time
from pathlib import Path

import click

from .store import MemoryMap, write

ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
         "residential", "living_street", "road", "motorway_link", "trunk_link",
         "primary_link", "secondary_link", "tertiary_link"}
PLACE_KEYS = ("amenity", "shop", "tourism", "leisure", "historic", "craft")


def from_pbf(pbf, bbox) -> MemoryMap:
    """The roads, stop signs, signals and named places in bbox (west, south, east, north). As the
    prototype's roadmap.build."""
    import osmium
    west, south, east, north = bbox
    inside = lambda la, lo: south <= la <= north and west <= lo <= east
    m = MemoryMap()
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
            tags = {k: t[k] for k in ("name", "ref", "alt_name", "old_name", "maxspeed") if k in t}
            tags["highway"] = kind
            tags = kinds.setdefault(tuple(sorted(tags.items())), tags)
            one = t.get("oneway")
            oneway = (1 if one in ("yes", "1", "true") else -1 if one in ("-1", "reverse") else
                      1 if one is None and (kind == "motorway" or t.get("junction") in
                                            ("roundabout", "circular")) else 0)
            m.add_way([p[0] for p in pts], tags, oneway)
        elif kind is None and "name" in t:
            m.places.append((t["name"], sum(p[1] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts)))
    m.tags = {n: v for n, v in m.tags.items() if n in m.pos}
    return m


def from_prototype(path) -> MemoryMap:
    """A map built by the prototype's roadmap.py (a pickle). Only for files you built yourself: a pickle
    from anyone else can run code when it's opened."""
    m = MemoryMap()
    with open(path, "rb") as f:
        data = pickle.load(f)          # noqa: S301 -- the owner's own file, see the docstring
    m.pos, m.adj, m.tags, m.places = data["pos"], data["adj"], data["tags"], list(data["places"])
    return m


def add_places(m: MemoryMap, places_file):
    if places_file:
        m.places += [(name, la, lo) for name, (la, lo) in json.loads(Path(places_file).read_text()).items()]


@click.group("road-map")
def road_map():
    """Build the road map that Mileages from the map follows (docs/design/map-mileages.md)."""


@road_map.command("build")
@click.argument("pbf")
@click.argument("out")
@click.option("--bbox", required=True, help="west,south,east,north")
@click.option("--places", help="a JSON file of named places the map lacks")
def build_cmd(pbf, out, bbox, places):
    """Build a map file from an OpenStreetMap extract (needs osmium)."""
    t = time.time()
    m = from_pbf(pbf, [float(v) for v in bbox.split(",")])
    add_places(m, places)
    _save(m, out, {"source": Path(pbf).name, "built": time.strftime("%Y-%m-%d")}, t)


@road_map.command("convert")
@click.argument("prototype_map")
@click.argument("out")
@click.option("--places", help="a JSON file of named places the map lacks")
def convert_cmd(prototype_map, out, places):
    """Turn a map built by the prototype's roadmap.py into a map file."""
    t = time.time()
    m = from_prototype(prototype_map)
    add_places(m, places)
    _save(m, out, {"source": Path(prototype_map).name, "built": time.strftime("%Y-%m-%d")}, t)


def _save(m, out, meta, t):
    from .speeds import DEFAULT_MPH, LOCAL_MIN_MILES, LOCAL_MIN_SHARE, posted_report, usable
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    write(m, out, meta)
    click.echo(f"{len(m.pos)} road points, {len(m.tags)} stops and signals, {len(m.places)} places: {out} "
               f"({Path(out).stat().st_size / 1e6:.0f} MB, {time.time() - t:.0f} s)")
    report = posted_report(m.adj)
    if not report:
        click.echo("No posted limits in this map: roads use the usual speed for their type.")
        return
    click.echo("Roads without a posted limit use:")
    for kind, mph, share, miles in report:
        usual = DEFAULT_MPH.get(kind, 30)
        if mph and usable(kind, share, miles):
            what = f"{mph} mph, the typical posted limit (usual {usual})"
        else:
            why = ("a ramp" if kind.endswith("_link") else
                   f"under {LOCAL_MIN_SHARE:.0%} posted" if share < LOCAL_MIN_SHARE else f"under {LOCAL_MIN_MILES:.0f} mi posted")
            what = f"{usual} mph, the usual speed ({why}; typical posted {mph})"
        click.echo(f"  {kind:15} {share:4.0%} posted  {what}")
