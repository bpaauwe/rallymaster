"""Group drives: turn-by-turn instructions with no timing.

A group drive route has up to three kinds of section, written in this order:

  [BEFORE]   free text printed in a box above the route: start location, meeting time,
             description of the event, contacts
  [ROUTE]    one instruction per line:  mileage | instruction | label | where
  [AFTER]    free text printed in a box after the route: finish location, lunch,
             directions home
  [STOPS]    live event route types only (photo rally, poker run...): one stop per line,
             never printed on the sheets. See stops.py.

A section header can give the box its own title: [BEFORE: Meeting point]. Lines before any
section header are route lines.

Route lines:
  4.30 | text           numbered instruction with a mileage (mileage is optional)
  | text  (or  text)    numbered instruction with no mileage
  NOTE | text           unnumbered line, e.g. a regroup stop
The optional third field is a label for <LABEL> references (as in the TSD general field); it is
never printed. The optional fourth is where the instruction happens, latitude,longitude
(38.9412,-121.0360), for drive mode's voice and map; never printed either. A measuring drive or
the Positions page fills it in (drive_positions.py).
Mileages shouldn't go backwards within a section; a new [ROUTE] section may start again from
zero (after an odometer reset).

Text sections: each line prints as typed, a blank line starts a new paragraph, and a line
starting with '- ' is a bullet. **bold**, *italic*, \\n and <LABEL> references work everywhere.
Lines starting with # are comments.
"""
import re
from dataclasses import dataclass, field

import kinds
import stops as stops_mod
import tsd

TEXT_KINDS = ("before", "after")
DEFAULT_TITLES = {"before": "Before you go", "route": "Route", "after": "At the finish"}
SECTIONS_HELP = "sections are [BEFORE], [ROUTE] and [AFTER]"
BULLET_RE = re.compile(r"^[-•]\s+")


@dataclass
class Section:
    kind: str                        # 'before' | 'route' | 'after'
    title: str = ""
    line_no: int = 0
    rows: list = field(default_factory=list)    # route: tsd.Row objects
    lines: list = field(default_factory=list)   # text: (line number, text) pairs, '' for a blank line


def section_kind(name):
    """'BEFORE: Meeting point' -> ('before', 'Meeting point'); unknown names -> (None, '')."""
    head, _, title = name.partition(":")
    head = head.strip().lower()
    if head.startswith("stop"):
        return "stops", title.strip()
    for kind in ("before", "route", "after"):
        if kind in head:
            return kind, title.strip()
    return None, ""


def parse_input(text, kind="drive"):
    """Returns (sections, errors). `kind` is the route type: its [STOPS] lines are checked too."""
    sections, _, errors = parse_route(text, kind)
    return sections, errors


def parse_route(text, kind="drive"):
    """Returns (sections, stops, errors). A [STOPS] section is a Section of kind 'stops' with
    its lines kept as typed; the parsed stops come back separately (none for a group drive)."""
    stop_kinds = kinds.get(kind).stop_kinds
    sections, errors = [], []
    cur = None

    def begin(kind, title, n):
        nonlocal cur
        cur = Section(kind, title, n)
        sections.append(cur)

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("#"):
            continue
        m = re.fullmatch(r"\[(.*)\]", line)
        if m:
            kind, title = section_kind(m.group(1))
            if kind == "stops" and not stop_kinds:
                errors.append(f"Line {n}: [STOPS] is only used in live event routes (photo rally, poker run...)")
                begin("stops", title, n)
            elif kind:
                begin(kind, title, n)
            else:
                errors.append(f"Line {n}: {line} isn't used in a group drive ({SECTIONS_HELP})")
                begin("route", "", n)      # keep going: what follows is most likely route lines
            continue
        if cur is not None and (cur.kind in TEXT_KINDS or cur.kind == "stops"):
            cur.lines.append((n, line))
            continue
        if not line:
            continue
        if cur is None:
            begin("route", "", n)
        parts = [p.strip() for p in line.split("|")] if "|" in line else ["", line]
        head = parts[0].upper()
        if head == "OUTPOINT":
            errors.append(f"Line {n}: out points aren't used in a group drive -> '{raw.strip()}'")
            continue
        if any(parts[4:]):
            errors.append(f"Line {n}: extra fields ignored (a group drive line is "
                          f"mileage | instruction | label | where)")
        parts += [""] * (4 - len(parts))
        where = None
        if parts[3]:
            where = parse_where(parts[3])
            if where is None:
                errors.append(f"Line {n}: the position '{parts[3]}' isn't latitude,longitude "
                              f"(such as 38.9412,-121.0360)")
        if head == "NOTE":
            cur.rows.append(tsd.Row(n, None, parts[1], general=parts[2], is_note=True, where=where))
            continue
        try:
            mile, hide, mtext = tsd._mile(parts[0])
        except ValueError as e:
            errors.append(f"Line {n}: {e} -> '{raw.strip()}'")
            continue
        cur.rows.append(tsd.Row(n, mile, parts[1], general=parts[2], hide_mileage=hide,
                                mileage_raw=mtext, where=where))

    # Mileages, where given, should not go backwards within a section (a new [ROUTE] section may
    # start again from zero, as after an odometer reset)
    for s in sections:
        prev = None
        for r in s.rows:
            if r.mileage is None:
                continue
            if prev is not None and r.mileage < prev:
                errors.append(f"Line {r.line_no}: mileage {r.mileage:.2f} is less than previous {prev:.2f}")
            prev = r.mileage

    stops = []
    if stop_kinds:
        lines = [x for s in sections if s.kind == "stops" for x in s.lines]
        stops, serrors = stops_mod.parse(lines, stop_kinds, [r for s in sections for r in s.rows])
        errors += serrors
    return sections, stops, errors


WHERE_RE = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def parse_where(s):
    """'38.9412,-121.0360' -> (38.9412, -121.036); None if it isn't a position."""
    m = WHERE_RE.match(s or "")
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None


def fmt_where(lat, lon):
    return f"{lat:.6f},{lon:.6f}"


def text_items(lines):
    """Text section lines -> [{'kind': 'p', 'lines': [...]}, {'kind': 'ul', 'bullets': [[...], ...]}].
    A blank line ends a paragraph or list; '- ' starts a bullet; \\n starts a new line."""
    out, cur = [], None
    expanded = []
    for line in lines:
        expanded += tsd.split_lines(line) if "\\n" in line else [line]
    for line in expanded:
        if not line.strip():
            cur = None
            continue
        if BULLET_RE.match(line):
            item = BULLET_RE.sub("", line)
            if cur is None or cur["kind"] != "ul":
                cur = {"kind": "ul", "bullets": []}
                out.append(cur)
            cur["bullets"].append([item])
        else:
            if cur is None or cur["kind"] != "p":
                cur = {"kind": "p", "lines": []}
                out.append(cur)
            cur["lines"].append(line)
    return out


def build_sheet(f):
    """The driver sheet (mode 'participant') or measure sheet (mode 'measure') as the same
    model sheet.build_sheet() returns, so the page and the PDF draw it the same way."""
    import sheet     # sheet imports this module, so import it here

    mode = "measure" if f.get("mode") == "measure" else "participant"
    measure = mode == "measure"
    headings = measure or not f.get("hide_headings")
    show_leg = not measure and bool(f.get("show_leg"))
    errors = []
    text, meta, _, _ = sheet.read_settings(f, errors)
    sections, perrors = parse_input(text, f.get("kind") or "drive")
    errors += perrors

    tsd.number_rows(sections)
    # References may also appear in Before and After text: check those too
    probe = [tsd.Row(n, None, line, is_note=True) for s in sections if s.kind in TEXT_KINDS
             for n, line in s.lines]
    for r in probe:
        r.num = ""
    ref_errors = []
    targets = tsd.ref_targets(sections + [tsd.Segment("route", rows=probe)], ref_errors)
    errors += [e.replace("general field", "label field") for e in ref_errors]   # the third field here

    rows = [r for s in sections for r in s.rows]
    for r in rows:
        r.instruction = tsd.fill_refs(r.instruction, targets)
        r.raw_lines = tsd.split_lines(re.sub(r"(\s*\\n)+\s*$", "", r.instruction))
    has_miles = any(r.mileage is not None for r in rows)
    show_miles = measure or (has_miles and not f.get("hide_miles"))

    prev = None     # leg distance from the previous line that has a mileage
    for r in rows:
        r.leg_vis = None
        if r.mileage is not None and not r.hide_mileage:
            if prev is not None:
                r.leg_vis = round(max(r.mileage - prev, 0), 2)
            prev = r.mileage

    def mile_text(r):
        if r.is_note or r.mileage is None or (r.hide_mileage and not measure):
            return ""
        return "%.2f" % r.mileage + ("*" if r.hide_mileage else "")

    blocks = []
    for s in sections:
        if s.kind in TEXT_KINDS:
            if measure:
                continue                  # the measure sheet is the route only
            items = text_items([tsd.fill_refs(line, targets) for _, line in s.lines])
            if items:
                blocks.append({"type": "text", "paras": items,
                               "title": (s.title or DEFAULT_TITLES[s.kind]) if headings else ""})
            continue
        if not s.rows:
            continue
        if headings:
            blocks.append({"type": "heading", "text": s.title or DEFAULT_TITLES["route"]})
        head = [{"t": "#", "cls": "c"}]
        if show_miles:
            head.append({"t": "Mileage"})
        if show_leg:
            head.append({"t": "Leg"})
        head.append({"t": "Instruction"})
        out = []
        for r in s.rows:
            cells = [{"t": str(r.num), "cls": "c"}]
            if show_miles:
                cells.append({"t": mile_text(r), "cls": "n"})
            if show_leg:
                cells.append({"t": "" if r.leg_vis is None else "%.2f" % r.leg_vis, "cls": "n"})
            cells.append({"lines": r.raw_lines})
            out.append({"cls": "note" if r.is_note else "", "cells": cells})
        blocks.append({"type": "table", "head": head, "rows": out})

    if not rows:
        errors.append("The route has no instructions yet (put them under [ROUTE])")
    title = meta.get("title", f.get("title", "Group Drive"))
    date_text = sheet.pretty_date(meta.get("date", f.get("event_date", "")))
    label = "Measure Sheet" if measure else "Driver Instructions"
    notes = ["* = mileage is not shown on the driver sheet"] if measure and any(r.hide_mileage for r in rows) else []
    return {
        "kind": "drive", "mode": mode, "label": label, "title": title,
        "subtitle": meta.get("subtitle", f.get("subtitle", "")).strip(),
        "date_text": date_text, "notes": notes, "errors": errors, "blocks": blocks,
        "footer_left": f"{title} - {label}", "footer_right": date_text,
        "logo": f.get("logo") if sheet.logo_bytes(f.get("logo")) else "",
    }
