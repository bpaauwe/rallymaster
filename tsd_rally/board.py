"""The live board: what organizers and helpers watch while a live event runs.

  /events/<eid>/board            the page: counts, a map of the stops and teams, and the check-in feed
  /events/<eid>/board.json       the same, polled by the page every 15 s (GoDaddy has no WebSockets)
  /events/<eid>/board/checkin    a check-in by hand, for a team whose phone failed (helpers can too)
  /events/<eid>/board/checkin/<id>/remove   undo a check-in made by hand (organizers)
  /events/<eid>/board/merge      merge a duplicate team into another (organizers)

Teams are placed on the map where they last checked in: a photo rally's phones send nothing between
marks. A phone's visits to its run pages update teams.last_seen_at, so a team that goes quiet while
the event runs is flagged.
"""
import json
import uuid
from datetime import datetime, timezone

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

import auth
import db
import live
import perms
import photo_scoring as geo
import positions
import run
import stages
import tsd_live
import units

bp = Blueprint("board", __name__)

POLL_S = 15
STALE_MIN = 20          # a joined team not seen this long while the event runs is flagged
FEED_LIMIT = 200
LATE_S = 120            # a mark sent this long after it was made was queued offline
MAX_MANUAL_OFFSET_M = 2000


@bp.app_template_global()
def live_tabs(e):
    """The tabs across a live event's board, results and grading pages (_live_tabs.html)."""
    route = live.event_and_route(e["id"])[1]
    tabs = {"board": url_for("board.board", eid=e["id"]), "results": None, "grading": None, "pending": 0}
    if route["kind"] in ("photo", "hunt", "poker", "markers", "trail") or tsd_live.app_timed(e, route["kind"]):
        tabs["results"] = url_for("photo.results", eid=e["id"])
    if route["kind"] == "hunt" and perms.can_edit_event(e, g.user):
        import qa_views
        tabs["grading"] = url_for("qa.grading", eid=e["id"])
        tabs["pending"] = qa_views.scored(e)[2]["pending"]
    return tabs


def board_event(eid, edit=False):
    """(event, route) for the event's organizers (edit), or its helpers once it is active."""
    return live.organizer_event(eid, edit=edit)


def editable_board_event(eid):
    """Changing teams and check-ins by hand: organizers, while teams can change."""
    e, route = board_event(eid, edit=True)
    if not stages.teams_open(e):
        abort(403)
    return e, route


def _stops(e):
    """The event's stops that have a position, as dicts: key, name, lat, lon."""
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    out = []
    for s in run.event_stops(e):
        key = s.key.upper()
        ref = positions.reference_point(pos.get(key), over.get(key), s)
        out.append({"key": key, "name": s.text or key, "kind": s.kind,
                    "points": (s.points if s.points is not None else 5) if s.kind == "marker" else None,
                    "lat": ref[0] if ref else None, "lon": ref[1] if ref else None})
    return out


def _iso(stamp):
    """A stored UTC timestamp as ISO 8601, for the page to show in local time."""
    return stamp.replace(" ", "T") + "Z" if stamp else None


def _client_time(text):
    try:
        t = datetime.fromisoformat((text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _team_label(t):
    return (f"Car {t['car_no']} · " if t["car_no"] is not None else "") + t["name"]


def board_data(e, route):
    """Everything the board shows, as plain data."""
    u = live.units_of(e)
    fmt = lambda m: units.fmt_distance(m, u)        # noqa: E731
    can_edit = perms.can_edit_event(e, g.user)
    stops = _stops(e)
    placed = [s for s in stops if s["lat"] is not None]
    by_key = {s["key"]: s for s in stops}
    placed_keys = {s["key"] for s in placed}
    teams = live.teams_of(e["id"])
    team_by_id = {t["id"]: t for t in teams}
    checks = db.all("SELECT c.*, u.name AS by_name FROM checkins c LEFT JOIN users u ON u.id = c.recorded_by "
                    "WHERE c.event_id = ? ORDER BY c.server_ts DESC, c.id DESC", e["id"])
    now = db.now()
    running = stages.status(e) == "active" and stages.phase(e) == "running"

    reached, last = {}, {}
    for c in checks:
        reached.setdefault(c["team_id"], set()).add(c["stop_key"])
        last.setdefault(c["team_id"], c)                    # newest first
    team_rows, stale = [], []
    for t in teams:
        seen = t["last_seen_at"]
        idle = db.seconds_between(seen, now) / 60 if seen else None
        is_stale = running and t["joined_at"] is not None and idle is not None and idle >= STALE_MIN
        lc = last.get(t["id"])
        row = {"id": t["id"], "car": t["car_no"], "name": t["name"], "label": _team_label(t), "source": t["source"],
               "test": bool(t["prerun"]),
               "driver": t["driver"], "navigator": t["navigator"],
               "joined": t["joined_at"] is not None, "last_seen": _iso(seen),
               "idle_min": None if idle is None else int(idle), "stale": is_stale,
               "reached": len(reached.get(t["id"], set()) & placed_keys),
               "lat": lc["lat"] if lc and (lc["lat"], lc["lon"]) != (0.0, 0.0) else None,      # 0,0: dealt with
               "lon": lc["lon"] if lc and (lc["lat"], lc["lon"]) != (0.0, 0.0) else None,      # no position known
               "last_stop": lc["stop_key"] if lc else None, "last_time": _iso(lc["server_ts"]) if lc else None}
        team_rows.append(row)
        if is_stale:
            stale.append(row)
    stale.sort(key=lambda r: -r["idle_min"])

    feed = []
    for c in checks[:FEED_LIMIT]:
        t = team_by_id.get(c["team_id"])
        s = by_key.get(c["stop_key"])
        dist = geo.haversine_m(c["lat"], c["lon"], s["lat"], s["lon"]) if s and s["lat"] is not None else None
        sent_late = None
        made = _client_time(c["client_ts"])
        if made is not None and (db.parse_ts(c["server_ts"]) - made).total_seconds() >= LATE_S:
            sent_late = _iso(c["server_ts"])
        when = made.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if made else _iso(c["server_ts"])
        feed.append({"type": "checkin", "id": c["id"], "time": when,
                     "team_id": c["team_id"], "team": _team_label(t) if t else "?", "test": bool(t and t["prerun"]),
                     "stop": c["stop_key"], "stop_name": s["name"] if s else c["stop_key"],
                     "source": c["source"], "accuracy": fmt(c["accuracy_m"]) if c["accuracy_m"] is not None else "",
                     "distance": fmt(dist) if dist is not None else "", "sent_late": sent_late,
                     "by": c["by_name"] or "", "note": c["note"],
                     "can_remove": can_edit and c["source"] == "staff"})
    for t in teams:
        if t["source"] == "self":
            feed.append({"type": "signup", "time": _iso(t["created_at"]), "team_id": t["id"], "team": _team_label(t)})
    qa_part = _qa_board(e, teams, team_by_id, can_edit) if route["kind"] == "hunt" else None
    poker_part = (_poker_board(e, teams, can_edit, running) if route["kind"] == "poker"
                  else _markers_board(e, teams, can_edit, running) if route["kind"] == "markers"
                  else _trail_board(e, teams, can_edit, running) if route["kind"] == "trail"
                  else _tsd_board(e, teams, can_edit, running) if tsd_live.app_timed(e, route["kind"]) else None)
    if poker_part and "stops" in poker_part:            # a TSD rally: its checkpoints, not the route's stops
        stops = poker_part["stops"]
    if poker_part:
        for r in team_rows:
            r.update(poker_part["per_team"][r["id"]])
        stale = [r for r in team_rows if r["stale"]]
        stale.sort(key=lambda r: -(r["idle_min"] or 0))
    if qa_part:
        feed += qa_part["feed"]
        for r in team_rows:
            r["reached"] = qa_part["answered"].get(r["id"], 0)
            r.update(qa_part["per_team"].get(r["id"], {"answers": [], "pending": 0, "points": 0}))
    feed.sort(key=lambda f: f["time"] or "", reverse=True)
    box = _area(e, team_rows, route["kind"], running)

    finished = sum(1 for r in team_rows if placed and r["reached"] >= len(placed))
    counts = {"teams": len(teams), "joined": sum(1 for r in team_rows if r["joined"]),
              "reached": sum(r["reached"] for r in team_rows), "possible": len(teams) * len(placed),
              "finished": finished, "stale": len(stale), "outside": sum(1 for r in team_rows if r.get("outside"))}
    if poker_part:
        counts.update(reached=poker_part["dealt"], possible=len(teams) * poker_part["n_stops"],
                      finished=sum(1 for r in team_rows if r["finished"]), stale=len(stale),
                      flagged=sum(1 for r in team_rows if r["missed_flag"]))
        if route["kind"] == "markers":
            counts.update(possible=0, off=poker_part["off"])
        if route["kind"] == "tsd":
            counts.update(possible=0, reached=poker_part["passes"], off=poker_part["off"], flagged=poker_part["flagged"])
        if route["kind"] == "trail":
            counts.update(possible=0, started=poker_part["started"], finished=poker_part["finished"],
                          lost=poker_part["lost"], stuck=poker_part["stuck"])
    if qa_part:
        n_q = qa_part["questions"]
        counts.update(possible=len(teams) * n_q, pending=qa_part["pending"],
                      finished=sum(1 for r in team_rows if n_q and r["reached"] >= n_q))
    return {
        "event": {"id": e["id"], "title": e["title"], "status": stages.status(e),
                  "status_label": stages.label(e) + (" · " + stages.PHASES[stages.phase(e)] if stages.status(e) == "active" else ""),
                  "running": running, "live_until": e["live_until"] or ""},
        "now": _iso(now), "poll_s": POLL_S, "stale_min": STALE_MIN, "units": u,
        "unit_label": "m" if u == "metric" else "ft",
        "can_edit": can_edit and stages.teams_open(e),
        "can_check_in": stages.status(e) == "active" and stages.phase(e) in ("running", "scoring") and route["kind"] not in ("hunt", "poker", "markers", "trail", "tsd"),
        "stop_word": {"photo": "spot", "hunt": "question", "poker": "card stop", "markers": "marker", "trail": "place",
                      "tsd": "checkpoint"}.get(route["kind"], "stop"),
        "shoe": poker_part.get("shoe") if poker_part else None, "no_fix_min": NO_FIX_MIN,
        "kind": route["kind"] if route["kind"] != "tsd" or tsd_live.app_timed(e, "tsd") else "tsd-richta", "map": route["kind"] != "hunt" or box is not None,   # a Q&A rally places nothing
        "area": list(box) if box else None,
        "questions": qa_part["questions"] if qa_part else 0,
        "grading_url": url_for("qa.grading", eid=e["id"]) if qa_part and can_edit else "",
        "to_grade": qa_part["to_grade"] if qa_part else [],
        "counts": counts,
        "stops": stops, "teams": team_rows, "stale": stale, "feed": feed,
    }


def _area(e, team_rows, kind, running):
    """The event area, if it's on: each team row gets outside (and outside_min) while the event runs,
    and a photo or Q&A rally's team rows get where the phone last was (they have no other track)."""
    import area
    import checkins_auto
    box = area.of(e)
    if box is None:
        return None
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    for r in team_rows:
        mins = area.now_outside(box, r["id"], now_ms) if running else None
        r.update(outside=mins is not None, outside_min=mins)
        if kind in ("photo", "hunt"):
            fix = checkins_auto.last_fix(r["id"])
            if fix is not None and (r.get("last_fix") is None):
                r.update(lat=fix["lat"], lon=fix["lon"],
                         last_fix=_iso(datetime.fromtimestamp(fix["at_ms"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
    return box


NO_FIX_MIN = 5          # a poker run team whose phone sent no position this long while running is flagged


def _poker_board(e, teams, can_edit, running):
    """A poker run's part of the board: each team's cards and best hand, where its phone last was,
    teams gone quiet (no positions for 5 minutes while the event runs and stops are automatic),
    finished teams over the missed-stop allowance with what their track shows, and the shoe."""
    import checkins_auto
    import poker_deal
    import poker_hands
    u = live.units_of(e)
    stops_ = poker_deal.card_stops(e)
    tracks = checkins_auto.tracks(e)
    allowance = poker_deal.rules(e)["missed"]
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    cards = {}
    for a in db.all("SELECT a.team_id, a.value_json, a.stop_key, c.source FROM awards a JOIN checkins c ON c.id = a.checkin_id "
                    "WHERE a.event_id = ? ORDER BY a.id", e["id"]):
        cards.setdefault(a["team_id"], []).append({"card": json.loads(a["value_json"])["card"], "stop": a["stop_key"],
                                                   "source": a["source"]})
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    per_team, dealt = {}, 0
    for t in teams:
        mine = cards.get(t["id"], [])
        dealt += len(mine)
        values = [c["card"] for c in mine]
        fix = checkins_auto.last_fix(t["id"])
        quiet = None if fix is None else int((now_ms - fix["at_ms"]) / 60000)
        finished = poker_deal.finished(e, t)
        gone = poker_deal.missed(e, t) if finished else []
        evidence = []
        if len(gone) > allowance:
            for s in gone:
                k = s.key.upper()
                ref = positions.reference_point(pos.get(k), over.get(k), s) if s.how != "staff" else None
                d = checkins_auto.evidence(t["id"], *ref) if ref else None
                evidence.append({"key": k, "name": s.text or k,
                                 "what": "staffed" if s.how == "staff" else "no fixes nearby" if d is None
                                 else "track passed " + units.fmt_distance(d, u) + " away"})
        row = {"cards": [{"card": c["card"], "short": poker_hands.short(c["card"]), "red": poker_hands.is_red(c["card"]),
                          "stop": c["stop"], "source": c["source"]} for c in mine],
               "hand": poker_hands.describe(values) if values else "No cards yet",
               "finished": finished, "missed": len(gone), "missed_flag": len(gone) > allowance, "evidence": evidence,
               "last_fix": _iso(datetime.fromtimestamp(fix["at_ms"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")) if fix else None,
               "deal_url": url_for("poker.deal_by_hand", eid=e["id"], tid=t["id"]) if can_edit else ""}
        if fix is not None:
            row.update(lat=fix["lat"], lon=fix["lon"])
        if tracks and running and t["joined_at"] is not None and not finished:
            idle = quiet if quiet is not None else (int(db.seconds_between(t["joined_at"], db.now()) // 60))
            row.update(stale=idle >= NO_FIX_MIN, idle_min=idle)
        else:
            row["stale"] = False
        per_team[t["id"]] = row
    left = db.one("SELECT COUNT(*) n FROM poker_shoe WHERE event_id = ? AND deck_key = 'main' "
                  "AND dealt_at IS NULL", e["id"])["n"]
    size = db.one("SELECT COUNT(*) n FROM poker_shoe WHERE event_id = ? AND deck_key = 'main'", e["id"])["n"]
    shoe = (f"shoe: {size // 52} deck{'s' if size // 52 != 1 else ''}, {left} cards left" if size
            else "shoe: shuffled at the first card") if poker_deal.rules(e)["deck"] == "shared" else "a fresh deck per team"
    return {"per_team": per_team, "dealt": dealt, "n_stops": len(stops_), "shoe": shoe}


def _last_fix_row(e, t, tracks, running, finished=False):
    """Where the team's phone last was, and whether it has gone quiet (no position for 5 minutes
    while the event runs)."""
    import checkins_auto
    fix = checkins_auto.last_fix(t["id"])
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    quiet = None if fix is None else int((now_ms - fix["at_ms"]) / 60000)
    row = {"last_fix": _iso(datetime.fromtimestamp(fix["at_ms"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")) if fix else None}
    if fix is not None:
        row.update(lat=fix["lat"], lon=fix["lon"])
    if tracks and running and t["joined_at"] is not None and not finished:
        idle = quiet if quiet is not None else (int(db.seconds_between(t["joined_at"], db.now()) // 60))
        row.update(stale=idle >= NO_FIX_MIN, idle_min=idle)
    else:
        row["stale"] = False
    return row


def _markers_board(e, teams, can_edit, running):
    """A course marker rally's part of the board: each team's markers found (on course, off course,
    message only), its total so far, and where its phone last was."""
    import checkins_auto
    import markers_play
    tracks = checkins_auto.tracks(e)
    names = {s.key.upper(): s.text or s.key.upper() for s in markers_play.marker_stops(e)}
    got = {}
    for a in db.all("SELECT a.team_id, a.stop_key, a.points, c.source FROM awards a JOIN checkins c ON c.id = a.checkin_id "
                    "WHERE a.event_id = ? ORDER BY COALESCE(c.client_ts, c.server_ts), a.id", e["id"]):
        p = markers_play._num(a["points"]) or 0
        got.setdefault(a["team_id"], []).append({"key": a["stop_key"], "name": names.get(a["stop_key"], a["stop_key"]),
                                                  "points": p, "kind": "on" if p > 0 else "off" if p < 0 else "msg",
                                                  "by_hand": a["source"] == "staff"})
    per_team, found, off = {}, 0, 0
    for t in teams:
        mine = got.get(t["id"], [])
        found += len(mine)
        off += sum(1 for m in mine if m["kind"] == "off")
        row = {"found": mine, "total": sum(m["points"] for m in mine),
               "n_on": sum(1 for m in mine if m["kind"] == "on"), "n_off": sum(1 for m in mine if m["kind"] == "off"),
               "finished": False, "missed": 0, "missed_flag": False, "evidence": [],
               "award_url": url_for("markers.team_markers", eid=e["id"], tid=t["id"]) if can_edit else ""}
        row.update(_last_fix_row(e, t, tracks, running))
        per_team[t["id"]] = row
    return {"per_team": per_team, "dealt": found, "n_stops": len(names), "off": off}


def _trail_board(e, teams, can_edit, running):
    """A clue trail's part of the board: each team's places in its own order (found, found with
    help, looking now), the place it's looking for, its points, where its phone last was, and flags
    for a team stuck on one clue a long time or that asked the way to the finish."""
    import checkins_auto
    import trail_play
    r = trail_play.rules(e)
    tracks = checkins_auto.tracks(e)
    per_team, started, finished, lost, stuck = {}, 0, 0, 0, 0
    now = datetime.now(timezone.utc).timestamp()
    for t in teams:
        v = trail_play.view(e, t)
        dots = []
        for s in v["order"][1:]:
            k = s.key.upper()
            a = v["found"].get(k)
            state = ("help" if v["help"].get(k) else "found") if a else ("current" if s is v["current"] else
                                                                           "lost" if v["reason"] == "lost" else "todo")
            dots.append({"key": k, "name": s.text, "state": state, "help": sorted(v["help"].get(k, ()))})
        since = None
        if v["started"] and not v["ended"] and running:
            last = max([trail_play._ts(v["started_at"])] + [trail_play._ts(a["created_at"]) for a in v["found"].values()],
                       key=lambda x: x or 0)
            since = int((now - last) / 60) if last else None
        is_stuck = since is not None and since >= trail_play.STUCK_MIN
        started += v["started"]
        finished += v["reason"] == "finish"
        lost += v["reason"] == "lost"
        stuck += is_stuck
        row = {"trail": dots, "points": v["points"], "show_points": r["scoring"] == "points", "n_found": v["n_found"],
               "n_places": v["n_places"], "started": v["started"], "reason": v["reason"],
               "looking_for": (v["current"].text if v["current"] is not None else
                               "Finished" if v["reason"] == "finish" else "Heading to the finish" if v["reason"] == "lost"
                               else "Not started"),
               "since_min": since, "stuck": is_stuck, "finished": v["reason"] == "finish", "missed": 0, "missed_flag": False,
               "evidence": [],
               "award_url": url_for("trail.team_places", eid=e["id"], tid=t["id"]) if can_edit else ""}
        row.update(_last_fix_row(e, t, tracks, running, finished=v["ended"]))
        per_team[t["id"]] = row
    return {"per_team": per_team, "dealt": sum(r["n_found"] for r in per_team.values()), "n_stops": 0,
            "started": started, "finished": finished, "lost": lost, "stuck": stuck}


def _tsd_board(e, teams, can_edit, running):
    """A TSD rally timed by Car Rallys: tsd_results.board_part, with the fields every board row has."""
    import tsd_results
    part = tsd_results.board_part(e, teams, can_edit, running, _last_fix_row)
    for r in part["per_team"].values():
        r.update(missed=0, missed_flag=r["tsd_far"] or bool(r["tsd_off"]) or r["tsd_shared"], finished=False, evidence=[])
    return part


def _qa_board(e, teams, team_by_id, can_edit):
    """A Q&A rally's part of the board: every answer as it came in, how many questions each team has
    answered, and how many answers wait to be graded."""
    import qa
    import qa_views
    questions, _, d = qa_views.scored(e)
    by_key = {q.key.upper(): q for q in questions}
    current = {c["answer_id"]: c for cells in d["cells"].values() for c in cells.values() if c["answer_id"]}
    feed = []
    for a in db.all("SELECT * FROM answers WHERE event_id = ? ORDER BY server_ts DESC, id DESC LIMIT ?", e["id"], FEED_LIMIT):
        t, q = team_by_id.get(a["team_id"]), by_key.get(a["question_key"])
        if t is None or q is None:
            continue
        late = (db.parse_ts(a["server_ts"]) - db.parse_ts(a["answered_at"])).total_seconds() >= LATE_S
        feed.append({"type": "answer", "id": a["id"], "time": _iso(a["answered_at"]), "team_id": t["id"],
                     "team": _team_label(t), "test": bool(t["prerun"]), "stop": q.key.upper(), "stop_name": q.text,
                     "text": "sent a photo" if a["photo"] else (a["text"] or "cleared the answer"),
                     "verdict": current[a["id"]]["verdict"] if a["id"] in current else "replaced",
                     "photo": bool(a["photo"]), "plain": bool(a["photo"]) or not a["text"], "sent_late": _iso(a["server_ts"]) if late else None,
                     "grade_url": url_for("qa.panel", eid=e["id"], q=q.key.upper()) if can_edit else ""})
    answered = {t["id"]: sum(1 for c in d["cells"].get(t["id"], {}).values() if c["text"]) for t in teams}
    when = {a["id"]: dict(a) for a in db.all("SELECT id, answered_at, photo FROM answers WHERE event_id = ?", e["id"])}
    per_team = {}
    for t in teams:
        rows = []
        for s in d["questions"]:
            c = d["cells"].get(t["id"], {}).get(s["key"])
            if not c or not c["text"]:
                continue
            a = when.get(c["answer_id"]) or {}
            rows.append({"key": s["key"], "question": s["q"].text, "text": "a photo" if a.get("photo") else c["text"],
                         "plain": bool(a.get("photo")), "verdict": c["verdict"], "points": c["points"],
                         "time": _iso(a.get("answered_at")),
                         "grade_url": url_for("qa.panel", eid=e["id"], q=s["key"]) if can_edit else ""})
        per_team[t["id"]] = {"answers": rows, "pending": sum(1 for r in rows if r["verdict"] == "pending"),
                             "points": sum(r["points"] for r in rows)}
    to_grade = [{"key": s["key"], "text": s["q"].text, "pending": s["pending"],
                 "url": url_for("qa.panel", eid=e["id"], q=s["key"]) if can_edit else ""}
                for s in d["questions"] if s["pending"]]
    return {"feed": feed, "answered": answered, "pending": d["pending"], "questions": len(questions), "to_grade": to_grade,
            "per_team": per_team}


@bp.route("/events/<int:eid>/board")
@auth.login_required
def board(eid):
    e, route = board_event(eid)
    data = board_data(e, route)
    return render_template("board.html", e=e, route=route, data=data,
                           results_url=url_for("photo.results", eid=eid) if route["kind"] in ("photo", "hunt", "poker", "markers", "trail")
                           or tsd_live.app_timed(e, route["kind"]) else None)


@bp.route("/events/<int:eid>/board.json")
@auth.login_required
def board_json(eid):
    e, route = board_event(eid)
    resp = jsonify(board_data(e, route))
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _back(eid):
    return redirect(url_for("board.board", eid=eid))


@bp.route("/events/<int:eid>/board/checkin", methods=["POST"])
@auth.login_required
def manual_checkin(eid):
    """Check a team in by hand: at the stop's pin, or a given distance from it (what a helper saw, or
    what the team's phone showed). Logged with who made it, and counted like a mark."""
    e, route = board_event(eid)
    f = request.form
    if not (stages.status(e) == "active" and stages.phase(e) in ("running", "scoring")):
        flash("Check-ins by hand are for while the event runs, or while you check results.")
        return _back(eid)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", f.get("team_id", type=int), eid)
    stop = next((s for s in _stops(e) if s["key"] == (f.get("stop") or "").upper()), None)
    if team is None or stop is None:
        flash("Choose a team and a stop.")
        return _back(eid)
    if stop["lat"] is None:
        flash(f"{stop['key']} has no position yet, so a check-in there can't be placed.")
        return _back(eid)
    text = (f.get("distance") or "").strip()
    meters = 0.0
    if text:
        try:
            value = float(text)
        except ValueError:
            value = -1
        if not 0 <= value:
            flash("The distance is a number of " + ("meters." if live.units_of(e) == "metric" else "feet."))
            return _back(eid)
        meters = value if live.units_of(e) == "metric" else value * units.FT
        if meters > MAX_MANUAL_OFFSET_M:
            flash("That distance is too far from the stop.")
            return _back(eid)
    lat, lon = geo.move(stop["lat"], stop["lon"], 0.0, meters)      # due north of the pin: only the distance matters
    stamp = db.now()
    db.insert("checkins", event_id=eid, team_id=team["id"], stop_key=stop["key"], lat=lat, lon=lon,
              accuracy_m=None, n_samples=None, source="staff", client_ts=None, server_ts=stamp,
              client_uuid="staff-" + str(uuid.uuid4()), recorded_by=g.user["id"], note=(f.get("note") or "").strip()[:200])
    where = "at the pin" if not meters else units.fmt_distance(meters, live.units_of(e)) + " from the pin"
    flash(f"Checked {_team_label(team)} in at {stop['key']}, {where}.")
    return _back(eid)


@bp.route("/events/<int:eid>/board/checkin/<int:cid>/remove", methods=["POST"])
@auth.login_required
def remove_checkin(eid, cid):
    editable_board_event(eid)
    c = db.one("SELECT * FROM checkins WHERE id = ? AND event_id = ?", cid, eid)
    if c is None:
        abort(404)
    if c["source"] != "staff":
        abort(403)            # a team's own marks are kept; scoring decides which counts
    db.run("DELETE FROM checkins WHERE id = ?", cid)
    flash(f"Removed the check-in by hand at {c['stop_key']}.")
    return _back(eid)


@bp.route("/events/<int:eid>/board/merge", methods=["POST"])
@auth.login_required
def merge(eid):
    """Merge a duplicate team (two phones in one car that each signed up, say) into another: its
    check-ins move over, its phones follow, and its code stops working."""
    board_event(eid, edit=True)
    f = request.form
    old = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", f.get("team_id", type=int), eid)
    new = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", f.get("into", type=int), eid)
    if old is None or new is None or old["id"] == new["id"]:
        flash("Choose the team to merge it into.")
        return _back(eid)
    stamp = db.now()
    con = db.get()
    con.execute("UPDATE checkins SET team_id = ? WHERE team_id = ?", (new["id"], old["id"]))
    con.execute("UPDATE team_merges SET new_team_id = ? WHERE new_team_id = ?", (new["id"], old["id"]))
    con.execute("INSERT OR REPLACE INTO team_merges (old_team_id, new_team_id, event_id, merged_by, merged_at) "
                "VALUES (?, ?, ?, ?, ?)", (old["id"], new["id"], eid, g.user["id"], stamp))
    joined = min(x for x in (old["joined_at"], new["joined_at"]) if x) if old["joined_at"] or new["joined_at"] else None
    seen = max(x for x in (old["last_seen_at"], new["last_seen_at"]) if x) if old["last_seen_at"] or new["last_seen_at"] else None
    con.execute("UPDATE teams SET joined_at = ?, last_seen_at = ?, updated_at = ? WHERE id = ?",
                (joined, seen, stamp, new["id"]))
    con.execute("DELETE FROM teams WHERE id = ?", (old["id"],))
    con.commit()
    stages.sync_car_count(eid)
    flash(f"Merged {_team_label(old)} into {_team_label(new)}. Its phones are now on {new['name']}.")
    return _back(eid)
