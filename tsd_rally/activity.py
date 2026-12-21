"""How much a route is used: views of its page, prints of its sheets and copies, for choosing the
start page's Featured routes (library.featured_routes).

One row per route, action and person per day, so reloading a page or printing five sheets in a row
counts once. A person is a signed-in member's account, or for a visitor a random id kept in their
session cookie (nothing about the visitor is stored). The route's own editors aren't counted, nor
are search engines and other robots.
"""
import random
import re
import secrets
from datetime import datetime, timedelta, timezone

from flask import g, request, session

import db
import perms

ACTIONS = ("view", "print", "copy")
WEIGHTS = {"print": 3, "copy": 2, "view": 1}    # printing the sheets means someone's about to drive it
WINDOW_DAYS = 90                                # featured routes rank by the last 90 days
EVENT_WEIGHT = 5                                # an event run on the route (or on an event's copy of it),
                                                # announced or run, dated within the window or later
KEEP_DAYS = 400                                 # older rows are removed now and then

SCHEMA = """
CREATE TABLE IF NOT EXISTS route_activity (
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    action TEXT NOT NULL,                     -- view | print | copy
    who TEXT NOT NULL,                        -- u:<user id> or s:<random visitor id>
    day TEXT NOT NULL,                        -- YYYY-MM-DD (UTC)
    PRIMARY KEY (route_id, action, who, day)
);
CREATE INDEX IF NOT EXISTS ix_route_activity_day ON route_activity(day);
"""

ROBOTS = re.compile(r"bot|crawl|spider|slurp|preview|fetch|monitor|curl|wget|python-requests|headless", re.I)


def migrate(con):
    con.executescript(SCHEMA)


def today(offset_days=0):
    return (datetime.now(timezone.utc) + timedelta(days=offset_days)).strftime("%Y-%m-%d")


def who():
    """The person doing this, or None when it shouldn't count (a robot, or no browser agent at all)."""
    agent = request.headers.get("User-Agent", "")
    if not agent or ROBOTS.search(agent):
        return None
    if g.user:
        return f"u:{g.user['id']}"
    if "vid" not in session:
        session["vid"] = secrets.token_urlsafe(12)
    return f"s:{session['vid']}"


def record(route, action):
    """Count `action` on `route` for this person today (at most once). Never raises: counting must not
    get in the way of the page."""
    if route is None or action not in ACTIONS or request.method == "HEAD":
        return
    try:
        if perms.can_edit_route(route, g.user):
            return
        person = who()
        if person is None:
            return
        db.run("INSERT OR IGNORE INTO route_activity (route_id, action, who, day) VALUES (?, ?, ?, ?)",
               route["id"], action, person, today())
        if random.random() < 0.01:
            db.run("DELETE FROM route_activity WHERE day < ?", today(-KEEP_DAYS))
    except Exception:       # a locked or read-only database: skip the count
        pass


def record_print(route_id):
    """A print from the print form (/generate, /pdf), which says which route it's for."""
    try:
        rid = int(route_id or 0)
    except (TypeError, ValueError):
        return
    if not rid:
        return
    route = db.one("SELECT * FROM routes WHERE id = ?", rid)
    if route and perms.can_view_route(route, g.user):
        record(route, "print")


def score_sql():
    """SQL for a route's activity score over the window, for `r.id`, plus its arguments: its views,
    prints and copies, and the events run on it (docs/design/courses-and-events.md, phase 3)."""
    weight = " ".join(f"WHEN '{a}' THEN {w}" for a, w in WEIGHTS.items())
    since = today(-WINDOW_DAYS)
    return (f"((SELECT COALESCE(SUM(CASE a.action {weight} ELSE 0 END), 0) FROM route_activity a "
            "WHERE a.route_id = r.id AND a.day >= ?) + "
            f"{EVENT_WEIGHT} * (SELECT COUNT(DISTINCT ev.id) FROM events ev "
            "JOIN route_versions ev_v ON ev_v.id = ev.route_version_id JOIN routes ev_r ON ev_r.id = ev_v.route_id "
            "WHERE (ev_r.id = r.id OR (ev_r.copied_from_id = r.id AND ev_r.event_id IS NOT NULL)) "
            "AND ev.status IN ('open', 'active', 'closed') AND COALESCE(ev.event_date, '') >= ?))", [since, since])


def counts(rid):
    """{action: number} for one route over the window."""
    rows = db.all("SELECT action, COUNT(*) AS n FROM route_activity WHERE route_id = ? AND day >= ? GROUP BY action",
                  rid, today(-WINDOW_DAYS))
    return {a: 0 for a in ACTIONS} | {r["action"]: r["n"] for r in rows}
