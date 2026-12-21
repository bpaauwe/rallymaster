"""Drive mode: a group drive read aloud on the driver's phone (design: docs/design/live-events.md,
Phase 7).

A group drive event has one drive link (/drive/<token>), shared by a Copy button, printed QR code
cards or an NFC tag. Anyone with it opens drive mode for the event's route version: no account, no
teams, no sign-in. The phone gets the route (instructions, mileages, positions, the route's line)
and does the rest itself (static/drive.js): it reads each instruction aloud when the car is close
and again at it, and shows a map with the car. It sends nothing back.

The link works while the event is open or active, and for a week after its date; it can be turned
off or replaced. The token is kept in the event's settings: {"drive": {"token": "..."}}.
"""
import json
import re
import secrets
from datetime import date, timedelta

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, url_for

import auth
import db
import drive
import routeinfo
import tsd

bp = Blueprint("drive_mode", __name__)

KEEP_DAYS = 7            # the link keeps working this long after the event's date


def drive_event(eid, edit=True):
    """A group drive event, for its organizers (edit) or anyone who may see its content."""
    import live
    import perms
    e, route = live.event_and_route(eid)
    if not perms.can_view_event(e, g.user) or route["kind"] != "drive":
        abort(404)
    if edit and not perms.can_edit_event(e, g.user):
        abort(403)
    if not edit and not perms.can_see_event_content(e, g.user):
        abort(403)
    return e, route


def token_of(e):
    import live
    return (live.settings(e).get("drive") or {}).get("token")


def set_token(e, token):
    import live
    s = live.settings(e)
    s["drive"] = {"token": token} if token else {}
    db.update("events", "id = ?", [e["id"]], settings_json=json.dumps(s), updated_at=db.now())


def route_kind(e):
    return db.one("SELECT r.kind FROM routes r JOIN route_versions v ON v.route_id = r.id WHERE v.id = ?",
                  e["route_version_id"])["kind"]


def working(e):
    """(works, why not): the link opens drive mode while the event is open or active, and for
    KEEP_DAYS after its date."""
    import stages
    import live
    if live.is_paper(e):
        return False, "The event runs on paper."
    st = stages.status(e)
    if st in ("open", "active"):
        return True, ""
    if st == "closed":
        try:
            until = date.fromisoformat(e["event_date"]) + timedelta(days=KEEP_DAYS)
        except (TypeError, ValueError):
            return False, "The event is closed."
        if date.today() <= until:
            return True, ""
        return False, f"The event was more than {KEEP_DAYS} days ago."
    if st == "draft":
        return False, "It works once the event is open."
    return False, "The event was cancelled."


def link(e):
    import live
    t = token_of(e)
    return live.public_base() + url_for("drive_mode.page", token=t) if t else None


def context(e, can_edit):
    """The Drive mode section on a group drive event's page, or None for any other kind."""
    import live
    if route_kind(e) != "drive" or live.is_paper(e):      # drive mode is on phones: not for an event on paper
        return None
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    data = route_data(e, v["text"])
    ins = [r for r in data["rows"] if not r["note"]]
    works, why = working(e)
    return {"url": link(e), "works": works, "why": why, "can_edit": can_edit,
            "n": len(ins), "placed": sum(1 for r in ins if r["where"]), "track": bool(data["track"]),
            "rid": db.one("SELECT route_id FROM route_versions WHERE id = ?", e["route_version_id"])["route_id"]}


# ---------------------------------------------------------------- the route, for the phone

def plain(text):
    """Text as shown and read: no **markup**, line breaks as spaces."""
    return re.sub(r"\s+", " ", re.sub(r"\*+", "", (text or "").replace("\\n", " "))).strip()


def route_data(e, text):
    """What the phone needs: [{"num", "note", "text", "mileage", "shown", "where", "restart"}], the
    Before and After text, and the route's line."""
    import drive_positions
    body = routeinfo.split_header(text)[1]
    sections, _ = drive.parse_input(body, "drive")
    tsd.number_rows(sections)
    probe = [tsd.Row(n, None, line, is_note=True) for s in sections if s.kind in drive.TEXT_KINDS for n, line in s.lines]
    for r in probe:
        r.num = ""
    targets = tsd.ref_targets(sections + [tsd.Segment("route", rows=probe)], [])
    rows, before, after = [], [], []
    route_sections = [s for s in sections if s.kind == "route"]
    for si, s in enumerate(route_sections):
        for ri, r in enumerate(s.rows):
            rows.append({"num": None if r.is_note else r.num, "note": r.is_note,
                         "text": plain(tsd.fill_refs(r.instruction, targets)),
                         "mileage": float(r.mileage_raw) if r.mileage_raw and not r.is_note else None,
                         "shown": "" if r.is_note or r.mileage is None or r.hide_mileage else f"{r.mileage:.2f}",
                         "where": list(r.where) if r.where else None,
                         "restart": si > 0 and ri == 0})
    for s in sections:
        if s.kind in drive.TEXT_KINDS:
            paras = []
            for item in drive.text_items([tsd.fill_refs(line, targets) for _, line in s.lines]):
                if item["kind"] == "p":
                    paras.append("\n".join(plain(x) for x in item["lines"]))
                else:
                    paras += ["\u2022 " + plain(" ".join(b)) for b in item["bullets"]]
            (before if s.kind == "before" else after).append({"title": s.title or drive.DEFAULT_TITLES[s.kind],
                                                              "paras": [p for p in paras if p]})
    rid = db.one("SELECT route_id FROM route_versions WHERE id = ?", e["route_version_id"])["route_id"]
    return {"rows": rows, "before": before, "after": after, "track": drive_positions.track_of(rid) or []}


@bp.route("/drive/<token>")
def page(token):
    e = None
    if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token or ""):
        for ev in db.all("SELECT * FROM events WHERE settings_json LIKE ?", f'%"{token}"%'):
            if token_of(ev) == token:
                e = ev
    if e is None:
        return render_template("drive_off.html", why="This drive link isn't working: it may have been replaced or turned off."), 404
    works, why = working(e)
    if not works:
        return render_template("drive_off.html", why=why, e=e), 410
    import live
    v = db.one("SELECT text FROM route_versions WHERE id = ?", e["route_version_id"])
    import sheet
    return render_template("drive_mode.html", e=e, token=token, data=route_data(e, v["text"]),
                           pretty_date=sheet.pretty_date(e["event_date"] or ""), units=live.units_of(e))


SW = """// Drive mode's service worker: keeps the drive page and its scripts on the phone, so drive mode
// opens without signal once it has been opened with signal. The page itself is fetched fresh when
// there's signal (the route may have changed), and from the cache when there isn't.
const CACHE = 'drive-v1';
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const mine = url.pathname.startsWith('/drive/') || url.pathname.includes('/static/') || url.hostname === 'unpkg.com';
  if (!mine || url.hostname.endsWith('tile.openstreetmap.org')) return;
  e.respondWith(fetch(req).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
    return res;
  }).catch(() => caches.match(req).then(hit => hit || Response.error())));
});
"""


@bp.route("/drive/sw.js")
def service_worker():
    return Response(SW, mimetype="text/javascript", headers={"Service-Worker-Allowed": "/drive/", "Cache-Control": "no-cache"})


# ---------------------------------------------------------------- the event's link

@bp.route("/events/<int:eid>/drive-link", methods=["POST"])
@auth.login_required
def change(eid):
    from flask import request
    e, route = drive_event(eid)
    action = request.form.get("action")
    if action == "make":
        had = token_of(e)
        set_token(e, secrets.token_urlsafe(9))
        flash("Made a new drive link: the old one no longer works." if had else "Made the drive link.")
    elif action == "off":
        set_token(e, None)
        flash("Drive link turned off.")
    return redirect(url_for("events.event", eid=eid) + "#drive")


@bp.route("/events/<int:eid>/drive-cards")
@auth.login_required
def cards(eid):
    import qr
    e, route = drive_event(eid, edit=False)
    url = link(e)
    if not url:
        abort(404)
    return render_template("drive_cards.html", e=e, url=url, svg=qr.svg(url, "QR code to open drive mode"))
