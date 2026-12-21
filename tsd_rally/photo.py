"""Photo rallies (from the photo-rally app): photo spots, scoring and results.

Teams find where each photo was taken, stop, and press Mark (run.py). Each mark scores its distance
from the spot's pin, capped; a spot not marked scores a penalty; the lowest total wins.

  /routes/<id>/photo-spots          the route's photo spots: photo, position and pin for each, with
                                    Save version for the changes made since (positions.py drafts)
  /routes/<id>/photo-spots/<key>    one spot: take or choose its photo, capture its position on the
                                    phone (about 30 s of GPS, the best fixes kept), adjust the pin
  /events/<id>/results              standings, each spot's pin check, and pin corrections
  /events/<id>/photo-rules          the event's scoring rules
  /team/results                     the standings for teams, once the event is final
  /photos/<name>                    a photo, for those allowed to see it

The spots themselves are photo stops in the route's [STOPS] section (P1 | photo | | | Red barn);
their text is the name teams see, then an optional description.
"""
import csv
import io
import json
import re
from collections import defaultdict
from statistics import mean, median

from flask import (Blueprint, Response, abort, flash, g, redirect, render_template, request,
                   send_from_directory, url_for)

import auth
import db
import live
import perms
import photo_scoring as scoring
import positions
import stops as fmt
import stop_editor
import stopstore
import routeinfo
import stages
import units

bp = Blueprint("photo", __name__)

RULES = {"cap_m": 200.0, "missing_penalty_m": 250.0, "round_to_m": 5.0, "mark_policy": "last"}
POLICIES = {"last": "The last mark", "first": "The first mark", "best": "The best mark"}
PHOTO_NAME = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")


def photo_stops(vid, kind=None, text=None):
    """A route version's photo stops, in order (stopstore)."""
    return [s for s in stopstore.stops_of(vid, kind, text) if s.kind == "photo"]


def photo_url(name):
    return url_for("photo.get", name=name) if name else None


# ---------------------------------------------------------------- photos

@bp.route("/photos/<name>")
def get(name):
    if not PHOTO_NAME.match(name):
        abort(404)
    team, e = live.current_team()
    if not positions.can_view_photo(name, g.user, team, e):
        abort(404)
    resp = send_from_directory(positions.photo_dir(), name)
    resp.headers["Cache-Control"] = "private, max-age=86400"     # the name changes when the photo does
    return resp


# ---------------------------------------------------------------- the route's photo spots

def editable_photo_route(rid):
    route = db.one("SELECT r.*, v.text AS version_text, v.number AS version_number FROM routes r "
                   "JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    if route is None or not perms.can_edit_route(route, g.user):
        abort(404 if route is None or not perms.can_view_route(route, g.user) else 403)
    if route["kind"] != "photo":
        abort(404)
    return route


def spot_rows(route):
    """Each photo spot as it will be once the drafts are saved: {stop, key, pos (its row), draft
    (state: '', 'changed' or 'new'), ref (where it is for scoring), photo (URL)}."""
    items = stopstore.working_stops(route)
    found = [fmt.stop_from(r, n) for n, (r, _) in enumerate(items, 1)]
    fmt.resolve(found, stopstore.route_lines(route["version_text"], route["kind"]))
    out = []
    for s, (row, state) in zip(found, items):
        if s.kind != "photo":
            continue
        out.append({"stop": s, "key": s.key.upper(), "pos": row, "draft": state,
                    "ref": positions.reference_point(row, None, s), "photo": photo_url(row["photo"])})
    return out


def spot_meta(r):
    """'Captured · ±4 m · 14 readings · pin adjusted' for a spot's card."""
    p = r["pos"]
    if p.get("lat") is not None and not p.get("samples"):
        bits = ["Position typed in"]
    elif p.get("lat") is not None:
        bits = ["Captured" + (f" · ±{units.fmt_distance(p['accuracy_m'])}" if p.get("accuracy_m") is not None else "")
                + (f" · {p['samples']} readings" if p.get("samples") else "")]
    elif r["ref"] is not None:
        bits = ["Position typed in the route text"]
    else:
        bits = ["Not captured"]
    if p.get("adj_lat") is not None:
        bits.append("pin adjusted")
    if not r["photo"]:
        bits.append("no photo")
    return " · ".join(bits)


def _page(route, rows, sel=None, form=None, errors=(), status=200):
    rid = route["id"]
    by_key = {r["key"]: r for r in rows}
    items = [(r["stop"], r["draft"], r["pos"]) for r in rows]
    nxt = None
    if sel and not sel.get("new"):
        keys = [r["key"] for r in rows]
        i = keys.index(sel["key"])
        nxt = keys[i + 1] if i + 1 < len(keys) else None
    return render_template("photo_spots.html", route=route, rows=rows, items=items, sel=sel, form=form,
                           errors=list(errors), next_key=nxt, n_drafts=stopstore.n_drafts(rid), noun="photo spots",
                           phone_qr=stop_editor.editor_qr(rid), editor_kind="photo-spots",
                           open_url=lambda key: url_for("photo.spot", rid=rid, key=key),
                           meta=lambda s, row: spot_meta(by_key[s.key.upper()]),
                           thumb=lambda row: photo_url(row.get("photo")),
                           add_url=url_for("photo.spot", rid=rid, key="new"), add_label="+ Add a photo spot",
                           empty="No photo spots yet. Add the first one here, standing at the spot, or type [STOPS] "
                                 "lines in the route text.",
                           fmt=lambda m: units.fmt_distance(m)), status


@bp.route("/routes/<int:rid>/photo-spots")
@auth.login_required
def spots(rid):
    route = editable_photo_route(rid)
    return _page(route, spot_rows(route))


@bp.route("/routes/<int:rid>/photo-spots/<key>", methods=["GET", "POST"])
@auth.login_required
def spot(rid, key):
    """One photo spot: its name and description, its photo, where it is (captured standing at the
    spot), an adjusted pin and a note. Saved as a draft; key 'new' adds a spot."""
    route = editable_photo_route(rid)
    rows = spot_rows(route)
    new = key.lower() == "new"
    if new:
        n = len(rows) + 1
        key = stopstore.next_key(route, "P")
        seq = max((r["pos"]["seq"] or 0 for r in rows), default=0) + 1
        pos = dict({c: None for c in stopstore.COLS}, seq=seq, uid=stopstore.new_uid(), kind="photo", place="",
                   options_json="{}", title="", details="", note="")
        row = {"stop": None, "key": key, "pos": pos,
               "draft": "new", "ref": None, "photo": None}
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
        return redirect(url_for("photo.spots", rid=rid))
    values, problems = dict(row["pos"]), []
    if "title" in f:
        title = " ".join((f.get("title") or "").split())
        if "|" in title:
            problems.append("The name can't contain |.")
        values["title"] = title[:120]
        values["details"] = " ".join((f.get("details") or "").split())[:400]
    f = stop_editor.read_position(f, values, problems)
    if "near" in f:
        stop_editor.apply_near(route, row["key"], f.get("near"), values, problems)
    if f.get("remove_photo"):
        values["photo"] = None
    upload = request.files.get("photo")
    if upload and upload.filename:
        try:
            values["photo"] = positions.save_photo(upload.read())
        except ValueError as err:
            problems.append(str(err))
    if not problems:                         # the same rules as a typed line
        s = fmt.stop_from(dict(values, stop_key=row["key"], kind="photo", options_json=values.get("options_json") or "{}"), 1)
        _, perrs, _ = fmt.parse_lines([(1, fmt.to_line(s))], ["photo"])
        problems += [e.split(": ", 1)[1] if e.startswith("Line 1: ") else e for e in perrs]
    if problems:
        for p in problems:
            flash(p)
        return _page(route, rows, sel, form=f, errors=problems, status=400)
    stopstore.put_draft(rid, row["key"], values, g.user["id"])
    flash(f"Saved {row['key']} as a change. Save version when you're done.")
    if f.get("then") == "next":
        later = [r["key"] for r in rows[n:]] if not new else []
        return redirect(url_for("photo.spot", rid=rid, key=later[0] if later else "new"))
    return redirect(url_for("photo.spots", rid=rid) + f"#{row['key']}")


@bp.route("/routes/<int:rid>/photo-spots/save", methods=["POST"])
@auth.login_required
def save_spots(rid):
    route = editable_photo_route(rid)
    if request.form.get("action") == "discard":
        positions.discard_drafts(rid)
        flash("Discarded the changes to the photo spots.")
    else:
        number, keys = stopstore.save_version(route, g.user["id"])
        flash(f"Saved as version {number} ({', '.join(keys)})." if number else "There were no changes to save.")
    return redirect(url_for("photo.spots", rid=rid))


# ---------------------------------------------------------------- scoring

def rules_of(e):
    r = dict(RULES)
    saved = live.settings(e).get("photo") or {}
    for k in ("cap_m", "missing_penalty_m", "round_to_m"):
        if isinstance(saved.get(k), (int, float)) and saved[k] >= 0:
            r[k] = float(saved[k])
    if saved.get("mark_policy") in POLICIES:
        r["mark_policy"] = saved["mark_policy"]
    return r


def event_route(e):
    return db.one("SELECT r.*, v.text AS version_text, v.id AS vid FROM route_versions v JOIN routes r ON r.id = v.route_id "
                  "WHERE v.id = ?", e["route_version_id"])


def compute(e):
    """Everything the results pages need, worked out from the raw marks (as photo-rally does)."""
    route = event_route(e)
    pos = positions.for_version(e["route_version_id"])
    over = positions.overrides(e["id"])
    objects = []
    for s in photo_stops(e["route_version_id"], route["kind"], route["version_text"]):
        key = s.key.upper()
        objects.append({"id": key, "name": s.text or key, "ref": positions.reference_point(pos.get(key), over.get(key), s),
                        "route_ref": positions.reference_point(pos.get(key), None, s), "override": over.get(key)})
    scored = [o for o in objects if o["ref"] is not None]
    teams = live.teams_of(e["id"])
    marks = db.all("SELECT * FROM checkins WHERE event_id = ? AND source IN ('mark', 'staff')", e["id"])
    by_team, by_pair = defaultdict(list), defaultdict(list)
    for m in marks:
        by_team[m["team_id"]].append(m)
        by_pair[(m["team_id"], m["stop_key"])].append(m)
    rules = rules_of(e)
    results = {t["id"]: scoring.score_team(scored, by_team[t["id"]], **rules) for t in teams}
    team_by_id = {t["id"]: t for t in teams}
    ranked = [{**r, "team": team_by_id[r["team_id"]]} for r in scoring.with_ranks(scoring.rank_teams(results))]
    rows_by = {tid: {r["object_id"]: r for r in res["objects"]} for tid, res in results.items()}
    per_object = {}
    for o in scored:
        errs = [rows_by[t["id"]][o["id"]]["error_m"] for t in teams if not rows_by[t["id"]][o["id"]]["missing"]]
        last_pts = []
        for t in teams:      # the pin check uses each team's last mark, so 'best mark' scoring can't hide an offset
            ms = by_pair.get((t["id"], o["id"]))
            if ms:
                last = scoring.pick_mark(ms, o["ref"], "last")
                last_pts.append((last["lat"], last["lon"]))
        per_object[o["id"]] = {"n_marked": len(errs), "mean": mean(errs) if errs else None,
                               "median": median(errs) if errs else None,
                               "bias": scoring.bias_stats(o["ref"], last_pts)}
    return {"route": route, "rules": rules, "objects": scored, "unplaced": [o for o in objects if o["ref"] is None],
            "teams": teams, "ranked": ranked, "results": results, "rows_by": rows_by, "per_object": per_object}


COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def compass(deg):
    return COMPASS[int((deg + 22.5) // 45) % 8]


def photo_event(eid, edit=False):
    e, route = live.organizer_event(eid, edit=edit)
    if route["kind"] != "photo":
        abort(404)
    return e, route


@bp.route("/events/<int:eid>/photo-rules", methods=["POST"])
@auth.login_required
def save_rules(eid):
    e, _ = photo_event(eid, edit=True)
    if not stages.scoring_editable(e):
        abort(403)
    f = request.form
    per_unit = units.FT if live.units_of(e) == "imperial" else 1.0
    s = live.settings(e)
    rules = rules_of(e)
    for k in ("cap_m", "missing_penalty_m", "round_to_m"):
        try:
            v = float(f.get(k, ""))
        except ValueError:
            continue
        if 0 <= v <= 100000:
            rules[k] = round(v * per_unit, 2)
    if f.get("mark_policy") in POLICIES:
        rules["mark_policy"] = f["mark_policy"]
    s["photo"] = rules
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    flash("Scoring rules saved. Results are worked out again from the marks.")
    return redirect(url_for("events.event", eid=eid) + "#scoring")


def rules_context(e):
    """The scoring rules shown in the event's units, for the event page."""
    imperial = live.units_of(e) == "imperial"
    to_unit = (lambda m: round(m / units.FT)) if imperial else (lambda m: round(m))
    r = rules_of(e)
    return {"unit": "ft" if imperial else "m", "cap": to_unit(r["cap_m"]), "missing": to_unit(r["missing_penalty_m"]),
            "round": to_unit(r["round_to_m"]), "policy": r["mark_policy"], "policies": POLICIES}


@bp.route("/events/<int:eid>/results")
@auth.login_required
def results(eid):
    e, route = live.results_event(eid)
    if route["kind"] == "hunt":                 # a Q&A rally's results live in qa_views
        import qa_views
        return qa_views.results(e, route)
    if route["kind"] == "poker":                # a poker run's in poker.py
        import poker
        return poker.results_view(e, route)
    if route["kind"] == "markers":              # a course marker rally's in markers.py
        import markers
        return markers.results_view(e, route)
    if route["kind"] == "trail":                # a clue trail's in trail.py
        import trail
        return trail.results_view(e, route)
    if route["kind"] == "tsd":                  # a TSD rally timed by CarRallys: tsd_results.py
        import tsd_results
        import tsd_live
        if not tsd_live.app_timed(e, route["kind"]):
            abort(404)
        return tsd_results.results_view(e, route)
    if route["kind"] != "photo":
        abort(404)
    d = compute(e)
    u = live.units_of(e)
    return render_template("photo_results.html", e=e, d=d, fmt=lambda m: units.fmt_distance(m, u), compass=compass,
                           can_edit=perms.can_edit_event(e, g.user) and stages.scoring_editable(e),
                           policy=POLICIES[d["rules"]["mark_policy"]], stage=stages.status(e))


@bp.route("/events/<int:eid>/results/pin", methods=["POST"])
@auth.login_required
def set_pin(eid):
    """Correct a spot's pin for this event (results re-score at once), clear it, or copy it into the
    route as a new version."""
    e, route = photo_event(eid, edit=True)
    if not stages.scoring_editable(e):
        abort(403)
    f = request.form
    key = (f.get("key") or "").upper()
    action = f.get("action")
    back = redirect(url_for("photo.results", eid=eid) + "#spots")
    if action == "clear":
        db.run("DELETE FROM event_stop_overrides WHERE event_id = ? AND stop_key = ?", eid, key)
        flash(f"{key} uses the course's pin again.")
        return back
    if action == "to_route":
        o = db.one("SELECT * FROM event_stop_overrides WHERE event_id = ? AND stop_key = ?", eid, key)
        if o is None or not perms.can_edit_route(route, g.user):
            abort(403)
        r = db.one("SELECT * FROM routes WHERE id = ?", route["id"])
        cur = positions.current(r, key)
        values = {k: (cur[k] if cur else None) for k in positions.FIELDS}
        values.update(adj_lat=o["lat"], adj_lon=o["lon"], note=values["note"] or "")
        positions.save_draft(r["id"], key, values, g.user["id"])
        number, _ = positions.apply_drafts(r, g.user["id"])
        flash(f"Copied {key}'s corrected pin into the course as version {number}. This event keeps its own version.")
        return back
    try:
        lat, lon = float(f.get("lat", "")), float(f.get("lon", ""))
    except ValueError:
        abort(400)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        abort(400)
    db.run("INSERT OR REPLACE INTO event_stop_overrides (event_id, stop_key, lat, lon, set_by, set_at) "
           "VALUES (?, ?, ?, ?, ?, ?)", eid, key, lat, lon, g.user["id"], db.now())
    flash(f"{key}'s pin is corrected for this event. Results are worked out again.")
    return back


@bp.route("/events/<int:eid>/results.csv")
@auth.login_required
def results_csv(eid):
    e, route = live.results_event(eid)
    if route["kind"] == "hunt":
        import qa_views
        return qa_views.results_csv(e, route)
    if route["kind"] == "poker":
        import poker
        return poker.results_csv(e)
    if route["kind"] == "markers":
        import markers
        return markers.results_csv(e)
    if route["kind"] == "trail":
        import trail
        return trail.results_csv(e)
    if route["kind"] == "tsd":
        import tsd_results
        import tsd_live
        if not tsd_live.app_timed(e, route["kind"]):
            abort(404)
        return tsd_results.results_csv(e)
    if route["kind"] != "photo":
        abort(404)
    d = compute(e)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Rank", "Car", "Team", "Total (m)", "Missed"] + [o["id"] for o in d["objects"]])
    for r in d["ranked"]:
        res = r["result"]
        w.writerow([r["rank"], r["team"]["car_no"] or "", r["team"]["name"], round(res["total"], 1), res["missing"]] +
                   ["" if d["rows_by"][r["team_id"]][o["id"]]["missing"] else round(d["rows_by"][r["team_id"]][o["id"]]["error_m"], 1)
                    for o in d["objects"]])
    name = routeinfo.file_name(e["title"], "_results.csv")
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.route("/team/results")
def team_results():
    """The standings for teams, once the organizer makes the event final."""
    team, e = live.current_team()
    if team is None:
        return redirect(url_for("live.join"))
    kind = event_route(e)["kind"]
    if not stages.results_public(e) or kind not in ("photo", "hunt", "poker", "markers", "trail", "tsd"):
        return redirect(url_for("run.home"))
    if kind == "tsd":
        import tsd_live
        import tsd_results
        if not tsd_live.app_timed(e, kind):
            return redirect(url_for("run.home"))
        return tsd_results.team_results(team, e)
    if event_route(e)["kind"] == "poker":
        import poker_hands
        import poker_results
        d = poker_results.standings(e)
        return render_template("play/poker_results.html", team=team, e=e, d=d, cards=poker_hands,
                               mine=next((r for r in d["rows"] if r["team"]["id"] == team["id"]), None))
    if event_route(e)["kind"] == "hunt":
        import qa_views
        return qa_views.team_results(team, e)
    if event_route(e)["kind"] == "markers":
        import markers
        return markers.team_results(team, e)
    if event_route(e)["kind"] == "trail":
        import trail
        return trail.team_results(team, e)
    d = compute(e)
    u = live.units_of(e)
    return render_template("play/results.html", team=team, e=e, d=d, mine=d["results"].get(team["id"]),
                           fmt=lambda m: units.fmt_distance(m, u))
