"""A route's photo: one per route (routes.photo), shown on its page, its featured card and wherever a
route picture goes; the stand-in picture when it has none.

Uploaded by the route's editors (POST /routes/<id>/photo, from Route details in the editor or the route's
page). The server turns the upload into two JPEGs, a wide one (LARGE px across) for the route page and a
small one (SMALL px) for cards, with no EXIF: a phone photo's GPS position never reaches a public page.
Files go in instance/route-photos (RALLY_ROUTE_PHOTOS), named by a hash of the large picture, so a copied
route shares its photo and a name can't be guessed:  <name>.jpg and <name>-sm.jpg.

Anyone who can see a route sees its photo (GET /route-photos/<file>).
"""
import hashlib
import io
import os
import re

from flask import Blueprint, abort, current_app, g, jsonify, request, send_from_directory, url_for

import db
import perms

bp = Blueprint("routephoto", __name__)

LARGE, SMALL = 2048, 640
MAX_BYTES = 12 * 1024 * 1024
FILE = re.compile(r"^([0-9a-f]{32})(-sm)?\.jpg$")


def photo_dir():
    d = current_app.config.get("ROUTE_PHOTO_DIR") or os.path.join(current_app.instance_path, "route-photos")
    os.makedirs(d, exist_ok=True)
    return d


def process(data):
    """Upload bytes -> (large JPEG bytes, small JPEG bytes). ValueError if it isn't a picture we take."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        raise ValueError("That file isn't a picture we can read. Use a JPEG, PNG or WebP photo.")
    # MPO: a phone's JPEG carrying a second picture (an HDR gain map or depth); it's still a .jpg, and the
    # first picture is the photo
    if im.format not in ("JPEG", "MPO", "PNG", "WEBP"):
        raise ValueError("Use a JPEG, PNG or WebP photo.")
    if getattr(im, "n_frames", 1) > 1:
        im.seek(0)
    im = ImageOps.exif_transpose(im)              # upright, as the camera held it
    if im.mode != "RGB":                          # transparency on white
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
        im = bg
    if im.width < 400 or im.height < 200:
        raise ValueError("That photo is too small: use one at least 400 by 200 pixels (800 or more across looks best).")

    def jpeg(width, quality):
        out = im.copy()
        if out.width > width:
            out.thumbnail((width, width * 4), Image.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)    # no exif= : nothing carried over
        return buf.getvalue()
    return jpeg(LARGE, 82), jpeg(SMALL, 80)


def save(data):
    """Store an upload; returns its name (without .jpg)."""
    large, small = process(data)
    name = hashlib.sha256(large).hexdigest()[:32]
    for suffix, blob in (("", large), ("-sm", small)):
        path = os.path.join(photo_dir(), f"{name}{suffix}.jpg")
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(blob)
    return name


def forget(name):
    """Delete a photo's files once no route uses it (a copied route shares its photo, so a file can still be
    in use after one route lets it go). Call after the route's row has been changed or deleted."""
    if not name or not FILE.match(f"{name}.jpg") or db.one("SELECT 1 FROM routes WHERE photo = ?", name) \
            or db.one("SELECT 1 FROM event_registration WHERE photo = ?", name):   # an event page's own photo
        return
    for suffix in ("", "-sm"):
        try:
            os.remove(os.path.join(photo_dir(), f"{name}{suffix}.jpg"))
        except OSError:          # already gone, or the folder can't be written: nothing to undo
            pass


def url(route, small=False):
    """The photo's address, or None when the route has none."""
    name = route["photo"] if route is not None and "photo" in route.keys() else None
    return url_for("routephoto.get", file=f"{name}{'-sm' if small else ''}.jpg") if name else None


@bp.route("/route-photos/<file>")
def get(file):
    m = FILE.match(file)
    if not m:
        abort(404)
    routes = db.all("SELECT * FROM routes WHERE photo = ?", m.group(1))
    seen = [r for r in routes if perms.can_view_route(r, g.user)]
    pages = _event_pages(m.group(1))       # an event's public page uses it as its own photo
    if not seen and not pages:
        abort(404)
    resp = send_from_directory(photo_dir(), file)
    public = bool(pages) or any(r["visibility"] == "public" for r in seen)
    resp.headers["Cache-Control"] = f"{'public' if public else 'private'}, max-age=604800"   # the name changes with the photo
    return resp


def _event_pages(name):
    """Event registration pages that show this photo as their own and can be seen by this visitor."""
    import registration
    out = []
    for s in db.all("SELECT * FROM event_registration WHERE photo = ?", name):
        e = db.one("SELECT * FROM events WHERE id = ?", s["event_id"])
        if e is not None and (registration.page_visible(e, s) or perms.can_view_event(e, g.user)):
            out.append(s)
    return out


@bp.route("/routes/<int:rid>/photo", methods=["POST"])
def upload(rid):
    """Set (a file, with the rights box ticked) or remove (action=remove) a route's photo. JSON back:
    {"ok": true, "large": url, "small": url} or {"error": "..."}."""
    route = db.one("SELECT * FROM routes WHERE id = ?", rid)
    if route is None or not perms.can_edit_route(route, g.user):
        abort(404 if route is None or not perms.can_view_route(route, g.user) else 403)
    if request.form.get("action") == "remove":
        db.update("routes", "id = ?", [rid], photo=None, updated_at=db.now())
        forget(route["photo"])
        return jsonify(ok=True, large=None, small=None)
    f = request.files.get("photo")
    if f is None or not f.filename:
        return jsonify(error="Choose a photo."), 400
    if request.form.get("rights") != "1":
        return jsonify(error="Tick the box to confirm you took the photo or have permission to use it."), 400
    data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return jsonify(error="That photo is over 12 MB. Use a smaller copy."), 400
    try:
        name = save(data)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    db.update("routes", "id = ?", [rid], photo=name, updated_at=db.now())
    if route["photo"] != name:
        forget(route["photo"])               # the photo it replaced
    route = db.one("SELECT * FROM routes WHERE id = ?", rid)
    return jsonify(ok=True, large=url(route), small=url(route, small=True))
