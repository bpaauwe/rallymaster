"""Profile pictures, and the My account page where a member changes theirs and their name.

The picture is cropped square from the middle, made 256 px across and saved as a JPEG with nothing from
the original carried over (no location, no camera details), in instance/avatars (RALLY_AVATARS), named
by a hash of the picture. users.photo holds the name. Anyone signed in can see a member's picture: it
shows in the account menu, the club member list and the site admin user list. A replaced or removed
picture's file is deleted once no account uses it.

  /account                     GET, POST   the page; POST action=name saves the name
  /account/photo               POST        file=... (JSON {ok, url} or {error}); action=remove
  /avatars/<file>              GET         a picture (signed-in members)
"""
import hashlib
import io
import os
import re

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request,
                   send_from_directory, url_for)

import auth
import db

bp = Blueprint("avatar", __name__)

SIZE = 256
MIN_SIDE = 96
MAX_BYTES = 10 * 1024 * 1024
FILE = re.compile(r"^[0-9a-f]{32}\.jpg$")


def avatar_dir():
    d = current_app.config.get("AVATAR_DIR") or os.path.join(current_app.instance_path, "avatars")
    os.makedirs(d, exist_ok=True)
    return d


def process(data):
    """Upload bytes -> a square JPEG (bytes). Raises ValueError with a message for the member."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if len(data) > MAX_BYTES:
        raise ValueError("That picture is over 10 MB. Choose a smaller one.")
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except (UnidentifiedImageError, OSError):
        raise ValueError("That isn't a picture we can use. Choose a JPEG, PNG or WebP.") from None
    if im.format not in ("JPEG", "PNG", "WEBP", "MPO"):
        raise ValueError("Choose a JPEG, PNG or WebP picture.")
    im = ImageOps.exif_transpose(im)
    if min(im.size) < MIN_SIDE:
        raise ValueError(f"That picture is too small: it needs to be at least {MIN_SIDE} px on each side.")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    im = ImageOps.fit(im.convert("RGB"), (SIZE, SIZE), Image.LANCZOS, centering=(0.5, 0.4))  # faces sit a bit high
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85, optimize=True)        # no exif=: nothing carried over
    return buf.getvalue()


def save(data):
    jpg = process(data)
    name = hashlib.sha256(jpg).hexdigest()[:32] + ".jpg"
    path = os.path.join(avatar_dir(), name)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(jpg)
    return name


def forget(name):
    """Delete a picture's file once no account uses it."""
    if not name or not FILE.match(name) or db.one("SELECT 1 FROM users WHERE photo = ?", name):
        return
    try:
        os.remove(os.path.join(avatar_dir(), name))
    except OSError:
        pass


def url(user):
    """The picture's address for a user row (or dict), or ''. Pictures are for signed-in members only, so
    visitors get '' (and see initials)."""
    if g.get("user") is None:
        return ""
    name = user["photo"] if user is not None and "photo" in user.keys() else None
    return url_for("avatar.get", file=name) if name else ""


def initials(user):
    words = (user["name"] or "").split()
    return ((words[0][0] + (words[-1][0] if len(words) > 1 else "")) if words else (user["email"] or "?")[0]).upper()


@bp.route("/avatars/<file>")
@auth.login_required
def get(file):
    if not FILE.match(file):
        abort(404)
    resp = send_from_directory(avatar_dir(), file, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "private, max-age=604800"
    return resp


@bp.route("/account", methods=["GET", "POST"])
@auth.login_required
def account():
    if request.method == "POST":
        name = " ".join((request.form.get("name") or "").split())[:80]
        if not name:
            flash("Your name can't be empty.")
        else:
            db.update("users", "id = ?", [g.user["id"]], name=name)
            flash("Saved your name.")
        return redirect(url_for("avatar.account"))
    import subscriptions
    sub = subscriptions.subscription_of("user", g.user["id"])
    words = ""
    if sub:
        p = next((subscriptions.price(x.split("*")[0]) for x in sub["slots"].split(",") if x.startswith("premium:")), None)
        words = (f"{subscriptions.money(p['amount_cents'])} {subscriptions.PERIOD_WORDS[p['interval']]}" if p else "paid")
    return render_template("account.html", sub=sub, sub_words=words, day=subscriptions.day)


@bp.route("/account/photo", methods=["POST"])
@auth.login_required
def photo():
    old = g.user["photo"]
    if request.form.get("action") == "remove":
        db.update("users", "id = ?", [g.user["id"]], photo=None)
        forget(old)
        return jsonify(ok=True, url="")
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify(ok=False, error="Choose a picture."), 400
    try:
        name = save(f.read(MAX_BYTES + 1))
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except ImportError:
        return jsonify(ok=False, error="Pictures need the Pillow package on the server."), 501
    db.update("users", "id = ?", [g.user["id"]], photo=name)
    if old != name:
        forget(old)
    return jsonify(ok=True, url=url_for("avatar.get", file=name))
