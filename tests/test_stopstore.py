"""Stops kept in the route_stops table (stopstore.py): converting routes saved with [STOPS] text,
taking a [STOPS] section in when the route is saved, writing it back out for the route's editors,
copying stops forward, and copying a route as another type."""
import json

from test_route_management import make_route, row

ROUTE = """[ROUTE]
0.00 | Start at the Grange
2.10 | Right on Mill Rd | MILL
4.80 | Left at the church
"""
STOPS = """[STOPS]
P1 | photo | 38.7421,-120.7987 | r=200ft | Red barn | A quilt block on the end wall
P2 | photo | @MILL +0.40 | | The mill
P3 | photo | | | Water tower
"""


def _all(app, sql, *args):
    import db
    with app.app_context():
        return db.all(sql, *args)


def stop_rows(app, rid):
    return _all(app, "SELECT s.* FROM route_stops s JOIN routes r ON r.current_version_id = s.route_version_id "
                     "WHERE r.id = ? ORDER BY s.seq", rid)


def current_text(app, rid):
    return row(app, "SELECT v.text FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?",
               rid)["text"]


def test_saving_takes_the_section_in(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills", ROUTE + STOPS, kind="photo")
    rows = stop_rows(app, rid)
    assert [(r["stop_key"], r["seq"], r["title"]) for r in rows] == [("P1", 1, "Red barn"), ("P2", 2, "The mill"),
                                                                     ("P3", 3, "Water tower")]
    assert rows[0]["place"] == "38.7421,-120.7987" and rows[0]["details"] == "A quilt block on the end wall"
    assert json.loads(rows[0]["options_json"]) == {"radius_m": 61.0}
    assert "[STOPS]" not in current_text(app, rid) and "Water tower" not in current_text(app, rid)
    page = bob.get(f"/routes/{rid}/edit").data.decode()
    box = page[page.index('id="data"'):]
    assert "This course's 3 stops are kept apart from its text" in page and "Water tower" not in box[:box.index("</textarea>")]


def test_merging_by_key_and_lines_that_cant_be_read(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills", ROUTE + STOPS, kind="photo")
    import db
    with app.app_context():
        db.run("UPDATE route_stops SET lat = 38.75, lon = -120.8 WHERE stop_key = 'P2'")
    more = "[STOPS]\nP2 | photo | @MILL +0.50 | | The old mill\nP4 | photo | | | Covered bridge\n9x | photo | | | bad key\n"
    r = bob.post(f"/routes/{rid}/save", {"title": "Foothills", "data": ROUTE + more, "kind": "photo",
                                         "action": "new_version"}, follow_redirects=True).data.decode()
    assert "Stops from the [STOPS] section: added P4; updated P2." in r and "That line was kept in the route text" in r
    rows = {r_["stop_key"]: r_ for r_ in stop_rows(app, rid)}
    assert sorted(rows) == ["P1", "P2", "P3", "P4"] and rows["P4"]["seq"] == 4        # P1 and P3 left alone
    assert rows["P2"]["title"] == "The old mill" and rows["P2"]["place"] == "@MILL +0.50"
    assert rows["P2"]["lat"] == 38.75                                                   # its capture is kept
    text = current_text(app, rid)
    assert "[STOPS]\n9x | photo | | | bad key" in text and "Covered bridge" not in text


def test_route_files_write_the_stops_back_for_editors_only(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills", ROUTE + STOPS, kind="photo", visibility="public")
    mine = bob.get(f"/routes/{rid}/download/txt").data.decode()
    assert mine.count("[STOPS]") == 1
    assert "P1 | photo | 38.7421,-120.7987 | r=61m | Red barn | A quilt block on the end wall" in mine
    assert "P2 | photo | @MILL +0.40 | | The mill" in mine
    assert "[STOPS]" not in client().get(f"/routes/{rid}/download/txt").data.decode()
    # a route file brought back in gives the same stops
    rid2 = make_route(bob, "Foothills again", mine.split("\n\n", 1)[1], kind="photo")
    strip = lambda rows: [(r["stop_key"], r["place"], r["options_json"], r["title"], r["details"]) for r in rows]
    assert strip(stop_rows(app, rid2)) == strip(stop_rows(app, rid))


def test_versions_keep_their_own_stops(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills", ROUTE + STOPS, kind="photo")
    v1 = row(app, "SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
    bob.post(f"/routes/{rid}/save", {"title": "Foothills", "data": ROUTE + "[STOPS]\nP3 | photo | | | Blue tower\n",
                                     "kind": "photo", "action": "new_version"})
    v2 = row(app, "SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
    import stopstore
    with app.app_context():
        old, new = stopstore.stops_of(v1), stopstore.stops_of(v2)
    assert [s.text for s in old] == ["Red barn", "The mill", "Water tower"]
    assert [s.text for s in new] == ["Red barn", "The mill", "Blue tower"]
    assert new[1].mileage == 2.5 and new[1].near == 2                                   # placed on its line
    bob.post(f"/routes/{rid}/v/1/restore")
    with app.app_context():
        assert [s.text for s in stopstore.stops_of(row(app, "SELECT current_version_id FROM routes WHERE id = ?",
                                                             rid)[0])][2] == "Water tower"


def test_copy_as_another_type(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills", ROUTE + STOPS, kind="photo")
    page = bob.get(f"/routes/{rid}/copy-as/hunt").data.decode()
    assert "3 stops will be dropped: Q&amp;A rally courses can&#39;t use them." in page
    bob.post(f"/routes/{rid}/copy-as/drive")
    copy = row(app, "SELECT id FROM routes WHERE copied_from_id = ?", rid)["id"]
    assert stop_rows(app, copy) == []
    import convert
    assert convert.stop_kind_map("photo", "hunt") == {"photo": None}
    assert convert.stop_changes(["photo"], "photo") == []


def test_converting_routes_saved_with_stops_in_their_text(app, client):
    """A database from before the table: stops in the version text, captures in stop_positions,
    and a position-only draft."""
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Foothills", ROUTE, kind="photo")
    import db
    import routeinfo
    import stopstore
    old = routeinfo.compose("photo", "Foothills", ROUTE + STOPS + "P9 | card | | | not a photo stop\n")
    with app.app_context():
        vid = db.one("SELECT current_version_id FROM routes WHERE id = ?", rid)[0]
        db.run("UPDATE route_versions SET text = ? WHERE id = ?", old, vid)
        db.run("INSERT INTO stop_positions (route_version_id, stop_key, lat, lon, accuracy_m, samples, photo, note) "
               "VALUES (?, 'P2', 38.75, -120.8, 4.5, 14, 'abc.jpg', 'Driver''s side')", vid)
        db.run("INSERT INTO stop_drafts (route_id, stop_key, lat, lon, updated_at) VALUES (?, 'P3', 38.76, -120.81, 'now')",
               rid)
        stopstore.migrate(db.get())
        db.get().commit()
        stopstore.migrate(db.get())                    # a second start changes nothing
        db.get().commit()
    rows = {r["stop_key"]: r for r in stop_rows(app, rid)}
    assert sorted(rows) == ["P1", "P2", "P3"]
    assert (rows["P2"]["lat"], rows["P2"]["samples"], rows["P2"]["photo"], rows["P2"]["note"]) == \
        (38.75, 14, "abc.jpg", "Driver's side")
    v = row(app, "SELECT text, text_before_stops FROM route_versions WHERE id = ?", vid)
    assert v["text_before_stops"] == old
    assert "Red barn" not in v["text"] and "[STOPS]\nP9 | card | | | not a photo stop" in v["text"]
    d = row(app, "SELECT * FROM stop_drafts")
    assert (d["kind"], d["title"], d["seq"], d["lat"]) == ("photo", "Water tower", 3, 38.76)
    page = bob.get(f"/routes/{rid}/photo-spots").data.decode()
    assert "Water tower" in page and "1 change</b> not saved" in page
    bob.post(f"/routes/{rid}/photo-spots/save", {"action": "save"})
    assert {r["stop_key"]: r["lat"] for r in stop_rows(app, rid)}["P3"] == 38.76
