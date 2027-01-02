"""Positions for a group drive's instructions, and the route's line (design: docs/design/live-events.md,
Phase 7).

A position is the optional fourth field of a [ROUTE] line, `mileage | instruction | label | where`,
so it lives in the route text: it survives edits, copies and files, and the sheets never print it.
The Positions page (/routes/<id>/positions) lists the instructions beside a map, to place or move
a pin for each; Save version writes them into the text as one new version. Drive & Measure
(/routes/<id>/measure, on a phone) is a measuring drive: Here at each instruction records where it
is and its mileage from the phone's GPS trip meter, replacing the typed mileage, and the drive's
track is kept as the route's line (route_tracks).
"""
import json
import os
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import drive
import perms
import positions
import routeinfo
import tsd

bp = Blueprint("drive_positions", __name__)

KINDS = ("drive",)                     # drive mode is for group drives (photo rallies and poker runs later)


def editable(rid, kinds=KINDS):
    from library import get_route
    route = get_route(rid)
    if not perms.can_edit_route(route, g.user):
        abort(403)
    if route["kind"] not in kinds:
        abort(404)
    if route["event_id"] is not None:
        # an event's own copy: its mileages and positions are its source's route (course.py)
        from flask import flash, redirect, url_for
        from werkzeug.exceptions import HTTPException
        flash("This is an event's copy: its mileages and instruction positions come from the route it was made "
              "from. Measure that route, and the event is offered the new route.")
        raise HTTPException(response=redirect(url_for("library.route_page", rid=rid)))
    return route


def plain(text):
    """An instruction as read or listed: no **markup**, line breaks as spaces."""
    return re.sub(r"\s+", " ", re.sub(r"\*+", "", (text or "").replace("\\n", " "))).strip()


def rows(kind, body):
    """The [ROUTE] lines of a route body: [{"line", "num", "mileage", "text", "note", "where"}], where
    `line` is the line number in `body` and num the instruction's RI number (None for a NOTE)."""
    sections, _, _ = drive.parse_route(body, kind)
    tsd.number_rows(sections)
    out = []
    for si, s in enumerate(x for x in sections if x.kind == "route"):
        for ri, r in enumerate(s.rows):
            out.append({"line": r.line_no, "num": None if r.is_note else r.num, "note": r.is_note,
                        "restart": si > 0 and ri == 0,          # a later [ROUTE] section starts again from zero
                        "mileage": r.mileage_raw or ("" if r.mileage is None else f"{r.mileage:.2f}"),
                        "text": plain(r.instruction), "where": list(r.where) if r.where else None})
    return out


def set_fields(body, changes):
    """`body` with line `n`'s fourth field set to changes[n] ('lat,lon' or '' to clear); line `n`'s
    mileage set too when changes[n] is a (where, mileage) pair. Lines not named are untouched."""
    lines = body.split("\n")
    for n, value in changes.items():
        where, mileage = value if isinstance(value, tuple) else (value, None)
        if not 1 <= n <= len(lines):
            continue
        raw = lines[n - 1].strip()
        parts = [p.strip() for p in raw.split("|")] if "|" in raw else ["", raw]
        parts += [""] * (4 - len(parts))
        parts[3] = where
        if mileage is not None and parts[0].upper() != "NOTE":
            parts[0] = ("@" if parts[0].startswith("@") else "") + mileage     # @: rally master only, kept
        while len(parts) > 2 and not parts[-1]:
            parts.pop()
        lines[n - 1] = " | ".join(parts).strip()
    return "\n".join(lines)


def new_version(route, text, note, user_id):
    """Save `text` as the route's next version (its stops carried forward). Returns the number."""
    import positions
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", route["id"])["n"] + 1
    stamp = db.now()
    vid = db.insert("route_versions", route_id=route["id"], number=number, text=text, extra_info=cur["extra_info"],
                    note=note, created_by=user_id, created_at=stamp, **routeinfo.stats(route["kind"], text))
    positions.copy_forward(cur["id"], vid)
    db.update("routes", "id = ?", [route["id"]], current_version_id=vid, updated_at=stamp)
    return number


# ---------------------------------------------------------------- the route's line

def track_of(route_id):
    """The route's line: [[lat, lon], ...] from its last measuring drive, or None."""
    t = db.one("SELECT points_json FROM route_tracks WHERE route_id = ?", route_id)
    if t is None:
        return None
    try:
        pts = json.loads(t["points_json"])
    except (TypeError, ValueError):
        return None
    return pts if isinstance(pts, list) and len(pts) >= 2 else None


def save_track(route_id, version_id, points, user_id):
    """Keep a measuring drive's track as the route's line, simplified to about one point every 30 m."""
    import checkins_auto
    pts, last = [], None
    for lat, lon in points:
        if last is None or checkins_auto.distance_m(last[0], last[1], lat, lon) >= 30:
            pts.append([round(lat, 6), round(lon, 6)])
            last = (lat, lon)
    if points and pts and pts[-1] != [round(points[-1][0], 6), round(points[-1][1], 6)]:
        pts.append([round(points[-1][0], 6), round(points[-1][1], 6)])
    length = sum(checkins_auto.distance_m(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:]))
    db.run("INSERT INTO route_tracks (route_id, version_id, points_json, length_m, recorded_by, recorded_at) "
           "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(route_id) DO UPDATE SET version_id = excluded.version_id, "
           "points_json = excluded.points_json, length_m = excluded.length_m, recorded_by = excluded.recorded_by, "
           "recorded_at = excluded.recorded_at", route_id, version_id, json.dumps(pts), length, user_id, db.now())
    return pts


# ---------------------------------------------------------------- the Positions page

@bp.route("/routes/<int:rid>/positions", methods=["GET", "POST"])
@auth.login_required
def page(rid):
    route = editable(rid)
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    meta, body = routeinfo.split_header(cur["text"])
    if request.method == "POST":
        if request.form.get("version", type=int) != cur["id"]:
            flash("The route was saved somewhere else while you were placing pins, so nothing was saved. "
                  "Here it is as it is now: place them again.")
            return redirect(url_for("drive_positions.page", rid=rid))
        try:
            got = json.loads(request.form.get("positions") or "{}")
        except ValueError:
            abort(400)
        known = {r["line"]: r for r in rows(route["kind"], body)}
        changes = {}
        for k, v in (got.items() if isinstance(got, dict) else []):
            try:
                n = int(k)
            except ValueError:
                continue
            if n not in known:
                continue
            if v in (None, ""):
                where = ""
            else:
                p = drive.parse_where(str(v))
                if p is None:
                    continue
                where = drive.fmt_where(*p)
            old = drive.fmt_where(*known[n]["where"]) if known[n]["where"] else ""
            if where != old:
                changes[n] = where
        if not changes:
            flash("There were no changes to save.")
            return redirect(url_for("drive_positions.page", rid=rid))
        text = routeinfo.compose(route["kind"], route["name"], set_fields(body, changes))
        number = new_version(route, text, f"Positions: {len(changes)} instruction{'s' if len(changes) != 1 else ''}",
                             g.user["id"])
        flash(f"Saved as version {number}.")
        return redirect(url_for("drive_positions.page", rid=rid))
    rs = rows(route["kind"], body)
    return render_template("positions.html", route=route, version=cur, rows=rs, track=track_of(rid),
                           n_placed=sum(1 for r in rs if r["where"]))


# ---------------------------------------------------------------- Drive & Measure

MAX_TRACK_POINTS = 20000               # a long day's drive at one point every 5 m or so


@bp.route("/routes/<int:rid>/measure/photo", methods=["POST"])
@auth.login_required
def measure_photo(rid):
    """A photo spot's photo from Drive & Measure's held capture, uploaded just before the drive is saved
    (the drive then names it). Stored like the Photo spots page's photos, by content."""
    from flask import jsonify

    import measuring
    route = editable(rid, measuring.KINDS)
    if route["kind"] != "photo":
        abort(404)
    upload = request.files.get("photo")
    if upload is None:
        return jsonify(ok=False, error="No photo."), 400
    try:
        name = positions.save_photo(upload.read())
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True, name=name)


def _plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _road_changes(route, data, ls, body):
    """What a measuring drive changed besides mileages and positions (measuring.edit_body): lines and stops
    added on the road, lines deleted, TSD speeds changed, and trip meter resets. Returns a dict, or an
    error message."""
    import measuring
    kind = route["kind"]
    known = {x["line"]: x for x in ls}
    out = {"adds": [], "deletes": set(), "speeds": {}, "sections": set(), "labels": {}, "stops": [], "said": [],
           "any": False}

    def mileage_of(v):
        if v is None:
            return None
        try:
            m = float(v)
        except (TypeError, ValueError):
            return None
        return round(m, 3) if 0 <= m < 10000 else None

    def line_ref(v):
        try:
            n = int(v)
        except (TypeError, ValueError):
            return None
        return n if n in known else None

    for n in data.get("deletes") or []:
        n = line_ref(n)
        if n is None:
            continue
        if known[n].get("anchors"):
            return "A stop is placed from one of the deleted instructions: move the stop first, on the route's stops page."
        out["deletes"].add(n)
    if kind == "tsd":
        for k, v in (data.get("speeds") or {}).items():
            n = line_ref(k)
            try:
                sp = float(v)
            except (TypeError, ValueError):
                continue
            if n is not None and 0 < sp < 200 and not known[n]["nomile"]:
                out["speeds"][n] = "%g" % round(sp, 1)
    adds = [a for a in (data.get("adds") or [])[:200] if isinstance(a, dict)]
    by_id = {}
    stop_kind = measuring.STOP_KINDS.get(kind)
    wanted = [stop_kind for a in adds if a.get("kind") == "stop" and stop_kind]
    keys = iter(measuring.stop_keys(route, wanted)) if wanted else iter(())
    lines_added = cps = 0
    for a in adds:
        what = a.get("kind")
        p = drive.parse_where(str(a.get("where") or ""))
        where = drive.fmt_where(*p) if p else None
        mi = mileage_of(a.get("mileage"))
        ref = {"after": line_ref(a.get("after")), "before": line_ref(a.get("before"))}
        if what == "stop":
            if not stop_kind or p is None:
                continue
            key = next(keys)
            place = "" if mi is None else f"{mi:.3f}"
            anchor = a.get("anchor") or {}
            if a.get("restarted") and mi is not None:           # after a reset: placed from the line before it
                off = mileage_of(a.get("anchor_off"))       # miles driven from that line to the stop
                target = line_ref(anchor.get("line")) if anchor.get("line") is not None else None
                add_target = by_id.get(str(anchor.get("add") or ""))
                if off is not None and (target or add_target):
                    if target:
                        lab = measuring.label_of(body.split("\n")[target - 1], kind)
                        if not lab:
                            lab = out["labels"].get(target) or key
                            out["labels"][target] = lab
                    else:
                        lab = add_target.setdefault("label", key)
                    place = f"@{lab} +{off:.3f}"
                else:
                    place = ""
            out["stops"].append({"key": key, "kind": stop_kind, "place": place, "title": measuring.clean(a.get("title")),
                                 "note": measuring.clean(a.get("note"), 500), "lat": round(p[0], 7), "lon": round(p[1], 7),
                                 "acc": mileage_of(a.get("acc")), "dir": a.get("dir") if isinstance(a.get("dir"), (int, float)) else None})
            continue
        if what == "cp" and kind != "tsd":
            continue
        if what not in ("line", "cp"):
            continue
        if what == "line" and not measuring.clean(a.get("instruction")):
            continue
        sp = None
        if kind == "tsd" and what == "line" and a.get("speed") not in (None, ""):
            try:
                v = float(a["speed"])
                sp = "%g" % round(v, 1) if 0 < v < 200 else None
            except (TypeError, ValueError):
                sp = None
        item = dict(ref, kind=what, mileage=mi, where=where, instruction=a.get("instruction"), speed=sp, note=a.get("note"),
                    section=bool(a.get("section")) and kind != "tsd")
        by_id[str(a.get("id") or "")] = item
        out["adds"].append(item)
        if what == "cp":
            cps += 1
        else:
            lines_added += 1
    for item in out["adds"]:
        item["text"] = measuring.new_line(kind, item, item.get("label"))
    if kind != "tsd":
        for n in data.get("sections") or []:
            n = line_ref(n)
            if n is not None and not known[n]["restart"]:
                out["sections"].add(n)
        if any(a["section"] for a in out["adds"]) or out["sections"]:
            out["said"].append(_plural(len(out["sections"]) + sum(a["section"] for a in out["adds"]), "trip meter reset"))
    if lines_added:
        out["said"].append(_plural(lines_added, "instruction") + " added")
    if cps:
        out["said"].append(_plural(cps, "checkpoint") + " added")
    if out["stops"]:
        out["said"].append(_plural(len(out["stops"]), "stop") + " added")
    if out["deletes"]:
        out["said"].append(_plural(len(out["deletes"]), "line") + " deleted")
    if out["speeds"]:
        out["said"].append(_plural(len(out["speeds"]), "speed") + " changed")
    out["any"] = bool(out["said"])
    return out


@bp.route("/routes/<int:rid>/measure", methods=["GET", "POST"])
@auth.login_required
def measure(rid):
    """A measuring drive on a phone, for every route type but clue trails (measuring.py says what each
    collects). static/measure.js keeps the taps and the track on the phone until Save version, so it
    needs no signal on the road. The save is {"version", "taps": {key: {"where": "lat,lon", "mileage":
    1.234 | null, "acc", "dir", "samples"}}, "track": [[lat, lon]...], "from_start": whether it measured
    from the route's first line}; a key is L<line> for a route line or S:<KEY> for a stop. Measuring can
    start at any line (to measure part of the route, or a part again); only what's tapped changes."""
    from flask import jsonify

    import measuring
    route = editable(rid, measuring.KINDS)
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    meta, body = routeinfo.split_header(cur["text"])
    back = url_for("drive_positions.page", rid=rid) if route["kind"] == "drive" else url_for("library.route_page", rid=rid)
    if request.method == "GET":
        import live
        import qr
        url = live.public_base() + url_for("drive_positions.measure", rid=rid)
        walk, all_stops = measuring.items(route, cur["id"], cur["text"])
        return render_template("measure.html", route=route, version=cur, walk=walk, stops=all_stops, back=back,
                               qr_svg=qr.svg(url, "QR code to open Drive & Measure on a phone"))
    data = request.get_json(silent=True) or {}
    if data.get("version") != cur["id"]:
        return jsonify(ok=False, error="The route has been saved since you started measuring, so the instructions may "
                                       "have moved. Your measurements are still on this phone: Start again to measure "
                                       "the new version."), 409
    ls = measuring.lines(route["kind"], body)
    known = {x["line"]: x for x in ls}
    cur_stops = measuring.stops(route, cur["id"], cur["text"])
    measuring.mark_anchors(ls, cur_stops)
    stop_keys = {x["stop"] for x in cur_stops}
    changes, stop_taps, line_mileages = {}, {}, {}
    for k, v in (data.get("taps") or {}).items():
        if not isinstance(v, dict):
            continue
        p = drive.parse_where(str(v.get("where") or ""))
        if p is None:
            continue
        mileage = None
        if v.get("mileage") is not None:
            try:
                mileage = float(v["mileage"])
            except (TypeError, ValueError):
                continue
            if not 0 <= mileage < 10000:
                continue
        k = str(k)
        if k.startswith("S:"):
            key = k[2:].upper()
            if key not in stop_keys:
                continue
            t = {"lat": round(p[0], 7), "lon": round(p[1], 7), "mileage": mileage}
            photo = str(v.get("photo") or "")
            if re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", photo) and os.path.exists(os.path.join(positions.photo_dir(), photo)):
                t["photo"] = photo                  # uploaded first, to /measure/photo
            for name in ("acc", "dir", "samples", "spread"):
                try:
                    t[name] = float(v[name]) if v.get(name) is not None else None
                except (TypeError, ValueError):
                    t[name] = None
            if t["samples"] is not None:
                t["samples"] = int(t["samples"])
            stop_taps[key] = t
            continue
        try:
            n = int(k.lstrip("L"))
        except ValueError:
            continue
        line = known.get(n)
        if line is None:
            continue
        where = drive.fmt_where(*p) if line["pos"] else None
        mtext = None if line["note"] or line["nomile"] or mileage is None else f"{mileage:.3f}"
        if mtext is not None:
            line_mileages[n] = mileage
        if where is None and mtext is None:
            continue
        changes[n] = (where, mtext)
    road = _road_changes(route, data, ls, body)
    if isinstance(road, str):
        return jsonify(ok=False, error=road), 400
    if not changes and not stop_taps and not road["any"]:
        return jsonify(ok=False, error="Nothing was measured."), 400
    new_body = measuring.edit_body(measuring.set_fields(body, route["kind"], changes), route["kind"], road["adds"],
                                   road["deletes"], road["speeds"], road["sections"], road["labels"])
    text = routeinfo.compose(route["kind"], route["name"], new_body)
    if route["kind"] == "tsd":
        _, perrors = tsd.parse_input(routeinfo.split_header(text)[1])
    else:
        _, perrors = drive.parse_input(routeinfo.split_header(text)[1], route["kind"])
    parts = []
    if changes:
        parts.append(f"{len(changes)} line{'s' if len(changes) != 1 else ''}")
    if stop_taps:
        parts.append(f"{len(stop_taps)} stop{'s' if len(stop_taps) != 1 else ''}")
    parts += road["said"]
    what = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    number = new_version(route, text, f"Measured with Drive & Measure: {what}", g.user["id"])
    vid = db.one("SELECT current_version_id AS v FROM routes WHERE id = ?", rid)["v"]
    if stop_taps:
        measuring.save_stops(route, vid, stop_taps, ls, line_mileages)
    if road["stops"]:
        measuring.add_stops(vid, road["stops"])
    track = []
    for pt in (data.get("track") or [])[:MAX_TRACK_POINTS]:
        try:
            lat, lon = float(pt[0]), float(pt[1])
        except (TypeError, ValueError, IndexError):
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            track.append((lat, lon))
    # The drive becomes the route's line if it measured from the route's start, or if there's no line
    # yet: re-measuring a part of the route keeps the whole line from the last full drive.
    if len(track) >= 2 and (data.get("from_start") or track_of(rid) is None):
        save_track(rid, vid, track, g.user["id"])
    if data.get("from_start") and line_mileages:
        # a drive from the start that measured mileages: the route was measured today (this also clears
        # Map & Measure's estimate: mapmiles.estimated)
        db.update("routes", "id = ?", [rid], measured_on=perms.today())
    note = ""
    if route["kind"] == "tsd" and (road["any"] or any(m is not None for _, m in changes.values())):
        note = " The new mileages change the perfect times, out times and checkpoint times: check the rally master sheet before printing."
    flash(f"Saved as version {number}: {what} measured." + note + (" Check the route: " + perrors[0] if perrors else ""))
    return jsonify(ok=True, number=number, next=back)
