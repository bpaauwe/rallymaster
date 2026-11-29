"""Clubs: members and roles, join requests, club settings, and the club's general instructions
(up to MAX_GI uploaded PDF versions an organizer can pick for an event)."""
import io
import re

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import perms
import sheet

bp = Blueprint("clubs", __name__)

MAX_GI = 5
ROLES = ("admin", "organizer", "member")


def get_club(slug):
    c = db.one("SELECT * FROM clubs WHERE slug = ?", slug)
    if c is None:
        abort(404)
    return c


def slugify(name):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "club"
    slug, n = base, 2
    while db.one("SELECT 1 FROM clubs WHERE slug = ?", slug):
        slug, n = f"{base}-{n}", n + 1
    return slug


def read_pdf(upload):
    """(bytes, page count or None) of an uploaded PDF, or (None, message)."""
    if upload is None or not upload.filename:
        return None, "Choose a PDF file to upload."
    data = upload.read()
    if not data.startswith(b"%PDF-"):
        return None, "That file isn't a PDF."
    try:
        from pypdf import PdfReader
        return data, len(PdfReader(io.BytesIO(data)).pages)
    except ImportError:
        return data, None
    except Exception:
        return None, "That PDF couldn't be read. Try saving it again from the program that made it."


def gi_versions(club_id):
    return db.all("SELECT d.*, u.name AS by_name FROM documents d LEFT JOIN users u ON u.id = d.uploaded_by "
                  "WHERE d.club_id = ? AND d.kind = 'general_instructions' AND d.archived = 0 "
                  "ORDER BY d.is_default DESC, d.uploaded_at DESC", club_id)


@bp.route("/clubs/new", methods=["POST"])
@auth.login_required
def new_club():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Give the club a name.")
    elif db.one("SELECT 1 FROM clubs WHERE name = ?", name):
        flash("A club with that name already exists. Ask to join it instead.")
    else:
        cid = db.insert("clubs", name=name, slug=slugify(name), region=request.form.get("region", "").strip(),
                        created_by=g.user["id"], created_at=db.now())
        db.insert("club_members", club_id=cid, user_id=g.user["id"], role="admin", status="active", joined_at=db.now())
        flash(f"{name} is set up and you are its admin.")
        return redirect(url_for("clubs.club", slug=db.one("SELECT slug FROM clubs WHERE id = ?", cid)["slug"]))
    return redirect(url_for("events.dashboard"))


@bp.route("/clubs/join", methods=["POST"])
@auth.login_required
def join_by_name():
    c = db.one("SELECT * FROM clubs WHERE name = ?", request.form.get("name", "").strip())
    if c is None:
        flash("No club has that name. Check the spelling, or start a club.")
        return redirect(url_for("events.dashboard"))
    return _join(c)


@bp.route("/clubs/<slug>/join", methods=["POST"])
@auth.login_required
def join(slug):
    return _join(get_club(slug))


def _join(c):
    m = db.one("SELECT * FROM club_members WHERE club_id = ? AND user_id = ?", c["id"], g.user["id"])
    if m:
        flash("You're already a member." if m["status"] == "active" else "Your request is waiting for an admin.")
    else:
        db.insert("club_members", club_id=c["id"], user_id=g.user["id"], role="member", status="pending",
                  joined_at=db.now())
        flash(f"Your request to join {c['name']} is sent. Its admins will see it.")
    return redirect(url_for("clubs.club", slug=c["slug"]))


@bp.route("/clubs/<slug>")
def club(slug):
    c = get_club(slug)
    role = perms.club_role(g.user, c["id"])
    admin = perms.is_club_admin(g.user, c["id"])
    members = pending = []
    if role or admin:
        members = db.all("SELECT u.id, u.name, u.email, m.role, m.joined_at FROM club_members m JOIN users u ON "
                         "u.id = m.user_id WHERE m.club_id = ? AND m.status = 'active' ORDER BY u.name", c["id"])
    if admin:
        pending = db.all("SELECT u.id, u.name, u.email, m.joined_at FROM club_members m JOIN users u ON "
                         "u.id = m.user_id WHERE m.club_id = ? AND m.status = 'pending' ORDER BY m.joined_at", c["id"])
    mine = g.user and db.one("SELECT * FROM club_members WHERE club_id = ? AND user_id = ?", c["id"], g.user["id"])
    n_routes = db.one("SELECT COUNT(*) AS n FROM routes WHERE owner_club_id = ?", c["id"])["n"]
    return render_template("club.html", club=c, role=role, admin=admin, organizer=perms.is_organizer(g.user, c["id"]),
                           members=members, pending=pending, mine=mine, n_routes=n_routes, ROLES=ROLES,
                           gis=gi_versions(c["id"]) if role or admin else [], MAX_GI=MAX_GI)


def _admins(cid):
    return db.one("SELECT COUNT(*) AS n FROM club_members WHERE club_id = ? AND role = 'admin' AND status = 'active'",
                  cid)["n"]


@bp.route("/clubs/<slug>/members", methods=["POST"])
@auth.login_required
def members(slug):
    c = get_club(slug)
    if not perms.is_club_admin(g.user, c["id"]):
        abort(403)
    f = request.form
    uid = f.get("user_id", type=int)
    m = db.one("SELECT * FROM club_members WHERE club_id = ? AND user_id = ?", c["id"], uid)
    if m is None:
        abort(404)
    action = f.get("action")
    if action == "approve":
        db.update("club_members", "club_id = ? AND user_id = ?", [c["id"], uid], status="active", joined_at=db.now())
        flash("Member approved.")
    elif action in ("decline", "remove"):
        if m["role"] == "admin" and m["status"] == "active" and _admins(c["id"]) <= 1:
            flash("A club needs at least one admin. Make someone else an admin first.")
        else:
            db.run("DELETE FROM club_members WHERE club_id = ? AND user_id = ?", c["id"], uid)
            flash("Request declined." if action == "decline" else "Member removed from the club.")
    elif action == "role" and f.get("role") in ROLES:
        if m["role"] == "admin" and f["role"] != "admin" and _admins(c["id"]) <= 1:
            flash("A club needs at least one admin. Make someone else an admin first.")
        else:
            db.update("club_members", "club_id = ? AND user_id = ?", [c["id"], uid], role=f["role"])
            flash("Role changed.")
    return redirect(url_for("clubs.club", slug=slug))


@bp.route("/clubs/<slug>/settings", methods=["POST"])
@auth.login_required
def settings(slug):
    c = get_club(slug)
    if not perms.is_club_admin(g.user, c["id"]):
        abort(403)
    f = request.form
    name = f.get("name", "").strip() or c["name"]
    if name != c["name"] and db.one("SELECT 1 FROM clubs WHERE name = ? AND id != ?", name, c["id"]):
        flash("Another club already has that name.")
        name = c["name"]
    logo = c["logo"]
    if f.get("logo_action") == "remove":
        logo = ""
    elif sheet.logo_bytes(f.get("logo")):
        logo = f["logo"]
    db.update("clubs", "id = ?", [c["id"]], name=name, region=f.get("region", "").strip(), logo=logo)
    flash("Club settings saved.")
    return redirect(url_for("clubs.club", slug=slug))


@bp.route("/clubs/<slug>/documents", methods=["POST"])
@auth.login_required
def documents(slug):
    c = get_club(slug)
    if not perms.is_organizer(g.user, c["id"]):
        abort(403)
    f = request.form
    action = f.get("action")
    doc = None
    if f.get("doc_id"):
        doc = db.one("SELECT * FROM documents WHERE id = ? AND club_id = ? AND archived = 0", f.get("doc_id", type=int), c["id"])
        if doc is None:
            abort(404)
    if action == "upload":
        if len(gi_versions(c["id"])) >= MAX_GI:
            flash(f"The club keeps up to {MAX_GI} versions. Remove or replace one first.")
            return redirect(url_for("clubs.club", slug=slug))
        data, pages = read_pdf(request.files.get("file"))
        if data is None:
            flash(pages)
            return redirect(url_for("clubs.club", slug=slug))
        name = f.get("name", "").strip() or request.files["file"].filename.rsplit(".", 1)[0]
        first = not gi_versions(c["id"])
        db.insert("documents", club_id=c["id"], kind="general_instructions", name=name, file=data, pages=pages,
                  is_default=1 if first else 0, uploaded_by=g.user["id"], uploaded_at=db.now())
        flash(f"Uploaded \"{name}\".")
    elif action == "replace" and doc:
        data, pages = read_pdf(request.files.get("file"))
        if data is None:
            flash(pages)
            return redirect(url_for("clubs.club", slug=slug))
        db.insert("documents", club_id=c["id"], kind="general_instructions", name=doc["name"], file=data, pages=pages,
                  is_default=doc["is_default"], uploaded_by=g.user["id"], uploaded_at=db.now())
        db.update("documents", "id = ?", [doc["id"]], archived=1, is_default=0)
        flash(f"Replaced \"{doc['name']}\". Events that used the old file keep it.")
    elif action == "default" and doc:
        db.run("UPDATE documents SET is_default = 0 WHERE club_id = ? AND kind = 'general_instructions'", c["id"])
        db.update("documents", "id = ?", [doc["id"]], is_default=1)
        flash(f"\"{doc['name']}\" is now the default for new events.")
    elif action == "remove" and doc:
        db.update("documents", "id = ?", [doc["id"]], archived=1, is_default=0)
        flash(f"Removed \"{doc['name']}\". Events that used it keep it.")
    return redirect(url_for("clubs.club", slug=slug))


@bp.route("/documents/<int:doc_id>.pdf")
@auth.login_required
def document_file(doc_id):
    d = db.one("SELECT * FROM documents WHERE id = ?", doc_id)
    if d is None:
        abort(404)
    ok = d["club_id"] is not None and (perms.club_role(g.user, d["club_id"]) or perms.is_club_admin(g.user, d["club_id"]))
    if not ok:     # a document attached to an event
        for ed in db.all("SELECT e.* FROM event_documents x JOIN events e ON e.id = x.event_id WHERE x.document_id = ?",
                         doc_id):
            if perms.can_view_event(ed, g.user):
                ok = True
                break
    if not ok:
        abort(404)
    name = re.sub(r"[^\w\- ]+", "", d["name"]).strip().replace(" ", "_") or "document"
    return Response(d["file"], mimetype="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})
