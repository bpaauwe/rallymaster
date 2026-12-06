"""Positions for a group drive's instructions, and the route's line (design: docs/design/live-events.md,
Phase 7).

A position is the optional fourth field of a [ROUTE] line, `mileage | instruction | label | where`,
so it lives in the route text: it survives edits, copies and files, and the sheets never print it.
The Positions page (/routes/<id>/positions) lists the instructions beside a map, to place or move
a pin for each; Save version writes them into the text as one new version. A measuring drive
(Measure mode, the next step) fills them in from the phone, and keeps its GPS track as the route's
line, stored here per route (route_tracks).
"""
import json
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import drive
import perms
import routeinfo
import tsd

bp = Blueprint("drive_positions", __name__)

KINDS = ("drive",)                     # drive mode is for group drives (photo rallies and poker runs later)


def editable(rid):
    from library import get_route
    route = get_route(rid)
    if not perms.can_edit_route(route, g.user):
        abort(403)
    if route["kind"] not in KINDS:
        abort(404)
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
    for s in sections:
        for r in s.rows:
            out.append({"line": r.line_no, "num": None if r.is_note else r.num, "note": r.is_note,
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
            parts[0] = mileage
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
