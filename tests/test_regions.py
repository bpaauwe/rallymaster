"""Regions (regions.py): the tree from data/regions.json, regions on routes, searching by them,
suggestions from a route's positions, and the site admin Regions page."""
import re

from test_route_management import DRIVE, make_route, row

PLACED = ("[ROUTE]\n0.00 | Start in Placerville | | 38.7296,-120.7985\n5.00 | Left onto Mosquito Rd | | 38.76,-120.75\n"
          "12.00 | Right at Apple Hill | | 38.78,-120.70\n20.00 | Finish in Pollock Pines | | 38.76,-120.58\n")


def rg(app, name):
    return row(app, "SELECT id FROM regions WHERE name = ?", name)["id"]


def test_starting_list(app):
    import regions
    with app.test_request_context():
        tops = regions.tree()
        assert [n["name"] for n in tops] == ["North America"]
        assert [n["name"] for n in tops[0]["children"]] == ["United States", "Canada", "Mexico"]
        us = tops[0]["children"][0]
        assert [n["name"] for n in us["children"]][:3] == ["Pacific Northwest", "California", "Southwest"]
        ca = next(n for n in us["children"] if n["name"] == "California")
        assert [n["name"] for n in ca["children"]] == ["Northern California", "Central California", "Southern California"]
        assert ca["children"][0]["level"] == 4 and ca["children"][0]["path"] == [
            "North America", "United States", "California", "Northern California"]
        assert len(regions.flat()) == 147


def test_regions_on_a_route_search_and_copy(app, client):
    bob = client().signup("Bob", "bob@example.com")
    n_ca, s_ca, ca, wa = (rg(app, x) for x in ("Northern California", "Southern California", "California", "Washington"))
    # ticking California and Northern California keeps the more specific one
    rid = make_route(bob, "Gold Country", DRIVE, kind="drive", visibility="public", regions_sent="1",
                     region=[str(ca), str(n_ca), "999999", "x"])
    assert [r["region_id"] for r in _links(app, rid)] == [n_ca]
    other = make_route(bob, "Palms", DRIVE, kind="drive", visibility="public", regions_sent="1", region=[str(s_ca)])
    page = client().get(f"/routes/{rid}").get_data(as_text=True)
    assert re.search(r'class="rt-where".*?Northern California', page, re.S)               # under the name, for everyone
    assert f'href="/?region={n_ca}"' in bob.get(f"/routes/{rid}").get_data(as_text=True)  # Where it runs (editors)
    names = lambda url: re.findall(r'class="lib-link" href="[^"]*">([^<]+)<', client().get(url).get_data(as_text=True))
    assert sorted(names(f"/?region={ca}")) == ["Gold Country", "Palms"]                  # California takes in both
    assert names(f"/?region={n_ca}") == ["Gold Country"]
    assert names(f"/?region={wa}") == []
    assert sorted(names(f"/?region={n_ca}&region={s_ca}")) == ["Gold Country", "Palms"]
    assert "Northern California" in client().get("/?q=").get_data(as_text=True)          # on the route's row
    # Route details shows the picker with the route's regions; saving without the field leaves them
    ed = bob.get(f"/routes/{rid}/edit").get_data(as_text=True)
    assert "data-region-picker" in ed and f'name="region" value="{n_ca}"' in ed and "Suggest from the course" in ed
    bob.post(f"/routes/{rid}/save", {"title": "Gold Country", "data": DRIVE, "action": "save", "visibility": "public"})
    assert [r["region_id"] for r in _links(app, rid)] == [n_ca]
    bob.post(f"/routes/{rid}/save", {"title": "Gold Country", "data": DRIVE, "action": "save", "visibility": "public",
                                     "regions_sent": "1", "region": [str(n_ca), str(wa)]})
    assert sorted(r["region_id"] for r in _links(app, rid)) == sorted([n_ca, wa])
    bob.post(f"/routes/{rid}/copy")                                                       # a copy keeps them
    copy = row(app, "SELECT id FROM routes WHERE name = 'Gold Country (copy)'")["id"]
    assert sorted(r["region_id"] for r in _links(app, copy)) == sorted([n_ca, wa])
    assert other


def _links(app, rid):
    import db
    with app.app_context():
        return db.all("SELECT region_id FROM route_regions WHERE route_id = ? ORDER BY region_id", rid)


def test_suggestions_from_positions(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Apple Hill", PLACED, kind="drive")
    j = bob.get(f"/routes/{rid}/regions/suggest").get_json()
    assert [s["name"] for s in j["suggestions"]] == ["Northern California"] and j["suggestions"][0]["share"] == 1.0
    assert j["suggestions"][0]["path"] == ["North America", "United States", "California", "Northern California"]
    n_ca = rg(app, "Northern California")
    assert bob.get(f"/routes/{rid}/regions/suggest?have={n_ca}").get_json()["suggestions"] == []   # already ticked
    plain = make_route(bob, "No positions", DRIVE, kind="drive")
    assert "no positions" in bob.get(f"/routes/{plain}/regions/suggest").get_json()["note"]
    assert client().signup("Cy", "cy@example.com").get(f"/routes/{rid}/regions/suggest").status_code in (403, 404)


def test_route_across_a_border_gets_both(app):
    import regions
    with app.test_request_context():
        pts = [(45.6, -122.6)] * 5 + [(45.4, -122.7)] * 5        # Vancouver, WA then Portland, OR
        assert sorted(s["name"] for s in regions.suggest(pts)) == ["Oregon", "Washington"]


def test_site_admin_manages_regions(app, client, master):
    page = master.get("/admin/regions").get_data(as_text=True)
    assert ">Regions <span" in page and "Northern California" in page and "Add a continent" in page
    post = lambda **f: master.post("/admin/regions", data=f)
    post(action="add", name="Europe")
    eu = rg(app, "Europe")
    post(action="add", parent_id=str(eu), name="United Kingdom")
    uk = rg(app, "United Kingdom")
    post(action="add", parent_id=str(uk), name="Scotland", box="54.6,-8.7,60.9,-0.7")
    sc = rg(app, "Scotland")
    post(action="add", parent_id=str(sc), name="Highlands")
    hl = rg(app, "Highlands")
    r = post(action="add", parent_id=str(hl), name="Too deep")
    assert row(app, "SELECT 1 AS x FROM regions WHERE name = 'Too deep'") is None
    assert row(app, "SELECT box FROM regions WHERE id = ?", sc)["box"] == "54.6,-8.7,60.9,-0.7"
    post(action="save", id=str(sc), name="Scotland", sort="5", box="not a box")            # a bad box isn't saved
    assert tuple(row(app, "SELECT box, sort FROM regions WHERE id = ?", sc)) == ("54.6,-8.7,60.9,-0.7", 5)
    # a route in the Highlands; deleting Scotland takes the Highlands and the route's link with it
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loch Loop", DRIVE, kind="drive", regions_sent="1", region=[str(hl)])
    assert len(_links(app, rid)) == 1
    r = post(action="delete", id=str(sc))
    assert r.status_code == 302 and row(app, "SELECT 1 AS x FROM regions WHERE id IN (?, ?)", sc, hl) is None
    assert _links(app, rid) == [] and row(app, "SELECT 1 AS x FROM regions WHERE id = ?", uk)
    assert client().signup("Cy", "cy@example.com").get("/admin/regions").status_code == 404


def test_the_list_is_seeded_once(app):
    """Admins own the list after the first start: emptying it doesn't bring North America back."""
    import db
    import regions
    with app.app_context():
        db.run("DELETE FROM regions")
        con = db.get()
        regions.migrate(con)
        assert db.one("SELECT COUNT(*) AS n FROM regions")["n"] == 0


def test_bulk_set_regions(app, client):
    """The dashboard's Set regions: add, replace or take off, for the routes the person can edit."""
    bob = client().signup("Bob", "bob@example.com")
    ann = client().signup("Ann", "ann@example.com")
    a = make_route(bob, "Alpha", DRIVE, kind="drive")
    b = make_route(bob, "Beta", DRIVE, kind="drive", regions_sent="1", region=[str(rg(app, "Oregon"))])
    theirs = make_route(ann, "Ann's", DRIVE, kind="drive")
    n_ca, ca, orr = rg(app, "Northern California"), rg(app, "California"), rg(app, "Oregon")
    page = bob.get("/dashboard").get_data(as_text=True)
    assert 'value="regions"' in page and "data-region-picker" in page
    go = lambda mode, ids, routes: bob.post("/routes/bulk", data={"action": "regions", "region_mode": mode,
                                                                  "region": [str(i) for i in ids],
                                                                  "route_ids": [str(r) for r in routes]})
    go("add", [n_ca], [a, b, theirs])
    assert [r["region_id"] for r in _links(app, a)] == [n_ca]
    assert sorted(r["region_id"] for r in _links(app, b)) == sorted([n_ca, orr])
    assert _links(app, theirs) == []                                   # not Bob's to edit: skipped
    go("add", [ca], [a])                                               # California is already implied
    assert [r["region_id"] for r in _links(app, a)] == [n_ca]
    go("remove", [ca], [b])                                            # takes Northern California with it
    assert [r["region_id"] for r in _links(app, b)] == [orr]
    go("replace", [], [a, b])                                          # replace with nothing: cleared
    assert _links(app, a) == [] and _links(app, b) == []
    r = go("add", [], [a])
    assert r.status_code == 302


def test_search_picker_greys_out_empty_regions(app, client):
    """Every region shows in the search picker, but the ones with no routes the person could find are
    marked empty (n == 0); a private route doesn't count for visitors."""
    import json
    bob = client().signup("Bob", "bob@example.com")
    make_route(bob, "Seen", DRIVE, kind="drive", visibility="public", regions_sent="1", region=[str(rg(app, "Oregon"))])
    make_route(bob, "Hidden", DRIVE, kind="drive", regions_sent="1", region=[str(rg(app, "Northern California"))])

    def counts(c):
        page = c.get("/?q=").get_data(as_text=True)
        tree = json.loads(re.search(r'<script type="application/json" data-tree>(.*?)</script>', page, re.S).group(1))
        out = {}

        def walk(items):
            for n in items:
                out[n["name"]] = n["n"]
                walk(n["kids"])
        walk(tree)
        return out
    v = counts(client())
    assert len(v) == 147 and v["Oregon"] == 1 and v["Pacific Northwest"] == 1 and v["United States"] == 1
    assert v["Northern California"] == 0 and v["Canada"] == 0
    assert counts(bob)["Northern California"] == 1                           # Bob can find his own
