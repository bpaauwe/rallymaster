"""Results of a TSD rally timed by Car Rallys (1.3.0; docs/design/live-events.md, Phase 9, step 5).

Each car's points at each checkpoint come from its time there (tsd_times: from its phone, or set by hand)
and when it was due (tsd_timing.due_times, from its own out times and checkpoint times):

  timing control   the event's points per second (or 1/100 minute) early or late, at most the cap
  off course       the off-course penalty if the car passed it, else nothing
  time check       never scored
  missed           the missed checkpoint score: no time, once the results count (the event is scoring
                   or closed), or marked missed by hand
  thrown out       counts for no one (settings.tsd.thrown_out: {line: reason}), though its times still serve
                   as "the last checkpoint" for the next one, since that's how the cars were timed

Lowest total wins, by class and for all cars. Ties are shown as ties (2=); within one, cars with more
checkpoints on time come first, then the one whose worst checkpoint is better (and so on down).
Scores are worked out when shown, so nothing needs recalculating when a setting or a time changes.
"""
import csv
import io
import json

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import live
import measuring
import perms
import routeinfo
import stages
import tsd_live
import tsd_timing

bp = Blueprint("tsd_results", __name__)


def thrown_out(e):
    got = (live.settings(e).get("tsd") or {}).get("thrown_out") or {}
    return {int(k): v for k, v in got.items()} if isinstance(got, dict) else {}


def final(e):
    """Do unreached checkpoints count as missed yet? Once the event is scoring or closed."""
    st = stages.status(e)
    return st == "closed" or (st == "active" and stages.phase(e) == "scoring")


def controls(e):
    """(segments, [control]) for the event's route: every checkpoint, with its tag, kind and section."""
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    segments, _ = tsd_timing.timed_route(routeinfo.split_header(v["text"])[1], tsd_live.car_zero(e))
    tags = measuring.control_tags(segments)
    out = []
    for si, seg in enumerate(segments):
        for r in seg.rows:
            if r.is_cp:
                out.append({"line": r.line_no, "tag": tags[r.line_no], "kind": r.cp_kind, "name": measuring.plain(r.instruction),
                            "kind_name": tsd_live_kind(r.cp_kind), "where": list(r.where) if r.where else None,
                            "untimed": r.cp_sec is None and r.cp_kind != "off", "section": si})
    return segments, out


def tsd_live_kind(kind):
    return {"last": "from the last checkpoint", "out": "from the out", "off": "off course", "check": "time check"}.get(kind, "")


def _clock(sec):
    if sec is None:
        return ""
    s = int(sec + 1e-6)
    return f"{s // 3600 % 24:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def team_card(e, team, segments, cs, sc, thrown, is_final, times=None, outs=None):
    """One car's checkpoints: [{c, at, due, diff, points, state, source, reason}], its total and the like."""
    times = times if times is not None else {r["line"]: r for r in db.all("SELECT * FROM tsd_times WHERE team_id = ?", team["id"])}
    outs = outs if outs is not None else {r["line"]: r["out"] for r in db.all("SELECT * FROM tsd_outs WHERE team_id = ?", team["id"])}
    passed = {line: t["at"] for line, t in times.items() if t["at"] is not None}
    due = tsd_timing.due_times(segments, team["car_no"] or 0, outs, passed, shift=team["tsd_shift"] or 0)
    rows, total, zeros, scored = [], 0, 0, []
    for c in cs:
        t = times.get(c["line"])
        at = t["at"] if t else None
        d = due.get(c["line"])
        row = {"c": c, "at": at, "due": d, "diff": None, "points": None, "state": "", "source": t["source"] if t else "",
               "reason": t["reason"] if t else "", "thrown": c["line"] in thrown, "hand": bool(t and t["source"] == "hand")}
        if c["kind"] == "check":
            row["state"] = "check"
            if at is not None and d is not None:
                row["diff"] = at - d
        elif c["kind"] == "off":
            row["state"] = "off" if at is not None else ""
            row["points"] = sc["off_course"] if at is not None else 0
        elif at is not None and d is not None:
            row["diff"] = at - d
            row["points"] = tsd_live.points(row["diff"], sc)
            row["state"] = "ontime" if row["points"] == 0 else "early" if row["diff"] < 0 else "late"
        elif (t and t["at"] is None) or (at is None and is_final):
            row["state"], row["points"] = "missed", sc["missed"]
        elif at is not None:                            # passed, but its section's out time isn't known
            row["state"] = "nodue"
        if row["points"] is not None and not row["thrown"]:
            total += row["points"]
            if c["kind"] in ("last", "out"):
                scored.append(row["points"])
                zeros += row["points"] == 0
        rows.append(row)
    last = max((r for r in rows if r["at"] is not None), key=lambda r: r["at"], default=None)
    off_pts = sum(r["points"] for r in rows if r["state"] == "off" and not r["thrown"])
    return {"team": team, "rows": rows, "by": {r["c"]["line"]: r for r in rows}, "off_points": off_pts, "total": total, "zeros": zeros, "worst": sorted(scored, reverse=True),
            "last": last, "outs": outs}


def ranked(cards):
    """Place labels: lowest total first; ties shared ("2="); within a tie, more zeros first, then the
    better worst checkpoint (then the next worst, and so on)."""
    cards = sorted(cards, key=lambda r: (r["total"], -r["zeros"], r["worst"]))
    place, i = [], 0
    while i < len(cards):
        j = i
        while j + 1 < len(cards) and cards[j + 1]["total"] == cards[i]["total"]:
            j += 1
        label = f"{i + 1}=" if j > i else str(i + 1)
        for k in range(i, j + 1):
            place.append(dict(cards[k], place=label))
        i = j + 1
    return place


def standings(e):
    segments, cs = controls(e)
    sc = tsd_live.scoring(e)
    thrown = thrown_out(e)
    is_final = final(e)
    teams = live.teams_of(e["id"])
    times, outs = {}, {}
    for r in db.all("SELECT * FROM tsd_times WHERE event_id = ?", e["id"]):
        times.setdefault(r["team_id"], {})[r["line"]] = r
    for r in db.all("SELECT * FROM tsd_outs WHERE event_id = ?", e["id"]):
        outs.setdefault(r["team_id"], {})[r["line"]] = r["out"]
    cards = [team_card(e, t, segments, cs, sc, thrown, is_final, times.get(t["id"], {}), outs.get(t["id"], {})) for t in teams]
    classes = tsd_live.classes(e["club_id"])
    by_class = [{"id": c["id"], "name": c["name"], "rows": ranked([x for x in cards if x["team"]["class_id"] == c["id"]])}
                for c in classes]
    if classes and any(x["team"]["class_id"] is None for x in cards):
        by_class.append({"id": None, "name": "No class", "rows": ranked([x for x in cards if x["team"]["class_id"] is None])})
    return {"controls": cs, "scored": [c for c in cs if c["kind"] != "check"], "scoring": sc, "thrown": thrown,
            "final": is_final, "all": ranked(cards), "classes": by_class, "cards": {x["team"]["id"]: x for x in cards}}


def tsd_event(eid, edit=False):
    e, route = live.organizer_event(eid, edit=edit)
    if not tsd_live.app_timed(e, route["kind"]):
        abort(404)
    return e, route


def results_view(e, route):
    """The results page (photo.results hands a TSD event timed by Car Rallys here)."""
    d = standings(e)
    tabs = [dict(k, key="none" if k["id"] is None else str(k["id"])) for k in d["classes"]] + \
        [{"id": "all", "key": "all", "name": "All cars", "rows": d["all"]}]
    tab = request.args.get("class") or (tabs[0]["key"] if d["classes"] else "all")
    shown = next((k for k in tabs if k["key"] == tab), tabs[-1])
    return render_template("tsd_results.html", e=e, d=d, tabs=tabs, shown=shown, tab=shown["key"], clock=_clock, stage=stages.status(e),
                           can_edit=perms.can_edit_event(e, g.user) and stages.status(e) in ("open", "active"),
                           kind_name=tsd_live_kind)


def results_csv(e):
    d = standings(e)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    cols = d["scored"]
    w.writerow(["Place", "Class place", "Class", "Car", "Team", "Total", "On time"] +
               [c["tag"] + (" (thrown out)" if c["line"] in d["thrown"] else "") for c in cols])
    class_place = {r["team"]["id"]: (k["name"], r["place"]) for k in d["classes"] for r in k["rows"]}
    for r in d["all"]:
        cname, cplace = class_place.get(r["team"]["id"], ("", ""))
        pts = {x["c"]["line"]: x for x in r["rows"]}
        w.writerow([r["place"], cplace, cname, r["team"]["car_no"] or "", r["team"]["name"], r["total"], r["zeros"]] +
                   ["" if pts[c["line"]]["points"] is None else pts[c["line"]]["points"] for c in cols])
    name = routeinfo.file_name(e["title"], "_results.csv")
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.route("/events/<int:eid>/tsd/team/<int:tid>")
@auth.login_required
def team_times(eid, tid):
    """A car's times: every checkpoint with how it's timed, when it was due and passed, the difference and the
    points; Set by hand…, with the car's track around a checkpoint as evidence."""
    e, route = tsd_event(eid)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", tid, eid)
    if team is None:
        abort(404)
    d = standings(e)
    card = d["cards"][tid]
    place = next((r["place"] for r in d["all"] if r["team"]["id"] == tid), "")
    fixes = db.all("SELECT lat, lon, at_ms FROM track_fixes WHERE event_id = ? AND team_id = ? AND flagged = 0 ORDER BY at_ms",
                   eid, tid)
    return render_template("tsd_team.html", e=e, team=team, card=card, place=place, d=d, clock=_clock,
                           test=test_text(e, team), can_restart=bool(team["prerun"]) and stages.status(e) == "open"
                           and perms.can_edit_event(e, g.user),
                           can_edit=perms.can_edit_event(e, g.user) and stages.status(e) in ("open", "active"),
                           edit=request.args.get("line", type=int), evidence=_evidence(card, fixes))


def _evidence(card, fixes):
    """{line: {near, before, after}} for each checkpoint a car has no phone time at: its phone's closest
    position to it, and the positions either side of that (a long gap means the phone lost signal), each
    {m (from the checkpoint), at (ISO, UTC)}; or {} when the phone sent no positions."""
    import checkins_auto
    from datetime import datetime, timezone

    def pt(f, c):
        return {"m": round(checkins_auto.distance_m(f["lat"], f["lon"], c["where"][0], c["where"][1])),
                "at": datetime.fromtimestamp(f["at_ms"] / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    out = {}
    for r in card["rows"]:
        c = r["c"]
        if not c["where"] or (r["at"] is not None and not r["hand"]):
            continue
        if not fixes:
            out[c["line"]] = {}
            continue
        i = min(range(len(fixes)), key=lambda k: checkins_auto.distance_m(fixes[k]["lat"], fixes[k]["lon"], *c["where"]))
        out[c["line"]] = {"near": pt(fixes[i], c), "before": pt(fixes[i - 1], c) if i > 0 else None,
                          "after": pt(fixes[i + 1], c) if i + 1 < len(fixes) else None}
    return out


def _parse_hms(text):
    try:
        parts = [int(x) for x in (text or "").strip().split(":")]
    except ValueError:
        return None
    if len(parts) == 2:
        parts.append(0)
    if len(parts) != 3 or not (0 <= parts[0] < 24 and 0 <= parts[1] < 60 and 0 <= parts[2] < 60):
        return None
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def _json(text, default):
    try:
        v = json.loads(text or "")
    except ValueError:
        return default
    return v if isinstance(v, type(default)) else default


def _hand_ev(old):
    """What a time set by hand keeps of the phone's: {phone_at, readings}, so it can go back."""
    return _json(old["evidence"], {}) if old is not None and old["source"] == "hand" else {}


@bp.route("/events/<int:eid>/tsd/team/<int:tid>/set", methods=["POST"])
@auth.login_required
def set_time(eid, tid):
    """Set a car's time at a checkpoint by hand, or mark it missed, with a reason; or go back to the phone's."""
    e, route = tsd_event(eid, edit=True)
    if stages.status(e) not in ("open", "active"):
        abort(403)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", tid, eid)
    if team is None:
        abort(404)
    f = request.form
    line = f.get("line", type=int)
    lines = {c["line"]: c for c in controls(e)[1]}
    if line not in lines:
        abort(400)
    back = redirect(url_for("tsd_results.team_times", eid=eid, tid=tid) + f"#cp{line}")
    old = db.one("SELECT * FROM tsd_times WHERE team_id = ? AND line = ?", tid, line)
    if f.get("action") == "phone":                    # back to what the phone recorded, if it did
        ev = _hand_ev(old)
        if old and old["source"] == "hand":
            if ev.get("phone_at") is not None:
                db.update("tsd_times", "id = ?", [old["id"]], at=ev["phone_at"], source="gps", reason="",
                          evidence=json.dumps(ev.get("readings", [])), recorded_by=None)
            else:
                db.run("DELETE FROM tsd_times WHERE id = ?", old["id"])
        flash(f"{lines[line]['tag']} is back to the phone's time." if old else "Nothing to undo.")
        return back
    reason = (f.get("reason") or "").strip()[:200]
    if not reason:
        flash("Give a reason: it shows on the car's times.")
        return back
    at = None
    if f.get("missed") != "1":
        at = _parse_hms(f.get("at"))
        if at is None:
            flash("Enter the time as hh:mm:ss, or mark it missed.")
            return back
    if old is None:
        db.insert("tsd_times", event_id=eid, team_id=tid, line=line, kind="cp", at=at, source="hand", reason=reason,
                  evidence="{}", recorded_by=g.user["id"], created_at=db.now())
    else:
        ev = {"phone_at": old["at"], "readings": _json(old["evidence"], [])} if old["source"] == "gps" else _hand_ev(old)
        db.update("tsd_times", "id = ?", [old["id"]], at=at, source="hand", reason=reason, evidence=json.dumps(ev),
                  recorded_by=g.user["id"])
    flash(f"{lines[line]['tag']}: {'missed' if at is None else 'passed at ' + _clock(at)}, set by hand.")
    return back


@bp.route("/events/<int:eid>/tsd/team/<int:tid>/restart", methods=["POST"])
@auth.login_required
def restart(eid, tid):
    """Start again: clear a pre-run team's test run (its times, out times and start), so it can drive again."""
    e, route = tsd_event(eid, edit=True)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", tid, eid)
    if team is None:
        abort(404)
    if not team["prerun"] or stages.status(e) != "open":
        abort(403)
    tsd_live.restart(team)
    flash(f"{team['name']}'s test run is cleared: it can start again when it's ready.")
    return redirect(url_for("tsd_results.team_times", eid=eid, tid=tid))


def test_text(e, team):
    """'Test run: started 13:41:00, 4 h 10 min after the event's time for car 99.' or ''."""
    if not team["prerun"] or team["tsd_shift"] is None:
        return ""
    sh = team["tsd_shift"]
    m = int(round(abs(sh) / 60))
    span = (f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min") if m else "on"
    when = "after" if sh > 0 else "before"
    return f"Test run: every out time and due time is moved {span} {when} the event's time for car {team['car_no'] or 0}."


@bp.route("/events/<int:eid>/tsd/throw", methods=["POST"])
@auth.login_required
def throw(eid):
    """Throw a checkpoint out for every car (with a reason), or put it back; the results recalculate."""
    e, route = tsd_event(eid, edit=True)
    if stages.status(e) not in ("open", "active"):
        abort(403)
    f = request.form
    line = f.get("line", type=int)
    tags = {c["line"]: c["tag"] for c in controls(e)[1]}
    if line not in tags:
        abort(400)
    s = live.settings(e)
    t = dict(s.get("tsd") or {})
    out = {str(k): v for k, v in (t.get("thrown_out") or {}).items()}
    if f.get("action") == "restore":
        out.pop(str(line), None)
        flash(f"{tags[line]} counts again.")
    else:
        reason = (f.get("reason") or "").strip()[:200]
        if not reason:
            flash("Give a reason for throwing it out.")
            return redirect(url_for("photo.results", eid=eid))
        out[str(line)] = reason
        flash(f"{tags[line]} is thrown out: it counts for no one.")
    t["thrown_out"] = out
    s["tsd"] = t
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    return redirect(url_for("photo.results", eid=eid, **({"class": f.get("tab")} if f.get("tab") else {})))


def board_part(e, teams, can_edit, running, last_fix_row):
    """The live board's part for a TSD rally: each car's last checkpoint and how it went, its points so far,
    and flags: more than 30 s off at its last checkpoint, an off-course checkpoint passed, a NEXTMIN out time
    it shares with another car (given by a phone without signal)."""
    import checkins_auto
    d = standings(e)
    tracks = checkins_auto.tracks(e)
    shared = set()
    given = {}
    for r in db.all("SELECT * FROM tsd_outs WHERE event_id = ?", e["id"]):
        given.setdefault((r["line"], r["out"]), []).append(r["team_id"])
    for teams_at in given.values():
        if len(teams_at) > 1:
            shared.update(teams_at)
    per_team, passes, off_teams = {}, 0, 0
    for t in teams:
        card = d["cards"][t["id"]]
        last = card["last"]
        n_passed = sum(1 for r in card["rows"] if r["at"] is not None)
        passes += n_passed
        offc = [r["c"]["tag"] for r in card["rows"] if r["state"] == "off" and not r["thrown"]]
        off_teams += bool(offc)
        far = last is not None and last["diff"] is not None and abs(last["diff"]) > 30 and last["c"]["kind"] in ("last", "out")
        row = {"tsd_last": last["c"]["tag"] if last else "", "tsd_last_at": _clock(last["at"]) if last else "",
               "tsd_last_state": last["state"] if last else "",
               "tsd_last_diff": round(last["diff"]) if last and last["diff"] is not None else None,
               "tsd_points": card["total"], "tsd_passed": n_passed, "tsd_off": offc, "tsd_far": far,
               "tsd_shared": t["id"] in shared, "tsd_test": test_text(e, t),
               "times_url": url_for("tsd_results.team_times", eid=e["id"], tid=t["id"])}
        row.update(last_fix_row(e, t, tracks, running))
        per_team[t["id"]] = row
    stops = [{"key": c["tag"], "name": c["name"], "kind": "cp", "points": None,
              "lat": c["where"][0] if c["where"] else None, "lon": c["where"][1] if c["where"] else None} for c in d["controls"]]
    return {"per_team": per_team, "passes": passes, "dealt": passes, "n_stops": 0, "off": off_teams, "stops": stops,
            "flagged": sum(1 for r in per_team.values() if r["tsd_far"] or r["tsd_off"] or r["tsd_shared"])}


def team_results(team, e):
    """A team's results on its phone, once published."""
    d = standings(e)
    card = d["cards"][team["id"]]
    cls = next((k for k in d["classes"] if any(r["team"]["id"] == team["id"] for r in k["rows"])), None)
    return render_template("play/tsd_results.html", team=team, e=e, d=d, card=card, cls=cls, clock=_clock,
                           place=next((r["place"] for r in d["all"] if r["team"]["id"] == team["id"]), ""))
