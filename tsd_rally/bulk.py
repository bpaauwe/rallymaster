"""Bulk actions on routes, from the dashboard's My routes table and the site admin Routes page.

Each route is checked on its own, with the same rules as changing it one at a time; routes that
can't be changed are skipped and listed with the reason.

    club        set (or remove) the owning club     you must be in the club (site admins: any club)
    visibility  private | club | public_after | public
    kind        change the route type               a new version, the text converted as Copy as…
                                                    does; not for routes an event uses
    delete      delete the routes                   not routes an event uses
    owner       give the routes to another account  site admins only
"""
from datetime import date

from flask import Blueprint, flash, g, redirect, request, url_for

import auth
import convert
import db
import kinds
import perms
import plans
import positions
import routeinfo
import stopstore

bp = Blueprint("bulk", __name__)

ACTIONS = {"regions": "Set regions", "club": "Set the owning club", "visibility": "Set who can see them", "kind": "Change the course type",
           "delete": "Delete", "owner": "Give them to another owner"}


def used_by_event(rid):
    return db.one("SELECT 1 FROM events e JOIN route_versions v ON v.id = e.route_version_id WHERE v.route_id = ?",
                  rid) is not None


def delete_one(rid):
    import routephoto
    photo = (db.one("SELECT photo FROM routes WHERE id = ?", rid) or {"photo": None})["photo"]
    db.run("DELETE FROM access_requests WHERE target = 'route' AND target_id = ?", rid)
    db.run("UPDATE routes SET copied_from_id = NULL WHERE copied_from_id = ?", rid)
    db.run("DELETE FROM routes WHERE id = ?", rid)
    routephoto.forget(photo)


def change_kind(r, kind):
    """A new version of the route as the new type. The text is converted the same way as Copy as…
    (convert.py): fields move to the new type's columns (a group drive label lands in the TSD
    general column), and anything the new type can't hold is rewritten or dropped. The version
    note says what changed; the previous version stays in the route's history."""
    v = db.one("SELECT * FROM route_versions WHERE id = ?", r["current_version_id"])
    body, changes = convert.convert(routeinfo.body(v["text"]), r["kind"], kind)
    changes += convert.stop_changes([s["kind"] for s in stopstore.rows(v["id"])], kind)
    text = routeinfo.compose(kind, r["name"], body)
    number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", r["id"])["n"] + 1
    stamp = db.now()
    vid = db.insert("route_versions", route_id=r["id"], number=number, text=text, extra_info=v["extra_info"],
                    note=" ".join([f"Course type changed to {routeinfo.KIND_LABELS[kind]}."] + changes),
                    created_by=g.user["id"],
                    created_at=stamp, **routeinfo.stats(kind, text))
    positions.copy_forward(v["id"], vid, convert.stop_kind_map(r["kind"], kind))
    db.update("routes", "id = ?", [r["id"]], kind=kind, current_version_id=vid, updated_at=stamp)
    return problems(kind, text)


def problems(kind, text):
    """How many lines the sheets would report as problems with this route type."""
    import drive
    import tsd
    body = tsd.extract_header(text)[1]
    _, errors = drive.parse_input(body, kind) if kinds.is_drive_layout(kind) else tsd.parse_input(body)
    return len(errors)


@bp.route("/routes/bulk", methods=["POST"])
@auth.login_required
def bulk():
    f = request.form
    back = auth.safe_next(f.get("back")) or url_for("events.dashboard")
    ids = sorted({int(x) for x in f.getlist("route_ids") if x.isdigit()})
    action = f.get("action")
    if not ids:
        flash("Tick one or more courses first.")
        return redirect(back)
    if action not in ACTIONS:
        flash("Choose what to do with the ticked courses.")
        return redirect(back)
    site_admin = perms.is_site_admin(g.user)
    if action == "owner" and not site_admin:
        flash("Only site admins can give courses to another owner.")
        return redirect(back)

    # What to set, checked once
    club = new_owner = None
    if action == "club" and f.get("club_id"):
        club = db.one("SELECT * FROM clubs WHERE id = ?", f.get("club_id", type=int))
        if club is None or not (site_admin or perms.club_role(g.user, club["id"])):
            flash("You can only give courses to a club you belong to.")
            return redirect(back)
    vis = f.get("visibility")
    public_after = None
    if action == "visibility":
        if vis not in ("private", "public_after", "public"):
            flash("Choose who can see the courses.")
            return redirect(back)
        if vis in ("public", "public_after") and not g.user["email_verified_at"]:
            flash("Confirm your email address before making courses public.")
            return redirect(back)
        if vis == "public_after":
            try:
                public_after = date.fromisoformat(f.get("public_after", "")).isoformat()
            except ValueError:
                flash("Give the date the courses become public.")
                return redirect(back)
    kind = f.get("kind")
    if action == "kind" and kind not in routeinfo.KIND_LABELS:
        flash("Choose the new course type.")
        return redirect(back)
    region_ids, region_mode = [], f.get("region_mode", "add")
    if action == "regions":
        import regions
        region_ids = regions.ids_from(f.getlist("region"))
        if region_mode not in ("add", "replace", "remove"):
            region_mode = "add"
        if not region_ids and region_mode != "replace":
            flash("Choose the regions to " + ("add." if region_mode == "add" else "take off."))
            return redirect(back)
    if action == "owner":
        new_owner = db.one("SELECT * FROM users WHERE email = ?", f.get("owner_email", "").strip())
        if new_owner is None:
            flash("No account has that email address.")
            return redirect(back)

    done, skipped, to_check = [], [], 0
    for rid in ids:
        r = db.one("SELECT * FROM routes WHERE id = ?", rid)
        if r is None:
            continue
        name = r["name"]
        if action == "regions":           # like Route details: the route's editors
            if not perms.can_edit_route(r, g.user):
                skipped.append((name, "you can't edit it"))
                continue
            have = [x["id"] for x in regions.of_route(rid)]
            if region_mode == "replace":
                new = region_ids
            elif region_mode == "add":
                new = have + region_ids
            else:                         # remove the regions chosen, and anything inside them
                gone = regions.within(region_ids)
                new = [i for i in have if i not in gone]
            if sorted(regions.clean(new)) == sorted(have):
                skipped.append((name, "its regions already are that"))
                continue
            regions.set_route(rid, new)
            db.update("routes", "id = ?", [rid], updated_at=db.now())
            done.append(name)
            continue
        if not perms.can_manage_route(r, g.user):
            skipped.append((name, "you can't change who owns or sees it"))
            continue
        if action == "club":
            values = {"owner_club_id": club["id"] if club else None}
            if club is None and r["visibility"] == "club":
                values["visibility"] = "private"          # no club left to share it with
            db.update("routes", "id = ?", [rid], **values)
        elif action == "visibility":
            if vis == "club" and not r["owner_club_id"]:
                skipped.append((name, "it has no owning club"))
                continue
            db.update("routes", "id = ?", [rid], visibility=vis, public_after=public_after)
        elif action == "kind":
            if r["kind"] == kind:
                skipped.append((name, f"it is already a {routeinfo.KIND_LABELS[kind]}"))
                continue
            if used_by_event(rid):
                skipped.append((name, "an event uses it: use Change course type on the event's page"))
                continue
            if not plans.can_create_kind(g.user, kind):
                skipped.append((name, f"a {routeinfo.KIND_LABELS[kind]} needs Premium"))
                continue
            if change_kind(r, kind):
                to_check += 1
        elif action == "delete":
            if used_by_event(rid):
                skipped.append((name, "an event uses it"))
                continue
            delete_one(rid)
        elif action == "owner":
            db.update("routes", "id = ?", [rid], owner_user_id=new_owner["id"])
            db.run("DELETE FROM route_editors WHERE route_id = ? AND user_id = ?", rid, new_owner["id"])
        done.append(name)

    one = len(done) == 1
    are, have, their = ("is", "has", "its") if one else ("are", "have", "their")
    what = {"regions": f"{have} {their} regions " + {"add": "added to", "replace": "set", "remove": "taken off"}.get(region_mode, "set"),
            "club": f"now belong{'s' if one else ''} to {club['name']}" if club else f"no longer belong{'s' if one else ''} to a club",
            "visibility": f"{have} {their} visibility set", "delete": f"{'was' if one else 'were'} deleted",
            "kind": f"{are} now {'a ' if one else ''}{routeinfo.KIND_LABELS.get(kind, '')}{'' if one else ' courses'}",
            "owner": f"now belong{'s' if one else ''} to {new_owner['name'] if new_owner else ''}"}[action]
    if done:
        msg = f"{len(done)} course{'s' if len(done) != 1 else ''} {what}"
        if action == "kind":
            msg += (" (saved as a new version with the text converted, as Copy as… does; each version's note "
                    "says what changed, and the previous one is in the course's history)")
            if to_check:
                msg += f". {to_check} of them have lines the new type can't read; open them in the editor to check"
        flash(msg + ".")
    if skipped:
        flash(f"Skipped {len(skipped)}: " + "; ".join(f"{n} ({why})" for n, why in skipped[:15])
              + (f"; and {len(skipped) - 15} more" if len(skipped) > 15 else "") + ".")
    return redirect(back)
