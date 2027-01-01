"""Mileages from the map, the tool (docs/design/map-mileages.md, phase 2).

The course editor's form is sent here as it stands, saved or not (its text, details and all): the tool
needs a start, follows the instructions on the road map, and shows each line's mileage and position from
the map beside the course's own, on a map. **Use these** sends the form back to the editor with the
chosen figures written into the text, not yet saved. Every field of the editor's form rides along in the
pages between (hidden), so nothing typed in the editor is lost.
"""
from __future__ import annotations

import json
import re

from flask import Blueprint, abort, g, render_template, request, url_for

import auth
import kinds
import measuring
import plans
import routeinfo
import tsd

from . import MULTI_TURN_NOTE, Busy, OutOfRoom, TooSlow, area, available, in_child, map_path, measure

STOPPED = ("The server stopped following the course before it finished, most likely for using too much "
           "memory. Try again in a minute; if it keeps happening, try the course in two parts.")

BUSY = "Another course is being followed on the map right now. Try again in a moment."

MULTI_TURN_START = MULTI_TURN_NOTE.split("{")[0]       # 'this line has ': only a remark, not a doubt

bp = Blueprint("mapmiles", __name__)

NOTE = "Mileages from the map (road data: OpenStreetMap)"
NEED_PREMIUM = "Mileages from the map need Premium."
STEP_FIELDS = {"csrf_token", "start", "fill", "positions", "results", "map_step", "take", "set_driving_time",
               "map_driving_time", "placed"}


def can_use(user):
    """Premium members, and club account seat holders (who get Premium's abilities: seats.py)."""
    return user is not None and (plans.is_premium(user) or plans.has_seat(user))


def editor_button(route, user):
    """What the editor shows: None (no button), or {'ok': bool, 'why': text}."""
    if route is not None and route["event_id"] is not None:
        return None                        # an event's own copy: its roads are its course's
    if not available():
        return None
    return {"ok": can_use(user), "why": "" if can_use(user) else NEED_PREMIUM}


def _route(rid):
    if not rid:
        return None
    import library
    route = library.editable_route(rid)
    if route["event_id"] is not None:
        abort(400)
    return route


def _kind(route, f):
    kind = route["kind"] if route else f.get("kind", "tsd")
    return kind if kind in routeinfo.KIND_LABELS else "tsd"


def _body(f):
    return routeinfo.split_header(f.get("data", "").replace("\r\n", "\n"))[1]


def _start(text):
    try:
        lat, lon = (float(v) for v in text.split(","))
    except (AttributeError, ValueError):
        return None
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None


def _typed(l):
    try:
        return float(str(l["mileage"]).lstrip("@"))
    except (TypeError, ValueError):
        return None


def zero_lines(kind, body, lines):
    """Lines where the course's mileage starts again from zero: those measuring knows (a later group
    drive [ROUTE] section, a 0.00 typed after the start), and a TSD rally's first line after its odometer
    check."""
    out = {l["line"] for l in lines if l["restart"]}
    # the first line with a mileage typed 0.00 is where the odometer is zeroed, after a "Start at..." line
    # without one (Bob, Dec 31): the map's mileages count from there, as from a 0.00 typed later on
    first = next((l for l in lines if _typed(l) is not None), None)
    if first is not None and _typed(first) == 0 and first is not lines[0]:
        out.add(first["line"])
    # a run of lines all typed 0.00 isn't a string of odometer resets (an earlier run's 0.00s used in the
    # editor, say): a 0.00 beside another one doesn't start the mileage again
    typed = [(l["line"], _typed(l)) for l in lines if _typed(l) is not None]
    for k, (n, v) in enumerate(typed):
        if n in out and v == 0 and ((k > 0 and typed[k - 1][1] == 0) or (k + 1 < len(typed) and typed[k + 1][1] == 0)):
            out.discard(n)
    if kind == "tsd":
        segments, _ = tsd.parse_input(body)
        seen_odo = False
        for seg in segments:
            if seg.kind == "odo":
                seen_odo = True
            elif seen_odo and seg.rows:
                out.add(seg.rows[0].line_no)
                break
    return out


def tsd_speeds(body):
    """{line: the rally speed in effect from that line on (mph)} for a TSD rally; none in transit zones."""
    segments, _ = tsd.parse_input(body)
    out, cur = {}, None
    for seg in segments:
        if seg.kind == "transit":
            cur = None
        for row in seg.rows:
            if seg.kind != "transit" and row.speed:
                cur = row.speed
            out[row.line_no] = cur
    return out


def clock(seconds):
    """'3:05' (minutes and seconds) for a stretch, '1:31' (hours and minutes) for a whole course."""
    if seconds is None:
        return ""
    m, s = divmod(int(round(seconds)), 60)
    return f"{m}:{s:02d}"


def speed_flags(rally_mph, limits):
    """A TSD rally speed above a posted limit on a part of its stretch longer than 0.1 mile."""
    if not rally_mph:
        return []
    return [f"rally speed {rally_mph:g} mph is over the posted {mph} mph on {name or 'this road'}"
            for name, mph, miles in limits if miles >= 0.1 and rally_mph > mph]


def rows_for(kind, body, lines, result):
    """The preview's table: one row per line, with the course's mileage and position and the map's, and
    the time and speed of the stretch that reaches it (speeds.py)."""
    zeros = zero_lines(kind, body, lines)
    rally = tsd_speeds(body) if kind == "tsd" else {}
    out, offset, section, prev_line = [], 0.0, None, None
    texts = body.split("\n")
    for l, r in zip(lines, result.lines):
        miles = None
        if r.miles is not None:
            if r.section != section:           # the planner picked up again: its mileage restarts
                section, offset = r.section, 0.0
            if l["line"] in zeros:
                offset = r.miles
            miles = f"{max(0.0, r.miles - offset):.2f}"
        doubtful = [n for n in r.notes if not n.startswith(MULTI_TURN_START)]
        flags = speed_flags(rally.get(prev_line), r.limits) if r.leg_seconds is not None else []
        posted = [mph for _, mph, _ in r.limits]
        cells = texts[l["line"] - 1].split("|") if l["line"] <= len(texts) else []
        i = instruction_at(texts[l["line"] - 1]) if cells else 1
        out.append({"line": l["line"], "num": l["num"], "note": l["note"], "text": l["text"],
                    "raw": cells[i].strip() if len(cells) > i else l["text"],
                    "mileage": l["mileage"], "where": l["where"], "map_mileage": miles,
                    "map_where": [round(r.lat, 5), round(r.lon, 5)] if r.lat is not None else None,
                    "notes": r.notes, "nomile": l["nomile"],
                    "take": bool(miles or r.lat is not None) and not doubtful,
                    "time": clock(r.leg_seconds), "mph": r.leg_mph, "seconds": r.leg_seconds,
                    "posted": (f"{min(posted)}-{max(posted)}" if min(posted) != max(posted) else f"{posted[0]}") if posted else "",
                    "posted_most": r.posted_share >= 0.5, "speed_flags": flags,
                    "section": r.section if r.miles is not None else None, "zero": l["line"] in zeros,
                    "remark": {"kept": "at the course's own position", "measured again": "measured again from the line before",
                               "shifted": "shifted with the line before"}.get(r.kept)})
        if r.kept == "kept":
            out[-1]["take"] = bool(miles or r.lat is not None)
        if r.node is not None:
            prev_line = l["line"]
    return out


def view_box(route, kind, f, lines):
    """Where the start map opens when the start isn't known: the lines' own positions, else the course's
    regions (their map boxes), else None (the whole map, or the start address's search)."""
    wheres = [l["where"] for l in lines if l["where"]]
    if wheres:
        lats, lons = [w[0] for w in wheres], [w[1] for w in wheres]
        return [min(lons), min(lats), max(lons), max(lats)]
    import regions
    ids = regions.ids_from(f.getlist("region")) if "region" in f else (
        [r["id"] for r in regions.of_route(route["id"])] if route else [])
    boxes = []
    by_id = {n["id"]: n for n in regions.flat()}
    for rid in ids:
        node = by_id.get(rid)
        while node is not None and not node.get("box"):        # a region without a box: its parent's
            node = by_id.get(node.get("parent"))
        if node is not None and node.get("box"):
            try:
                s, w, n, e = (float(v) for v in node["box"].split(","))
                boxes.append((w, s, e, n))
            except ValueError:
                pass
    if not boxes:
        return None
    small = min(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))      # the smallest: the most precise
    return list(small)


def _page(route, kind, f, start=None, error=None, result=None, rows=None, status=200, edited=0, placed=None,
          off_map=None):
    carried = [(k, v) for k, v in f.items(multi=True) if k not in STEP_FIELDS]
    w, s, e, n = area()
    lines = measuring.lines(kind, _body(f))
    first = lines[0]["where"] if lines and lines[0]["where"] else None
    return render_template(
        "map_mileages.html", route=route, kind=kind, kind_label=kinds.label(kind), carried=carried,
        start=start, error=error, result=result, rows=rows, area=[w, s, e, n], first=first, edited=edited, off_map=off_map,
        placed_json=json.dumps({str(k): [round(v[0], 6), round(v[1], 6)] for k, v in (placed or {}).items()}),
        name=(f.get("title") or f.get("name") or "").strip() or (route["name"] if route else "New course"),
        start_address=f.get("start_address", "").strip(),
        results_json=json.dumps({str(r["line"]): [r["map_mileage"], r["map_where"]] for r in rows or []
                                 if r["map_mileage"] or r["map_where"]}),
        driving=_driving(result, rows), speed_flagged=sum(1 for r in rows or [] if r.get("speed_flags")),
        view=view_box(route, kind, f, lines) if not start else None,
        any_mileage=any(r["mileage"] for r in rows or []),
        back=(url_for("library.table_view", rid=route["id"]) if f.get("back") == "table" and route else
              url_for("library.edit_route", rid=route["id"]) if route else url_for("library.new_route"))), status


def _driving(result, rows):
    """The course's driving time from the map, for the preview and the Driving time choice."""
    if result is None or not result.drive_seconds:
        return None
    import routeinfo as _ri
    posted_miles = 0.0
    for r in result.lines:
        posted_miles += sum(m for _, _, m in r.limits)
    from . import local_speeds
    return {"hm": _ri.fmt_hm(result.drive_seconds), "miles": result.timed_miles, "whole": result.all_timed,
            "local": local_speeds(),
            "mph": round(result.timed_miles / (result.drive_seconds / 3600)) if result.drive_seconds else None,
            "posted_share": posted_miles / result.timed_miles if result.timed_miles else 0}


EDIT_RE = re.compile(r"(?:edit|add)_\d+(?:_\d+)?$")


def instruction_at(line):
    """The instruction field's index in a course line: the second, or an out point's third."""
    return 2 if line.split("|")[0].strip().upper() == "OUTPOINT" else 1


def apply_edits(f, route=None):
    """The form with the preview's text changes made in its course text (data), by the body's line numbers:
    edit_<n> (new wording for line n's instruction), add_<n>_<k> (a new line after line n), del (line n
    goes). Returns (form, how many changes), the form unchanged when there are none."""
    from werkzeug.datastructures import MultiDict
    edits, adds, dels = {}, {}, set()
    for k, v in f.items(multi=True):
        m = re.fullmatch(r"edit_(\d+)", k)
        if m:
            edits[int(m[1])] = measuring.clean(v)
        m = re.fullmatch(r"add_(\d+)_(\d+)", k)
        if m and measuring.clean(v):
            adds.setdefault(int(m[1]), []).append((int(m[2]), measuring.clean(v)))
        if k == "del" and v.isdigit():
            dels.add(int(v))
    if not (edits or adds or dels):
        return f, 0, None
    raw = f.get("data", "").replace("\r\n", "\n")
    body = _body(f)
    head = raw[:raw.find(body.strip("\n"))] if body.strip("\n") and body.strip("\n") in raw else ""
    rows = body.split("\n")
    known = {l["line"] for l in measuring.lines(_kind(route, f), body)}
    out, n_changes, renumber = [], 0, {}
    for n, line in enumerate(rows, 1):
        if n in dels and n in known:
            n_changes += 1
        elif n in edits and n in known and edits[n]:
            renumber[n] = len(out) + 1
            cells = line.split("|")
            i = instruction_at(line)
            if len(cells) > i and cells[i].strip() != edits[n]:
                cells[i] = f" {edits[n]} " if i < len(cells) - 1 else f" {edits[n]}"
                n_changes += 1
            out.append("|".join(cells))
        else:
            renumber[n] = len(out) + 1
            out.append(line)
        for _, text in sorted(adds.get(n, [])) if n in known else ():
            note = re.match(r"note\b[:\s]*(.*)", text, re.I)
            out.append(f"NOTE | {note[1]}" if note else f" | {text}")
            n_changes += 1
    new = MultiDict([(k, v) for k, v in f.items(multi=True) if not EDIT_RE.fullmatch(k) and k != "del" and k != "data"])
    new.add("data", head + "\n".join(out))
    return new, n_changes, renumber


def placed_of(f, renumber=None):
    """The lines placed or moved on the map this time and in earlier runs ({line: (lat, lon)}, from the start
    form's 'placed'), by the course text's line numbers now (renumber: old to new, after edits)."""
    try:
        got = json.loads(f.get("placed") or "{}")
    except ValueError:
        return {}
    out = {}
    for k, v in got.items() if isinstance(got, dict) else ():
        try:
            n, where = int(k), (float(v[0]), float(v[1]))
        except (TypeError, ValueError, IndexError):
            continue
        if renumber is not None:
            if n not in renumber:
                continue                     # the line was deleted
            n = renumber[n]
        out[n] = where
    return out


@bp.route("/map-mileages", methods=["POST"])
@auth.login_required
def tool():
    """The start, then the preview. Reached from the editor's form (its text and details)."""
    route = _route(request.args.get("rid", type=int))
    if not can_use(g.user):
        abort(403)
    if not available():
        abort(404)
    f, edited, renumber = apply_edits(request.form, route)
    return run_tool(route, f, edited, placed_of(request.form, renumber))


OFF_MAP = "outside the road map: it can't follow this part"


def _off_map_words(outside, box):
    """The notice for lines whose own positions are outside the road map: which lines, and where its edge is."""
    if not outside:
        return None
    w, s, e, n = box
    nums = [str(l["num"]) for l in outside if l["num"]]
    which = (f"line {nums[0]}" if len(nums) == 1 else f"lines {nums[0]} to {nums[-1]}" if nums else
             f"{len(outside)} line{'s' if len(outside) != 1 else ''}")
    lon = lambda v: f"{abs(v):.2f}° {'W' if v < 0 else 'E'}"
    lat = lambda v: f"{abs(v):.2f}° {'N' if v >= 0 else 'S'}"
    edges = []
    if any(l["where"][1] < w for l in outside):
        edges.append(f"west of {lon(w)}")
    if any(l["where"][1] > e for l in outside):
        edges.append(f"east of {lon(e)}")
    if any(l["where"][0] > n for l in outside):
        edges.append(f"north of {lat(n)}")
    if any(l["where"][0] < s for l in outside):
        edges.append(f"south of {lat(s)}")
    one = len(outside) == 1
    return (f"{which[0].upper() + which[1:]} {'is' if one else 'are'} outside the area the road map covers "
            f"(it has nothing {' or '.join(edges)}), so the map can't follow {'it' if one else 'them'}: "
            f"{'it keeps the mileage and position it has' if one else 'they keep the mileages and positions they have'}.")


def run_tool(route, f, edited=0, placed=None):
    kind = _kind(route, f)
    body = _body(f)
    lines = measuring.lines(kind, body)
    start = _start(f.get("start", ""))
    if start is None and f.get("map_step") != "start":
        start = tuple(lines[0]["where"]) if lines and lines[0]["where"] else None   # the first line's position
    if not lines:
        return _page(route, kind, f, error="The course has no instructions to follow yet.")
    if start is None:
        return _page(route, kind, f)
    w, s, e, n = area()
    if not (s <= start[0] <= n and w <= start[1] <= e):
        return _page(route, kind, f, start, error="That start is outside the area the road map covers "
                     "(Northern California, for now).")
    texts = [(f"{l['mileage']} | " if l["mileage"] else "| ") + l["text"] for l in lines]
    # the course's own positions (from Place or Move earlier, or a measuring drive): the drive goes through them
    fixed = {i: tuple(l["where"]) for i, l in enumerate(lines) if l["where"]}
    placed = {n: w for n, w in (placed or {}).items() if any(l["line"] == n for l in lines)}
    for i, l in enumerate(lines):          # placed or moved on the map, in this run or an earlier one
        if l["line"] in placed:
            fixed[i] = placed[l["line"]]
    zeros = zero_lines(kind, body, lines)
    zero_ix = [i for i, l in enumerate(lines) if l["line"] in zeros]
    try:
        result = in_child(measure, texts, start, path=map_path(), fixed=fixed, zeros=zero_ix)
    except TooSlow:
        return _page(route, kind, f, start, error="The course took too long to follow on the map. Try it in "
                     "two parts: the first half's instructions, then the rest from where the first half ends.")
    except OutOfRoom:
        return _page(route, kind, f, start, error=STOPPED)
    except Busy:
        return _page(route, kind, f, start, error=BUSY)

    rows = rows_for(kind, body, lines, result)
    edge = 0.002                           # about 200 m: a line on the map's very edge is on it
    outside = [l for l in lines if l["where"] and not (s - edge <= l["where"][0] <= n + edge and
                                                       w - edge <= l["where"][1] <= e + edge)]
    for r in rows:
        if any(l["line"] == r["line"] for l in outside):
            r["notes"] = [OFF_MAP] + [x for x in r["notes"] if x != OFF_MAP]
            r["take"] = False
    for r in rows:
        if r["line"] in placed and r["remark"] in ("at the course's own position", None):
            r["remark"] = "where you put it"
    first = rows[0] if rows else None
    if first and not first["map_where"] and result.lines[0].turns == 0:
        # a first line without a turn ("Start at the park-n-ride") is where the course starts: the start pin
        first.update(map_where=[round(start[0], 5), round(start[1], 5)], take=True, remark="the start pin's position")
    return _page(route, kind, f, start, result=result, rows=rows, edited=edited, placed=placed,
                 off_map=_off_map_words(outside, (w, s, e, n)))


@bp.route("/map-mileages/use", methods=["POST"])
@auth.login_required
def use():
    """Back to the editor with the chosen figures in the text (not saved yet)."""
    route = _route(request.args.get("rid", type=int))
    if not can_use(g.user):
        abort(403)
    f = request.form
    kind = _kind(route, f)
    body = _body(f)
    try:
        got = json.loads(f.get("results") or "{}")
    except ValueError:
        abort(400)
    every = f.get("fill") == "all"
    with_positions = f.get("positions") == "1"
    take = {int(x) for x in f.getlist("take") if x.isdigit()}
    changes, n_miles, n_where = {}, 0, 0
    for l in measuring.lines(kind, body):
        if l["line"] not in take:
            continue
        mileage, where = (got.get(str(l["line"])) or [None, None])[:2]
        new_m = mileage if mileage and not l["nomile"] and (every or not l["mileage"]) else None
        new_w = (f"{where[0]:.5f},{where[1]:.5f}" if with_positions and isinstance(where, list) and len(where) == 2
                 and (every or not l["where"]) else None)
        if new_m is not None or new_w is not None:
            changes[l["line"]] = (new_w, new_m)
            n_miles += new_m is not None
            n_where += new_w is not None
    if changes:
        body = measuring.set_fields(body, kind, changes)
        lines = body.split("\n")
        for n in changes:                      # an empty field between reads '| |', as typed
            lines[n - 1] = re.sub(r"\|\s{2,}\|", "| |", lines[n - 1])
        body = "\n".join(lines)
    import library
    values = library.form_values(f, kind)
    driving = f.get("map_driving_time") if f.get("set_driving_time") == "1" else None
    values.update(data=body, extra_info=f.get("extra_info", ""), driving_time=driving or f.get("driving_time", ""),
                  note=f.get("note") or NOTE,
                  from_map={"miles": n_miles, "where": n_where, "driving": driving})
    version = library.version_of(route) if route else None
    if f.get("back") == "table" and route is not None:
        return library.table_page(route, body, from_map={"miles": n_miles, "where": n_where, "driving": driving},
                                  note=f.get("note") or NOTE)
    return library.editor_page(route, version, values, kind=kind)


@bp.route("/map-mileages/measure", methods=["POST"])
@auth.login_required
def measure_point():
    """The preview's Place on the map: the drive along the roads from the line before to a clicked point."""
    if not can_use(g.user) or not available():
        abort(403)
    data = request.get_json(silent=True) or {}
    try:
        frm = (float(data["from"][0]), float(data["from"][1]))
        to = (float(data["to"][0]), float(data["to"][1]))
    except (KeyError, TypeError, ValueError, IndexError):
        abort(400)
    from . import SNAP_M, SNAP_MAX_M, measure_to
    try:
        within = max(SNAP_M, min(float(data.get("within") or SNAP_M), SNAP_MAX_M))
    except (TypeError, ValueError):
        within = SNAP_M
    try:
        got = in_child(measure_to, frm, to, path=map_path(), within=within)
    except OutOfRoom:
        return {"ok": False, "error": "The server stopped measuring that before it finished: try again."}
    except Busy:
        return {"ok": False, "error": BUSY}
    if got is None:
        return {"ok": False, "error": "No road near that point, or no drive to it from the line before: zoom in and "
                                      "click on the road."}
    return {"ok": True, "miles": round(got["miles"], 3), "seconds": got["seconds"], "mph": got["mph"],
            "lat": round(got["lat"], 5), "lon": round(got["lon"], 5),
            "path": [[round(a, 6), round(b, 6)] for a, b in got["path"]]}
