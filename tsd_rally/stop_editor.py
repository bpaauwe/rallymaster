"""The stop editors: phone-first pages that change a route's stops as drafts (stopstore.py).

  /routes/<rid>/questions               a Q&A rally's questions (?q=KEY opens one, ?q=new adds one)
  /routes/<rid>/questions/<key>  POST   save a question (or delete it) as a draft
  /routes/<rid>/stops/order      POST   new order (drag, or Move up / Move down)
  /routes/<rid>/stops/save       POST   Save version (every draft as one new version) or Discard

Each Save keeps a draft of that stop on the server, shared by the route's editors; Save version
makes one new route version from them all, so a day on the road is one version. Keys never
change; a deleted stop's key can be used again for a new stop (it gets a new uid). A question
placed near an instruction without a label adds its key as that line's label on Save version.

What the form makes is checked by writing it as a [STOPS] line and reading it back (stops.py),
so a question saved here and one typed in the route text follow the same rules.
"""
import json
import re

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_from_directory,
                   url_for)

import auth
import db
import perms
import positions
import stops as fmt
import stopstore

bp = Blueprint("stopedit", __name__)

PREFIX = {"question": "Q", "photo": "P", "card": "C", "marker": "M", "place": "P"}
KIND_OF_ROUTE = {"hunt": "question"}
# Each route type's stop editor: its endpoint, and what its stops are called
EDITORS = {"hunt": {"endpoint": "stopedit.questions", "noun": "questions", "title": "Questions"},
           "photo": {"endpoint": "photo.spots", "noun": "photo spots", "title": "Photo spots"},
           "poker": {"endpoint": "poker.card_stops", "noun": "card stops", "title": "Card stops"},
           "markers": {"endpoint": "markers.markers", "noun": "markers", "title": "Markers"},
           "trail": {"endpoint": "trail.places", "noun": "places", "title": "Places"}}


def editor_of(kind):
    """The stop editor for a route type ({endpoint, noun, title}), or None."""
    return EDITORS.get(kind)
MAX_PTS = 1000
MAX_LEN = 300


def editable(rid, route_kind=None):
    route = db.one("SELECT r.*, v.text AS version_text, v.number AS version_number FROM routes r "
                   "JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    if route is None or not perms.can_edit_route(route, g.user):
        abort(404 if route is None or not perms.can_view_route(route, g.user) else 403)
    if route_kind and route["kind"] != route_kind:
        abort(404)
    return route


def read_position(form, values, problems):
    """The position fields shared by the photo spot and card stop forms (_stop_position.html) into
    values: lat/lon (captured or typed), the adjusted pin, and the capture's numbers. A pair pasted
    into one field ("38.7421, -120.7987") is split. Problems are appended."""
    f = form.copy()

    def num(name, lo, hi, label):
        v = (f.get(name) or "").strip()
        if not v:
            return None
        try:
            x = float(v)
        except ValueError:
            problems.append(f"{label} must be a number.")
            return None
        if not lo <= x <= hi:
            problems.append(f"{label} must be between {lo:g} and {hi:g}.")
            return None
        return x
    for a, b in (("lat", "lon"), ("adj_lat", "adj_lon")):
        m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)\s*", f.get(a) or "")
        if m and not (f.get(b) or "").strip():
            f[a], f[b] = m.group(1), m.group(2)
    values["lat"], values["lon"] = num("lat", -90, 90, "Latitude"), num("lon", -180, 180, "Longitude")
    values["adj_lat"], values["adj_lon"] = num("adj_lat", -90, 90, "Pin latitude"), num("adj_lon", -180, 180, "Pin longitude")
    values["accuracy_m"] = num("accuracy_m", 0, 100000, "Accuracy")
    values["spread_m"] = num("spread_m", 0, 100000, "Scatter")
    n_ = num("samples", 0, 100000, "Readings used")
    values["samples"] = None if n_ is None else int(n_)
    values["note"] = (f.get("note") or "").strip()[:200]
    if (values["lat"] is None) != (values["lon"] is None):
        problems.append("Enter both latitude and longitude, or neither.")
    if (values["adj_lat"] is None) != (values["adj_lon"] is None):
        problems.append("Enter both pin latitude and longitude, or neither.")
    return f


def instructions(route):
    """The route's numbered instructions, for the picker: [{n, mileage, text, label}]."""
    out, n = [], 0
    for r in stopstore.route_lines(route["version_text"], route["kind"]):
        if r.is_note:
            continue
        n += 1
        out.append({"n": n, "mileage": "" if r.mileage is None else f"{r.mileage:.2f}", "text": r.instruction,
                    "label": (r.general or "").strip()})
    return out


def labels_of(ins):
    """{LABEL: instruction number} for labels that name exactly one instruction."""
    seen = {}
    for i in ins:
        for word in i["label"].split():
            seen.setdefault(word.upper(), []).append(i["n"])
    return {k: v[0] for k, v in seen.items() if len(v) == 1}


def stop_of(row, n):
    s = fmt.stop_from(row, n)
    s.ref_photo = row.get("ref_photo")
    s.label_line = json.loads(row.get("options_json") or "{}").get("label_line")
    return s


def questions_now(route):
    """[(Stop, state, row)] as the route will be once its drafts are saved, placed on its lines."""
    items = stopstore.working_stops(route)
    found = [stop_of(r, n) for n, (r, _) in enumerate(items, 1)]
    fmt.resolve(found, stopstore.route_lines(route["version_text"], route["kind"]))
    for s in found:
        if s.label_line:
            s.near = s.label_line
    return [(s, state, r) for s, (r, state) in zip(found, items)]


def summary(s):
    """'Near 4 · number ±1 · 3 pts · 1887' for a question card."""
    bits = [f"Near {s.near}" if s.near else ("Needs a place" if s.place == "offset" else "Anywhere")]
    if s.along:
        bits.append("along the way")
    kind = {"text": "text", "number": "number", "choice": "choice", "photo": "photo"}[s.qtype or "text"]
    if s.qtype == "number" and s.within:
        kind += f" ±{s.within:g}"
    bits.append(kind)
    bits.append(f"{s.points} pt{'s' if s.points != 1 else ''}")
    if s.qtype != "photo" and s.answers:
        bits.append(", ".join(s.answers))
    elif s.qtype != "photo":
        bits.append("graded by hand")
    return " · ".join(bits)


def near_choices(ins):
    """The picker's choices: [{value, n, mileage, text, label}] (a line with a label of its own is
    picked by that label; one without by its number, and gets the stop's key as its label)."""
    unique = labels_of(ins)
    out = []
    for i in ins:
        own = next((w.upper() for w in i["label"].split() if unique.get(w.upper()) == i["n"]), None)
        out.append(dict(i, value=f"@{own}" if own else f"n:{i['n']}"))
    return out


def near_of(place, options_json):
    """The picker's value for a stop as saved: @LABEL, n:N (a line that gets the stop's key as its label on
    Save version), or '' (anywhere on the route)."""
    import re
    lab = json.loads(options_json or "{}").get("label_line")
    if lab:
        return f"n:{lab}"
    m = re.match(r"\s*@\s*([A-Za-z][\w-]*)", place or "")
    return "@" + m.group(1).upper() if m else ""


def near_picker(route, sel, form=None):
    """For the Near field (templates/_stop_near.html) of the Photo spots, Card stops and Markers editors."""
    choices = near_choices(instructions(route))
    if form is not None and "near" in form:
        value = form.get("near") or ""
    else:
        pos = (sel or {}).get("row", {}).get("pos") or {}
        value = near_of(pos.get("place"), pos.get("options_json"))
    return {"choices": choices, "value": value, "text": near_text(value, choices), "key": (sel or {}).get("key", "")}


def apply_near(route, key, near, values, problems):
    """Place a stop after an instruction (the Near field): its `where` becomes @LABEL, or @KEY with the line
    getting KEY as its label on Save version. A typed position in `where` moves to the stop's position
    first, so it isn't lost. Anywhere clears a placement on a line, and keeps a typed position."""
    import re
    near = (near or "").strip()
    place = (values.get("place") or "").strip()
    o = json.loads(values.get("options_json") or "{}")
    o.pop("label_line", None)
    old = near_of(place, None)
    coords = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", place)
    if near and coords and values.get("lat") is None:
        values["lat"], values["lon"] = float(coords.group(1)), float(coords.group(2))
    if not near:
        if old:
            values["place"] = ""
    elif near.startswith("@"):
        if near.upper() != old:                 # the same line keeps its offset (+0.40)
            values["place"] = near.upper()
    elif near.startswith("n:"):
        ins = instructions(route)
        try:
            n = int(near[2:])
        except ValueError:
            n = 0
        hit = next((i for i in ins if i["n"] == n), None)
        if hit is None:
            problems.append("Pick the instruction again: that one isn't in the course.")
        else:
            own = next((lab for lab in labels_of([hit]) if labels_of(ins).get(lab) == n), None)
            values["place"] = "@" + (own or key)
            if not own:
                o["label_line"] = n
    values["options_json"] = json.dumps(o)


def near_text(value, choices):
    if not value:
        return "Anywhere on the course"
    for c in choices:
        if c["value"].upper() == value.upper():
            return f"{c['n']} · {c['text']}" + (f" ({c['mileage']} mi)" if c["mileage"] else "")
    if value.startswith("@"):
        return f"{value[1:]}: no instruction has this label now; pick one"
    return "Pick an instruction"


def form_values(sel, form, choices):
    """What the question form shows: a re-shown submission, or the question as it stands."""
    if form is not None:
        v = {"text": form.get("text") or "", "qtype": form.get("qtype") or "text",
             "answers": form.get("answer") or [], "number": form.get("number") or "",
             "within": form.get("within") or "", "choices": form.get("choice") or [],
             "right": int(form["right"]) if (form.get("right") or "").isdigit() else None,
             "points": form.get("points") or "1", "near": form.get("near") or "",
             "along": form.get("along") == "1"}
    else:
        s = sel["stop"]
        v = {"text": "", "qtype": "text", "answers": [], "number": "", "within": "", "choices": [], "right": None,
             "points": "1", "near": "", "along": False}
        if s is not None:
            v.update(text=s.text, qtype=s.qtype or "text", points=str(s.points if s.points is not None else 1),
                     along=s.along)
            if s.qtype == "number":
                v["number"] = s.answers[0] if s.answers else ""
                v["within"] = f"{s.within:g}" if s.within is not None else ""
            elif s.qtype == "choice":
                v["choices"] = list(s.choices)
                low = [c.lower() for c in s.choices]
                v["right"] = low.index(s.answers[0].lower()) if s.answers and s.answers[0].lower() in low else None
            elif s.qtype == "text":
                v["answers"] = list(s.answers)
            if s.label_line:
                v["near"] = f"n:{s.label_line}"
            elif s.where.startswith("@"):
                v["near"] = "@" + s.ref
    v["answers"] = v["answers"] or [""]
    v["choices"] = v["choices"] if len(v["choices"]) >= 2 else (v["choices"] + ["", ""])[:max(2, len(v["choices"]))]
    v["near_text"] = near_text(v["near"], choices)
    row = sel["row"] or {}
    v["ref_photo"] = row.get("ref_photo")
    v["spot"] = row if row.get("lat") is not None else None
    return v


# ---------------------------------------------------------------- the Questions page

@bp.route("/routes/<int:rid>/questions")
@auth.login_required
def questions(rid, form=None, errors=None, status=200):
    route = editable(rid, "hunt")
    items = questions_now(route)
    ins = instructions(route)
    sel_key = (request.args.get("q") or (form or {}).get("_key") or "").upper()
    sel = None
    if sel_key == "NEW":
        sel = {"key": stopstore.next_key(route, "Q"), "new": True, "n": len(items) + 1, "stop": None, "row": None}
    elif sel_key:
        for n, (s, state, row) in enumerate(items, 1):
            if s.key.upper() == sel_key:
                sel = {"key": s.key.upper(), "new": False, "n": n, "stop": s, "row": row, "state": state}
        if sel is None:
            abort(404)
    choices = near_choices(ins)
    v = form_values(sel, form, choices) if sel else None
    return render_template("questions.html", route=route, items=items, summary=summary, sel=sel, v=v,
                           choices=choices,
                           form=form, errors=errors or [], n_drafts=stopstore.n_drafts(rid),
                           points=sum(s.points or 0 for s, _, _ in items), noun="questions", phone_qr=editor_qr(rid),
                           editor_kind="questions",
                           open_url=lambda key: url_for("stopedit.questions", rid=rid, q=key),
                           meta=lambda s, row: summary(s),
                           thumb=lambda row: photo_url(row.get("ref_photo")),
                           add_url=url_for("stopedit.questions", rid=rid, q="new"), add_label="+ Add a question",
                           empty="No questions yet. Add the first one here, or type [STOPS] lines in the route text.",
                           photo_url=photo_url), status


def photo_url(name):
    return url_for("photo.get", name=name) if name else None


def _clean(text, what, errors, required=False):
    t = " ".join((text or "").split())
    if required and not t:
        errors.append(f"Write the {what}.")
    if "|" in t:
        errors.append(f"The {what} can't contain |.")
    if len(t) > MAX_LEN:
        errors.append(f"The {what} is too long (up to {MAX_LEN} characters).")
    return t


def question_from_form(route, key, f, base):
    """(row values for the draft, errors) from the question form."""
    errors = []
    s = fmt.Stop(1, key, "question")
    s.text = _clean(f.get("text"), "question", errors, required=True)
    qtype = f.get("qtype") if f.get("qtype") in ("text", "number", "choice", "photo") else "text"
    s.qtype = qtype
    s.along = f.get("along") == "1"                 # no one place: Drive & Measure won't ask for its position
    try:
        s.points = int(f.get("points") or 1)
        if not 0 <= s.points <= MAX_PTS:
            raise ValueError
    except ValueError:
        errors.append(f"Points must be a whole number from 0 to {MAX_PTS}.")
        s.points = 1
    if qtype == "text":
        s.answers = [a for a in (_clean(x, "answer", errors) for x in f.getlist("answer")) if a]
        if any(";" in a for a in s.answers):
            errors.append("An answer can't contain ; (add each accepted answer on its own line).")
    elif qtype == "number":
        ans = (f.get("number") or "").strip()
        if ans:
            try:
                float(ans)
                s.answers = [ans]
            except ValueError:
                errors.append(f"The right answer must be a number, not \"{ans}\".")
        within = (f.get("within") or "").strip()
        if within:
            try:
                s.within = float(within)
                if s.within < 0:
                    raise ValueError
            except ValueError:
                errors.append("\"Give or take\" must be a number, 0 or more.")
                s.within = None
    elif qtype == "choice":
        raw = f.getlist("choice")
        s.choices = [c for c in (_clean(x, "choice", errors) for x in raw) if c]
        if any(";" in c for c in s.choices):
            errors.append("A choice can't contain ;.")
        if len(s.choices) < 2:
            errors.append("Give at least two choices.")
        elif len({c.lower() for c in s.choices}) != len(s.choices):
            errors.append("The same choice is listed twice.")
        right = f.get("right", type=int)
        picked = raw[right].strip() if right is not None and 0 <= right < len(raw) else ""
        if not picked and len(s.choices) >= 2:
            errors.append("Tick the right choice.")
        s.answers = [" ".join(picked.split())] if picked else []
    # where: anywhere, a label, or an instruction that gets this key as its label on Save version
    near = (f.get("near") or "").strip()
    options = {}
    if near.startswith("@"):
        s.where = near
    elif near.startswith("n:"):
        ins = instructions(route)
        try:
            n = int(near[2:])
        except ValueError:
            n = 0
        hit = next((i for i in ins if i["n"] == n), None)
        if hit is None:
            errors.append("Pick the instruction again: that one isn't in the course.")
        else:
            labels = labels_of([hit])
            own = next((lab for lab in labels if labels_of(ins).get(lab) == n), None)
            if own:
                s.where = "@" + own
            else:
                s.where = "@" + key
                options["label_line"] = n
    if not errors:                                 # the same rules as a typed line
        _, perrs, _ = fmt.parse_lines([(1, fmt.to_line(s))], ["question"])
        errors += [e.split(": ", 1)[1] if e.startswith("Line 1: ") else e for e in perrs]
    row = dict(base or {})
    row.update(stopstore.definition(s, (base or {}).get("seq") or 0))
    opts = fmt.options_of(s)
    opts.update(options)
    row["options_json"] = json.dumps(opts)
    # at the location: a reference photo and a captured spot (both optional)
    if f.get("remove_ref"):
        row["ref_photo"] = None
    upload = request.files.get("ref_photo")
    if upload and upload.filename:
        try:
            row["ref_photo"] = positions.save_photo(upload.read())
        except ValueError as err:
            errors.append(str(err))
    if f.get("clear_spot"):
        for c in ("lat", "lon", "accuracy_m", "samples", "spread_m"):
            row[c] = None
    elif (f.get("lat") or "").strip():
        try:
            lat, lon = float(f["lat"]), float(f.get("lon") or "x")
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
            row.update(lat=lat, lon=lon)
            for c, cast in (("accuracy_m", float), ("spread_m", float), ("samples", int)):
                v = (f.get(c) or "").strip()
                row[c] = cast(float(v)) if v else None
        except (ValueError, KeyError):
            errors.append("The captured spot couldn't be read; capture it again.")
    return row, errors


@bp.route("/routes/<int:rid>/questions/<key>", methods=["POST"])
@auth.login_required
def save_question(rid, key):
    route = editable(rid, "hunt")
    f = request.form
    items = {s.key.upper(): (row, state) for s, state, row in questions_now(route)}
    new = key.lower() == "new"
    key = (f.get("key") or "").upper() if new else key.upper()
    if not new and key not in items:
        abort(404)
    if new and (not fmt.KEY_RE.match(key) or key in items):
        key = stopstore.next_key(route, "Q")
    if f.get("action") == "delete":
        if new:
            return redirect(url_for("stopedit.questions", rid=rid))
        row, state = items[key]
        if state == "new":
            db.run("DELETE FROM stop_drafts WHERE route_id = ? AND stop_key = ?", rid, key)
        else:
            stopstore.put_draft(rid, key, row, g.user["id"], deleted=True)
        flash(f"Deleted {key}. Save version to make it final.")
        return redirect(url_for("stopedit.questions", rid=rid))
    if new:
        seq = max((r["seq"] or 0 for r, _ in items.values()), default=0) + 1
        base = {"seq": seq, "uid": stopstore.new_uid(), "kind": "question"}
    else:
        base = items[key][0]
    row, errors = question_from_form(route, key, f, base)
    if errors:
        form = {k: f.getlist(k) if k in ("answer", "choice") else f.get(k) for k in f}
        form["_key"] = "new" if new else key
        form["key"] = key
        for e in errors:
            flash(e)
        return questions(rid, form=form, errors=errors, status=400)
    stopstore.put_draft(rid, key, row, g.user["id"])
    flash(f"Saved {key} as a change. Save version when you're done.")
    if f.get("then") == "next":
        return redirect(url_for("stopedit.questions", rid=rid, q="new"))
    return redirect(url_for("stopedit.questions", rid=rid) + f"#{key}")


# ---------------------------------------------------------------- shared: order, Save version, offline

@bp.route("/routes/editor-sw.js")
def service_worker():
    """The stop editors' service worker (static/editor-sw.js), served here so its scope can be /routes/."""
    resp = send_from_directory(current_app.static_folder, "editor-sw.js", mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["Service-Worker-Allowed"] = "/routes/"
    return resp



@bp.route("/routes/<int:rid>/stops/order", methods=["POST"])
@auth.login_required
def order(rid):
    """Move one stop: before another (`before`, blank for the end; what a drag sends) or one place
    up or down. Only the moved stop changes: it gets an order number between its new neighbours'
    (Save version numbers them 1, 2, 3 again)."""
    route = editable(rid)
    items = stopstore.working_stops(route)
    rows = {r["stop_key"]: r for r, _ in items}
    keys = [r["stop_key"] for r, _ in items]
    f = request.form
    key = (f.get("key") or "").upper()
    if key not in rows:
        abort(400)
    rest = [k for k in keys if k != key]
    if f.get("move") in ("up", "down"):
        i = keys.index(key)
        j = max(0, i - 1) if f["move"] == "up" else min(len(rest), i + 1)
    else:
        before = (f.get("before") or "").upper()
        if before and before not in rest:
            abort(400)
        j = rest.index(before) if before else len(rest)
    if rest[:j] + [key] + rest[j:] != keys:
        lo = rows[rest[j - 1]]["seq"] if j > 0 else (rows[rest[0]]["seq"] - 2 if rest else 0)
        hi = rows[rest[j]]["seq"] if j < len(rest) else lo + 2
        stopstore.put_draft(rid, key, dict(rows[key], seq=(lo + hi) / 2), g.user["id"])
    if request.headers.get("Accept") == "application/json":
        return {"ok": True}
    return redirect(_back(route))


def _back(route):
    nxt = request.form.get("next") or ""
    if nxt.startswith("/routes/") and "//" not in nxt:
        return nxt
    return editor_url(route) or url_for("library.route_page", rid=route["id"])


@bp.route("/routes/<int:rid>/stops/save", methods=["POST"])
@auth.login_required
def save_version(rid):
    route = editable(rid)
    if request.form.get("action") == "discard":
        db.run("DELETE FROM stop_drafts WHERE route_id = ?", rid)
        flash("Discarded the changes.")
    else:
        number, keys = stopstore.save_version(route, g.user["id"])
        flash(f"Saved as version {number} ({', '.join(keys)})." if number else "There were no changes to save.")
    return redirect(_back(route))


def editor_qr(value):
    """The QR code for a draft sheet's header, to open route `value`'s stop editor on a phone, or
    None: only for a route with a stop editor that whoever is printing may edit. The code is just
    the page's address; the phone signs in like any other."""
    import live
    import qr
    try:
        rid = int(value)
    except (TypeError, ValueError):
        return None
    if g.get("user") is None:
        return None
    route = db.one("SELECT * FROM routes WHERE id = ?", rid)
    if route is None or route["kind"] not in EDITORS or not perms.can_edit_route(route, g.user):
        return None
    url = live.public_base() + editor_url(route)
    return {"url": url, "label": "Edit " + EDITORS[route["kind"]]["noun"],
            "svg": qr.svg(url, "QR code to open this course's stop editor"), "matrix": qr.make_matrix(url)}


def editor_url(route):
    """Where a route's stop editor is, or None."""
    ed = EDITORS.get(route["kind"])
    return url_for(ed["endpoint"], rid=route["id"]) if ed else None

