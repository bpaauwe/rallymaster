"""A route version's stops, kept in the route_stops table (since Dec 2026; before, in the route text).

Each row is one stop of one route version: its definition (kind, order, where, options, title and
details, as stops.py reads and writes them) and where it is (the captured position, an adjusted
pin, its photo; see positions.py). Rows are copied forward to every new version, so an event,
pinned to one version, keeps the stops it was set up with.

[STOPS] text is now an import and export format:
  - take_in()        a [STOPS] section typed or pasted into the route editor (or in a route file)
                     is merged into the version by key: listed stops are added or updated, others
                     kept. Lines that can't be read stay in the route text to be fixed.
  - with_section()   route files for the route's editors get a [STOPS] section written from the rows.
  - migrate()        converts routes saved before the table existed, once, at start-up.
"""
import json

import db
import kinds
import stops as fmt

DEF_COLS = ("kind", "seq", "place", "options_json", "title", "details")
POS_COLS = ("lat", "lon", "accuracy_m", "samples", "spread_m", "adj_lat", "adj_lon", "photo", "ref_photo", "note")
COLS = DEF_COLS + POS_COLS


def stop_kinds(kind):
    try:
        return kinds.get(kind).stop_kinds
    except (KeyError, AttributeError):
        return ()


def rows(vid):
    """A version's stop rows, in order."""
    return db.all("SELECT * FROM route_stops WHERE route_version_id = ? ORDER BY seq, stop_key", vid)


def by_key(vid):
    return {r["stop_key"]: r for r in rows(vid)}


def route_lines(text, kind):
    """The route's lines (tsd.Row objects), to place @LABEL stops on."""
    if not stop_kinds(kind):
        return []
    import drive
    import routeinfo
    sections, _, _ = drive.parse_route(routeinfo.body(fmt.strip(text or "")), kind)
    return [r for s in sections for r in s.rows]


def stops_of(vid, kind=None, text=None):
    """The version's stops (stops.Stop), in order, placed on its route lines."""
    if kind is None or text is None:
        v = db.one("SELECT v.text, r.kind FROM route_versions v JOIN routes r ON r.id = v.route_id WHERE v.id = ?", vid)
        if v is None:
            return []
        kind, text = v["kind"], v["text"]
    out = [fmt.stop_from(r, n) for n, r in enumerate(rows(vid), 1)]
    fmt.resolve(out, route_lines(text, kind))
    return out


def definition(stop, seq):
    """The route_stops definition columns for a stops.Stop."""
    return {"kind": stop.kind, "seq": seq, "place": stop.where or "", "options_json": json.dumps(fmt.options_of(stop)),
            "title": stop.text or "", "details": stop.details or ""}


def merge(vid, new_stops):
    """Add or update these stops in a version, by key; their positions and photos are kept.
    Returns (added keys, updated keys)."""
    have = by_key(vid)
    nxt = max((r["seq"] for r in have.values()), default=0) + 1
    added, updated = [], []
    for s in new_stops:
        key = s.key.upper()
        if key in have:
            d = definition(s, have[key]["seq"])
            d.pop("seq")
            db.update("route_stops", "route_version_id = ? AND stop_key = ?", [vid, key], **d)
            updated.append(key)
        else:
            db.insert("route_stops", route_version_id=vid, stop_key=key, **definition(s, nxt))
            nxt += 1
            added.append(key)
    return added, updated


def take_in(vid, kind, text):
    """Split a [STOPS] section out of route text being saved as version `vid` and merge its stops
    in. Returns (text to store, added keys, updated keys, errors)."""
    kept, found, errors = fmt.take_section(text, stop_kinds(kind))
    added, updated = merge(vid, found) if found else ([], [])
    return kept, added, updated, errors


def copy_forward(from_vid, to_vid, kind_map=None):
    """Give a new version the stops of the version it was made from. kind_map ({old kind: new
    kind or None}) re-kinds stops for another route type, dropping those mapped to None."""
    if from_vid is None or from_vid == to_vid:
        return
    cols = ", ".join(COLS)
    for r in rows(from_vid):
        kind = r["kind"] if kind_map is None else kind_map.get(r["kind"])
        if kind is None:
            continue
        values = [kind if c == "kind" else r[c] for c in COLS]
        db.run(f"INSERT OR REPLACE INTO route_stops (route_version_id, stop_key, {cols}) "
               f"VALUES (?, ?, {', '.join('?' * len(COLS))})", to_vid, r["stop_key"], *values)


def section_text(vid):
    """The version's stops as a [STOPS] section ('' if it has none)."""
    return fmt.section([fmt.stop_from(r, n) for n, r in enumerate(rows(vid), 1)])


def with_section(text, vid):
    """Route text with the version's stops written in as a [STOPS] section: a route file for the
    route's editors. Text that isn't theirs to see must not come through here."""
    sec = section_text(vid)
    if not sec:
        return text
    return (text or "").rstrip("\n") + "\n\n" + sec


# ---------------------------------------------------------------- converting routes saved before the table

def migrate(con):
    """Move [STOPS] sections out of saved route versions into route_stops (with their captured
    positions from stop_positions), keeping the old text in text_before_stops; give position-only
    stop drafts their stop's definition. Does nothing once done. Lines that can't be read stay in
    the text, under [STOPS], as they would after a save."""
    cols = ", ".join(COLS)
    marks = ", ".join("?" * len(COLS))
    versions = con.execute("SELECT v.id, v.text, r.kind FROM route_versions v JOIN routes r ON r.id = v.route_id "
                           "WHERE v.text_before_stops IS NULL AND v.text LIKE '%[%'").fetchall()
    for v in versions:
        kinds_ok = stop_kinds(v["kind"])
        if not kinds_ok or not fmt.has_section(v["text"]):
            continue
        if con.execute("SELECT 1 FROM route_stops WHERE route_version_id = ?", (v["id"],)).fetchone():
            continue
        kept, found, _ = fmt.take_section(v["text"], kinds_ok)
        if not found:
            continue
        pos = {r["stop_key"]: r for r in con.execute("SELECT * FROM stop_positions WHERE route_version_id = ?",
                                                     (v["id"],))}
        for seq, s in enumerate(found, 1):
            row = definition(s, seq)
            p = pos.get(s.key.upper())
            for c in POS_COLS:
                row[c] = (p[c] if p is not None and c in p.keys() else None) if c != "note" else (p["note"] if p else "")
            con.execute(f"INSERT INTO route_stops (route_version_id, stop_key, {cols}) VALUES (?, ?, {marks})",
                        (v["id"], s.key.upper(), *[row[c] for c in COLS]))
        con.execute("UPDATE route_versions SET text = ?, text_before_stops = ? WHERE id = ?", (kept, v["text"], v["id"]))
    for d in con.execute("SELECT d.route_id, d.stop_key, r.current_version_id FROM stop_drafts d "
                         "JOIN routes r ON r.id = d.route_id WHERE d.kind IS NULL").fetchall():
        cur = con.execute("SELECT * FROM route_stops WHERE route_version_id = ? AND stop_key = ?",
                          (d["current_version_id"], d["stop_key"])).fetchone()
        if cur is not None:
            con.execute("UPDATE stop_drafts SET kind = ?, seq = ?, place = ?, options_json = ?, title = ?, details = ? "
                        "WHERE route_id = ? AND stop_key = ?",
                        (*[cur[c] for c in DEF_COLS], d["route_id"], d["stop_key"]))
