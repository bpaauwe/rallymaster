"""Check-in at the start, on a phone: phase 6 of event registration (docs/design/event-registration.md).

For the event's organizers and helpers. /checkin/<event id> lists the registered cars, with what each one
still needs (a release to sign, money due at check-in), and checks them in. It works without signal: the
page and its script are kept by a service worker (/checkin/sw.js, scope /checkin/), the cars as last seen
are kept on the phone, and each check-in, payment or class change made offline waits on the phone and is
sent when signal comes back (static/checkin.js). Several phones can check in at once; the page fetches the
others' check-ins every 20 seconds while it has signal.

Signing a release on the phone needs signal (the signature keeps the phone's IP address and the exact
words). There are no walk-up entries here: a car entering on the day is added as a team on the event page,
or uses self sign-up, as before, and the club takes any money itself.
"""
from flask import Blueprint, Response, abort, current_app, g, jsonify, render_template, request, send_from_directory, url_for

import auth
import db
import perms

bp = Blueprint("checkin", __name__)


def migrate(con):
    cols = {r[1] for r in con.execute("PRAGMA table_info(registrations)")}
    for col, decl in (("checked_in_at", "TEXT"), ("checked_in_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
                      ("paid_cents", "INTEGER NOT NULL DEFAULT 0"), ("paid_at", "TEXT"),
                      ("paid_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
                      ("paid_how", "TEXT NOT NULL DEFAULT ''")):          # 'at check-in' (and 'online', phase 5)
        if col not in cols:
            con.execute(f"ALTER TABLE registrations ADD COLUMN {col} {decl}")


def _event(eid):
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is None:
        abort(404)
    if not perms.can_view_event(e, g.user):
        abort(403)
    return e


def cars(e):
    """The registered cars as the page wants them."""
    import registration
    import regextras
    import waivers
    s = registration.settings(e["id"])
    out = []
    for r in registration.active_regs(e["id"]):
        people = registration.people_of(r["id"])
        d = next((p for p in people if p["role"] == "driver"), None)
        team = db.one("SELECT join_code FROM teams WHERE id = ?", r["team_id"]) if r["team_id"] else None
        cls = db.one("SELECT name FROM club_classes WHERE id = ?", r["class_id"]) if r["class_id"] else None
        unsigned = [{"name": x["person"]["name"] if x["person"] else f"{x['child']['name']} ({x['child']['age']})",
                     "minor": x["kind"] == "minor"} for x in waivers.needed(r, s) if not x["signature"]]
        out.append({
            "id": r["id"], "car": r["car_no"], "driver": d["name"] if d else "", "phone": d["phone"] if d else "",
            "others": [p["name"] + (f" ({p['age']})" if p["role"] == "child" else "") for p in people if p["role"] != "driver"],
            "class_id": r["class_id"], "class": cls["name"] if cls else "", "car_text": r["car"],
            "emergency": r["emergency"], "due": max(r["amount_cents"] - r["paid_cents"], 0), "amount": r["amount_cents"],
            "due_text": regextras.money(max(r["amount_cents"] - r["paid_cents"], 0)),
            "paid": r["paid_cents"] >= r["amount_cents"] and r["amount_cents"] > 0, "unsigned": unsigned,
            "in": bool(r["checked_in_at"]), "in_at": r["checked_in_at"] or "", "code": team["join_code"] if team else "",
            "sign": url_for("waivers.sign_car", code=r["code"], back="checkin"),
            "meals": ", ".join(o["name"] for o in regextras.orders_of(r["id"])),
        })
    return out


@bp.route("/checkin/<int:eid>")
@auth.login_required
def page(eid):
    e = _event(eid)
    import registration
    s = registration.settings(eid)
    if s is None:
        abort(404)
    classes = registration.offered_classes(e, s) if registration.mode_for(e) == "full" else []
    import live
    import events
    route = events.route_for_version(e["route_version_id"])
    return render_template("checkin.html", e=e, s=s, cars=cars(e), classes=[{"id": c["id"], "name": c["name"]} for c in classes],
                           live=live.event_is_live(e, route["kind"]))


@bp.route("/checkin/<int:eid>/data")
@auth.login_required
def data(eid):
    e = _event(eid)
    return jsonify({"cars": cars(e), "at": db.now()})


@bp.route("/checkin/<int:eid>/act", methods=["POST"])
@auth.login_required
def act(eid):
    """One change from a phone: {id, action: in | out | paid | unpaid | class, value}. Changes made
    offline come later, in order; each says what it sets, so sending one twice does no harm."""
    e = _event(eid)
    body = request.get_json(silent=True) or {}
    reg = db.one("SELECT * FROM registrations WHERE id = ? AND event_id = ? AND status = 'registered'",
                 body.get("id"), eid)
    if reg is None:
        return jsonify({"ok": False, "error": "That car isn't registered any more."}), 404
    action, stamp = body.get("action"), db.now()
    if action == "in":
        if not reg["checked_in_at"]:
            db.update("registrations", "id = ?", [reg["id"]], checked_in_at=stamp, checked_in_by=g.user["id"])
    elif action == "out":
        db.update("registrations", "id = ?", [reg["id"]], checked_in_at=None, checked_in_by=None)
    elif action == "paid":
        db.update("registrations", "id = ?", [reg["id"]], paid_cents=reg["amount_cents"], paid_at=stamp,
                  paid_by=g.user["id"], paid_how="at check-in")
    elif action == "unpaid":
        db.update("registrations", "id = ?", [reg["id"]], paid_cents=0, paid_at=None, paid_by=None, paid_how="")
    elif action == "class":
        import registration
        s = registration.settings(eid)
        cid = body.get("value")
        if cid not in {c["id"] for c in registration.offered_classes(e, s)}:
            return jsonify({"ok": False, "error": "Not one of this event's classes."}), 400
        db.update("registrations", "id = ?", [reg["id"]], class_id=cid, updated_at=stamp)
        if reg["team_id"]:
            db.update("teams", "id = ?", [reg["team_id"]], class_id=cid, updated_at=stamp)
    else:
        return jsonify({"ok": False, "error": "Unknown change."}), 400
    return jsonify({"ok": True, "car": next((c for c in cars(e) if c["id"] == reg["id"]), None)})


@bp.route("/checkin/sw.js")
def service_worker():
    resp = send_from_directory(current_app.static_folder, "checkin-sw.js", mimetype="text/javascript")
    resp.headers["Service-Worker-Allowed"] = "/checkin/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def summary(eid):
    row = db.one("SELECT COUNT(*) AS n, SUM(CASE WHEN checked_in_at IS NOT NULL THEN 1 ELSE 0 END) AS inn "
                 "FROM registrations WHERE event_id = ? AND status = 'registered'", eid)
    return {"cars": row["n"] or 0, "in": row["inn"] or 0}
