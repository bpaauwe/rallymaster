"""The route page's top: the route at a glance, View Map, Print and Copy Route."""
from test_route_management import make_route


def test_route_at_a_glance(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", "[ROUTE]\n1.0 | Left at the oak | | 39.10,-121.10\n2.0 | Right at the barn | | 39.12,-121.05\n",
                     kind="drive", visibility="public")
    anon = client().get(f"/routes/{rid}").get_data(as_text=True)
    assert 'id="rt-name">Loop</h1>' in anon and ">Free access<" in anon and "Visibility" in anon
    assert "data-points='[[39.1, -121.1], [39.12, -121.05]]'" in anon          # View Map draws these
    assert f'href="/routes/{rid}/print"' in anon and 'id="print"' not in anon       # Print has its own page
    assert "By Bob" not in anon and "version 1" not in anon
    for hidden in ("Download ▾", "Open in the editor", "Version history", "First lines of the route", "Where it runs"):
        assert hidden not in anon, hidden                    # visitors see nothing below Print and Copy
    assert 'id="print"' in client().get(f"/routes/{rid}/print").get_data(as_text=True)
    assert f'href="/login?tab=signup&amp;next=/routes/{rid}"' in anon            # visitors: Copy Route asks them to join
    mine = bob.get(f"/routes/{rid}").get_data(as_text=True)
    assert ">Free access<" not in mine and f'action="/routes/{rid}/copy"' in mine
    assert "Version history" in mine and "Download ▾" in mine                    # its editor sees everything
    cy = client().signup("Cy", "cy@example.com").get(f"/routes/{rid}").get_data(as_text=True)
    assert f'action="/routes/{rid}/copy"' in cy and "Version history" not in cy and "Download ▾" not in cy


def test_no_positions_no_map(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Plain", "[ROUTE]\n| Left at the oak\n", kind="drive", visibility="public")
    page = client().get(f"/routes/{rid}").get_data(as_text=True)
    assert "data-points" not in page and "This route has no map yet." in page
