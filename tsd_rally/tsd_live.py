"""A TSD event's timing (1.3.0; docs/design/live-events.md, Phase 9): Richta, as before, or Car Rallys, where
the teams' phones time each car and the event runs live like the other types.

The choice and the scoring are in the event's settings: settings.timing = "richta" | "app", and
settings.tsd = {unit, points, cap, missed, off_course, show, min_wait}. An event can switch either way until
it closes (its results published); nothing recorded is deleted, so switching back shows it again.
"""
import json

from flask import Blueprint, abort, flash, g, redirect, request, url_for

import auth
import db
import live
import measuring
import perms
import stages

bp = Blueprint("tsd_live", __name__)

DEFAULTS = {"unit": "s", "points": 1, "cap": 60, "missed": 60, "off_course": 60, "show": "cp", "min_wait": 30}
UNITS = {"s": ("second", 1.0), "hund": ("1/100 minute", 0.6)}
SHOW = {"cp": "At the checkpoint", "out": "At the next out point", "after": "After the event"}
MIN_WAITS = (0, 15, 30, 45, 60)


def timing(e):
    """'app' when Car Rallys times the event, else 'richta' (every TSD event before 1.3.0)."""
    return "app" if live.settings(e).get("timing") == "app" else "richta"


def app_timed(e, kind):
    return kind == "tsd" and timing(e) == "app"


def scoring(e):
    s = dict(DEFAULTS)
    got = live.settings(e).get("tsd")
    if isinstance(got, dict):
        s.update({k: v for k, v in got.items() if k in DEFAULTS})
    return s


def classes(club_id):
    return db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", club_id)


def team_classes(e):
    """The classes a team in this event picks from: its club's, when the event is a TSD rally timed by Car
    Rallys (for the team forms; [] otherwise)."""
    route = live.event_and_route(e["id"])[1]
    return classes(e["club_id"]) if route and app_timed(e, route["kind"]) else []


def class_id_from(e, value):
    """A team form's class: one of the event's club's classes, or None."""
    try:
        cid = int(value)
    except (TypeError, ValueError):
        return None
    return cid if db.one("SELECT 1 FROM club_classes WHERE id = ? AND club_id = ?", cid, e["club_id"]) else None


def controls(e):
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    return measuring.checkpoints(v["text"]) if v else []


def active_blocks(e):
    """Why a TSD event timed by Car Rallys can't go active yet: [problem]."""
    problems = []
    cs = controls(e)
    missing = [c["n"] for c in cs if not c["where"]]
    if not any(c["kind"] != "outpoint" for c in cs):
        problems.append("The route has no checkpoints to time.")
    if missing:
        problems.append(f"{', '.join(missing)} {'has' if len(missing) == 1 else 'have'} no position. "
                        f"Add {'it' if len(missing) == 1 else 'them'} on the route's Checkpoints page, or with Measure on a phone.")
    teams = db.all("SELECT * FROM teams WHERE event_id = ?", e["id"])
    no_car = [t["name"] for t in teams if t["car_no"] is None]
    if no_car:
        problems.append(f"Every team needs a car number: {', '.join(no_car[:5])}{' and more' if len(no_car) > 5 else ''}.")
    if classes(e["club_id"]):
        no_class = [t["name"] for t in teams if t["class_id"] is None]
        if no_class:
            problems.append(f"Every team needs a class: {', '.join(no_class[:5])}{' and more' if len(no_class) > 5 else ''}.")
    return problems


def context(e, route, can_edit):
    """The event page's Timing section (TSD events only; None otherwise)."""
    if route["kind"] != "tsd":
        return None
    cs = controls(e)
    st = stages.status(e)
    return {"timing": timing(e), "scoring": scoring(e), "units": UNITS, "show": SHOW, "min_waits": MIN_WAITS,
            "controls": cs, "missing": [c for c in cs if not c["where"]], "can_edit": can_edit,
            "can_switch": st not in ("closed", "cancelled"), "classes": classes(e["club_id"]),
            "club": db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"]),
            "blocks": active_blocks(e) if timing(e) == "app" and st in ("draft", "open") else []}


def _number(f, name, lo, hi, default):
    try:
        v = float(f.get(name))
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


@bp.route("/events/<int:eid>/timing", methods=["POST"])
@auth.login_required
def save(eid):
    """Switch a TSD event's timing (until it closes), or save its scoring."""
    e, route = live.event_and_route(eid)
    if not perms.can_view_event(e, g.user) or route["kind"] != "tsd":
        abort(404)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    back = redirect(url_for("events.event", eid=eid) + "#timing")
    if stages.status(e) in ("closed", "cancelled"):
        flash("The timing can't be changed once the event is closed.")
        return back
    f = request.form
    s = live.settings(e)
    if f.get("action") == "switch":
        to = "app" if f.get("timing") == "app" else "richta"
        if to == timing(e):
            return back
        s["timing"] = to
        db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
        flash("Timing is by Car Rallys now: teams join on their phones, which time each car at the checkpoints."
              if to == "app" else
              "Timing is by Richta now. Teams' phones say so, and anything they recorded is kept, in case you switch back.")
        return back
    old = scoring(e)
    new = {"unit": f.get("unit") if f.get("unit") in UNITS else old["unit"],
           "points": _number(f, "points", 0.1, 100, old["points"]),
           "cap": int(_number(f, "cap", 1, 10000, old["cap"])),
           "missed": int(_number(f, "missed", 0, 10000, old["missed"])),
           "off_course": int(_number(f, "off_course", 0, 10000, old["off_course"])),
           "show": f.get("show") if f.get("show") in SHOW else old["show"],
           "min_wait": int(f.get("min_wait")) if f.get("min_wait") in {str(m) for m in MIN_WAITS} else old["min_wait"]}
    if new["points"] == int(new["points"]):
        new["points"] = int(new["points"])
    s["tsd"] = new
    db.update("events", "id = ?", [eid], settings_json=json.dumps(s), updated_at=db.now())
    flash("Scoring saved.")
    return back
