"""The route library: search, the route page, downloads, and the route editor.

See docs/design/route-management.md for the design. Permissions are in perms.py.
"""
import re
from datetime import date
from urllib.parse import urlencode

from flask import (Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request,
                   url_for)

import activity
import regions
import auth
import convert
import db
import kinds
import perms
import plans
import positions
import routeinfo
import sheet
import stops
import stopstore
import tsd
from examples import EXAMPLES

bp = Blueprint("library", __name__)

DIFFICULTIES = ("novice", "intermediate", "expert")
# Courses are private or public (docs/design/courses-and-events.md, phase 3); "public_after" is private
# until a date, then public. "club" (My club) is no longer offered: club sharing is on events.
VISIBILITIES = {"private": "Private", "public_after": "Public on a date", "public": "Public"}
PAGE_SIZE = 20
VISITOR_KINDS = ("drive",)  # the route types the library shows to visitors (not signed in)
LANDING_ROWS = 6          # routes listed on the start page before "Browse all routes"
FEATURED = 12             # featured routes in the start page's carousel
SHEET_MODES = {"participant": "Participant", "master": "Rally master", "measure": "Measure"}


# ---------------------------------------------------------------- loading

def get_route(rid):
    r = db.one("SELECT r.*, c.name AS club_name, c.slug AS club_slug, u.name AS owner_name, u.photo AS owner_photo "
               "FROM routes r LEFT JOIN clubs c ON c.id = r.owner_club_id JOIN users u ON u.id = r.owner_user_id "
               "WHERE r.id = ?", rid)
    if r is None:
        abort(404)
    return r


def viewable_route(rid):
    r = get_route(rid)
    if not perms.can_view_route(r, g.user):
        if g.user is None:
            flash("Sign in to see that course.")
            return None, redirect(url_for("auth.login", next=request.path))
        abort(404)       # don't confirm that a private route exists
    return r, None


def visible_text(route, text, vid=None):
    """The route text this user may see (routeinfo.for_viewer). With `vid`, the route's editors get
    that version's stops written in as a [STOPS] section (stopstore), as a route file has them."""
    full = perms.can_edit_route(route, g.user)
    text = routeinfo.for_viewer(text, full)
    return stopstore.with_section(text, vid) if full and vid is not None else text


def editable_route(rid):
    r = get_route(rid)
    if not perms.can_edit_route(r, g.user):
        abort(403)
    return r


def version_of(route, number=None):
    if number is None:
        v = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    else:
        v = db.one("SELECT * FROM route_versions WHERE route_id = ? AND number = ?", route["id"], number)
    if v is None:
        abort(404)
    return v


def visibility_label(r):
    if r["visibility"] == "public_after":
        if perms.is_public(r):
            return "Public"
        return f"Goes public on {r['public_after']}" if r["public_after"] else "Private until a date is set"
    return VISIBILITIES.get(r["visibility"], {"club": "My club"}.get(r["visibility"], r["visibility"]))


def area_text(r):
    """Towns · counties · area description, as typed."""
    return " · ".join(x for x in (r["area_towns"], r["area_counties"], r["area_note"]) if x)


def counts_text(kind, v):
    if kinds.is_drive_layout(kind):
        return f"{v['n_instructions']} instructions"
    bits = [f"{v['n_instructions']} instructions"]
    if v["n_checkpoints"]:
        bits.append(f"{v['n_checkpoints']} checkpoint" + ("s" if v["n_checkpoints"] != 1 else ""))
    if v["n_transit"]:
        bits.append(f"{v['n_transit']} transit zone" + ("s" if v["n_transit"] != 1 else ""))
    return " · ".join(bits)


# ---------------------------------------------------------------- search

@bp.route("/")
def index():
    # Older links into the editor were /?example=name and /?kind=drive. Only a link with nothing
    # but those is redirected: the library's own route type filter is "type".
    if request.args and set(request.args) <= {"example", "kind"}:
        return redirect(url_for("editor", **request.args))
    a = request.args
    where, args = [], []
    vis_sql, vis_args = perms.visible_sql(g.user)
    where.append(vis_sql)
    args += vis_args
    words = a.get("q", "").split()
    fields = ["r.name", "r.description", "r.author_name", "r.attribution_note", "r.area_towns", "r.area_counties",
              "r.area_note", "r.tags", "r.start_address", "r.end_address", "COALESCE(c.name, '')", "u.name", "entrant_text(v.text)"]
    for w in words[:8]:
        where.append("(" + " OR ".join(f"{f} LIKE ?" for f in fields) + ")")
        args += [f"%{w}%"] * len(fields)
    if a.get("area", "").strip():
        where.append("(r.area_towns LIKE ? OR r.area_counties LIKE ? OR r.area_note LIKE ? "
                     "OR r.start_address LIKE ? OR r.end_address LIKE ?)")
        args += [f"%{a['area'].strip()}%"] * 5
    region_ids = regions.ids_from(a.getlist("region"))
    if region_ids:          # the regions chosen, and anywhere inside them
        sql, more = regions.search_sql(region_ids)
        where.append(sql)
        args += more
    type_keys = [k for k in a.getlist("type") if k in routeinfo.KIND_LABELS]
    if not g.user:           # visitors see group drives only (VISITOR_KINDS)
        type_keys = list(VISITOR_KINDS)
    if type_keys:
        where.append("r.kind IN (%s)" % ",".join("?" * len(type_keys)))
        args += type_keys
    for key, op in (("min_mi", ">="), ("max_mi", "<=")):
        try:
            val = float(a.get(key, ""))
        except ValueError:
            continue
        where.append(f"{routeinfo.DISTANCE_SQL} {op} ?")
        args.append(val)
    t = routeinfo.TIME_SQL
    times = {"lt1": f"{t} < 3600", "1to2": f"({t} >= 3600 AND {t} < 7200)", "gt2": f"{t} >= 7200"}
    chosen = [times[t] for t in a.getlist("time") if t in times]
    if chosen:
        where.append("(" + " OR ".join(chosen) + ")")
    diffs = [d for d in a.getlist("difficulty") if d in DIFFICULTIES]
    if diffs:
        where.append("r.difficulty IN (%s)" % ",".join("?" * len(diffs)))
        args += diffs
    if a.get("tag", "").strip():
        where.append("(',' || REPLACE(r.tags, ', ', ',') || ',') LIKE ?")
        args.append(f"%,{a['tag'].strip().lower()},%")
    if a.get("featured"):    # View all featured routes: the list view with only those
        ids = [r["id"] for r in featured_routes()] or [0]
        where.append("r.id IN (%s)" % ",".join("?" * len(ids)))
        args += ids
    scope = a.getlist("scope")
    if g.user and scope:
        cond = []
        if "public" in scope:
            cond.append("(r.visibility = 'public' OR (r.visibility = 'public_after' AND r.public_after <= ?))")
            args.append(perms.today())
        if "club" in scope:
            cond.append("r.owner_club_id IN (SELECT club_id FROM club_members WHERE user_id = ? AND status = 'active')")
            args.append(g.user["id"])
        if "mine" in scope:
            cond.append("(r.owner_user_id = ? OR EXISTS (SELECT 1 FROM route_editors e WHERE e.route_id = r.id "
                        "AND e.user_id = ?))")
            args += [g.user["id"], g.user["id"]]
        if cond:
            where.append("(" + " OR ".join(cond) + ")")
    if "mine" not in scope:
        # A public variation (a derived course) is grouped under its public original when the original is
        # in the same results: its card says "+2 variations", and its page lists them.
        hits = ("SELECT r.id FROM routes r JOIN route_versions v ON v.id = r.current_version_id JOIN users u ON "
                "u.id = r.owner_user_id LEFT JOIN clubs c ON c.id = r.owner_club_id WHERE " + " AND ".join(where))
        pr, pr_args = pub_sql("r")
        po, po_args = pub_sql("o")
        where.append(f"NOT (r.copied_from_id IS NOT NULL AND {pr} AND r.copied_from_id IN (SELECT o.id FROM routes o "
                     f"WHERE o.event_id IS NULL AND {po}) AND r.copied_from_id IN ({hits}))")
        args = args + pr_args + po_args + list(args)
    dist = routeinfo.DISTANCE_SQL
    order = {"name": "r.name COLLATE NOCASE", "shortest": f"{dist} IS NULL, {dist}",
             "longest": f"{dist} DESC"}.get(a.get("sort"), "r.updated_at DESC")
    if a.get("featured") and not a.get("sort"):     # in the carousel's order (ids are the app's own numbers)
        order = "CASE r.id " + " ".join(f"WHEN {int(i)} THEN {n}" for n, i in enumerate(ids)) + " END"
    base = ("FROM routes r JOIN route_versions v ON v.id = r.current_version_id JOIN users u ON u.id = r.owner_user_id "
            "LEFT JOIN clubs c ON c.id = r.owner_club_id WHERE " + " AND ".join(where))
    landing = not a          # the start page as a first-time visitor sees it: no search yet
    total = db.one("SELECT COUNT(*) AS n " + base, *args)["n"]
    try:
        page = max(int(a.get("page", 1)), 1)
    except ValueError:
        page = 1
    rows = db.all(f"SELECT r.*, {routeinfo.DISTANCE_SQL} AS eff_distance, {routeinfo.TIME_SQL} AS eff_time, "
                  "v.n_instructions, v.n_checkpoints, v.n_transit, "
                  "c.name AS club_name, u.name AS owner_name " + base + f" ORDER BY {order} LIMIT ? OFFSET ?",
                  *args, LANDING_ROWS if landing else PAGE_SIZE, (page - 1) * PAGE_SIZE)
    counts = variation_counts([r["id"] for r in rows])
    routes = [dict(list_row(r), n_variations=counts.get(r["id"], 0)) for r in rows]
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    args_wo_page = [(k, v) for k, v in a.items(multi=True) if k != "page"]
    if landing:
        pages = 1
    return render_template("library.html", routes=routes, total=total, page=page, pages=pages, a=a, landing=landing,
                           featured=featured_routes() if landing else [], all_kinds=routeinfo.KIND_LABELS,
                           kinds=type_keys, diffs=diffs, times=a.getlist("time"), scope=scope,
                           region_tree=regions.picker_data(_findable_counts()), region_ids=region_ids,
                           page_url=lambda p: "?" + urlencode(args_wo_page + [("page", p)]), DIFFICULTIES=DIFFICULTIES)


def _estimated_label(route):
    import mapmiles
    day = mapmiles.estimated(route)
    return mapmiles.estimated_text(day) if day else None


def pub_sql(a):
    """SQL (and its args) for: route alias `a` is public now."""
    return f"({a}.visibility = 'public' OR ({a}.visibility = 'public_after' AND {a}.public_after <= ?))", [perms.today()]


def variations(rid, user=None):
    """A course's derived courses (Copy Course, Change the roads) that this person can see, newest first."""
    user = g.get("user") if user is None else user
    rows = db.all("SELECT r.*, u.name AS owner_name FROM routes r JOIN users u ON u.id = r.owner_user_id "
                  "WHERE r.copied_from_id = ? AND r.event_id IS NULL ORDER BY r.updated_at DESC", rid)
    return [dict(r, vis_label=visibility_label(r)) for r in rows if perms.can_view_route(r, user)]


def variation_counts(ids):
    """{course id: its public variations}, for Explore's cards (+2 variations)."""
    if not ids:
        return {}
    pub, pargs = pub_sql("r")
    return {r["copied_from_id"]: r["n"] for r in db.all(
        f"SELECT r.copied_from_id, COUNT(*) AS n FROM routes r WHERE r.copied_from_id IN ({','.join('?' * len(ids))}) "
        f"AND r.event_id IS NULL AND {pub} GROUP BY r.copied_from_id", *ids, *pargs)}


def list_row(r):
    return dict(r, vis_label=visibility_label(r), area=area_text(r), time=routeinfo.fmt_duration(r["eff_time"]),
                counts=counts_text(r["kind"], r), kind_label=kinds.label(r["kind"]), updated=short_date(r["updated_at"]),
                regions=regions.text(regions.of_routes([r["id"]]).get(r["id"], [])),
                mini=mini_map(r))


def mini_map(route):
    """The route's line for the small maps in the route list and on featured cards: {"d": SVG path,
    "start": [x, y], "end": [x, y]} in a 120 x 72 box, or None when it has no positions (the list then
    shows the stand-in map). The same line as View Map (route_map_points), without map tiles."""
    v = db.one("SELECT text FROM route_versions WHERE id = ?", route["current_version_id"])
    if v is None:
        return None
    pts = route_map_points(route, routeinfo.body(visible_text(route, v["text"])))
    return mini_path(pts) if len(pts) >= 2 else None


def mini_path(pts, w=120, h=72, pad=8, most=200):
    """[[lat, lon], ...] fitted into a w x h box as an SVG path, north up, keeping the route's shape."""
    import math
    if len(pts) > most:                              # a measuring drive's track: thin it out
        step = len(pts) / most
        pts = [pts[int(i * step)] for i in range(most)] + [pts[-1]]
    lat0 = sum(p[0] for p in pts) / len(pts)
    xs = [p[1] * math.cos(math.radians(lat0)) for p in pts]
    ys = [-p[0] for p in pts]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1e-9
    k = min((w - 2 * pad) / (max(xs) - min(xs) or span), (h - 2 * pad) / (max(ys) - min(ys) or span))
    ox = (w - (max(xs) - min(xs)) * k) / 2 - min(xs) * k
    oy = (h - (max(ys) - min(ys)) * k) / 2 - min(ys) * k
    xy = [(round(x * k + ox, 1), round(y * k + oy, 1)) for x, y in zip(xs, ys)]
    return {"d": "M" + " L".join(f"{x} {y}" for x, y in xy), "start": xy[0], "end": xy[-1]}


def short_date(stamp):
    """'2026-11-30T...' as 'Nov 30, 2026'."""
    try:
        d = date.fromisoformat((stamp or "")[:10])
    except ValueError:
        return ""
    return f"{d:%b} {d.day}, {d.year}"


def _findable_counts():
    """{region id: routes this person could find there}, for greying out empty regions in the picker."""
    vis_sql, vis_args = perms.visible_sql(g.user)
    if not g.user:
        vis_sql = f"({vis_sql}) AND r.kind IN ({','.join('?' * len(VISITOR_KINDS))})"
        vis_args = [*vis_args, *VISITOR_KINDS]
    return regions.route_counts(vis_sql, vis_args)


def featured_routes():
    """The start page's Featured routes: public routes ranked by how much they've been used in the last
    90 days (activity.py: prints count most, then copies, then views). Routes nobody has used yet fill
    the rest, those with a photo first, then the newest. Always public routes, even for a signed-in
    member, because the section is a showcase for first-time visitors. Visitors get group drives only
    (VISITOR_KINDS)."""
    vis_sql, vis_args = perms.visible_sql(None)
    if not g.user:           # visitors see group drives only
        vis_sql = f"({vis_sql}) AND r.kind IN ({','.join('?' * len(VISITOR_KINDS))})"
        vis_args = [*vis_args, *VISITOR_KINDS]
    score, score_args = activity.score_sql()
    rows = db.all(f"SELECT r.*, {routeinfo.DISTANCE_SQL} AS eff_distance, {routeinfo.TIME_SQL} AS eff_time, "
                  f"v.n_instructions, v.n_checkpoints, v.n_transit, NULL AS club_name, {score} AS score "
                  "FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                  f"WHERE {vis_sql} ORDER BY score DESC, r.photo IS NULL, r.created_at DESC, r.id DESC LIMIT ?",
                  *score_args, *vis_args, FEATURED)
    return [list_row(r) for r in rows]


# ---------------------------------------------------------------- route page

def sheet_form(route, version, mode="participant", **extra):
    """Form data for a sheet of a saved version (the text box content, without header lines)."""
    f = {"data": routeinfo.body(version["text"]), "kind": route["kind"], "mode": mode, "title": route["name"],
         "start_time": "09:00:00", "car": "1", "extra_info": version["extra_info"]}
    f.update({k: v for k, v in extra.items() if v is not None})
    return f


def preview_rows(route, version, n=8):
    try:
        model = sheet.build_sheet(sheet_form(route, version))
    except Exception:
        return None
    table = next((b for b in model["blocks"] if b["type"] == "table"), None)
    if table is None:
        return None
    return {"head": table["head"], "rows": table["rows"][:n], "more": len(table["rows"]) > n}


@bp.route("/routes/<int:rid>")
def route_page(rid):
    route, resp = viewable_route(rid)
    if resp:
        return resp
    version = version_of(route)
    versions = db.all("SELECT v.*, u.name AS by_name, (SELECT COUNT(*) FROM events e WHERE e.route_version_id = v.id) AS n_events "
                      "FROM route_versions v LEFT JOIN users u ON u.id = v.created_by WHERE v.route_id = ? "
                      "ORDER BY v.number DESC", rid)
    editors = db.all("SELECT u.id, u.name, u.email FROM route_editors e JOIN users u ON u.id = e.user_id "
                     "WHERE e.route_id = ? ORDER BY u.name", rid)
    events = []
    if g.user:
        events = [e for e in db.all("SELECT e.*, v.number AS version_number, c.name AS club_name FROM events e "
                                    "JOIN route_versions v ON v.id = e.route_version_id JOIN clubs c ON c.id = e.club_id "
                                    "WHERE v.route_id = ? ORDER BY e.event_date DESC", rid)
                  if perms.can_view_event(e, g.user)]
    copied_from = None
    if route["copied_from_id"]:
        src = db.one("SELECT r.*, u.name AS owner_name FROM routes r JOIN users u ON u.id = r.owner_user_id "
                     "WHERE r.id = ?", route["copied_from_id"])
        if src and perms.can_view_route(src, g.user):
            copied_from = src
    pending = g.user and db.one("SELECT 1 FROM access_requests WHERE user_id = ? AND target = 'route' "
                                "AND target_id = ? AND status = 'pending'", g.user["id"], rid)
    body = routeinfo.body(visible_text(route, version["text"], version["id"]))
    activity.record(route, "view")
    return render_template(
        "route.html", route=route, version=version, versions=versions, editors=editors, events=events,
        run_on=_run_on(rid),
        map_points=route_map_points(route, body),
        can_print=plans.can_print_route(route, g.user, perms.can_edit_route(route, g.user)),
        can_copy=plans.can_copy_route(route, g.user), is_premium_kind=route["kind"] in plans.PREMIUM_KINDS,
        copied_from=copied_from, variations=variations(rid), pending=pending,
        estimated=_estimated_label(route), preview=preview_rows(route, version),
        can_edit=perms.can_edit_route(route, g.user), can_manage=perms.can_manage_route(route, g.user),
        can_share=perms.can_share_route(route, g.user), is_public=perms.is_public(route),
        organizer_clubs=perms.organizer_clubs(g.user) or (g.user is not None and plans.can_create_events(g.user)), vis_label=visibility_label(route), area=area_text(route),
        route_regions=regions.of_route(rid),
        kind_label=kinds.label(route["kind"]), counts=counts_text(route["kind"], version),
        copy_kinds={k: l for k, l in routeinfo.KIND_LABELS.items() if k != route["kind"] and plans.can_create_kind(g.user, k)},
        time=routeinfo.fmt_clock(version["perfect_time_s"]), body=body,
        distance=route["distance"] if route["distance"] is not None else version["distance_mi"],
        driving_time=routeinfo.fmt_duration(route["driving_time_s"]),
        modes=sheet_modes(route, version))


def sheet_modes(route, version):
    """The sheets the print form offers for a route, the participant (driver) sheet first; then a paper
    photo, Q&A or poker rally's own sheets (paper.py), which only its editors and organizers get
    (plans.sheets_for)."""
    import paper
    return dict(SHEET_MODES if route["kind"] == "tsd" else {"participant": "Driver sheet", "measure": "Measure"},
                **({"info": "Additional information"} if version["extra_info"].strip() else {}),
                **paper.modes_for(route["kind"]))


@bp.route("/routes/<int:rid>/print")
def print_page(rid):
    """Print a route's sheets, or a map of it: for anyone who can see the route, visitors included. The
    Print buttons on the home page, the route list and the route page come here. Print Route opens the
    browser's print dialog straight away (print-options.js)."""
    route, resp = viewable_route(rid)
    if resp:
        return resp
    version = version_of(route)
    can_edit = perms.can_edit_route(route, g.user)
    full = can_edit or perms.runs_route(route, g.user)
    if not plans.can_print_route(route, g.user, full):
        flash(plans.NEED_PREMIUM)
        return redirect(url_for("library.route_page", rid=rid))
    body = routeinfo.body(visible_text(route, version["text"], version["id"]))
    pts = route_map_points(route, body)
    return render_template("route_print.html", route=route, version=version, kind_label=kinds.label(route["kind"]),
                           body=body, modes=plans.sheets_for(route, g.user, full, sheet_modes(route, version)),
                           can_edit=can_edit, map_ok=len(pts) >= 2, mini=mini_path(pts) if len(pts) >= 2 else None,
                           area=regions.text([x["name"] for x in regions.of_route(rid)]) or area_text(route) or route["area_note"],
                           distance=route["distance"] if route["distance"] is not None else version["distance_mi"])


@bp.route("/routes/<int:rid>/paper/<mode>", methods=["GET", "POST"])
def paper_sheet(rid, mode, pdf=False):
    """A paper photo, Q&A or poker rally's own sheet (paper.py), from the print form: for the route's
    editors and organizers. Takes the form's title, subtitle, date, logo and show_names; autoprint
    opens the print dialog once it has loaded."""
    import paper
    route, resp = viewable_route(rid)
    if resp:
        return resp
    if mode not in paper.modes_for(route["kind"]):
        abort(404)
    if not (perms.can_edit_route(route, g.user) or perms.runs_route(route, g.user)):
        abort(403)
    version = version_of(route)
    body = routeinfo.body(visible_text(route, version["text"], version["id"]))
    f = request.values
    m = paper.model(route, version, mode, f, body)
    activity.record(route, "print")
    if pdf:
        try:
            data = paper.build_pdf(m)
        except ImportError:
            return Response("PDF output needs the reportlab package: pip install reportlab", status=501,
                            mimetype="text/plain")
        name = routeinfo.file_name(f"{m['title']} {m['label']}")
        return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    keep = {k: f.get(k) for k in ("title", "subtitle", "event_date", "logo", "show_names") if f.get(k)}
    return render_template("paper_output.html", m=m, how=paper.HOW, points=paper.POINTS, autoprint=bool(f.get("autoprint")),
                           fields=keep, pdf_url=url_for("library.paper_pdf", rid=rid, mode=mode))


@bp.route("/routes/<int:rid>/paper/<mode>.pdf", methods=["GET", "POST"])
def paper_pdf(rid, mode):
    return paper_sheet(rid, mode, pdf=True)


@bp.route("/routes/<int:rid>/regions/suggest")
@auth.login_required
def suggest_regions(rid):
    """Regions for the route from its positions (its measured track, else its instructions' and stops'
    positions), for Route details: {"ok", "suggestions": [{id, name, path, share}], "note"}. ?have= the
    regions already ticked, which aren't suggested again."""
    from flask import jsonify
    route = get_route(rid)
    if not perms.can_edit_route(route, g.user):
        abort(403)
    v = version_of(route)
    pts = route_map_points(route, routeinfo.body(visible_text(route, v["text"], v["id"])))
    if not pts:
        return jsonify(ok=True, suggestions=[], note="The course has no positions yet: measure it on a phone, "
                                                    "or add positions to its instructions, to get suggestions.")
    have = regions.ids_from(request.args.getlist("have"))
    found = regions.suggest(pts, have)
    note = "" if found else "Nothing to add: the regions ticked already cover the course's positions."
    if not found and not have:
        note = "None of the regions' map boxes take in this course's positions. Choose its regions above."
    return jsonify(ok=True, suggestions=found, note=note)


@bp.route("/routes/<int:rid>/map", methods=["GET", "POST"])
def print_map(rid):
    """A route's map to print (map_output.html): its line, start and finish, and for a group drive layout
    the instructions that have positions, numbered as on the driver sheet. Takes the print form's title,
    subtitle, date and logo; with autoprint it opens the print dialog once the map has loaded."""
    route, resp = viewable_route(rid)
    if resp:
        return resp
    full = perms.can_edit_route(route, g.user) or perms.runs_route(route, g.user)
    if not plans.can_print_route(route, g.user, full):
        flash(plans.NEED_PREMIUM)
        return redirect(url_for("library.route_page", rid=rid))
    version = version_of(route)
    body = routeinfo.body(visible_text(route, version["text"]))
    pts = route_map_points(route, body)
    if len(pts) < 2:
        abort(404)
    marks = []
    if kinds.is_drive_layout(route["kind"]):
        import drive_positions
        try:
            marks = [{"n": r["num"], "at": r["where"], "text": r["text"]}
                     for r in drive_positions.rows(route["kind"], body) if r["where"] and r["num"] is not None]
        except Exception:       # a route that doesn't parse has its line only
            marks = []
    f = request.values
    activity.record(route, "print")
    title = (f.get("title") or "").strip() or route["name"]
    date_text = sheet.pretty_date(f.get("event_date", ""))
    from app import css_text
    return render_template("map_output.html", route=route, title=title, subtitle=(f.get("subtitle") or "").strip(),
                           date_text=date_text, logo=f.get("logo") if sheet.logo_bytes(f.get("logo")) else "",
                           points=pts, marks=marks, autoprint=bool(f.get("autoprint")),
                           footer_left=css_text(f"{title} - Course map"), footer_right=css_text(date_text))


def route_map_points(route, body):
    """The route's line for the View Map window: its last measuring drive's track, or else the positions
    of its instructions (group drive layouts), as [[lat, lon], ...]; [] when it has neither."""
    import drive_positions
    pts = drive_positions.track_of(route["id"])
    if pts:
        return pts
    if not kinds.is_drive_layout(route["kind"]):
        return []
    try:
        return [list(r["where"]) for r in drive_positions.rows(route["kind"], body) if r["where"]]
    except Exception:       # a route that doesn't parse simply has no map
        return []


@bp.route("/routes/<int:rid>/v/<int:number>")
def version_page(rid, number):
    route, resp = viewable_route(rid)
    if resp:
        return resp
    v = version_of(route, number)
    return render_template("version.html", route=route, v=v, text=visible_text(route, v["text"], v["id"]),
                           can_edit=perms.can_edit_route(route, g.user),
                           is_current=v["id"] == route["current_version_id"])


@bp.route("/routes/<int:rid>/download/<fmt>")
def download(rid, fmt):
    route, resp = viewable_route(rid)
    if resp:
        return resp
    # downloads are for the route's editors and the organizers of events that use it; everyone else prints
    # (plans.py): the participant sheet and additional information, where their plan prints this type
    full = perms.can_edit_route(route, g.user) or perms.runs_route(route, g.user)
    if not full and (fmt not in ("participant.pdf", "info.pdf") or not plans.can_print_route(route, g.user, False)):
        abort(403)
    v = version_of(route, request.args.get("v", type=int))
    v = dict(v, text=visible_text(route, v["text"], v["id"]))
    name = routeinfo.file_name(route["name"])
    if fmt == "txt":
        return Response(v["text"], mimetype="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.txt"'})
    if fmt == "csv":
        return Response(routeinfo.to_csv(route["kind"], v["text"]), mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    if fmt == "sheet" and route["kind"] == "tsd":
        from app import spreadsheet
        text, _ = spreadsheet(sheet_form(route, v))
        return Response(text, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}_spreadsheet.csv"'})
    if fmt == "checkpoints" and route["kind"] == "tsd":
        import measuring
        import tsd
        try:                                    # from an event: its car zero time, for CZT out points' times
            czt = tsd.parse_clock(request.args["czt"]) if request.args.get("czt") else None
        except ValueError:
            czt = None
        return Response(measuring.checkpoints_csv(v["text"], route["name"], czt), mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}_checkpoints.csv"'})
    m = re.fullmatch(r"(participant|master|measure|info)\.pdf", fmt)
    if m and not (m.group(1) == "master" and route["kind"] != "tsd"):
        from app import pdf_response
        activity.record(route, "print")
        return pdf_response(sheet.build_sheet(sheet_form(route, v, m.group(1))))
    abort(404)


@bp.route("/routes/<int:rid>/text")
def route_text(rid):
    """The route for the editor's "Import from the library"."""
    route, resp = viewable_route(rid)
    if resp:
        return resp
    v = version_of(route)
    return jsonify({"kind": route["kind"], "name": route["name"], "text": routeinfo.body(visible_text(route, v["text"], v["id"])),
                    "extra_info": v["extra_info"],
                    "author": route["author_name"]})


@bp.route("/routes/<int:rid>/open")
def open_in_editor(rid):
    """The old "Open in the editor" (a copy in the scratch editor), kept for links: the route's page,
    where Copy Route makes a copy of your own (phase 2, step 6)."""
    return redirect(url_for("library.route_page", rid=rid))


def _run_on(rid):
    """The events run on a route (audience.for_route), for anyone who can see the route: each one's
    date and club, and its title and a link for those who may see the event."""
    import audience
    out = []
    for e in audience.for_route(rid):
        mine = perms.can_view_event(e, g.user)
        if e["status"] == "draft" and not mine:
            continue                            # a draft isn't announced
        open_ = mine or audience.level(e) is not None
        out.append({"id": e["id"], "date": e["event_date"], "status": e["status"],
                    "club": None if e["personal_user_id"] else e["club_name"],
                    "title": e["title"] if open_ else None})
    return out


def copy_example(name, user):
    """The member's own private copy of a tutorial example (examples.py), in My routes: made the first
    time, the same one after that (routes.source_ref = "example:NAME"). None if their plan can't make
    that kind of route."""
    from examples import EXAMPLES
    ex = EXAMPLES[name]
    kind = ex.get("kind") or "tsd"
    if kind not in plans.kinds_for(user):
        return None
    ref = f"example:{name}"
    have = db.one("SELECT id FROM routes WHERE owner_user_id = ? AND source_ref = ? AND event_id IS NULL", user["id"], ref)
    if have:
        return have["id"]
    body, found, _ = stops.take_section(ex["text"], stopstore.stop_kinds(kind))
    title = ex.get("title") or name.title()
    text = routeinfo.compose(kind, title, body)
    stamp = db.now()
    rid = db.insert("routes", name=title, kind=kind, owner_user_id=user["id"], visibility="private", source_ref=ref,
                    description=f"My copy of the tutorial example \"{title}\": change it, print it, keep it or delete it.",
                    created_at=stamp, updated_at=stamp)
    vid = db.insert("route_versions", route_id=rid, number=1, text=text, extra_info=ex.get("extra_info", ""),
                    note="Copied from the tutorial example", created_by=user["id"], created_at=stamp,
                    **routeinfo.stats(kind, text))
    db.update("routes", "id = ?", [rid], current_version_id=vid)
    if found:
        stopstore.merge(vid, found)
    flash(f"This is your own copy of the example \"{title}\", in My courses. It's private: change it, print it, "
          f"keep it or delete it.")
    return rid


# ---------------------------------------------------------------- the editor

def editor_page(route=None, version=None, values=None, kind=None, status=200):
    """templates/index.html with the route details panel and Save buttons."""
    from app import editor_context
    ctx = editor_context(kind=kind or (route["kind"] if route else "tsd"))
    v = dict(route) if route else {"kind": kind or "tsd", "name": "", "author_name": g.user["name"],
                                   "visibility": "private", "distance": None, "driving_time_s": None}
    if values:
        v.update(values)
    if route is not None or values:
        ctx["sample"] = values.get("data") if values and "data" in values else routeinfo.body(version["text"])
    else:
        ctx["sample"] = ""
    ctx["form"] = {"title": v.get("name", ""), "subtitle": "", "start_time": "09:00:00"}
    ctx["extra_info"] = (values or {}).get("extra_info", version["extra_info"] if version else "")
    ctx["worked_out"] = {"distance": version["distance_mi"] if version else None,
                         "time": routeinfo.fmt_hm(version["perfect_time_s"]) if version else ""}
    ctx["driving_time"] = (values or {}).get("driving_time", routeinfo.fmt_hm(v.get("driving_time_s")))
    ctx["kind"] = v.get("kind", "tsd")
    ctx["version_note"] = (values or {}).get("note", "")
    ctx["from_map"] = (values or {}).get("from_map")
    import mapmiles.views
    ctx["map_tool"] = mapmiles.views.editor_button(route, g.user)
    import mapmiles as _mm
    ctx["estimated"] = _mm.estimated_text(_mm.estimated(route)) if _mm.estimated(route) else None
    ctx["layout"], ctx["kind_label"] = kinds.layout(ctx["kind"]), kinds.label(ctx["kind"])
    vis_sql, vis_args = perms.visible_sql(g.user)
    imports = [dict(r, layout=kinds.layout(r["kind"]), label=kinds.in_sentence(r["kind"])) for r in db.all(
        "SELECT r.id, r.name, r.kind FROM routes r WHERE " + vis_sql + (" AND r.id != ?" if route else "") +
        " ORDER BY r.name COLLATE NOCASE LIMIT 500", *vis_args, *([route["id"]] if route else []))]
    clubs = db.all("SELECT c.id, c.name FROM clubs c JOIN club_members m ON m.club_id = c.id "
                   "WHERE m.user_id = ? AND m.status = 'active' AND c.personal_user_id IS NULL ORDER BY c.name", g.user["id"])
    editors = db.all("SELECT u.id, u.name, u.email FROM route_editors e JOIN users u ON u.id = e.user_id "
                     "WHERE e.route_id = ? ORDER BY u.name", route["id"]) if route else []
    used = route and db.one("SELECT COUNT(*) AS n FROM events WHERE route_version_id = ?", version["id"])["n"]
    ctx["n_stops"] = len(stopstore.rows(version["id"])) if route else 0
    ctx["region_tree"] = regions.picker_data()
    ctx["route_region_ids"] = (regions.ids_from(request.form.getlist("region")) if request.method == "POST"
                               else [x["id"] for x in regions.of_route(route["id"])] if route else [])
    return render_template(
        "index.html", fixed=True, mode_ctx="route", route=route, version=version, r=v, imports=imports,
        clubs=clubs, editors=editors, used_by_events=used, VISIBILITIES=VISIBILITIES, DIFFICULTIES=DIFFICULTIES,
        can_manage=route is None or perms.can_manage_route(route, g.user),
        verified=bool(g.user["email_verified_at"]), **ctx), status


@bp.route("/routes/new", methods=["GET", "POST"])
@auth.login_required
def new_route():
    if request.method == "POST":
        return save(None)
    kind = request.args.get("kind") if request.args.get("kind") in routeinfo.KIND_LABELS else "tsd"
    if not plans.can_create_kind(g.user, kind):
        flash(plans.NEED_PREMIUM)
        return redirect(url_for("create"))
    example = EXAMPLES.get(request.args.get("example", ""))
    values = {"data": example["text"], "name": example["title"], "kind": example.get("kind", "tsd")} if example else None
    return editor_page(values=values, kind=values["kind"] if values else kind)


@bp.route("/routes/<int:rid>/edit")
@auth.login_required
def edit_route(rid):
    route = editable_route(rid)
    return editor_page(route, version_of(route))


def _date_or_none(s):
    try:
        return date.fromisoformat((s or "").strip()).isoformat()
    except ValueError:
        return None


def _tags(s):
    seen = []
    for t in (s or "").split(","):
        t = re.sub(r"\s+", " ", t.strip().lower())
        if t and t not in seen:
            seen.append(t)
    return ", ".join(seen[:12])


@bp.route("/routes/<int:rid>/save", methods=["POST"])
@auth.login_required
def save_route(rid):
    return save(editable_route(rid))


def form_values(f, kind):
    """The editor's details as its form sent them, for showing the editor again unsaved (Mileages from the
    map hands the form back): as save() reads them, without checking or saying anything."""
    values = {k: f.get(k, "").strip() for k in ("description", "author_name", "attribution_note", "start_address",
                                                  "end_address", "area_towns", "area_counties", "area_note")}
    values.update(name=(f.get("name") or f.get("title") or "").strip(), kind=kind,
                  difficulty=f.get("difficulty") if f.get("difficulty") in DIFFICULTIES else "",
                  tags=f.get("tags", "").strip(), measured_on=_date_or_none(f.get("measured_on")))
    try:
        values["distance"] = float(f["distance"]) if f.get("distance", "").strip() else None
    except ValueError:
        values["distance"] = None
    if "visibility" in f:
        values.update(visibility=f.get("visibility") if f.get("visibility") in VISIBILITIES else "private",
                      owner_club_id=f.get("owner_club_id", type=int), public_after=_date_or_none(f.get("public_after")))
    return values


def save(route):
    f = request.form
    kind = route["kind"] if route else f.get("kind", "tsd")
    if kind not in routeinfo.KIND_LABELS:
        kind = "tsd"
    if route is None and not plans.can_create_kind(g.user, kind):    # a new route: its type is up to the plan
        abort(403)
    meta, body = routeinfo.split_header(f.get("data", "").replace("\r\n", "\n"))
    name = (f.get("name") or f.get("title") or "").strip() or meta.get("title", "").strip()
    values = {k: f.get(k, "").strip() for k in ("description", "author_name", "attribution_note", "start_address",
                                                  "end_address", "area_towns", "area_counties", "area_note")}
    values.update(name=name, kind=kind, difficulty=f.get("difficulty") if f.get("difficulty") in DIFFICULTIES else "",
                  tags=_tags(f.get("tags")), measured_on=_date_or_none(f.get("measured_on")))
    values["author_name"] = values["author_name"] or g.user["name"]
    if f.get("from_map") == "1":            # back from Mileages from the map: the mileages are estimates
        values["mileages_from_map"] = perms.today()
    if "distance" in f:
        try:
            miles = float(f["distance"]) if f["distance"].strip() else None
            values["distance"] = round(miles, 2) if miles is not None and miles >= 0 else None
        except ValueError:
            flash(f"The distance \"{f['distance']}\" isn't a number of miles; it was left blank.")
            values["distance"] = None
    if "driving_time" in f:
        values["driving_time_s"] = routeinfo.parse_duration(f["driving_time"])
        if f["driving_time"].strip() and values["driving_time_s"] is None:
            flash(f"The driving time \"{f['driving_time']}\" couldn't be read (try 1:30 or 90 min); it was left blank.")
    if not name:
        flash("Give the course a name before saving.")
        return editor_page(route, version_of(route) if route else None,
                           dict(values, data=body, extra_info=f.get("extra_info", ""),
                                driving_time=f.get("driving_time", "")), kind=kind, status=400)

    if route is not None and route["event_id"] is not None:
        pass                                 # an event's own copy: always private, owned with its event
    elif route is None or perms.can_manage_route(route, g.user):
        vis = f.get("visibility") if f.get("visibility") in VISIBILITIES else "private"
        club_id = f.get("owner_club_id", type=int)
        if club_id and perms.club_role(g.user, club_id) is None and not (route and route["owner_club_id"] == club_id):
            club_id = None
        if vis == "club" and not club_id:
            flash("Choose an owning club for a club-only course. It is saved as Private for now.")
            vis = "private"
        if vis in ("public", "public_after") and not g.user["email_verified_at"]:
            flash("Confirm your email address before making a course public. It is saved as Private for now.")
            vis = "private"
        values.update(visibility=vis, owner_club_id=club_id,
                      public_after=_date_or_none(f.get("public_after")) if vis == "public_after" else None)

    # a [STOPS] section typed or pasted in is merged into the version's stops (stopstore); lines that
    # can't be read stay in the text to be fixed
    body, found, stop_errors = stops.take_section(body, stopstore.stop_kinds(kind))
    for err in stop_errors[:5]:
        flash(f"[STOPS] {err}. That line was kept in the route text.")
    text = routeinfo.compose(kind, name, body)
    if route is not None and route["event_id"] is not None:
        # an event's own copy changes only its layer: the course is its source's (course.py)
        import course
        changed_course = course.course_change(version_of(route)["text"], text, kind)
        if changed_course:
            flash(f"This is an event's copy, so its instructions, mileages and positions come from the course "
                  f"it was made from, and only what the event lays on them can change here "
                  f"({'speeds, pauses, sections, checkpoints and notes' if kind == 'tsd' else 'its stops, in the stop editors'}). "
                  f"Not saved: {changed_course}. To change the roads for the event, use Change the roads on the "
                  f"event's page.")
            return editor_page(route, version_of(route), dict(values, data=body, extra_info=f.get("extra_info", ""),
                                                              driving_time=f.get("driving_time", "")),
                               kind=kind, status=400)
    if route is not None:
        import course
        reason = course.needs_reason(route, version_of(route)["text"], text, f.get("note"))
        if reason:
            flash(reason)
            return editor_page(route, version_of(route), dict(values, data=body, extra_info=f.get("extra_info", ""),
                                                              driving_time=f.get("driving_time", "")),
                               kind=kind, status=400)
    st = routeinfo.stats(kind, text)
    note = f.get("note", "").strip()
    extra = f.get("extra_info", "").replace("\r\n", "\n").strip("\n")
    stamp = db.now()
    if route is None:
        rid = db.insert("routes", owner_user_id=g.user["id"], created_at=stamp, updated_at=stamp, **values)
        vid = db.insert("route_versions", route_id=rid, number=1, text=text, extra_info=extra,
                        note=note or "First version", created_by=g.user["id"], created_at=stamp, **st)
        db.update("routes", "id = ?", [rid], current_version_id=vid)
        if "regions_sent" in f:
            regions.set_route(rid, f.getlist("region"))
        took_in(vid, found)
        flash("Saved to the library as version 1.")
        return redirect(url_for("library.edit_route", rid=rid))

    rid = route["id"]
    cur = version_of(route)
    in_use = db.one("SELECT COUNT(*) AS n FROM events WHERE route_version_id = ?", cur["id"])["n"]
    if "extra_info" not in f:          # a form without the box (e.g. the editor without an account)
        extra = cur["extra_info"]
    changed = text != cur["text"] or extra != cur["extra_info"] or bool(found)
    db.update("routes", "id = ?", [rid], updated_at=stamp, **{k: v for k, v in values.items() if k != "kind"})
    if "regions_sent" in f:               # the Regions field was on the form (Route details)
        regions.set_route(rid, f.getlist("region"))
    if f.get("action") == "new_version" or (changed and in_use):
        number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", rid)["n"] + 1
        vid = db.insert("route_versions", route_id=rid, number=number, text=text, extra_info=extra, note=note,
                        created_by=g.user["id"], created_at=stamp, **st)
        positions.copy_forward(cur["id"], vid)
        took_in(vid, found)
        db.update("routes", "id = ?", [rid], current_version_id=vid)
        flash(f"Saved as version {number}." + (f" Version {cur['number']} is kept unchanged for the events that use it."
                                               if in_use and f.get("action") != "new_version" else ""))
    else:
        if changed:
            db.update("route_versions", "id = ?", [cur["id"]], text=text, extra_info=extra, **st,
                      **({"note": note} if note else {}))
            took_in(cur["id"], found)
        flash(f"Saved (version {cur['number']}).")
    return redirect(url_for("library.edit_route", rid=rid))


def took_in(vid, found):
    """Merge stops read from a [STOPS] section into a version, and say what happened."""
    if not found:
        return
    added, updated = stopstore.merge(vid, found)
    parts = ([f"added {', '.join(added)}"] if added else []) + ([f"updated {', '.join(updated)}"] if updated else [])
    flash("Stops from the [STOPS] section: " + "; ".join(parts) + ". They're kept apart from the route text now; "
          "stops you left out are unchanged.")


# ---------------------------------------------------------------- copy, restore, delete

def save_copy(route, v, kind, name, body, note):
    """A new private route owned by this user, copied from `route` (details and author credit kept)
    with `body` as its first version. Returns the new route's id."""
    stamp = db.now()
    keep = {k: route[k] for k in ("description", "author_name", "attribution_note", "start_address",
                                  "end_address", "area_towns", "area_counties", "area_note", "difficulty", "tags",
                                  "measured_on", "distance", "driving_time_s", "photo", "mileages_from_map")}
    new = db.insert("routes", name=name, kind=kind, owner_user_id=g.user["id"], visibility="private",
                    copied_from_id=route["id"], created_at=stamp, updated_at=stamp, **keep)
    regions.copy_route(route["id"], new)
    text = routeinfo.compose(kind, name, body)
    vid = db.insert("route_versions", route_id=new, number=1, text=text, extra_info=v["extra_info"], note=note,
                    created_by=g.user["id"], created_at=stamp, **routeinfo.stats(kind, text))
    if perms.can_edit_route(route, g.user):        # stops, their positions and photos are organizer-only
        positions.copy_forward(v["id"], vid, None if kind == route["kind"] else convert.stop_kind_map(route["kind"], kind))
    db.update("routes", "id = ?", [new], current_version_id=vid)
    return new


@bp.route("/routes/<int:rid>/copy", methods=["POST"])
@auth.login_required
def copy_route(rid):
    route, resp = viewable_route(rid)
    if resp:
        return resp
    if not plans.can_copy_route(route, g.user):
        flash(plans.NEED_PREMIUM)
        return redirect(url_for("library.route_page", rid=rid))
    v = version_of(route)
    name = f"{route['name']} (copy)"
    new = save_copy(route, v, route["kind"], name, routeinfo.body(visible_text(route, v["text"])),
                    f"Copied from {route['name']} v{v['number']}")
    activity.record(route, "copy")
    flash(f"Copied to your courses as \"{name}\". The author credit is kept; rename it in Course details.")
    return redirect(url_for("library.edit_route", rid=new))


def converted(route, v, kind):
    """(new body, what will change, problems the sheets would report) for a copy as route type `kind`,
    before it's made: the changes are in the future tense ("3 stops will be dropped")."""
    body, changes = convert.convert(routeinfo.body(visible_text(route, v["text"])), route["kind"], kind, preview=True)
    if perms.can_edit_route(route, g.user):        # the stops are copied too (save_copy)
        changes += convert.stop_changes([r["kind"] for r in stopstore.rows(v["id"])], kind, preview=True)
    _, text = tsd.extract_header(body)
    if kinds.is_drive_layout(kind):
        import drive
        _, problems = drive.parse_input(text, kind)
    else:
        _, problems = tsd.parse_input(text)
        problems = [p for p in problems if "speed" not in p.lower()]    # blank speeds are already listed
    return body, changes, problems


@bp.route("/routes/<int:rid>/copy-as/<kind>", methods=["GET", "POST"])
@auth.login_required
def copy_as(rid, kind):
    """Copy a route as another route type. GET shows what changes; POST saves the copy."""
    route, resp = viewable_route(rid)
    if resp:
        return resp
    if kind not in routeinfo.KIND_LABELS or kind == route["kind"]:
        abort(404)
    if not plans.can_create_kind(g.user, kind):
        flash(plans.NEED_PREMIUM)
        return redirect(url_for("library.route_page", rid=rid))
    v = version_of(route)
    body, changes, problems = converted(route, v, kind)
    label = kinds.in_sentence(kind)
    name = f"{route['name']} ({label})"
    if request.method == "POST":
        new = save_copy(route, v, kind, name, body,
                        f"Copied from {route['name']} v{v['number']} as a {label}")
        activity.record(route, "copy")
        flash(f"Copied to your courses as \"{name}\". The author credit is kept; rename it in Course details.")
        return redirect(url_for("library.edit_route", rid=new))
    return render_template("copy_as.html", route=route, v=v, kind=kind, label=label, name=name, body=body,
                           changes=changes, problems=problems, from_label=kinds.in_sentence(route["kind"]))


@bp.route("/routes/<int:rid>/v/<int:number>/restore", methods=["POST"])
@auth.login_required
def restore_version(rid, number):
    route = editable_route(rid)
    old = version_of(route, number)
    n = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", rid)["n"] + 1
    text = routeinfo.compose(route["kind"], route["name"], routeinfo.body(old["text"]))
    vid = db.insert("route_versions", route_id=rid, number=n, text=text, extra_info=old["extra_info"],
                    note=f"Restored from version {number}",
                    created_by=g.user["id"], created_at=db.now(), **routeinfo.stats(route["kind"], text))
    positions.copy_forward(old["id"], vid)
    db.update("routes", "id = ?", [rid], current_version_id=vid, updated_at=db.now())
    flash(f"Version {number} is restored as version {n}.")
    return redirect(url_for("library.route_page", rid=rid))


@bp.route("/routes/<int:rid>/delete", methods=["POST"])
@auth.login_required
def delete_route(rid):
    route = get_route(rid)
    if not perms.can_manage_route(route, g.user):
        abort(403)
    if db.one("SELECT 1 FROM events e JOIN route_versions v ON v.id = e.route_version_id WHERE v.route_id = ?", rid):
        flash("This course is used by an event, so it can't be deleted. Make it Private instead.")
        return redirect(url_for("library.route_page", rid=rid))
    db.run("DELETE FROM access_requests WHERE target = 'route' AND target_id = ?", rid)
    db.run("UPDATE routes SET copied_from_id = NULL WHERE copied_from_id = ?", rid)
    db.run("DELETE FROM routes WHERE id = ?", rid)
    import routephoto
    routephoto.forget(route["photo"])
    flash(f"Deleted \"{route['name']}\".")
    return redirect(url_for("events.dashboard"))


# ---------------------------------------------------------------- editors and edit requests

@bp.route("/routes/<int:rid>/editors", methods=["POST"])
@auth.login_required
def editors(rid):
    route = get_route(rid)
    if not perms.can_manage_route(route, g.user):
        abort(403)
    if request.form.get("remove"):
        db.run("DELETE FROM route_editors WHERE route_id = ? AND user_id = ?", rid, request.form.get("remove", type=int))
        flash("Editor removed.")
    else:
        user = db.one("SELECT * FROM users WHERE email = ?", request.form.get("email", "").strip())
        if user is None:
            flash("No account has that email address. Ask them to create one first.")
        elif user["id"] == route["owner_user_id"]:
            flash(f"{user['name']} owns the course already.")
        else:
            db.run("INSERT OR IGNORE INTO route_editors (route_id, user_id, granted_by, granted_at) VALUES (?, ?, ?, ?)",
                   rid, user["id"], g.user["id"], db.now())
            flash(f"{user['name']} can now edit this course.")
    return redirect(request.form.get("back") if auth.safe_next(request.form.get("back"))
                    else url_for("library.route_page", rid=rid))


@bp.route("/routes/<int:rid>/request-edit", methods=["POST"])
@auth.login_required
def request_edit(rid):
    route, resp = viewable_route(rid)
    if resp:
        return resp
    if perms.can_edit_route(route, g.user):
        flash("You can already edit this course.")
    elif not db.one("SELECT 1 FROM access_requests WHERE user_id = ? AND target = 'route' AND target_id = ? "
                    "AND status = 'pending'", g.user["id"], rid):
        db.insert("access_requests", user_id=g.user["id"], target="route", target_id=rid, created_at=db.now())
        flash("Your request is sent. The owner will see it on their dashboard.")
    return redirect(url_for("library.route_page", rid=rid))


@bp.route("/requests/<int:qid>", methods=["POST"])
@auth.login_required
def decide_request(qid):
    q = db.one("SELECT * FROM access_requests WHERE id = ? AND status = 'pending'", qid)
    if q is None or q["target"] != "route":
        abort(404)
    route = get_route(q["target_id"])
    if not perms.can_manage_route(route, g.user):
        abort(403)
    allow = request.form.get("decision") == "allow"
    if allow:
        db.run("INSERT OR IGNORE INTO route_editors (route_id, user_id, granted_by, granted_at) VALUES (?, ?, ?, ?)",
               route["id"], q["user_id"], g.user["id"], db.now())
    db.update("access_requests", "id = ?", [qid], status="allowed" if allow else "declined",
              decided_by=g.user["id"], decided_at=db.now())
    flash("Request allowed." if allow else "Request declined.")
    return redirect(url_for("events.dashboard"))


# ---------------------------------------------------------------- the course alone (course.py)

@bp.route("/routes/<int:rid>/course", methods=["GET", "POST"])
@auth.login_required
def course_view(rid):
    """A TSD rally's course on its own (the roads: instructions, mileages, positions), in a group drive's
    format; saving it keeps the rally's layer (speeds, sections, checkpoints, notes) on its lines. An
    event's own copy shows it read-only: its course is its source's."""
    import course
    route = get_route(rid)
    if not perms.can_view_route(route, g.user) or route["kind"] not in course.TSD_KINDS:
        abort(404)
    cur = version_of(route)
    c_text, uids, layer = course.stored(cur["id"])
    can_edit = perms.can_edit_route(route, g.user) and route["event_id"] is None
    typed = c_text
    if request.method == "POST":
        if not can_edit:
            abort(403)
        typed = request.form.get("course", "").replace("\r\n", "\n")
        new_uids = course.carry(c_text, uids, typed)
        text = course.compose(typed, new_uids, layer, route["kind"])
        reason = course.needs_reason(route, cur["text"], text, request.form.get("note"))
        if reason:
            flash(reason)
            return render_template("route_course.html", route=route, version=cur, course_text=typed, can_edit=can_edit,
                                   n_lines=len(course.course_lines(typed)), n_layer=len(layer.get("extras", []))), 400
        if text.strip() == cur["text"].strip():
            flash("Nothing changed.")
            return redirect(url_for("library.course_view", rid=rid))
        stamp = db.now()
        number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", rid)["n"] + 1
        vid = db.insert("route_versions", route_id=rid, number=number, text=text, extra_info=cur["extra_info"],
                        note=(request.form.get("note") or "").strip() or "Course changed",
                        created_by=g.user["id"], created_at=stamp, **routeinfo.stats(route["kind"], text))
        positions.copy_forward(cur["id"], vid)
        db.update("routes", "id = ?", [rid], current_version_id=vid, updated_at=stamp)
        flash(f"Saved as version {number}: the new course, with the rally's speeds, sections, checkpoints and "
              f"notes kept on their lines.")
        return redirect(url_for("library.course_view", rid=rid))
    n = len(course.course_lines(c_text))
    return render_template("route_course.html", route=route, version=cur, course_text=typed, can_edit=can_edit,
                           n_lines=n, n_layer=len(layer.get("extras", [])))


@bp.route("/routes/<int:rid>/table", methods=["GET", "POST"])
@auth.login_required
def table_view(rid):
    """A TSD rally as a table: a row per instruction, out point, checkpoint, note or section, with
    buttons to add, move and delete rows. Saved as the same route text (course.table_text), so the
    times are worked out from it as always. In an event's own copy, the course's rows (instructions and
    out points: their mileages, words and positions) are fixed."""
    import json
    import course
    import tsd
    route = editable_route(rid)
    if route["kind"] not in course.TSD_KINDS:
        abort(404)
    cur = version_of(route)
    locked = route["event_id"] is not None
    if request.method == "POST":
        try:
            rows = json.loads(request.form.get("rows", "[]"))
        except ValueError:
            abort(400)
        body = course.table_text(rows if isinstance(rows, list) else [])
        text = routeinfo.compose(route["kind"], route["name"], body)
        if locked:
            changed = course.course_change(cur["text"], text, route["kind"])
            if changed:
                flash(f"This is an event's copy: its instructions, mileages and positions come from the course it "
                      f"was made from. Not saved: {changed}. To change the roads for the event, use Change the roads "
                      f"on the event's page.")
                return redirect(url_for("library.table_view", rid=rid))
        reason = course.needs_reason(route, cur["text"], text, request.form.get("note"))
        if reason:
            flash(reason)
            return redirect(url_for("library.table_view", rid=rid))
        if text.strip() == cur["text"].strip():
            flash("Nothing changed.")
            return redirect(url_for("library.table_view", rid=rid))
        stamp = db.now()
        number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", rid)["n"] + 1
        vid = db.insert("route_versions", route_id=rid, number=number, text=text, extra_info=cur["extra_info"],
                        note=(request.form.get("note") or "").strip() or "Edited in the table",
                        created_by=g.user["id"], created_at=stamp, **routeinfo.stats(route["kind"], text))
        positions.copy_forward(cur["id"], vid)
        marks = {}
        if request.form.get("from_map") == "1":       # back from Mileages from the map: estimates (mapmiles)
            marks["mileages_from_map"] = perms.today()
            secs = routeinfo.parse_duration(request.form.get("driving_time", ""))
            if secs:
                marks["driving_time_s"] = secs
        db.update("routes", "id = ?", [rid], current_version_id=vid, updated_at=stamp, **marks)
        _, errors = tsd.parse_input(tsd.extract_header(text)[1])
        flash(f"Saved as version {number}.")
        for e in errors[:5]:
            flash(e)
        return redirect(url_for("library.table_view", rid=rid))
    return table_page(route, routeinfo.body(cur["text"]))


def table_page(route, body, from_map=None, note=""):
    """The Table editor on this text: the current version's, or the text back from Mileages from the map
    (not saved yet)."""
    import course
    import mapmiles.views
    return render_template("route_table.html", route=route, version=version_of(route),
                           locked=route["event_id"] is not None, rows=course.table_rows(body), from_map=from_map,
                           version_note=note, map_tool=mapmiles.views.editor_button(route, g.user),
                           estimated=_estimated_label(route))


@bp.route("/routes/<int:rid>/table/map-mileages", methods=["POST"])
@auth.login_required
def table_map(rid):
    """The Table editor's Mileages from the map: its rows as text, to the tool, and back to the table."""
    import json
    import course
    import mapmiles.views
    from werkzeug.datastructures import MultiDict
    route = editable_route(rid)
    if route["kind"] not in course.TSD_KINDS or route["event_id"] is not None:
        abort(404)
    if not mapmiles.views.can_use(g.user) or not mapmiles.available():
        abort(403)
    try:
        rows = json.loads(request.form.get("rows", "[]"))
    except ValueError:
        abort(400)
    body = course.table_text(rows if isinstance(rows, list) else [])
    return mapmiles.views.run_tool(route, MultiDict([("data", body), ("back", "table"),
                                                     ("note", request.form.get("note", ""))]))
