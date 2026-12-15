"""Geographic regions for routes: a tree of up to four levels, kept in the database so site admins can
add, rename and remove them (admin.py, /admin/regions):

  1 continent   North America
  2 country     United States, Canada, Mexico
  3 region      Pacific Northwest, California, British Columbia...
  4 subregion   Washington, Northern California, Vancouver Island... (optional)

A route has any number of regions (route_regions), as specific as its editors like; a route that runs
through two states has both. Choosing a region implies the ones above it, so only the most specific are
kept. Searching for a region finds routes in it or anywhere inside it.

The first start fills the table from data/regions.json (North America); after that the database is the
only list. A region may have a map box (south, west, north, east), used only to suggest regions from a
route's positions (suggest): each position goes to the smallest box it's in.
"""
import json
import os

from flask import g

import db

LEVELS = ("Continent", "Country", "Region", "Subregion")
MAX_DEPTH = len(LEVELS)
SEED = os.path.join(os.path.dirname(__file__), "data", "regions.json")

SCHEMA = """
CREATE TABLE IF NOT EXISTS regions (
    id INTEGER PRIMARY KEY,
    parent_id INTEGER REFERENCES regions(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    sort INTEGER NOT NULL DEFAULT 0,
    box TEXT NOT NULL DEFAULT '',             -- 'south,west,north,east' in degrees, for suggestions; '' none
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_regions_parent ON regions(parent_id);
CREATE TABLE IF NOT EXISTS route_regions (
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    PRIMARY KEY (route_id, region_id)
);
CREATE INDEX IF NOT EXISTS ix_route_regions_region ON route_regions(region_id);
CREATE TABLE IF NOT EXISTS club_regions (
    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    PRIMARY KEY (club_id, region_id)
);
"""


def migrate(con):
    new = con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'regions'").fetchone() is None
    con.executescript(SCHEMA)
    if new:                  # only when the table is first made: after that, admins own the list
        seed(con)
    _match_club_text(con)


def _match_club_text(con):
    """Clubs used to type their region. A typed name that is exactly a region's name becomes that region
    (and the text is cleared); anything else stays as text, shown until the club picks regions."""
    rows = con.execute("SELECT id, region FROM clubs WHERE TRIM(COALESCE(region, '')) != '' AND id NOT IN "
                       "(SELECT club_id FROM club_regions)").fetchall()
    for cid, text in rows:
        hit = con.execute("SELECT id FROM regions WHERE name = ? COLLATE NOCASE ORDER BY parent_id IS NULL, id "
                          "LIMIT 1", (text.strip(),)).fetchone()
        if hit:
            con.execute("INSERT OR IGNORE INTO club_regions (club_id, region_id) VALUES (?, ?)", (cid, hit[0]))
            con.execute("UPDATE clubs SET region = '' WHERE id = ?", (cid,))


def seed(con, path=SEED):
    stamp = db.now()

    def add(items, parent):
        for i, item in enumerate(items):
            box = ",".join(f"{x:g}" for x in item["box"]) if item.get("box") else ""
            cur = con.execute("INSERT INTO regions (parent_id, name, sort, box, created_at) VALUES (?, ?, ?, ?, ?)",
                              (parent, item["name"], (i + 1) * 10, box, stamp))
            add(item.get("children", []), cur.lastrowid)
    with open(path, encoding="utf-8") as f:
        add(json.load(f), None)


# ---------------------------------------------------------------- the tree

def parse_box(text):
    """'south,west,north,east' -> (s, w, n, e), or None. Raises ValueError for one that can't be right."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        s, w, n, e = (float(x) for x in text.replace(";", ",").split(","))
    except ValueError:
        raise ValueError("A map box is four numbers: south, west, north, east (like 37.0,-124.5,42.0,-119.0).") from None
    if not (-90 <= s < n <= 90 and -180 <= w <= 180 and -180 <= e <= 180 and w < e):
        raise ValueError("A map box is south, west, north, east: south below north and west left of east.")
    return s, w, n, e


def _load():
    if "regions" not in g:
        rows = db.all("SELECT * FROM regions ORDER BY sort, name COLLATE NOCASE")
        nodes = {r["id"]: {"id": r["id"], "parent": r["parent_id"], "name": r["name"], "sort": r["sort"],
                           "box": r["box"], "children": []} for r in rows}
        top = []
        for r in rows:
            n = nodes[r["id"]]
            (nodes[r["parent_id"]]["children"] if r["parent_id"] in nodes else top).append(n)

        def walk(items, depth, path):
            for n in items:
                n["level"], n["path"] = depth, path + [n["name"]]
                walk(n["children"], depth + 1, n["path"])
        walk(top, 1, [])
        g.regions = (top, nodes)
    return g.regions


def invalidate():
    g.pop("regions", None)


def tree():
    return _load()[0]


def nodes():
    return _load()[1]


def flat():
    """Every region in tree order: [{id, parent, name, level, path, box, children}]."""
    out = []

    def walk(items):
        for n in items:
            out.append(n)
            walk(n["children"])
    walk(tree())
    return out


def picker_data(counts=None):
    """The tree for the region picker (region-picker.js): [{id, name, kids: [...]}], with n (routes in
    it or inside it) when `counts` is given, so the picker can grey out the empty ones."""
    def conv(items):
        return [dict({"id": n["id"], "name": n["name"], "kids": conv(n["children"])},
                     **({"n": counts.get(n["id"], 0)} if counts is not None else {})) for n in items]
    return conv(tree())


def ancestors(rid):
    out, ns = [], nodes()
    n = ns.get(rid)
    while n and n["parent"] in ns:
        n = ns[n["parent"]]
        out.append(n["id"])
    return out


def within(ids):
    """The regions `ids` and every region inside them."""
    ns, out, stack = nodes(), set(), [i for i in ids if i in nodes()]
    while stack:
        i = stack.pop()
        if i in out:
            continue
        out.add(i)
        stack += [c["id"] for c in ns[i]["children"]]
    return out


def clean(ids):
    """Known region ids, without any that's above another chosen one (it's implied)."""
    ns = nodes()
    ids = {int(i) for i in ids if str(i).isdigit() and int(i) in ns}
    implied = {a for i in ids for a in ancestors(i)}
    return [n["id"] for n in flat() if n["id"] in ids and n["id"] not in implied]


def ids_from(values):
    return clean(v for v in values if str(v).strip().isdigit())


# ---------------------------------------------------------------- routes

def of_route(rid):
    """A route's regions, in tree order: [{id, name, path}]."""
    have = {r["region_id"] for r in db.all("SELECT region_id FROM route_regions WHERE route_id = ?", rid)}
    return [{"id": n["id"], "name": n["name"], "path": n["path"]} for n in flat() if n["id"] in have]


def of_routes(rids):
    """{route id: [region names]} for a list of routes, in tree order."""
    rids = list(rids)
    if not rids:
        return {}
    order = {n["id"]: i for i, n in enumerate(flat())}
    ns = nodes()
    rows = db.all(f"SELECT route_id, region_id FROM route_regions WHERE route_id IN ({','.join('?' * len(rids))})", *rids)
    out = {}
    for r in sorted(rows, key=lambda r: order.get(r["region_id"], 0)):
        if r["region_id"] in ns:
            out.setdefault(r["route_id"], []).append(ns[r["region_id"]]["name"])
    return out


def text(names, most=3):
    """'Northern California, Central California' or 'A, B, C +2'."""
    if not names:
        return ""
    return ", ".join(names[:most]) + (f" +{len(names) - most}" if len(names) > most else "")


def set_route(rid, ids):
    ids = clean(ids)
    db.run("DELETE FROM route_regions WHERE route_id = ?", rid)
    for i in ids:
        db.run("INSERT OR IGNORE INTO route_regions (route_id, region_id) VALUES (?, ?)", rid, i)
    return ids


def copy_route(src, dst):
    db.run("INSERT OR IGNORE INTO route_regions (route_id, region_id) SELECT ?, region_id FROM route_regions "
           "WHERE route_id = ?", dst, src)


# ---------------------------------------------------------------- clubs

def of_club(cid):
    """A club's regions, in tree order: [{id, name, path}]."""
    have = {r["region_id"] for r in db.all("SELECT region_id FROM club_regions WHERE club_id = ?", cid)}
    return [{"id": n["id"], "name": n["name"], "path": n["path"]} for n in flat() if n["id"] in have]


def club_text(club):
    """What to show for a club's region: its regions' names, or the text it typed before regions."""
    if not club:
        return ""
    names = [r["name"] for r in of_club(club["id"])]
    return text(names) if names else (club["region"] or "").strip()


def set_club(cid, ids):
    ids = clean(ids)
    db.run("DELETE FROM club_regions WHERE club_id = ?", cid)
    for i in ids:
        db.run("INSERT OR IGNORE INTO club_regions (club_id, region_id) VALUES (?, ?)", cid, i)
    db.run("UPDATE clubs SET region = '' WHERE id = ?", cid)
    return ids


def search_sql(ids):
    """A WHERE condition (on routes r) for routes in any of the regions `ids` or inside them."""
    inside = sorted(within(ids)) or [0]
    return (f"EXISTS (SELECT 1 FROM route_regions rr WHERE rr.route_id = r.id AND rr.region_id IN "
            f"({','.join('?' * len(inside))}))", inside)


def route_counts(where="", args=()):
    """{region id: routes in it or inside it}; `where` (on routes r) limits which routes count, such as
    the ones a person can find."""
    direct = {}
    sql = "SELECT rr.region_id, rr.route_id FROM route_regions rr"
    if where:
        sql += f" JOIN routes r ON r.id = rr.route_id WHERE {where}"
    for r in db.all(sql, *args):
        direct.setdefault(r["region_id"], set()).add(r["route_id"])
    out = {}

    def walk(n):
        s = set(direct.get(n["id"], set()))
        for c in n["children"]:
            s |= walk(c)
        out[n["id"]] = len(s)
        return s
    for n in tree():
        walk(n)
    return out


# ---------------------------------------------------------------- suggestions

def suggest(points, have=(), min_share=0.08):
    """Regions for a route from its positions: each position goes to the smallest map box it's in, and
    a region with at least `min_share` of them (or a start or finish) is suggested, unless the route
    already has it or something inside it. [{id, name, path, share}], the most positions first."""
    boxed = []
    for n in flat():
        try:
            b = parse_box(n["box"])
        except ValueError:
            b = None
        if b:
            boxed.append((abs((b[2] - b[0]) * (b[3] - b[1])), b, n))
    boxed.sort(key=lambda x: x[0])
    if not boxed or not points:
        return []
    hits = {}
    ends = set()
    for i, (lat, lon) in enumerate(points):
        for _, (s, w, nn, e), n in boxed:
            if s <= lat <= nn and w <= lon <= e:
                hits[n["id"]] = hits.get(n["id"], 0) + 1
                if i in (0, len(points) - 1):
                    ends.add(n["id"])
                break
    have = set(have)
    covered = have | {a for i in have for a in ancestors(i)}
    ns, total = nodes(), len(points)
    out = []
    for rid, k in sorted(hits.items(), key=lambda x: -x[1]):
        if (k / total < min_share and rid not in ends) or rid in covered or within([rid]) & have:
            continue
        out.append({"id": rid, "name": ns[rid]["name"], "path": ns[rid]["path"], "share": round(k / total, 2)})
    return out
