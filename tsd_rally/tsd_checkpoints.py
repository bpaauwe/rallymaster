"""The Checkpoints page of a TSD route (1.3.0): each out point and checkpoint, for a TSD event timed by Car
Rallys, edited like the stop editors' stops, on a phone at the place or on a computer:

  /routes/<rid>/checkpoints               the list, and a map of them all
  /routes/<rid>/checkpoints/<line>        one: its kind, the message a team's phone shows when the car passes
                                          it, its position (captured, typed, or placed on the map), an adjusted
                                          pin, how close counts (radius) and the direction of travel
  /routes/<rid>/checkpoints/save   POST   Save version (every change as one new version) or Discard

Each Save keeps a change as a draft (tsd_cp_drafts), shared by the route's editors, so a day at the places
is one version. Save version writes them into the route text: the kind as the general field's words
(tsd.set_cp_kind), the message, and the position field (tsd.fmt_position: `lat,lon r=150ft dir=45
pin=lat,lon`). Off-course checkpoints are lines like any other (` | Mill Rd | | | | CP off course`), typed in
the editor; here they get their message and position. A NEXTMIN in a line's pause field is an out point too.
"""
import json

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import measuring
import routeinfo
import stop_editor
import tsd
import units
from drive_positions import editable, new_version

bp = Blueprint("tsd_checkpoints", __name__)

DEFAULT_RADIUS_FT = 200            # the phones' own radius (tsd-run.js R_M, 60 m)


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


def _drafts(route):
    """{line: values} for the route's drafts made on its current version. Drafts made on an older version are
    dropped: the lines may have moved."""
    rows = db.all("SELECT * FROM tsd_cp_drafts WHERE route_id = ?", route["id"])
    stale = [r for r in rows if r["base_version_id"] != route["current_version_id"]]
    if stale:
        db.run("DELETE FROM tsd_cp_drafts WHERE route_id = ? AND base_version_id != ?", route["id"], route["current_version_id"])
        flash(f"{len(stale)} unsaved checkpoint change{'s' if len(stale) != 1 else ''} were made on an older version of "
              "the course, so they were dropped.")
    return {r["line"]: json.loads(r["values_json"]) for r in rows if r["base_version_id"] == route["current_version_id"]}


def _values(c):
    """A control's editable values as the route text has them."""
    cap, pin = c["captured"], c["pin"]
    return {"kind": c["kind"], "message": c["message"],
            "lat": cap[0] if cap else None, "lon": cap[1] if cap else None,
            "adj_lat": pin[0] if pin else None, "adj_lon": pin[1] if pin else None,
            "radius_ft": c["radius_ft"], "direction": c["direction"],
            "accuracy_m": None, "spread_m": None, "samples": None}


def controls_now(route):
    """The route's out points and checkpoints with any drafts applied: [{..., v (values), draft (bool),
    where (the point that counts: the pin, else the position)}]."""
    text = db.one("SELECT text FROM route_versions WHERE id = ?", route["current_version_id"])["text"]
    drafts = _drafts(route)
    out = []
    for c in measuring.checkpoints(text):
        v = drafts.get(c["line"]) or _values(c)
        aim = ((v["adj_lat"], v["adj_lon"]) if v.get("adj_lat") is not None else
               (v["lat"], v["lon"]) if v.get("lat") is not None else None)
        out.append(dict(c, v=v, draft=c["line"] in drafts, aim=list(aim) if aim else None))
    return out


def _meta(c):
    v, bits = c["v"], []
    if c["kind"] == "outpoint":
        bits.append(f"{c['richta']} ({c['out']})")
    else:
        bits.append(tsd.CP_KIND_NAMES.get(v["kind"], ""))
    if c["aim"] is None:
        bits.append("no position yet")
    else:
        if v.get("adj_lat") is not None:
            bits.append("pin adjusted")
        if v.get("radius_ft") and v["radius_ft"] != DEFAULT_RADIUS_FT:
            bits.append(f"{v['radius_ft']} ft")
        if v.get("direction") is not None:
            bits.append(f"heading {compass(v['direction'])}")
    return " · ".join(b for b in bits if b)


def compass(deg):
    return ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"][int((deg % 360 + 22.5) // 45) % 8]


def _page(route, cs, sel=None, form=None, errors=(), status=200):
    nxt = None
    if sel is not None:
        i = next(i for i, c in enumerate(cs) if c["line"] == sel["line"])
        nxt = cs[i + 1]["line"] if i + 1 < len(cs) else None
        v = sel["v"]
        p = {k: v.get(k) for k in ("lat", "lon", "adj_lat", "adj_lon", "accuracy_m", "spread_m", "samples")}
        p["note"] = ""
        if form is not None:
            d = {"radius_ft": form.get("radius_ft") or DEFAULT_RADIUS_FT, "dir_mode": form.get("dir_mode") or "any",
                 "direction": form.get("direction", ""), "kind": form.get("kind") or v["kind"], "message": form.get("message", "")}
        else:
            d = {"radius_ft": v.get("radius_ft") or DEFAULT_RADIUS_FT,
                 "dir_mode": "set" if v.get("direction") is not None else "any",
                 "direction": f"{v['direction']:g}" if v.get("direction") is not None else "",
                 "kind": v["kind"], "message": v.get("message") or ""}
        sel = dict(sel, p=p, d=d, idx=i + 1, total=len(cs), row={"ref": None})
    n_drafts = sum(1 for c in cs if c["draft"])
    return render_template("tsd_checkpoints.html", route=route, cs=cs, sel=sel, form=form, errors=list(errors),
                           next_line=nxt, n_drafts=n_drafts, kinds=tsd.CP_KIND_NAMES, meta=_meta,
                           n_placed=sum(1 for c in cs if c["aim"]), radius_range=tsd.RADIUS_FT,
                           default_radius=DEFAULT_RADIUS_FT, phone_qr=_qr(route),
                           fmt=units.fmt_distance,
                           others=[{"tag": c["n"], "kind": c["kind"], "aim": c["aim"]} for c in cs
                                   if c["aim"] and (sel is None or c["line"] != sel["line"])]), status


def _qr(route):
    """A QR code to open this page on a phone, shown on a computer."""
    import live
    import qr
    url = live.public_base() + url_for("tsd_checkpoints.page", rid=route["id"])
    return {"svg": qr.svg(url, "QR code to open the Checkpoints page on a phone")}


@bp.route("/routes/<int:rid>/checkpoints")
@auth.login_required
def page(rid):
    route = editable(rid, ("tsd",))
    return _page(route, controls_now(route))


@bp.route("/routes/<int:rid>/checkpoints/<int:line>", methods=["GET", "POST"])
@auth.login_required
def control(rid, line):
    """One out point or checkpoint; POST saves it as a draft (or drops its draft: action=revert)."""
    route = editable(rid, ("tsd",))
    cs = controls_now(route)
    c = next((x for x in cs if x["line"] == line), None)
    if c is None:
        abort(404)
    if request.method == "GET":
        return _page(route, cs, sel=c)
    f = request.form
    if f.get("action") == "revert":
        db.run("DELETE FROM tsd_cp_drafts WHERE route_id = ? AND line = ?", rid, line)
        flash(f"{c['n']} is back as the course has it.")
        return redirect(url_for("tsd_checkpoints.control", rid=rid, line=line))
    values, problems = dict(c["v"]), []
    if c["kind"] != "outpoint":
        values["kind"] = f.get("kind") if f.get("kind") in tsd.CP_KINDS else c["v"]["kind"]
    values["message"] = " ".join((f.get("message") or "").replace("|", "/").split())[:300]
    raw = (f.get("radius_ft") or "").strip()
    try:
        ft = int(round(float(raw))) if raw else DEFAULT_RADIUS_FT
        if not tsd.RADIUS_FT[0] <= ft <= tsd.RADIUS_FT[1]:
            raise ValueError
        values["radius_ft"] = None if ft == DEFAULT_RADIUS_FT else ft
    except ValueError:
        problems.append(f"The radius must be {tsd.RADIUS_FT[0]} to {tsd.RADIUS_FT[1]} ft.")
    values["direction"] = None
    if f.get("dir_mode") in ("set", "travel"):
        try:
            d = float((f.get("direction") or "").strip())
            if not 0 <= d <= 360:
                raise ValueError
            values["direction"] = round(d % 360, 1)
        except ValueError:
            problems.append("Set the direction (0 to 359 degrees from north, or drag the arrow), or choose Any.")
    pos = {}
    form = stop_editor.read_position(f, pos, problems)
    for k in ("lat", "lon", "adj_lat", "adj_lon", "accuracy_m", "spread_m", "samples"):
        values[k] = pos.get(k)
    if problems:
        for p in problems:
            flash(p)
        return _page(route, cs, sel=c, form=form, errors=problems, status=400)
    keys = ("kind", "message", "lat", "lon", "adj_lat", "adj_lon", "radius_ft", "direction")
    if all(values.get(k) == _values(c).get(k) for k in keys):
        db.run("DELETE FROM tsd_cp_drafts WHERE route_id = ? AND line = ?", rid, line)     # as the route has it
    else:
        db.run("INSERT INTO tsd_cp_drafts (route_id, line, base_version_id, values_json, updated_by, updated_at) "
               "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (route_id, line) DO UPDATE SET base_version_id = excluded.base_version_id, "
               "values_json = excluded.values_json, updated_by = excluded.updated_by, updated_at = excluded.updated_at",
               rid, line, route["current_version_id"], json.dumps(values), g.user["id"], db.now())
    note = "" if values["lat"] is not None or values["adj_lat"] is not None else " It still needs a position before the event."
    flash(f"Saved {c['n']} as a change. Save version when you're done.{note}")
    if f.get("then") == "next":
        later = [x["line"] for x in cs if x["line"] > line]
        if later:
            return redirect(url_for("tsd_checkpoints.control", rid=rid, line=later[0]))
    return redirect(url_for("tsd_checkpoints.page", rid=rid) + f"#cp{line}")


def _where_text(v):
    where = (v["lat"], v["lon"]) if v.get("lat") is not None else None
    pin = (v["adj_lat"], v["adj_lon"]) if v.get("adj_lat") is not None else None
    return tsd.fmt_position(where=where, pin=pin, radius_ft=v.get("radius_ft"), direction=v.get("direction"))


@bp.route("/routes/<int:rid>/checkpoints/save", methods=["POST"])
@auth.login_required
def save(rid):
    """Save version: every draft as one new version of the route. Or Discard them."""
    route = editable(rid, ("tsd",))
    back = redirect(url_for("tsd_checkpoints.page", rid=rid))
    if request.form.get("action") == "discard":
        db.run("DELETE FROM tsd_cp_drafts WHERE route_id = ?", rid)
        flash("The unsaved checkpoint changes were discarded.")
        return back
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    drafts = _drafts(route)
    if not drafts:
        flash("Nothing to save.")
        return back
    known = {c["line"]: c for c in measuring.checkpoints(cur["text"])}
    changes = {}
    for line, v in drafts.items():
        c = known.get(line)
        if c is None:
            continue
        f = {"where": _where_text(v), "message": v.get("message") or ""}
        if c["kind"] != "outpoint" and v.get("kind") in tsd.CP_KINDS and v["kind"] != c["kind"]:
            f["general"] = tsd.set_cp_kind(c["general"], v["kind"])
        changes[line] = f
    _, body = routeinfo.split_header(cur["text"])
    text = routeinfo.compose(route["kind"], route["name"], set_cells(body, "tsd", changes))
    number = new_version(route, text, f"Checkpoints: {len(changes)} changed", g.user["id"])
    db.run("DELETE FROM tsd_cp_drafts WHERE route_id = ?", rid)
    flash(f"Saved as version {number}.")
    return back
