"""Liability waivers (releases), phase 2 of event registration (docs/design/event-registration.md).

A club keeps its waivers (club admins, /clubs/<slug>/waivers). Each is for adults, who each sign for
themselves, or for minors, signed by a parent or guardian for each child. Saving a waiver makes a new
version; a signature keeps the exact words signed (with the event's fill-ins in), their hash, the typed
name, the time, the IP address and the device, and a PDF copy goes to the signer.

An event's registration settings pick the participant waiver, the minor waiver, and whether every adult
signs or the driver only (registration.py). After registering, the car signs on /r/<code>/sign: anyone
there can sign for themselves, and a parent or guardian in the car for each child. The other adults are
emailed their own link (/sign/<token>), which also offers the children's releases. Nothing about signing
stops a registration: what's missing shows on My registration, the organizers' list and (phase 6) at
check-in. An event with signatures can be cancelled but not deleted.
"""
import csv
import hashlib
import io
import re
import secrets

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for
from markupsafe import Markup, escape

import auth
import db
import perms

bp = Blueprint("waivers", __name__)

KINDS = {"adult": "Adults, each for themselves", "minor": "Under 18: a parent or guardian, for each child"}
RELATIONSHIPS = ("Parent", "Legal guardian")
FILLINS = "{event} {date} {club} {child} {age}"


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS waivers (
    id INTEGER PRIMARY KEY,
    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'adult',        -- adult | minor
    ask_relationship INTEGER NOT NULL DEFAULT 1,
    retired INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS waiver_versions (
    id INTEGER PRIMARY KEY,
    waiver_id INTEGER NOT NULL REFERENCES waivers(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS signatures (
    id INTEGER PRIMARY KEY,
    waiver_version_id INTEGER NOT NULL REFERENCES waiver_versions(id),
    event_id INTEGER REFERENCES events(id) ON DELETE SET NULL,
    registration_id INTEGER REFERENCES registrations(id) ON DELETE SET NULL,
    signer_id INTEGER REFERENCES registrants(id) ON DELETE SET NULL,
    for_id INTEGER REFERENCES registrants(id) ON DELETE SET NULL,   -- the child, for a minor waiver
    signer_name TEXT NOT NULL,
    typed_name TEXT NOT NULL,
    for_name TEXT NOT NULL DEFAULT '',
    for_age INTEGER,
    relationship TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,                         -- the words signed, fill-ins in
    text_sha256 TEXT NOT NULL,
    signed_at TEXT NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    device TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_signatures_reg ON signatures(registration_id);
""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(event_registration)")}
    for col, decl in (("waiver_id", "INTEGER REFERENCES waivers(id) ON DELETE SET NULL"),
                      ("minor_waiver_id", "INTEGER REFERENCES waivers(id) ON DELETE SET NULL"),
                      ("signers", "TEXT NOT NULL DEFAULT 'all'")):          # all adults | driver
        if col not in cols:
            con.execute(f"ALTER TABLE event_registration ADD COLUMN {col} {decl}")
    if "sign_code" not in {r[1] for r in con.execute("PRAGMA table_info(registrants)")}:
        con.execute("ALTER TABLE registrants ADD COLUMN sign_code TEXT")


# ---------------------------------------------------------------- the words

def current(waiver_id):
    return db.one("SELECT v.*, w.name, w.kind, w.ask_relationship, w.club_id FROM waiver_versions v "
                  "JOIN waivers w ON w.id = v.waiver_id WHERE v.waiver_id = ? ORDER BY v.id DESC LIMIT 1", waiver_id)


def fill(body, e=None, club=None, child=None):
    import sheet
    values = {"event": e["title"] if e else "[the event]",
              "date": sheet.pretty_date(e["event_date"] or "") if e and e["event_date"] else "[the date]",
              "club": club["name"] if club else "[the club]",
              "child": child["name"] if child else "[the child]",
              "age": str(child["age"]) if child and child["age"] is not None else "[age]"}
    return re.sub(r"\{(event|date|club|child|age)\}", lambda m: values[m.group(1)], body)


def to_html(text):
    """The waiver's markup: blank lines between paragraphs, '# ' headings, '- ' bullets, **bold**."""
    out, items = [], []

    def inline(s):
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(escape(s)))

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if all(l.lstrip().startswith("- ") for l in lines):
            items.extend(l.lstrip()[2:] for l in lines)
            continue
        flush()
        if len(lines) == 1 and lines[0].startswith("# "):
            out.append(f"<h3>{inline(lines[0][2:])}</h3>")
        else:
            out.append("<p>" + "<br>".join(inline(l) for l in lines) + "</p>")
    flush()
    return Markup("\n".join(out))


def to_plain(text):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text)


# ---------------------------------------------------------------- club admins: the club's waivers

def _club(slug):
    c = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if c is None or c["personal_user_id"]:
        abort(404)
    if not perms.is_club_admin(g.user, c["id"]):
        abort(403)
    return c


def club_waivers(club_id, kind=None):
    rows = db.all("SELECT w.*, (SELECT COUNT(*) FROM signatures s JOIN waiver_versions v ON v.id = s.waiver_version_id "
                  "WHERE v.waiver_id = w.id) AS signed, (SELECT COUNT(*) FROM waiver_versions v WHERE v.waiver_id = w.id) "
                  "AS versions, (SELECT MAX(created_at) FROM waiver_versions v WHERE v.waiver_id = w.id) AS changed "
                  "FROM waivers w WHERE w.club_id = ? AND w.retired = 0 ORDER BY w.kind, w.name", club_id)
    return [r for r in rows if kind is None or r["kind"] == kind]


@bp.route("/clubs/<slug>/waivers", methods=["GET", "POST"])
@auth.login_required
def club_list(slug):
    c = _club(slug)
    wid = request.args.get("w", type=int)
    w = db.one("SELECT * FROM waivers WHERE id = ? AND club_id = ?", wid, c["id"]) if wid else None
    problem = None
    if request.method == "POST":
        f = request.form
        name, body = (f.get("name") or "").strip()[:120], (f.get("body") or "").strip()[:60000]
        kind = f.get("kind") if f.get("kind") in KINDS else "adult"
        if not name:
            problem = "Give the waiver a name."
        elif len(body) < 20:
            problem = "Paste or type the waiver's words."
        else:
            stamp = db.now()
            if w is None:
                wid = db.insert("waivers", club_id=c["id"], name=name, kind=kind,
                                ask_relationship=1 if f.get("ask_relationship") else 0, created_at=stamp)
            else:
                db.update("waivers", "id = ?", [w["id"]], name=name, kind=kind,
                          ask_relationship=1 if f.get("ask_relationship") else 0)
            last = current(wid)
            if last is None or last["body"] != body:
                db.insert("waiver_versions", waiver_id=wid, body=body, created_at=stamp, created_by=g.user["id"])
                flash(f"Saved \"{name}\"" + (" as a new version. Everyone who signed before keeps the words they signed."
                                              if last else "."))
            else:
                flash(f"Saved \"{name}\".")
            return redirect(url_for("waivers.club_list", slug=slug, w=wid))
    v = current(w["id"]) if w else None
    return render_template("waivers.html", c=c, waivers=club_waivers(c["id"]), w=w, ver=v, KINDS=KINDS, FILLINS=FILLINS,
                           problem=problem, form=request.form if problem else None, new=request.args.get("new"),
                           preview=to_html(fill(v["body"], club=c)) if v else None,
                           history=db.all("SELECT * FROM waiver_versions WHERE waiver_id = ? ORDER BY id DESC", w["id"]) if w else [])


@bp.route("/clubs/<slug>/waivers/<int:wid>/retire", methods=["POST"])
@auth.login_required
def retire(slug, wid):
    c = _club(slug)
    w = db.one("SELECT * FROM waivers WHERE id = ? AND club_id = ?", wid, c["id"])
    if w is None:
        abort(404)
    db.update("waivers", "id = ?", [wid], retired=1)
    db.run("UPDATE event_registration SET waiver_id = NULL WHERE waiver_id = ?", wid)
    db.run("UPDATE event_registration SET minor_waiver_id = NULL WHERE minor_waiver_id = ?", wid)
    flash(f"\"{w['name']}\" is put away: events no longer ask for it. Its signatures are kept.")
    return redirect(url_for("waivers.club_list", slug=slug))


@bp.route("/clubs/<slug>/waivers/<int:wid>/signatures.csv")
@auth.login_required
def signatures_csv(slug, wid):
    c = _club(slug)
    w = db.one("SELECT * FROM waivers WHERE id = ? AND club_id = ?", wid, c["id"])
    if w is None:
        abort(404)
    rows = db.all("SELECT s.*, e.title AS event_title, e.event_date, v.created_at AS version_of FROM signatures s "
                  "JOIN waiver_versions v ON v.id = s.waiver_version_id LEFT JOIN events e ON e.id = s.event_id "
                  "WHERE v.waiver_id = ? ORDER BY s.signed_at", wid)
    out = io.StringIO()
    wr = csv.writer(out)
    wr.writerow(["Signed at (UTC)", "Signer", "Typed name", "For (child)", "Age", "Relationship", "Event", "Event date",
                 "Version of", "IP address", "Device", "SHA-256 of the words"])
    for s in rows:
        wr.writerow([s["signed_at"], s["signer_name"], s["typed_name"], s["for_name"], s["for_age"] if s["for_age"] is not None else "",
                     s["relationship"], s["event_title"] or "", s["event_date"] or "", s["version_of"][:10], s["ip"],
                     s["device"], s["text_sha256"]])
    name = re.sub(r"[^A-Za-z0-9]+", "-", w["name"]).strip("-") or "waiver"
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}-signatures.csv"'})


# ---------------------------------------------------------------- what a car must sign

def norm(name):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", (name or "").lower())).strip()


def name_matches(typed, given):
    """The typed name is the person's name as registered (or has all its words: 'Jordan' signs 'Jordan Lee')."""
    t, gv = norm(typed).split(), norm(given).split()
    return bool(t) and (t == gv or set(gv) <= set(t))


def needed(reg, s):
    """The signatures this car needs: [{key, kind, waiver (current version), person, child, signature}].
    Adults sign the participant waiver (every adult, or the driver only); a parent or guardian signs the
    minor waiver for each child."""
    if reg["kind"] != "full" or reg["status"] != "registered":
        return []
    from registration import people_of
    people = people_of(reg["id"])
    sigs = db.all("SELECT s.*, v.waiver_id FROM signatures s JOIN waiver_versions v ON v.id = s.waiver_version_id "
                  "WHERE s.registration_id = ?", reg["id"])
    out = []
    adult_v = current(s["waiver_id"]) if s["waiver_id"] else None
    minor_v = current(s["minor_waiver_id"]) if s["minor_waiver_id"] else None
    for p in people:
        if p["role"] in ("driver", "adult") and adult_v and (s["signers"] != "driver" or p["role"] == "driver"):
            sig = next((x for x in sigs if x["waiver_id"] == adult_v["waiver_id"] and x["signer_id"] == p["id"]), None)
            out.append({"key": f"a{p['id']}", "kind": "adult", "waiver": adult_v, "person": p, "child": None, "signature": sig})
        if p["role"] == "child" and minor_v:
            sig = next((x for x in sigs if x["waiver_id"] == minor_v["waiver_id"] and x["for_id"] == p["id"]), None)
            out.append({"key": f"m{p['id']}", "kind": "minor", "waiver": minor_v, "person": None, "child": p, "signature": sig})
    return out


def counts(reg, s):
    n = needed(reg, s)
    return sum(1 for x in n if x["signature"]), len(n)


def sign_code_for(person):
    if person["sign_code"]:
        return person["sign_code"]
    code = secrets.token_urlsafe(18)
    db.update("registrants", "id = ?", [person["id"]], sign_code=code)
    return code


def _sign(e, reg, item, signer, typed, relationship, club):
    """Save one signature, and email the signer its PDF."""
    v = item["waiver"]
    child = item["child"]
    text = fill(v["body"], e, club, child)
    sid = db.insert("signatures", waiver_version_id=v["id"], event_id=e["id"], registration_id=reg["id"],
                    signer_id=signer["id"], for_id=child["id"] if child else None, signer_name=signer["name"],
                    typed_name=typed.strip()[:120], for_name=child["name"] if child else "",
                    for_age=child["age"] if child else None, relationship=relationship, text=text,
                    text_sha256=hashlib.sha256(text.encode()).hexdigest(), signed_at=db.now(),
                    ip=(request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip())[:60],
                    device=(request.headers.get("User-Agent") or "")[:300])
    sig = db.one("SELECT * FROM signatures WHERE id = ?", sid)
    if signer["email"]:
        what = f"the {v['name']} for {child['name']}" if child else f"the {v['name']}"
        auth.send_mail(signer["email"], f"{e['title']}: your signed {v['name'].lower()}",
                       f"Hi {signer['name'].split()[0]},\n\nYou signed {what} for {e['title']}. "
                       f"A copy is attached.\n\nCarRallys",
                       attachments=[(pdf_name(sig), pdf(sig, v["name"]), "application/pdf")])
    return sig


def handle_post(e, s, reg, items, fixed_signer=None):
    """Sign what the form filled in. Returns (signed count, problem or None)."""
    from registration import people_of
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    adults = {p["id"]: p for p in people_of(reg["id"]) if p["role"] in ("driver", "adult")}
    f, done, todo = request.form, 0, []
    for item in items:
        if item["signature"]:
            continue
        k = item["key"]
        typed, agree = (f.get(f"{k}_name") or "").strip(), f.get(f"{k}_agree")
        if not typed and not agree:
            continue
        if item["kind"] == "adult":
            signer = item["person"]
            if fixed_signer and signer["id"] != fixed_signer["id"]:
                continue
            relationship = ""
        else:
            gid = f.get(f"{k}_guardian", type=int) if not fixed_signer else fixed_signer["id"]
            signer = adults.get(gid)
            if signer is None:
                return done, f"Choose the parent or guardian signing for {item['child']['name']}."
            relationship = f.get(f"{k}_rel") if f.get(f"{k}_rel") in RELATIONSHIPS else ""
            if item["waiver"]["ask_relationship"] and not relationship:
                return done, f"Say how {signer['name']} is related to {item['child']['name']}."
        if not agree:
            return done, f"Tick the box to agree, for {signer['name']}."
        if not name_matches(typed, signer["name"]):
            return done, f"Type the name as registered to sign: {signer['name']}."
        todo.append((item, signer, typed, relationship))
    for item, signer, typed, relationship in todo:
        _sign(e, reg, item, signer, typed, relationship, club)
        done += 1
    return done, None


def email_others(e, s, reg):
    """Email each other adult who hasn't signed their own signing link, once (Send again on My registration
    sends it again)."""
    for item in needed(reg, s):
        p = item["person"]
        if item["kind"] == "adult" and not item["signature"] and p["role"] == "adult" and p["email"] and not p["sign_code"]:
            send_link(e, item, p)


def send_link(e, item, p):
    from registration import public_url
    link = public_url(url_for("waivers.sign_own", token=sign_code_for(db.one("SELECT * FROM registrants WHERE id = ?", p["id"]))))
    auth.send_mail(p["email"], f"{e['title']}: please sign the {item['waiver']['name'].lower()}",
                   f"Hi {p['name'].split()[0]},\n\nYou're in a car registered for {e['title']}. Before the event, "
                   f"please read and sign the {item['waiver']['name'].lower()}:\n{link}\n\nCarRallys", link=link)


# ---------------------------------------------------------------- signing pages

@bp.route("/r/<code>/sign", methods=["GET", "POST"])
def sign_car(code):
    from registration import _by_code
    e, s, reg = _by_code(code)
    items = needed(reg, s)
    if not items:
        return redirect(url_for("reg.mine", code=code))
    problem = None
    if request.method == "POST":
        done, problem = handle_post(e, s, reg, items)
        if not problem:
            left = sum(1 for x in needed(reg, s) if not x["signature"])
            flash((f"Signed {done}. " if done else "") + (f"{left} still to sign: the other adults have their own links by email, "
                                                          "or sign here any time from My registration." if left else "Every release is signed."))
            if request.args.get("back") == "checkin" and perms.can_view_event(e, g.user):
                return redirect(url_for("checkin.page", eid=e["id"]))
            return redirect(url_for("reg.mine", code=code, new=request.args.get("new")))
    return _sign_page(e, s, reg, items, problem, code=code, signer=None)


@bp.route("/sign/<token>", methods=["GET", "POST"])
def sign_own(token):
    p = db.one("SELECT * FROM registrants WHERE sign_code = ?", token)
    if p is None:
        abort(404)
    reg = db.one("SELECT * FROM registrations WHERE id = ?", p["registration_id"])
    from registration import _event, settings
    e = _event(reg["event_id"])
    s = settings(e["id"])
    items = [x for x in needed(reg, s) if (x["kind"] == "adult" and x["person"]["id"] == p["id"]) or x["kind"] == "minor"]
    problem = None
    if request.method == "POST":
        done, problem = handle_post(e, s, reg, items, fixed_signer=p)
        if not problem:
            flash("Thank you: signed." if done else "Nothing was signed.")
            return redirect(url_for("waivers.sign_own", token=token))
        items = [x for x in needed(reg, s) if (x["kind"] == "adult" and x["person"]["id"] == p["id"]) or x["kind"] == "minor"]
    return _sign_page(e, s, reg, items, problem, code=None, signer=p, token=token)


def _sign_page(e, s, reg, items, problem, code, signer, token=None):
    from registration import people_of
    import sheet
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    texts = {}
    for x in items:
        if x["kind"] == "adult":
            texts["adult"] = to_html(fill(x["waiver"]["body"], e, club))
    for x in items:
        x["text"] = to_html(fill(x["waiver"]["body"], e, club, x["child"])) if x["kind"] == "minor" else texts.get("adult")
    adults = [p for p in people_of(reg["id"]) if p["role"] in ("driver", "adult")]
    return render_template("waiver_sign.html", e=e, s=s, reg=reg, items=items, problem=problem, code=code, signer=signer,
                           token=token, adults=adults, RELATIONSHIPS=RELATIONSHIPS, club=club,
                           pretty_date=sheet.pretty_date(e["event_date"] or ""), new=request.args.get("new")), \
        400 if problem else 200


# ---------------------------------------------------------------- PDFs

def pdf_name(sig):
    who = re.sub(r"[^A-Za-z0-9]+", "-", sig["for_name"] or sig["signer_name"]).strip("-") or "signer"
    return f"Release-{who}-{sig['id']}.pdf"


def pdf(sig, waiver_name):
    """The signed copy: the words, then the signature block."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    st = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch, topMargin=0.8 * inch,
                            bottomMargin=0.8 * inch, title=waiver_name)
    flow = [Paragraph(str(escape(waiver_name)), st["Title"])]
    for block in re.split(r"\n\s*\n", sig["text"].strip()):
        lines = block.splitlines()
        html = "<br/>".join(re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(escape(l))) for l in lines)
        if len(lines) == 1 and lines[0].startswith("# "):
            flow.append(Paragraph(html[2:], st["Heading3"]))
        else:
            flow.append(Paragraph(html.replace("- ", "• ", 1) if block.lstrip().startswith("- ") else html, st["BodyText"]))
    flow.append(Spacer(1, 18))
    who = f"{sig['signer_name']}" + (f", {sig['relationship'].lower()} of {sig['for_name']} (age {sig['for_age']})"
                                     if sig["for_name"] else "")
    for line in (f"<b>Signed by</b> {escape(who)}", f"<b>Typed signature</b> <i>{escape(sig['typed_name'])}</i>",
                 f"<b>Signed at</b> {escape(sig['signed_at'])} UTC", f"<b>From</b> {escape(sig['ip'])}",
                 f"<b>Words signed (SHA-256)</b> {escape(sig['text_sha256'])}"):
        flow.append(Paragraph(line, st["BodyText"]))
    doc.build(flow)
    return buf.getvalue()


@bp.route("/signatures/<int:sid>.pdf")
def signature_pdf(sid):
    sig = db.one("SELECT s.*, w.name AS waiver_name, w.club_id FROM signatures s JOIN waiver_versions v ON v.id = s.waiver_version_id "
                 "JOIN waivers w ON w.id = v.waiver_id WHERE s.id = ?", sid)
    if sig is None:
        abort(404)
    reg = db.one("SELECT * FROM registrations WHERE id = ?", sig["registration_id"]) if sig["registration_id"] else None
    e = db.one("SELECT * FROM events WHERE id = ?", sig["event_id"]) if sig["event_id"] else None
    allowed = perms.is_club_admin(g.user, sig["club_id"]) or (e is not None and perms.can_view_event(e, g.user)) \
        or (reg is not None and request.args.get("code") == reg["code"])
    if not allowed:
        abort(403)
    return Response(pdf(sig, sig["waiver_name"]), mimetype="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{pdf_name(sig)}"'})


def has_signatures(eid):
    return bool(db.one("SELECT 1 FROM signatures WHERE event_id = ? LIMIT 1", eid))
