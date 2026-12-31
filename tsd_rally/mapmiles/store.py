"""The road map the planner follows (docs/design/map-mileages.md).

The prototype kept the whole map in memory: 1.15 GB for Northern California, too much for the host. Here
the map is an SQLite file (built once on a computer, uploaded to the server: build.py), and a run reads
the grid cells it drives through, a few MB for a course. The small parts (road names, the roads' tags,
named places) are read once per process and shared.

Both kinds of map give the planner the same things:
  pos[node] -> (lat, lon); adj[node] -> {next node: (tags, metres)}; tags.get(node) -> 'stop' |
  'traffic_signals' | None; places: [(name, lat, lon)]; name_nodes(): {name: nodes on that road} (lazy);
  near(lat, lon, dlat, dlon) -> [(node, (lat, lon))]; name_nodes_near(names, lat, lon, dlat, dlon).
"""
from __future__ import annotations

import collections
import json
import math
import os
import sqlite3
import threading

CELL = 0.02                 # degrees: about 2.2 km north-south
FORMAT = 1                  # meta 'format': raised when the file layout changes


def meters(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((b[1] - a[1]) * k, b[0] - a[0]) * 111195


def cell_of(lat, lon):
    return int(math.floor(lat / CELL)) * 100000 + int(math.floor(lon / CELL)) + 50000


def cells_around(lat, lon, dlat, dlon):
    out = []
    for i in range(int(math.floor((lat - dlat) / CELL)), int(math.floor((lat + dlat) / CELL)) + 1):
        for j in range(int(math.floor((lon - dlon) / CELL)), int(math.floor((lon + dlon) / CELL)) + 1):
            out.append(i * 100000 + j + 50000)
    return out


def road_names(tags) -> frozenset:
    """A road's names as the planner matches them: normalised names and alternatives, and route numbers
    as '#49'. Also stored in the map file, so it must not change without rebuilding (FORMAT)."""
    import re
    from .words import normalize
    names = {normalize(n.replace("-", " ")) for k in ("name", "alt_name", "old_name") if k in tags
             for n in tags[k].split(";")}
    names |= {"#" + num for ref in tags.get("ref", "").split(";") for num in re.findall(r"\d+", ref)[:1]}
    m = [re.fullmatch(r"(?:state |us |california )?(?:highway|route) (\d+)", n) for n in names]
    names |= {"#" + x[1] for x in m if x}
    return frozenset(names)


class MemoryMap:
    """A road map held in memory: for tests, and for building the file (the prototype's RoadMap)."""

    def __init__(self):
        self.pos, self.adj, self.tags, self.places = {}, {}, {}, []
        self._names = None

    def add_way(self, nodes, tags, oneway=0):
        for a, b in zip(nodes, nodes[1:]):
            if a == b:
                continue
            length = meters(self.pos[a], self.pos[b])
            if oneway != -1:
                self.adj.setdefault(a, {})[b] = (tags, length)
            if oneway != 1:
                self.adj.setdefault(b, {})[a] = (tags, length)

    def name_nodes(self):
        if self._names is None:
            self._names = {}
            for node, nbrs in self.adj.items():
                for tags, _ in nbrs.values():
                    for name in road_names(tags):
                        self._names.setdefault(name, set()).add(node)
        return self._names

    def near(self, lat, lon, dlat, dlon):
        return [(n, p) for n, p in self.pos.items() if abs(p[0] - lat) < dlat and abs(p[1] - lon) < dlon]

    def name_nodes_near(self, names, lat, lon, dlat, dlon):
        nodes = self.name_nodes()
        return {n for name in names for n in nodes.get(name, ())
                if abs(self.pos[n][0] - lat) < dlat and abs(self.pos[n][1] - lon) < dlon}

    def covers(self, lat, lon):
        return bool(self.near(lat, lon, 0.01, 0.01))

    def default_speeds(self):
        from .speeds import local_defaults
        return local_defaults(self.adj)


# ---------------------------------------------------------------- the file

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE tagsets (id INTEGER PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE nodes (id INTEGER PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL, cell INTEGER NOT NULL, mark TEXT);
CREATE TABLE edges (cell INTEGER NOT NULL, a INTEGER NOT NULL, b INTEGER NOT NULL, tagset INTEGER NOT NULL,
                    meters REAL NOT NULL);
CREATE TABLE names (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE name_nodes (name INTEGER NOT NULL, node INTEGER NOT NULL, cell INTEGER NOT NULL);
CREATE TABLE places (name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL);
"""
INDEXES = """
CREATE INDEX ix_nodes_cell ON nodes(cell);
CREATE INDEX ix_edges_cell ON edges(cell);
CREATE INDEX ix_name_nodes ON name_nodes(name, cell);
"""


def write(m: MemoryMap, path, meta=None):
    """Save a map built in memory as a map file (replacing any file there)."""
    tmp = f"{path}.part"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;" + SCHEMA)
    tag_ids, name_ids = {}, {}
    for nbrs in m.adj.values():
        for tags, _ in nbrs.values():
            if id(tags) not in tag_ids:
                tag_ids[id(tags)] = len(tag_ids) + 1
                con.execute("INSERT INTO tagsets VALUES (?, ?)", (tag_ids[id(tags)], json.dumps(tags, sort_keys=True)))
                for name in road_names(tags):
                    if name not in name_ids:
                        name_ids[name] = len(name_ids) + 1
                        con.execute("INSERT INTO names VALUES (?, ?)", (name_ids[name], name))
    con.executemany("INSERT INTO nodes VALUES (?, ?, ?, ?, ?)",
                    ((n, la, lo, cell_of(la, lo), m.tags.get(n)) for n, (la, lo) in m.pos.items()))
    con.executemany("INSERT INTO edges VALUES (?, ?, ?, ?, ?)",
                    ((cell_of(*m.pos[a]), a, b, tag_ids[id(tags)], length)
                     for a, nbrs in m.adj.items() for b, (tags, length) in nbrs.items()))
    names_of = {}
    rows = set()
    for a, nbrs in m.adj.items():
        for tags, _ in nbrs.values():
            got = names_of.get(id(tags))
            if got is None:
                got = names_of[id(tags)] = [name_ids[n] for n in road_names(tags)]
            for nid in got:
                rows.add((nid, a))
    con.executemany("INSERT INTO name_nodes VALUES (?, ?, ?)", ((nid, a, cell_of(*m.pos[a])) for nid, a in rows))
    con.executemany("INSERT INTO places VALUES (?, ?, ?)", m.places)
    lats = [p[0] for p in m.pos.values()] or [0]
    lons = [p[1] for p in m.pos.values()] or [0]
    from .speeds import posted_report, usable
    report = posted_report(m.adj)
    info = {"format": FORMAT, "bbox": f"{min(lons)},{min(lats)},{max(lons)},{max(lats)}",
            "default_mph": json.dumps({k: mph for k, mph, share, miles in report if mph and usable(k, share, miles)},
                                      sort_keys=True),
            "posted": json.dumps({k: [mph, round(share, 3), round(miles, 1)] for k, mph, share, miles in report},
                                 sort_keys=True), **(meta or {})}
    con.executemany("INSERT INTO meta VALUES (?, ?)", ((k, str(v)) for k, v in info.items()))
    con.executescript(INDEXES)
    con.commit()
    con.execute("VACUUM")
    con.close()
    os.replace(tmp, path)


class _Shared:
    """What every run on one map file shares, read once per process: the roads' tags, names, places."""

    def __init__(self, path):
        self.path = path
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            meta = dict(con.execute("SELECT key, value FROM meta"))
            if meta.get("format") != str(FORMAT):
                raise ValueError(f"{path} is a road map of another format ({meta.get('format')}); rebuild it")
            self.meta = meta
            self.tagsets = {i: json.loads(j) for i, j in con.execute("SELECT id, json FROM tagsets")}
            self.name_ids = dict(con.execute("SELECT name, id FROM names"))
            self.places = [tuple(r) for r in con.execute("SELECT name, lat, lon FROM places")]
        finally:
            con.close()
        w, s, e, n = (float(v) for v in meta["bbox"].split(","))
        self.bbox = (w, s, e, n)
        self.names = None               # planner.Names, made on first use (it's shared too)
        self.lock = threading.RLock()       # name_nodes() is asked for while the matcher is made


# The most road points a run keeps at once (about 0.8 KB each: 160,000 is about 130 MB). Past it, the cells
# read longest ago are dropped as new ones are read, and read again if they're needed again, so a run's
# memory stays the same however long or dense the course (Dec 29: 512 MB hosts). Lower means less memory
# but more reading again (CPU and disk: Dec 30, at 100,000 Presidential Run read 1,793 cells for 680; at
# 160,000, 796). RALLY_MAP_MAX_NODES.
MAX_NODES = int(os.environ.get("RALLY_MAP_MAX_NODES") or 160000)

_SHARED: dict = {}


def shared(path):
    key = (os.path.abspath(path), os.path.getmtime(path))
    got = _SHARED.get(key)
    if got is None:
        _SHARED.clear()                 # one map file per process: a replaced file drops the old one
        got = _SHARED[key] = _Shared(path)
    return got


class _Lazy:
    def __init__(self, owner, table):
        self.o, self.t = owner, table

    def _ensure(self, node):
        if node not in self.o._seen_nodes:
            self.o._load_node(node)

    def get(self, node, default=None):
        self._ensure(node)
        return self.t.get(node, default)

    def __getitem__(self, node):
        self._ensure(node)
        return self.t[node]

    def __contains__(self, node):
        self._ensure(node)
        return node in self.t


class _NameNodes:
    """{name: nodes of roads with that name}, read from the file as asked."""

    def __init__(self, shared_):
        self.s = shared_
        self.cache = {}

    def keys(self):
        return self.s.name_ids.keys()

    def __iter__(self):
        return iter(self.s.name_ids)

    def __contains__(self, name):
        return name in self.s.name_ids

    def get(self, name, default=None):
        nid = self.s.name_ids.get(name)
        if nid is None:
            return default
        got = self.cache.get(nid)
        if got is None:
            con = sqlite3.connect(f"file:{self.s.path}?mode=ro", uri=True)
            try:
                got = self.cache[nid] = {r[0] for r in con.execute("SELECT node FROM name_nodes WHERE name = ?", (nid,))}
            finally:
                con.close()
        return got


class StoredMap:
    """A map file, read a cell at a time. One per run: what it has read goes with it."""

    def __init__(self, path):
        self.s = shared(path)
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.places = self.s.places
        self._pos, self._adj, self._marks = {}, {}, {}
        self._cells, self._seen_nodes = set(), set()
        self._cell_nodes = collections.OrderedDict()   # cell: its nodes, oldest read first (to drop them)
        self.pos, self.adj, self.tags = _Lazy(self, self._pos), _Lazy(self, self._adj), _Lazy(self, self._marks)
        self.cells_read = 0

    def close(self):
        self.con.close()

    def _drop(self, item):
        """Forget a cell read a while ago (MAX_CELLS): its nodes are read again if they're asked for."""
        cell, nodes = item
        self._cells.discard(cell)
        for n in nodes:
            self._pos.pop(n, None)
            self._adj.pop(n, None)
            self._marks.pop(n, None)
            self._seen_nodes.discard(n)

    def _load_node(self, node):
        self._seen_nodes.add(node)
        row = self.con.execute("SELECT cell FROM nodes WHERE id = ?", (node,)).fetchone()
        if row:
            self._load_cell(row[0])

    def _load_cell(self, cell):
        if cell in self._cells:
            return
        while self._cell_nodes and len(self._pos) > MAX_NODES:
            self._drop(self._cell_nodes.popitem(last=False))
        self._cells.add(cell)
        self.cells_read += 1
        nodes = []
        for n, la, lo, mark in self.con.execute("SELECT id, lat, lon, mark FROM nodes WHERE cell = ?", (cell,)):
            self._pos[n] = (la, lo)
            self._seen_nodes.add(n)
            nodes.append(n)
            if mark:
                self._marks[n] = mark
        self._cell_nodes[cell] = nodes
        tagsets = self.s.tagsets
        for a, b, t, length in self.con.execute("SELECT a, b, tagset, meters FROM edges WHERE cell = ?", (cell,)):
            self._adj.setdefault(a, {})[b] = (tagsets[t], length)

    def name_nodes(self):
        with self.s.lock:
            if not hasattr(self.s, "name_nodes"):
                self.s.name_nodes = _NameNodes(self.s)
        return self.s.name_nodes

    def near(self, lat, lon, dlat, dlon):
        for c in cells_around(lat, lon, dlat, dlon):
            self._load_cell(c)
        return [(n, p) for n, p in self._pos.items() if abs(p[0] - lat) < dlat and abs(p[1] - lon) < dlon]

    def name_nodes_near(self, names, lat, lon, dlat, dlon):
        ids = [self.s.name_ids[n] for n in names if n in self.s.name_ids]
        cells = cells_around(lat, lon, dlat, dlon)
        if not ids:
            return set()
        rows = self.con.execute(
            f"SELECT node FROM name_nodes WHERE name IN ({','.join('?' * len(ids))}) "
            f"AND cell IN ({','.join('?' * len(cells))})", (*ids, *cells))
        out = set()
        for (n,) in rows:
            p = self.pos.get(n)
            if p and abs(p[0] - lat) < dlat and abs(p[1] - lon) < dlon:
                out.add(n)
        return out

    def default_speeds(self):
        """{road type: typical posted mph} worked out when the file was built (speeds.local_defaults)."""
        try:
            return {k: int(v) for k, v in json.loads(self.s.meta.get("default_mph") or "{}").items()}
        except (ValueError, TypeError):
            return {}

    def covers(self, lat, lon):
        w, s, e, n = self.s.bbox
        return s <= lat <= n and w <= lon <= e and bool(self.near(lat, lon, 0.01, 0.01))
