"""Route activity (activity.py): views, prints and copies, counted once a day per person, and the
Featured routes ranked by them."""
import re

from test_route_management import DRIVE, make_route, row


def featured_names(cl):
    page = cl.get("/").get_data(as_text=True)
    track = page[page.index('class="car-track"'):page.index("</ul>", page.index('class="car-track"'))]
    return re.findall(r'class="feat-name"[^>]*>(?:<a[^>]*>)?([^<]+)<', track)


def counts(app, rid):
    import activity
    with app.test_request_context():
        return activity.counts(rid)


def test_counted_once_a_day_and_not_for_editors(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive", visibility="public")
    bob.get(f"/routes/{rid}")                                       # the route's own editor: not counted
    assert counts(app, rid) == {"view": 0, "print": 0, "copy": 0}
    visitor = client()
    for _ in range(3):
        visitor.get(f"/routes/{rid}")                               # reloads count once
    client().get(f"/routes/{rid}")                                  # another visitor
    client().get(f"/routes/{rid}", headers={"User-Agent": "Googlebot/2.1"})     # robots don't count
    assert counts(app, rid)["view"] == 2
    visitor.post("/generate", data={"data": DRIVE, "kind": "drive", "mode": "participant", "route_id": str(rid)})
    visitor.post("/pdf", data={"data": DRIVE, "kind": "drive", "mode": "participant", "route_id": str(rid)})
    ann = client().signup("Ann", "ann@example.com")
    ann.get(f"/routes/{rid}/download/participant.pdf")
    ann.post(f"/routes/{rid}/copy")
    assert counts(app, rid) == {"view": 2, "print": 2, "copy": 1}
    assert 'name="route_id"' in visitor.get(f"/routes/{rid}/print").get_data(as_text=True)


def test_print_of_a_route_nobody_may_see_is_not_counted(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Secret Loop", DRIVE, kind="drive")       # private
    client().post("/generate", data={"data": DRIVE, "kind": "drive", "mode": "participant", "route_id": str(rid)})
    client().post("/generate", data={"data": DRIVE, "kind": "drive", "mode": "participant", "route_id": "x"})
    assert counts(app, rid)["print"] == 0


def test_featured_ranked_by_recent_activity(app, client):
    bob = client().signup("Bob", "bob@example.com")
    ids = {n: make_route(bob, n, DRIVE, kind="drive", visibility="public") for n in ("Alpha", "Beta", "Gamma", "Delta")}
    import db
    with app.app_context():
        db.run("UPDATE routes SET photo = 'x' WHERE id = ?", ids["Alpha"])         # a photo: first of the unused
    assert featured_names(client()) == ["Alpha", "Delta", "Gamma", "Beta"]        # then the newest
    client().get(f"/routes/{ids['Beta']}")                                         # one view
    v = client()
    v.post("/generate", data={"data": DRIVE, "kind": "drive", "mode": "participant", "route_id": str(ids["Gamma"])})
    assert featured_names(client()) == ["Gamma", "Beta", "Alpha", "Delta"]        # a print outranks a view
    with app.app_context():                                                       # old activity doesn't count
        db.run("UPDATE route_activity SET day = '2000-01-01' WHERE route_id = ?", ids["Gamma"])
    assert featured_names(client())[0] == "Beta"
    page = client().get("/?featured=1").get_data(as_text=True)                      # View all: the same order
    assert [page.index(f">{n}<") for n in ("Beta", "Alpha", "Delta", "Gamma")] == sorted(
        page.index(f">{n}<") for n in ("Beta", "Alpha", "Delta", "Gamma"))
    assert row(app, "SELECT COUNT(*) AS n FROM route_activity")["n"] == 2


def test_site_admin_route_list_shows_counts(app, client, master):
    bob = client().signup("Bob", "bob@example.com")
    quiet = make_route(bob, "Aardvark Loop", DRIVE, kind="drive", visibility="public")
    busy = make_route(bob, "Zephyr Run", DRIVE, kind="drive", visibility="public")
    for _ in range(2):
        client().get(f"/routes/{busy}")
    client().post("/generate", data={"data": DRIVE, "kind": "drive", "mode": "participant", "route_id": str(busy)})
    page = master.get("/admin/routes").get_data(as_text=True)
    assert ">Views</th>" in page and ">Prints</th>" in page and ">Copies</th>" in page
    assert page.index("Aardvark Loop") < page.index("Zephyr Run")                  # by name
    cells = re.findall(r'<td class="num">(\d+)</td>', page)
    assert cells == ["0", "0", "0", "2", "1", "0"]
    used = master.get("/admin/routes?sort=used").get_data(as_text=True)
    assert used.index("Zephyr Run") < used.index("Aardvark Loop") and 'value="used" selected' in used
    assert quiet


def test_events_count_toward_featured(app, client, make_club):
    """An event run on a route counts 5 toward Featured, like five views; drafts don't count."""
    import activity
    import db
    from conftest import set_stage
    bob = client().signup("Bob", "bob@example.com")
    make_club("Example SCC", "bob@example.com")
    rid = make_route(bob, "Busy Run", "1.00 | Left on Main\n", kind="drive", visibility="public")
    bob.post("/events/new", {"club_id": 1, "route_id": rid, "title": "Run", "event_date": "2099-01-01"})
    eid = row(app, "SELECT id FROM events")["id"]
    sql, args = activity.score_sql()
    with app.app_context():
        score = lambda: db.one(f"SELECT {sql} AS s FROM routes r WHERE r.id = ?", *args, rid)["s"]
        assert score() == 0                                   # a draft isn't counted
        set_stage(client(), eid, "open")
        assert score() == activity.EVENT_WEIGHT
