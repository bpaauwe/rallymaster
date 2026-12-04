"""Course marker rallies: hidden markers along the route, each with points (+5 on course, -3 off
course, 0 for a marker that only shows a message), found as the car passes.

  /routes/<id>/markers          the route's markers, with Save version for the changes made since
                                (stopstore drafts), as the other stop editors
  /routes/<id>/markers/<key>    one marker: the name teams see, its message, on course / off course /
                                message only, points, the trap it belongs to, the radius, the
                                direction of travel that counts (if any), and where it is

Markers are marker lines in the route's stops (M7 | marker | 38.93,-121.05 | pts=-3 r=36.6m
dir=85 branch=Mill-Rd | CM 7 | Turn left at the next stop sign). Check-ins, the team's phone and
results come in later steps (design: docs/design/live-events.md, "Phase 4").
"""
import json
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import positions
import stop_editor
import stopstore
import stops as fmt
import units

bp = Blueprint("markers", __name__)

FT = fmt.FT
RADIUS_FT = (50, 300)
DEFAULT_RADIUS_FT = 120
KINDS = {"on": ("On course", 5), "off": ("Off course", -3), "msg": ("Message only", 0)}
COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]


def compass(deg):
    """'east' for 85."""
    return COMPASS[int(((deg % 360) + 22.5) // 45) % 8]


def kind_of(points):
    return "on" if points > 0 else "off" if points < 0 else "msg"


def radius_ft(stop):
    m = stop.radius_m if stop is not None and stop.radius_m is not None else fmt.MARKER_RADIUS_M
    return int(round(m / FT))


def marker_rows(route):
    """Each marker as it will be once the drafts are saved: {stop, key, pos, draft, ref}."""
    items = stopstore.working_stops(route)
    found = [fmt.stop_from(r, n) for n, (r, _) in enumerate(items, 1)]
    fmt.resolve(found, stopstore.route_lines(route["version_text"], route["kind"]))
    return [{"stop": s, "key": s.key.upper(), "pos": row, "draft": state,
             "ref": positions.reference_point(row, None, s)}
            for s, (row, state) in zip(found, items) if s.kind == "marker"]


def marker_meta(r):
    """'Off course · −3 · Mill-Rd · 120 ft · heading east · captured ±5 m' for the list."""
    s, p = r["stop"], r["pos"]
    pts = s.points if s.points is not None else fmt.MARKER_POINTS
    bits = [KINDS[kind_of(pts)][0], f"{pts:+d}".replace("-", "−") if pts else "0 points"]
    if s.branch:
        bits.append(s.branch)
    bits.append(f"{radius_ft(s)} ft")
    bits.append(f"heading {compass(s.direction)} ({s.direction:g}°)" if s.direction is not None else "any direction")
    if p.get("lat") is not None and p.get("samples"):
        bits.append("captured" + (f" ±{units.fmt_distance(p['accuracy_m'])}" if p.get("accuracy_m") is not None else ""))
    elif p.get("lat") is not None or r["ref"] is not None:
        bits.append("position typed in")
    else:
        bits.append("needs a position")
    return " · ".join(bits)


def _page(route, rows, sel=None, form=None, errors=(), status=200):
    rid = route["id"]
    by_key = {r["key"]: r for r in rows}
    nxt = None
    if sel and not sel.get("new"):
        keys = [r["key"] for r in rows]
        i = keys.index(sel["key"])
        nxt = keys[i + 1] if i + 1 < len(keys) else None
    s = sel["row"]["stop"] if sel else None
    v = None
    if sel:
        if form is not None:
            v = {"kind": form.get("kind") if form.get("kind") in KINDS else "on", "points": form.get("points", ""),
                 "branch": form.get("branch", ""), "radius_ft": form.get("radius_ft") or DEFAULT_RADIUS_FT,
                 "dir_mode": form.get("dir_mode") or "any", "direction": form.get("direction", "")}
        elif s is not None:
            v = {"kind": kind_of(s.points or 0), "points": s.points, "branch": s.branch, "radius_ft": radius_ft(s),
                 "dir_mode": "set" if s.direction is not None else "any",
                 "direction": f"{s.direction:g}" if s.direction is not None else ""}
        else:
            v = {"kind": "on", "points": fmt.MARKER_POINTS, "branch": "", "radius_ft": DEFAULT_RADIUS_FT, "dir_mode": "any",
                 "direction": ""}
    n_on = sum(1 for r in rows if (r["stop"].points or 0) > 0)
    n_off = sum(1 for r in rows if (r["stop"].points or 0) < 0)
    return render_template("markers.html", route=route, rows=rows, sel=sel, form=form, v=v, errors=list(errors),
                           next_key=nxt, n_drafts=stopstore.n_drafts(rid), noun="markers", n_on=n_on, n_off=n_off,
                           phone_qr=stop_editor.editor_qr(rid), editor_kind="markers", KINDS=KINDS, radius_range=RADIUS_FT,
                           items=[(r["stop"], r["draft"], r["pos"]) for r in rows],
                           open_url=lambda key: url_for("markers.marker", rid=rid, key=key),
                           meta=lambda st, row: marker_meta(by_key[st.key.upper()]),
                           thumb=lambda row: None,
                           add_url=url_for("markers.marker", rid=rid, key="new"), add_label="+ Add a marker",
                           empty="No markers yet. Add the first one here, standing at the place, or type [STOPS] "
                                 "lines in the route text.",
                           stand_hint="Stand where the marker sign would be, at the side of the road, and hold still.",
                           pin_use="checking in", fmt=units.fmt_distance, compass=compass), status


@bp.route("/routes/<int:rid>/markers")
@auth.login_required
def markers(rid):
    route = stop_editor.editable(rid, "markers")
    return _page(route, marker_rows(route))


@bp.route("/routes/<int:rid>/markers/<key>", methods=["GET", "POST"])
@auth.login_required
def marker(rid, key):
    """One marker, saved as a draft; key 'new' adds one."""
    route = stop_editor.editable(rid, "markers")
    rows = marker_rows(route)
    new = key.lower() == "new"
    if new:
        n = len(rows) + 1
        key = stopstore.next_key(route, "M")
        seq = max((r["pos"]["seq"] or 0 for r in rows), default=0) + 1
        pos = dict({c: None for c in stopstore.COLS}, seq=seq, uid=stopstore.new_uid(), kind="marker", place="",
                   options_json="{}", title="", details="", note="")
        row = {"stop": None, "key": key, "pos": pos, "draft": "new", "ref": None}
    else:
        n = next((i for i, r in enumerate(rows, 1) if r["key"] == key.upper()), None)
        if n is None:
            abort(404)
        row = rows[n - 1]
    sel = {"key": row["key"], "new": new, "n": n, "total": len(rows), "row": row}
    if request.method == "GET":
        return _page(route, rows, sel)
    f = request.form
    if f.get("action") == "delete" and not new:
        if row["draft"] == "new":
            db.run("DELETE FROM stop_drafts WHERE route_id = ? AND stop_key = ?", rid, row["key"])
        else:
            stopstore.put_draft(rid, row["key"], row["pos"], g.user["id"], deleted=True)
        flash(f"Deleted {row['key']}. Save version to make it final.")
        return redirect(url_for("markers.markers", rid=rid))
    values, problems = dict(row["pos"]), []
    title = " ".join((f.get("title") or "").split())
    if not title:
        problems.append("Give the marker the name teams see, as a sign would show it (CM 7).")
    for label, text in (("The name", title), ("The message", f.get("details") or "")):
        if "|" in text:
            problems.append(f"{label} can't contain |.")
    values["title"] = title[:60]
    values["details"] = " ".join((f.get("details") or "").split())[:300]
    opts = {}
    try:
        pts = int((f.get("points") or "").strip().replace("−", "-"))
        if not -100 <= pts <= 100:
            raise ValueError
        opts["points"] = pts
    except ValueError:
        problems.append("Points must be a whole number from −100 to 100.")
    kind = f.get("kind") if f.get("kind") in KINDS else "on"
    if kind == "msg" and opts.get("points"):
        opts["points"] = 0                         # a message-only marker scores nothing
    branch = re.sub(r"\s+", "-", (f.get("branch") or "").strip())
    if branch and opts.get("points", 0) < 0:
        if not fmt.KEY_RE.match(branch):
            problems.append("The trap name is one word starting with a letter (Mill-Rd, QuarryLoop).")
        opts["branch"] = branch[:40]
    raw = (f.get("radius_ft") or "").strip()
    try:
        ft = int(round(float(raw))) if raw else DEFAULT_RADIUS_FT
        if not RADIUS_FT[0] <= ft <= RADIUS_FT[1]:
            raise ValueError
        opts["radius_m"] = round(ft * FT, 1)
    except ValueError:
        problems.append(f"The radius must be {RADIUS_FT[0]} to {RADIUS_FT[1]} ft.")
    if f.get("dir_mode") in ("set", "travel"):
        try:
            d = float((f.get("direction") or "").strip())
            if not 0 <= d <= 360:
                raise ValueError
            opts["direction"] = round(d % 360, 1)
        except ValueError:
            problems.append("Set the direction (0 to 359 degrees from north, or drag the arrow), or choose Any.")
    values["options_json"] = json.dumps(opts)
    f = stop_editor.read_position(f, values, problems)
    if not problems:                         # the same rules as a typed line
        s = fmt.stop_from(dict(values, stop_key=row["key"], kind="marker"), 1)
        _, perrs, _ = fmt.parse_lines([(1, fmt.to_line(s))], ["marker"])
        problems += [e.split(": ", 1)[1] if e.startswith("Line 1: ") else e for e in perrs]
    if problems:
        for p in problems:
            flash(p)
        return _page(route, rows, sel, form=f, errors=problems, status=400)
    stopstore.put_draft(rid, row["key"], values, g.user["id"])
    note = ""
    if values["lat"] is None and values["adj_lat"] is None and row["ref"] is None:
        note = " It still needs a position before the event."
    flash(f"Saved {row['key']} as a change. Save version when you're done.{note}")
    if f.get("then") == "next":
        later = [r["key"] for r in rows[n:]] if not new else []
        return redirect(url_for("markers.marker", rid=rid, key=later[0] if later else "new"))
    return redirect(url_for("markers.markers", rid=rid) + f"#{row['key']}")


# ---------------------------------------------------------------- the event: marker rules

def rules_context(e):
    import markers_play as play
    return {"r": play.rules(e), "shows": play.SHOW, "ties": play.TIES,
            "editable": stages_status(e) not in ("closed", "cancelled"),
            "n_on": sum(1 for s in play.marker_stops(e) if (s.points or 0) > 0),
            "n_off": sum(1 for s in play.marker_stops(e) if (s.points or 0) < 0)}


def stages_status(e):
    import stages
    return stages.status(e)


@bp.route("/events/<int:eid>/marker-rules", methods=["POST"])
@auth.login_required
def save_rules(eid):
    import live
    import markers_play as play
    e, route = live.organizer_event(eid, edit=True)
    if route["kind"] != "markers" or stages_status(e) in ("closed", "cancelled"):
        abort(404 if route["kind"] != "markers" else 403)
    s = live.settings(e)
    r = play.rules(e)
    if request.form.get("show") in play.SHOW:
        r["show"] = request.form["show"]
    if request.form.get("ties") in play.TIES:
        r["ties"] = request.form["ties"]
    s["markers"] = r
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    flash("Marker rules saved.")
    return redirect(url_for("events.event", eid=eid) + "#scoring")
