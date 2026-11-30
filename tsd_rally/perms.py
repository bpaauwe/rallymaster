"""Who may see and change what. See docs/design/route-management.md, "Who can do what".

Club roles: admin, organizer, member (only active memberships count).
Route: owner (who added it), editors, and the organizers and admins of the owning club.
Event: organizers (edit), helpers (view and print), and the club's admins (edit).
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


def is_club_admin(user, club_id):
    return bool(user) and (user["is_site_admin"] or club_role(user, club_id) == "admin")


def is_organizer(user, club_id):
    return bool(user) and (user["is_site_admin"] or club_role(user, club_id) in ORGANIZER_ROLES)


def organizer_clubs(user):
    """Clubs the user can create events for."""
    if user is None:
        return []
    return db.all("SELECT c.* FROM clubs c JOIN club_members m ON m.club_id = c.id "
                  "WHERE m.user_id = ? AND m.status = 'active' AND m.role IN ('admin', 'organizer') "
                  "ORDER BY c.name", user["id"])


# ---------------------------------------------------------------- routes

def is_public(route):
    if route["visibility"] == "public":
        return True
    return route["visibility"] == "public_after" and bool(route["public_after"]) and route["public_after"] <= today()


def is_route_editor(route, user):
    return bool(user) and db.one("SELECT 1 FROM route_editors WHERE route_id = ? AND user_id = ?",
                                 route["id"], user["id"]) is not None


def can_manage_route(route, user):
    """Change who can see and edit it: the owner, the owning club's organizers, site admins."""
    if user is None:
        return False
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
    """Share by link: whoever manages it, or any editor once the route is public anyway."""
    return can_manage_route(route, user) or (is_public(route) and can_edit_route(route, user))


def can_view_route(route, user):
    if is_public(route):
        return True
    if share_scopes("route", route["id"]):
        return True
    if user is None:
        return False
    if can_edit_route(route, user):
        return True
    return route["visibility"] == "club" and club_role(user, route["owner_club_id"]) is not None


def visible_sql(user, r="r"):
    """SQL condition (and its arguments) for the routes the user can see; matches can_view_route."""
    sql = (f"({r}.visibility = 'public' OR ({r}.visibility = 'public_after' AND {r}.public_after IS NOT NULL "
           f"AND {r}.public_after <= ?))")
    args = [today()]
    if user is None:
        return sql, args
    if user["is_site_admin"]:
        return "1 = 1", []
    uid = user["id"]
    sql = (f"({sql} OR {r}.owner_user_id = ? "
           f"OR EXISTS (SELECT 1 FROM route_editors e WHERE e.route_id = {r}.id AND e.user_id = ?) "
           f"OR EXISTS (SELECT 1 FROM club_members m WHERE m.club_id = {r}.owner_club_id AND m.user_id = ? "
           f"AND m.status = 'active' AND (m.role IN ('admin', 'organizer') OR {r}.visibility = 'club')))")
    return sql, args + [uid, uid, uid]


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
    return event_role(event, user) is not None


def can_edit_event(event, user):
    return event_role(event, user) in ("admin", "organizer")
