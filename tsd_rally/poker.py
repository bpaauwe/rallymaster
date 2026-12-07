"""Poker runs: each team collects a card at each card stop, and the best poker hand wins.

  /routes/<id>/card-stops          the route's card stops, with Save version for the changes made
                                   since (stopstore drafts), as the other stop editors
  /routes/<id>/card-stops/<key>    one card stop: name, description, how the card is got
                                   (automatic, I'm here or staffed), shown or hidden, the radius,
                                   and where it is (captured standing there, typed, or a pin)

Card stops are card lines in the route's stops (C1 | card | | shown how=auto r=45.7m | Old mill |
The red sign by the water wheel). Checking in, dealing and hands come in later steps (design:
docs/design/live-events.md, "Phase 3").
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

bp = Blueprint("poker", __name__)

FT = fmt.FT
RADIUS_FT = (50, 500)                # what the editor allows
DEFAULT_RADIUS_FT = 150
HOW = {"auto": "Automatic", "mark": "I'm here", "staff": "Staffed"}
HOW_HINT = {"auto": "Dealt as the car passes within the radius. The team's phone must be on and tracking.",
            "mark": "The team stops and taps I'm here on its phone, within the radius.",
            "staff": "A helper at the stop deals the card, or the team scans the stop's QR code."}


def radius_ft(stop):
    """A card stop's radius in whole feet (the default when none is set)."""
    m = stop.radius_m if stop is not None and stop.radius_m is not None else fmt.CARD_RADIUS_M
    return int(round(m / FT))


def card_rows(route):
    """Each card stop as it will be once the drafts are saved: {stop, key, pos (its row), draft
    ('', 'changed' or 'new'), ref (where it is, or None)}."""
    items = stopstore.working_stops(route)
    found = [fmt.stop_from(r, n) for n, (r, _) in enumerate(items, 1)]
    fmt.resolve(found, stopstore.route_lines(route["version_text"], route["kind"]))
    return [{"stop": s, "key": s.key.upper(), "pos": row, "draft": state,
             "ref": positions.reference_point(row, None, s)}
            for s, (row, state) in zip(found, items) if s.kind == "card"]


def needs_position(stop):
    return stop.how in ("auto", "mark")


def card_meta(r):
    """'Automatic · shown · 150 ft · captured ±4 m' for a card stop in the list."""
    s, p = r["stop"], r["pos"]
    bits = [HOW.get(s.how, s.how), "shown" if s.shown else "hidden"]
    if needs_position(s):
        bits.append(f"{radius_ft(s)} ft")
        if p.get("lat") is not None and p.get("samples"):
            bits.append("captured" + (f" ±{units.fmt_distance(p['accuracy_m'])}" if p.get("accuracy_m") is not None else ""))
        elif p.get("lat") is not None or r["ref"] is not None:
            bits.append("position typed in")
        else:
            bits.append("needs a position")
    return " · ".join(bits)


def editable_poker_route(rid):
    return stop_editor.editable(rid, "poker")


def _page(route, rows, sel=None, form=None, errors=(), status=200):
    rid = route["id"]
    by_key = {r["key"]: r for r in rows}
    nxt = None
    if sel and not sel.get("new"):
        keys = [r["key"] for r in rows]
        i = keys.index(sel["key"])
        nxt = keys[i + 1] if i + 1 < len(keys) else None
    s = sel["row"]["stop"] if sel else None
    v = None
    if sel:
        if form is not None:
            v = {"how": form.get("how") if form.get("how") in HOW else "auto", "shown": bool(form.get("shown")),
                 "radius_ft": form.get("radius_ft") or DEFAULT_RADIUS_FT}
        elif s is not None:
            v = {"how": s.how or "auto", "shown": s.shown, "radius_ft": radius_ft(s)}
        else:                                    # a new stop: shown and automatic, as most are
            v = {"how": "auto", "shown": True, "radius_ft": DEFAULT_RADIUS_FT}
    hidden = sum(1 for r in rows if not r["stop"].shown)
    return render_template("card_stops.html", route=route, rows=rows, sel=sel, form=form, v=v, errors=list(errors),
                           next_key=nxt, n_drafts=stopstore.n_drafts(rid), noun="card stops", hidden=hidden,
                           phone_qr=stop_editor.editor_qr(rid), editor_kind="card-stops", HOW=HOW, HOW_HINT=HOW_HINT,
                           radius_range=RADIUS_FT,
                           items=[(r["stop"], r["draft"], r["pos"]) for r in rows],
                           open_url=lambda key: url_for("poker.card_stop", rid=rid, key=key),
                           meta=lambda st, row: card_meta(by_key[st.key.upper()]),
                           thumb=lambda row: None,
                           add_url=url_for("poker.card_stop", rid=rid, key="new"), add_label="+ Add a card stop",
                           empty="No card stops yet. Add the first one here, standing at the stop, or type [STOPS] "
                                 "lines in the route text.",
                           stand_hint="Stand at the stop, where cars pass or pull in, and hold still.",
                           pin_use="checking in", fmt=units.fmt_distance), status


@bp.route("/routes/<int:rid>/card-stops")
@auth.login_required
def card_stops(rid):
    route = editable_poker_route(rid)
    return _page(route, card_rows(route))


@bp.route("/routes/<int:rid>/card-stops/<key>", methods=["GET", "POST"])
@auth.login_required
def card_stop(rid, key):
    """One card stop, saved as a draft; key 'new' adds one."""
    route = editable_poker_route(rid)
    rows = card_rows(route)
    new = key.lower() == "new"
    if new:
        n = len(rows) + 1
        key = stopstore.next_key(route, "C")
        seq = max((r["pos"]["seq"] or 0 for r in rows), default=0) + 1
        pos = dict({c: None for c in stopstore.COLS}, seq=seq, uid=stopstore.new_uid(), kind="card", place="",
                   options_json="{}", title="", details="", note="")
        row = {"stop": None, "key": key, "pos": pos, "draft": "new", "ref": None}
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
        return redirect(url_for("poker.card_stops", rid=rid))
    values, problems = dict(row["pos"]), []
    title = " ".join((f.get("title") or "").split())
    if not title:
        problems.append("Give the stop a name: teams see it on their list and the board.")
    if "|" in title:
        problems.append("The name can't contain |.")
    values["title"] = title[:120]
    values["details"] = " ".join((f.get("details") or "").split())[:400]
    if "|" in values["details"]:
        problems.append("The description can't contain |.")
    how = f.get("how") if f.get("how") in HOW else "auto"
    shown = bool(f.get("shown"))
    opts = dict(json.loads(values.get("options_json") or "{}"))
    opts.pop("shown", None)
    opts["how"] = how
    if shown:
        opts["shown"] = True
    raw = (f.get("radius_ft") or "").strip()
    try:
        ft = int(round(float(raw))) if raw else DEFAULT_RADIUS_FT
        if not RADIUS_FT[0] <= ft <= RADIUS_FT[1]:
            raise ValueError
        opts["radius_m"] = round(ft * FT, 1)
    except ValueError:
        problems.append(f"The radius must be {RADIUS_FT[0]} to {RADIUS_FT[1]} ft.")
    if how == "mark" and not shown:
        problems.append("A hidden stop can't be I'm here: teams can't tap it at a stop they don't know about. "
                        "Turn on Shown, or choose Automatic or Staffed.")
    values["options_json"] = json.dumps(opts)
    f = stop_editor.read_position(f, values, problems)
    if "near" in f:
        stop_editor.apply_near(route, row["key"], f.get("near"), values, problems)
    if not problems:                         # the same rules as a typed line
        s = fmt.stop_from(dict(values, stop_key=row["key"], kind="card"), 1)
        _, perrs, _ = fmt.parse_lines([(1, fmt.to_line(s))], ["card"])
        problems += [e.split(": ", 1)[1] if e.startswith("Line 1: ") else e for e in perrs]
    if problems:
        for p in problems:
            flash(p)
        return _page(route, rows, sel, form=f, errors=problems, status=400)
    stopstore.put_draft(rid, row["key"], values, g.user["id"])
    note = ""
    if how in ("auto", "mark") and values["lat"] is None and values["adj_lat"] is None and row["ref"] is None:
        note = " It still needs a position before the event."
    flash(f"Saved {row['key']} as a change. Save version when you're done.{note}")
    if f.get("then") == "next":
        later = [r["key"] for r in rows[n:]] if not new else []
        return redirect(url_for("poker.card_stop", rid=rid, key=later[0] if later else "new"))
    return redirect(url_for("poker.card_stops", rid=rid) + f"#{row['key']}")


# ---------------------------------------------------------------- the event: rules, staffed stops, QR codes

def poker_event(eid, edit=False):
    """(event, route) of a poker run, for its organizers (edit) or helpers once it's active."""
    import live
    e, route = live.organizer_event(eid, edit=edit)
    if route["kind"] != "poker":
        abort(404)
    return e, route


def rules_context(e):
    """The poker rules for the event page: values, choices, and whether the deck can still change."""
    import poker_deal as deal
    import stages
    r = deal.rules(e)
    return {"r": r, "decks": deal.DECKS, "faces": deal.FACES, "ties": deal.TIES, "deck_locked": deal.shoe_started(e),
            "auto_decks": deal.decks_needed(dict(e, settings_json=json.dumps({"poker": dict(r, decks=0)}))),
            "editable": stages.status(e) not in ("closed", "cancelled"),
            "n_staffed": sum(1 for s in deal.card_stops(e) if s.how == "staff"),
            "open_ties": __import__("poker_results").standings(e)["open_ties"] if stages.status(e) == "active" else 0}


@bp.route("/events/<int:eid>/poker-rules", methods=["POST"])
@auth.login_required
def save_rules(eid):
    import live
    import poker_deal as deal
    import stages
    e, _ = poker_event(eid, edit=True)
    if stages.status(e) in ("closed", "cancelled"):
        abort(403)
    f = request.form
    s = live.settings(e)
    r = deal.rules(e)
    if not deal.shoe_started(e):                 # the deck can't change once cards are dealt from it
        if f.get("deck") in deal.DECKS:
            r["deck"] = f["deck"]
        try:
            r["decks"] = min(max(int(f.get("decks") or 0), 0), 20)
        except ValueError:
            flash("Decks is a number from 1 to 20, or Enough for everyone.")
    if f.get("face") in deal.FACES:
        r["face"] = f["face"]
    if f.get("ties") in deal.TIES:
        r["ties"] = f["ties"]
    try:
        r["missed"] = min(max(int(f.get("missed", r["missed"])), 0), 20)
    except ValueError:
        flash("Missed stops filled in at the finish is a number from 0 to 20.")
    s["poker"] = r
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    flash("Poker rules saved.")
    return redirect(url_for("events.event", eid=eid) + "#scoring")


def staffed_stops(e):
    import poker_deal as deal
    return [s for s in deal.card_stops(e) if s.how == "staff"]


@bp.route("/events/<int:eid>/staffed")
@auth.login_required
def staffed(eid):
    """A helper's phone: pick the staffed stop you're at."""
    import poker_deal as deal
    e, _ = poker_event(eid)
    stops_ = staffed_stops(e)
    counts = {r["stop_key"]: r["n"] for r in db.all("SELECT stop_key, COUNT(*) n FROM awards WHERE event_id = ? "
                                                    "GROUP BY stop_key", eid)}
    if len(stops_) == 1:
        return redirect(url_for("poker.staffed_stop", eid=eid, key=stops_[0].key.upper()))
    return render_template("staffed.html", e=e, stops=stops_, counts=counts, sel=None,
                           n_teams=db.one("SELECT COUNT(*) n FROM teams WHERE event_id = ?", eid)["n"], deal=deal)


@bp.route("/events/<int:eid>/staffed/<key>", methods=["GET", "POST"])
@auth.login_required
def staffed_stop(eid, key):
    """One staffed stop: tap a car as it arrives to deal its card. Organizers and helpers, while the
    event is running (pre-run teams while it's open)."""
    import live
    import poker_deal as deal
    import poker_hands
    import stages
    e, _ = poker_event(eid)
    s = next((x for x in staffed_stops(e) if x.key.upper() == key.upper()), None)
    if s is None:
        abort(404)
    key = s.key.upper()
    teams = live.teams_of(eid)
    if request.method == "POST":
        team = next((t for t in teams if t["id"] == request.form.get("team_id", type=int)), None)
        if team is None:
            abort(404)
        if not stages.can_mark(e, team):
            flash("Cards are dealt only while the event is running (or to a pre-run team while it's open).")
        else:
            got = deal.deal(e, team, key, "staff", user_id=g.user["id"])
            label = f"Car {team['car_no']}" if team["car_no"] else team["name"]
            flash(f"Dealt {label} a card." if got else f"{label} already has its card from here.")
        return redirect(url_for("poker.staffed_stop", eid=eid, key=key))
    dealt = {r["team_id"]: r for r in db.all("SELECT a.team_id, a.value_json, a.created_at FROM awards a WHERE a.event_id = ? "
                                             "AND a.stop_key = ?", eid, key)}
    face = deal.rules(e)["face"] == "up"
    rows = [{"team": t, "can": stages.can_mark(e, t),
             "card": (json.loads(dealt[t["id"]]["value_json"])["card"] if face else "back") if t["id"] in dealt else None,
             "at": dealt[t["id"]]["created_at"][11:16] if t["id"] in dealt else ""} for t in teams]
    return render_template("staffed.html", e=e, stops=staffed_stops(e), sel=s, rows=rows, n_dealt=len(dealt),
                           cards=poker_hands, deal=deal)


@bp.route("/events/<int:eid>/stop-codes")
@auth.login_required
def stop_codes(eid):
    """Printable QR codes for the event's staffed stops (or any card stop): a team scans one to get
    its card there, as well as or instead of a helper tapping it."""
    import live
    import poker_deal as deal
    import qr
    import run
    e, _ = poker_event(eid, edit=True)
    which = request.args.get("all") and deal.card_stops(e) or staffed_stops(e)
    items = []
    for s in which:
        url = live.public_base() + url_for("run.qr_stop", token=run.qr_token(e["id"], s.key))
        items.append({"stop": s, "url": url, "svg": qr.svg(url, f"QR code for the card at {s.text or s.key}")})
    return render_template("stop_codes.html", e=e, items=items, all=bool(request.args.get("all")))


# ---------------------------------------------------------------- results, the draw-off, dealing by hand

def results_view(e, route):
    """The poker run's results for organizers and helpers (photo.results hands poker runs here)."""
    import perms
    import poker_hands
    import poker_results
    import stages
    d = poker_results.standings(e)
    can_edit = perms.can_edit_event(e, g.user) and stages.status(e) in ("open", "active")
    return render_template("poker_results.html", e=e, d=d, cards=poker_hands, stage=stages.status(e), can_edit=can_edit,
                           n_stops=len(__import__("poker_deal").card_stops(e)))


@bp.route("/events/<int:eid>/results/tie", methods=["POST"])
@auth.login_required
def tie(eid):
    """A tie: draw the next round, set the order by hand, or go back to the draw."""
    import poker_results
    import stages
    e, _ = poker_event(eid, edit=True)
    if stages.status(e) not in ("open", "active"):
        abort(403)
    d = poker_results.standings(e)
    f = request.form
    try:
        t = d["ties"][int(f.get("tie", ""))]
    except (ValueError, IndexError):
        abort(400)
    ids = [r["team"]["id"] for r in t["teams"]]
    back = redirect(url_for("photo.results", eid=eid) + "#ties")
    if f.get("action") == "draw":
        if not t["open"]:
            flash("That tie is already settled.")
            return back
        got = poker_results.draw_round(e, t["still"], g.user["id"])
        flash(f"Round {t['next_round']}: " + ", ".join(
            f"{_label(r['team'])} {__import__('poker_hands').short(got[r['team']['id']])}" for r in t["teams"]
            if r["team"]["id"] in got) + ".")
    elif f.get("action") == "order":
        try:
            pos = {tid: int(f.get(f"pos_{tid}", "")) for tid in ids}
        except ValueError:
            pos = {}
        if sorted(pos.values()) != list(range(1, len(ids) + 1)):
            flash(f"Number the teams 1 to {len(ids)}, each once.")
            return back
        poker_results.set_order(e, sorted(ids, key=lambda i: pos[i]), g.user["id"])
        flash("The order is set by hand.")
    elif f.get("action") == "unset":
        poker_results.clear_order(e, ids)
        flash("The order set by hand is cleared.")
    return back


def _label(t):
    return f"Car {t['car_no']}" if t["car_no"] else t["name"]


@bp.route("/events/<int:eid>/poker/team/<int:tid>", methods=["GET", "POST"])
@auth.login_required
def deal_by_hand(eid, tid):
    """An organizer deals a team cards by hand: missed stops (with what its track shows), a phone
    that failed, a staffed stop with no helper. Each with a reason."""
    import checkins_auto
    import poker_deal as deal
    import poker_hands
    import positions as pos_
    import stages
    import units as units_
    e, _ = poker_event(eid, edit=True)
    team = db.one("SELECT * FROM teams WHERE id = ? AND event_id = ?", tid, eid)
    if team is None:
        abort(404)
    can_deal = stages.status(e) == "active" or (stages.status(e) == "open" and team["prerun"])
    if request.method == "POST":
        if not can_deal:
            abort(403)
        keys = [k.upper() for k in request.form.getlist("stop")]
        reason = " ".join((request.form.get("reason") or "").split())[:160]
        if not keys:
            flash("Tick the stops to deal.")
        elif not reason:
            flash("Give a reason: it's kept with each card and shown on the board.")
        else:
            got = [deal.deal(e, team, k, "staff", user_id=g.user["id"], note=f"by hand: {reason}", finish=False)
                   for k in keys if k in {s.key.upper() for s in deal.card_stops(e)}]
            flash(f"Dealt {_label(team)} {sum(1 for a in got if a)} card{'s' if sum(1 for a in got if a) != 1 else ''}.")
        return redirect(url_for("poker.deal_by_hand", eid=eid, tid=tid))
    have = {a["stop_key"]: a for a in db.all("SELECT a.*, c.source, c.note, c.server_ts FROM awards a JOIN checkins c "
                                              "ON c.id = a.checkin_id WHERE a.team_id = ?", tid)}
    p, over = pos_.for_version(e["route_version_id"]), pos_.overrides(e["id"])
    u = __import__("live").units_of(e)
    rows = []
    for s in deal.card_stops(e):
        k = s.key.upper()
        a = have.get(k)
        ev = None
        if a is None and (s.how or "auto") != "staff":
            ref = pos_.reference_point(p.get(k), over.get(k), s)
            d = checkins_auto.evidence(tid, *ref) if ref else None
            ev = ("no fixes nearby" if d is None else f"track passed {units_.fmt_distance(d, u)} away")
        rows.append({"stop": s, "key": k, "card": json.loads(a["value_json"])["card"] if a else None,
                     "how": deal.SOURCES.get(a["source"], a["source"]) if a else None, "note": a["note"] if a else "",
                     "evidence": ev})
    return render_template("poker_deal_team.html", e=e, team=team, rows=rows, cards=poker_hands, can_deal=can_deal,
                           finished=deal.finished(e, team), allowance=deal.rules(e)["missed"],
                           hand=poker_hands.describe([r["card"] for r in rows if r["card"]]))


def results_csv(e):
    import csv
    import io
    import poker_results
    import routeinfo
    from flask import Response
    d = poker_results.standings(e)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Place", "Car", "Team", "Hand", "Best five", "All cards", "Draw-off"])
    for r in d["rows"]:
        w.writerow([r["place_label"], r["team"]["car_no"] or "", r["team"]["name"], r["name"], " ".join(r["five"]),
                    " ".join(r["cards"]), " ".join(r["draws"])])
    name = routeinfo.file_name(e["title"], "_results.csv")
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
