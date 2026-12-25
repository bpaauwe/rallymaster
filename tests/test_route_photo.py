"""A route's photo (routephoto.py): upload, two sizes without location data, who sees it, copies."""
import io

from PIL import Image

from test_route_management import DRIVE, make_route, row


def jpeg_with_gps(w=1600, h=900):
    im = Image.new("RGB", (w, h), (90, 140, 200))
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (38.0, 56.0, 0.0), 3: "W", 4: (121.0, 2.0, 0.0)}     # GPS IFD
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    assert Image.open(io.BytesIO(buf.getvalue())).getexif().get_ifd(0x8825)       # the test photo has a GPS position
    return buf.getvalue()


def upload(cl, rid, data, rights="1"):
    return cl.post(f"/routes/{rid}/photo", data={"photo": (io.BytesIO(data), "p.jpg"), "rights": rights},
                   content_type="multipart/form-data")


def test_upload_shows_everywhere_without_location(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive", visibility="public")
    assert upload(bob, rid, jpeg_with_gps(), rights="").get_json()["error"].startswith("Tick the box")
    r = upload(bob, rid, jpeg_with_gps()).get_json()
    assert r["ok"] and r["large"].endswith(".jpg") and r["small"].endswith("-sm.jpg")
    for url, width in ((r["large"], 1600), (r["small"], 640)):
        resp = client().get(url)                                    # a public route: anyone sees it
        im = Image.open(io.BytesIO(resp.data))
        assert resp.status_code == 200 and im.width == width and not im.getexif()     # no GPS, no camera
        assert "public" in resp.headers["Cache-Control"]
    page = client().get(f"/routes/{rid}").get_data(as_text=True)
    assert f'src="{r["large"]}"' in page and "Course photo</h2>" not in page            # visitors: no control
    assert f'src="{r["small"]}"' in client().get("/").get_data(as_text=True)         # the featured card
    assert "Course photo</h2>" in bob.get(f"/routes/{rid}").get_data(as_text=True)
    assert 'class="rp"' in bob.get(f"/routes/{rid}/edit").get_data(as_text=True)


def test_private_photo_and_copies(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Secret Loop", DRIVE, kind="drive")       # private
    r = upload(bob, rid, jpeg_with_gps()).get_json()
    assert client().get(r["large"]).status_code == 404 and bob.get(r["large"]).status_code == 200
    assert client().signup("Cy", "cy@example.com").post(f"/routes/{rid}/photo", data={"action": "remove"}).status_code in (403, 404)
    import db
    with app.app_context():
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    ann = client().signup("Ann", "ann@example.com")
    ann.post(f"/routes/{rid}/copy")
    assert row(app, "SELECT photo FROM routes WHERE name = 'Secret Loop (copy)'")["photo"] == row(app, "SELECT photo FROM routes WHERE id = ?", rid)["photo"]
    assert bob.post(f"/routes/{rid}/photo", data={"action": "remove"}).get_json() == {"ok": True, "large": None, "small": None}
    assert row(app, "SELECT photo FROM routes WHERE id = ?", rid)["photo"] is None


def test_not_a_picture_or_too_small(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", DRIVE, kind="drive")
    assert "isn't a picture" in upload(bob, rid, b"%PDF-1.4 not a photo").get_json()["error"]
    assert "too small" in upload(bob, rid, jpeg_with_gps(300, 150)).get_json()["error"]


def test_unused_photo_files_are_deleted(app, client):
    """A replaced, removed or deleted route's photo goes from the server once no route uses it; a copy that
    shares it keeps it until the copy lets it go too."""
    import os
    import db
    import routephoto
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive", visibility="public")
    first = upload(bob, rid, jpeg_with_gps()).get_json()
    bob.post(f"/routes/{rid}/copy")
    copy = row(app, "SELECT id, photo FROM routes WHERE name = 'Fall Colors (copy)'")
    with app.test_request_context():
        folder = routephoto.photo_dir()
    files = lambda name: [os.path.exists(os.path.join(folder, f"{name}{s}.jpg")) for s in ("", "-sm")]
    assert files(copy["photo"]) == [True, True]
    second = upload(bob, rid, jpeg_with_gps(1700, 900)).get_json()                    # replaced on the original
    assert second["large"] != first["large"] and files(copy["photo"]) == [True, True]   # the copy still uses it
    bob.post(f"/routes/{copy['id']}/delete")                                          # the copy is deleted
    assert row(app, "SELECT 1 AS x FROM routes WHERE id = ?", copy["id"]) is None
    assert files(copy["photo"]) == [False, False]
    now = row(app, "SELECT photo FROM routes WHERE id = ?", rid)["photo"]
    bob.post(f"/routes/{rid}/photo", data={"action": "remove"})                       # removed
    assert files(now) == [False, False]
    assert db and client().get(second["large"]).status_code == 404


def phone_jpeg(w=4032, h=3024):
    """A phone's JPEG with a second picture inside (an HDR gain map): Pillow calls it MPO."""
    main = Image.new("RGB", (w, h), (90, 130, 80))
    extra = Image.new("RGB", (w // 4, h // 4), (0, 0, 0))
    buf = io.BytesIO()
    main.save(buf, "MPO", save_all=True, append_images=[extra])
    assert Image.open(io.BytesIO(buf.getvalue())).format == "MPO"
    return buf.getvalue()


def test_a_phone_jpeg_with_a_second_picture(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive", visibility="public")
    r = upload(bob, rid, phone_jpeg()).get_json()
    assert r["ok"], r
    im = Image.open(io.BytesIO(client().get(r["large"]).data))
    assert im.format == "JPEG" and im.width == 2048 and im.getpixel((10, 10)) != (0, 0, 0)   # the photo, not the map
