"""Poker run results: every team's best hand, ranked, and exact ties.

- Each team's best five cards (poker_hands) rank it; a team with no cards comes last.
- Exact ties (the same five ranks: suits never break a tie) either share the place, or, with the
  event's draw-off rule (the default), are drawn off: each tap of Draw round N deals one card from a
  freshly shuffled draw-off deck (poker_shoe 'drawoff', apart from the shoe) to every team still
  tied. The highest rank wins, ace high; teams that drew the same rank draw again. An organizer can
  instead set the order by hand (a real deck at the awards, say); that's kept too (tiebreaks).
- Places: 1, 2, 3, 4=, 4=, 6 while a tie stands; a drawn or set order gives each team its own.

Design: docs/design/live-events.md, "Phase 3".
"""
import json
import secrets

import db
import live
import poker_deal as deal
import poker_hands as hands
import stages


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _team_cards(e):
    out = {}
    for a in db.all("SELECT team_id, value_json, stop_key FROM awards WHERE event_id = ? ORDER BY id", e["id"]):
        out.setdefault(a["team_id"], []).append(json.loads(a["value_json"])["card"])
    return out


def _breaks(e):
    """{team id: {"draws": [card, ...] in round order, "pos": manual position or None}}."""
    out = {}
    for r in db.all("SELECT * FROM tiebreaks WHERE event_id = ? ORDER BY round, id", e["id"]):
        b = out.setdefault(r["team_id"], {"draws": [], "pos": None})
        if r["card"]:
            b["draws"].append(r["card"])
        elif r["pos"] is not None:
            b["pos"] = r["pos"]
    return out


def _draw_key(b):
    """A team's draw-off cards as ranks, highest first wins: compares round by round."""
    return tuple(hands.parse(c)[0] for c in (b or {}).get("draws", []))


def standings(e):
    """{"rows": [...], "ties": [...], "rule": "drawoff"|"share"}. Each row: team, cards, five (the
    best five), name, place, place_label, tie (index into ties or None), draws. Each tie: teams (rows),
    place, label, rounds ([[(row, card), ...], ...]), open (still needs drawing), manual."""
    rule = deal.rules(e)["ties"]
    cards = _team_cards(e)
    br = _breaks(e)
    rows = []
    for t in live.teams_of(e["id"]):
        mine = cards.get(t["id"], [])
        score, five = hands.best(mine)
        rows.append({"team": t, "cards": mine, "five": five, "score": score, "name": hands.name(score) if mine else "No cards",
                     "draws": br.get(t["id"], {}).get("draws", []), "missed": len(deal.missed(e, t)) if mine else None})
    rows.sort(key=lambda r: r["score"], reverse=True)
    groups = []
    for r in rows:
        if groups and groups[-1][0]["score"] == r["score"]:
            groups[-1].append(r)
        else:
            groups.append([r])
    out, ties, place = [], [], 1
    for g in groups:
        if len(g) == 1 or g[0]["score"][0] < 0:              # alone, or no cards at all
            for r in g:
                r.update(place=place, place_label=_ordinal(place) if len(g) == 1 else f"{place}=", tie=None)
            out += g
            place += len(g)
            continue
        manual = all(br.get(r["team"]["id"], {}).get("pos") is not None for r in g)
        if rule == "drawoff" or manual:
            if manual:
                g.sort(key=lambda r: br[r["team"]["id"]]["pos"])
                keys = [(-br[r["team"]["id"]]["pos"],) for r in g]
            else:
                g.sort(key=lambda r: _draw_key(br.get(r["team"]["id"])), reverse=True)
                keys = [_draw_key(br.get(r["team"]["id"])) for r in g]
            i = 0
            while i < len(g):                                   # teams whose draws are still equal share
                j = i
                while j + 1 < len(g) and keys[j + 1] == keys[i]:
                    j += 1
                for r in g[i:j + 1]:
                    r.update(place=place + i, place_label=_ordinal(place + i) if i == j else f"{place + i}=")
                i = j + 1
            still = sorted({r["team"]["id"] for r in g if sum(1 for k in keys if k == keys[g.index(r)]) > 1})
        else:
            for r in g:
                r.update(place=place, place_label=f"{place}=")
            still = []
        n_rounds = max((len(r["draws"]) for r in g), default=0)
        tie = {"teams": g, "place": place, "label": f"{_ordinal(place)}" + (f" to {_ordinal(place + len(g) - 1)}" if len(g) > 2 else ""),
               "open": bool(still) and rule == "drawoff" and not manual, "still": still, "manual": manual,
               "rounds": [[(r, r["draws"][k] if k < len(r["draws"]) else None) for r in g] for k in range(n_rounds)],
               "next_round": n_rounds + 1, "shared": rule == "share" and not manual}
        for r in g:
            r["tie"] = len(ties)
        ties.append(tie)
        out += g
        place += len(g)
    return {"rows": out, "ties": ties, "rule": rule, "open_ties": sum(1 for t in ties if t["open"])}


def draw_round(e, team_ids, user_id):
    """Deal one draw-off card to each of these (still tied) teams, from the draw-off deck. Returns
    {team id: card}."""
    con = db.get()
    if con.in_transaction:
        con.commit()
    con.execute("BEGIN IMMEDIATE")
    try:
        got = {}
        stamp = db.now()
        for tid in team_ids:
            nxt = ("SELECT id, card FROM poker_shoe WHERE event_id = ? AND deck_key = 'drawoff' AND dealt_at IS NULL "
                   "ORDER BY seq LIMIT 1")
            row = con.execute(nxt, (e["id"],)).fetchone()
            if row is None:
                cards_ = hands.deck()
                secrets.SystemRandom().shuffle(cards_)
                start = con.execute("SELECT COALESCE(MAX(seq), 0) m FROM poker_shoe WHERE event_id = ? AND "
                                    "deck_key = 'drawoff'", (e["id"],)).fetchone()["m"]
                con.executemany("INSERT INTO poker_shoe (event_id, deck_key, seq, card) VALUES (?, 'drawoff', ?, ?)",
                                [(e["id"], start + i + 1, c) for i, c in enumerate(cards_)])
                row = con.execute(nxt, (e["id"],)).fetchone()
            con.execute("UPDATE poker_shoe SET dealt_to = ?, dealt_at = ? WHERE id = ?", (tid, stamp, row["id"]))
            rnd = con.execute("SELECT COUNT(*) n FROM tiebreaks WHERE event_id = ? AND team_id = ? AND card IS NOT NULL",
                              (e["id"], tid)).fetchone()["n"] + 1
            con.execute("INSERT INTO tiebreaks (event_id, team_id, round, card, by_user, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (e["id"], tid, rnd, row["card"], user_id, stamp))
            got[tid] = row["card"]
        con.commit()
    except Exception:
        con.rollback()
        raise
    return got


def set_order(e, team_ids_in_order, user_id):
    """The organizer's own order for a tie (1st first). Replaces any earlier hand order for these teams."""
    stamp = db.now()
    marks = ",".join("?" * len(team_ids_in_order))
    db.run(f"DELETE FROM tiebreaks WHERE event_id = ? AND card IS NULL AND team_id IN ({marks})", e["id"], *team_ids_in_order)
    for i, tid in enumerate(team_ids_in_order, 1):
        db.run("INSERT INTO tiebreaks (event_id, team_id, round, card, pos, by_user, created_at) VALUES (?, ?, 0, NULL, ?, ?, ?)",
               e["id"], tid, i, user_id, stamp)


def clear_order(e, team_ids):
    marks = ",".join("?" * len(team_ids))
    db.run(f"DELETE FROM tiebreaks WHERE event_id = ? AND card IS NULL AND team_id IN ({marks})", e["id"], *team_ids)


def team_place(e, team):
    """The team's row in the standings (for its phone), or None."""
    return next((r for r in standings(e)["rows"] if r["team"]["id"] == team["id"]), None)


def show_to_teams(e):
    return stages.results_public(e)
