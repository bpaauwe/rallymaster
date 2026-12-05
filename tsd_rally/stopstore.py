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

Keys (Q3, P2) are what teams' answers and marks name, and a key can be reused: delete Q3 and add a
new Q3 later. Each stop also has a uid, kept as it's copied forward and edited, and new when the
stop is new, so changed_keys() can tell when an event switched to another version finds a key
naming a different stop (events.change_route then clears that key's rulings and corrected pins).

The stop editors (stop_editor.py) work on drafts (stop_drafts, whole stops): working_stops() is
the route as it will be, and save_version() makes one new version from the drafts.
"""
import json
import re
import uuid

import db
import kinds
import stops as fmt

DEF_COLS = ("kind", "seq", "place", "options_json", "title", "details")
POS_COLS = ("lat", "lon", "accuracy_m", "samples", "spread_m", "adj_lat", "adj_lon", "photo", "ref_photo", "story_photo", "note")
COLS = DEF_COLS + POS_COLS + ("uid",)


def new_uid():
    return uuid.uuid4().hex[:16]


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
    found = rows(vid)
    out = [fmt.stop_from(r, n) for n, r in enumerate(found, 1)]
    for s, r in zip(out, found):
        s.ref_photo = r["ref_photo"]                 # organizers' reference photo (see positions.can_view_photo)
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
            db.insert("route_stops", route_version_id=vid, stop_key=key, uid=new_uid(), **definition(s, nxt))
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


def changed_keys(old_vid, new_vid):
    """Keys that don't name the same stop in both versions (added, removed, or reused for a new
    stop)."""
    a = {r["stop_key"]: r["uid"] for r in rows(old_vid)}
    b = {r["stop_key"]: r["uid"] for r in rows(new_vid)}
    return sorted(k for k in set(a) | set(b) if a.get(k) is None or a.get(k) != b.get(k))


# ---------------------------------------------------------------- the stop editors' drafts

def working_stops(route):
    """The route's stops as they'll be once the drafts are saved: [(row, state)] in order, state
    '' (saved), 'changed' or 'new'. Rows are dicts (a draft's columns, or the saved row's)."""
    saved = {r["stop_key"]: dict(r) for r in rows(route["current_version_id"])}
    out = dict(saved)
    state = {k: "" for k in saved}
    for d in db.all("SELECT * FROM stop_drafts WHERE route_id = ?", route["id"]):
        key = d["stop_key"]
        if d["deleted"]:
            out.pop(key, None)
            state.pop(key, None)
        elif d["kind"] is not None:
            out[key] = dict(d)
            state[key] = "changed" if key in saved and saved[key]["uid"] == d["uid"] else "new"
    return [(out[k], state[k]) for k in sorted(out, key=lambda k: (out[k]["seq"] or 0, k))]


def n_drafts(route_id):
    return db.one("SELECT COUNT(*) AS n FROM stop_drafts WHERE route_id = ?", route_id)["n"]


def next_key(route, prefix):
    """The lowest free key for a new stop: Q1, Q2... (a deleted stop's key can be used again)."""
    used = {r["stop_key"] for r, _ in working_stops(route)}
    n = 1
    while f"{prefix}{n}" in used:
        n += 1
    return f"{prefix}{n}"


def put_draft(route_id, key, row, user_id, deleted=False):
    """Keep a whole stop as a draft (row: COLS values)."""
    vals = {c: row.get(c) for c in COLS}
    for c, empty in (("place", ""), ("options_json", "{}"), ("title", ""), ("details", ""), ("note", "")):
        vals[c] = vals[c] if vals[c] is not None else empty
    cols = ", ".join(COLS)
    db.run(f"INSERT OR REPLACE INTO stop_drafts (route_id, stop_key, {cols}, deleted, updated_by, updated_at) "
           f"VALUES (?, ?, {', '.join('?' * len(COLS))}, ?, ?, ?)",
           route_id, key.upper(), *[vals[c] for c in COLS], int(deleted), user_id, db.now())


def add_label(body, kind, line_n, label):
    """Route text (body) with `label` added to the general (label) field of instruction number
    line_n; None if there's no such instruction."""
    import drive
    sections, _, _ = drive.parse_route(body, kind)
    n = 0
    for sec in sections:
        for r in sec.rows:
            if r.is_note:
                continue
            n += 1
            if n == line_n:
                lines = body.split("\n")
                parts = [p.strip() for p in lines[r.line_no - 1].split("|")]
                while len(parts) < 3:
                    parts.append("")
                if not re.search(rf"(?<![\w-]){re.escape(label)}(?![\w-])", parts[2], re.I):
                    parts[2] = (parts[2] + " " + label).strip()
                lines[r.line_no - 1] = " | ".join(parts)
                return "\n".join(lines)
    return None


def save_version(route, user_id, note=None):
    """Turn the route's drafts into one new version (same text, plus any labels a placement asked
    for). Returns (version number, changed keys), or (None, []) when there are no drafts."""
    import routeinfo
    drafts = db.all("SELECT * FROM stop_drafts WHERE route_id = ? ORDER BY stop_key", route["id"])
    if not drafts:
        return None, []
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    meta, body = routeinfo.split_header(cur["text"])
    for d in drafts:                         # a placement on a line with no label adds one
        o = json.loads(d["options_json"] or "{}")
        lab = o.get("label_line")
        if d["kind"] is not None and not d["deleted"] and lab:
            changed = add_label(body, route["kind"], lab, d["stop_key"])
            if changed is not None:
                body = changed
    text = routeinfo.compose(route["kind"], route["name"], body) if body != routeinfo.split_header(cur["text"])[1] \
        else cur["text"]
    number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", route["id"])["n"] + 1
    keys = [d["stop_key"] for d in drafts]
    stamp = db.now()
    vid = db.insert("route_versions", route_id=route["id"], number=number, text=text, extra_info=cur["extra_info"],
                    note=note or "Stops changed: " + ", ".join(keys), created_by=user_id, created_at=stamp,
                    **routeinfo.stats(route["kind"], text))
    copy_forward(cur["id"], vid)
    cols = ", ".join(COLS)
    for d in drafts:
        db.run("DELETE FROM route_stops WHERE route_version_id = ? AND stop_key = ?", vid, d["stop_key"])
        if d["deleted"] or d["kind"] is None:
            continue
        vals = [d[c] for c in COLS]
        o = json.loads(d["options_json"] or "{}")
        if o.pop("label_line", None) is not None:
            vals[COLS.index("options_json")] = json.dumps(o)
        db.run(f"INSERT INTO route_stops (route_version_id, stop_key, {cols}) VALUES (?, ?, {', '.join('?' * len(COLS))})",
               vid, d["stop_key"], *vals)
    db.run("DELETE FROM stop_drafts WHERE route_id = ?", route["id"])
    for n, r in enumerate(rows(vid), 1):                 # moves leave order numbers like 2.5
        if r["seq"] != n:
            db.run("UPDATE route_stops SET seq = ? WHERE route_version_id = ? AND stop_key = ?", n, vid, r["stop_key"])
    db.update("routes", "id = ?", [route["id"]], current_version_id=vid, updated_at=stamp)
    return number, keys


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
            row["uid"] = None                        # given below, the same in every version
            p = pos.get(s.key.upper())
            for c in POS_COLS:
                row[c] = (p[c] if p is not None and c in p.keys() else None) if c != "note" else (p["note"] if p else "")
            con.execute(f"INSERT INTO route_stops (route_version_id, stop_key, {cols}) VALUES (?, ?, {marks})",
                        (v["id"], s.key.upper(), *[row[c] for c in COLS]))
        con.execute("UPDATE route_versions SET text = ?, text_before_stops = ? WHERE id = ?", (kept, v["text"], v["id"]))
    # every stop gets an identity, the same in each version of its route
    lineage = {}
    for r in con.execute("SELECT s.rowid AS rid_, s.stop_key, v.route_id FROM route_stops s "
                         "JOIN route_versions v ON v.id = s.route_version_id WHERE s.uid IS NULL").fetchall():
        uid = lineage.setdefault((r["route_id"], r["stop_key"]), new_uid())
        con.execute("UPDATE route_stops SET uid = ? WHERE rowid = ?", (uid, r["rid_"]))
    for d in con.execute("SELECT d.rowid AS rid_, d.route_id, d.stop_key FROM stop_drafts d WHERE d.uid IS NULL").fetchall():
        cur = con.execute("SELECT s.uid FROM route_stops s JOIN routes r ON r.current_version_id = s.route_version_id "
                          "WHERE r.id = ? AND s.stop_key = ?", (d["route_id"], d["stop_key"])).fetchone()
        con.execute("UPDATE stop_drafts SET uid = ? WHERE rowid = ?", (cur["uid"] if cur else new_uid(), d["rid_"]))
    for d in con.execute("SELECT d.route_id, d.stop_key, r.current_version_id FROM stop_drafts d "
                         "JOIN routes r ON r.id = d.route_id WHERE d.kind IS NULL").fetchall():
        cur = con.execute("SELECT * FROM route_stops WHERE route_version_id = ? AND stop_key = ?",
                          (d["current_version_id"], d["stop_key"])).fetchone()
        if cur is not None:
            con.execute("UPDATE stop_drafts SET kind = ?, seq = ?, place = ?, options_json = ?, title = ?, details = ? "
                        "WHERE route_id = ? AND stop_key = ?",
                        (*[cur[c] for c in DEF_COLS], d["route_id"], d["stop_key"]))
