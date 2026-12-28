"""Accounts: sign up, sign in and out, email confirmation and password reset.

Also the pieces every page uses: g.user (the signed-in user, or None), login_required, and a
CSRF token that every form posting to these pages must carry.

Email goes out through SMTP when RALLY_MAIL_SERVER is set (see app.py for the settings).
Without it, messages are written to the log, and in debug mode the link is also shown on the
page, so a local copy of the app can be used without a mail server.
"""
import functools
import hmac
import re
import secrets
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from urllib.parse import urlparse

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   session, url_for)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

import db

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MIN_PASSWORD = 8
VERIFY_MAX_AGE = 7 * 24 * 3600
RESET_MAX_AGE = 2 * 3600
# Pages that only turn posted route text into a sheet: they change nothing, and the forms that
# post to them (including ones without an account) carry no token.
# run.mark, run.answer and run.fixes take JSON from a phone's offline queue, possibly long after the
# page was loaded; each accepts only an application/json body, which a form on another site can't send (run.py).
CSRF_EXEMPT = {"payments.webhook", "payments.webhook_thin", "generate", "pdf", "export_csv", "library.print_map", "library.paper_sheet", "library.paper_pdf", "run.mark", "run.answer", "run.fixes", "run.trail_start", "run.trail_found",
               "run.trail_lost", "run.trail_help", "tsd_live.phone_out", "tsd_live.phone_times", "tsd_live.phone_start", "tsd_live.phone_restart"}   # JSON only: no other site can send it


# ---------------------------------------------------------------- every request

def load_user():
    uid = session.get("uid")
    g.user = db.one("SELECT * FROM users WHERE id = ?", uid) if uid else None
    if uid and (g.user is None or g.user["disabled_at"]):
        session.pop("uid", None)
        g.user = None


def is_master(user):
    """The master account: the one named by RALLY_ADMIN_EMAIL. Only it makes site admins."""
    master = current_app.config.get("ADMIN_EMAIL") or ""
    return bool(user) and bool(master) and user["email"].lower() == master.lower()


def bootstrap_master(app):
    """Make sure the account named by RALLY_ADMIN_EMAIL exists and is a site admin. A new account
    gets the password in RALLY_ADMIN_PASSWORD; an existing account keeps its own password."""
    email = (app.config.get("ADMIN_EMAIL") or "").strip()
    if not email:
        return
    with app.app_context():
        user = db.one("SELECT * FROM users WHERE email = ?", email)
        if user:
            db.update("users", "id = ?", [user["id"]], is_site_admin=1, disabled_at=None)
        else:
            pw = app.config.get("ADMIN_PASSWORD") or ""
            if len(pw) < MIN_PASSWORD:
                app.logger.error("RALLY_ADMIN_EMAIL is set but there is no account with that email, and "
                                 "RALLY_ADMIN_PASSWORD is missing or shorter than %d characters, so the master "
                                 "account was not created.", MIN_PASSWORD)
            else:
                db.insert("users", email=email, name=app.config.get("ADMIN_NAME") or "Site admin",
                          password_hash=generate_password_hash(pw), email_verified_at=db.now(),
                          is_site_admin=1, created_at=db.now())
                app.logger.warning("Created the master account %s. Remove RALLY_ADMIN_PASSWORD from the settings; "
                                   "it is not used again.", email)
        db.close()


def create_invited_user(name, email):
    """A new account with an unusable password, for someone added by an admin. Returns its row;
    send_invite() emails them a link to choose a password."""
    uid = db.insert("users", email=email, name=name or email.split("@")[0],
                    password_hash=generate_password_hash(secrets.token_urlsafe(32)), created_at=db.now())
    return db.one("SELECT * FROM users WHERE id = ?", uid)


def send_invite(user, where):
    """Email a link to choose a password (it also confirms the address). `where` says who added
    them, e.g. 'Example SCC'."""
    token = _serializer("invite").dumps({"uid": user["id"], "ph": user["password_hash"][-16:]})
    link = url_for("auth.welcome", token=token, _external=True)
    return send_mail(user["email"], "You have a CarRallys account",
                     f"Hello {user['name']},\n\nAn account on CarRallys was made for you ({where}). "
                     f"To choose your password and sign in, open:\n\n{link}\n\nThe link works for 7 days. "
                     "After that, use \"Forgot password\" on the sign-in page.\n", link)


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def check_csrf():
    if request.method != "POST" or request.endpoint in CSRF_EXEMPT:
        return
    sent = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")   # the header: JSON posts
    if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
        abort(400, "This form has expired. Go back, reload the page and try again.")


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Sign in to continue.")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def safe_next(target):
    """Only redirect to a path on this site."""
    if not target:
        return None
    u = urlparse(target)
    if u.scheme or u.netloc or not target.startswith("/") or target.startswith("//"):
        return None
    return target


# ---------------------------------------------------------------- email

def mail_route():
    """Where email goes, for messages: 'smtp.example.com:587', or None if no server is set."""
    cfg = current_app.config
    return f"{cfg['MAIL_SERVER']}:{cfg['MAIL_PORT']}" if cfg.get("MAIL_SERVER") else None


def send_mail(to, subject, body, link=None, reply_to=None, attachments=None):
    """Send an email (SMTP if configured). Returns None when it was sent (or logged, with no mail
    server set), or a short description of what went wrong. The last messages are kept in
    app.extensions['outbox'] so tests can read them. attachments: [(filename, bytes, 'type/subtype')]."""
    cfg = current_app.config
    outbox = current_app.extensions.setdefault("outbox", [])
    outbox.append({"to": to, "subject": subject, "body": body, "reply_to": reply_to,
                   "attachments": [a[0] for a in attachments or []]})
    del outbox[:-50]
    if cfg.get("MAIL_SERVER"):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = cfg["MAIL_FROM"], to, subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=parseaddr(cfg["MAIL_FROM"])[1].rpartition("@")[2] or None)
        if reply_to:
            msg["Reply-To"] = reply_to
        msg.set_content(body)
        for name, data, mime in attachments or []:
            maintype, _, subtype = mime.partition("/")
            msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
        try:
            with smtplib.SMTP(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=20) as s:
                if cfg.get("MAIL_TLS"):
                    s.starttls()
                if cfg.get("MAIL_USERNAME"):
                    s.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
                s.send_message(msg)
            return None
        except (OSError, smtplib.SMTPException) as e:
            reason = getattr(e, "strerror", None) or str(e) or type(e).__name__
            current_app.logger.error("Could not send email to %s through %s: %r", to, mail_route(), e)
            return f"{reason} (mail server {mail_route()})"
    current_app.logger.warning("No mail server set (RALLY_MAIL_SERVER); email to %s: %s\n%s", to, subject, body)
    if current_app.debug and link:
        flash(f"No mail server is set up, so here is the link from the email: {link}")
    return None


def _serializer(salt):
    return URLSafeTimedSerializer(current_app.secret_key, salt=salt)


def send_verification(user):
    token = _serializer("verify").dumps({"uid": user["id"], "email": user["email"]})
    link = url_for("auth.verify", token=token, _external=True)
    return send_mail(user["email"], "Confirm your email for CarRallys",
              f"Hello {user['name']},\n\nConfirm your email address so you can make courses public:\n\n"
              f"{link}\n\nThe link works for 7 days.\n", link)


def send_reset(user):
    token = _serializer("reset").dumps({"uid": user["id"], "ph": user["password_hash"][-16:]})
    link = url_for("auth.reset", token=token, _external=True)
    return send_mail(user["email"], "Reset your CarRallys password",
              f"Hello {user['name']},\n\nSomeone asked to reset the password for this email address. "
              f"To choose a new password, open:\n\n{link}\n\nThe link works for 2 hours. "
              "If you didn't ask for this, ignore this email.\n", link)


# ---------------------------------------------------------------- pages

def _sign_in(user, remember=False):
    session.clear()
    session["uid"] = user["id"]
    session.permanent = bool(remember)


@bp.route("/login", methods=["GET", "POST"])
def login():
    nxt = safe_next(request.values.get("next"))
    if request.method == "POST":
        import throttle
        email = request.form.get("email", "").strip()
        ip = throttle.client_ip()
        wait = throttle.locked_seconds(email, ip)
        if wait:
            flash(throttle.lock_message(wait))
            return render_template("auth/login.html", tab="signin", form=request.form, next=nxt), 429
        user = db.one("SELECT * FROM users WHERE email = ?", email)
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            throttle.clear_ip(ip)
            if user["disabled_at"]:
                flash("This account is disabled. Contact the site's administrator.")
                return render_template("auth/login.html", tab="signin", form=request.form, next=nxt), 403
            db.update("users", "id = ?", [user["id"]], last_login_at=db.now())
            _sign_in(user, request.form.get("remember"))
            if not user["email_verified_at"]:
                flash("Your email address isn't confirmed yet. Use the link in the email we sent, "
                      "or send it again from the notice at the top of the page.")
            return redirect(nxt or url_for("events.dashboard"))
        throttle.record_failure(email, ip)
        flash("That email and password don't match an account.")
        return render_template("auth/login.html", tab="signin", form=request.form, next=nxt), 401
    return render_template("auth/login.html", next=nxt,
                           tab=request.args.get("tab") or ("signup" if request.args.get("plan") else "signin"),
                           form={k: request.args[k] for k in ("plan", "level") if k in request.args})


def _names(clubs):
    names = [c["name"] for c in clubs]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


@bp.route("/signup", methods=["POST"])
def signup():
    f = request.form
    name, email, password = f.get("name", "").strip(), f.get("email", "").strip(), f.get("password", "")
    problems = []
    if not name:
        problems.append("Enter your name.")
    if not EMAIL_RE.fullmatch(email):
        problems.append("Enter a valid email address.")
    elif db.one("SELECT 1 FROM users WHERE email = ?", email):
        problems.append("That email already has an account. Sign in, or reset the password.")
    if len(password) < MIN_PASSWORD:
        problems.append(f"Use a password of at least {MIN_PASSWORD} characters.")
    if not f.get("terms"):
        problems.append("Tick the box to agree that courses you make public can be copied by others.")
    import checkout
    plan, level = checkout.choice(f)
    if plan == "club" and level is None:
        problems.append("Choose a level for the Club account.")
    wanted = list(dict.fromkeys(n.strip() for n in f.getlist("club") if n.strip()))
    joining = []
    for n in wanted:
        c = db.one("SELECT * FROM clubs WHERE name = ? AND personal_user_id IS NULL", n)
        if c is None:
            problems.append(f"No club is called {n}. Choose from the list, or join a club later.")
        else:
            joining.append(c)
    if problems:
        for p in problems:
            flash(p)
        return render_template("auth/login.html", tab="signup", form=f, next=safe_next(f.get("next"))), 400
    uid = db.insert("users", email=email, name=name, password_hash=generate_password_hash(password),
                    created_at=db.now())
    for c in joining:
        db.insert("club_members", club_id=c["id"], user_id=uid, role="member", status="pending",
                  joined_at=db.now())
    user = db.one("SELECT * FROM users WHERE id = ?", uid)
    _sign_in(user)
    problem = send_verification(user)
    flash(("Welcome! We've sent you an email to confirm your address." if not problem else
           f"Welcome! We couldn't send the email to confirm your address: {problem}. "
           "You can send it again from the notice at the top of the page.") +
          (f" {_names(joining)}'s admins will see your request to join." if len(joining) == 1 else
           f" The admins of {_names(joining)} will see your requests to join." if joining else ""))
    if plan in checkout.PAID:            # no payments yet: the checkout page says so; the account is Free
        return redirect(checkout.url(plan, level["key"] if level else None, safe_next(f.get("next"))))
    return redirect(safe_next(f.get("next")) or url_for("events.dashboard"))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You're signed out.")
    return redirect(url_for("library.index"))


@bp.route("/verify/<token>")
def verify(token):
    try:
        data = _serializer("verify").loads(token, max_age=VERIFY_MAX_AGE)
    except SignatureExpired:
        flash("That confirmation link has expired. Sign in and ask for a new one.")
        return redirect(url_for("auth.login"))
    except BadSignature:
        abort(404)
    user = db.one("SELECT * FROM users WHERE id = ? AND email = ?", data["uid"], data["email"])
    if user is None:
        abort(404)
    if not user["email_verified_at"]:
        db.update("users", "id = ?", [user["id"]], email_verified_at=db.now())
    flash("Your email address is confirmed.")
    return redirect(url_for("events.dashboard") if g.user else url_for("auth.login"))


@bp.route("/verify", methods=["POST"])
@login_required
def resend_verification():
    if g.user["email_verified_at"]:
        flash("Your email address is already confirmed.")
    else:
        problem = send_verification(g.user)
        if problem:
            flash(f"We couldn't send the confirmation email: {problem}. Ask the site's administrator "
                  "to check the email settings (RALLY_MAIL_*).")
        else:
            flash(f"We've sent a new confirmation email to {g.user['email']}. It can take a few minutes; "
                  "check your spam folder too.")
    return redirect(safe_next(request.form.get("next")) or url_for("events.dashboard"))


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        user = db.one("SELECT * FROM users WHERE email = ?", request.form.get("email", "").strip())
        if user:
            send_reset(user)
        flash("If that email address has an account, we've sent it a link to reset the password.")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")


@bp.route("/welcome/<token>", methods=["GET", "POST"])
def welcome(token):
    """An invited user chooses their first password."""
    return reset(token, salt="invite", max_age=VERIFY_MAX_AGE)


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token, salt="reset", max_age=RESET_MAX_AGE):
    welcome = salt == "invite"
    try:
        data = _serializer(salt).loads(token, max_age=max_age)
    except SignatureExpired:
        flash("That reset link has expired. Ask for a new one.")
        return redirect(url_for("auth.forgot"))
    except BadSignature:
        abort(404)
    user = db.one("SELECT * FROM users WHERE id = ?", data["uid"])
    if user is None or user["password_hash"][-16:] != data["ph"]:   # already used
        flash("That reset link has already been used. Ask for a new one if you need it.")
        return redirect(url_for("auth.forgot"))
    if request.method == "POST":
        pw = request.form.get("password", "")
        if len(pw) < MIN_PASSWORD:
            flash(f"Use a password of at least {MIN_PASSWORD} characters.")
            return render_template("auth/reset.html", welcome=welcome), 400
        if user["disabled_at"]:
            flash("This account is disabled. Contact the site's administrator.")
            return redirect(url_for("auth.login"))
        db.update("users", "id = ?", [user["id"]], password_hash=generate_password_hash(pw),
                  email_verified_at=user["email_verified_at"] or db.now(),   # the link proves the address
                  last_login_at=db.now())
        _sign_in(db.one("SELECT * FROM users WHERE id = ?", user["id"]))
        flash("Welcome! Your password is set and you're signed in." if welcome
              else "Your password is changed and you're signed in.")
        return redirect(url_for("events.dashboard"))
    return render_template("auth/reset.html", welcome=welcome)
