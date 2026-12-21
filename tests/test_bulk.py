"""Bulk actions on routes (dashboard My routes, and site admin Routes)."""
from examples import DRIVE, SIMPLE
from test_route_management import make_route, row


def ids(app, *names):
    return [str(row(app, "SELECT id FROM routes WHERE name = ?", n)["id"]) for n in names]


def bulk(c, route_ids, action, **params):
    data = {"route_ids": route_ids, "action": action, "back": "/dashboard"}
    data.update(params)
    return c.post("/routes/bulk", data, follow_redirects=True)


def test_club_visibility_and_delete(app, client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    make_club("Other Club")
    for n in ("A", "B", "C"):
        make_route(bob, n, SIMPLE)
    page = bob.get("/dashboard").data
    assert b'data-bulk-all' in page and b'name="route_ids"' in page
    r = bulk(bob, ids(app, "A", "B"), "club", club_id="1")
    assert b"2 courses now belong to Example SCC" in r.data
    assert row(app, "SELECT COUNT(*) n FROM routes WHERE owner_club_id = 1")["n"] == 2
    r = bulk(bob, ids(app, "A"), "club", club_id="2")                       # not a member
    assert b"only give courses to a club you belong to" in r.data
    r = bulk(bob, ids(app, "A", "B", "C"), "visibility", visibility="club")         # no longer offered
    assert row(app, "SELECT COUNT(*) n FROM routes WHERE visibility = 'club'")["n"] == 0
    r = bulk(bob, ids(app, "A", "C"), "visibility", visibility="public_after", public_after="2030-01-01")
    assert dict(row(app, "SELECT visibility, public_after FROM routes WHERE name = 'A'")) == \
        {"visibility": "public_after", "public_after": "2030-01-01"}
    bulk(bob, ids(app, "B"), "club", club_id="")                              # no owning club any more
    assert dict(row(app, "SELECT owner_club_id, visibility FROM routes WHERE name = 'B'")) == \
        {"owner_club_id": None, "visibility": "private"}
    bob.post("/events/new", {"club_id": 1, "route_id": ids(app, "A")[0]})
    r = bulk(bob, ids(app, "A", "B", "C"), "delete")
    assert b"2 courses were deleted" in r.data and b"A (an event uses it)" in r.data
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 1


def test_change_kind_makes_a_new_version(app, client):
    bob = client().signup("Bob", "bob@example.com")
    make_route(bob, "Was TSD", SIMPLE)
    make_route(bob, "Drive", DRIVE, kind="drive")
    r = bulk(bob, ids(app, "Was TSD", "Drive"), "kind", kind="drive")
    assert b"1 course is now a Group drive" in r.data
    assert b"Drive (it is already a Group drive)" in r.data
    rid = ids(app, "Was TSD")[0]
    v = row(app, "SELECT v.* FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    assert v["number"] == 2 and v["text"].startswith("Type: Group drive") and "Course type changed" in v["note"]
    assert row(app, "SELECT kind FROM routes WHERE id = ?", rid)["kind"] == "drive"
    assert client().get(f"/routes/{rid}").status_code in (200, 302)
    # the text is converted, as Copy as… does: no TSD columns or out points are left behind
    import drive
    import routeinfo
    assert "OUTPOINT" not in v["text"]
    assert drive.parse_input(routeinfo.body(v["text"]))[1] == []


def test_change_kind_to_tsd_moves_labels_to_the_general_column(app, client):
    bob = client().signup("Bob", "bob@example.com")
    make_route(bob, "Labeled", "[ROUTE]\n0.00 | Start at the park | START\n2.50 | Left on Oak | TZ1\n"
                               "NOTE | Regroup | stop here\n", kind="drive")
    r = bulk(bob, ids(app, "Labeled"), "kind", kind="tsd")
    assert b"1 course is now a TSD rally" in r.data and b"have lines the new type can" not in r.data
    rid = ids(app, "Labeled")[0]
    v = row(app, "SELECT v.* FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    import routeinfo
    import tsd
    assert "2.50 | Left on Oak | | | | TZ1" in v["text"] and "Speeds are blank" in v["note"]
    segments, errors = tsd.parse_input(routeinfo.body(v["text"]))
    assert errors == []
    rows = [x for s in segments for x in s.rows]
    assert [x.general for x in rows] == ["START", "TZ1", "stop here"] and all(x.speed is None for x in rows)


def test_permissions(app, client, master, make_club):
    bob = client().signup("Bob", "bob@example.com")
    sue = client().signup("Sue", "sue@example.com")
    make_route(bob, "Bob's", SIMPLE)
    make_route(sue, "Sue's", SIMPLE)
    r = bulk(bob, ids(app, "Bob's", "Sue's"), "visibility", visibility="private")
    assert b"1 course has its visibility set" in r.data and b"Sue&#39;s (you can&#39;t change who owns or sees it)" in r.data
    r = bulk(bob, ids(app, "Bob's"), "owner", owner_email="sue@example.com")
    assert b"Only site admins" in r.data
    # a site admin: every route, the Routes page, and changing owners
    page = master.get("/admin/routes").data
    assert b"Bob&#39;s" in page and b"Sue&#39;s" in page and b"Give them to another owner" in page
    assert b"Sue&#39;s" not in master.get("/admin/routes?owner=bob").data
    r = bulk(master, ids(app, "Bob's", "Sue's"), "owner", owner_email="bob@example.com", back="/admin/routes")
    assert row(app, "SELECT COUNT(*) n FROM routes WHERE owner_user_id = ?",
               row(app, "SELECT id FROM users WHERE email = 'bob@example.com'")["id"])["n"] == 2
    assert bob.get("/admin/routes").status_code == 404
    assert b"Tick one or more courses" in bulk(bob, [], "delete").data
