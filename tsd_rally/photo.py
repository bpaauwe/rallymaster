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
    """Each photo stop with its position (a draft if there is one) and whether it's a draft."""
    saved = positions.for_version(route["current_version_id"])
    pending = positions.drafts(route["id"])
    out = []
    for s in photo_stops(route["current_version_id"], route["kind"], route["version_text"]):
        key = s.key.upper()
        row = pending.get(key) or saved.get(key)
        out.append({"stop": s, "key": key, "pos": row, "draft": key in pending,
                    "ref": positions.reference_point(row, None, s), "photo": photo_url(row["photo"]) if row else None})
    return out


@bp.route("/routes/<int:rid>/photo-spots")
@auth.login_required
def spots(rid):
    route = editable_photo_route(rid)
    rows = spot_rows(route)
    orphans = sorted(set(positions.drafts(rid)) - {r["key"] for r in rows})
    return render_template("photo_spots.html", route=route, rows=rows, n_drafts=sum(r["draft"] for r in rows),
                           orphans=orphans, fmt=lambda m: units.fmt_distance(m))


@bp.route("/routes/<int:rid>/photo-spots/<key>", methods=["GET", "POST"])
@auth.login_required
def spot(rid, key):
    route = editable_photo_route(rid)
    rows = spot_rows(route)
    i = next((n for n, r in enumerate(rows) if r["key"] == key.upper()), None)
    if i is None:
        abort(404)
    row = rows[i]
    if request.method == "POST":
        f = request.form
        values, problems = {}, []

        def num(name, lo, hi, label):
            v = (f.get(name) or "").strip()
            if not v:
                return None
            try:
                x = float(v)
            except ValueError:
                problems.append(f"{label} must be a number.")
                return None
            if not lo <= x <= hi:
                problems.append(f"{label} must be between {lo:g} and {hi:g}.")
                return None
            return x
        values["lat"], values["lon"] = num("lat", -90, 90, "Latitude"), num("lon", -180, 180, "Longitude")
        values["adj_lat"], values["adj_lon"] = num("adj_lat", -90, 90, "Pin latitude"), num("adj_lon", -180, 180, "Pin longitude")
        values["accuracy_m"] = num("accuracy_m", 0, 100000, "Accuracy")
        values["spread_m"] = num("spread_m", 0, 100000, "Scatter")
        n = num("samples", 0, 100000, "Readings used")
        values["samples"] = None if n is None else int(n)
        values["note"] = (f.get("note") or "").strip()[:200]
        if (values["lat"] is None) != (values["lon"] is None):
            problems.append("Enter both latitude and longitude, or neither.")
        if (values["adj_lat"] is None) != (values["adj_lon"] is None):
            problems.append("Enter both pin latitude and longitude, or neither.")
        values["photo"] = None if f.get("remove_photo") else (row["pos"]["photo"] if row["pos"] else None)
        upload = request.files.get("photo")
        if upload and upload.filename:
            try:
                values["photo"] = positions.save_photo(upload.read())
            except ValueError as err:
                problems.append(str(err))
        if problems:
            for p in problems:
                flash(p)
            return render_template("photo_spot.html", route=route, row=row, form=f, n=i + 1, total=len(rows),
                                   next_key=rows[i + 1]["key"] if i + 1 < len(rows) else None), 400
        positions.save_draft(rid, row["key"], values, g.user["id"])
        flash(f"Saved {row['key']} as a change. Save version on the photo spots page when you're done.")
        if f.get("then") == "next" and i + 1 < len(rows):
            return redirect(url_for("photo.spot", rid=rid, key=rows[i + 1]["key"]))
        return redirect(url_for("photo.spots", rid=rid))
    return render_template("photo_spot.html", route=route, row=row, form=None, n=i + 1, total=len(rows),
                           next_key=rows[i + 1]["key"] if i + 1 < len(rows) else None)


@bp.route("/routes/<int:rid>/photo-spots/save", methods=["POST"])
@auth.login_required
def save_spots(rid):
    route = editable_photo_route(rid)
    if request.form.get("action") == "discard":
        positions.discard_drafts(rid)
        flash("Discarded the changes to the photo spots.")
    else:
        number, keys = positions.apply_drafts(route, g.user["id"])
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
    e, route = live.organizer_event(eid, edit=False)
    if route["kind"] == "hunt":                 # a Q&A rally's results live in qa_views
        import qa_views
        return qa_views.results(e, route)
    e, _ = photo_event(eid)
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
        flash(f"{key} uses the route's pin again.")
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
        flash(f"Copied {key}'s corrected pin into the route as version {number}. This event keeps its own version.")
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
    e, route = live.organizer_event(eid, edit=False)
    if route["kind"] == "hunt":
        import qa_views
        return qa_views.results_csv(e, route)
    e, _ = photo_event(eid)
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
    if not stages.results_public(e) or event_route(e)["kind"] not in ("photo", "hunt"):
        return redirect(url_for("run.home"))
    if event_route(e)["kind"] == "hunt":
        import qa_views
        return qa_views.team_results(team, e)
    d = compute(e)
    u = live.units_of(e)
    return render_template("play/results.html", team=team, e=e, d=d, mine=d["results"].get(team["id"]),
                           fmt=lambda m: units.fmt_distance(m, u))
