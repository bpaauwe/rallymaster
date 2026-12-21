"""Share links: email a link that opens one route or event, read-only, to someone who doesn't have an
account (or can't otherwise see it). See docs/design/route-management.md, "Sharing a route or event".

- Each email sent makes its own link, so one person's link can be turned off without the others.
  "Make a link to copy" makes a link with no email, for pasting into a message of your own.
- Opening a link remembers it in the browser session, so the route page, the event's shared page
  and their downloads work for that browser until the link is turned off (perms.share_scopes).
- A route link opens the normal route page with every download, even while the route is private.
  An event link opens a read-only page with the event's print list, limited by the link's scope
  (events.SHARE_SCOPES), because event documents can include the rally master sheet.
"""
import re
import secrets
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, session, url_for

import auth
import db
import perms
import sheet

bp = Blueprint("share", __name__)

MAX_RECIPIENTS = 10        # addresses per send
DAILY_LIMIT = 50           # emails per person per day, so the site can't be used to send spam
SESSION_LIMIT = 30         # links remembered per browser session
EMAIL_RE = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+")


# ---------------------------------------------------------------- loading

def target(kind, tid):
    """(row, name, can_share) for a route or event, or 404."""
    if kind == "route":
        r = db.one("SELECT * FROM routes WHERE id = ?", tid)
        if r is None:
            abort(404)
        return r, r["name"], perms.can_share_route(r, g.user)
    if kind == "event":
        e = db.one("SELECT * FROM events WHERE id = ?", tid)
        if e is None:
            abort(404)
        return e, e["title"], perms.can_edit_event(e, g.user)
    abort(404)


def link_url(token):
    return url_for("share.open_link", token=token, _external=True)


def new_link(kind, tid, scope, email=None):
    token = secrets.token_urlsafe(18)
    lid = db.insert("share_links", token=token, kind=kind, target_id=tid, scope=scope, email=email,
                    created_by=g.user["id"], created_at=db.now())
    return lid, token


def sent_today(uid):
    since = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    return db.one("SELECT COUNT(*) AS n FROM share_links WHERE created_by = ? AND email IS NOT NULL "
                  "AND created_at >= ?", uid, since)["n"]


def parse_emails(text):
    """(addresses, bad) from a box of addresses separated by commas, semicolons, spaces or lines."""
    seen, good, bad = set(), [], []
    for part in re.split(r"[,;\s]+", text or ""):
        part = part.strip().strip("<>")
        if not part:
            continue
        if not EMAIL_RE.fullmatch(part):
            bad.append(part)
        elif part.lower() not in seen:
            seen.add(part.lower())
            good.append(part)
    return good, bad


# ---------------------------------------------------------------- the share page

@bp.route("/share/<kind>/<int:tid>", methods=["GET", "POST"])
@auth.login_required
def share_page(kind, tid):
    from events import SHARE_SCOPES
    row, name, can_share = target(kind, tid)
    if not can_share:
        abort(403)
    here = url_for("share.share_page", kind=kind, tid=tid)
    if request.method == "POST":
        f = request.form
        action = f.get("action")
        scope = f.get("scope") if kind == "event" and f.get("scope") in SHARE_SCOPES else (
            "entrant" if kind == "event" else "all")
        if action == "off":
            link = db.one("SELECT * FROM share_links WHERE id = ? AND kind = ? AND target_id = ?",
                          f.get("link_id", type=int), kind, tid)
            if link and not link["revoked_at"]:
                db.update("share_links", "id = ?", [link["id"]], revoked_at=db.now())
                flash(f"The link {'sent to ' + link['email'] if link['email'] else 'you copied'} is turned off.")
            return redirect(here + "#links")
        if action == "copy":
            lid, _token = new_link(kind, tid, scope)
            flash("Your link is ready below. Copy it and paste it into a message of your own.")
            return redirect(url_for("share.share_page", kind=kind, tid=tid, new=lid) + "#links")
        if action == "send":
            if not g.user["email_verified_at"]:
                flash("Confirm your email address before sharing by email. You can still make a link to copy.")
                return redirect(here)
            emails, bad = parse_emails(f.get("emails"))
            if bad:
                flash("These don't look like email addresses: " + ", ".join(bad[:5]) + ". Nothing was sent.")
                return redirect(here)
            if not emails:
                flash("Type at least one email address.")
                return redirect(here)
            if len(emails) > MAX_RECIPIENTS:
                flash(f"Send to at most {MAX_RECIPIENTS} addresses at a time. Nothing was sent.")
                return redirect(here)
            left = DAILY_LIMIT - sent_today(g.user["id"])
            if len(emails) > left:
                flash(f"You can share by email with {DAILY_LIMIT} addresses a day, and have {max(left, 0)} left today. "
                      "Nothing was sent. You can still make a link to copy.")
                return redirect(here)
            message = (f.get("message") or "").strip()[:2000]
            sent, failed = [], []
            for addr in emails:
                lid, token = new_link(kind, tid, scope, addr)
                problem = send_share_email(kind, row, name, scope, addr, link_url(token), message)
                if problem:
                    db.run("DELETE FROM share_links WHERE id = ?", lid)
                    failed.append(addr)
                else:
                    sent.append(addr)
            if sent:
                flash(f"Sent a link to {', '.join(sent)}.")
            if failed:
                flash(f"Could not send to {', '.join(failed)}: {problem}")
            return redirect(here + "#links")
        abort(400)

    links = db.all("SELECT s.*, u.name AS by_name FROM share_links s LEFT JOIN users u ON u.id = s.created_by "
                   "WHERE s.kind = ? AND s.target_id = ? ORDER BY s.revoked_at IS NOT NULL, s.created_at DESC, s.id DESC",
                   kind, tid)
    links = [dict(l, url=link_url(l["token"])) for l in links]
    is_public = kind == "route" and perms.is_public(row)
    back = (url_for("library.route_page", rid=tid) if kind == "route" else url_for("events.event", eid=tid))
    return render_template("share.html", kind=kind, row=row, name=name, links=links, scopes=SHARE_SCOPES,
                           new_id=request.args.get("new", type=int), is_public=is_public, back=back,
                           public_url=url_for("library.route_page", rid=tid, _external=True) if is_public else None,
                           max_recipients=MAX_RECIPIENTS, left=DAILY_LIMIT - sent_today(g.user["id"]))


def send_share_email(kind, row, name, scope, to, link, message):
    from events import SHARE_SCOPES
    """Plain wording on purpose: mail relays' spam filters (GoDaddy's rejected the first version)
    score "X shared Y with you" subjects and a Reply-To on another domain as phishing. The
    sharer's address is in the text instead; RALLY_MAIL_SHARE_REPLY_TO=1 adds the Reply-To back."""
    sender = g.user["name"]
    if kind == "route":
        what = f"the course {name}"
        opens = "The link opens the course page, where you can view the course and download its sheets."
    else:
        when = sheet.pretty_date(row["event_date"] or "")
        what = f"the event {name}" + (f" on {when}" if when else "")
        opens = f"The link opens the event page with: {SHARE_SCOPES[scope][0][0].lower() + SHARE_SCOPES[scope][0][1:]}."
    body = f"Hello,\n\n{sender} sent you {what} from CarRallys, the club's rally course site.\n\n"
    if message:
        body += f"Message from {sender}:\n{message}\n\n"
    body += (f"{link}\n\n{opens} You don't need an account.\n\n"
             f"To reply, write to {sender} at {g.user['email']}.\n")
    reply_to = g.user["email"] if current_app.config.get("MAIL_SHARE_REPLY_TO") else None
    return auth.send_mail(to, f"CarRallys: {name}", body, link, reply_to=reply_to)


@bp.route("/share/<kind>/<int:tid>/link", methods=["POST"])
def copy_link(kind, tid):
    """A link to copy or hand to the device's share sheet (the Share menu, static/share.js), as JSON.
    Reuses this person's own copied link for the route or event while it is on, so opening the menu
    again doesn't pile up links."""
    if g.user is None:
        abort(401)
    row, _name, can_share = target(kind, tid)
    if not can_share:
        abort(403)
    if kind == "route" and perms.is_public(row):
        return jsonify(url=url_for("library.route_page", rid=tid, _external=True), public=True)
    scope = "entrant" if kind == "event" else "all"
    link = db.one("SELECT token FROM share_links WHERE kind = ? AND target_id = ? AND created_by = ? AND email IS NULL "
                  "AND scope = ? AND revoked_at IS NULL ORDER BY id DESC LIMIT 1", kind, tid, g.user["id"], scope)
    token = link["token"] if link else new_link(kind, tid, scope)[1]
    return jsonify(url=link_url(token), public=False)


# ---------------------------------------------------------------- opening a link

@bp.route("/s/<token>")
def open_link(token):
    link = db.one("SELECT s.*, u.name AS by_name FROM share_links s LEFT JOIN users u ON u.id = s.created_by "
                  "WHERE s.token = ?", token)
    if link is None or link["revoked_at"]:
        return render_template("share_gone.html", turned_off=link is not None), 410 if link else 404
    db.run("UPDATE share_links SET open_count = open_count + 1, last_opened_at = ? WHERE id = ?", db.now(), link["id"])
    ids = [i for i in (session.get("shares") or []) if isinstance(i, int) and i != link["id"]]
    session["shares"] = (ids + [link["id"]])[-SESSION_LIMIT:]
    if link["by_name"] and not (g.user and g.user["id"] == link["created_by"]):
        flash(f"{link['by_name']} shared this {'course' if link['kind'] == 'route' else link['kind']} with you.")
    if link["kind"] == "route":
        return redirect(url_for("library.route_page", rid=link["target_id"]))
    return redirect(url_for("share.shared_event", eid=link["target_id"]))


@bp.route("/events/<int:eid>/shared")
def shared_event(eid):
    """The read-only event page that a share link opens."""
    import events
    e, kinds, resp = events.doc_event(eid)
    if resp:
        return resp
    events.ensure_docs(e)
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    route = events.route_for_version(e["route_version_id"])
    docs = []
    for d in events.edocs(eid):
        k = d["kind"]
        if not d["include"] or (kinds is not None and k not in kinds):
            continue
        if k == "general_instructions" and not d["document_id"]:
            continue
        if k == "info" and not (route["version_extra"] or "").strip():
            continue
        printable = k in events.SHEET_KINDS or (k == "cover" and not d["document_id"])
        docs.append({"kind": k, "label": events.doc_label(k, route["kind"]), "printable": printable})
    return render_template("event_shared.html", e=e, club=club, route=route, docs=docs,
                           logo=events.event_logo(e, club), pretty_date=sheet.pretty_date(e["event_date"] or ""),
                           route_visible=perms.can_view_route(db.one("SELECT * FROM routes WHERE id = ?", route["id"]), g.user),
                           preview=kinds is None)
