"""Q&A rallies: questions in the route's [STOPS] section, answered on the teams' phones.
See docs/design/live-events.md, "Scavenger hunt and Q&A (Phase 2)".

A question is a stop of kind 'question' (stops.py): text, number, multiple choice or photo proof,
with its points and accepted answers. Teams see their questions in route order, addressed by the
same tokens as stops (run.stop_token), and answer any of them while they may mark (stages). Every
answer is kept in `answers`; the latest one given counts, so a team can change an answer, and
answers sent late from a phone's offline queue fall into place by when they were given.
"""
import re
import sqlite3
from datetime import datetime, timezone

import db

QUESTION = "question"
MAX_TEXT = 500
KIND_LABELS = {"text": "Text", "number": "Number", "choice": "Multiple choice", "photo": "Photo"}


def questions(stops):
    """The route's questions, in route order."""
    return [s for s in stops if s.kind == QUESTION]


def normalize(text):
    """For matching text answers: case, spacing and punctuation don't count."""
    t = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return " ".join(t.split())


def clean_answer(q, text):
    """A team's answer as it's stored: a choice exactly as written in the route, a number as typed.
    Raises ValueError with a message for the phone."""
    t = (text if isinstance(text, str) else "").strip()[:MAX_TEXT]
    if not t:
        return ""                                    # clears the answer
    if q.qtype == "choice":
        hit = next((c for c in q.choices if c.lower() == t.lower()), None)
        if hit is None:
            raise ValueError("Pick one of the choices.")
        return hit
    if q.qtype == "number":
        try:
            float(t.replace(",", ""))
        except ValueError:
            raise ValueError("The answer to this question is a number.") from None
        return t.replace(",", "")
    if q.qtype == "photo":
        raise ValueError("Photo answers aren't open yet.")
    return t


def answered_at(client_ts, server_ts):
    """When the answer was given: the phone's clock (UTC), if it's sensible, else the server's."""
    try:
        t = datetime.fromisoformat(str(client_ts).replace("Z", "+00:00"))
        t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        stamp = t.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return server_ts
    return min(stamp, server_ts)                    # never in the future


def latest_answers(team_id):
    """{question key: the answer that counts} for a team."""
    out = {}
    for a in db.all("SELECT * FROM answers WHERE team_id = ? ORDER BY answered_at, id", team_id):
        out[a["question_key"]] = a
    return out


def save_answer(e, team, q, text, client_uuid, client_ts):
    """Store one answer. Returns False if this client_uuid was used for something else."""
    stamp = db.now()
    con = db.get()
    try:
        con.execute("INSERT INTO answers (event_id, team_id, question_key, text, answered_at, server_ts, client_uuid) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (e["id"], team["id"], q.key.upper(), text, answered_at(client_ts, stamp), stamp, client_uuid))
        con.commit()
    except sqlite3.IntegrityError:
        con.rollback()
        return db.one("SELECT 1 FROM answers WHERE client_uuid = ? AND team_id = ? AND question_key = ?",
                      client_uuid, team["id"], q.key.upper()) is not None
    return True


# ---------------------------------------------------------------- scoring

RIGHT, WRONG, PENDING, NONE = "right", "wrong", "pending", "none"


def answer_key(q, text):
    """What identical answers share, for grouping and rulings."""
    if not text:
        return ""
    if q.qtype == "number":
        try:
            v = float(text)
            return str(int(v)) if v == int(v) else repr(v)
        except ValueError:
            return normalize(text)
    return normalize(text)


def auto_verdict(q, text):
    """right, wrong or pending (for an organizer to grade); none for no answer."""
    if not text:
        return NONE
    if q.qtype == "choice":
        return RIGHT if q.answers and text.lower() == q.answers[0].lower() else WRONG
    if q.qtype == "number":
        if not q.answers:
            return PENDING
        try:
            v = float(text)
        except ValueError:
            return PENDING
        tol = (q.within or 0) + 1e-9
        return RIGHT if any(abs(v - float(a)) <= tol for a in q.answers) else WRONG
    if q.qtype == "text" and any(normalize(text) == normalize(a) for a in q.answers):
        return RIGHT
    return PENDING                     # text without a match, and photos: graded by hand


def rulings(event_id):
    """{(question key, answer key): ruling row}"""
    return {(r["question_key"], r["answer_key"]): r for r in db.all(
        "SELECT q.*, u.name AS by_name FROM qa_rulings q LEFT JOIN users u ON u.id = q.ruled_by WHERE q.event_id = ?",
        event_id)}


def rule(event_id, question_key, key, verdict, user_id):
    """Set (right or wrong) or clear (auto) an organizer's verdict on one answer."""
    if verdict == "auto":
        db.run("DELETE FROM qa_rulings WHERE event_id = ? AND question_key = ? AND answer_key = ?",
               event_id, question_key, key)
        return
    db.run("INSERT OR REPLACE INTO qa_rulings (event_id, question_key, answer_key, verdict, ruled_by, ruled_at) "
           "VALUES (?, ?, ?, ?, ?, ?)", event_id, question_key, key, verdict, user_id, db.now())


def compute(e, questions_list, teams):
    """Scores and ranks for a Q&A rally. Highest total wins; nothing is deducted; ties share a place.

    Returns {"questions": [...], "cells": {team id: {question key: cell}}, "ranked": [...],
    "pending": answers waiting to be graded, "points": points in play}. A cell has the team's
    answer, its verdict (right, wrong, pending or none), whether an organizer ruled it, and the
    points it scores."""
    rules = rulings(e["id"])
    latest = {}
    for a in db.all("SELECT * FROM answers WHERE event_id = ? ORDER BY answered_at, id", e["id"]):
        latest[(a["team_id"], a["question_key"])] = a
    cells, pending = {}, 0
    qstats = []
    for q in questions_list:
        qk = q.key.upper()
        right = 0
        accepted = list(q.answers)
        for (rq, ak), r in rules.items():
            if rq == qk and r["verdict"] == RIGHT and ak and not any(answer_key(q, a) == ak for a in accepted):
                accepted.append(ak)
        for t in teams:
            a = latest.get((t["id"], qk))
            text = a["text"] if a else ""
            key = answer_key(q, text)
            ruling = rules.get((qk, key)) if key else None
            verdict = ruling["verdict"] if ruling else auto_verdict(q, text)
            pts = q.points if verdict == RIGHT else 0
            cells.setdefault(t["id"], {})[qk] = {"text": text, "key": key, "verdict": verdict, "ruled": ruling is not None,
                                                 "points": pts, "answer_id": a["id"] if a else None}
            right += verdict == RIGHT
            pending += verdict == PENDING
        qstats.append({"q": q, "key": qk, "right": right, "accepted": accepted,
                       "pending": sum(1 for t in teams if cells[t["id"]][qk]["verdict"] == PENDING)})
    rows = []
    for t in teams:
        mine = cells.get(t["id"], {})
        rows.append({"team": t, "team_id": t["id"], "total": sum(c["points"] for c in mine.values()),
                     "right": sum(1 for c in mine.values() if c["verdict"] == RIGHT),
                     "pending": sum(1 for c in mine.values() if c["verdict"] == PENDING)})
    rows.sort(key=lambda r: (-r["total"], r["team"]["car_no"] if r["team"]["car_no"] is not None else 10 ** 9, r["team"]["name"]))
    place, prev = 0, None
    for i, r in enumerate(rows, 1):
        if r["total"] != prev:
            place, prev = i, r["total"]
        r["rank"] = place
    for r in rows:
        r["tied"] = sum(1 for x in rows if x["rank"] == r["rank"]) > 1
    return {"questions": qstats, "cells": cells, "ranked": rows, "pending": pending,
            "points": sum(q.points for q in questions_list)}


def groups(q, teams, cells):
    """One question's answers grouped for grading: identical answers together, the most common first,
    then (no answer). Each group: key, text (as most teams wrote it), teams, verdict, ruled."""
    qk = q.key.upper()
    by = {}
    for t in teams:
        c = cells[t["id"]][qk]
        g = by.setdefault(c["key"], {"key": c["key"], "texts": {}, "teams": [], "verdict": c["verdict"], "ruled": c["ruled"]})
        g["teams"].append(t)
        g["texts"][c["text"]] = g["texts"].get(c["text"], 0) + 1
    out = []
    for g in by.values():
        g["text"] = max(g["texts"].items(), key=lambda kv: kv[1])[0] if g["key"] else ""
        out.append(g)
    order = {PENDING: 0, RIGHT: 1, WRONG: 2, NONE: 3}
    out.sort(key=lambda g: (g["key"] == "", order.get(g["verdict"], 4), -len(g["teams"]), g["text"].lower()))
    return out
