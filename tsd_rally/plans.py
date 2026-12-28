"""Membership plans: what an account (and a club) may do. See the "Plan levels" project doc.

Accounts (users.plan):
  free     - view any public route and print its participant sheets; create and edit their own routes of the
             paper types (PAPER_KINDS) with all their stops and positions, and print them for a paper event;
             copy public routes of those types; measure on a phone; join clubs (club routes, sharing, helper).
             Their own events on paper (events.paper: no teams' phones). Clue trails and course markers are
             view only.
  premium  - all of Free, plus events (their own, through a personal club, and a club's as its organizer),
             live phone events, and clue trails and course marker routes.
Clubs (clubs.plan):
  club     - a Club account: runs club events (its admins, and its organizers who are Premium).
  none     - routes and members only, no events.
  personal - a member's own events (clubs.personal_user_id), hidden from club lists: on paper on Free.
Visitors (not signed in) see group drives in the library and print participant sheets; nothing else.

Paid plans come from Stripe subscriptions (subscriptions.py); site admins can also set plans by hand
(admin.py). When the plan columns are first added, existing club admins, organizers
and site admins become Premium and existing clubs become Club accounts, so nobody loses what they do today.
"""
import db

PLANS = {"free": "Free", "premium": "Premium"}
PREMIUM_PRICE = "Price to be set"                             # until Premium has a Stripe price (subscriptions.py)
CLUB_PLANS = {"club": "Club account", "none": "No account (courses and members only)"}
PAPER_KINDS = ("drive", "tsd", "photo", "hunt", "poker")     # Free members build and print these
PREMIUM_KINDS = ("trail", "markers")                          # live only: Premium members
VISITOR_SHEETS = ("participant", "info")                      # what someone who can't edit a route may print
NEED_PREMIUM = ("Clue trails and course marker rallies need Premium: they run live on the teams' phones, "
                "so on Free they're view only.")


def migrate(con):
    """Add the plan columns, and on the first start with them keep everyone's abilities as they were."""
    have = {r["name"] for r in con.execute("PRAGMA table_info(users)")}
    if "plan" not in have:
        con.execute("ALTER TABLE users ADD COLUMN plan TEXT NOT NULL DEFAULT 'free'")
        con.execute("UPDATE users SET plan = 'premium' WHERE is_site_admin = 1 OR id IN "
                    "(SELECT user_id FROM club_members WHERE role IN ('admin', 'organizer') AND status = 'active')")
    have = {r["name"] for r in con.execute("PRAGMA table_info(clubs)")}
    if "plan" not in have:
        con.execute("ALTER TABLE clubs ADD COLUMN plan TEXT NOT NULL DEFAULT 'club'")
    if "personal_user_id" not in have:
        con.execute("ALTER TABLE clubs ADD COLUMN personal_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE")


def plan(user):
    if user is None:
        return None
    return "premium" if user["is_site_admin"] else (user["plan"] or "free")


def is_premium(user):
    return plan(user) == "premium"


def has_seat(user):
    """An admin or organizer seat in a Club account gives that role's abilities whatever the person's own
    plan (seats.py); losing the seat, their own plan applies again."""
    import seats
    return seats.holds_seat(user)


def kinds_for(user):
    """The route types this person may create or copy into: the live-only ones with Premium or a club seat."""
    if user is None:
        return ("tsd", "drive")             # the editor without an account: paper sheets only
    return PAPER_KINDS + (PREMIUM_KINDS if is_premium(user) or has_seat(user) else ())


def can_create_kind(user, kind):
    return kind in kinds_for(user)


def can_print_route(route, user, can_edit):
    """Clue trails and course markers are view only below Premium (they only run live)."""
    return can_edit or route["kind"] not in PREMIUM_KINDS or is_premium(user) or has_seat(user)


def can_copy_route(route, user):
    return user is not None and can_create_kind(user, route["kind"])


def sheets_for(route, user, can_edit, modes):
    """The print form's sheets: everything for the route's editors, the participant sheet (and additional
    information) for everyone else."""
    if can_edit:
        return modes
    return {k: v for k, v in modes.items() if k in VISITOR_SHEETS}


# ---------------------------------------------------------------- clubs and events

def personal_club(user, create=False):
    """A member's own events live in a club of their own (plan 'personal'), so they work like any club's
    events: live with Premium, on paper on Free (paper_only). Made the first time they create an event for
    themselves."""
    c = db.one("SELECT * FROM clubs WHERE personal_user_id = ?", user["id"])
    if c or not create:
        return c
    import re
    base = f"{user['name']} (personal)"
    name, n = base, 2
    while db.one("SELECT 1 FROM clubs WHERE name = ?", name):
        name, n = f"{base} {n}", n + 1
    slug = "personal-" + (re.sub(r"[^a-z0-9]+", "-", user["name"].lower()).strip("-") or "member") + f"-{user['id']}"
    cid = db.insert("clubs", name=name, slug=slug, plan="personal", personal_user_id=user["id"],
                    created_by=user["id"], created_at=db.now())
    db.insert("club_members", club_id=cid, user_id=user["id"], role="admin", status="active", joined_at=db.now())
    return db.one("SELECT * FROM clubs WHERE id = ?", cid)


def event_clubs(user):
    """Clubs this person can create events for: Club accounts where they hold an admin or organizer seat
    (whatever their own plan), and their personal club (on Free, for paper events)."""
    if user is None:
        return []
    rows = db.all("SELECT c.*, m.role FROM clubs c JOIN club_members m ON m.club_id = c.id "
                  "WHERE m.user_id = ? AND m.status = 'active' AND m.role IN ('admin', 'organizer') "
                  "AND c.plan = 'club' ORDER BY c.name", user["id"])
    out = list(rows)
    mine = personal_club(user)
    if mine:
        out.append(mine)
    return out


def can_create_events(user):
    """Any member: their own events (on paper on Free, live with Premium), and the seat holders (admins
    and organizers) of Club accounts for the club."""
    return user is not None


PAPER_EVENT_KINDS = PAPER_KINDS                    # types an event can run on paper
PHONE_OPTIONAL = ("photo", "hunt", "poker")        # types that choose: on the teams' phones, or on paper
NEED_PREMIUM_LIVE = ("Your own events run on paper on Free. Running on the teams' phones needs Premium, "
                     "or a club account's event.")


def paper_only(club):
    """Must this club's events run on paper? A Free member's own events (their personal club)."""
    if club is None or not club["personal_user_id"]:
        return False
    return not is_premium(db.one("SELECT * FROM users WHERE id = ?", club["personal_user_id"]))


def can_be_organizer(user):
    """Anyone can hold an organizer seat: the seat brings the abilities (seats.py)."""
    return user is not None


PUBLIC_CLUBS_SQL = "personal_user_id IS NULL"     # clubs to list: not the personal ones
