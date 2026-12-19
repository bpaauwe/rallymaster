"""Who may see and change what. See docs/design/route-management.md, "Who can do what".

Club roles: admin, organizer, member (only active memberships count).
Route: owner (who added it), editors, and the organizers and admins of the owning club.
Event: organizers (edit), helpers (view and print), and the club's admins (edit). Helpers don't see a
draft event, and see its route, photos, board and print list only once it is active (stages.py).
While an event is open or active it holds its route back: only the route's editors and the event's
own organizers see it, whatever the route's visibility says.
"""
from datetime import date

from flask import has_request_context, session

import db

ORGANIZER_ROLES = ("admin", "organizer")


def today():
    return date.today().isoformat()


def is_site_admin(user):
    return bool(user) and bool(user["is_site_admin"])


def club_role(user, club_id):
    """The user's active role in the club, or None."""
    if user is None or club_id is None:
        return None
    m = db.one("SELECT role FROM club_members WHERE club_id = ? AND user_id = ? AND status = 'active'",
               club_id, user["id"])
    return m["role"] if m else None


def is_member(user):
    """Is the user an active member of any club (or a site admin)? (Which route types someone creates is up to
    their plan now: plans.py.)"""
    if user is None:
        return False
    if is_site_admin(user):
        return True
    return db.one("SELECT 1 FROM club_members WHERE user_id = ? AND status = 'active' LIMIT 1", user["id"]) is not None


def is_club_admin(user, club_id):
    return bool(user) and (user["is_site_admin"] or club_role(user, club_id) == "admin")


def is_organizer(user, club_id):
    return bool(user) and (user["is_site_admin"] or club_role(user, club_id) in ORGANIZER_ROLES)


def organizer_clubs(user):
    """Clubs the user can create events for (plans.event_clubs: by plan)."""
    import plans
    return plans.event_clubs(user)


# ---------------------------------------------------------------- routes

def is_public(route):
    if route["visibility"] == "public":
        return True
    return route["visibility"] == "public_after" and bool(route["public_after"]) and route["public_after"] <= today()


def is_route_editor(route, user):
    return bool(user) and db.one("SELECT 1 FROM route_editors WHERE route_id = ? AND user_id = ?",
                                 route["id"], user["id"]) is not None


def _event_of_copy(route):
    """The event an event's own copy of a route belongs to (eventroute.py), or None."""
    if "event_id" not in route.keys() or route["event_id"] is None:
        return None
    return db.one("SELECT * FROM events WHERE id = ?", route["event_id"])


def can_manage_route(route, user):
    """Change who can see and edit it: the owner, the owning club's organizers, site admins. An event's
    own copy: the event's organizers (and its club's admins)."""
    if user is None:
        return False
    if "event_id" in route.keys() and route["event_id"] is not None:
        e = _event_of_copy(route)
        return bool(user["is_site_admin"]) or (e is not None and can_edit_event(e, user))
    return (route["owner_user_id"] == user["id"] or bool(user["is_site_admin"])
            or is_organizer(user, route["owner_club_id"]))


def can_edit_route(route, user):
    return can_manage_route(route, user) or is_route_editor(route, user)


def share_scopes(kind, target_id):
    """Scopes of the active share links for this route or event that were opened in this browser
    session (see share.py)."""
    ids = [i for i in (session.get("shares") or []) if isinstance(i, int)] if has_request_context() else []
    if not ids:
        return set()
    rows = db.all(f"SELECT scope FROM share_links WHERE id IN ({','.join('?' * len(ids))}) "
                  "AND kind = ? AND target_id = ? AND revoked_at IS NULL", *ids, kind, target_id)
    return {r["scope"] for r in rows}


def can_share_route(route, user):
    """Share by link: whoever manages it, or any editor once the route is public anyway. Never an
    event's own copy: the event is what's shared."""
    if "event_id" in route.keys() and route["event_id"] is not None:
        return False
    return can_manage_route(route, user) or (is_public(route) and can_edit_route(route, user))


HELD_STATUSES = ("open", "active")


def held_back(route, user):
    """Is an event holding this route back from this person: one being set up (draft), open or running?
    From the moment an event uses a route until it closes, only the route's editors and the holding
    events' own organizers (and club admins) see it, whatever its visibility: club members and visitors
    can't study the route, its map or its sheets ahead of the event.

    Only an event made by someone who can edit the route holds it (their own route, built for the
    event). An event on someone else's published route uses it as published and doesn't hide it.
    (Replaced by event announcements in phase 3 of docs/design/courses-and-events.md.)"""
    if can_edit_route(route, user):
        return False
    events = db.all("SELECT e.* FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "WHERE v.route_id = ? AND e.status IN ('draft', 'open', 'active')", route["id"])
    for e in events:
        maker = db.one("SELECT * FROM users WHERE id = ?", e["created_by"])
        if maker is not None and can_edit_route(route, maker) and not can_edit_event(e, user):
            return True
    return False


def runs_route(route, user):
    """Does the user organize an event that uses this route? (Its sheets and downloads are theirs too.)"""
    if user is None:
        return False
    events = db.all("SELECT e.* FROM events e JOIN route_versions v ON v.id = e.route_version_id WHERE v.route_id = ?",
                    route["id"])
    return any(can_edit_event(e, user) for e in events)


def can_view_route(route, user):
    e = _event_of_copy(route)
    if e is not None or ("event_id" in route.keys() and route["event_id"] is not None):
        # an event's own copy: whoever may see the event's content
        return user is not None and (bool(user["is_site_admin"]) or (e is not None and can_see_event_content(e, user)))
    if held_back(route, user):
        return False
    if is_public(route):
        return True
    if share_scopes("route", route["id"]):
        return True
    if user is None:
        return False
    if can_edit_route(route, user):
        return True
    if route["visibility"] == "club" and club_role(user, route["owner_club_id"]) is not None:
        return True
    # an event's organizers can read the route it uses
    events = db.all("SELECT e.* FROM events e JOIN route_versions v ON v.id = e.route_version_id WHERE v.route_id = ?",
                    route["id"])
    return any(can_edit_event(e, user) for e in events)


def visible_sql(user, r="r"):
    """SQL condition (and its arguments) for the routes the user can see; matches can_view_route."""
    sql = (f"({r}.visibility = 'public' OR ({r}.visibility = 'public_after' AND {r}.public_after IS NOT NULL "
           f"AND {r}.public_after <= ?))")
    args = [today()]
    # held back by an event made by someone who can edit the route (see held_back)
    held = (f"EXISTS (SELECT 1 FROM events hx JOIN route_versions hv ON hv.id = hx.route_version_id "
            f"WHERE hv.route_id = {r}.id AND hx.status IN ('draft', 'open', 'active') "
            f"AND (hx.created_by = {r}.owner_user_id "
            f"OR EXISTS (SELECT 1 FROM route_editors he WHERE he.route_id = {r}.id AND he.user_id = hx.created_by) "
            f"OR EXISTS (SELECT 1 FROM club_members hm WHERE hm.club_id = {r}.owner_club_id AND hm.user_id = hx.created_by "
            f"AND hm.status = 'active' AND hm.role IN ('admin', 'organizer')))")
    listed = f"{r}.event_id IS NULL"          # events' own copies are never listed
    if user is None:
        return f"({listed} AND {sql} AND NOT {held}))", args
    if user["is_site_admin"]:
        return listed, []
    uid = user["id"]
    # held back unless every holding event is one this user organizes (or whose club they administer)
    held_from_me = (held + " AND NOT EXISTS (SELECT 1 FROM event_organizers ho WHERE ho.event_id = hx.id "
                    "AND ho.user_id = ? AND ho.role = 'organizer') AND NOT EXISTS (SELECT 1 FROM club_members ha "
                    "WHERE ha.club_id = hx.club_id AND ha.user_id = ? AND ha.role = 'admin' AND ha.status = 'active'))")
    editor = (f"{r}.owner_user_id = ? "
              f"OR EXISTS (SELECT 1 FROM route_editors e WHERE e.route_id = {r}.id AND e.user_id = ?) "
              f"OR EXISTS (SELECT 1 FROM club_members m WHERE m.club_id = {r}.owner_club_id AND m.user_id = ? "
              f"AND m.status = 'active' AND m.role IN ('admin', 'organizer'))")
    member = (f"EXISTS (SELECT 1 FROM club_members cm WHERE cm.club_id = {r}.owner_club_id AND cm.user_id = ? "
              f"AND cm.status = 'active' AND {r}.visibility = 'club')")
    sql = f"({listed} AND (({editor}) OR (({sql} OR {member}) AND NOT {held_from_me})))"
    return sql, [uid, uid, uid] + args + [uid, uid, uid]


# ---------------------------------------------------------------- events

def event_role(event, user):
    """'admin' (club admin or site admin), 'organizer', 'helper' or None."""
    if user is None:
        return None
    if is_club_admin(user, event["club_id"]):
        return "admin"
    row = db.one("SELECT role FROM event_organizers WHERE event_id = ? AND user_id = ?", event["id"], user["id"])
    return row["role"] if row else None


def can_view_event(event, user):
    """See the event at all: organizers always, helpers once it isn't a draft."""
    role = event_role(event, user)
    if role == "helper":
        return event["status"] != "draft"
    return role is not None


def can_see_event_content(event, user):
    """The event's route, photos, board and print list: organizers always, helpers once it is active."""
    role = event_role(event, user)
    if role == "helper":
        return event["status"] in ("active", "closed")
    return role is not None


def can_edit_event(event, user):
    return event_role(event, user) in ("admin", "organizer")
