"""Getting back to where you started.

Working on an event, the event page's links to its route (View route, Edit route, the stop editor)
carry ?event=<id>. The route's pages (the route page, the route text editor, the stop editors and
the pages within them) then show "Back to the event" while you work there. Arriving at the library
or the dashboard means you've moved on, so it's forgotten; a route reached any other way shows only
its own way back (the route page), as before.

Reached from the event, the route's pages also show the event in their breadcrumbs and the top bar
(_route_crumbs.html), and the route page leaves out what the event page does itself: Create an event,
Download and Print-ready sheets.
"""
from flask import g, request, session, url_for

import db
import perms

KEY = "return_event"
FORGET_AT = {"library.index", "events.dashboard"}


def before_request():
    """Note ?event= on a route's page; forget at the library or dashboard."""
    if request.endpoint in FORGET_AT:
        session.pop(KEY, None)
        return
    rid = (request.view_args or {}).get("rid")
    eid = request.args.get("event", type=int)
    if rid is not None and eid:
        session[KEY] = {"rid": int(rid), "eid": eid}


def event_for(rid):
    """{url, title, uses, latest, switch_url} of the event to go back to from this route's pages, or
    None. Only for an event the person can see that still uses this route. switch_url is set when the
    route has a newer version than the event uses and the person may switch the event to it."""
    m = session.get(KEY)
    if not isinstance(m, dict) or m.get("rid") != rid or g.get("user") is None:
        return None
    e = db.one("SELECT e.* FROM events e JOIN route_versions v ON v.id = e.route_version_id "
               "WHERE e.id = ? AND v.route_id = ?", m.get("eid"), rid)
    if e is None or not perms.can_view_event(e, g.user):
        return None
    import stages
    route = db.one("SELECT r.current_version_id, v.number FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                   "WHERE r.id = ?", rid)
    uses = db.one("SELECT number FROM route_versions WHERE id = ?", e["route_version_id"])["number"]
    newer = route["current_version_id"] != e["route_version_id"] and route["number"] > uses
    can_switch = newer and perms.can_edit_event(e, g.user) and not stages.setup_locked(e)
    return {"url": url_for("events.event", eid=e["id"]), "title": e["title"], "uses": uses, "latest": route["number"],
            "switch_url": url_for("events.change_route", eid=e["id"]) if can_switch else None}
