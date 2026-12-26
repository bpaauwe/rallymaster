"""The CarRallys Club Payment Services Agreement: its published versions, and each club's acceptance.

A club admin accepts the agreement on the club's Payments page (a statement, a link to the agreement, a
checkbox that must be ticked before Set up payments works) before the club takes money online.

Evidence of acceptance, kept for the California Uniform Electronic Transactions Act (Civil Code 1633.7: an
electronic record and signature have legal effect; 1633.9: the signature is attributable to the person whose
act it was, shown from the circumstances, including any security procedure). For each acceptance we keep:

- the exact statement shown beside the checkbox, and the exact agreement text (its version and SHA-256);
- who: the signed-in account (id, name and email as they were, whether its email was confirmed), and that
  it was a club admin of the club at that moment (the security procedure: a password sign-in to that
  account, and the club admin check);
- the club (id, name, slug as they were);
- when (UTC), from where (the network address the request came from, any X-Forwarded-For header as
  received) and with what (the browser's User-Agent), and the page it was accepted on;
- a SHA-256 of the whole record, so any later change would show.

Records are never changed or deleted: database triggers refuse it, and they don't point at accounts or clubs
with foreign keys (deleting either keeps the record, with the names as they were). Published versions are
never changed either: a change is a new version. The admin gets an email copy of what they accepted, with
the agreement attached, so they can keep it too (Civil Code 1633.8). Club admins and site admins can
download a record.
"""
import hashlib
import json

from flask import Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, url_for

import auth
import db
import perms

bp = Blueprint("agreements", __name__)

KIND = "club_payments"
TITLE = "CarRallys Club Payment Services Agreement"
# The words beside the checkbox (Bob's wording, Dec 26). Changing them changes what future acceptances record.
STATEMENT = ("I have read and agree to the CarRallys Club Payment Services Agreement. I confirm that I am "
             "authorized to accept these terms on behalf of this club and understand that the club is financially "
             "responsible for event refunds, chargebacks, and related costs. I authorize CarRallys to deduct its "
             "applicable service fees from payment transactions processed through Stripe Connect.")


def migrate(con):
    con.executescript("""
CREATE TABLE IF NOT EXISTS agreement_versions (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    version INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    body_sha256 TEXT NOT NULL,
    must_accept INTEGER NOT NULL DEFAULT 1,     -- clubs must accept this version before taking more payments
    published_at TEXT NOT NULL,
    published_by INTEGER,                       -- the site admin (no foreign key: kept if they're deleted)
    published_by_name TEXT NOT NULL DEFAULT '',
    UNIQUE (kind, version)
);
CREATE TABLE IF NOT EXISTS agreement_acceptances (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES agreement_versions(id),
    kind TEXT NOT NULL,
    version INTEGER NOT NULL,
    agreement_sha256 TEXT NOT NULL,
    statement TEXT NOT NULL,
    statement_sha256 TEXT NOT NULL,
    club_id INTEGER NOT NULL,                   -- no foreign keys: the record outlives the club or account
    club_name TEXT NOT NULL,
    club_slug TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    user_name TEXT NOT NULL,
    user_email TEXT NOT NULL,
    email_confirmed INTEGER NOT NULL DEFAULT 0,
    role TEXT NOT NULL,                         -- the account's role in the club then: admin
    accepted_at TEXT NOT NULL,                  -- UTC
    ip TEXT NOT NULL DEFAULT '',
    forwarded_for TEXT NOT NULL DEFAULT '',
    device TEXT NOT NULL DEFAULT '',
    page TEXT NOT NULL DEFAULT '',
    record_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_acceptances_club ON agreement_acceptances(club_id);
CREATE TRIGGER IF NOT EXISTS agreement_acceptances_keep BEFORE UPDATE ON agreement_acceptances
BEGIN SELECT RAISE(ABORT, 'agreement acceptances are permanent'); END;
CREATE TRIGGER IF NOT EXISTS agreement_acceptances_stay BEFORE DELETE ON agreement_acceptances
BEGIN SELECT RAISE(ABORT, 'agreement acceptances are permanent'); END;
CREATE TRIGGER IF NOT EXISTS agreement_versions_keep BEFORE UPDATE ON agreement_versions
BEGIN SELECT RAISE(ABORT, 'published agreements are permanent: publish a new version'); END;
CREATE TRIGGER IF NOT EXISTS agreement_versions_stay BEFORE DELETE ON agreement_versions
BEGIN SELECT RAISE(ABORT, 'published agreements are permanent'); END;
""")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def current(kind=KIND):
    return db.one("SELECT * FROM agreement_versions WHERE kind = ? ORDER BY version DESC LIMIT 1", kind)


def accepted(club, kind=KIND):
    """The club's latest acceptance that still counts: of a version at least as new as the newest one that
    clubs must accept. None if it has to accept (again)."""
    need = db.one("SELECT MAX(version) AS v FROM agreement_versions WHERE kind = ? AND must_accept = 1", kind)["v"]
    if need is None:
        return None
    return db.one("SELECT * FROM agreement_acceptances WHERE club_id = ? AND kind = ? AND version >= ? "
                  "ORDER BY id DESC LIMIT 1", club["id"], kind, need)


FIELDS = ("version_id", "kind", "version", "agreement_sha256", "statement", "statement_sha256", "club_id",
          "club_name", "club_slug", "user_id", "user_name", "user_email", "email_confirmed", "role", "accepted_at",
          "ip", "forwarded_for", "device", "page")


def record_hash(rec):
    return sha(json.dumps({k: rec[k] for k in FIELDS}, sort_keys=True, ensure_ascii=False))


def accept(club, user, version):
    """Record that `user`, a club admin, accepted `version` for `club`, and email them a copy."""
    rec = {"version_id": version["id"], "kind": version["kind"], "version": version["version"],
           "agreement_sha256": version["body_sha256"], "statement": STATEMENT, "statement_sha256": sha(STATEMENT),
           "club_id": club["id"], "club_name": club["name"], "club_slug": club["slug"],
           "user_id": user["id"], "user_name": user["name"], "user_email": user["email"],
           "email_confirmed": 1 if user["email_verified_at"] else 0, "role": "admin", "accepted_at": db.now(),
           "ip": (request.remote_addr or "")[:60], "forwarded_for": (request.headers.get("X-Forwarded-For") or "")[:200],
           "device": (request.headers.get("User-Agent") or "")[:400], "page": request.url[:300]}
    rec["record_sha256"] = record_hash(rec)
    rid = db.insert("agreement_acceptances", **rec)
    row = db.one("SELECT * FROM agreement_acceptances WHERE id = ?", rid)
    auth.send_mail(user["email"], f"{club['name']}: you accepted the {version['title']}",
                   record_text(row, version) + "\n\nThe agreement you accepted is attached. Keep this email for your "
                   "records.\n\nCarRallys",
                   attachments=[(f"carrallys-club-payments-agreement-v{version['version']}.txt",
                                 version_text(version).encode("utf-8"), "text/plain")])
    return row


def version_text(v):
    return f"{v['title']}\nVersion {v['version']}, published {v['published_at']} UTC\n\n{v['body']}\n"


def record_text(r, v=None):
    v = v or db.one("SELECT * FROM agreement_versions WHERE id = ?", r["version_id"])
    ok = record_hash(r) == r["record_sha256"]
    return "\n".join([
        f"Acceptance of the {v['title']}, version {r['version']}",
        "",
        f"Club: {r['club_name']} (club {r['club_id']}, /clubs/{r['club_slug']})",
        f"Accepted by: {r['user_name']} <{r['user_email']}> (account {r['user_id']}, "
        f"email {'confirmed' if r['email_confirmed'] else 'not confirmed'}), signed in to CarRallys, "
        f"a club {r['role']} of the club at the time",
        f"When: {r['accepted_at']} UTC",
        f"From: network address {r['ip'] or 'unknown'}" + (f", X-Forwarded-For {r['forwarded_for']}" if r["forwarded_for"] else ""),
        f"Browser: {r['device'] or 'unknown'}",
        f"Page: {r['page']}",
        "",
        "They ticked the box beside these words, then pressed Set up payments:",
        f"  \"{r['statement']}\"",
        f"  (SHA-256 {r['statement_sha256']})",
        "",
        f"The agreement, version {r['version']}: SHA-256 {r['agreement_sha256']}"
        + ("" if v["body_sha256"] == r["agreement_sha256"] else " (DOESN'T MATCH the stored version)"),
        f"This record: SHA-256 {r['record_sha256']}" + ("" if ok else " (DOESN'T MATCH: the record has changed)"),
    ])


# ---------------------------------------------------------------- pages

@bp.route("/legal/club-payments-agreement")
def show():
    """The agreement, for anyone: the current version, or ?v=N for an earlier one."""
    v = request.args.get("v", type=int)
    row = (db.one("SELECT * FROM agreement_versions WHERE kind = ? AND version = ?", KIND, v) if v else current())
    if row is None:
        abort(404)
    if request.args.get("format") == "text":
        return Response(version_text(row), mimetype="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="carrallys-club-payments-agreement-v{row["version"]}.txt"'})
    import registration
    versions = db.all("SELECT version, published_at FROM agreement_versions WHERE kind = ? ORDER BY version DESC", KIND)
    return render_template("agreement.html", v=row, body=registration.about_html(row["body"]), versions=versions,
                           latest=current())


@bp.route("/clubs/<slug>/payments/agreement/<int:aid>.txt")
@auth.login_required
def record(slug, aid):
    """An acceptance record, as text (club admins of the club, site admins)."""
    r = db.one("SELECT * FROM agreement_acceptances WHERE id = ? AND club_slug = ?", aid, slug)
    if r is None:
        abort(404)
    club = db.one("SELECT * FROM clubs WHERE id = ?", r["club_id"])
    if not perms.is_site_admin(g.user) and not (club and perms.is_club_admin(g.user, club["id"])):
        abort(404)
    return Response(record_text(r) + "\n", mimetype="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="agreement-acceptance-{aid}.txt"'})


@bp.route("/admin/agreements", methods=["GET", "POST"])
@auth.login_required
def admin_page():
    """Site admins publish the agreement's text (each change a new version) and see every acceptance."""
    if not perms.is_site_admin(g.user):
        abort(404)
    if request.method == "POST":
        title = (request.form.get("title") or TITLE).strip()[:200]
        body = (request.form.get("body") or "").replace("\r\n", "\n").strip()
        if len(body) < 50:
            flash("Paste the whole agreement: that's too short to be it.")
        elif request.form.get("confirm") != "1":
            flash("Tick the box to confirm this is the agreement clubs will accept.")
        else:
            last = current()
            if last and last["body"] == body and last["title"] == title:
                flash("That's the same as the current version: nothing published.")
            else:
                n = (last["version"] if last else 0) + 1
                db.insert("agreement_versions", kind=KIND, version=n, title=title, body=body, body_sha256=sha(body),
                          must_accept=0 if (last and request.form.get("must_accept") != "1") else 1,
                          published_at=db.now(), published_by=g.user["id"], published_by_name=g.user["name"])
                flash(f"Version {n} published." + (" Clubs must accept it before taking more payments."
                                                    if not last or request.form.get("must_accept") == "1" else ""))
        return redirect(url_for("agreements.admin_page"))
    import admin
    return render_template("admin_agreements.html", nav="admin", latest=current(), title=TITLE,
                           versions=db.all("SELECT * FROM agreement_versions WHERE kind = ? ORDER BY version DESC", KIND),
                           acceptances=db.all("SELECT * FROM agreement_acceptances WHERE kind = ? ORDER BY id DESC LIMIT 200", KIND),
                           **admin._site_version())
