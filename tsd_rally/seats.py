"""Club account levels and seats.

A Club account (clubs.plan 'club') has a level, which gives it a number of administrator seats and
organizer seats, plus any add-on seats. Whoever holds a seat (an active admin or organizer of a Club
account) has everything that role can do, whatever their own plan: a Free member given an organizer
seat creates the club's events and its live route types. Leaving the club, or losing the role, takes
that away and their own plan applies again (plans.has_seat). Personal clubs and clubs without an
account have no seats.

The levels are rows in club_levels, so seat counts can change without code: a site admin edits them on
the admin Clubs page, and sets each club's level and add-ons there for clubs not paid through Stripe. A
level's price is its Stripe Price (Site admin › Prices, subscriptions.py). A level's seats of None means
unlimited. A hidden level is never offered on the About page or at
sign-up: a site admin puts a club on it by hand, to give it seats without moving it to a dearer level, or
to let it try something new. The site won't give a seat past the limit: making
someone an admin or organizer, or adding them with that role, is refused with a message (a club
already over its limit, after a level change, keeps everyone but gives no new seats).
"""
from flask import g

import db

SEAT_ROLES = ("admin", "organizer")
ROLE_NAMES = {"admin": "administrator", "organizer": "organizer"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS club_levels (
    key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    admins INTEGER,                         -- seats; NULL: unlimited
    organizers INTEGER,
    sort INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0       -- 1: not offered (About page, sign-up); a site admin moves clubs onto it
);
"""
SEED = (("basic", "Basic", 3, 5, 10),
        ("intermediate", "Intermediate", 6, 10, 20),
        ("top", "Top tier", None, None, 30))
DEFAULT_LEVEL = "basic"


def migrate(con):
    new = con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'club_levels'").fetchone() is None
    con.executescript(SCHEMA)
    if new:
        con.executemany("INSERT INTO club_levels (key, name, admins, organizers, sort) VALUES (?, ?, ?, ?, ?)", SEED)
    cols = {r["name"] for r in con.execute("PRAGMA table_info(club_levels)")}
    if "hidden" not in cols:
        con.execute("ALTER TABLE club_levels ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
    if "price" in cols:
        # the old price note (a placeholder before Stripe Prices): rebuilt without it, which works on any
        # SQLite (DROP COLUMN needs 3.35)
        con.executescript("""
CREATE TABLE club_levels_new (
    key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    admins INTEGER,
    organizers INTEGER,
    sort INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0
);
INSERT INTO club_levels_new (key, name, admins, organizers, sort, hidden)
    SELECT key, name, admins, organizers, sort, hidden FROM club_levels;
DROP TABLE club_levels;
ALTER TABLE club_levels_new RENAME TO club_levels;
""")
    have = {r["name"] for r in con.execute("PRAGMA table_info(clubs)")}
    for col, decl in (("level", f"TEXT NOT NULL DEFAULT '{DEFAULT_LEVEL}'"), ("extra_admins", "INTEGER NOT NULL DEFAULT 0"),
                      ("extra_organizers", "INTEGER NOT NULL DEFAULT 0")):
        if col not in have:
            con.execute(f"ALTER TABLE clubs ADD COLUMN {col} {decl}")


def levels(offered=False):
    """Every level, or with offered=True only the ones shown to the public (About page, sign-up)."""
    return db.all("SELECT * FROM club_levels" + (" WHERE hidden = 0" if offered else "") + " ORDER BY sort, name")


def offered(key):
    """The offered level with this key, or None."""
    return db.one("SELECT * FROM club_levels WHERE key = ? AND hidden = 0", key)


def level(key):
    return (db.one("SELECT * FROM club_levels WHERE key = ?", key)
            or db.one("SELECT * FROM club_levels ORDER BY hidden, sort LIMIT 1"))


def applies(club):
    return club is not None and club["plan"] == "club" and not club["personal_user_id"]


def limits(club):
    """{'admin': seats or None (unlimited), 'organizer': ..., 'level': row}; None for a club without seats."""
    if not applies(club):
        return None
    lv = level(club["level"])
    if lv is None:
        return {"admin": None, "organizer": None, "level": None}
    add = lambda base, extra: None if base is None else base + (extra or 0)
    return {"admin": add(lv["admins"], club["extra_admins"]), "organizer": add(lv["organizers"], club["extra_organizers"]),
            "level": lv}


def used(club_id):
    rows = db.all("SELECT role, COUNT(*) AS n FROM club_members WHERE club_id = ? AND status = 'active' "
                  "AND role IN ('admin', 'organizer') GROUP BY role", club_id)
    out = {"admin": 0, "organizer": 0}
    out.update({r["role"]: r["n"] for r in rows})
    return out


def summary(club):
    """For the club page and the admin Clubs page: {level, rows: [{role, name, used, limit, over, full}]}."""
    lim = limits(club)
    if lim is None:
        return None
    u = used(club["id"])
    rows = []
    for role in SEAT_ROLES:
        n, cap = u[role], lim[role]
        rows.append({"role": role, "name": ROLE_NAMES[role], "used": n, "limit": cap,
                     "full": cap is not None and n >= cap, "over": cap is not None and n > cap})
    return {"level": lim["level"], "rows": rows, "extra_admins": club["extra_admins"], "extra_organizers": club["extra_organizers"]}


def check(club, user_id, role):
    """None if `user_id` may have `role` in the club, else a message why not (no seat left)."""
    if role not in SEAT_ROLES or not applies(club):
        return None
    m = db.one("SELECT role, status FROM club_members WHERE club_id = ? AND user_id = ?", club["id"], user_id) if user_id else None
    if m and m["status"] == "active" and m["role"] == role:
        return None                                    # already holds this seat
    cap = limits(club)[role]
    if cap is None or used(club["id"])[role] < cap:
        return None
    lv = limits(club)["level"]
    return (f"{club['name']} has no {ROLE_NAMES[role]} seat left: its {lv['name'] if lv else ''} level gives {cap}. "
            f"Free one up by changing someone's role, or ask CarRallys about more seats.")


# ---------------------------------------------------------------- what a seat gives

def holds_seat(user):
    """Is this person an active admin or organizer of a Club account? (cached for the request)"""
    if user is None:
        return False
    cache = g.setdefault("_seat_cache", {})
    if user["id"] not in cache:
        cache[user["id"]] = bool(db.one(
            "SELECT 1 FROM club_members m JOIN clubs c ON c.id = m.club_id WHERE m.user_id = ? AND m.status = 'active' "
            "AND m.role IN ('admin', 'organizer') AND c.plan = 'club' AND c.personal_user_id IS NULL", user["id"]))
    return cache[user["id"]]


def forget_cache():
    g.pop("_seat_cache", None)
