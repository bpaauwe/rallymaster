"""The Create page: a card per route type for members; visitors are invited to join."""
import re


def test_visitors_are_invited_to_join(client):
    anon = client()
    home = anon.get("/").get_data(as_text=True)
    assert re.search(r'<a href="/login\?tab=signup"[^>]*>Create</a>', home)                 # the menu
    assert '<a href="/login?tab=signup"><svg class="hb-ic"' in home                          # the hero button
    r = anon.get("/create")
    assert r.status_code == 302 and "tab=signup" in r.headers["Location"]


def test_members_choose_a_route_type(client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    home = bob.get("/").get_data(as_text=True)
    assert re.search(r'<a href="/create"[^>]*>Create</a>', home) and '<a href="/create"><svg class="hb-ic"' in home
    page = bob.get("/create").get_data(as_text=True)
    assert "What would you like to create?" in page and 'aria-current="page">Create</a>' in page
    links = re.findall(r'<a class="cr-card" href="/routes/new\?kind=(\w+)"', page)
    assert links == ["drive", "tsd", "photo", "hunt", "poker", "trail", "markers"]
    plans = re.findall(r'<span class="cr-plan[^"]*">([^<]+)</span>', page)
    assert plans == ["Free", "Free*", "Free*", "Free*", "Free*", "Premium", "Premium"]
    make_club("Example SCC", "bob@example.com")
    page = bob.get("/routes/new?kind=photo").get_data(as_text=True)               # the editor starts as that type
    assert re.search(r'value="photo"[^>]*checked', page) and not re.search(r'value="tsd"[^>]*checked', page)
