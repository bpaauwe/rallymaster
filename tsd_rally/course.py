"""Courses and event layers (docs/design/courses-and-events.md, phase 2, step 1).

A route's text holds two things: the **course** (the roads: instructions, mileages, where they happen)
and the **layer** an event lays on it (a TSD rally's speeds, pauses, out times, sections, checkpoints,
notes). This module splits a route's text into the two and composes them back, so that everything that
reads route text (sheets, PDFs, timing, phones) keeps working while the course and the layer are kept
apart.

**Course text** is a group drive's route format, so any course can be driven as a group drive:

    [BEFORE] / [AFTER]        free text (group drives)
    [ODOMETER CHECK]          the measured stretch an event may use
    [ROUTE]                   mileage | instruction | label | where
    NOTE | text               an unnumbered line

Each instruction line of a course has a hidden id (`uid`), kept from one revision of the course to the
next, which the layer points at.

**A TSD layer** keeps, for each course line, the rest of its TSD fields (speed, pause, suffix, general,
message; or for an out point, its out time, speed, suffix, general, message) and whether its mileage is
hidden (@), plus everything that isn't a course line, in order, anchored before the next course line:
file headers (Title:, Date:...), section headers ([RALLY], [TRANSIT: Lunch stop]...), NOTE lines,
checkpoint and time check lines (they change from one event to the next), comments and blank lines.

**Group drives and the live types** (photo rallies, poker runs...) are already course text: their stops
are kept apart in route_stops. Their layer is empty for now.

split(text, kind) -> (course_text, uids, layer); compose(course_text, uids, layer, kind) -> text.
compose(*split(t, k), k) parses to the same rows as t (tests/test_course_split.py).
"""
import re
import secrets

import tsd

TSD_KINDS = ("tsd",)
SECTION_RE = re.compile(r"^\s*\[(.*)\]\s*$")


def new_uid():
    return secrets.token_hex(4)


def _is_header(line):
    """A TSD file header line (Title:, Subtitle:, Date:, Start time:, Type:)."""
    return bool(tsd.HEADER_RE.match(line)) and "|" not in line


def _is_cp(general):
    g = general[1:].strip() if general.startswith("@") else general
    return bool(tsd.CP_RE.search(g) or tsd.TIME_CHECK_RE.search(g))


def _join(fields):
    """Fields joined as people type them: "8.40 | Checkpoint 1 | | | | CP 1"."""
    return re.sub(r"\| {2}(?=\|)", "| ", " | ".join(fields))


def _trim(fields):
    while fields and fields[-1] == "":
        fields = fields[:-1]
    return fields


# ---------------------------------------------------------------- course text

def course_lines(course_text):
    """The course's lines, in order: dicts with section ('odo' | 'route'), note (bool), mileage (raw
    text), text, label, where. Text sections ([BEFORE], [AFTER]) and comments are left out."""
    out, section, in_text = [], "route", False
    for raw in course_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = SECTION_RE.match(line)
        if m:
            name = m.group(1).split(":")[0].strip().lower()
            in_text = name.startswith(("before", "after", "stop"))
            section = "odo" if "odo" in name else "route"
            continue
        if in_text:
            continue
        parts = [p.strip() for p in line.split("|")]
        if parts[0].upper() == "NOTE":
            out.append({"section": section, "note": True, "mileage": "", "text": parts[1] if len(parts) > 1 else "",
                        "label": "", "where": ""})
            continue
        if len(parts) == 1:
            parts = ["", parts[0]]
        parts += [""] * (4 - len(parts))
        out.append({"section": section, "note": False, "mileage": parts[0], "text": parts[1], "label": parts[2],
                    "where": parts[3]})
    return out


def _course_line(c):
    if c["note"]:
        return f"NOTE | {c['text']}"
    return _join(_trim([c["mileage"], c["text"], c["label"], c["where"]]) or [""])


def _course_text(lines):
    out, section = [], None
    for c in lines:
        if c["section"] != section:
            section = c["section"]
            if out:
                out.append("")
            out.append("[ODOMETER CHECK]" if section == "odo" else "[ROUTE]")
        out.append(_course_line(c))
    return "\n".join(out) + ("\n" if out else "")


# ---------------------------------------------------------------- split and compose

def split(text, kind):
    """(course_text, uids, layer) for a route's text. uids: one per course instruction line (NOTE lines
    included), in order."""
    if kind not in TSD_KINDS:
        lines = course_lines(text)
        return text, [new_uid() for _ in lines], {"kind": kind}
    lines, uids, per_line, extras = [], [], {}, []
    pending = []                         # non-course lines waiting for the next course line
    section = "route"
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or _is_header(line):
            pending.append(raw.rstrip())
            continue
        m = SECTION_RE.match(line)
        if m:
            section = "odo" if "odo" in m.group(1).lower() else "route"
            pending.append(raw.rstrip())
            continue
        parts = [p.strip() for p in line.split("|")]
        head = parts[0].upper()
        if head == "NOTE":
            pending.append(raw.rstrip())
            continue
        if head == "OUTPOINT":
            parts += [""] * (9 - len(parts))
            mile, text_, rest, where, out = parts[1], parts[2], parts[3:7] + [parts[8]], parts[7], True
            sect = "route"                        # an out point starts a timed leg
        else:
            parts += [""] * (8 - len(parts))
            if _is_cp(parts[5]):                  # checkpoints and time checks are the event's
                pending.append(raw.rstrip())
                continue
            try:
                tsd._mile(parts[0])
            except ValueError:                    # a line TSD can't read (only a warning): kept as written
                pending.append(raw.rstrip())
                continue
            mile, text_, rest, where, out = parts[0], parts[1], parts[2:6] + [parts[7]], parts[6], False
            sect = section
        hide = mile.startswith("@")
        uid = new_uid()
        for p in pending:
            extras.append([uid, p])
        pending = []
        lines.append({"section": sect, "note": False, "mileage": mile.lstrip("@").strip(), "text": text_,
                      "label": "", "where": where})
        uids.append(uid)
        per_line[uid] = {"out": out, "hide": hide, "rest": rest}
    for p in pending:
        extras.append([None, p])
    return _course_text(lines), uids, {"kind": kind, "lines": per_line, "extras": extras, "order": list(uids)}


def compose(course_text, uids, layer, kind):
    """Route text for the course with the layer laid on it."""
    if kind not in TSD_KINDS:
        return course_text
    lines = course_lines(course_text)
    per_line, extras = layer.get("lines", {}), layer.get("extras", [])
    known = set(uids)
    order = layer.get("order", [])

    def place(anchor):
        """A line the course no longer has: the next line after it that it still has."""
        if anchor in known or anchor is None:
            return anchor
        if anchor in order:
            for later in order[order.index(anchor) + 1:]:
                if later in known:
                    return later
        return None

    by_anchor = {}
    for anchor, raw in extras:
        by_anchor.setdefault(place(anchor), []).append(raw)
    out = []
    for uid, c in zip(uids, lines):
        out.extend(by_anchor.get(uid, []))
        if c["note"]:
            out.append(f"NOTE | {c['text']}")
            continue
        lay = per_line.get(uid, {"out": False, "hide": False, "rest": []})
        rest = list(lay["rest"]) + [""] * (5 - len(lay["rest"]))
        mile = ("@" if lay["hide"] else "") + c["mileage"]
        if lay["out"]:
            fields = ["OUTPOINT", mile, c["text"]] + rest[:4] + [c["where"], rest[4]]
        else:
            fields = [mile, c["text"]] + rest[:4] + [c["where"], rest[4]]
        out.append(_join(_trim(fields)))
    out.extend(by_anchor.get(None, []))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- checking real routes

def _norm_error(e):
    """A warning without its line number or the quoted line (which a composed text spaces differently)."""
    return re.sub(r"\s*->\s*'.*'$", "", re.sub(r"Line \d+", "Line", e))


def _parsed(text):
    import dataclasses
    meta, body = tsd.extract_header(text)
    segments, errors = tsd.parse_input(body)
    rows = [(r.line_no, {k: v for k, v in dataclasses.asdict(r).items() if k != "line_no"})
            for s in segments for r in s.rows]
    return meta, [(s.kind, s.label, s.has_out, s.ends_route) for s in segments], rows, [_norm_error(e) for e in errors]


def model(text, kind):
    """What a route's text means, to compare: a TSD route's header, sections, rows (without line numbers)
    and warnings, or for other types the course's lines."""
    if kind not in TSD_KINDS:
        return course_lines(text)
    meta, segs, rows, errors = _parsed(text)
    return meta, segs, [r for _, r in rows], errors


def difference(text, composed):
    """The first thing that differs between a TSD route's text and its composed text, in words."""
    a, b = _parsed(text), _parsed(composed)
    lines_a, lines_b = text.splitlines(), composed.splitlines()
    if a[0] != b[0]:
        return f"header {a[0]} became {b[0]}"
    if a[1] != b[1]:
        return f"sections {a[1]} became {b[1]}"
    for i, ((na, ra), (nb, rb)) in enumerate(zip(a[2], b[2])):
        if ra != rb:
            keys = [k for k in ra if ra[k] != rb.get(k)]
            what = ", ".join(f"{k} {ra[k]!r} became {rb.get(k)!r}" for k in keys[:4])
            return (f"row {i + 1}: {what}\n    line {na}: {lines_a[na - 1].strip()}\n"
                    f"    composed: {lines_b[nb - 1].strip()}")
    if len(a[2]) != len(b[2]):
        extra = a[2][len(b[2]):] or b[2][len(a[2]):]
        n = extra[0][0]
        src = lines_a if len(a[2]) > len(b[2]) else lines_b
        return (f"{len(a[2])} rows became {len(b[2])}; first unmatched: "
                f"{'line' if src is lines_a else 'composed line'} {n}: {src[n - 1].strip()}")
    if a[3] != b[3]:
        gone = [e for e in a[3] if e not in b[3]][:2]
        new = [e for e in b[3] if e not in a[3]][:2]
        return f"warnings differ: {gone} became {new}"
    return "composes to something different"


def check_version(text, kind):
    """None if the version's text splits and composes back to the same thing, else what differs."""
    try:
        c, uids, layer = split(text, kind)
        composed = compose(c, uids, layer, kind)
        if model(composed, kind) != model(text, kind):
            return difference(text, composed) if kind in TSD_KINDS else "the course's lines differ"
    except Exception as e:                                # noqa: BLE001 - report, don't stop the check
        return f"{type(e).__name__}: {e}"
    return None


def check_all():
    """[(route id, route name, version number, problem)] for every saved route version: its text
    splits and composes back the same, and so does the course and layer stored for it."""
    import db
    bad = []
    for v in db.all("SELECT v.id AS vid, v.number, v.text, v.course_revision_id, r.id, r.name, r.kind "
                    "FROM route_versions v JOIN routes r ON r.id = v.route_id ORDER BY r.id, v.number"):
        problem = check_version(v["text"], v["kind"])
        if problem is None and v["course_revision_id"] is not None:
            c, uids, layer = stored(v["vid"])
            if model(compose(c, uids, layer, v["kind"]), v["kind"]) != model(v["text"], v["kind"]):
                problem = "the stored course and layer compose to something different"
        if problem:
            bad.append((v["id"], v["name"], v["number"], problem))
    return bad


import click                                   # noqa: E402
from flask.cli import with_appcontext          # noqa: E402


@click.command("check-courses")
@with_appcontext
def check_courses():
    """Split every saved route version into course and layer and compose it back, and list any that
    don't come back the same (docs/design/courses-and-events.md, phase 2). Changes nothing."""
    import db
    n = db.one("SELECT COUNT(*) AS n FROM route_versions")["n"]
    bad = check_all()
    for rid, name, number, problem in bad:
        click.echo(f"Route {rid} \"{name}\" version {number}: {problem}")
    click.echo(f"{n - len(bad)} of {n} course versions split and compose back the same.")


# ---------------------------------------------------------------- line ids across revisions

def _key(c):
    """What identifies a course line from one revision to the next: its words, not its mileage (a
    re-measured mileage is the same line)."""
    return ("note:" if c["note"] else "") + re.sub(r"\s+", " ", c["text"]).strip().lower()


def _similar(a, b):
    import difflib
    return difflib.SequenceMatcher(None, _key(a), _key(b)).ratio()


def carry(old_text, old_uids, new_text, new_uids=None):
    """Ids for a new revision's lines, kept from the old revision where a line is the same line:
    unchanged words (whatever its mileage), or, among lines replaced in the same place, words that
    are mostly the same (a typo fixed, a road renamed). Lines added get new ids (or `new_uids`')."""
    import difflib
    old, new = course_lines(old_text), course_lines(new_text)
    fresh = list(new_uids) if new_uids else [new_uid() for _ in new]
    out = list(fresh)
    sm = difflib.SequenceMatcher(None, [_key(c) for c in old], [_key(c) for c in new], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                out[j1 + k] = old_uids[i1 + k]
        elif tag == "replace":
            taken = set()
            for j in range(j1, j2):                       # each new line takes the most similar old one
                best, score = None, 0.6
                for i in range(i1, i2):
                    if i not in taken and _similar(old[i], new[j]) > score:
                        best, score = i, _similar(old[i], new[j])
                if best is not None:
                    taken.add(best)
                    out[j] = old_uids[best]
    return out


def relabel(uids, layer, mapping):
    """The same split with its line ids renamed (mapping: id -> id)."""
    if not mapping:
        return uids, layer
    new = dict(layer)
    if "lines" in layer:
        new["lines"] = {mapping.get(u, u): v for u, v in layer["lines"].items()}
    if "extras" in layer:
        new["extras"] = [[mapping.get(a, a) if a else a, raw] for a, raw in layer["extras"]]
    if "order" in layer:
        new["order"] = [mapping.get(u, u) for u in layer["order"]]
    return [mapping.get(u, u) for u in uids], new


def resplit(text, kind, old_text=None, old_uids=None):
    """split(), with the course's line ids kept from the previous revision (its course text and ids)."""
    c, uids, layer = split(text, kind)
    if old_text is None or not old_uids:
        return c, uids, layer
    kept = carry(old_text, old_uids, c, uids)
    uids2, layer = relabel(uids, layer, dict(zip(uids, kept)))
    return c, uids2, layer


# ---------------------------------------------------------------- stored apart (phase 2, step 3)
#
# Each route version keeps its course revision (course_revisions: the course text and its line ids)
# and its layer (route_versions.layer_json). route_versions.text stays the composed text, which
# everything still reads. A version whose course is unchanged shares the previous revision. Kept in
# step by db.insert / db.update on route_versions, and filled in for older versions on start.

def migrate(con):
    con.execute("""CREATE TABLE IF NOT EXISTS course_revisions (
        id INTEGER PRIMARY KEY,
        route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        uids_json TEXT NOT NULL,
        created_at TEXT NOT NULL)""")
    con.execute("CREATE INDEX IF NOT EXISTS ix_course_revisions_route ON course_revisions(route_id)")
    have = {r[1] for r in con.execute("PRAGMA table_info(route_versions)")}
    if "course_revision_id" not in have:
        con.execute("ALTER TABLE route_versions ADD COLUMN course_revision_id INTEGER REFERENCES course_revisions(id)")
    if "layer_json" not in have:
        con.execute("ALTER TABLE route_versions ADD COLUMN layer_json TEXT")
    todo = con.execute("SELECT v.id FROM route_versions v JOIN routes r ON r.id = v.route_id "
                       "WHERE v.course_revision_id IS NULL ORDER BY v.route_id, v.number").fetchall()
    for (vid,) in todo:
        store(con, vid, commit=False)
    con.commit()


def _one(con, sql, *args):
    return con.execute(sql, args).fetchone()


def _previous(con, v, route):
    """The version a version's course carries its line ids from: the route's previous version, or for
    an event's own copy (eventroute.py) its source version, so the copy's lines have the source's ids."""
    prev = _one(con, "SELECT * FROM route_versions WHERE route_id = ? AND number < ? AND course_revision_id "
                     "IS NOT NULL ORDER BY number DESC LIMIT 1", v["route_id"], v["number"])
    if prev is None and route["event_id"] is not None and route["source_version_id"]:
        prev = _one(con, "SELECT * FROM route_versions WHERE id = ? AND course_revision_id IS NOT NULL",
                    route["source_version_id"])
    return prev


def store(con, vid, commit=True):
    """Split a version's text into its course revision and layer, and save them."""
    import json
    v = _one(con, "SELECT * FROM route_versions WHERE id = ?", vid)
    route = _one(con, "SELECT * FROM routes WHERE id = ?", v["route_id"])
    prev = _previous(con, v, route)
    rev = _one(con, "SELECT * FROM course_revisions WHERE id = ?", prev["course_revision_id"]) if prev else None
    old_text, old_uids = (rev["text"], json.loads(rev["uids_json"])) if rev else (None, None)
    c, uids, layer = resplit(v["text"], route["kind"], old_text, old_uids)
    if rev is not None and rev["text"] == c and old_uids == uids:
        rid = rev["id"]                                        # the course didn't change
    else:
        owner = rev["route_id"] if rev is not None and route["event_id"] is not None else route["id"]
        rid = con.execute("INSERT INTO course_revisions (route_id, text, uids_json, created_at) VALUES (?, ?, ?, ?)",
                          (owner, c, json.dumps(uids), v["created_at"])).lastrowid
    con.execute("UPDATE route_versions SET course_revision_id = ?, layer_json = ? WHERE id = ?",
                (rid, json.dumps(layer), vid))
    if commit:
        con.commit()
    return rid


def stored(vid):
    """(course text, uids, layer) as stored for a version."""
    import json
    import db
    v = db.one("SELECT v.layer_json, c.text, c.uids_json FROM route_versions v "
               "JOIN course_revisions c ON c.id = v.course_revision_id WHERE v.id = ?", vid)
    return v["text"], json.loads(v["uids_json"]), json.loads(v["layer_json"])


# ---------------------------------------------------------------- a public course is locked

def needs_reason(route, old_text, new_text, note):
    """A message if a change would alter a **public** course's roads without saying what changed on the
    road, else None. A public course changes only when the real world does (phase 3); its own layer
    (speeds, stops) can still change freely. The note goes with the version, and events using the
    course see it when offered the new course."""
    import perms
    if route is None or route["event_id"] is not None or not perms.is_public(route) or (note or "").strip():
        return None
    changed = course_change(old_text, new_text, route["kind"])
    if changed is None:
        return None
    return (f"This course is public, so its roads change only when the real world does. Say what changed on "
            f"the road (such as \"Hwy 49 roundabout\") in What changed, and save again. Not saved: {changed}.")


# ---------------------------------------------------------------- what an event's copy may change

def course_change(old_text, new_text, kind):
    """None if two route texts have the same course (instructions, mileages, where), else the first
    difference in words. An event's own copy may change only its layer (docs/design phase 2, step 5)."""
    old = course_lines(split(old_text, kind)[0])
    new = course_lines(split(new_text, kind)[0])
    look = lambda c: (c["section"], c["note"], c["mileage"], re.sub(r"\s+", " ", c["text"]).strip(), c["where"])
    for i, (a, b) in enumerate(zip(old, new)):
        if look(a) != look(b):
            was = f"{a['mileage']} {a['text']}".strip()
            now = f"{b['mileage']} {b['text']}".strip()
            if a["where"] != b["where"] and look(a)[:4] == look(b)[:4]:
                return f"the position of \"{was}\""
            return f"\"{was}\" became \"{now}\""
    if len(new) > len(old):
        return f"\"{(new[len(old)]['mileage'] + ' ' + new[len(old)]['text']).strip()}\" was added"
    if len(old) > len(new):
        return f"\"{(old[len(new)]['mileage'] + ' ' + old[len(new)]['text']).strip()}\" was removed"
    return None


# ---------------------------------------------------------------- the TSD table editor

ROW_FIELDS = ("mileage", "text", "speed", "pause", "suffix", "general", "position", "message", "outtime")


def table_rows(text):
    """A TSD route's text as rows for the table editor, in order. type: line (an instruction), out (an
    out point), cp (a checkpoint or time check), note, section ([RALLY], [TRANSIT: Lunch stop]...),
    header (Title:, Date:...), comment, or raw (a line the parser can't read, kept as written). Blank
    lines are left out."""
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            rows.append({"type": "comment", "raw": line})
            continue
        if _is_header(line):
            rows.append({"type": "header", "raw": line})
            continue
        m = SECTION_RE.match(line)
        if m:
            rows.append({"type": "section", "raw": m.group(1).strip()})
            continue
        parts = [p.strip() for p in line.split("|")]
        head = parts[0].upper()
        if head == "NOTE":
            parts += [""] * (3 - len(parts))
            rows.append({"type": "note", "text": parts[1], "general": " | ".join(p for p in parts[2:] if p)})
            continue
        if head == "OUTPOINT":
            parts += [""] * (9 - len(parts))
            rows.append({"type": "out", "hide": parts[1].startswith("@"), "mileage": parts[1].lstrip("@").strip(),
                         "text": parts[2], "outtime": parts[3], "speed": parts[4], "suffix": parts[5],
                         "general": parts[6], "position": parts[7], "message": parts[8]})
            continue
        parts += [""] * (8 - len(parts))
        try:
            tsd._mile(parts[0])
        except ValueError:
            rows.append({"type": "raw", "raw": line})
            continue
        rows.append({"type": "cp" if _is_cp(parts[5]) else "line", "hide": parts[0].startswith("@"),
                     "mileage": parts[0].lstrip("@").strip(), "text": parts[1], "speed": parts[2],
                     "pause": parts[3], "suffix": parts[4], "general": parts[5], "position": parts[6],
                     "message": parts[7]})
    return rows


def _cell(v):
    """A field's text with nothing in it that would break the line (| and line breaks)."""
    return re.sub(r"\s*[\r\n]+\s*", " ", str(v or "")).replace("|", "/").strip()


def table_text(rows):
    """Route text for the table editor's rows (table_rows' inverse)."""
    out = []
    for r in rows:
        t = r.get("type")
        if t in ("comment", "header", "raw"):          # kept as written (only line breaks taken out)
            raw = re.sub(r"\s*[\r\n]+\s*", " ", str(r.get("raw") or "")).strip()
            if raw:
                out.append(raw)
        elif t == "section":
            name = _cell(r.get("raw")).strip("[]")
            if name:
                out.append(f"[{name}]")
        elif t == "note":
            out.append(_join(_trim(["NOTE", _cell(r.get("text")), _cell(r.get("general"))])))
        elif t == "out":
            mile = ("@" if r.get("hide") else "") + _cell(r.get("mileage"))
            out.append(_join(_trim(["OUTPOINT", mile] + [_cell(r.get(k)) for k in
                                         ("text", "outtime", "speed", "suffix", "general", "position", "message")])))
        elif t in ("line", "cp"):
            mile = ("@" if r.get("hide") else "") + _cell(r.get("mileage"))
            fields = _trim([mile] + [_cell(r.get(k)) for k in
                                     ("text", "speed", "pause", "suffix", "general", "position", "message")])
            if fields:
                out.append(_join(fields))
    return "\n".join(out) + "\n"
