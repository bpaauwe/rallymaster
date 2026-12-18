"""Profile pictures (avatar.py) and the My account page."""
import io
import os
import re


def jpeg_with_gps(size=(600, 400), color=(40, 90, 160)):
    from PIL import Image
    im = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (38.0, 44.0, 10.0), 3: "W", 4: (120.0, 47.0, 55.0)}
    exif[0x0110] = "Pixel 9"
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def up(c, data, name="me.jpg"):
    return c.post("/account/photo", {"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


def test_profile_picture(app, client):
    from PIL import Image
    bob = client().signup("Bob Paauwe", "bob@example.com")
    page = bob.get("/account").get_data(as_text=True)
    assert "<h1>My account</h1>" in page and ">BP<" in page                      # initials until there's a picture
    assert 'href="/account"' in bob.get("/").get_data(as_text=True)             # in the account menu
    j = up(bob, jpeg_with_gps()).get_json()
    assert j["ok"] and re.fullmatch(r"/avatars/[0-9a-f]{32}\.jpg", j["url"])
    r = bob.get(j["url"])
    im = Image.open(io.BytesIO(r.data))
    assert r.mimetype == "image/jpeg" and im.size == (256, 256) and not im.getexif()  # square, nothing carried over
    assert j["url"] in bob.get("/").get_data(as_text=True)                       # in the menu
    assert client().get(j["url"]).status_code in (302, 401, 403)                 # members only
    with app.test_request_context():
        import avatar
        folder = avatar.avatar_dir()
    first = j["url"].rsplit("/", 1)[1]
    j2 = up(bob, jpeg_with_gps((500, 900), (200, 60, 30))).get_json()                          # replaced: the old file goes
    assert j2["url"] != j["url"] and not os.path.exists(os.path.join(folder, first))
    assert bob.post("/account/photo", {"action": "remove"}).get_json() == {"ok": True, "url": ""}
    assert not os.listdir(folder)
    bad = up(bob, b"not a picture", "x.jpg")
    assert bad.status_code == 400 and "isn't a picture" in bad.get_json()["error"]
    from PIL import Image as I
    small = io.BytesIO()
    I.new("RGB", (60, 60)).save(small, "PNG")
    assert "too small" in up(bob, small.getvalue(), "s.png").get_json()["error"]


def test_name_and_member_lists(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    bob.post("/account", {"name": "  Robert   Paauwe "})
    import db
    with app.app_context():
        assert db.one("SELECT name FROM users WHERE email = 'bob@example.com'")["name"] == "Robert Paauwe"
    j = up(bob, jpeg_with_gps()).get_json()
    slug = None
    with app.app_context():
        slug = db.one("SELECT slug FROM clubs")["slug"]
    page = bob.get(f"/clubs/{slug}").get_data(as_text=True)
    assert f'<img src="{j["url"]}"' in page and "Robert Paauwe" in page          # the club member list
    bob.post("/account", {"name": " "})
    with app.app_context():
        assert db.one("SELECT name FROM users WHERE email = 'bob@example.com'")["name"] == "Robert Paauwe"


def test_owner_picture_on_route_details(app, client):
    from test_route_management import make_route
    bob = client().signup("Bob Paauwe", "bob@example.com")
    rid = make_route(bob, "Foothills Run", "1.00 | Left onto Main St\n")
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    page = bob.get(f"/routes/{rid}").get_data(as_text=True)
    assert re.search(r'Added by</dt><dd[^>]*><span class="av"[^>]*>BP</span>Bob Paauwe', page)
    url = up(bob, jpeg_with_gps()).get_json()["url"]
    assert url in bob.get(f"/routes/{rid}").get_data(as_text=True)
    assert url in client().signup("Cy", "cy@example.com").get(f"/routes/{rid}").get_data(as_text=True)
    visitor = client().get(f"/routes/{rid}").get_data(as_text=True)
    assert url not in visitor and ">BP</span> Added by Bob Paauwe" in visitor     # visitors see initials
