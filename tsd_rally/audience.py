"""Who can see an event besides its organizers and helpers (docs/design/courses-and-events.md, phase 3).

An event is **private** (its organizers and helpers only, plus anyone with a share link), **shared with
clubs**, or **public**:

| | Private | Shared with clubs | Public |
| Shared clubs' admins | - | details and results | details |
| Shared clubs' members | - | details | details |
| Signed-in members | - | - | details, and secrets once it has closed |
| Visitors | - | - | details, never secrets |

Before an event runs (open or active), everyone but its organizers and helpers sees only its
**announcement**: title, date, type, club, the organizers' words and where it starts. Details (the
participant documents) open up once it closes; secrets are the rest of its print list (the rally master
sheet, answer keys). A draft isn't announced. Results are never public: organizers, the shared clubs'
admins, and the teams on their team page.
"""
from flask import g

import db
import perms

VISIBILITIES = {"private": "Private", "clubs": "Shared with clubs", "public": "Public"}
LEVELS = ("announcement", "details", "secrets")


def migrate(con):
    have = {r[1] for r in con.execute("PRAGMA table_info(events)")}
    if "visibility" not in have:
        con.execute("ALTER TABLE events ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private'")
    if "announcement" not in have:
        con.execute("ALTER TABLE events ADD COLUMN announcement TEXT")
    # courses are private or public (phase 3): a "Public on a date" course whose date has passed is public;
    # "My club" is no longer offered (none were in use), and any left become private
    from datetime import date
    con.execute("UPDATE routes SET visibility = 'public', public_after = NULL WHERE visibility = 'public_after' "
                "AND public_after IS NOT NULL AND public_after <= ?", (date.today().isoformat(),))
    con.execute("UPDATE routes SET visibility = 'private' WHERE visibility = 'club'")
    con.execute("""CREATE TABLE IF NOT EXISTS event_clubs (
        event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
        PRIMARY KEY (event_id, club_id))""")


def shared_clubs(eid):
    return db.all("SELECT c.* FROM event_clubs ec JOIN clubs c ON c.id = ec.club_id WHERE ec.event_id = ? "
                  "ORDER BY c.name COLLATE NOCASE", eid)


def _in_shared_club(e, user, roles=None):
    if user is None:
        return False
    sql = ("SELECT 1 FROM event_clubs ec JOIN club_members m ON m.club_id = ec.club_id "
           "WHERE ec.event_id = ? AND m.user_id = ? AND m.status = 'active'")
    args = [e["id"], user["id"]]
    if roles:
        sql += f" AND m.role IN ({', '.join('?' for _ in roles)})"
        args += list(roles)
    return db.one(sql, *args) is not None


def level(e, user=None):
    """What someone who isn't one of the event's organizers or helpers may see: None, 'announcement',
    'details' or 'secrets'."""
    user = g.get("user") if user is None else user
    if e["status"] == "draft":
        return None
    vis = e["visibility"] if "visibility" in e.keys() else "private"
    if vis == "clubs":
        allowed = _in_shared_club(e, user)
    elif vis == "public":
        allowed = True
    else:
        allowed = False
    if not allowed:
        return None
    if e["status"] != "closed":
        return "announcement"
    return "secrets" if vis == "public" and user is not None else "details"


def can_see_results(e, user=None):
    """Organizers (perms), and once it has closed, the admins of the clubs it's shared with."""
    user = g.get("user") if user is None else user
    if perms.can_see_event_content(e, user):
        return True
    return (e["status"] == "closed" and (e["visibility"] if "visibility" in e.keys() else "private") == "clubs"
            and _in_shared_club(e, user, ("admin",)))


def doc_kinds(e, user=None):
    """Print list kinds this person may open as an audience member: a set, None for all, or empty."""
    import events
    lv = level(e, user)
    if lv == "secrets":
        return None
    if lv == "details":
        return set(events.SHARE_SCOPES["entrant"][1])
    return set()


def for_club(club_id, user=None):
    """Events held by or shared with a club that this person may see (as organizer, helper or audience),
    newest first."""
    user = g.get("user") if user is None else user
    rows = db.all("SELECT DISTINCT e.* FROM events e LEFT JOIN event_clubs ec ON ec.event_id = e.id "
                  "WHERE e.club_id = ? OR ec.club_id = ? ORDER BY e.event_date DESC, e.id DESC", club_id, club_id)
    return [e for e in rows if perms.can_view_event(e, user) or level(e, user)]


def for_route(route_id):
    """Every event run on a route (on its versions, or on an event's own copy of it), newest first."""
    return db.all("SELECT DISTINCT e.*, c.name AS club_name, c.personal_user_id FROM events e "
                  "JOIN route_versions v ON v.id = e.route_version_id JOIN routes r ON r.id = v.route_id "
                  "JOIN clubs c ON c.id = e.club_id "
                  "WHERE (r.id = ? OR r.copied_from_id = ? AND r.event_id IS NOT NULL) AND e.status != 'cancelled' "
                  "ORDER BY e.event_date DESC, e.id DESC", route_id, route_id)
