"""The database: accounts, clubs, the route library and events.

Uses Python's built-in sqlite3, so nothing extra has to be installed on the host. All SQL in the
app goes through the helpers here (and the queries in the blueprint modules use plain SQL that
MySQL also understands), so moving to SQLAlchemy or MySQL later is contained.

The database file is instance/rally.sqlite3 next to app.py, or the path in the RALLY_DATABASE
environment variable. Tables are created on first use.
"""
import os
import sqlite3
from datetime import datetime, timezone

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    email_verified_at TEXT,
    is_site_admin INTEGER NOT NULL DEFAULT 0,
    disabled_at TEXT,                         -- set: the account can't sign in
    last_login_at TEXT,
    prefs TEXT NOT NULL DEFAULT '{}',         -- JSON: remembered choices, such as how tables are sorted
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clubs (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    slug TEXT NOT NULL UNIQUE,
    region TEXT NOT NULL DEFAULT '',
    logo TEXT NOT NULL DEFAULT '',            -- PNG/JPEG data URL, as the sheets take it
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS club_members (
    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'member',      -- admin | organizer | member
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | active
    joined_at TEXT NOT NULL,
    PRIMARY KEY (club_id, user_id)
);
CREATE TABLE IF NOT EXISTS routes (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT 'tsd',         -- tsd | drive (later: gimmick kinds)
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    author_name TEXT NOT NULL DEFAULT '',
    attribution_note TEXT NOT NULL DEFAULT '',
    owner_user_id INTEGER NOT NULL REFERENCES users(id),
    owner_club_id INTEGER REFERENCES clubs(id) ON DELETE SET NULL,
    visibility TEXT NOT NULL DEFAULT 'private',   -- private | club | public_after | public
    public_after TEXT,                        -- date the route becomes public (public_after only)
    start_address TEXT NOT NULL DEFAULT '',
    end_address TEXT NOT NULL DEFAULT '',
    area_towns TEXT NOT NULL DEFAULT '',
    area_counties TEXT NOT NULL DEFAULT '',
    area_note TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL DEFAULT '',      -- novice | intermediate | expert
    tags TEXT NOT NULL DEFAULT '',            -- comma separated
    measured_on TEXT,
    distance REAL,                            -- miles, as entered (blank: worked out from the mileages)
    driving_time_s INTEGER,                   -- as entered (blank: a TSD route's perfect time)
    current_version_id INTEGER,
    copied_from_id INTEGER REFERENCES routes(id) ON DELETE SET NULL,
    source_ref TEXT,                          -- where an imported route came from, e.g. old-db:12
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS route_versions (
    id INTEGER PRIMARY KEY,
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    text TEXT NOT NULL,                       -- as "Save as text file" writes it
    extra_info TEXT NOT NULL DEFAULT '',      -- additional information (answers etc.), its own sheet
    distance_mi REAL,
    perfect_time_s INTEGER,
    n_instructions INTEGER NOT NULL DEFAULT 0,
    n_checkpoints INTEGER NOT NULL DEFAULT 0,
    n_transit INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (route_id, number)
);
CREATE TABLE IF NOT EXISTS route_editors (
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    granted_by INTEGER REFERENCES users(id),
    granted_at TEXT NOT NULL,
    PRIMARY KEY (route_id, user_id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    route_version_id INTEGER NOT NULL REFERENCES route_versions(id),
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    event_date TEXT,
    start_time TEXT NOT NULL DEFAULT '09:00:00',
    car_count INTEGER NOT NULL DEFAULT 1,
    time_resolution TEXT NOT NULL DEFAULT 'second',
    master_car INTEGER NOT NULL DEFAULT 1,     -- the car the rally master sheet's times are for
    logo_source TEXT NOT NULL DEFAULT 'club', -- club | own | none
    logo TEXT NOT NULL DEFAULT '',            -- the event's own logo (data URL)
    status TEXT NOT NULL DEFAULT 'draft',     -- draft | open | active | closed | cancelled (stages.py)
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_organizers (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'organizer',   -- organizer | helper
    PRIMARY KEY (event_id, user_id)
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    club_id INTEGER REFERENCES clubs(id) ON DELETE CASCADE,   -- NULL: belongs to one event only
    kind TEXT NOT NULL,                       -- general_instructions | cover
    name TEXT NOT NULL,
    file BLOB NOT NULL,                       -- PDF
    pages INTEGER,
    is_default INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0,      -- replaced or removed; events that used it keep it
    uploaded_by INTEGER REFERENCES users(id),
    uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_documents (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                       -- cover | general_instructions | participant | master | measure
    document_id INTEGER REFERENCES documents(id),
    cover_text TEXT NOT NULL DEFAULT '',
    supplemental_text TEXT NOT NULL DEFAULT '',
    include INTEGER NOT NULL DEFAULT 1,
    copies INTEGER NOT NULL DEFAULT 1,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (event_id, kind)
);
CREATE TABLE IF NOT EXISTS access_requests (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target TEXT NOT NULL,                     -- route (edit access)
    target_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | allowed | declined
    created_at TEXT NOT NULL,
    decided_by INTEGER REFERENCES users(id),
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_versions_route ON route_versions(route_id);
CREATE INDEX IF NOT EXISTS ix_routes_owner ON routes(owner_user_id);
CREATE INDEX IF NOT EXISTS ix_events_club ON events(club_id);

-- Share links: a secret link that opens one route or event, read-only, for someone without an
-- account (or without access). One link per email sent, or per "make a link to copy".
CREATE TABLE IF NOT EXISTS share_links (
    id INTEGER PRIMARY KEY,
    token TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,                       -- route | event
    target_id INTEGER NOT NULL,
    scope TEXT NOT NULL DEFAULT 'all',        -- events: info | entrant | all (see events.SHARE_SCOPES)
    email TEXT,                               -- who it was emailed to; NULL for a copied link
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    last_opened_at TEXT,
    open_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_share_target ON share_links(kind, target_id);
-- Row ids can be reused, so a deleted route's or event's links must go with it.
CREATE TRIGGER IF NOT EXISTS share_links_route_gone AFTER DELETE ON routes
BEGIN DELETE FROM share_links WHERE kind = 'route' AND target_id = OLD.id; END;
CREATE TRIGGER IF NOT EXISTS share_links_event_gone AFTER DELETE ON events
BEGIN DELETE FROM share_links WHERE kind = 'event' AND target_id = OLD.id; END;

-- Live events (photo rally, poker run...): the teams that run them from their phones. No accounts:
-- a phone joins a team with the team's code (from its printed card), or the team signs itself up
-- with the event's code when the organizer allows it.
-- A club's classes for TSD rallies timed by CarRallys (equipment, or novice and expert): each team in
-- such an event has one, and each class has its own results.
CREATE TABLE IF NOT EXISTS club_classes (
    id INTEGER PRIMARY KEY,
    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    UNIQUE (club_id, name)
);

CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    car_no INTEGER,                           -- optional; unique in the event when given
    name TEXT NOT NULL,
    driver TEXT NOT NULL DEFAULT '',
    navigator TEXT NOT NULL DEFAULT '',
    join_code TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL DEFAULT 'organizer', -- organizer | self (self sign-up)
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (event_id, car_no)
);
CREATE INDEX IF NOT EXISTS ix_teams_event ON teams(event_id);

-- Live TSD (tsd_live.py): when each car passed each checkpoint, or arrived at an out point, in clock
-- seconds of the event's day (the phone's clock, corrected by the server's). The first time counts: a
-- checkpoint passed again is ignored. source: gps (the phone) | hand (an organizer, with a reason).
CREATE TABLE IF NOT EXISTS tsd_times (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    line INTEGER NOT NULL,                    -- the checkpoint's or out point's line in the route
    kind TEXT NOT NULL,                       -- cp | arrive (at an out point)
    at REAL,                                  -- clock seconds; NULL: missed (set by hand)
    source TEXT NOT NULL DEFAULT 'gps',
    reason TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '',        -- the GPS readings either side, as JSON
    recorded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    UNIQUE (team_id, line)
);
CREATE INDEX IF NOT EXISTS ix_tsd_times_event ON tsd_times(event_id);

-- A car's NEXTMIN out time at an out point. Given by the server (source 'server'), no two cars share one;
-- worked out by a phone without signal (source 'phone'), it's kept even if it does.
CREATE TABLE IF NOT EXISTS tsd_outs (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    line INTEGER NOT NULL,
    arrived REAL NOT NULL,
    out INTEGER NOT NULL,                     -- clock seconds, a whole minute
    source TEXT NOT NULL DEFAULT 'server',
    created_at TEXT NOT NULL,
    UNIQUE (team_id, line)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tsd_outs_given ON tsd_outs(event_id, line, out) WHERE source = 'server';

-- A change to a TSD route's checkpoint or out point (the Checkpoints page), kept until Save version makes one
-- new version from them all. base_version_id: the version it was made on; lines may move in another one.
CREATE TABLE IF NOT EXISTS tsd_cp_drafts (
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    line INTEGER NOT NULL,
    base_version_id INTEGER NOT NULL,
    values_json TEXT NOT NULL,
    updated_by INTEGER,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (route_id, line)
);

-- A team reaching a stop. 'mark': the team stopped and pressed Mark, and the phone sent the median
-- of a few seconds of GPS readings (as photo-rally does). Every mark is kept; each event type decides
-- which one counts. client_uuid makes a resend from the phone's offline queue harmless.
CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,                   -- the stop's key in the route's [STOPS] section
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    accuracy_m REAL,
    n_samples INTEGER,
    source TEXT NOT NULL DEFAULT 'mark',      -- mark | staff | auto (checkins_auto.py) | qr | finish (a missed stop filled in)
    client_ts TEXT,                           -- when the phone made it (it may send it later)
    server_ts TEXT NOT NULL,
    client_uuid TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS ix_checkins_team ON checkins(team_id, stop_key);
CREATE INDEX IF NOT EXISTS ix_checkins_event ON checkins(event_id);

-- Automatic check-ins (checkins_auto.py): a running team's phone sends where it is every 20 m or 5 s.
-- The server checks the line between each pair of fixes against the event's automatic stops.
-- Organizers only; deleted a set number of days after the event closes.
CREATE TABLE IF NOT EXISTS track_fixes (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    at_ms INTEGER NOT NULL,                   -- when the phone took it (ms since 1970, UTC)
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    accuracy_m REAL,
    speed REAL,                               -- m/s, as the phone reports it
    heading REAL,
    flagged INTEGER NOT NULL DEFAULT 0,       -- 1: an impossible jump, ignored; 2: just arrived, not placed yet
    server_ts TEXT NOT NULL,
    UNIQUE (team_id, at_ms)
);
CREATE INDEX IF NOT EXISTS ix_track_fixes_event ON track_fixes(event_id);

-- Poker runs (poker_deal.py). The shoe: every card an event can deal, shuffled when its first card
-- is dealt. deck_key: 'main' (the shared shoe), 'test' (pre-run teams'), 'team:<id>' or
-- 'test-team:<id>' (a fresh deck per team). A card is dealt by setting dealt_to.
CREATE TABLE IF NOT EXISTS poker_shoe (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    deck_key TEXT NOT NULL,
    seq INTEGER NOT NULL,
    card TEXT NOT NULL,                       -- QH, 10S
    dealt_to INTEGER REFERENCES teams(id) ON DELETE SET NULL,
    dealt_at TEXT,
    UNIQUE (event_id, deck_key, seq)
);
CREATE INDEX IF NOT EXISTS ix_poker_shoe_next ON poker_shoe(event_id, deck_key, dealt_at, seq);

-- What a check-in won: a poker run's card. One per team per stop.
CREATE TABLE IF NOT EXISTS awards (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,
    checkin_id INTEGER NOT NULL REFERENCES checkins(id) ON DELETE CASCADE,
    value_json TEXT NOT NULL,                 -- {"card": "QH"}
    points REAL,
    created_at TEXT NOT NULL,
    UNIQUE (team_id, stop_key)
);
CREATE INDEX IF NOT EXISTS ix_awards_event ON awards(event_id);

-- A clue trail team's trail (trail_play.py): its order of places (start first, finish last), fixed
-- when it starts, and how it ended: 'finish' (found the finish) or 'lost' (asked the way there).
CREATE TABLE IF NOT EXISTS trail_teams (
    team_id INTEGER PRIMARY KEY REFERENCES teams(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    order_json TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    end_reason TEXT
);

-- Help a clue trail team used on a place (trail_play.py): its hint, or the place shown on a map.
-- Each costs some of the place's points when it's found, never all of them.
CREATE TABLE IF NOT EXISTS route_tracks (
    route_id INTEGER PRIMARY KEY REFERENCES routes(id) ON DELETE CASCADE,
    version_id INTEGER,                       -- the version the measuring drive saved
    points_json TEXT NOT NULL,                -- [[lat, lon], ...], about one point every 30 m
    length_m REAL,
    recorded_by INTEGER,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trail_help (
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,
    kind TEXT NOT NULL,                       -- hint | map
    at TEXT NOT NULL,
    PRIMARY KEY (team_id, stop_key, kind)
);

-- A course marker rally's markers removed by an organizer (a car parked by a trap at lunch, say): the
-- award is deleted and this keeps what it was and why (markers_play.py). The automatic check-in
-- stays, so the marker isn't found again.
CREATE TABLE IF NOT EXISTS award_removals (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,
    points REAL,
    reason TEXT NOT NULL,
    by_user INTEGER REFERENCES users(id) ON DELETE SET NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_award_removals_team ON award_removals(team_id, stop_key);

-- Exact ties in a poker run (poker_results.py): each draw-off card (round 1, 2, ...), or the order an
-- organizer set by hand (card NULL, pos 1, 2, ...).
CREATE TABLE IF NOT EXISTS tiebreaks (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    round INTEGER NOT NULL DEFAULT 0,
    card TEXT,
    pos INTEGER,
    by_user INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_tiebreaks_event ON tiebreaks(event_id);

-- A team's answers to a Q&A rally's questions (qa.py). Every answer is kept; the latest by when
-- it was given (answered_at) counts. Idempotent on client_uuid, as marks are.
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    question_key TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    photo TEXT,                                   -- a proof photo (qa.save_proof), in instance/proof
    answered_at TEXT NOT NULL,                    -- on the phone, in UTC; the server's time if not given
    server_ts TEXT NOT NULL,
    client_uuid TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS ix_answers_team ON answers(team_id, question_key);
CREATE INDEX IF NOT EXISTS ix_answers_event ON answers(event_id);

-- A Q&A rally's grading (qa.py): an organizer's verdict on one answer to one question, shared by
-- every team that gave it (answer_key is the answer as matched: case, spacing and punctuation
-- dropped). It wins over the automatic verdict.
CREATE TABLE IF NOT EXISTS qa_rulings (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    question_key TEXT NOT NULL,
    answer_key TEXT NOT NULL,
    verdict TEXT NOT NULL,                        -- right | wrong
    ruled_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    ruled_at TEXT NOT NULL,
    PRIMARY KEY (event_id, question_key, answer_key)
);

-- Each move between event stages (stages.py): draft, open, active, closed, cancelled.
CREATE TABLE IF NOT EXISTS event_stage_log (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    at TEXT NOT NULL
);

-- A duplicate team merged into another on the live board (board.py). Phones that had joined the old
-- team follow this to the one it was merged into.
CREATE TABLE IF NOT EXISTS team_merges (
    old_team_id INTEGER PRIMARY KEY,
    new_team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    merged_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    merged_at TEXT NOT NULL
);

-- Where each stop of a route version is, as captured by the organizer (positions.py). Kept out of the
-- route text: a capture carries accuracy, scatter and a photo, and is organizer-only. Rows are copied
-- forward whenever a new version is made from an old one.
CREATE TABLE IF NOT EXISTS stop_positions (
    route_version_id INTEGER NOT NULL REFERENCES route_versions(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,                   -- upper case
    lat REAL, lon REAL,                       -- the captured position (never overwritten by an adjustment)
    accuracy_m REAL, samples INTEGER, spread_m REAL,
    adj_lat REAL, adj_lon REAL,               -- an adjusted pin: used for scoring when set
    photo TEXT,                               -- file name in instance/photos (content hash)
    note TEXT NOT NULL DEFAULT '',            -- organizer-only: where exactly to stop
    PRIMARY KEY (route_version_id, stop_key)
);
-- Captures and edits not saved as a version yet: one row per stop, replacing its saved row when the
-- organizer taps Save version (so a capture session in the field makes one new version).
CREATE TABLE IF NOT EXISTS stop_drafts (
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,
    lat REAL, lon REAL, accuracy_m REAL, samples INTEGER, spread_m REAL,
    adj_lat REAL, adj_lon REAL, photo TEXT, note TEXT NOT NULL DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (route_id, stop_key)
);
-- A route version's stops (stopstore.py), in the order teams see them. Since Dec 2026 the stops live
-- here, not in the route text; [STOPS] text is how they're imported and exported. A stop's definition
-- (kind, place as typed, its options as JSON, title, details) sits beside where it is (the captured
-- position, an adjusted pin, its photo), which used to be stop_positions (kept, unused, for one release).
-- Rows are copied forward whenever a new version is made from an old one.
CREATE TABLE IF NOT EXISTS route_stops (
    route_version_id INTEGER NOT NULL REFERENCES route_versions(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,                   -- upper case; never changes
    kind TEXT NOT NULL,                       -- photo | question | card | marker
    seq INTEGER NOT NULL,                     -- the order teams see
    place TEXT NOT NULL DEFAULT '',           -- where, as on a [STOPS] line: '', 38.7,-120.8, 18.40, @LABEL +0.4, qr
    options_json TEXT NOT NULL DEFAULT '{}',  -- stops.options_of(): points, answers, choices, radius...
    title TEXT NOT NULL DEFAULT '',           -- the question, or a photo spot's name
    details TEXT NOT NULL DEFAULT '',         -- a photo spot's description
    lat REAL, lon REAL,                       -- the captured position (never overwritten by an adjustment)
    accuracy_m REAL, samples INTEGER, spread_m REAL,
    adj_lat REAL, adj_lon REAL,               -- an adjusted pin: used for scoring when set
    photo TEXT,                               -- the photo teams see (instance/photos, content hash)
    ref_photo TEXT,                           -- organizers' reference photo (a question's sign, say)
    story_photo TEXT,                         -- a clue trail place's photo shown once it's found
    note TEXT NOT NULL DEFAULT '',            -- organizer-only: where exactly to stop
    PRIMARY KEY (route_version_id, stop_key)
);
-- A pin corrected on the event's results page: scoring uses it in place of the route's, at once.
CREATE TABLE IF NOT EXISTS event_stop_overrides (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    stop_key TEXT NOT NULL,
    lat REAL NOT NULL, lon REAL NOT NULL,
    set_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    set_at TEXT NOT NULL,
    PRIMARY KEY (event_id, stop_key)
);

-- Failed sign-ins, to slow down password guessing (throttle.py). Kept in the database so every
-- worker process sees the same count.
CREATE TABLE IF NOT EXISTS login_failures (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL,
    ip TEXT NOT NULL,
    ts INTEGER NOT NULL                       -- unix seconds
);
CREATE INDEX IF NOT EXISTS ix_login_failures_ip ON login_failures(ip, ts);
CREATE INDEX IF NOT EXISTS ix_login_failures_email ON login_failures(email, ts);
"""


def now():
    """UTC timestamp as stored in the database."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_ts(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def seconds_between(a, b):
    """b - a in seconds, for two stored timestamps."""
    return (parse_ts(b) - parse_ts(a)).total_seconds()


def path():
    return current_app.config["DATABASE"]


def get():
    """The request's connection (rows behave like dicts)."""
    if "db" not in g:
        os.makedirs(os.path.dirname(path()) or ".", exist_ok=True)
        con = sqlite3.connect(path(), timeout=15)        # wait up to 15 s for another request's write
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        # Route text as entrants see it (no [STOPS] section), so searching can't reveal hidden stops
        import stops
        con.create_function("entrant_text", 1, stops.strip, deterministic=True)
        g.db = con
    return g.db


def close(_exc=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()


# Columns added after the first release: (table, column, definition). A database made by an
# earlier version gets them added when the app starts.
ADDED_COLUMNS = [
    ("users", "photo", "TEXT"),                                    # profile picture (avatar.py)
    ("users", "disabled_at", "TEXT"),
    ("users", "last_login_at", "TEXT"),
    ("events", "master_car", "INTEGER NOT NULL DEFAULT 1"),
    ("routes", "source_ref", "TEXT"),
    ("route_versions", "extra_info", "TEXT NOT NULL DEFAULT ''"),
    ("routes", "distance", "REAL"),
    ("routes", "photo", "TEXT"),           # routephoto.py: the file name, or NULL for the stand-in picture
    ("routes", "driving_time_s", "INTEGER"),
    ("users", "prefs", "TEXT NOT NULL DEFAULT '{}'"),
    # live events (live.py)
    ("events", "live_status", "TEXT NOT NULL DEFAULT 'viewing'"),  # an active event's phase: viewing | running | scoring
    ("events", "live_from", "TEXT"),                               # HH:MM on the event date: positions are
    ("events", "live_until", "TEXT"),                              # recorded only between these times
    ("events", "join_code", "TEXT"),                               # the event's code, for self sign-up
    ("events", "self_signup", "TEXT NOT NULL DEFAULT 'off'"),      # off | until_live | open
    ("events", "settings_json", "TEXT NOT NULL DEFAULT '{}'"),     # units, and each event type's options
    ("events", "paper", "INTEGER NOT NULL DEFAULT 0"),
    ("routes", "mileages_from_map", "TEXT"),                       # the date mileages came from the map (mapmiles)             # 1: run on paper, no teams' phones (plans.py)
    ("events", "allow_rerun", "INTEGER NOT NULL DEFAULT 0"),       # others may Run this event again once it closes
    ("events", "based_on_event_id", "INTEGER"),                    # Run this event again: the event it came from
    # the live board (board.py)
    ("teams", "joined_at", "TEXT"),                                # when a phone first joined the team
    ("teams", "last_seen_at", "TEXT"),                             # a phone's last visit or mark
    ("checkins", "recorded_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),   # staff check-ins
    ("checkins", "note", "TEXT NOT NULL DEFAULT ''"),
    # event stages (stages.py)
    ("teams", "prerun", "INTEGER NOT NULL DEFAULT 0"),             # may run the event before it's active
    # live TSD rallies (tsd_live.py): a team's class, one of its club's
    ("teams", "class_id", "INTEGER REFERENCES club_classes(id) ON DELETE SET NULL"),
    ("teams", "tsd_shift", "REAL"),     # a pre-run TSD team's test run: seconds its out and due times move by
    # stops in a table (stopstore.py): drafts become whole stops; the old text is kept for one release
    ("stop_drafts", "kind", "TEXT"),
    ("stop_drafts", "seq", "INTEGER"),
    ("stop_drafts", "place", "TEXT NOT NULL DEFAULT ''"),
    ("stop_drafts", "options_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("stop_drafts", "title", "TEXT NOT NULL DEFAULT ''"),
    ("stop_drafts", "details", "TEXT NOT NULL DEFAULT ''"),
    ("stop_drafts", "ref_photo", "TEXT"),
    ("stop_drafts", "deleted", "INTEGER NOT NULL DEFAULT 0"),
    ("route_versions", "text_before_stops", "TEXT"),
    # a stop's identity across versions, so a key can be reused for a different stop (stopstore.py)
    ("route_stops", "uid", "TEXT"),
    ("stop_drafts", "uid", "TEXT"),
    # clue trail places (trail.py): a second photo, shown once the place is found
    ("route_stops", "story_photo", "TEXT"),
    ("stop_drafts", "story_photo", "TEXT"),
]

# Indexes on added columns (made after the columns exist)
ADDED_INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_events_join_code ON events(join_code)",
]


def init(app):
    """Create the tables (if needed), add any newer columns, and close the connection after each
    request."""
    app.teardown_appcontext(close)
    with app.app_context():
        con = get()
        # WAL: reads (pages, the board) carry on while a phone's post writes; it stays set in the file.
        # Some shared hosts' file systems can't do it; then SQLite keeps its usual journal.
        try:
            con.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        con.executescript(SCHEMA)
        for table, col, definition in ADDED_COLUMNS:
            have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
            if col not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
        for sql in ADDED_INDEXES:
            con.execute(sql)
        import activity
        import plans
        import regions
        import stages
        import stopstore
        activity.migrate(con)
        regions.migrate(con)
        plans.migrate(con)
        import seats
        seats.migrate(con)
        import eventroute
        eventroute.migrate(con)
        stages.migrate(con)
        stopstore.migrate(con)
        import course
        course.migrate(con)             # after anything that rewrites version text
        import audience
        audience.migrate(con)
        import registration
        registration.migrate(con)
        import regextras
        regextras.migrate(con)
        import waivers
        waivers.migrate(con)
        import regmail
        regmail.migrate(con)
        import checkin
        checkin.migrate(con)
        import payments
        payments.migrate(con)
        import agreements
        agreements.migrate(con)
        import subscriptions
        subscriptions.migrate(con)
        con.commit()
        close()


def one(sql, *args):
    return get().execute(sql, args).fetchone()


def all(sql, *args):     # noqa: A001 - mirrors one()
    return get().execute(sql, args).fetchall()


def run(sql, *args):
    """Run a statement and commit. Returns the new row id for an INSERT."""
    cur = get().execute(sql, args)
    get().commit()
    return cur.lastrowid


def insert(table, **values):
    cols = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    new = run(f"INSERT INTO {table} ({cols}) VALUES ({marks})", *values.values())
    if table == "route_versions":                 # keep its course and layer (course.py) in step
        import course
        course.store(get(), new)
    return new


def update(table, where, where_args, **values):
    sets = ", ".join(f"{k} = ?" for k in values)
    run(f"UPDATE {table} SET {sets} WHERE {where}", *values.values(), *where_args)
    if table == "route_versions" and "text" in values and where.strip() == "id = ?":
        import course
        course.store(get(), where_args[0])
