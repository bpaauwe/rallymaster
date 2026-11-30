"""Facts about a route worked out from its text, and the files a route downloads as.

A saved version keeps the text exactly as the editor's "Save as text file" writes it: a Type:
line, a Title: line with the route name, a blank line, then the route. Distance, perfect time
and counts are worked out from that text whenever it is saved, so the library never disagrees
with the sheets.
"""
import csv
import io
import re

import drive
import tsd

KIND_LABELS = {"tsd": "TSD rally", "drive": "Group drive"}
HEADER_RE = tsd.HEADER_RE


def compose(kind, name, body):
    """The stored text: header lines, then the route body."""
    head = [f"Type: {KIND_LABELS.get(kind, 'TSD rally')}"]
    if name.strip():
        head.append(f"Title: {name.strip()}")
    return "\n".join(head) + "\n\n" + body.strip("\n") + "\n"


def split_header(text):
    """(header dict, body) where the header is the run of header lines at the top of the text
    (and the blank lines after it), as the editor's text box shows the route without them."""
    lines = text.splitlines()
    meta, i = {}, 0
    while i < len(lines):
        line = lines[i]
        m = HEADER_RE.match(line)
        if m and "|" not in line:
            key = "start" if m.group(1).lower().startswith("start") else m.group(1).lower()
            meta[key] = m.group(2)
        elif line.strip():
            break
        i += 1
    return meta, "\n".join(lines[i:]).strip("\n") + ("\n" if i < len(lines) else "")


def body(text):
    return split_header(text)[1]


def stats(kind, text):
    """{'distance_mi', 'perfect_time_s', 'n_instructions', 'n_checkpoints', 'n_transit'}.
    Distance and time are None when they can't be worked out (e.g. mileages not measured yet)."""
    out = {"distance_mi": None, "perfect_time_s": None, "n_instructions": 0, "n_checkpoints": 0, "n_transit": 0}
    _, text = tsd.extract_header(text)
    try:
        if kind == "drive":
            sections, _ = drive.parse_input(text)
            rows = [r for s in sections for r in s.rows]
            out["n_instructions"] = sum(1 for r in rows if not r.is_note)
            out["distance_mi"] = _distance(rows)
            return out
        segments, errors = tsd.parse_input(text)
        rows = [r for s in segments for r in s.rows]
        tsd.number_rows(segments)
        out["n_instructions"] = sum(1 for r in rows if isinstance(r.num, int))
        out["n_checkpoints"] = sum(1 for r in rows if r.is_cp)
        out["n_transit"] = sum(1 for s in segments if s.kind == "transit")
        out["distance_mi"] = _distance(rows)
        timed = [r for s in segments if s.kind == "rally" for r in s.rows if not r.is_note]
        if timed and all(r.mileage is not None for r in timed):
            tsd.compute(segments, errors, 0, 0)
            out["perfect_time_s"] = int(sum(s.rows[-1].depart for s in segments if s.kind == "rally" and s.rows))
    except Exception:          # a route that can't be parsed still saves; it just has no stats
        pass
    return out


def stats_keeping(kind, text, prev):
    """stats(), but a group drive keeps the previous version's distance and driving time when
    they can't be worked out from the text (a drive has no timing, and may have no mileages;
    imported routes bring both from the old database)."""
    st = stats(kind, text)
    if kind == "drive" and prev is not None:
        for key in ("distance_mi", "perfect_time_s"):
            if st[key] is None and prev[key] is not None:
                st[key] = prev[key]
    return st


def _distance(rows):
    """Miles driven: the mileage runs from start to end, adding up each run where the odometer
    is reset (such as the out point after an odometer check). None with fewer than two mileages."""
    miles = [r.mileage for r in rows if not r.is_note and r.mileage is not None]
    if len(miles) < 2:            # nothing measured yet, or a single mileage: no distance to give
        return None
    total, lo, prev = 0.0, miles[0], miles[0]
    for m in miles[1:]:
        if m < prev:              # reset
            total += prev - lo
            lo = m
        prev = m
    return round(total + prev - lo, 2)


def fmt_duration(sec):
    if sec is None:
        return ""
    h, m = divmod(int(sec) // 60, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def fmt_clock(sec):
    if sec is None:
        return ""
    sec = int(sec)
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}"


# ---------------------------------------------------------------- downloads

TEXT_SECTION_RE = re.compile(r"^\s*\[\s*(before|after)\b", re.I)


def to_csv(kind, text):
    """The route as CSV, the same layout as the editor's "Save as CSV": title-area rows, a
    column header row, one row per line; section headers and comments are one-cell rows."""
    meta, rest = split_header(text)
    head = [("Type", KIND_LABELS.get(kind, "TSD rally"))]
    for key, label in (("title", "Title"), ("subtitle", "Subtitle"), ("date", "Date"), ("start", "Start time")):
        if meta.get(key):
            head.append((label, meta[key]))
    data, width, in_text = [], 3 if kind == "drive" else 6, False
    for raw in rest.splitlines():
        line = raw.strip()
        if re.fullmatch(r"\[.*\]", line):
            in_text = bool(TEXT_SECTION_RE.match(line))
        if not line:
            if in_text:
                data.append(([""], False))
            continue
        if line.startswith("#") or re.fullmatch(r"\[.*\]", line) or in_text:
            data.append(([line], False))
            continue
        cells = [c.strip().replace("\\n", "\n") for c in line.split("|")]
        width = max(width, len(cells))
        data.append((cells, True))
    rows = [list(p) for p in head]
    if data:
        rows.append(["Mileage", "Instruction", "Label"] if kind == "drive"
                    else ["Mileage", "Instruction", "Speed", "Pause", "Suffix", "General"])
    for cells, pad in data:
        rows.append(cells + [""] * (width - len(cells)) if pad else cells)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    return "﻿" + buf.getvalue()


def file_name(name, suffix=""):
    base = re.sub(r"\s+", "_", re.sub(r"[^\w\- ]+", "", name or "route")).strip("_") or "route"
    return base + suffix
