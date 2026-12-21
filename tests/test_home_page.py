"""The home page (library.html) as a first-time visitor sees it: featured route cards and the menu."""
import re

from test_route_management import DRIVE, make_route


def test_featured_card_links(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Fall Colors", DRIVE, kind="drive")
    with app.app_context():
        import db
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    page = client().get("/").get_data(as_text=True)
    card = page.split('<article class="feat-card">')[1].split("</article>")[0]
    links = re.findall(r'<a [^>]*href="([^"]+)"', card)
    assert links == [f"/routes/{rid}", f"/routes/{rid}/print"]      # the card (name, stretched) and Print
    assert 'class="feat-link"' in card and ">Free<" in card
    assert f'href="/routes/{rid}"' in page and "data-print-form" in client().get(f"/routes/{rid}/print").get_data(as_text=True)


def test_explore_goes_to_the_library_list(client):
    page = client().get("/").get_data(as_text=True)
    assert re.search(r'<a href="/\?q="[^>]*>Explore</a>', page) and ">Join Free</a>" in page and ">How it Works</a>" in page


def test_visitors_see_group_drives_only(app, client):
    bob = client().signup("Bob", "bob@example.com")
    tsd = make_route(bob, "Autumn Classic")
    drive = make_route(bob, "Fall Colors", DRIVE, kind="drive")
    with app.app_context():
        import db
        db.run("UPDATE routes SET visibility = 'public'")
    for url in ("/", "/?q=", "/?q=&type=tsd", "/?featured=1"):
        page = client().get(url).get_data(as_text=True)
        assert "Fall Colors" in page and "Autumn Classic" not in page, url
    lib = client().get("/?q=").get_data(as_text=True)
    assert ">Explore Courses</h1>" in lib and 'name="type"' not in lib and "All regions" in lib
    assert client().get(f"/routes/{tsd}").status_code == 200       # a TSD route's own page is still open to all
    member = bob.get("/?q=").get_data(as_text=True)
    assert "Autumn Classic" in member and "Fall Colors" in member and 'name="type"' in member
