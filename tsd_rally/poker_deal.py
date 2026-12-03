"""Poker runs: the shoe, dealing, and the rules each event chooses.

- The shoe (poker_shoe) is built and shuffled (a cryptographically random shuffle) when its first
  card is dealt. A shared shoe holds enough decks for every team at every card stop, or the number
  the organizer set; a fresh deck per team is one deck each. A deck runs out? Another, freshly
  shuffled, is added. Pre-run teams deal from a test shoe, so testing never uses the event's cards.
- deal() gives a team one card at a stop, at most once (awards is unique on team and stop), inside
  one locked write so two phones can't be dealt the same card. Every way of checking in comes here:
  auto (checkins_auto.py), mark (I'm here, within the radius), staff (a helper), qr (the stop's
  printed code) and finish (a missed stop filled in).
- Finishing: a team dealt at the route's last card stop has finished. If it missed no more card
  stops than the event allows (1 by default), those are dealt then, marked "filled in at the finish".
  More is the organizer's call (the live board, step 5).

Design: docs/design/live-events.md, "Phase 3".
"""
import json
import math
import secrets
import uuid

import db
import live
import poker_hands as hands
import positions
import stages

DECKS = {"shared": "Shared shoe", "fresh": "Fresh deck per team"}
FACES = {"up": "Face up as they're dealt", "down": "Face down until the results are out"}
TIES = {"drawoff": "Draw-off", "share": "Share the place"}
DEFAULTS = {"deck": "shared", "decks": 0, "face": "up", "missed": 1, "ties": "drawoff"}
SOURCES = {"auto": "as the car passed", "mark": "I'm here", "staff": "at a staffed stop", "qr": "the stop's QR code",
           "finish": "filled in at the finish"}


def rules(e):
    """The event's poker rules, with defaults filled in."""
    r = dict(DEFAULTS)
    got = live.settings(e).get("poker")
    if isinstance(got, dict):
        r.update({k: v for k, v in got.items() if k in DEFAULTS})
    if r["deck"] not in DECKS:
        r["deck"] = "shared"
    if r["face"] not in FACES:
        r["face"] = "up"
    if r["ties"] not in TIES:
        r["ties"] = "drawoff"
    for k, hi in (("decks", 20), ("missed", 20)):
        try:
            r[k] = min(max(int(r[k]), 0), hi)
        except (TypeError, ValueError):
            r[k] = DEFAULTS[k]
    return r


def card_stops(e):
    """The event's card stops in route order (Stop objects)."""
    import run
    return [s for s in run.event_stops(e) if s.kind == "card"]


def shoe_started(e):
    return db.one("SELECT 1 FROM poker_shoe WHERE event_id = ? AND deck_key NOT LIKE 'test%' AND deck_key != 'drawoff' LIMIT 1", e["id"]) is not None


def deck_key(e, team):
    test = "test" if team["prerun"] and stages.status(e) == "open" else ""
    if rules(e)["deck"] == "fresh":
        return f"{test + '-' if test else ''}team:{team['id']}"
    return test or "main"


def decks_needed(e):
    """How many decks a new shared shoe holds: the organizer's number, or enough for every team at
    every card stop (at least 1)."""
    r = rules(e)
    if r["decks"]:
        return r["decks"]
    n_teams = db.one("SELECT COUNT(*) n FROM teams WHERE event_id = ?", e["id"])["n"]
    return max(1, math.ceil(n_teams * len(card_stops(e)) / 52))


def _add_decks(con, e, key, n):
    """n freshly shuffled decks at the end of this shoe."""
    cards = [c for _ in range(n) for c in hands.deck()]
    secrets.SystemRandom().shuffle(cards)
    start = con.execute("SELECT COALESCE(MAX(seq), 0) m FROM poker_shoe WHERE event_id = ? AND deck_key = ?",
                        (e["id"], key)).fetchone()["m"]
    con.executemany("INSERT INTO poker_shoe (event_id, deck_key, seq, card) VALUES (?, ?, ?, ?)",
                    [(e["id"], key, start + i + 1, c) for i, c in enumerate(cards)])


def _where(e, key):
    """Where a check-in with no position of its own goes: the stop's pin, else nowhere (0, 0)."""
    pos, over = positions.for_version(e["route_version_id"]), positions.overrides(e["id"])
    s = next((s for s in card_stops(e) if s.key.upper() == key), None)
    ref = positions.reference_point(pos.get(key), over.get(key), s) if s is not None else None
    return ref or (0.0, 0.0)


def deal(e, team, stop_key, source, *, checkin_id=None, lat=None, lon=None, accuracy_m=None, client_uuid=None,
         client_ts=None, user_id=None, note="", finish=True):
    """Deal the team a card at this stop, unless it has one there. Records the check-in too, unless
    checkin_id names one already made (automatic check-ins). Returns the award ({id, card, stop_key,
    source}) or None if the team already had a card there. A deal at the route's last card stop then
    fills in missed stops (fill_in)."""
    key = stop_key.upper()
    con = db.get()
    if con.in_transaction:
        con.commit()
    con.execute("BEGIN IMMEDIATE")              # one deal at a time: the next card is this team's alone
    try:
        if con.execute("SELECT 1 FROM awards WHERE team_id = ? AND stop_key = ?", (team["id"], key)).fetchone():
            con.commit()
            return None
        stamp = db.now()
        if checkin_id is None:
            if lat is None:
                lat, lon = _where(e, key)
            checkin_id = con.execute(
                "INSERT INTO checkins (event_id, team_id, stop_key, lat, lon, accuracy_m, n_samples, source, client_ts, "
                "server_ts, client_uuid, recorded_by, note) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)",
                (e["id"], team["id"], key, lat, lon, accuracy_m, source, client_ts, stamp,
                 client_uuid or f"{source}-{uuid.uuid4()}", user_id, note[:200])).lastrowid
        dk = deck_key(e, team)
        nxt = ("SELECT id, card FROM poker_shoe WHERE event_id = ? AND deck_key = ? AND dealt_at IS NULL "
               "ORDER BY seq LIMIT 1")
        row = con.execute(nxt, (e["id"], dk)).fetchone()
        if row is None:
            empty = con.execute("SELECT 1 FROM poker_shoe WHERE event_id = ? AND deck_key = ? LIMIT 1",
                                (e["id"], dk)).fetchone() is None
            _add_decks(con, e, dk, decks_needed(e) if empty and dk == "main" else 1)
            row = con.execute(nxt, (e["id"], dk)).fetchone()
        con.execute("UPDATE poker_shoe SET dealt_to = ?, dealt_at = ? WHERE id = ?", (team["id"], stamp, row["id"]))
        aid = con.execute("INSERT INTO awards (event_id, team_id, stop_key, checkin_id, value_json, created_at) "
                          "VALUES (?, ?, ?, ?, ?, ?)",
                          (e["id"], team["id"], key, checkin_id, json.dumps({"card": row["card"]}), stamp)).lastrowid
        con.commit()
    except Exception:
        con.rollback()
        raise
    award = {"id": aid, "card": row["card"], "stop_key": key, "source": source}
    if finish and source != "finish":
        fill_in(e, team, key)
    return award


def missed(e, team, upto=None):
    """Card stops before `upto` (a key; all of them if None) the team has no card for, in route order."""
    have = {r["stop_key"] for r in db.all("SELECT stop_key FROM awards WHERE team_id = ?", team["id"])}
    out = []
    for s in card_stops(e):
        if upto is not None and s.key.upper() == upto:
            break
        if s.key.upper() not in have:
            out.append(s)
    return out


def finished(e, team):
    stops_ = card_stops(e)
    return bool(stops_) and db.one("SELECT 1 FROM awards WHERE team_id = ? AND stop_key = ?",
                                   team["id"], stops_[-1].key.upper()) is not None


def fill_in(e, team, key):
    """If key is the route's last card stop, deal the stops the team missed before it, when there
    are no more than the event allows. Returns the awards dealt."""
    stops_ = card_stops(e)
    if not stops_ or stops_[-1].key.upper() != key:
        return []
    gone = missed(e, team, key)
    if not gone or len(gone) > rules(e)["missed"]:
        return []
    return [a for a in (deal(e, team, s.key, "finish", note="filled in at the finish") for s in gone) if a]


def clear(team_ids):
    """Pre-run teams starting over: their test cards go back (stages.clear_results; their awards go
    with their check-ins). A test shoe no one holds a card from is dropped, to be shuffled afresh."""
    if not team_ids:
        return
    marks = ",".join("?" * len(team_ids))
    db.run(f"DELETE FROM poker_shoe WHERE deck_key IN ({marks})", *[f"test-team:{t}" for t in team_ids])
    db.run(f"UPDATE poker_shoe SET dealt_to = NULL, dealt_at = NULL WHERE deck_key = 'test' AND dealt_to IN ({marks})",
           *team_ids)
    for r in db.all("SELECT DISTINCT event_id FROM poker_shoe WHERE deck_key = 'test'"):
        if not db.one("SELECT 1 FROM poker_shoe WHERE event_id = ? AND deck_key = 'test' AND dealt_at IS NOT NULL",
                      r["event_id"]):
            db.run("DELETE FROM poker_shoe WHERE event_id = ? AND deck_key = 'test'", r["event_id"])


# ---------------------------------------------------------------- what the team sees

def team_cards(e, team):
    """The team's cards in the order dealt: [{id, key, title, card, shown (the stop is on the list),
    source, at}]."""
    by_key = {s.key.upper(): s for s in card_stops(e)}
    out = []
    for a in db.all("SELECT a.*, c.source FROM awards a JOIN checkins c ON c.id = a.checkin_id WHERE a.team_id = ? "
                    "ORDER BY a.id", team["id"]):
        s = by_key.get(a["stop_key"])
        out.append({"id": a["id"], "key": a["stop_key"], "title": (s.text if s else "") or a["stop_key"],
                    "card": json.loads(a["value_json"]).get("card"), "shown": bool(s and s.shown),
                    "source": a["source"], "at": a["created_at"]})
    return out


def faces_shown(e):
    """Does the team's phone show its cards' faces?"""
    return rules(e)["face"] == "up" or stages.results_public(e)


def team_view(e, team):
    """What the team's phone shows: its cards (faces only when shown), its hand's name, and the card
    stops on its list (shown ones, and hidden ones once dealt) with the card or how to get it."""
    import run
    cards = team_cards(e, team)
    face = faces_shown(e)
    got = {c["key"]: c for c in cards}
    mark_tokens = {s["key"]: s["token"] for s in run.team_stops(e, team)}
    listed, hidden_left = [], 0
    for s in card_stops(e):
        k = s.key.upper()
        if not s.shown and k not in got:
            hidden_left += 1
            continue
        c = got.get(k)
        listed.append({"key": k, "title": s.text or k, "details": s.details, "how": s.how or "auto", "shown": s.shown,
                       "card": (c["card"] if face else "back") if c else None, "source": c["source"] if c else None,
                       "token": mark_tokens.get(k)})
    values = [c["card"] for c in cards]
    done = finished(e, team)
    return {"cards": [dict(c, card=c["card"] if face else "back") for c in cards], "face": face,
            "hand": hands.describe(values) if face and values else None, "n": len(cards), "stops": listed,
            "hidden_left": hidden_left, "to_go": 0 if done else sum(1 for x in listed if x["card"] is None) + hidden_left,
            "finished": done, "missed": len(missed(e, team)) if done else 0}


def shown_card(e, award):
    """An award's card as the team may see it now."""
    return award["card"] if faces_shown(e) else "back"
