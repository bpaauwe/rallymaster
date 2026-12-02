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
