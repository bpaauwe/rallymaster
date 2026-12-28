"""Prices, discount codes, meals and the organizer's own questions: phase 4 of event registration
(docs/design/event-registration.md). Full registration only; an RSVP has none of these.

Organizers write meals, codes and questions as lines, as route text is written:

  meals       [Lunch at the Old Mill]                  questions   Is this your first rally? | choice | Yes / A few / Lots | required
              Tri-tip sandwich | $18                               T-shirt size | choice | S / M / L / XL
              Vegetarian pasta | $16 | 20                          Bringing a dog? | yes/no
              Kids' grilled cheese | $8 | | under 18               Anything else? | text
  codes       WORKER | entry | 6 | Course workers ride free
              NEWBIE10 | $10 | | First rally

Each person picks one choice of each meal (or none). A choice "for under 18" is offered for children only;
"20" is the most of that choice. Saving the lines keeps choices and questions that stay (by name), so
orders and answers keep pointing at them; ones taken away that were ordered or answered are put away.

The price of a car (quote): the entry (early-bird before its date, late after its date) covering the
first N adults, each extra adult, each child, less the club member discount and a code, plus the meals.
It's worked out from when the car registered, so an early bird keeps its price after a change. Until
online payment (phase 5) it's paid at check-in: registrations.amount_cents is what's due.
"""
import json
import re

import db

KINDS = {"text": "text", "choice": "choice", "yes/no": "yesno", "yesno": "yesno", "yes / no": "yesno"}


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS meals (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    retired INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meal_choices (
    id INTEGER PRIMARY KEY,
    meal_id INTEGER NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL DEFAULT 0,
    most INTEGER,
    for_children INTEGER NOT NULL DEFAULT 0,
    position INTEGER NOT NULL DEFAULT 0,
    retired INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meal_orders (
    id INTEGER PRIMARY KEY,
    registration_id INTEGER NOT NULL REFERENCES registrations(id) ON DELETE CASCADE,
    registrant_id INTEGER REFERENCES registrants(id) ON DELETE CASCADE,
    choice_id INTEGER NOT NULL REFERENCES meal_choices(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_meal_orders_reg ON meal_orders(registration_id);
CREATE TABLE IF NOT EXISTS discount_codes (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'amount',      -- amount | entry (the whole entry, extra people too)
    amount_cents INTEGER NOT NULL DEFAULT 0,
    max_uses INTEGER,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS reg_questions (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'text',        -- text | choice | yesno
    options TEXT NOT NULL DEFAULT '',         -- choices, '/' between
    required INTEGER NOT NULL DEFAULT 0,
    position INTEGER NOT NULL DEFAULT 0,
    retired INTEGER NOT NULL DEFAULT 0
);
""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(event_registration)")}
    for col, decl in (("entry_cents", "INTEGER"), ("included_people", "INTEGER NOT NULL DEFAULT 2"),
                      ("extra_cents", "INTEGER NOT NULL DEFAULT 0"), ("child_cents", "INTEGER NOT NULL DEFAULT 0"),
                      ("early_cents", "INTEGER"), ("early_until", "TEXT"), ("late_cents", "INTEGER"),
                      ("late_after", "TEXT"), ("member_off_cents", "INTEGER NOT NULL DEFAULT 0"),
                      ("when_full", "TEXT NOT NULL DEFAULT 'waitlist'"), ("offer_hours", "INTEGER NOT NULL DEFAULT 48")):
        if col not in cols:
            con.execute(f"ALTER TABLE event_registration ADD COLUMN {col} {decl}")
    cols = {r[1] for r in con.execute("PRAGMA table_info(registrations)")}
    for col, decl in (("answers", "TEXT NOT NULL DEFAULT '{}'"), ("code_id", "INTEGER REFERENCES discount_codes(id) ON DELETE SET NULL"),
                      ("amount_cents", "INTEGER NOT NULL DEFAULT 0"), ("member", "INTEGER NOT NULL DEFAULT 0"),
                      ("priced_at", "TEXT"), ("offered_until", "TEXT")):
        if col not in cols:
            con.execute(f"ALTER TABLE registrations ADD COLUMN {col} {decl}")


# ---------------------------------------------------------------- money

def cents(text):
    """'$45', '45.50', '' -> 4500, 4550, None; anything else -> False."""
    t = (text or "").strip().replace("$", "").replace(",", "")
    if not t:
        return None
    if not re.fullmatch(r"\d{1,5}(\.\d{1,2})?", t):
        return False
    return round(float(t) * 100)


def money(c):
    if c is None:
        return ""
    sign = "-" if c < 0 else ""
    c = abs(c)
    return f"{sign}${c // 100:,}" + (f".{c % 100:02d}" if c % 100 else "")


def money_field(c):
    """For a form field: 4500 -> '45', 4550 -> '45.50'."""
    if c is None:
        return ""
    return f"{c // 100}" + (f".{c % 100:02d}" if c % 100 else "")


# ---------------------------------------------------------------- meals

def meals(eid, with_retired=False):
    """[{meal row..., choices: [...]}] in order."""
    out = []
    for m in db.all("SELECT * FROM meals WHERE event_id = ? AND (? OR retired = 0) ORDER BY position, id", eid, with_retired):
        ch = db.all("SELECT * FROM meal_choices WHERE meal_id = ? AND (? OR retired = 0) ORDER BY position, id", m["id"], with_retired)
        out.append({**dict(m), "choices": [dict(c) for c in ch]})
    return out


def meals_text(eid):
    lines = []
    for m in meals(eid):
        lines.append(f"[{m['name']}]")
        for c in m["choices"]:
            parts = [c["name"], money(c["price_cents"]) or "$0"]
            if c["most"] or c["for_children"]:
                parts.append(str(c["most"] or ""))
            if c["for_children"]:
                parts.append("under 18")
            lines.append(" | ".join(parts).replace("|  |", "| |"))
        lines.append("")
    return "\n".join(lines).strip()


def parse_meals(text):
    """([{name, choices: [{name, price_cents, most, for_children}]}], problem)."""
    out, cur = [], None
    for n, raw in enumerate((text or "").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        m = re.fullmatch(r"\[(.+)\]", line)
        if m:
            cur = {"name": m.group(1).strip()[:80], "choices": []}
            out.append(cur)
            continue
        if cur is None:
            cur = {"name": "Meal", "choices": []}
            out.append(cur)
        parts = [p.strip() for p in line.split("|")] + ["", "", ""]
        price = cents(parts[1])
        if not parts[0]:
            return None, f"Meals, line {n}: start with the choice's name."
        if price is False:
            return None, f"Meals, line {n}: the price \"{parts[1]}\" isn't an amount like $16."
        most = parts[2]
        if most and not most.isdigit():
            return None, f"Meals, line {n}: the most of a choice is a whole number."
        cur["choices"].append({"name": parts[0][:80], "price_cents": price or 0, "most": int(most) if most else None,
                               "for_children": 1 if re.search(r"under|child|kid", parts[3].lower()) else 0})
    for m in out:
        if not m["choices"]:
            return None, f"The meal \"{m['name']}\" has no choices."
    return out, None


def save_meals(eid, parsed):
    """Save the meals, keeping meals and choices that stay (by name)."""
    old = meals(eid, with_retired=True)
    seen_m, seen_c = set(), set()
    for i, m in enumerate(parsed):
        om = next((x for x in old if x["name"].lower() == m["name"].lower()), None)
        mid = om["id"] if om else db.insert("meals", event_id=eid, name=m["name"], position=i)
        if om:
            db.update("meals", "id = ?", [mid], name=m["name"], position=i, retired=0)
        seen_m.add(mid)
        for j, c in enumerate(m["choices"]):
            oc = next((x for x in (om["choices"] if om else []) if x["name"].lower() == c["name"].lower()), None)
            if oc:
                db.update("meal_choices", "id = ?", [oc["id"]], position=j, retired=0, **c)
                seen_c.add(oc["id"])
            else:
                seen_c.add(db.insert("meal_choices", meal_id=mid, position=j, **c))
    for om in old:
        for oc in om["choices"]:
            if oc["id"] not in seen_c:
                ordered = db.one("SELECT 1 FROM meal_orders WHERE choice_id = ? LIMIT 1", oc["id"])
                if ordered:
                    db.update("meal_choices", "id = ?", [oc["id"]], retired=1)
                else:
                    db.run("DELETE FROM meal_choices WHERE id = ?", oc["id"])
        if om["id"] not in seen_m:
            db.update("meals", "id = ?", [om["id"]], retired=1)


def ordered_counts(eid, exclude_reg=None):
    """{choice_id: how many ordered} over the cars still in (registered, waitlist, offered)."""
    rows = db.all("SELECT o.choice_id, COUNT(*) AS n FROM meal_orders o JOIN registrations r ON r.id = o.registration_id "
                  "WHERE r.event_id = ? AND r.status IN ('registered', 'waitlist', 'offered') AND r.id IS NOT ? "
                  "GROUP BY o.choice_id", eid, exclude_reg)
    return {r["choice_id"]: r["n"] for r in rows}


def orders_of(reg_id):
    return db.all("SELECT o.*, c.name, c.price_cents, c.meal_id, m.name AS meal_name FROM meal_orders o "
                  "JOIN meal_choices c ON c.id = o.choice_id JOIN meals m ON m.id = c.meal_id "
                  "WHERE o.registration_id = ? ORDER BY m.position, o.registrant_id", reg_id)


def parse_orders(f, eid, people, exclude_reg=None):
    """From the form: [(person index, choice)], or a problem. Fields: meal_<id>_driver, meal_<id>_adult
    (one per adult row), meal_<id>_child (one per child row)."""
    ms = meals(eid)
    if not ms:
        return [], None
    counts = ordered_counts(eid, exclude_reg)
    taken = {}
    out = []
    idx = {"driver": [], "adult": [], "child": []}
    for i, p in enumerate(people):
        idx[p["role"]].append(i)
    for m in ms:
        by_id = {c["id"]: c for c in m["choices"]}
        for role in ("driver", "adult", "child"):
            values = f.getlist(f"meal_{m['id']}_{role}")
            for k, i in enumerate(idx[role]):
                v = values[k] if k < len(values) else ""
                if not v.isdigit() or int(v) not in by_id:
                    continue
                c = by_id[int(v)]
                if c["for_children"] and role != "child":
                    return None, f"{c['name']} is for children only."
                taken[c["id"]] = taken.get(c["id"], 0) + 1
                if c["most"] and counts.get(c["id"], 0) + taken[c["id"]] > c["most"]:
                    left = max(c["most"] - counts.get(c["id"], 0), 0)
                    return None, f"Only {left} {c['name']} left: choose another for {people[i]['name']}."
                out.append((i, c))
    return out, None


def save_orders(reg_id, orders):
    db.run("DELETE FROM meal_orders WHERE registration_id = ?", reg_id)
    ppl = db.all("SELECT id FROM registrants WHERE registration_id = ? ORDER BY position, id", reg_id)
    for i, c in orders:
        db.insert("meal_orders", registration_id=reg_id, registrant_id=ppl[i]["id"] if i < len(ppl) else None,
                  choice_id=c["id"])


def meal_totals(eid):
    """[(meal name, [(choice name, count)])] for the registered cars: for the caterer."""
    counts = {}
    for r in db.all("SELECT o.choice_id, COUNT(*) AS n FROM meal_orders o JOIN registrations r ON r.id = o.registration_id "
                    "WHERE r.event_id = ? AND r.status = 'registered' GROUP BY o.choice_id", eid):
        counts[r["choice_id"]] = r["n"]
    return [(m["name"], [(c["name"], counts.get(c["id"], 0)) for c in m["choices"]]) for m in meals(eid, True)
            if any(counts.get(c["id"]) for c in m["choices"]) or not m["retired"]]


# ---------------------------------------------------------------- questions

def questions(eid):
    return db.all("SELECT * FROM reg_questions WHERE event_id = ? AND retired = 0 ORDER BY position, id", eid)


def questions_text(eid):
    lines = []
    for q in questions(eid):
        kind = {"yesno": "yes/no"}.get(q["kind"], q["kind"])
        parts = [q["label"], kind] + ([q["options"]] if q["kind"] == "choice" else [])
        if q["required"]:
            parts.append("required")
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def parse_questions(text):
    out = []
    for n, raw in enumerate((text or "").splitlines(), 1):
        if not raw.strip():
            continue
        parts = [p.strip() for p in raw.split("|")]
        label = parts[0][:200]
        kind = KINDS.get((parts[1] if len(parts) > 1 else "text").lower() or "text")
        if not label:
            return None, f"Questions, line {n}: start with the question."
        if kind is None:
            return None, f"Questions, line {n}: the kind is text, choice or yes/no."
        rest = parts[2:]
        options = ""
        if kind == "choice":
            options = rest.pop(0) if rest else ""
            opts = [o.strip() for o in options.split("/") if o.strip()]
            if len(opts) < 2:
                return None, f"Questions, line {n}: give the choices with / between them."
            options = " / ".join(opts)
        out.append({"label": label, "kind": kind, "options": options[:1000],
                    "required": 1 if any(r.lower() == "required" for r in rest) else 0})
    return out, None


def save_questions(eid, parsed):
    old = db.all("SELECT * FROM reg_questions WHERE event_id = ?", eid)
    seen = set()
    for i, q in enumerate(parsed):
        oq = next((x for x in old if x["label"].lower() == q["label"].lower() and x["id"] not in seen), None)
        if oq:
            db.update("reg_questions", "id = ?", [oq["id"]], position=i, retired=0, **q)
            seen.add(oq["id"])
        else:
            seen.add(db.insert("reg_questions", event_id=eid, position=i, **q))
    for oq in old:
        if oq["id"] not in seen:
            db.update("reg_questions", "id = ?", [oq["id"]], retired=1)


def parse_answers(f, eid):
    out = {}
    for q in questions(eid):
        v = (f.get(f"q{q['id']}") or "").strip()[:1000]
        if q["kind"] == "choice" and v and v not in [o.strip() for o in q["options"].split("/")]:
            v = ""
        if q["kind"] == "yesno" and v not in ("Yes", "No"):
            v = ""
        if q["required"] and not v:
            return None, f"Answer: {q['label']}"
        if v:
            out[str(q["id"])] = v
    return out, None


def answers_of(reg, eid):
    """[(question, answer)] for the questions asked now and any answered before."""
    a = json.loads(reg["answers"] or "{}")
    rows = db.all("SELECT * FROM reg_questions WHERE event_id = ? ORDER BY position, id", eid)
    return [(q["label"], a[str(q["id"])]) for q in rows if str(q["id"]) in a]


# ---------------------------------------------------------------- codes

def codes(eid):
    return db.all("SELECT * FROM discount_codes WHERE event_id = ? ORDER BY id", eid)


def codes_text(eid):
    lines = []
    for c in codes(eid):
        amount = "entry" if c["kind"] == "entry" else money(c["amount_cents"])
        lines.append(" | ".join([c["code"], amount, str(c["max_uses"] or ""), c["note"]]).rstrip(" |"))
    return "\n".join(lines)


def parse_codes(text):
    out, seen = [], set()
    for n, raw in enumerate((text or "").splitlines(), 1):
        if not raw.strip():
            continue
        parts = [p.strip() for p in raw.split("|")] + ["", "", ""]
        code = re.sub(r"\s+", "", parts[0]).upper()[:30]
        if not re.fullmatch(r"[A-Z0-9_-]{2,30}", code):
            return None, f"Codes, line {n}: a code is letters and digits, like WORKER."
        if code in seen:
            return None, f"Codes, line {n}: {code} is there twice."
        seen.add(code)
        if parts[1].lower() in ("entry", "free", "all"):
            kind, amount = "entry", 0
        else:
            amount = cents(parts[1])
            if not amount:
                return None, f"Codes, line {n}: say what {code} takes off, like $10 or entry."
            kind = "amount"
        uses = parts[2]
        if uses and not uses.isdigit():
            return None, f"Codes, line {n}: the most uses is a whole number."
        out.append({"code": code, "kind": kind, "amount_cents": amount, "max_uses": int(uses) if uses else None,
                    "note": parts[3][:120]})
    return out, None


def save_codes(eid, parsed):
    old = {c["code"]: c for c in codes(eid)}
    for c in parsed:
        if c["code"] in old:
            db.update("discount_codes", "id = ?", [old.pop(c["code"])["id"]], **c)
        else:
            db.insert("discount_codes", event_id=eid, **c)
    for c in old.values():                 # registrations that used it keep their price (code_id is set null)
        db.run("DELETE FROM discount_codes WHERE id = ?", c["id"])


def uses_of(code_id, exclude_reg=None):
    return db.one("SELECT COUNT(*) AS n FROM registrations WHERE code_id = ? AND status IN ('registered', 'waitlist', 'offered') "
                  "AND id IS NOT ?", code_id, exclude_reg)["n"]


def find_code(eid, text, exclude_reg=None):
    """(code row or None, problem or None)."""
    t = re.sub(r"\s+", "", text or "").upper()
    if not t:
        return None, None
    c = db.one("SELECT * FROM discount_codes WHERE event_id = ? AND code = ?", eid, t)
    if c is None:
        return None, f"The code {t} isn't one of this event's."
    if c["max_uses"] and uses_of(c["id"], exclude_reg) >= c["max_uses"]:
        return None, f"The code {t} has been used up."
    return c, None


# ---------------------------------------------------------------- the price

def is_member(e, user, email):
    """A member of the event's club: signed in as one, or registering with a member's email."""
    if user is not None:
        if db.one("SELECT 1 FROM club_members WHERE club_id = ? AND user_id = ? AND status = 'active'", e["club_id"], user["id"]):
            return True
    return bool(email) and bool(db.one(
        "SELECT 1 FROM club_members m JOIN users u ON u.id = m.user_id WHERE m.club_id = ? AND m.status = 'active' "
        "AND LOWER(u.email) = LOWER(?)", e["club_id"], email))


def entry_for(s, when):
    if s["entry_cents"] is None:
        return None, "Entry"
    if s["early_cents"] is not None and s["early_until"] and when < s["early_until"]:
        return s["early_cents"], "Entry, early bird"
    if s["late_cents"] is not None and s["late_after"] and when >= s["late_after"]:
        return s["late_cents"], "Entry, late"
    return s["entry_cents"], "Entry"


def quote(s, people, orders, code=None, member=False, when=""):
    """([(label, cents)], total cents) for a car."""
    lines = []
    entry, label = entry_for(s, when)
    entry_part = 0
    if entry is not None:
        lines.append((label, entry))
        entry_part = entry
        adults = sum(1 for p in people if p["role"] in ("driver", "adult"))
        extra = max(adults - (s["included_people"] or 0), 0)
        if extra and s["extra_cents"]:
            lines.append((f"{extra} extra adult{'s' if extra != 1 else ''}", extra * s["extra_cents"]))
            entry_part += extra * s["extra_cents"]
        kids = sum(1 for p in people if p["role"] == "child")
        if kids and s["child_cents"]:
            lines.append((f"{kids} child{'ren' if kids != 1 else ''}", kids * s["child_cents"]))
            entry_part += kids * s["child_cents"]
        if member and s["member_off_cents"]:
            off = min(s["member_off_cents"], entry_part)
            lines.append(("Club member", -off))
            entry_part -= off
    for _, c in orders:
        lines.append((c["name"], c["price_cents"]))
    if code is not None:
        off = entry_part if code["kind"] == "entry" else min(code["amount_cents"], sum(v for _, v in lines))
        lines.append((f"Code {code['code']}", -off))
    return lines, max(sum(v for _, v in lines), 0)
