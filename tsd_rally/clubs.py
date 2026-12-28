"""Clubs: members and roles, join requests, club settings, and the club's general instructions
(up to MAX_GI uploaded PDF versions an organizer can pick for an event)."""
import io
import re

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

import auth
import db
import perms
import seats
import regions
import sheet

bp = Blueprint("clubs", __name__)

# Who does what (docs/design/route-management.md): site admins create clubs and make club admins;
# a club's admins add people to the club as members or organizers, and approve join requests.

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
        members = db.all("SELECT u.id, u.name, u.email, u.photo, m.role, m.joined_at FROM club_members m JOIN users u ON "
                         "u.id = m.user_id WHERE m.club_id = ? AND m.status = 'active' ORDER BY u.name", c["id"])
    if admin:
        pending = db.all("SELECT u.id, u.name, u.email, u.photo, m.joined_at FROM club_members m JOIN users u ON "
                         "u.id = m.user_id WHERE m.club_id = ? AND m.status = 'pending' ORDER BY m.joined_at", c["id"])
    mine = g.user and db.one("SELECT * FROM club_members WHERE club_id = ? AND user_id = ?", c["id"], g.user["id"])
    n_routes = db.one("SELECT COUNT(*) AS n FROM routes WHERE owner_club_id = ? AND event_id IS NULL", c["id"])["n"]
    import audience
    import registration
    import subscriptions
    return render_template("club.html", club=c, role=role, admin=admin, club_events=audience.for_club(c["id"]),
                           club_sub=subscriptions.subscription_of("club", c["id"]) if admin else None,
                           club_level=seats.level(c["level"]) if admin else None,
                           level_prices=[(lv, subscriptions.price(f"level:{lv['key']}:year")) for lv in seats.levels(offered=True)],
                           seat_prices={r: subscriptions.price(f"seat:{r}:year") for r in ("admin", "organizer")},
                           money=subscriptions.money, day=subscriptions.day,
                           public_events=registration.public_events(club_id=c["id"]), club_region_ids=[r["id"] for r in regions.of_club(c["id"])], seats=seats.summary(c) if admin else None, organizer=perms.is_organizer(g.user, c["id"]),
                           site_admin=perms.is_site_admin(g.user), member_roles=member_roles(g.user),
                           members=members, pending=pending, mine=mine, n_routes=n_routes, ROLES=ROLES,
                           gis=gi_versions(c["id"]) if role or admin else [], MAX_GI=MAX_GI,
                           classes=db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", c["id"]))


def member_roles(user):
    """The roles this user may give: site admins any, club admins member or organizer."""
    return ROLES if perms.is_site_admin(user) else ("organizer", "member")


def add_member(club, user, role):
    """Put an existing account in the club with the role (an admin keeps being an admin)."""
    m = db.one("SELECT * FROM club_members WHERE club_id = ? AND user_id = ?", club["id"], user["id"])
    if m is None:
        db.insert("club_members", club_id=club["id"], user_id=user["id"], role=role, status="active", joined_at=db.now())
    else:
        keep_admin = m["role"] == "admin" and m["status"] == "active"
        db.update("club_members", "club_id = ? AND user_id = ?", [club["id"], user["id"]], status="active",
                  role="admin" if keep_admin else role)


def invite_or_add(club, name, email, role):
    """Add the person with this email to the club, making (and inviting) an account if needed.
    Returns a message for the page."""
    import auth
    email = email.strip()
    if not auth.EMAIL_RE.fullmatch(email):
        return "Enter a valid email address."
    user = db.one("SELECT * FROM users WHERE email = ?", email)
    no_seat = seats.check(club, user["id"] if user else None, role)
    if no_seat:
        return no_seat
    if user is None:                       # a free account, invited: the seat brings the role's abilities
        user = auth.create_invited_user(name.strip(), email)
        add_member(club, user, role)
        problem = auth.send_invite(user, club["name"])
        return (f"Added {user['name']} as {'an' if role in ('admin', 'organizer') else 'a'} {role}. "
                + (f"We couldn't send their email: {problem}." if problem else
                   "They've been emailed a link to choose their password."))
    add_member(club, user, role)
    return f"{user['name']} is now in {club['name']}."


@bp.route("/clubs/<slug>/add", methods=["POST"])
@auth.login_required
def add(slug):
    c = get_club(slug)
    if not perms.is_club_admin(g.user, c["id"]):
        abort(403)
    role = request.form.get("role") if request.form.get("role") in member_roles(g.user) else "member"
    flash(invite_or_add(c, request.form.get("name", ""), request.form.get("email", ""), role))
    return redirect(url_for("clubs.club", slug=slug))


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
    site_admin = perms.is_site_admin(g.user)
    if m["role"] == "admin" and m["status"] == "active" and action in ("remove", "role") and not site_admin:
        flash("Only a site admin can change or remove a club admin.")
        return redirect(url_for("clubs.club", slug=slug))
    if action == "role" and f.get("role") not in member_roles(g.user):
        flash("Only a site admin can make someone a club admin.")
        return redirect(url_for("clubs.club", slug=slug))
    if action == "approve" and seats.check(c, uid, m["role"]):
        flash(seats.check(c, uid, m["role"]))
    elif action == "approve":
        db.update("club_members", "club_id = ? AND user_id = ?", [c["id"], uid], status="active", joined_at=db.now())
        flash("Member approved.")
    elif action in ("decline", "remove"):
        if m["role"] == "admin" and m["status"] == "active" and _admins(c["id"]) <= 1:
            flash("A club needs at least one admin. Make someone else an admin first.")
        else:
            db.run("DELETE FROM club_members WHERE club_id = ? AND user_id = ?", c["id"], uid)
            flash("Request declined." if action == "decline" else "Member removed from the club.")
    elif action == "role" and f.get("role") in ROLES:
        no_seat = seats.check(c, uid, f["role"])
        if m["role"] == "admin" and f["role"] != "admin" and _admins(c["id"]) <= 1:
            flash("A club needs at least one admin. Make someone else an admin first.")
        elif no_seat:
            flash(no_seat)
        else:
            db.update("club_members", "club_id = ? AND user_id = ?", [c["id"], uid], role=f["role"])
            flash("Role changed.")
    return redirect(url_for("clubs.club", slug=slug))


@bp.route("/clubs/<slug>/classes", methods=["POST"])
@auth.login_required
def save_classes(slug):
    """The club's classes for TSD rallies timed by CarRallys (club admins): add, rename, move up, remove.
    A removed class is taken off its teams."""
    c = get_club(slug)
    if not perms.is_club_admin(g.user, c["id"]):
        abort(403)
    f = request.form
    back = redirect(url_for("clubs.club", slug=slug) + "#classes")
    action, name = f.get("action"), (f.get("name") or "").strip()[:40]
    rows = db.all("SELECT * FROM club_classes WHERE club_id = ? ORDER BY position, id", c["id"])
    cls = next((r for r in rows if r["id"] == f.get("class_id", type=int)), None)
    taken = {r["name"].lower(): r["id"] for r in rows}
    if action == "add":
        if not name:
            flash("Give the class a name.")
        elif name.lower() in taken:
            flash(f"The club already has a class called {name}.")
        else:
            db.insert("club_classes", club_id=c["id"], name=name, position=len(rows))
            flash(f"Added the {name} class.")
        return back
    if cls is None:
        abort(404)
    if action == "rename":
        if not name or taken.get(name.lower(), cls["id"]) != cls["id"]:
            flash("That name is empty or already used.")
        else:
            db.update("club_classes", "id = ?", [cls["id"]], name=name)
            flash(f"Renamed it {name}.")
    elif action == "up":
        i = [r["id"] for r in rows].index(cls["id"])
        if i:
            order = [r["id"] for r in rows]
            order[i - 1], order[i] = order[i], order[i - 1]
            for pos, cid in enumerate(order):
                db.update("club_classes", "id = ?", [cid], position=pos)
    elif action == "remove":
        n = db.one("SELECT COUNT(*) AS n FROM teams WHERE class_id = ?", cls["id"])["n"]
        db.run("UPDATE teams SET class_id = NULL WHERE class_id = ?", cls["id"])
        db.run("DELETE FROM club_classes WHERE id = ?", cls["id"])
        flash(f"Removed the {cls['name']} class" + (f"; {n} team{'s' if n != 1 else ''} need{'' if n != 1 else 's'} another." if n else "."))
    return back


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
    db.update("clubs", "id = ?", [c["id"]], name=name, logo=logo)
    if f.get("regions_sent"):
        regions.set_club(c["id"], f.getlist("region"))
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
