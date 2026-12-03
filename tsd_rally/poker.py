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
