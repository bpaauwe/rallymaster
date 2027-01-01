"""Drive & Measure for every route type but clue trails (1.2.1; drive_positions.measure is the page).

A measuring drive on a phone records every instruction's mileage, to 1/1000 mile, and collects
the positions the route type needs, and only those:

  group drive          every instruction's position (for drive mode)
  TSD rally            checkpoints' and out points' (a position field after general; never printed)
  photo rally          photo spots'
  poker run            card stops'
  Q&A rally            questions' (optional: Skip is as normal as Here)
  course marker rally  on-course markers', with the direction of travel there (dir=)

items() is what the phone walks through: the route's lines with the stops between them, each where it's
placed (a stop placed @LABEL +0.40 comes 0.40 after that line; one placed at a mileage, at that mileage).
Stops that aren't placed on the route, staffed stops and markers on a trap's branch aren't in the walk;
the phone's Stops... list has every stop, to capture any of them as the car reaches it. save() writes a
drive back as a new version of the route.
"""
import json

import db
import drive
import routeinfo
import stopstore
import tsd

KINDS = ("drive", "tsd", "photo", "hunt", "poker", "markers")       # not clue trails: no route to measure
STOP_NAMES = {"photo": "Spot", "card": "Card stop", "question": "Question", "marker": "Marker"}
STOP_KINDS = {"photo": "photo", "poker": "card", "hunt": "question", "markers": "marker"}


def plain(text):
    import re
    return re.sub(r"\s+", " ", re.sub(r"\*+", "", (text or "").replace("\\n", " "))).strip()


def control_tags(segments):
    """{line: tag} for a TSD route's checkpoints: timing controls and off-course checkpoints are CP 1, CP 2...
    in route order; time checks TC 1, TC 2..."""
    tags, cp, tc = {}, 0, 0
    for seg in segments:
        for r in seg.rows:
            if r.cp_kind == "check":
                tc += 1
                tags[r.line_no] = f"TC {tc}"
            elif r.is_cp:
                cp += 1
                tags[r.line_no] = f"CP {cp}"
    return tags


def _mileage_text(r):
    return r.mileage_raw or ("" if r.mileage is None else f"{r.mileage:.2f}")


def lines(kind, body):
    """The lines a measuring drive taps, in order: [{key, line, num, note, restart, mileage, text, where,
    pos, nomile, auto, label, tag}]. pos: whether the line's position is collected. restart: the mileage
    starts again from 0.000 here (a later group drive [ROUTE] section; a line typed 0.00 after the start,
    like an out point; a TSD line whose mileage drops back, like the out point after the odometer check).
    nomile: a position only, no mileage (a TSD time check). auto: a TSD control that already has a position
    (the phone says how far away it is; Here replaces it with where the car is)."""
    out = []
    if kind == "tsd":
        segments, _ = tsd.parse_input(body)
        tsd.number_rows(segments)
        tags, prev = control_tags(segments), None
        for seg in segments:
            for r in seg.rows:
                if r.is_note or r.cp_kind == "off":  # nothing to measure on a note; an off-course checkpoint
                    continue                         # is off the route (placed on the Checkpoints page)
                nomile = r.cp_kind == "check"         # a time check: where it is, never a mileage
                restart = not nomile and prev is not None and r.mileage is not None and (
                    r.mileage < prev - 0.005 or r.mileage == 0)
                if r.mileage is not None and not nomile:
                    prev = r.mileage
                tag = label = ""
                if r.is_cp:
                    tag = tags[r.line_no]
                    label = ("Time check" if r.cp_kind == "check" else tag) + " here"
                elif r.is_out or r.next_min:
                    tag, label = "Out point", "Out point here"
                pos = bool(r.is_cp or r.is_out or r.next_min)
                out.append({"key": f"L{r.line_no}", "line": r.line_no, "num": r.num, "note": False, "restart": restart,
                            "mileage": "" if nomile else _mileage_text(r), "text": plain(r.instruction),
                            "where": list(r.where) if r.where else None, "pos": pos, "nomile": nomile,
                            "auto": pos and bool(r.where), "label": label or "Here", "tag": tag,
                            "speed": "" if r.speed is None else "%g" % r.speed, "out": bool(r.is_out)})
        return out
    sections, _, _ = drive.parse_route(body, kind)
    tsd.number_rows(sections)
    seen = False                                    # a line with a mileage has come before
    for si, s in enumerate(x for x in sections if x.kind == "route"):
        for ri, r in enumerate(s.rows):
            if r.is_note and kind != "drive":       # a note has no mileage: only a group drive wants its position
                continue
            restart = (si > 0 and ri == 0) or (seen and not r.is_note and r.mileage == 0)   # typed 0.00 later on
            seen = seen or (not r.is_note and r.mileage is not None)
            out.append({"key": f"L{r.line_no}", "line": r.line_no, "num": None if r.is_note else r.num, "note": r.is_note,
                        "restart": restart, "mileage": _mileage_text(r), "text": plain(r.instruction),
                        "where": list(r.where) if r.where else None, "pos": kind == "drive", "nomile": False,
                        "auto": False, "label": "Here", "tag": ""})
    return out


def stops(route, vid, text):
    """The route's stops of its own kind, for the phone: [{key, stop, kind, title, details, label, tag, at,
    near, walk, where}]. walk: it's in the drive's walk (placed on the route, not staffed, not on a trap)."""
    want = STOP_KINDS.get(route["kind"])
    if not want:
        return []
    rows = stopstore.by_key(vid)
    out = []
    for s in stopstore.stops_of(vid, route["kind"], text):
        if s.kind != want:
            continue
        row = rows.get(s.key)
        lat = row["adj_lat"] if row and row["adj_lat"] is not None else (row["lat"] if row else None)
        lon = row["adj_lon"] if row and row["adj_lon"] is not None else (row["lon"] if row else None)
        if lat is None and s.lat is not None:           # a position typed in the route text (where = lat,lon)
            lat, lon = s.lat, s.lon
        trap = s.kind == "marker" and bool(s.branch)
        if s.kind == "question" and s.along:          # no one place: never asked for, not even in Stops...
            continue
        out.append({"key": "S:" + s.key, "stop": s.key, "kind": s.kind, "title": plain(s.text), "details": plain(s.details),
                    "label": f"{STOP_NAMES[s.kind]} {s.key} here", "tag": s.key, "name": STOP_NAMES[s.kind],
                    "at": s.mileage, "near": s.near, "place": s.place, "trap": trap,
                    "walk": s.mileage is not None and s.place in ("mileage", "offset") and not trap,
                    "where": [lat, lon] if lat is not None and lon is not None else None})
    return out


def mark_anchors(ls, ss):
    """Mark the lines a stop is placed from (@LABEL +0.40): those can't be deleted while measuring."""
    anchors = {s["near"] for s in ss if s["place"] == "offset"}
    for x in ls:
        x["anchors"] = isinstance(x["num"], int) and x["num"] in anchors
    return ls


def items(route, vid, text):
    """The drive's walk: the lines, with each placed stop after the line it follows; and every stop, for
    the Stops... list. Returns (walk, all_stops)."""
    body = routeinfo.split_header(text)[1]
    ls = lines(route["kind"], body)
    ss = stops(route, vid, text)
    by_num = {x["num"]: i for i, x in enumerate(ls) if isinstance(x["num"], int)}
    first_restart = next((i for i, x in enumerate(ls) if x["restart"]), len(ls))

    def mi(x):
        try:
            return float(str(x["mileage"]).lstrip("@"))
        except ValueError:
            return None

    after = {}                                       # line index -> stops that follow it
    for s in ss:
        if not s["walk"]:
            continue
        if s["place"] == "offset" and s["near"] in by_num:
            i = by_num[s["near"]]
            j = i + 1
            while j < len(ls) and not ls[j]["restart"] and mi(ls[j]) is not None and mi(ls[j]) <= s["at"]:
                i, j = j, j + 1
        else:
            i = -1
            for j, x in enumerate(ls[:first_restart]):
                if mi(x) is not None and mi(x) <= s["at"]:
                    i = j
        after.setdefault(i, []).append(s)
    mark_anchors(ls, ss)
    walk = list(sorted(after.get(-1, []), key=lambda s: s["at"]))
    for i, x in enumerate(ls):
        walk.append(dict(x, type="line"))
        walk += [dict(s, type="stop") for s in sorted(after.get(i, []), key=lambda s: s["at"])]
    for x in walk:
        x.setdefault("type", "stop")
    return walk, ss


def set_fields(body, kind, changes):
    """`body` with each line's position and mileage set: changes = {line: (where or None, mileage or None)}.
    None leaves that field as it is. A group drive's position is its fourth field; a TSD line's comes after
    general (seventh, or eighth on an out point). A leading @ (rally master only) is kept on a mileage.
    Only those fields change: the rest of the line keeps its spacing."""
    out = body.split("\n")
    for n, (where, mileage) in changes.items():
        if not 1 <= n <= len(out):
            continue
        raw = out[n - 1].rstrip()
        cells = raw.split("|") if "|" in raw else ["", " " + raw.strip()]
        head = cells[0].strip().upper()
        if head == "NOTE" and kind == "tsd":
            continue
        mi_at, where_at = ((1, 7) if head == "OUTPOINT" else (0, 6)) if kind == "tsd" else (0, 3)

        def put(i, value):
            if len(cells) <= i and not cells[-1].endswith(" "):
                cells[-1] += " "
            while len(cells) <= i:
                cells.append("  ")
            cells[i] = value if i == 0 else " " + value + (" " if i < len(cells) - 1 else "")
        if mileage is not None and head != "NOTE":
            put(mi_at, ("@" if cells[mi_at].strip().startswith("@") else "") + mileage + (" " if mi_at == 0 else ""))
        if where is not None:
            if kind == "tsd" and len(cells) > where_at:     # a measured position keeps the radius and direction;
                old, _ = tsd.parse_position(cells[where_at].strip())   # it replaces a pin moved on the map
                old["where"], old["pin"] = tsd.parse_where(where), None
                where = tsd.fmt_position(**old)
            put(where_at, where)
        while len(cells) > 2 and not cells[-1].strip():
            cells.pop()
        line = "|".join(cells)
        out[n - 1] = line.rstrip() if "|" in raw or len(cells) > 2 else line.strip()
    return "\n".join(out)


# ---------------------------------------------------------------- changes made on the road (1.8.1)
#
# Besides each line's mileage and position, a measuring drive can add lines (an instruction, or a TSD
# checkpoint found on the road), add stops (a photo spot, card stop, question or marker), delete lines,
# change a TSD line's speed, and reset the trip meter to 0. edit_body() writes the text changes; new
# stops are rows (add_stops). Everything goes by the version's own line numbers.

MAX_TEXT = 200
LABEL_RE = __import__("re").compile(r"[A-Za-z][\w-]*")


def clean(text, limit=MAX_TEXT):
    """Typed text for a line's field: one line, no field separators."""
    import re
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()[:limit]


def speed_cell(head):
    return 4 if head == "OUTPOINT" else 2


def set_cell(line, i, value):
    """`line` with field i (0-based) set to `value`, padding with empty fields; spacing elsewhere kept."""
    cells = line.split("|")
    while len(cells) <= i:
        cells.append(" ")
    cells[i] = (" " if i else "") + value + (" " if i < len(cells) - 1 or i == 0 else "")
    while len(cells) > 2 and not cells[-1].strip():
        cells.pop()
    return "|".join(cells).rstrip()


def label_of(line, kind):
    """The first label in a route line's label field (a group drive or live-event course's third field)."""
    cells = line.split("|")
    if kind == "tsd" or len(cells) < 3:
        return None
    for word in cells[2].split():
        if LABEL_RE.fullmatch(word):
            return word.upper()
    return None


def add_label_cell(line, label):
    """A group drive or live-event course line with `label` added to its label field (the third)."""
    cells = [c.strip() for c in line.split("|")]
    while len(cells) < 3:
        cells.append("")
    cells[2] = (cells[2] + " " + label).strip()
    while len(cells) > 3 and not cells[-1]:
        cells.pop()
    return " | ".join(cells)


def new_line(kind, add, label=None):
    """The text of a line added on the road: {kind: 'line' | 'cp', mileage, instruction, speed, note, where}."""
    mi = "" if add.get("mileage") is None else f"{add['mileage']:.3f}"
    if kind == "tsd":
        if add["kind"] == "cp":
            note = clean(add.get("note"))
            line = f"{mi} | {clean(add.get('instruction')) or 'Checkpoint'} | | | | CP" + (f" - {note}" if note else "")
        else:
            line = f"{mi} | {clean(add.get('instruction'))}" + (f" | {add['speed']}" if add.get("speed") else "")
        if add.get("where") and add["kind"] == "cp":
            line = set_fields(line, "tsd", {1: (add["where"], None)})
        return line
    line = f"{mi} | {clean(add.get('instruction'))}"
    if label:
        line += f" | {label}"
    if add.get("where") and kind == "drive":
        line = set_fields(line, kind, {1: (add["where"], None)})
    return line


def edit_body(body, kind, adds=(), deletes=(), speeds=None, sections=(), labels=None):
    """The route text with lines added, deleted, speeds changed and new [ROUTE] sections started.
    adds: [{after: line | None, before: line | None, text, section}] in walk order; deletes: line numbers;
    speeds: {line: '35'} (TSD); sections: line numbers that start a new [ROUTE] section (an odometer reset
    on a group drive or live-event course); labels: {line: label} to add to a line's label field."""
    rows = body.split("\n")
    for n, sp in (speeds or {}).items():
        if 1 <= n <= len(rows):
            head = rows[n - 1].split("|")[0].strip().upper()
            rows[n - 1] = set_cell(rows[n - 1], speed_cell(head), sp)
    for n, lab in (labels or {}).items():
        if 1 <= n <= len(rows):
            rows[n - 1] = add_label_cell(rows[n - 1], lab)
    before, after = {}, {}
    for a in adds:
        if a.get("after"):
            after.setdefault(a["after"], []).append(a)
        else:
            before.setdefault(a.get("before") or 1, []).append(a)

    def emit(out, a):
        if a.get("section"):
            out.append("[ROUTE]")
        out.append(a["text"])

    out = []
    for n, line in enumerate(rows, 1):
        for a in before.get(n, []):
            emit(out, a)
        if n not in deletes:
            if n in sections:
                out.append("[ROUTE]")
            out.append(line)
        for a in after.get(n, []):
            emit(out, a)
    return "\n".join(out)


def stop_keys(route, kinds_wanted):
    """New keys for stops added on the road, in order: P4, P5... (after every key in use, drafts too)."""
    import stop_editor
    used = {r["stop_key"] for r, _ in stopstore.working_stops(route)}
    out = []
    for k in kinds_wanted:
        prefix, n = stop_editor.PREFIX[k], 1
        while f"{prefix}{n}" in used:
            n += 1
        used.add(f"{prefix}{n}")
        out.append(f"{prefix}{n}")
    return out


def add_stops(vid, new_stops):
    """Rows for stops added on the road: [{key, kind, place, title, note, lat, lon, acc, dir}]."""
    seq = (db.one("SELECT MAX(seq) AS n FROM route_stops WHERE route_version_id = ?", vid)["n"] or 0) + 1
    for s in new_stops:
        o = {}
        if s["kind"] == "marker" and s.get("dir") is not None:
            o["direction"] = round(float(s["dir"])) % 360
        if s["kind"] == "question":
            o["qtype"] = "text"
        db.insert("route_stops", route_version_id=vid, stop_key=s["key"], uid=stopstore.new_uid(), kind=s["kind"],
                  seq=seq, place=s["place"], options_json=json.dumps(o), title=s.get("title") or "", details="",
                  lat=s["lat"], lon=s["lon"], accuracy_m=s.get("acc"), samples=1, note=s.get("note") or "")
        seq += 1


def _place_after(place_text, measured, anchor_mileage):
    """A stop's `where` after measuring: a mileage becomes the measured one; @LABEL +0.40 keeps its label
    with the offset measured from that line. Anything else is kept."""
    import re
    p = (place_text or "").strip()
    if re.fullmatch(r"@?\d+(\.\d+)?", p):
        return f"{measured:.3f}"
    m = re.fullmatch(r"@\s*([A-Za-z][\w-]*)\s*([+-]\s*\d+(?:\.\d+)?)?", p)
    if m and anchor_mileage is not None:
        off = round(measured - anchor_mileage, 3)
        return f"@{m.group(1)} {'+' if off >= 0 else '-'}{abs(off):.3f}"
    return p


def save_stops(route, vid, taps, ls, line_mileages):
    """Write captured stops into the new version `vid` (and into a stop editor draft of the same stop,
    so saving the drafts later doesn't put the old position back). taps: {KEY: {lat, lon, acc, mileage,
    dir}}. A capture replaces any adjusted pin."""
    import stops as stops_mod
    found = stopstore.by_key(vid)
    lines_by_num = {x["num"]: x for x in ls if isinstance(x["num"], int)}
    text = db.one("SELECT text FROM route_versions WHERE id = ?", vid)["text"]
    placed = {s.key: s for s in stopstore.stops_of(vid, route["kind"], text)}
    n = 0
    for key, t in taps.items():
        row = found.get(key)
        if row is None:
            continue
        values = {"lat": t["lat"], "lon": t["lon"], "accuracy_m": t.get("acc"), "samples": t.get("samples") or 1,
                  "spread_m": t.get("spread"), "adj_lat": None, "adj_lon": None}
        if t.get("photo") and row["kind"] == "photo":
            values["photo"] = t["photo"]
        s = placed.get(key)
        if t.get("mileage") is not None and s is not None:
            anchor = None
            if s.place == "offset" and s.near in lines_by_num:
                line = lines_by_num[s.near]
                anchor = line_mileages.get(line["line"])
                if anchor is None:
                    try:
                        anchor = float(str(line["mileage"]).lstrip("@"))
                    except ValueError:
                        anchor = None
            values["place"] = _place_after(row["place"], t["mileage"], anchor)
        if row["kind"] == "marker" and t.get("dir") is not None:
            o = json.loads(row["options_json"] or "{}")
            o["direction"] = round(float(t["dir"])) % 360
            values["options_json"] = json.dumps(o)
        db.update("route_stops", "route_version_id = ? AND stop_key = ?", [vid, key], **values)
        if db.one("SELECT 1 FROM stop_drafts WHERE route_id = ? AND stop_key = ? AND kind IS NOT NULL", route["id"], key):
            db.update("stop_drafts", "route_id = ? AND stop_key = ?", [route["id"], key],
                      **{k: v for k, v in values.items() if k in ("lat", "lon", "accuracy_m", "samples", "spread_m",
                                                                  "adj_lat", "adj_lon", "photo")})
        n += 1
    del stops_mod
    return n


# ---------------------------------------------------------------- TSD checkpoints for Richta

RICHTA = {"tod": "CZT", "czt": "CZT", "nextmin": "Flying Start Next Minute"}
RICHTA_CP = {"last": "Timing control, from the last checkpoint", "out": "Timing control, from the out",
             "off": "Off-course checkpoint", "check": "Time check"}


def out_text(r, czt=None):
    """How an out point's time is written: 'CZT +20' (with its time when the car zero time is known:
    'CZT +20 (09:50 + car)'), 'TOD 09:50' or 'NEXTMIN'."""
    if r.out_kind == "czt":
        return tsd.fmt_czt(r.out_rel) + (f" ({tsd.fmt_tod(czt + r.out_rel)} + car)" if czt is not None else "")
    if r.out_kind == "tod":
        return f"TOD {tsd.fmt_tod(r.out_time)}"
    if r.out_kind == "nextmin" or (r.next_min and not r.is_out):
        return "NEXTMIN"
    if r.out_kind == "rel":
        return "+%g" % (r.out_rel / 60)
    return tsd.fmt_tod(r.out_time) if r.out_time is not None else ""


def checkpoints(text, czt=None):
    """A TSD route's out points and checkpoints, in route order: [{line, n, kind, instruction, mileage, lat,
    lon, richta, out, message, general}]. In Richta's words: an out point with TOD is CZT (Car Zero Time), with
    NEXTMIN Flying Start Next Minute; a checkpoint is a timing control (from the last checkpoint, or from the
    out), an off-course checkpoint, or a time check."""
    segments, _ = tsd.parse_input(routeinfo.split_header(text)[1])
    tsd.number_rows(segments)
    tags = control_tags(segments)
    out = []
    for seg in segments:
        for r in seg.rows:
            nm = r.next_min and not r.is_out              # NEXTMIN in the pause field: an out point too
            if not (r.is_cp or r.is_out or nm):
                continue
            out.append({"line": r.line_no, "n": tags.get(r.line_no, "Out point"), "kind": r.cp_kind or "outpoint",
                        "instruction": plain(r.instruction), "mileage": _mileage_text(r).lstrip("@"),
                        "lat": f"{r.where[0]:.6f}" if r.where else "", "lon": f"{r.where[1]:.6f}" if r.where else "",
                        "where": list(r.where) if r.where else None,
                        "richta": RICHTA_CP.get(r.cp_kind, "") if r.is_cp else RICHTA["nextmin"] if nm else RICHTA.get(r.out_kind, ""),
                        "out": "NEXTMIN" if nm else ("NEXTMIN" if r.out_kind == "nextmin" else "TOD" if r.out_kind == "tod"
                                                     else "CZT" if r.out_kind == "czt" else "") if r.is_out else "",
                        "out_text": out_text(r, czt) if (r.is_out or nm) else "", "out_kind": r.out_kind if r.is_out else "",
                        "out_rel": r.out_rel, "out_time": r.out_time,
                        "pin": list(r.pin) if r.pin else None, "captured": list(r.captured) if r.captured else None,
                        "radius_ft": r.radius_ft, "direction": r.direction,
                        "message": r.message, "general": r.general})
    return out


def checkpoints_csv(text, title, czt=None):
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Route", title])
    w.writerow(["Checkpoint", "Instruction", "Mileage", "Latitude", "Longitude", "Richta checkpoint type", "Out time",
                "Message"])
    for c in checkpoints(text, czt):
        w.writerow([c["n"], c["instruction"], c["mileage"], c["lat"], c["lon"], c["richta"], c["out_text"], c["message"]])
    return "﻿" + buf.getvalue()
