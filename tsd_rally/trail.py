"""Clue trails (design: docs/design/live-events.md, Phase 5): the Places editor.

A clue trail's stops are places, in order: the first is the start and the last the finish. Each
place has the name teams see once they find it, the clue to it (text and/or a photo), what's shown
when it's found (its story, text and/or a photo), how it's found (the team presses We've found it,
or automatically as the phone comes near), an optional check question answered from something at
the place, an optional hint, its points (10) and radius (60 ft, for searching on foot), and its
position. Like the other stop editors (stop_editor.py), it's phone first and works on drafts until
Save version.

It also has the organizer's view of one team's places (mark found by hand, take back) and the
results; teams' phones are in run.py and trail_play.py.
"""
import json

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import positions
import stop_editor
import stopstore
import stops as fmt
import units

bp = Blueprint("trail", __name__)

FT = fmt.FT
RADIUS_FT = (20, 300)
DEFAULT_RADIUS_FT = 60
FOUND = {"button": "We've found it", "auto": "Automatic"}
TEXT_MAX = {"title": 120, "details": 600, "story": 1200, "check": 200, "hint": 300}


def radius_ft(stop):
    m = stop.radius_m if stop is not None and stop.radius_m is not None else fmt.PLACE_RADIUS_M
    return int(round(m / FT))


def place_rows(route):
    """Each place as it will be once the drafts are saved: {stop, key, pos, draft, ref, role}, with
    role 'start' for the first, 'finish' for the last (with at least two), else ''."""
    items = stopstore.working_stops(route)
    found = [fmt.stop_from(r, n) for n, (r, _) in enumerate(items, 1)]
    fmt.resolve(found, stopstore.route_lines(route["version_text"], route["kind"]))
    rows = [{"stop": s, "key": s.key.upper(), "pos": row, "draft": state, "ref": positions.reference_point(row, None, s)}
            for s, (row, state) in zip(found, items) if s.kind == "place"]
    for i, r in enumerate(rows):
        r["role"] = "start" if i == 0 else "finish" if i == len(rows) - 1 and len(rows) > 1 else ""
    return rows


def role_label(role, n):
    return {"start": "Start", "finish": "Finish"}.get(role) or f"Place {n}"


def place_meta(r):
    """'Start · 60 ft · We've found it · check question · hint · captured ±4 m' for the list."""
    s, p = r["stop"], r["pos"]
    bits = [{"start": "Start", "finish": "Finish"}.get(r["role"]) or f"{s.points} pts"]
    bits.append(f"{radius_ft(s)} ft")
    bits.append(FOUND[s.found or "button"])
    if s.check:
        bits.append("check question")
    if s.hint:
        bits.append("hint")
    if not (s.details or p.get("photo")) and r["role"] != "start":
        bits.append("no clue yet")
    if p.get("lat") is not None and p.get("samples"):
        bits.append("captured" + (f" ±{units.fmt_distance(p['accuracy_m'])}" if p.get("accuracy_m") is not None else ""))
    elif p.get("lat") is not None or r["ref"] is not None:
        bits.append("position typed in")
    else:
        bits.append("needs a position")
    return " · ".join(bits)


def photo_url(name):
    return url_for("photo.get", name=name) if name else None


def _page(route, rows, sel=None, form=None, errors=(), status=200):
    rid = route["id"]
    by_key = {r["key"]: r for r in rows}
    nxt = None
    if sel and not sel.get("new"):
        keys = [r["key"] for r in rows]
        i = keys.index(sel["key"])
        nxt = keys[i + 1] if i + 1 < len(keys) else None
    v = None
    if sel:
        s = sel["row"]["stop"]
        if form is not None:
            v = {k: form.get(k, "") for k in ("title", "details", "story", "check", "answers", "hint", "points")}
            v.update(found=form.get("found") if form.get("found") in FOUND else "button",
                     radius_ft=form.get("radius_ft") or DEFAULT_RADIUS_FT)
        elif s is not None:
            v = {"title": s.text, "details": s.details, "story": s.story, "check": s.check, "answers": "; ".join(s.answers),
                 "hint": s.hint, "points": s.points, "found": s.found or "button", "radius_ft": radius_ft(s)}
        else:
            v = {"title": "", "details": "", "story": "", "check": "", "answers": "", "hint": "", "points": fmt.PLACE_POINTS,
                 "found": "button", "radius_ft": DEFAULT_RADIUS_FT}
    ordered = len(rows) > 2
    return render_template("places.html", route=route, rows=rows, sel=sel, form=form, v=v, errors=list(errors),
                           next_key=nxt, n_drafts=stopstore.n_drafts(rid), noun="places", FOUND=FOUND, radius_range=RADIUS_FT,
                           phone_qr=stop_editor.editor_qr(rid), editor_kind="places", role_label=role_label,
                           items=[(r["stop"], r["draft"], r["pos"]) for r in rows], ordered=ordered,
                           open_url=lambda key: url_for("trail.place", rid=rid, key=key),
                           meta=lambda st, row: place_meta(by_key[st.key.upper()]),
                           thumb=lambda row: photo_url(row.get("photo")), photo_url=photo_url,
                           add_url=url_for("trail.place", rid=rid, key="new"), add_label="+ Add a place",
                           empty="No places yet. Add the start first, standing there, then each place in order, "
                                 "and the finish last.",
                           stand_hint="Stand at the place itself (the headstone, the plaque) and hold still.",
                           pin_use="finding it", fmt=units.fmt_distance), status


@bp.route("/routes/<int:rid>/places")
@auth.login_required
def places(rid):
    route = stop_editor.editable(rid, "trail")
    return _page(route, place_rows(route))


def _photo(f, values, col, field, remove, problems):
    if f.get(remove):
        values[col] = None
    upload = request.files.get(field)
    if upload and upload.filename:
        try:
            values[col] = positions.save_photo(upload.read())
        except ValueError as err:
            problems.append(str(err))


@bp.route("/routes/<int:rid>/places/<key>", methods=["GET", "POST"])
@auth.login_required
def place(rid, key):
    """One place, saved as a draft; key 'new' adds one (at the end)."""
    route = stop_editor.editable(rid, "trail")
    rows = place_rows(route)
    new = key.lower() == "new"
    if new:
        n = len(rows) + 1
        key = stopstore.next_key(route, "P")
        seq = max((r["pos"]["seq"] or 0 for r in rows), default=0) + 1
        pos = dict({c: None for c in stopstore.COLS}, seq=seq, uid=stopstore.new_uid(), kind="place", place="",
                   options_json="{}", title="", details="", note="")
        row = {"stop": None, "key": key, "pos": pos, "draft": "new", "ref": None,
               "role": "start" if not rows else "finish"}
    else:
        n = next((i for i, r in enumerate(rows, 1) if r["key"] == key.upper()), None)
        if n is None:
            abort(404)
        row = rows[n - 1]
    sel = {"key": row["key"], "new": new, "n": n, "total": len(rows) + (1 if new else 0), "row": row}
    if request.method == "GET":
        return _page(route, rows, sel)
    f = request.form
    if f.get("action") == "delete" and not new:
        if row["draft"] == "new":
            db.run("DELETE FROM stop_drafts WHERE route_id = ? AND stop_key = ?", rid, row["key"])
        else:
            stopstore.put_draft(rid, row["key"], row["pos"], g.user["id"], deleted=True)
        flash(f"Deleted {row['key']}. Save version to make it final.")
        return redirect(url_for("trail.places", rid=rid))
    values, problems = dict(row["pos"]), []
    text = {}
    for name, most in TEXT_MAX.items():
        raw = f.get(name) or ""
        t = " ".join(raw.split()) if name in ("title", "check", "hint") else "\n".join(" ".join(x.split()) for x in raw.splitlines()).strip()
        if "|" in t:
            problems.append(f"The {'name' if name == 'title' else 'clue' if name == 'details' else name} can't contain |.")
        text[name] = t[:most]
    if not text["title"]:
        problems.append("Give the place a name (teams see it once they find it): Eliza Wren's headstone.")
    values["title"], values["details"] = text["title"], text["details"]
    opts = {}
    for name in ("story", "check", "hint"):
        if text[name]:
            opts[name] = text[name]
    answers = [a.strip() for a in (f.get("answers") or "").split(";") if a.strip()]
    if text["check"] and not answers:
        problems.append("Give the check question's answer (or several, separated by ;).")
    if answers and not text["check"]:
        problems.append("An answer needs its check question.")
    if answers:
        opts["answers"] = answers[:10]
    opts["found"] = f.get("found") if f.get("found") in FOUND else "button"
    if opts["found"] == "auto" and text["check"]:
        problems.append("A check question is asked when the team presses We've found it, so this place needs the button, "
                        "not Automatic.")
    try:
        pts = int((f.get("points") or "").strip())
        if not 1 <= pts <= 100:
            raise ValueError
        opts["points"] = pts
    except ValueError:
        problems.append("Points must be a whole number from 1 to 100.")
    raw = (f.get("radius_ft") or "").strip()
    try:
        ft = int(round(float(raw))) if raw else DEFAULT_RADIUS_FT
        if not RADIUS_FT[0] <= ft <= RADIUS_FT[1]:
            raise ValueError
        opts["radius_m"] = round(ft * FT, 1)
    except ValueError:
        problems.append(f"The radius must be {RADIUS_FT[0]} to {RADIUS_FT[1]} ft.")
    values["options_json"] = json.dumps(opts)
    _photo(f, values, "photo", "photo", "remove_photo", problems)
    _photo(f, values, "story_photo", "story_photo", "remove_story_photo", problems)
    f = stop_editor.read_position(f, values, problems)
    if not problems:                         # the same rules as a typed line
        s = fmt.stop_from(dict(values, stop_key=row["key"], kind="place"), 1)
        _, perrs, _ = fmt.parse_lines([(1, fmt.to_line(s))], ["place"])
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
        return redirect(url_for("trail.place", rid=rid, key=later[0] if later else "new"))
    return redirect(url_for("trail.places", rid=rid) + f"#{row['key']}")


# ---------------------------------------------------------------- the event: clue trail rules

def stages_status(e):
    import stages
    return stages.status(e)


def rules_context(e):
    import trail_play as play
    ps = play.places(e)
    keys = [s.key.upper() for s in ps]
    teams = db.all("SELECT * FROM teams WHERE event_id = ? ORDER BY id", e["id"])[:3]
    sample = []
    for t in teams:                    # what the first teams' orders are (or will be, when they start)
        st = play.state(t["id"])
        order = json.loads(st["order_json"]) if st else play._order(e, t, keys)
        sample.append((f"Car {t['car_no']}" if t["car_no"] is not None else t["name"], order, bool(st)))
    return {"r": play.rules(e), "orders": play.ORDERS, "scorings": play.SCORING, "n_places": max(0, len(ps) - 2), "sample": sample,
            "n_hints": sum(1 for s in ps[1:-1] if s.hint),
            "start": keys[0] if keys else None, "finish": keys[-1] if len(keys) > 1 else None,
            "editable": stages_status(e) not in ("closed", "cancelled"),
            "started": db.one("SELECT COUNT(*) AS n FROM trail_teams WHERE event_id = ?", e["id"])["n"]}


@bp.route("/events/<int:eid>/trail-rules", methods=["POST"])
@auth.login_required
def save_rules(eid):
    import live
    import trail_play as play
    e, route = live.organizer_event(eid, edit=True)
    if route["kind"] != "trail":
        abort(404)
    if stages_status(e) in ("closed", "cancelled"):
        abort(403)
    s = live.settings(e)
    r = play.rules(e)
    f = request.form
    if f.get("order") in play.ORDERS:
        r["order"] = f["order"]
    r["lost"] = f.get("lost") == "1"
    if f.get("scoring") in play.SCORING:
        r["scoring"] = f["scoring"]
    r["hints"], r["maps"] = f.get("hints") == "1", f.get("maps") == "1"
    for k in ("hint_cost", "map_cost"):
        try:
            v = int(f.get(k, r[k]))
            if not 0 <= v <= 100:
                raise ValueError
            r[k] = v
        except (TypeError, ValueError):
            flash("What help costs: a whole number of points from 0 to 100.")
            return redirect(url_for("events.event", eid=eid) + "#scoring")
    head = (f.get("head_at") or "").strip()[:5]
    if head and not play.TIME_RE.match(head):
        flash("Head to the finish at: a time like 12:30, or blank.")
        return redirect(url_for("events.event", eid=eid) + "#scoring")
    r["head_at"] = head
    s["trail"] = r
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    flash("Clue trail rules saved.")
    return redirect(url_for("events.event", eid=eid) + "#scoring")


# ---------------------------------------------------------------- the event: by hand, and results

def _label(t):
    return f"Car {t['car_no']}" if t["car_no"] is not None else t["name"]


@bp.route("/events/<int:eid>/trail/team/<int:tid>", methods=["GET", "POST"])
@auth.login_required
def team_places(eid, tid):
    """An organizer's view of one team's trail: its places in its order, found or not (how, and
    the help used), what its track shows for the place it's looking for. Mark a place found by hand
    with a reason, or take a find back."""
    import checkins_auto
    import live
    import trail_play as play
    e, route = live.organizer_event(eid, edit=True)
    if route["kind"] != "trail":
        abort(404)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", tid, eid)
    if team is None:
        abort(404)
    st = stages_status(e)
    can_change = st == "active" or (st == "open" and team["prerun"])
    came = "results" if request.values.get("from") == "results" else "board"
    here = url_for("trail.team_places", eid=eid, tid=tid, **({"from": "results"} if came == "results" else {}))
    if request.method == "POST":
        if not can_change:
            abort(403)
        key = (request.form.get("key") or "").upper()
        reason = " ".join((request.form.get("reason") or "").split())[:160]
        if key not in {s.key.upper() for s in play.places(e)}:
            abort(400)
        if request.form.get("action") == "unmark":
            if play.unmark(e, team, key):
                flash(f"Took back {key} for {_label(team)}.")
        elif not reason:
            flash("Give a reason: it's kept with the find and shown on the board.")
        elif play.mark_found(e, team, key, g.user["id"], reason):
            flash(f"Marked {key} found for {_label(team)}.")
        return redirect(here)
    v = play.view(e, team)
    rows = []
    for i, s in enumerate(v["order"]):
        k = s.key.upper()
        a = v["found"].get(k)
        c = db.one("SELECT c.*, u.name AS by_name FROM checkins c LEFT JOIN users u ON u.id = c.recorded_by WHERE c.id = ?",
                   a["checkin_id"]) if a else None
        ev = None
        if a is None and s is v["current"]:
            ref = play.ref_of(e, k)
            if ref:
                d = checkins_auto.evidence(tid, ref[0], ref[1])
                ev = "no positions nearby" if d is None else f"track passed {units.fmt_distance(d, live.units_of(e))} away"
        rows.append({"stop": s, "key": k, "role": "start" if i == 0 else "finish" if i == len(v["order"]) - 1 else "",
                     "award": a, "checkin": c, "help": sorted(v["help"].get(k, ())), "current": s is v["current"],
                     "evidence": ev})
    return render_template("trail_team.html", e=e, team=team, v=v, rows=rows, can_change=can_change,
                           back=(url_for("photo.results", eid=eid), "results") if came == "results"
                           else (url_for("board.board", eid=eid), "live board"))


def results_view(e, route):
    """A clue trail's results for organizers and helpers (photo.results hands them here)."""
    import perms
    import trail_play as play
    d = play.standings(e)
    return render_template("trail_results.html", e=e, d=d, stage=stages_status(e),
                           can_edit=perms.can_edit_event(e, g.user) and stages_status(e) in ("open", "active"))


def results_csv(e):
    import csv
    import io

    import routeinfo
    import trail_play as play
    from flask import Response
    d = play.standings(e)
    keys = [s.key.upper() for s in d["places"]]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Place", "Car", "Team"] + (["Points"] if d["points"] else []) + ["Places found", "Hints", "Maps", "Ended"] +
               [f"{k} {s.text}".strip() for k, s in zip(keys, d["places"])])
    for r in d["rows"]:
        w.writerow([r["place_label"], r["team"]["car_no"] or "", r["team"]["name"]] + ([r["points"]] if d["points"] else []) +
                   [r["found"], r["hints"], r["maps"], {"finish": "finished", "lost": "asked the way"}.get(r["reason"] or "", "")] +
                   [(int(r["finds"][k]["points"]) if d["points"] else "found") if k in r["finds"] else "" for k in keys])
    name = routeinfo.file_name(e["title"], "_results.csv")
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def team_results(team, e):
    import trail_play as play
    d = play.standings(e)
    return render_template("play/trail_results.html", team=team, e=e, d=d, tv=play.view(e, team),
                           mine=next((r for r in d["rows"] if r["team"]["id"] == team["id"]), None))
