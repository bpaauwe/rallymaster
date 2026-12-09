"""The Checkpoints page of a TSD route (1.3.0): each out point and checkpoint with its kind, the message a
team's phone shows when the car passes it, and its position, for a TSD event timed by Car Rallys.

Saving writes a new version of the route text: the kind as the general field's words (tsd.set_cp_kind),
and the position and message as the fields after general. Off-course checkpoints are lines like any other
(` | Mill Rd | | | | CP off course`), typed in the editor; here they get their message and position.
"""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import auth
import db
import drive
import measuring
import routeinfo
import tsd
from drive_positions import editable, new_version

bp = Blueprint("tsd_checkpoints", __name__)


def set_cells(body, kind, changes):
    """`body` with fields of TSD lines changed: changes = {line: {"general", "where", "message"}} (any of
    them; a value of None leaves the field). The rest of each line keeps its spacing."""
    out = body.split("\n")
    for n, values in changes.items():
        if not 1 <= n <= len(out):
            continue
        raw = out[n - 1].rstrip()
        cells = raw.split("|")
        head = cells[0].strip().upper()
        if head == "NOTE" or len(cells) < 2:
            continue
        base = 1 if head == "OUTPOINT" else 0
        at = {"general": 5 + base, "where": 6 + base, "message": 7 + base}
        for name, value in values.items():
            if value is None:
                continue
            i = at[name]
            if len(cells) <= i and not cells[-1].endswith(" "):
                cells[-1] += " "
            while len(cells) <= i:
                cells.append("  ")
            cells[i] = " " + value.replace("|", "/").strip() + (" " if i < len(cells) - 1 else "")
        while len(cells) > 2 and not cells[-1].strip():
            cells.pop()
        out[n - 1] = "|".join(cells).rstrip()
    return "\n".join(out)


@bp.route("/routes/<int:rid>/checkpoints", methods=["GET", "POST"])
@auth.login_required
def page(rid):
    route = editable(rid, ("tsd",))
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    _, body = routeinfo.split_header(cur["text"])
    controls = measuring.checkpoints(cur["text"])
    if request.method == "POST":
        if request.form.get("version", type=int) != cur["id"]:
            flash("The route was saved somewhere else while you were here, so nothing was saved. Here it is as it is now.")
            return redirect(url_for("tsd_checkpoints.page", rid=rid))
        changes, problems = {}, []
        for c in controls:
            n, f = c["line"], {}
            kind = request.form.get(f"kind_{n}")
            if c["kind"] != "outpoint" and kind in tsd.CP_KINDS and kind != c["kind"]:
                f["general"] = tsd.set_cp_kind(c["general"], kind)
            msg = (request.form.get(f"msg_{n}") or "").strip()
            if f"msg_{n}" in request.form and msg != c["message"]:
                f["message"] = msg
            if f"lat_{n}" not in request.form and f"lon_{n}" not in request.form:    # not on the form: as it is
                if f:
                    changes[n] = f
                continue
            lat, lon = (request.form.get(f"lat_{n}") or "").strip(), (request.form.get(f"lon_{n}") or "").strip()
            where = ""
            if lat or lon:
                p = drive.parse_where(f"{lat},{lon}")
                if p is None:
                    problems.append(f"{c['n']}: '{lat}, {lon}' isn't a position, so it wasn't changed.")
                    where = None
                else:
                    where = drive.fmt_where(*p)
            old = drive.fmt_where(*c["where"]) if c["where"] else ""
            if where is not None and where != old:
                f["where"] = where
            if f:
                changes[n] = f
        for p in problems:
            flash(p)
        if not changes:
            flash("Nothing was changed.")
            return redirect(url_for("tsd_checkpoints.page", rid=rid))
        text = routeinfo.compose(route["kind"], route["name"], set_cells(body, "tsd", changes))
        number = new_version(route, text, f"Checkpoints: {len(changes)} changed", g.user["id"])
        flash(f"Saved as version {number}.")
        return redirect(url_for("tsd_checkpoints.page", rid=rid))
    return render_template("tsd_checkpoints.html", route=route, version=cur, controls=controls,
                           kinds=tsd.CP_KIND_NAMES, n_placed=sum(1 for c in controls if c["where"]))
