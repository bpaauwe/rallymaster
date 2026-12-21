"""1.3.1: route details closed when editing, no author in the library list, only TSD rallies and group drives
in the editor for people outside a club, Make routes, no second Tutorial link, and the stop editors' map."""
from test_route_management import make_route, row

ROUTE = "[RALLY]\nOUTPOINT | 0.00 | Out | TOD 09:50 | 30\n2.00 | Left at the Y | | | | CP 1\n"


def test_route_details_closed_when_editing(client, make_club):
    bob = client().signup("Bob", "bob@example.com")
    assert '<details class="acc" id="route-details" open>' in bob.get("/routes/new").data.decode()
    rid = make_route(bob, "Loop", ROUTE, kind="tsd")
    page = bob.get(f"/routes/{rid}/edit").data.decode()
    assert '<details class="acc" id="route-details">' in page and "addEventListener('invalid'" in page


def test_library_list_has_no_author(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", ROUTE, kind="tsd", visibility="public")
    with app.app_context():
        import db
        db.run("UPDATE routes SET author_name = 'Ann Author' WHERE id = ?", rid)
    page = client().signup("Cy", "cy@example.com").get("/").data.decode()     # visitors see group drives only
    assert "Loop" in page and "Ann Author" not in page and ">By " not in page


def test_editor_types_menu_and_tutorial_link(client, make_club):
    anon = client()                                            # visitors are asked to join first
    r = anon.get("/editor?example=sample")
    assert r.status_code == 302 and "tab=signup" in r.headers["Location"] and "example" in r.headers["Location"]
    cy = client().signup("Cy", "cy@example.com", plan="free")
    assert cy.get("/editor").headers["Location"].endswith("/create")             # no scratch editor any more
    page = cy.get("/editor?example=sample", follow_redirects=True).data.decode()   # Cy's own copy of the example
    assert 'value="tsd"' in page and 'value="drive"' in page and 'value="photo"' in page and 'value="markers"' not in page
    assert ">Create</a>" in page and ">Make sheets<" not in page and ">Make routes<" not in page
    assert 'class="tut"' not in page
    r = client().signup("Dee", "dee@example.com", plan="free").get("/editor?example=markers")   # a Premium type
    assert r.headers["Location"].endswith("/create")
    bob = client().signup("Bob", "bob@example.com", plan="free")      # Free: the paper types (plans.py)
    page = bob.get("/routes/new").data.decode()
    assert 'value="photo"' in page and 'value="poker"' in page and 'value="trail"' not in page and 'value="markers"' not in page
    ann = client().signup("Ann", "ann@example.com")                    # Premium: every type
    page = ann.get("/routes/new").data.decode()
    assert 'value="photo"' in page and 'value="trail"' in page


def test_stop_editors_hold_the_maps_place(client):
    from examples import MARKERS
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Markers", MARKERS, kind="markers")
    page = bob.get(f"/routes/{rid}/markers/M1").data.decode()
    assert 'id="map-wait"' in page
