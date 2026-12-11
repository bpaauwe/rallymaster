"""The run page: what a team's phone shows and sends during a live event (ported from photo-rally).

  /team/               the team's page: its code, the event status, and the stops it marks by hand
  /team/route          the route instructions, as entrants see them (no [STOPS] section)
  /team/stop/<token>   one stop, with the Mark button while the event is running
  /team/mark           POST: one mark, idempotent on client_uuid so the phone can resend it
  /team/q/<token>      a Q&A rally's question, with the answer field while the team may answer
  /team/fixes          POST: a batch of where the phone has been (automatic check-ins, checkins_auto.py)
  /team/hand           a poker run team's cards, as JSON, for the phone to show new ones as they're dealt
  /team/markers        a course marker rally team's markers found, as JSON (markers_play.py)
  /team/qr/<token>     a poker run stop's printed QR code: the team gets its card there
  /team/trail/start    POST: a clue trail team starts its trail (trail_play.py)
  /team/trail/found    POST: We've found it: where the phone is, and the check question's answer
  /team/trail/lost     POST: Lost? Show us the way to the finish (ends the team's trail)
  /team/trail/help     POST: the current place's hint, or the place on a map (costs points)
  /team/answer         POST: one answer (Q&A rallies), idempotent on client_uuid; the latest counts.
                       A photo answer comes as a data: URL in JSON (so the JSON-only rule still keeps
                       other sites from posting); the phone has shrunk it, which also drops its EXIF
  /team/sw.js          the service worker (scope /team/): pages, photos and app files work offline
  /team/offline-manifest   what the phone saves for offline use (no positions in it)

Stops appear by a token, not their key: keys like P1, P2 would give away the order along the route,
and each team sees the stops in its own random order for the same reason. The token is derived
from the app's secret key, so it needs nothing stored and can't be guessed.

Marking (photo-rally's method): the team stops, presses Mark, and the phone samples GPS for about
8 seconds, keeps the best 60% of readings by accuracy, takes the median, and refuses if the car is
moving (gps.js, run.js). The mark is queued on the phone and sent when there's signal.
"""
import base64
import binascii
import hashlib
import hmac
import json
import math
import re
import sqlite3

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)

import checkins_auto
import db
import live
import markers_play
import poker_deal
import poker_hands
import positions
import qa
import qr
import routeinfo
import sheet
import stages
import stopstore
import trail_play

bp = Blueprint("run", __name__, url_prefix="/team")


@bp.app_template_global()
def spots_label(e):
    """What the team's home page lists: "Photo spots" for a photo rally, "Questions" for a Q&A rally."""
    return {"photo": "Photo spots", "hunt": "Questions", "poker": "Card stops", "markers": "Markers found"}.get(
        route_of(e)["kind"], "Stops")


@bp.app_template_filter("long_date")
def long_date(s):
    return sheet.pretty_date(s) if s else ""

MARK_KINDS = {"photo"}          # stops a team checks in to by stopping and pressing Mark (and card
                                # stops with how=mark, "I'm here", which must be shown)


def _marked_by_hand(s):
    return s.kind in MARK_KINDS or (s.kind == "card" and s.how == "mark" and s.shown)
UUID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def _key():
    k = current_app.secret_key
    return k.encode() if isinstance(k, str) else k


def stop_token(event_id, key):
    return hmac.new(_key(), f"stop:{event_id}:{key.upper()}".encode(), hashlib.sha256).hexdigest()[:16]


def _team_order(team_id, key):
    """Each team's own stable, unguessable order of the stops (photo-rally's team_order_key)."""
    return hmac.new(_key(), f"order:{team_id}:{key.upper()}".encode(), hashlib.sha256).digest()


def route_of(e):
    return db.one("SELECT r.kind, v.text FROM route_versions v JOIN routes r ON r.id = v.route_id WHERE v.id = ?",
                  e["route_version_id"])


def event_stops(e):
    """The event route's stops, as of the route version the event uses (stopstore)."""
    r = route_of(e)
    return stopstore.stops_of(e["route_version_id"], r["kind"], r["text"])


def mark_counts(team_id):
    return {row["stop_key"]: row["n"] for row in db.all(
        "SELECT stop_key, COUNT(*) AS n FROM checkins WHERE team_id = ? GROUP BY stop_key", team_id)}


def team_stops(e, team):
    """The stops this team marks by hand, in its own order, with how many marks each has and their
    photo. Only stops the organizer has placed are listed (they can't be scored otherwise), and
    nothing about where a stop is goes in here."""
    marked = mark_counts(team["id"])
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    placed = [s for s in event_stops(e) if _marked_by_hand(s) and
              positions.reference_point(pos.get(s.key.upper()), over.get(s.key.upper()), s) is not None]
    # a photo rally's spots come in each team's own order; card stops are listed along the route
    mine = placed if route_of(e)["kind"] == "poker" else sorted(placed, key=lambda s: _team_order(team["id"], s.key))
    out = []
    for i, s in enumerate(mine, 1):
        p = pos.get(s.key.upper())
        out.append({"token": stop_token(e["id"], s.key), "key": s.key.upper(), "n": i, "title": s.text or f"Spot {i}", "details": s.details,
                    "card_stop": s.kind == "card", "stop": s,
                    "marks": marked.get(s.key.upper(), 0),
                    "photo": url_for("photo.get", name=p["photo"]) if p and p["photo"] else None})
    return out


def team_questions(e, team):
    """A Q&A rally's questions for a team, in route order, with the answer that counts for each."""
    mine = qa.latest_answers(team["id"])
    out = []
    for i, q in enumerate(qa.questions(event_stops(e)), 1):
        a = mine.get(q.key.upper())
        photo = a["photo"] if a and q.qtype == "photo" and a["photo"] else None
        answer = "a photo" if photo else (a["text"] if a and a["text"] and q.qtype != "photo" else None)
        out.append({"token": stop_token(e["id"], q.key), "key": q.key.upper(), "n": i, "text": q.text,
                    "qtype": q.qtype, "kind_label": qa.KIND_LABELS[q.qtype], "choices": q.choices,
                    "points": q.points, "near": q.near, "answer": answer, "q": q,
                    "photo_url": url_for("qa.proof", name=photo) if photo else None,
                    "answered_at": a["answered_at"] if a and answer else None})
    return out


def find_question(e, team, token):
    return next((q for q in team_questions(e, team) if hmac.compare_digest(q["token"], token or "")), None)


def find_stop(e, team, token):
    return next((s for s in team_stops(e, team) if hmac.compare_digest(s["token"], token or "")), None)


def can_mark(e, team):
    return stages.can_mark(e, team)


def joined():
    """(team, event), or a redirect to the join page."""
    team, e = live.current_team()
    if team is None:
        return None, None, redirect(url_for("live.join"))
    live.seen(team)
    return team, e, None


def tracking(e, team):
    """Should this phone send where it is now: the event has automatic stops and the team may check in."""
    return can_mark(e, team) and checkins_auto.tracks(e)


def page_config(e, team):
    import area
    track = tracking(e, team)
    box = area.of(e) if track else None
    return {"area": ",".join(f"{v:.6f}" for v in box) if box else "","mark_url": url_for("run.mark"), "answer_url": url_for("run.answer"), "team": team["id"],
            "track_url": url_for("run.fixes") if track else "",
            "live_from": (e["live_from"] or "") if track else "", "live_until": (e["live_until"] or "") if track else "",
            "event_date": e["event_date"] or "",
            "hand_url": url_for("run.hand") if route_of(e)["kind"] == "poker" and stages.team_sees_route(e, team) else "",
            "found_url": url_for("run.markers_found") if route_of(e)["kind"] == "markers" and stages.team_sees_route(e, team)
            else "",
            "sw_url": url_for("run.service_worker"),
            "scope": url_for("run.home"), "manifest_url": url_for("run.offline_manifest"), "units": live.units_of(e),
            "distances": route_of(e)["kind"] not in ("hunt", "trail", "tsd")}   # a Q&A rally, a clue trail and a TSD rally show none


# ---------------------------------------------------------------- pages

@bp.route("/")
def home():
    team, e, resp = joined()
    if resp:
        return resp
    new = bool(request.args.get("new"))
    svg = qr.svg(live.public_base() + url_for("live.join_link", code=team["join_code"]),
                 f"QR code to join {team['name']}") if new else None
    sees = stages.team_sees_route(e, team)
    kind = route_of(e)["kind"]
    if kind == "tsd":                            # a TSD rally timed by Car Rallys (tsd_live), or switched to Richta
        import tsd_live
        cls = db.one("SELECT name FROM club_classes WHERE id = ?", team["class_id"]) if team["class_id"] else None
        timing = tsd_live.timing(e)
        on = timing == "app" and can_mark(e, team)
        return render_template("play/tsd.html", team=team, e=e, stage=stages.status(e), status=live.team_status(e, team),
                               new=new, cfg=page_config(e, team), timing=timing, cls=cls["name"] if cls else "", on=on,
                               data=tsd_live.phone_data(e, team) if on else None,
                               results_url=url_for("photo.team_results") if stages.results_public(e)
                               and tsd_live.app_timed(e, kind) else None)
    stops = team_stops(e, team) if sees and kind != "hunt" else []
    questions = team_questions(e, team) if sees and kind == "hunt" else []
    poker = poker_deal.team_view(e, team) if kind == "poker" and (sees or stages.results_public(e)) else None
    marks = markers_play.team_view(e, team) if kind == "markers" and (sees or stages.results_public(e)) else None
    if kind == "trail" and sees:
        return trail_page(e, team, svg, new)
    if poker and stages.status(e) in ("active", "closed"):
        import poker_results                     # its place once results are out; its draw-off cards in a tie
        poker["standing"] = poker_results.team_place(e, team)
    results_url = url_for("photo.team_results") if stages.results_public(e) and kind in ("photo", "hunt", "poker", "markers", "trail") else None
    return render_template("play/team.html", team=team, e=e, stage=stages.status(e), status=live.team_status(e, team),
                           svg=svg, new=new, stops=stops, questions=questions, sees_route=sees, poker=poker, marks=marks,
                           cards=poker_hands,
                           can_mark=can_mark(e, team), cfg=page_config(e, team), results_url=results_url,
                           points=sum(q["points"] for q in questions),
                           answered=sum(1 for q in questions if q["answer"]))


def trail_page(e, team, svg=None, new=False):
    """A clue trail team's page: the start, then one clue at a time, then the finish."""
    tv = trail_play.view(e, team)
    last = None
    if tv["found"]:
        a = max(tv["found"].values(), key=lambda a: a["id"])
        last = next((s for s in tv["order"] if s.key.upper() == a["stop_key"]), None)
    pos = positions.for_version(e["route_version_id"])
    pics = {k: {"photo": r["photo"], "story_photo": r["story_photo"]} for k, r in pos.items()}
    times = {}
    for a in tv["found"].values():
        c = db.one("SELECT COALESCE(client_ts, server_ts) AS t FROM checkins WHERE id = ?", a["checkin_id"])
        times[a["stop_key"]] = c["t"] if c else None
    cur_ref = None
    if tv["current"] is not None and "map" in tv["help"].get(tv["current"].key.upper(), ()):
        cur_ref = trail_play.ref_of(e, tv["current"].key.upper())
    return render_template("play/trail.html", team=team, e=e, stage=stages.status(e), status=live.team_status(e, team),
                           svg=svg, new=new, tv=tv, last=last, pics=pics, times=times, can_mark=can_mark(e, team), cur_ref=cur_ref,
                           cfg=page_config(e, team), sees_route=True,
                           results_url=url_for("photo.team_results") if stages.results_public(e) else None)


def _trail_request():
    """(team, event, data) for a clue trail POST, or (None, None, error response)."""
    team, e = live.current_team()
    if team is None:
        return None, None, _fail("Join your team first.", 401)
    if route_of(e)["kind"] != "trail":
        return None, None, _fail("This event isn't a clue trail.", 404)
    if not can_mark(e, team):
        return None, None, _fail("The trail isn't open now.", 403)
    if not request.is_json:          # also what keeps other sites from posting here (no CSRF token)
        return None, None, _fail("Bad request.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, None, _fail("Bad request.")
    live.seen(team)
    return team, e, data


@bp.route("/trail/start", methods=["POST"])
def trail_start():
    team, e, data = _trail_request()
    if team is None:
        return data
    trail_play.start(e, team)
    return jsonify(ok=True)


@bp.route("/trail/found", methods=["POST"])
def trail_found():
    """We've found it: {lat, lon, accuracy_m, client_uuid, client_ts, key, answer (optional)}."""
    team, e, data = _trail_request()
    if team is None:
        return data
    try:
        lat = _number(data, "lat", -90, 90)
        lon = _number(data, "lon", -180, 180)
        acc = _number(data, "accuracy_m", 0, 100000, required=False)
    except ValueError as err:
        return _fail(f"Invalid {err}.")
    uuid = data.get("client_uuid")
    if not isinstance(uuid, str) or not UUID_RE.match(uuid):
        return _fail("Invalid client_uuid.")
    client_ts = data.get("client_ts")
    client_ts = client_ts[:40] if isinstance(client_ts, str) else None
    answer = data.get("answer")
    answer = answer[:200] if isinstance(answer, str) else None
    key = data.get("key") if isinstance(data.get("key"), str) else None
    if not trail_play.state(team["id"]):
        return _fail("Press Start first.", 409)
    return jsonify(ok=True, **trail_play.claim(e, team, lat, lon, acc, answer, client_ts, uuid, key))


@bp.route("/trail/help", methods=["POST"])
def trail_help():
    """{kind: "hint" | "map"}: the current place's hint or position; it costs points when found."""
    team, e, data = _trail_request()
    if team is None:
        return data
    got = trail_play.ask_help(e, team, data.get("kind"))
    if got is None:
        return _fail("That help isn't offered here.", 403)
    return jsonify(ok=True, **got)


@bp.route("/trail/lost", methods=["POST"])
def trail_lost():
    team, e, data = _trail_request()
    if team is None:
        return data
    if not trail_play.lost(e, team):
        return _fail("This event doesn't show the way to the finish.", 403)
    return jsonify(ok=True)


@bp.route("/route")
def route():
    team, e, resp = joined()
    if resp:
        return resp
    r = route_of(e)
    model = None
    if stages.team_sees_route(e, team):
        text = routeinfo.body(routeinfo.for_viewer(r["text"], False))
        model = sheet.build_sheet({"data": text, "kind": r["kind"], "mode": "participant", "title": e["title"]})
    return render_template("play/route.html", team=team, e=e, model=model, cfg=page_config(e, team))


@bp.route("/q/<token>")
def question(token):
    team, e, resp = joined()
    if resp:
        return resp
    qs = team_questions(e, team) if stages.team_sees_route(e, team) and route_of(e)["kind"] == "hunt" else []
    q = next((x for x in qs if hmac.compare_digest(x["token"], token or "")), None)
    if q is None:
        abort(404)
    nxt = next((x for x in qs if x["n"] == q["n"] + 1), None)
    return render_template("play/question.html", team=team, e=e, q=q, total=len(qs), next_q=nxt,
                           can_answer=can_mark(e, team), cfg=page_config(e, team), keep_days=qa.keep_days(e))


@bp.route("/stop/<token>")
def stop(token):
    team, e, resp = joined()
    if resp:
        return resp
    s = find_stop(e, team, token) if stages.team_sees_route(e, team) else None
    if s is None:
        abort(404)
    dealt = None
    if s["card_stop"]:
        a = db.one("SELECT value_json FROM awards WHERE team_id = ? AND stop_key = ?", team["id"], s["key"])
        dealt = poker_deal.shown_card(e, {"card": json.loads(a["value_json"])["card"]}) if a else None
    return render_template("play/stop.html", team=team, e=e, s=s, can_mark=can_mark(e, team), cfg=page_config(e, team),
                           dealt=dealt, cards=poker_hands)


@bp.route("/leave", methods=["POST"])
def leave():
    session.pop("team_id", None)
    flash("This phone has left the team. Enter a code to join again.")
    return redirect(url_for("live.join"))


# ---------------------------------------------------------------- offline use

@bp.route("/sw.js")
def service_worker():
    """Served from /team/ so its scope covers the run pages. Never cached, so updates arrive."""
    resp = send_from_directory(current_app.static_folder, "run-sw.js", mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.route("/offline-manifest")
def offline_manifest():
    """The pages and files the phone should save so the event works without signal. No positions."""
    team, e = live.current_team()
    if team is None:
        return jsonify(ok=False), 401
    pages, media = [url_for("run.home")], []
    if stages.team_sees_route(e, team):
        pages.append(url_for("run.route"))
        if route_of(e)["kind"] == "hunt":
            pages += [url_for("run.question", token=q["token"]) for q in team_questions(e, team)]
        else:
            pages += [url_for("run.stop", token=s["token"]) for s in team_stops(e, team)]
            media = [s["photo"] for s in team_stops(e, team) if s["photo"]]
    import tsd_live
    if stages.results_public(e) and (route_of(e)["kind"] in ("photo", "hunt", "poker", "markers", "trail")
                                     or tsd_live.app_timed(e, route_of(e)["kind"])):
        pages.append(url_for("photo.team_results"))
    import styleurl
    assets = [styleurl.css_url("site.css")] + [url_for("static", filename=f) for f in ("gps.js", "run.js", "track.js", "poker-hand.js", "marker-found.js", "tsd-run.js",
                                                                 "apple-touch-icon.png")]
    resp = jsonify(ok=True, pages=pages, media=media, assets=assets)
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- marks

def _fail(msg, code=400):
    return jsonify(ok=False, error=msg), code


def _number(data, key, lo, hi, required=True):
    v = data.get(key)
    if v is None and not required:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(key)
    return float(v)


@bp.route("/mark", methods=["POST"])
def mark():
    """Store one mark. Idempotent on client_uuid, so the phone can safely send it again."""
    team, e = live.current_team()
    if team is None:
        return _fail("Join your team first.", 401)
    if not can_mark(e, team):
        return _fail("Marking isn't open for this event.", 403)
    if not request.is_json:          # also what keeps other sites from posting here (no CSRF token)
        return _fail("Bad request.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _fail("Bad request.")
    try:
        lat = _number(data, "lat", -90, 90)
        lon = _number(data, "lon", -180, 180)
        acc = _number(data, "accuracy_m", 0, 100000, required=False)
        n_samples = _number(data, "n_samples", 0, 100000, required=False)
    except ValueError as err:
        return _fail(f"Invalid {err}.")
    uuid = data.get("client_uuid")
    if not isinstance(uuid, str) or not UUID_RE.match(uuid):
        return _fail("Invalid client_uuid.")
    client_ts = data.get("client_ts")
    client_ts = client_ts[:40] if isinstance(client_ts, str) else None
    s = find_stop(e, team, data.get("spot") if isinstance(data.get("spot"), str) else "")
    if s is None:
        return _fail("Unknown stop.")
    if s["card_stop"]:
        return _card_mark(e, team, s, lat, lon, acc, uuid, client_ts)
    con = db.get()
    try:
        con.execute("INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, accuracy_m, n_samples, source, "
                    "client_ts, server_ts, client_uuid) VALUES (?, ?, ?, ?, ?, ?, ?, 'mark', ?, ?, ?)",
                    (e["id"], team["id"], s["key"], lat, lon, acc, None if n_samples is None else int(n_samples),
                     client_ts, db.now(), uuid))
        con.commit()
    except sqlite3.IntegrityError:
        con.rollback()
        same = db.one("SELECT 1 FROM checkins WHERE client_uuid = ? AND team_id = ? AND stop_key = ?",
                      uuid, team["id"], s["key"])
        if not same:
            return _fail("Duplicate id.", 409)
    live.seen(team)
    n = db.one("SELECT COUNT(*) AS n FROM checkins WHERE team_id = ? AND stop_key = ?", team["id"], s["key"])["n"]
    return jsonify(ok=True, marks=n)


@bp.route("/fixes", methods=["POST"])
def fixes():
    """Where the phone has been: {"fixes": [{t (ms), lat, lon, acc, speed, heading}, ...]}. Fixes sent
    twice are stored once. Says how many were stored and how many stops it checked in at."""
    team, e = live.current_team()
    if team is None:
        return _fail("Join your team first.", 401)
    if not tracking(e, team):
        return _fail("This event isn't taking positions now.", 403)
    if not request.is_json:          # also what keeps other sites from posting here (no CSRF token)
        return _fail("Bad request.")
    data = request.get_json(silent=True)
    try:
        stored, found = checkins_auto.add_fixes(e, team, data.get("fixes") if isinstance(data, dict) else None)
    except ValueError:
        return _fail("Bad request.")
    live.seen(team)
    return jsonify(ok=True, stored=stored, checked_in=len(found), dealt=[_dealt(e, a) for a in found])


def _dealt(e, award):
    """A card just dealt, or a marker just found, as the phone shows it."""
    if award.get("kind") == "marker":
        return markers_play.as_phone_sees(e, award)
    if award.get("kind") == "place":                  # a clue trail place found automatically
        return {"id": award["id"], "kind": "place", "title": award.get("name") or award["stop_key"]}
    s = next((x for x in poker_deal.card_stops(e) if x.key.upper() == award["stop_key"]), None)
    card = poker_deal.shown_card(e, award)
    return {"id": award["id"], "title": (s.text if s else "") or award["stop_key"], "card": card,
            "name": poker_hands.card_name(card) if card != "back" else ""}


@bp.route("/markers")
def markers_found():
    """A course marker rally team's markers found, newest first (points only when the event shows them)."""
    team, e = live.current_team()
    if team is None:
        return _fail("Join your team first.", 401)
    if route_of(e)["kind"] != "markers" or not (stages.team_sees_route(e, team) or stages.results_public(e)):
        return _fail("No markers here.", 404)
    v = markers_play.team_view(e, team)
    resp = jsonify(ok=True, n=v["n"], total=v["total"],
                   found=[{"id": f["id"], "kind": "marker", "title": f["name"], "message": f["message"], "points": f["points"],
                           "at": f["at"]} for f in v["found"]])
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.route("/hand")
def hand():
    """A poker run team's cards (faces only when the event shows them) and its hand's name."""
    team, e = live.current_team()
    if team is None:
        return _fail("Join your team first.", 401)
    if route_of(e)["kind"] != "poker" or not (stages.team_sees_route(e, team) or stages.results_public(e)):
        return _fail("No cards here.", 404)
    v = poker_deal.team_view(e, team)
    resp = jsonify(ok=True, hand=v["hand"], n=v["n"], face=v["face"],
                   cards=[{"id": c["id"], "title": c["title"], "card": c["card"],
                           "name": poker_hands.card_name(c["card"]) if c["card"] != "back" else ""} for c in v["cards"]])
    resp.headers["Cache-Control"] = "no-store"
    return resp


def qr_token(event_id, key):
    """A poker run stop's printed QR code: names the stop, can't be guessed or made from its key."""
    return hmac.new(_key(), f"qr:{event_id}:{key.upper()}".encode(), hashlib.sha256).hexdigest()[:20]


@bp.route("/qr/<token>", methods=["GET", "POST"])
def qr_stop(token):
    """A team scanned a stop's QR code: show the stop, and deal its card when they confirm (a POST, so
    a phone opening the link ahead of time deals nothing)."""
    team, e = live.current_team()
    if team is None:
        flash("Join your team on this phone first, then scan the stop's code again.")
        return redirect(url_for("live.join"))
    s = next((x for x in poker_deal.card_stops(e) if hmac.compare_digest(qr_token(e["id"], x.key), token or "")), None)
    if s is None or route_of(e)["kind"] != "poker":
        abort(404)
    have = db.one("SELECT 1 FROM awards WHERE team_id = ? AND stop_key = ?", team["id"], s.key.upper()) is not None
    if request.method == "POST" and not have:
        if not can_mark(e, team):
            flash("Cards are dealt only while the event is running.")
        else:
            poker_deal.deal(e, team, s.key, "qr", user_id=None)
            live.seen(team)
        return redirect(url_for("run.home"))
    return render_template("play/qr_stop.html", team=team, e=e, s=s, have=have, can_mark=can_mark(e, team),
                           cfg=page_config(e, team))


def _card_mark(e, team, s, lat, lon, acc, uuid, client_ts):
    """I'm here at a card stop: deal the card if the phone is within the stop's radius (and its own
    accuracy, up to 30 m more)."""
    import stops as fmt
    key = s["key"]
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    ref = positions.reference_point(pos.get(key), over.get(key), s["stop"])
    radius = s["stop"].radius_m if s["stop"].radius_m is not None else fmt.CARD_RADIUS_M
    have = db.one("SELECT a.* FROM awards a WHERE team_id = ? AND stop_key = ?", team["id"], key)
    if have is None:
        d = checkins_auto.distance_m(lat, lon, ref[0], ref[1])
        if d > radius + min(acc or 0, 30):
            far = live.units_of(e) == "metric" and f"{round(d)} m" or f"{round(d / fmt.FT)} ft"
            return _fail(f"Not close enough to {s['title']}: about {far} away. Get closer and tap I'm here again.", 422)
        award = poker_deal.deal(e, team, key, "mark", lat=lat, lon=lon, accuracy_m=acc, client_uuid=uuid,
                                client_ts=client_ts)
    else:
        award = {"id": have["id"], "card": json.loads(have["value_json"])["card"], "stop_key": key}
    live.seen(team)
    return jsonify(ok=True, marks=1, dealt=[_dealt(e, award)] if award else [])


@bp.route("/answer", methods=["POST"])
def answer():
    """Store one answer to a Q&A rally question. Idempotent on client_uuid; the latest given counts."""
    team, e = live.current_team()
    if team is None:
        return _fail("Join your team first.", 401)
    if not can_mark(e, team):
        return _fail("Answers are closed for this event.", 403)
    if not request.is_json:          # also what keeps other sites from posting here (no CSRF token)
        return _fail("Bad request.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _fail("Bad request.")
    uuid = data.get("client_uuid")
    if not isinstance(uuid, str) or not UUID_RE.match(uuid):
        return _fail("Invalid client_uuid.")
    found = find_question(e, team, data.get("question") if isinstance(data.get("question"), str) else "")
    if found is None:
        return _fail("Unknown question.")
    photo = None
    try:
        if found["q"].qtype == "photo" and data.get("photo"):
            photo = qa.save_proof(_data_url(data.get("photo")))
            text = ""
        else:
            text = qa.clean_answer(found["q"], data.get("text"))
    except ValueError as err:
        return _fail(str(err))
    if not qa.save_answer(e, team, found["q"], text, uuid, data.get("client_ts"), photo=photo):
        return _fail("Duplicate id.", 409)
    live.seen(team)
    now = qa.latest_answers(team["id"]).get(found["key"])
    if found["q"].qtype == "photo":
        return jsonify(ok=True, photo_url=url_for("qa.proof", name=now["photo"]) if now and now["photo"] else None)
    return jsonify(ok=True, answer=now["text"] if now else "")


def _data_url(value):
    """The bytes of a data: URL (base64). Raises ValueError."""
    if not isinstance(value, str) or not value.startswith("data:") or ";base64," not in value[:64]:
        raise ValueError("Send the photo again.")
    if len(value) > qa.MAX_PHOTO * 4 // 3 + 100:
        raise ValueError("That photo is too large.")
    try:
        return base64.b64decode(value.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Send the photo again.") from None
