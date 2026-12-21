"""Copy a route as another route type: rewrite its text for the new layout.

Every route type shares mileage, instruction and general (see kinds.py), and those always carry
over, along with NOTE lines, labels, comments and hidden (@) mileages. What a type can't hold is
dropped or rewritten, and listed so the person can see it before saving:

  TSD rally -> drive layout
    speeds, pauses and suffixes are dropped; out points and checkpoints become NOTE lines so
    the route still reads in order; odometer check and transit zone sections become route
    sections with the same heading.
  drive layout -> TSD rally
    route sections become rally sections; Before and After text is kept as # comment lines
    (TSD sheets have no text boxes); speeds are left blank for the organizer to fill in.
  [STOPS]
    kept between live types whose stops are alike (a photo spot can become a card stop or a
    marker; a question can't), dropped otherwise.

Works on the route body: the text without its Type:/Title: header lines.
"""
import re

import kinds
import tsd

# Stops that are a place on the road can become one another; questions are their own thing.
PLACE_STOPS = {"photo", "card", "marker"}


def _section(line):
    m = re.fullmatch(r"\s*\[(.*)\]\s*", line)
    if not m:
        return None
    head, _, title = m.group(1).partition(":")
    return head.strip().lower(), title.strip()


def _fields(*parts):
    """'a | b | c' with empty trailing fields left off ('4.25 | Left on Main')."""
    parts = list(parts)
    while len(parts) > 2 and not parts[-1]:
        parts.pop()
    out = " | ".join(parts)
    while "|  |" in out:                       # empty fields read '| |', as in the examples
        out = out.replace("|  |", "| |")
    return out.lstrip()                        # no mileage: '| Follow the river'


def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def _notes(n):
    return "a NOTE line" if n == 1 else "NOTE lines"


def _stop_kind_for(dst, kind):
    """The stop kind a stop of `kind` becomes in route type `dst`, or None if it can't."""
    allowed = kinds.get(dst).stop_kinds
    if kind in allowed:
        return kind
    for k in allowed:
        if kind in PLACE_STOPS and k in PLACE_STOPS:
            return k
    return None


def stop_kind_map(src, dst):
    """{stop kind: the kind it becomes in route type dst, or None if dropped}, for a route's
    stops (kept in a table, stopstore.copy_forward) when it's copied or changed to type dst."""
    return {k: _stop_kind_for(dst, k) for k in kinds.get(src).stop_kinds}


def _was(n, preview):
    """'will be' for a preview of a copy not made yet; 'was'/'were' for a change already made."""
    return "will be" if preview else ("was" if n == 1 else "were")


def _became(preview):
    return "will become" if preview else "became"


def stop_changes(stop_kind_list, dst, preview=False):
    """What happens to stops of these kinds (one entry per stop) in route type dst, in words: in the future
    tense for a preview (the Copy as page, an event's Change route type), past for a change made."""
    dropped = sum(1 for k in stop_kind_list if _stop_kind_for(dst, k) is None)
    rekinded = {}
    for k in stop_kind_list:
        new = _stop_kind_for(dst, k)
        if new is not None and new != k:
            rekinded[(k, new)] = rekinded.get((k, new), 0) + 1
    changes = []
    if dropped:
        changes.append(f"{_plural(dropped, 'stop')} {_was(dropped, preview)} dropped: "
                       f"{kinds.label(dst)} courses can't use them.")
    for (a, b), count in rekinded.items():
        changes.append(f"{_plural(count, a + ' stop')} {_became(preview)} {b} stops.")
    return changes


def _from_tsd(body, preview=False):
    """TSD rally text -> drive layout lines, with counts of what changed."""
    out, n = [], {"timing": 0, "out": 0, "cp": 0, "sections": 0}
    in_stops = False
    for raw in body.splitlines():
        line = raw.strip()
        sec = _section(line)
        if sec:
            name, title = sec
            in_stops = name.startswith("stop")
            if in_stops:
                out.append(raw)
            elif "odo" in name:
                out.append(f"[ROUTE: {title or tsd.TITLES['odo']}]")
                n["sections"] += 1
            elif "transit" in name:
                out.append(f"[ROUTE: {title or tsd.TITLES['transit']}]")
                n["sections"] += 1
            else:
                out.append(f"[ROUTE: {title}]" if title else "[ROUTE]")
            continue
        if in_stops or not line or line.startswith("#"):
            out.append(raw)
            continue
        parts = [p.strip() for p in line.split("|")]
        head = parts[0].upper()
        if head == "NOTE":
            parts += [""] * (3 - len(parts))
            out.append(_fields("NOTE", parts[1], parts[2]))
            continue
        if head == "OUTPOINT":
            parts += [""] * (7 - len(parts))
            n["out"] += 1
            out.append(_fields("NOTE", parts[2] or "Out point", parts[6]))
            continue
        parts += [""] * (7 - len(parts))
        mileage, instruction, speed, pause, suffix, general, where = parts[:7]
        if tsd.CP_RE.search(general.lstrip("@")):
            n["cp"] += 1
            out.append(_fields("NOTE", instruction or "Checkpoint", general))
            continue
        if speed or pause or suffix:
            n["timing"] += 1
        out.append(_fields(mileage, instruction, general, where.split()[0] if where else ""))   # its position, not r= or dir=
    changes = []
    if n["timing"]:
        changes.append(f"Speeds, pauses and suffixes {_was(2, preview)} dropped from {_plural(n['timing'], 'line')}.")
    if n["out"]:
        changes.append(f"{_plural(n['out'], 'out point')} {_became(preview)} {_notes(n['out'])} (out times and speeds dropped).")
    if n["cp"]:
        changes.append(f"{_plural(n['cp'], 'checkpoint')} {_became(preview)} {_notes(n['cp'])}.")
    if n["sections"]:
        changes.append(f"{_plural(n['sections'], 'odometer check or transit zone section')} {_became(preview)} course "
                       f"sections with the same heading.")
    return out, changes


def _to_tsd(lines, preview=False):
    """Drive layout lines -> TSD rally lines, with what changed."""
    out, text_lines, n_lines = [], 0, 0
    section = "route"
    for raw in lines:
        line = raw.strip()
        sec = _section(line)
        if sec:
            name, title = sec
            if name.startswith("stop"):
                section = "stops"
                out.append(raw)
            elif "before" in name or "after" in name:
                section = "text"
                out.append(f"# {line}")
            else:
                section = "route"
                out.append(f"[RALLY: {title}]" if title else "[RALLY]")
            continue
        if section == "stops":
            out.append(raw)
            continue
        if section == "text":
            if line:
                text_lines += 1
                out.append(f"# {line}")
            else:
                out.append("")
            continue
        if not line or line.startswith("#"):
            out.append(raw)
            continue
        parts = [p.strip() for p in line.split("|")] if "|" in line else ["", line]
        parts += [""] * (4 - len(parts))
        if parts[0].upper() == "NOTE":
            out.append(_fields("NOTE", parts[1], parts[2]))
            continue
        n_lines += 1
        out.append(_fields(parts[0], parts[1], "", "", "", parts[2], parts[3]))     # label to general; position kept
    changes = []
    if text_lines:
        changes.append(f"Before and After text ({_plural(text_lines, 'line')}) {'will be' if preview else 'is'} kept as # comment lines: "
                       f"TSD sheets have no text boxes.")
    if n_lines:
        changes.append(f"Speeds {'will be' if preview else 'are'} blank. Fill them in before printing timed sheets; the editor lists "
                       "each line that needs one.")
    return out, changes


def _stops(lines, dst, preview=False):
    """Keep, re-kind or drop [STOPS] lines for route type `dst`."""
    out, dropped, rekinded, in_stops = [], 0, {}, False
    for raw in lines:
        sec = _section(raw.strip())
        if sec:
            in_stops = sec[0].startswith("stop")
            if in_stops and not kinds.get(dst).stop_kinds:
                continue
            out.append(raw)
            continue
        if not in_stops or not raw.strip() or raw.strip().startswith("#"):
            if not (in_stops and not kinds.get(dst).stop_kinds):
                out.append(raw)
            continue
        parts = raw.split("|")
        kind = parts[1].strip().lower() if len(parts) > 1 else ""
        new = _stop_kind_for(dst, kind)
        if new is None:
            dropped += 1
            continue
        if new != kind:
            rekinded[(kind, new)] = rekinded.get((kind, new), 0) + 1
            parts[1] = f" {new} "
            raw = "|".join(parts)
        out.append(raw)
    changes = []
    if dropped:
        changes.append(f"{_plural(dropped, 'stop')} in [STOPS] {_was(dropped, preview)} dropped: "
                       f"{kinds.label(dst)} courses can't use them.")
    for (a, b), count in rekinded.items():
        changes.append(f"{_plural(count, a + ' stop')} {_became(preview)} {b} stops.")
    return out, changes


def convert(body, src, dst, preview=False):
    """(new body, [what changed]) for route text `body` of type `src` copied as type `dst`. preview: the
    copy isn't made yet (the Copy as page), so the changes are said in the future tense ("will be dropped")."""
    if src == dst:
        return body, []
    lines, changes = (body.splitlines(), [])
    if kinds.layout(src) == "tsd" and kinds.layout(dst) == "drive":
        lines, changes = _from_tsd(body, preview)
    elif kinds.layout(src) == "drive" and kinds.layout(dst) == "tsd":
        lines, changes = _to_tsd(lines, preview)
    lines, stop_changes = _stops(lines, dst, preview)
    text = "\n".join(lines).strip("\n") + "\n"
    return text, changes + stop_changes
