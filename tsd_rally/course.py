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
    return " | ".join(_trim([c["mileage"], c["text"], c["label"], c["where"]]) or [""])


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
        out.append(" | ".join(_trim(fields)))
    out.extend(by_anchor.get(None, []))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- checking real routes

def model(text, kind):
    """What a route's text means, to compare: a TSD route's header and parsed rows (without line numbers),
    or for other types the course's lines."""
    if kind not in TSD_KINDS:
        return course_lines(text)
    import dataclasses
    meta, body = tsd.extract_header(text)
    segments, errors = tsd.parse_input(body)
    rows = [[{k: v for k, v in dataclasses.asdict(r).items() if k != "line_no"} for r in s.rows] for s in segments]
    return (meta, [(s.kind, s.label, s.has_out, s.ends_route) for s in segments], rows,
            [re.sub(r"Line \d+", "Line", e) for e in errors])


def check_version(text, kind):
    """None if the version's text splits and composes back to the same thing, else what differs."""
    try:
        c, uids, layer = split(text, kind)
        if model(compose(c, uids, layer, kind), kind) != model(text, kind):
            return "composes to something different"
    except Exception as e:                                # noqa: BLE001 - report, don't stop the check
        return f"{type(e).__name__}: {e}"
    return None


def check_all():
    """[(route id, route name, version number, problem)] for every saved route version."""
    import db
    bad = []
    for v in db.all("SELECT v.number, v.text, r.id, r.name, r.kind FROM route_versions v "
                    "JOIN routes r ON r.id = v.route_id ORDER BY r.id, v.number"):
        problem = check_version(v["text"], v["kind"])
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
    click.echo(f"{n - len(bad)} of {n} route versions split and compose back the same.")
