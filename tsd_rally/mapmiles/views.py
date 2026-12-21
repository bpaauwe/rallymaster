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

from . import MULTI_TURN_NOTE, TooSlow, area, available, measure

MULTI_TURN_START = MULTI_TURN_NOTE.split("{")[0]       # 'this line has ': only a remark, not a doubt

bp = Blueprint("mapmiles", __name__)

NOTE = "Mileages from the map (road data: OpenStreetMap)"
NEED_PREMIUM = "Mileages from the map need Premium."
STEP_FIELDS = {"csrf_token", "start", "fill", "positions", "results", "map_step"}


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


def zero_lines(kind, body, lines):
    """Lines where the course's mileage starts again from zero: those measuring knows (a later group
    drive [ROUTE] section, a 0.00 typed after the start), and a TSD rally's first line after its odometer
    check."""
    out = {l["line"] for l in lines if l["restart"]}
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


def rows_for(kind, body, lines, result):
    """The preview's table: one row per line, with the course's mileage and position and the map's."""
    zeros = zero_lines(kind, body, lines)
    out, offset, section = [], 0.0, None
    for l, r in zip(lines, result.lines):
        miles = None
        if r.miles is not None:
            if r.section != section:           # the planner picked up again: its mileage restarts
                section, offset = r.section, 0.0
            if l["line"] in zeros:
                offset = r.miles
            miles = f"{max(0.0, r.miles - offset):.2f}"
        doubtful = [n for n in r.notes if not n.startswith(MULTI_TURN_START)]
        out.append({"line": l["line"], "num": l["num"], "note": l["note"], "text": l["text"],
                    "mileage": l["mileage"], "where": l["where"], "map_mileage": miles,
                    "map_where": [round(r.lat, 5), round(r.lon, 5)] if r.lat is not None else None,
                    "notes": r.notes, "nomile": l["nomile"],
                    "take": bool(miles or r.lat is not None) and not doubtful})
    return out


def _page(route, kind, f, start=None, error=None, result=None, rows=None, status=200):
    carried = [(k, v) for k, v in f.items(multi=True) if k not in STEP_FIELDS]
    w, s, e, n = area()
    first = next((l["where"] for l in measuring.lines(kind, _body(f)) if l["where"]), None)
    return render_template(
        "map_mileages.html", route=route, kind=kind, kind_label=kinds.label(kind), carried=carried,
        start=start, error=error, result=result, rows=rows, area=[w, s, e, n], first=first,
        name=(f.get("title") or f.get("name") or "").strip() or (route["name"] if route else "New course"),
        start_address=f.get("start_address", "").strip(),
        results_json=json.dumps({str(r["line"]): [r["map_mileage"], r["map_where"]] for r in rows or []
                                 if r["map_mileage"] or r["map_where"]}),
        any_mileage=any(r["mileage"] for r in rows or []),
        back=url_for("library.edit_route", rid=route["id"]) if route else url_for("library.new_route")), status


@bp.route("/map-mileages", methods=["POST"])
@auth.login_required
def tool():
    """The start, then the preview. Reached from the editor's form (its text and details)."""
    route = _route(request.args.get("rid", type=int))
    if not can_use(g.user):
        abort(403)
    if not available():
        abort(404)
    f = request.form
    kind = _kind(route, f)
    body = _body(f)
    lines = measuring.lines(kind, body)
    start = _start(f.get("start", ""))
    if start is None and f.get("map_step") != "start":
        start = next((tuple(l["where"]) for l in lines if l["where"]), None)     # the first line's position
    if not lines:
        return _page(route, kind, f, error="The course has no instructions to follow yet.")
    if start is None:
        return _page(route, kind, f)
    w, s, e, n = area()
    if not (s <= start[0] <= n and w <= start[1] <= e):
        return _page(route, kind, f, start, error="That start is outside the area the road map covers "
                     "(Northern California, for now).")
    texts = [(f"{l['mileage']} | " if l["mileage"] else "| ") + l["text"] for l in lines]
    try:
        result = measure(texts, start)
    except TooSlow:
        return _page(route, kind, f, start, error="The course took too long to follow on the map. Try it in "
                     "two parts: the first half's instructions, then the rest from where the first half ends.")
    return _page(route, kind, f, start, result=result, rows=rows_for(kind, body, lines, result))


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
    values.update(data=body, extra_info=f.get("extra_info", ""), driving_time=f.get("driving_time", ""),
                  note=f.get("note") or NOTE,
                  from_map={"miles": n_miles, "where": n_where})
    version = library.version_of(route) if route else None
    return library.editor_page(route, version, values, kind=kind)
