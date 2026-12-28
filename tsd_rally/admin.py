"""Site administration: every account and every club (site admins only).

The master account (RALLY_ADMIN_EMAIL) is always a site admin and only it makes or removes site
admins. Site admins create clubs, make club admins and organizers, add accounts, and disable or
delete them. The master can't be demoted, disabled or deleted, and only the master can disable or
delete another site admin.
"""
import functools

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import activity
import auth
import clubs
import db
import kinds
import perms
import plans
import routeinfo

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.context_processor
def _site_version():
    """The site's version, for the Site admin pages' header."""
    import version
    return {"site_version": version.VERSION}

FILTERS = {"all": "All", "admins": "Site admins", "unverified": "Email not confirmed", "disabled": "Disabled"}


def site_admin_required(view):
    @functools.wraps(view)
    @auth.login_required
    def wrapped(*args, **kwargs):
        if not perms.is_site_admin(g.user):
            abort(404)
        return view(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------- users

def memberships(uid):
    return db.all("SELECT c.id, c.name, c.slug, m.role, m.status FROM club_members m JOIN clubs c ON c.id = m.club_id "
                  "WHERE m.user_id = ? ORDER BY c.name", uid)


@bp.route("/users")
@site_admin_required
def users():
    q, f = request.args.get("q", "").strip(), request.args.get("filter", "all")
    where, args = ["1 = 1"], []
    if q:
        where.append("(u.name LIKE ? OR u.email LIKE ?)")
        args += [f"%{q}%", f"%{q}%"]
    where.append({"admins": "u.is_site_admin = 1", "unverified": "u.email_verified_at IS NULL",
                  "disabled": "u.disabled_at IS NOT NULL"}.get(f, "1 = 1"))
    rows = db.all("SELECT u.*, (SELECT COUNT(*) FROM routes r WHERE r.owner_user_id = u.id AND r.event_id IS NULL) AS n_routes "
                  "FROM users u WHERE " + " AND ".join(where) + " ORDER BY u.name COLLATE NOCASE LIMIT 500", *args)
    people = []
    for u in rows:
        ms = memberships(u["id"])
        people.append(dict(u, master=auth.is_master(u), clubs=", ".join(
            f"{m['name']} ({'asked to join' if m['status'] == 'pending' else m['role']})" for m in ms) or "—"))
    sel = None
    if request.args.get("u", type=int):
        s = db.one("SELECT * FROM users WHERE id = ?", request.args.get("u", type=int))
        if s:
            sel = dict(s, master=auth.is_master(s), memberships=memberships(s["id"]),
                       n_routes=db.one("SELECT COUNT(*) AS n FROM routes WHERE owner_user_id = ? AND event_id IS NULL", s["id"])["n"])
    total = db.one("SELECT COUNT(*) AS n FROM users")["n"]
    return render_template("admin_users.html", people=people, sel=sel, q=q, f=f, FILTERS=FILTERS, total=total,
                           all_clubs=db.all("SELECT id, name FROM clubs WHERE personal_user_id IS NULL ORDER BY name"), ROLES=clubs.ROLES,
                           PLANS=plans.PLANS,
                           i_am_master=auth.is_master(g.user), adding=bool(request.args.get("add")))


@bp.route("/users/new", methods=["POST"])
@site_admin_required
def new_user():
    f = request.form
    email, name = f.get("email", "").strip(), f.get("name", "").strip()
    if not auth.EMAIL_RE.fullmatch(email):
        flash("Enter a valid email address.")
        return redirect(url_for("admin.users", add=1))
    if db.one("SELECT 1 FROM users WHERE email = ?", email):
        flash("That email already has an account. Find it in the list to change its clubs or role.")
        return redirect(url_for("admin.users", q=email))
    user = auth.create_invited_user(name, email)
    club = db.one("SELECT * FROM clubs WHERE id = ?", f.get("club_id", type=int)) if f.get("club_id") else None
    if club:
        clubs.add_member(club, user, f.get("club_role") if f.get("club_role") in clubs.ROLES else "member")
    if f.get("site_admin") and auth.is_master(g.user):
        db.update("users", "id = ?", [user["id"]], is_site_admin=1)
    problem = auth.send_invite(user, club["name"] if club else "CarRallys")
    flash(f"Created an account for {user['name']}. " +
          (f"We couldn't send their email: {problem}." if problem else "They've been emailed a link to choose their password."))
    return redirect(url_for("admin.users", u=user["id"]))


def _target(uid):
    u = db.one("SELECT * FROM users WHERE id = ?", uid)
    if u is None:
        abort(404)
    return u


@bp.route("/users/<int:uid>", methods=["POST"])
@site_admin_required
def user_action(uid):
    u = _target(uid)
    f = request.form
    action = f.get("action")
    back = redirect(url_for("admin.users", u=uid))
    master = auth.is_master(u)
    myself = u["id"] == g.user["id"]
    if action in ("disable", "delete", "site_role") and master:
        flash("The master account can't be changed here.")
        return back
    if action == "plan":                      # Free or Premium (plans.py); payments come later
        if f.get("plan") in plans.PLANS:
            # set by hand: a comped plan Stripe never changes (or back to Free)
            db.update("users", "id = ?", [uid], plan=f["plan"], plan_source="admin" if f["plan"] == "premium" else "")
            flash(f"{u['name']} is now on {plans.PLANS[f['plan']]}.")
        return back
    if action in ("disable", "delete") and myself:
        flash("You can't disable or delete your own account.")
        return back
    if action in ("disable", "delete") and u["is_site_admin"] and not auth.is_master(g.user):
        flash("Only the master account can disable or delete a site admin.")
        return back

    if action == "site_role":
        if not auth.is_master(g.user):
            flash("Only the master account can make or remove site admins.")
            return back
        on = f.get("site_role") == "admin"
        db.update("users", "id = ?", [uid], is_site_admin=1 if on else 0)
        flash(f"{u['name']} is {'now a site admin' if on else 'no longer a site admin'}.")
    elif action == "add_club":
        club = db.one("SELECT * FROM clubs WHERE id = ?", f.get("club_id", type=int))
        if club:
            clubs.add_member(club, u, f.get("role") if f.get("role") in clubs.ROLES else "member")
            flash(f"{u['name']} is in {club['name']}.")
    elif action == "club_role":
        cid, role = f.get("club_id", type=int), f.get("role")
        if role in clubs.ROLES:
            db.update("club_members", "club_id = ? AND user_id = ?", [cid, uid], role=role, status="active")
            flash("Club role changed.")
    elif action == "remove_club":
        db.run("DELETE FROM club_members WHERE club_id = ? AND user_id = ?", f.get("club_id", type=int), uid)
        flash("Removed from the club.")
    elif action == "reset":
        problem = auth.send_reset(u)
        flash(f"Couldn't send the reset link: {problem}." if problem else f"Sent a password reset link to {u['email']}.")
    elif action == "verify":
        db.update("users", "id = ?", [uid], email_verified_at=u["email_verified_at"] or db.now())
        flash(f"{u['email']} is marked as confirmed.")
    elif action == "disable":
        db.update("users", "id = ?", [uid], disabled_at=db.now())
        flash(f"{u['name']}'s account is disabled. They can't sign in.")
    elif action == "enable":
        db.update("users", "id = ?", [uid], disabled_at=None)
        flash(f"{u['name']}'s account is enabled again.")
    elif action == "delete":
        delete_user(u, f.get("routes", "me"))
        flash(f"Deleted the account {u['email']}.")
        return redirect(url_for("admin.users"))
    return back


def delete_user(u, routes):
    """Delete an account. Its routes go to the acting admin ('me'), to each route's club admin
    ('club'), or are deleted ('delete', for spam) unless an event uses them, in which case they
    go to the acting admin. Everything else they made keeps working without them."""
    uid, me = u["id"], g.user["id"]
    # events' own copies go with their events: the acting admin holds them
    db.run("UPDATE routes SET owner_user_id = ? WHERE owner_user_id = ? AND event_id IS NOT NULL", me, uid)
    for r in db.all("SELECT * FROM routes WHERE owner_user_id = ? AND event_id IS NULL", uid):
        used = db.one("SELECT 1 FROM events e JOIN route_versions v ON v.id = e.route_version_id WHERE v.route_id = ?",
                      r["id"])
        if routes == "delete" and not used:
            db.run("DELETE FROM access_requests WHERE target = 'route' AND target_id = ?", r["id"])
            db.run("UPDATE routes SET copied_from_id = NULL WHERE copied_from_id = ?", r["id"])
            db.run("DELETE FROM routes WHERE id = ?", r["id"])
            import routephoto
            routephoto.forget(r["photo"])
            continue
        new_owner = me
        if routes == "club" and r["owner_club_id"]:
            a = db.one("SELECT user_id FROM club_members WHERE club_id = ? AND role = 'admin' AND status = 'active' "
                       "AND user_id != ? ORDER BY joined_at", r["owner_club_id"], uid)
            new_owner = a["user_id"] if a else me
        db.update("routes", "id = ?", [r["id"]], owner_user_id=new_owner)
    if routes == "delete":
        db.run("DELETE FROM documents WHERE uploaded_by = ? AND id NOT IN "
               "(SELECT document_id FROM event_documents WHERE document_id IS NOT NULL)", uid)
    for table, col in (("route_versions", "created_by"), ("events", "created_by"), ("documents", "uploaded_by"),
                       ("route_editors", "granted_by"), ("access_requests", "decided_by"), ("clubs", "created_by")):
        db.run(f"UPDATE {table} SET {col} = NULL WHERE {col} = ?", uid)
    db.run("DELETE FROM users WHERE id = ?", uid)


# ---------------------------------------------------------------- routes

@bp.route("/routes")
@site_admin_required
def routes():
    """Every route, with filters, for bulk changes."""
    a = request.args
    where, args = ["r.event_id IS NULL"], []   # events' own copies are the events'
    if a.get("q", "").strip():
        where.append("(r.name LIKE ? OR r.author_name LIKE ?)")
        args += [f"%{a['q'].strip()}%"] * 2
    if a.get("owner", "").strip():
        where.append("(u.email LIKE ? OR u.name LIKE ?)")
        args += [f"%{a['owner'].strip()}%"] * 2
    if a.get("club") == "none":
        where.append("r.owner_club_id IS NULL")
    elif a.get("club", "").isdigit():
        where.append("r.owner_club_id = ?")
        args.append(int(a["club"]))
    if a.get("type") in routeinfo.KIND_LABELS:
        where.append("r.kind = ?")
        args.append(a["type"])
    if a.get("visibility") in ("private", "club", "public_after", "public"):
        where.append("r.visibility = ?")
        args.append(a["visibility"])
    if a.get("imported") == "1":
        where.append("r.source_ref IS NOT NULL")
    # activity.py: views, prints and copies over the last 90 days, and the score Featured routes rank by
    since = activity.today(-activity.WINDOW_DAYS)
    used = ", ".join(f"(SELECT COUNT(*) FROM route_activity a WHERE a.route_id = r.id AND a.action = '{x}' "
                     f"AND a.day >= ?) AS n_{x}" for x in activity.ACTIONS)
    score, score_args = activity.score_sql()
    order = (f"score DESC, r.name COLLATE NOCASE" if a.get("sort") == "used" else "r.name COLLATE NOCASE")
    rows = db.all(f"SELECT r.*, u.name AS owner_name, u.email AS owner_email, c.name AS club_name, "
                  f"{routeinfo.DISTANCE_SQL} AS eff_distance, {used}, {score} AS score, "
                  "(SELECT COUNT(*) FROM route_versions x WHERE x.route_id = r.id) AS n_versions "
                  "FROM routes r JOIN users u ON u.id = r.owner_user_id LEFT JOIN clubs c ON c.id = r.owner_club_id "
                  "JOIN route_versions v ON v.id = r.current_version_id WHERE " + " AND ".join(where) +
                  f" ORDER BY {order} LIMIT 1000", *[since] * len(activity.ACTIONS), *score_args, *args)
    from library import visibility_label
    rows = [dict(r, vis_label=visibility_label(r), kind_label=kinds.label(r["kind"])) for r in rows]
    all_clubs = db.all("SELECT id, name FROM clubs ORDER BY name")
    return render_template("admin_routes.html", rows=rows, a=a, all_clubs=all_clubs, kind_labels=routeinfo.KIND_LABELS, bulk_clubs=all_clubs,
                           bulk_back=request.full_path.rstrip("?"), total=db.one("SELECT COUNT(*) AS n FROM routes WHERE event_id IS NULL")["n"])


# ---------------------------------------------------------------- clubs

@bp.route("/clubs")
@site_admin_required
def club_list():
    rows = db.all(
        "SELECT c.*, (SELECT COUNT(*) FROM club_members m WHERE m.club_id = c.id AND m.status = 'active') AS n_members, "
        "(SELECT COUNT(*) FROM routes r WHERE r.owner_club_id = c.id AND r.event_id IS NULL) AS n_routes, "
        "(SELECT COUNT(*) FROM events e WHERE e.club_id = c.id) AS n_events, "
        "(SELECT group_concat(u.name, ', ') FROM club_members m JOIN users u ON u.id = m.user_id "
        " WHERE m.club_id = c.id AND m.role = 'admin' AND m.status = 'active') AS admins "
        "FROM clubs c WHERE c.personal_user_id IS NULL ORDER BY c.name")
    import seats
    rows = [dict(r, seats=seats.summary(r)) for r in rows]
    return render_template("admin_clubs.html", club_rows=rows, CLUB_PLANS=plans.CLUB_PLANS, levels=seats.levels(),
                           level_use={r["level"]: r["n"] for r in db.all(
                               "SELECT level, COUNT(*) AS n FROM clubs WHERE plan = 'club' AND personal_user_id IS NULL GROUP BY level")})


@bp.route("/clubs/seats", methods=["POST"])
@site_admin_required
def club_seats():
    """A Club account's level and add-on seats (set here until the site takes payments). Lowering them
    keeps everyone who has a seat; it only stops new ones past the limit."""
    import seats
    f = request.form
    club = db.one("SELECT * FROM clubs WHERE id = ? AND personal_user_id IS NULL", f.get("club_id", type=int))
    if club is None or not db.one("SELECT 1 FROM club_levels WHERE key = ?", f.get("level", "")):
        abort(404)
    extra = lambda k: max(0, min(999, f.get(k, type=int) or 0))
    db.update("clubs", "id = ?", [club["id"]], level=f["level"], extra_admins=extra("extra_admins"),
              extra_organizers=extra("extra_organizers"))
    s = seats.summary(db.one("SELECT * FROM clubs WHERE id = ?", club["id"]))
    msg = f"{club['name']}: {s['level']['name'] if s and s['level'] else f['level']} level." if s else f"{club['name']}: saved."
    over = [r for r in (s["rows"] if s else []) if r["over"]]
    if over:
        msg += " " + "; ".join(f"{r['used']} {r['name']}s for {r['limit']} seats" for r in over) + \
               ": everyone keeps their role, but no new ones until there's room."
    flash(msg)
    return redirect(url_for("admin.club_list") + f"#club-{club['id']}")


@bp.route("/clubs/levels", methods=["POST"])
@site_admin_required
def club_levels():
    """The Club account levels: save (name, seats, price note, order, offered or hidden), add, or delete an
    unused one. Blank seats mean unlimited. A hidden level isn't offered to the public; clubs are put on it
    here."""
    import re as _re
    f, action = request.form, request.form.get("action")
    seats_of = lambda k: None if not (f.get(k) or "").strip() else max(0, min(999, f.get(k, type=int) or 0))
    if action == "add":
        name = (f.get("name") or "").strip()[:40]
        key = _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30]
        if not name or not key:
            flash("Give the level a name.")
        elif db.one("SELECT 1 FROM club_levels WHERE key = ? OR name = ?", key, name):
            flash(f"There's already a {name} level.")
        else:
            top = db.one("SELECT COALESCE(MAX(sort), 0) AS s FROM club_levels")["s"]
            db.insert("club_levels", key=key, name=name, admins=seats_of("admins"), organizers=seats_of("organizers"),
                      price=(f.get("price") or "").strip()[:60], sort=top + 10, hidden=0 if f.get("offered") else 1)
            flash(f"Added the {name} level" + ("." if f.get("offered") else ", hidden: only site admins can put clubs on it."))
    elif action in ("save", "delete"):
        lv = db.one("SELECT * FROM club_levels WHERE key = ?", f.get("key", ""))
        if lv is None:
            abort(404)
        if action == "save":
            db.update("club_levels", "key = ?", [lv["key"]], name=(f.get("name") or lv["name"]).strip()[:40],
                      admins=seats_of("admins"), organizers=seats_of("organizers"), price=(f.get("price") or "").strip()[:60],
                      sort=f.get("sort", type=int) if (f.get("sort") or "").strip().lstrip("-").isdigit() else lv["sort"],
                      hidden=0 if f.get("offered") else 1)
            flash(f"Saved the {lv['name']} level.")
        elif db.one("SELECT 1 FROM clubs WHERE level = ?", lv["key"]):
            flash(f"Clubs are on the {lv['name']} level: move them to another level first.")
        elif db.one("SELECT COUNT(*) AS n FROM club_levels")["n"] <= 1:
            flash("Keep at least one level.")
        else:
            db.run("DELETE FROM club_levels WHERE key = ?", lv["key"])
            flash(f"Deleted the {lv['name']} level.")
    else:
        abort(400)
    return redirect(url_for("admin.club_list") + "#levels")


@bp.route("/clubs/plan", methods=["POST"])
@site_admin_required
def club_plan():
    """A club's plan: a Club account runs events; without one it has routes and members only."""
    club = db.one("SELECT * FROM clubs WHERE id = ? AND personal_user_id IS NULL", request.form.get("club_id", type=int))
    if club is None or request.form.get("plan") not in plans.CLUB_PLANS:
        abort(404)
    db.update("clubs", "id = ?", [club["id"]], plan=request.form["plan"],
              plan_source="admin" if request.form["plan"] == "club" else "")
    flash(f"{club['name']}: {plans.CLUB_PLANS[request.form['plan']]}.")
    return redirect(url_for("admin.club_list"))


@bp.route("/clubs/new", methods=["POST"])
@site_admin_required
def new_club():
    f = request.form
    name = f.get("name", "").strip()
    if not name:
        flash("Give the club a name.")
    elif db.one("SELECT 1 FROM clubs WHERE name = ?", name):
        flash("A club with that name already exists.")
    else:
        import regions
        cid = db.insert("clubs", name=name, slug=clubs.slugify(name), region="",
                        created_by=g.user["id"], created_at=db.now())
        regions.set_club(cid, f.getlist("region"))
        club = db.one("SELECT * FROM clubs WHERE id = ?", cid)
        msg = f"Created {name}."
        if f.get("admin_email", "").strip():
            msg += " " + clubs.invite_or_add(club, f.get("admin_name", ""), f["admin_email"], "admin")
        flash(msg)
    return redirect(url_for("admin.club_list"))


@bp.route("/clubs/admin", methods=["POST"])
@site_admin_required
def give_admin():
    club = db.one("SELECT * FROM clubs WHERE id = ?", request.form.get("club_id", type=int))
    if club is None:
        abort(404)
    flash(clubs.invite_or_add(club, request.form.get("name", ""), request.form.get("email", ""), "admin"))
    return redirect(url_for("admin.club_list"))


# ---------------------------------------------------------------- regions

@bp.route("/regions")
@site_admin_required
def region_list():
    """The regions routes are tagged with (regions.py): continent > country > region > subregion."""
    import regions
    open_id = request.args.get("open", type=int)
    opened = set(regions.ancestors(open_id)) | {open_id} if open_id in regions.nodes() else set()
    return render_template("admin_regions.html", tree=regions.tree(), counts=regions.route_counts(),
                           total=len(regions.flat()), LEVELS=regions.LEVELS, MAX_DEPTH=regions.MAX_DEPTH, opened=opened)


@bp.route("/regions", methods=["POST"])
@site_admin_required
def region_change():
    """action=add (parent_id, name), save (id, name, sort, box) or delete (id: with everything inside it,
    and its routes lose it)."""
    import regions
    f, action = request.form, request.form.get("action")
    ns = regions.nodes()
    back = None
    if action == "add":
        parent = ns.get(f.get("parent_id", type=int)) if f.get("parent_id") else None
        name = f.get("name", "").strip()
        if f.get("parent_id") and parent is None:
            abort(404)
        if not name:
            flash("Give the region a name.")
        elif parent and parent["level"] >= regions.MAX_DEPTH:
            flash(f"{parent['name']} is a {regions.LEVELS[-1].lower()}: regions go {regions.MAX_DEPTH} levels deep.")
        elif any(n["name"].lower() == name.lower() for n in (parent["children"] if parent else regions.tree())):
            flash(f"{name} is already there.")
        else:
            try:
                box = regions.parse_box(f.get("box", ""))
            except ValueError as e:
                flash(str(e))
                box = None
            siblings = parent["children"] if parent else regions.tree()
            sort = max([n["sort"] for n in siblings] or [0]) + 10
            rid = db.insert("regions", parent_id=parent["id"] if parent else None, name=name, sort=sort,
                            box=",".join(f"{x:g}" for x in box) if box else "", created_at=db.now())
            flash(f"Added {name}" + (f" in {parent['name']}." if parent else "."))
            back = rid
    elif action == "save":
        n = ns.get(f.get("id", type=int))
        if n is None:
            abort(404)
        name = f.get("name", "").strip() or n["name"]
        try:
            box = regions.parse_box(f.get("box", ""))
            values = {"name": name, "box": ",".join(f"{x:g}" for x in box) if box else ""}
        except ValueError as e:
            flash(f"{n['name']}: {e} The rest was saved.")
            values = {"name": name}
        if f.get("sort", "").strip().lstrip("-").isdigit():
            values["sort"] = int(f["sort"])
        db.update("regions", "id = ?", [n["id"]], **values)
        flash(f"Saved {name}.")
        back = n["id"]
    elif action == "delete":
        n = ns.get(f.get("id", type=int))
        if n is None:
            abort(404)
        inside = regions.within([n["id"]])
        k = db.one(f"SELECT COUNT(DISTINCT route_id) AS k FROM route_regions WHERE region_id IN "
                   f"({','.join('?' * len(inside))})", *inside)["k"]
        db.run("DELETE FROM regions WHERE id = ?", n["id"])          # what's inside it and its route links go too
        flash(f"Deleted {n['name']}" + (f" and the {len(inside) - 1} inside it" if len(inside) > 1 else "")
              + (f"; {k} course{'s' if k != 1 else ''} no longer list{'s' if k == 1 else ''} it." if k else "."))
        back = n["parent"]
    else:
        abort(400)
    regions.invalidate()
    return redirect(url_for("admin.region_list", open=back) + (f"#rg-{back}" if back else ""))
