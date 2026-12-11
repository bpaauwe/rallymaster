"""The home page (library.html) as a first-time visitor sees it: featured route cards and the menu."""
import re

from test_route_management import make_route


def test_featured_card_links(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Autumn Classic")
    with app.app_context():
        import db
        db.run("UPDATE routes SET visibility = 'public' WHERE id = ?", rid)
    page = client().get("/").get_data(as_text=True)
    card = page.split('<article class="feat-card">')[1].split("</article>")[0]
    links = re.findall(r'<a [^>]*href="([^"]+)"', card)
    assert links == [f"/routes/{rid}", f"/routes/{rid}#print"]      # the card (name, stretched) and Print
    assert 'class="feat-link"' in card and ">Free<" in card
    assert f'href="/routes/{rid}"' in page and 'id="print"' in client().get(f"/routes/{rid}").get_data(as_text=True)


def test_explore_goes_to_the_library_list(client):
    page = client().get("/").get_data(as_text=True)
    assert re.search(r'<a href="/\?q="[^>]*>Explore</a>', page) and ">Join Free</a>" in page and ">How it Works</a>" in page
