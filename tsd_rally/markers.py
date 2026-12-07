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


def warnings(route, rows):
    """[(key or None, text)]: markers a car can find together, and off-course markers a pre-run
    found in an event using this route."""
    import markers_play as play
    items = [{"key": r["key"], "name": r["stop"].text or r["key"], "lat": r["ref"][0], "lon": r["ref"][1],
              "radius_m": r["stop"].radius_m if r["stop"].radius_m is not None else fmt.MARKER_RADIUS_M,
              "direction": r["stop"].direction} for r in rows if r["stop"] is not None and r["ref"] is not None]
    out = [((a["key"], b["key"]), play.overlap_text(a, b)) for a, b in play.overlaps(items)]
    eids = [x["id"] for x in db.all("SELECT e.id FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                                     "WHERE v.route_id = ? AND e.status IN ('open', 'active')", route["id"])]
    out += [((w["key"],), play.prerun_text(w)) for w in play.prerun_traps(eids)]
    return out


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
    warns = warnings(route, rows)
    n_on = sum(1 for r in rows if (r["stop"].points or 0) > 0)
    n_off = sum(1 for r in rows if (r["stop"].points or 0) < 0)
    return render_template("markers.html", route=route, rows=rows, sel=sel, form=form, v=v, errors=list(errors),
                           next_key=nxt, n_drafts=stopstore.n_drafts(rid), noun="markers", n_on=n_on, n_off=n_off,
                           phone_qr=stop_editor.editor_qr(rid), editor_kind="markers", warns=warns,
                           sel_warns=[t for keys, t in warns if sel and sel["key"] in keys], KINDS=KINDS, radius_range=RADIUS_FT,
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
    if "near" in f:
        stop_editor.apply_near(route, row["key"], f.get("near"), values, problems)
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
    return {"warns": [play.overlap_text(a, b) for a, b in play.event_overlaps(e)] +
                     [play.prerun_text(w) for w in play.prerun_traps([e["id"]])],"r": play.rules(e), "shows": play.SHOW, "ties": play.TIES,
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


# ---------------------------------------------------------------- the event: by hand, and results

def _label(t):
    return f"Car {t['car_no']}" if t["car_no"] is not None else t["name"]


def markers_event(eid, edit=False):
    import live
    e, route = live.organizer_event(eid, edit=edit)
    if route["kind"] != "markers":
        abort(404)
    return e, route


@bp.route("/events/<int:eid>/markers/team/<int:tid>", methods=["GET", "POST"])
@auth.login_required
def team_markers(eid, tid):
    """An organizer's view of one team's markers: found (how, and any reason), not found (with what
    its track shows), removed. Award markers by hand, or remove one found by mistake, with a reason."""
    import checkins_auto
    import live
    import markers_play as play
    e, _ = markers_event(eid, edit=True)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", tid, eid)
    if team is None:
        abort(404)
    st = stages_status(e)
    can_change = st == "active" or (st == "open" and team["prerun"])
    came = "results" if request.values.get("from") == "results" else "board"
    here = url_for("markers.team_markers", eid=eid, tid=tid, **({"from": "results"} if came == "results" else {}))
    if request.method == "POST":
        if not can_change:
            abort(403)
        reason = " ".join((request.form.get("reason") or "").split())[:160]
        keys = {s.key.upper() for s in play.marker_stops(e)}
        if request.form.get("action") == "remove":
            key = (request.form.get("key") or "").upper()
            if key not in keys:
                abort(400)
            if not reason:
                flash("Give a reason for removing it: it's kept with the team's results.")
            elif play.remove(e, team, key, g.user["id"], reason):
                flash(f"Removed {key} from {_label(team)}.")
            return redirect(here)
        ticked = [k.upper() for k in request.form.getlist("stop") if k.upper() in keys]
        if not ticked:
            flash("Tick the markers to award.")
        elif not reason:
            flash("Give a reason: it's kept with each marker and shown on the board.")
        else:
            n = sum(1 for k in ticked if play.award_by_hand(e, team, k, g.user["id"], reason))
            flash(f"Awarded {_label(team)} {n} marker{'s' if n != 1 else ''}.")
        return redirect(here)
    have = {a["stop_key"]: a for a in db.all("SELECT a.*, c.source, c.note, u.name AS by_name FROM awards a "
                                              "JOIN checkins c ON c.id = a.checkin_id LEFT JOIN users u ON u.id = c.recorded_by "
                                              "WHERE a.team_id = ?", tid)}
    gone = play.removals(tid)
    where = {x.key: x for x in checkins_auto.auto_stops(e) if x.kind == "marker"}
    u = live.units_of(e)
    rows = []
    for s in play.marker_stops(e):
        k = s.key.upper()
        a = have.get(k)
        pts = s.points if s.points is not None else fmt.MARKER_POINTS
        ev = None
        if a is None and k in where:
            d = checkins_auto.evidence(tid, where[k].lat, where[k].lon)
            ev = "no positions nearby" if d is None else f"track passed {units.fmt_distance(d, u)} away"
        r = gone.get(k)
        rows.append({"stop": s, "key": k, "points": play._num(a["points"]) if a else pts, "kind": kind_of(pts), "found": a is not None,
                     "how": ("by hand" + (f" ({a['by_name']})" if a["by_name"] else "") if a["source"] == "staff" else "passed it") if a else "",
                     "note": (a["note"] or "").removeprefix("by hand: ") if a and a["source"] == "staff" else "",
                     "evidence": ev, "removed": r, "direction": s.direction})
    total = sum(r["points"] for r in rows if r["found"])
    back = (url_for("photo.results", eid=eid), "results") if came == "results" else (url_for("board.board", eid=eid), "live board")
    return render_template("markers_team.html", e=e, team=team, rows=rows, total=total, can_change=can_change, back=back,
                           compass=compass, signed=_signed)


def _signed(p):
    p = int(p) if float(p).is_integer() else p
    return f"+{p}" if p > 0 else f"−{-p}" if p < 0 else "0"


def results_view(e, route):
    """A course marker rally's results for organizers and helpers (photo.results hands them here)."""
    import markers_play as play
    import perms
    d = play.standings(e)
    return render_template("markers_results.html", e=e, d=d, rep=play.trap_report(e, d), stage=stages_status(e),
                           can_edit=perms.can_edit_event(e, g.user) and stages_status(e) in ("open", "active"),
                           signed=_signed, n_on=sum(1 for s in d["markers"] if (s.points or 0) > 0))


def results_csv(e):
    import csv
    import io

    import markers_play as play
    import routeinfo
    from flask import Response
    d = play.standings(e)
    keys = [s.key.upper() for s in d["markers"]]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Place", "Car", "Team", "Total", "On course", "Off course", "Message only"] +
               [f"{k} {s.text}".strip() for k, s in zip(keys, d["markers"])])
    for r in d["rows"]:
        w.writerow([r["place_label"], r["team"]["car_no"] or "", r["team"]["name"], r["total"], r["on"], r["off"], r["msg"]] +
                   [r["found"].get(k, "") for k in keys])
    name = routeinfo.file_name(e["title"], "_results.csv")
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def team_results(team, e):
    import markers_play as play
    d = play.standings(e)
    return render_template("play/markers_results.html", team=team, e=e, d=d, signed=_signed,
                           mine=next((r for r in d["rows"] if r["team"]["id"] == team["id"]), None),
                           found=play.found(e, team))
