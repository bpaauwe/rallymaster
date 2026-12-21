"""Event stages: what an event is doing, who may see what, and how it moves on.
See docs/design/live-events.md, "Event stages and access".

  draft      set up: only the event's organizers (and the club's admins) see it
  open       teams are added and phones can join; they see only the name and date, unless the
             team may pre-run. Helpers see the name, date and teams.
  active     the event runs. Details, route and print list are locked. A live event has a phase:
             viewing (join and look), running (marking on) or scoring (marking off).
  closed     over: results for everyone involved, nothing changes
  cancelled  off; can be chosen from draft, open or active

Moving back is one step at a time, and only when nothing would be lost (see back_problem).
Every move is logged in event_stage_log.
"""
import db

STAGES = ("draft", "open", "active", "closed")
LABELS = {"draft": "Draft", "open": "Open", "active": "Active", "closed": "Closed", "cancelled": "Cancelled"}
BLURBS = {"draft": "Set up. Only organizers see it.",
          "open": "Teams added. Phones see the name and date.",
          "active": "The event runs. Setup is locked.",
          "closed": "Results. Read-only."}
BLURBS_PRINTED = {"draft": "Set up. Only organizers see it.",          # TSD rallies and group drives
                  "open": "Helpers see it; share or print the sheets.",
                  "active": "Event day. Setup is locked.",
                  "closed": "Over. Read-only."}
BADGES = {"draft": "warn", "open": "tsd", "active": "ok", "closed": "plain", "cancelled": "plain"}

PHASES = {"viewing": "Viewing", "running": "Running", "scoring": "Scoring"}
PHASE_HELP = {"viewing": "Teams can join and look at the course and stops. Nothing is recorded yet.",
              "running": "Teams are marking. Switch to Scoring when the last car is in.",
              "scoring": "Marking is off while you check the results. Close the event to publish them."}
PHASE_HELP_QA = {"viewing": "Teams can join and look at the course and questions. Nothing is recorded yet.",
                 "running": "Teams are answering. Grade as answers come in, or later; switch to Scoring when the last car is in.",
                 "scoring": "Answers are locked while you grade and check the results. Close the event to publish them."}


def phase_help(kind):
    """What each live phase means, in the words of the event's type."""
    return PHASE_HELP_QA if kind == "hunt" else PHASE_HELP

FORWARD = {"draft": "open", "open": "active", "active": "closed"}
BACK = {"open": "draft", "active": "open", "closed": "active"}


def status(e):
    s = e["status"]
    return s if s in LABELS else "draft"


def phase(e):
    """The live phase of an active event (viewing when there isn't one yet)."""
    return e["live_status"] if e["live_status"] in PHASES else "viewing"


def label(e):
    return LABELS[status(e)]


# ---------------------------------------------------------------- what is allowed

def setup_locked(e):
    """Event details, route and print list can't change."""
    return status(e) in ("active", "closed", "cancelled")


def teams_open(e):
    """Teams can be added, changed and removed."""
    return status(e) in ("open", "active")


def scoring_editable(e):
    """Scoring rules and pin corrections: during setup and while the event runs."""
    return status(e) in ("draft", "open", "active")


def can_join(e):
    return status(e) in ("open", "active")


def team_sees_route(e, team):
    """The route, its stops and photos: while active, or early for a pre-run team."""
    s = status(e)
    return s == "active" or (s == "open" and bool(team["prerun"]))


def can_mark(e, team):
    s = status(e)
    return (s == "active" and phase(e) == "running") or (s == "open" and bool(team["prerun"]))


def results_public(e):
    """Teams see the results once the event is closed."""
    return status(e) == "closed"


def helper_sees_content(e):
    """Helpers get the route, photos, board and print list once the event is active."""
    return status(e) in ("active", "closed")


def holds_route_back(e):
    """While open or active, the event keeps its route from anyone but the route's editors and its
    own organizers."""
    return status(e) in ("open", "active")


# ---------------------------------------------------------------- moving between stages

def joined_teams(eid):
    return db.one("SELECT COUNT(*) AS n FROM teams WHERE event_id = ? AND joined_at IS NOT NULL", eid)["n"]


def real_marks(eid):
    """Check-ins by teams that aren't pre-running (their marks count)."""
    return db.one("SELECT COUNT(*) AS n FROM checkins c JOIN teams t ON t.id = c.team_id "
                  "WHERE c.event_id = ? AND t.prerun = 0", eid)["n"]


def test_summary(eid):
    """(pre-run teams, their marks and answers)."""
    teams = db.one("SELECT COUNT(*) AS n FROM teams WHERE event_id = ? AND prerun = 1", eid)["n"]
    marks = db.one("SELECT COUNT(*) AS n FROM checkins c JOIN teams t ON t.id = c.team_id "
                   "WHERE c.event_id = ? AND t.prerun = 1", eid)["n"]
    answers = db.one("SELECT COUNT(*) AS n FROM answers a JOIN teams t ON t.id = a.team_id "
                     "WHERE a.event_id = ? AND t.prerun = 1", eid)["n"]
    return teams, marks + answers


def clear_results(team_ids):
    """Delete these teams' marks and answers (a pre-run team starting another test run).
    Returns how many were deleted."""
    if not team_ids:
        return 0
    marks = ",".join("?" * len(team_ids))
    n = db.one(f"SELECT COUNT(*) AS n FROM checkins WHERE team_id IN ({marks})", *team_ids)["n"]
    n += db.one(f"SELECT COUNT(*) AS n FROM answers WHERE team_id IN ({marks})", *team_ids)["n"]
    db.run(f"DELETE FROM checkins WHERE team_id IN ({marks})", *team_ids)
    db.run(f"DELETE FROM answers WHERE team_id IN ({marks})", *team_ids)
    db.run(f"DELETE FROM track_fixes WHERE team_id IN ({marks})", *team_ids)     # and where they drove
    db.run(f"DELETE FROM award_removals WHERE team_id IN ({marks})", *team_ids)
    n += db.one(f"SELECT COUNT(*) AS n FROM tsd_times WHERE team_id IN ({marks})", *team_ids)["n"]
    db.run(f"DELETE FROM tsd_times WHERE team_id IN ({marks})", *team_ids)        # a TSD car's times
    db.run(f"DELETE FROM tsd_outs WHERE team_id IN ({marks})", *team_ids)         # and its out times
    db.run(f"UPDATE teams SET tsd_shift = NULL WHERE id IN ({marks})", *team_ids)  # and its test run's start
    import poker_deal
    poker_deal.clear(team_ids)                                                    # and their test cards
    import trail_play
    trail_play.clear(team_ids)                                                    # and their trail
    return n


def back_problem(e):
    """Why the event can't go back a stage ('' if it can)."""
    s = status(e)
    if s == "open":
        n = joined_teams(e["id"])
        return f"{n} team{'s have' if n != 1 else ' has'} phones joined." if n else ""
    if s == "active":
        n = real_marks(e["id"])
        return f"teams have marked {n} stop{'s' if n != 1 else ''}." if n else ""
    if s == "closed":
        return ""
    return "there is no earlier stage."


def move(e, to, user_id, live=False):
    """Set the event's stage and log it. The caller has checked the move is allowed."""
    values = {"status": to, "updated_at": db.now()}
    if to == "active" and live and e["live_status"] not in PHASES:
        values["live_status"] = "viewing"
    if to == "active" and status(e) == "closed":
        values["live_status"] = "scoring"            # reopened to fix a result
    db.update("events", "id = ?", [e["id"]], **values)
    db.insert("event_stage_log", event_id=e["id"], from_status=status(e), to_status=to, user_id=user_id,
              at=values["updated_at"])


def clear_tests(eid, delete_teams):
    """Before the event goes active: remove the pre-run teams' marks, and the teams themselves unless
    they are kept (then they become ordinary teams)."""
    if delete_teams:
        db.run("DELETE FROM teams WHERE event_id = ? AND prerun = 1", eid)
    else:
        clear_results([t["id"] for t in db.all("SELECT id FROM teams WHERE event_id = ? AND prerun = 1", eid)])
        db.run("UPDATE teams SET prerun = 0 WHERE event_id = ? AND prerun = 1", eid)


# print list items printed once per car; their copies follow the event's number of cars
PER_CAR = ("participant", "cover", "general_instructions", "photos", "questions")


def set_car_count(eid, old, new):
    """Change the event's number of cars, and with it the copies of the per-car print list items that
    still match the old count (a number set by hand is kept). Returns how many items changed."""
    new = max(int(new), 1)
    db.run("UPDATE events SET car_count = ? WHERE id = ?", new, eid)
    if new == old:
        return 0
    match = "event_id = ? AND copies = ? AND kind IN (" + ",".join("?" * len(PER_CAR)) + ")"
    moved = db.one("SELECT COUNT(*) AS n FROM event_documents WHERE " + match, eid, old, *PER_CAR)["n"]
    db.run("UPDATE event_documents SET copies = ? WHERE " + match, new, eid, old, *PER_CAR)
    return moved


def sync_car_count(eid):
    """A live event's number of cars is its number of teams."""
    e = db.one("SELECT car_count FROM events WHERE id = ?", eid)
    n = db.one("SELECT COUNT(*) AS n FROM teams WHERE event_id = ?", eid)["n"]
    if e is not None:
        set_car_count(eid, e["car_count"], n)


def migrate(con):
    """Old statuses to stages (run at start-up; does nothing once done).
    events.status: scheduled -> open, done -> closed. A live event's old live_status wins:
    open (teams joined and looked) -> active/viewing, running/scoring -> active, final -> closed."""
    con.execute("UPDATE events SET status = 'active' WHERE live_status IN ('running', 'scoring') "
                "AND status IN ('draft', 'scheduled')")
    con.execute("UPDATE events SET status = 'active', live_status = 'viewing' WHERE live_status = 'open' "
                "AND status IN ('draft', 'scheduled')")
    con.execute("UPDATE events SET status = 'closed', live_status = 'scoring' WHERE live_status = 'final'")
    con.execute("UPDATE events SET live_status = 'viewing' WHERE live_status IN ('open', 'closed')")
    con.execute("UPDATE events SET status = 'open' WHERE status = 'scheduled'")
    con.execute("UPDATE events SET status = 'closed' WHERE status = 'done'")
