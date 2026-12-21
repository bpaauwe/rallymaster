"""Printing a route: the Print page (straight to the print dialog), the map, the route editors' print card
(preview first) and the preview page around the sheets."""
import json
import re

from test_route_management import DRIVE, make_route

PLACED = ("[ROUTE]\n1.0 | Left at the oak | | 39.10,-121.10\nNOTE | Watch for deer\n"
          "2.0 | Right at the barn | | 39.12,-121.05\n3.0 | Finish at the cafe\n")


def form_fields(page):
    """The print form's fields as the browser would send them (first sheet, defaults)."""
    form = page[page.index("data-print-form"):page.index("</form>", page.index("data-print-form"))]
    data = {"data": re.search(r'<textarea name="data" hidden>(.*?)</textarea>', form, re.S).group(1),
            "extra_info": "", "mode": re.search(r'name="mode" value="(\w+)" checked', form).group(1)}
    for name, value in re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', form):
        data[name] = value
    data["title"] = re.search(r'name="title" value="([^"]*)"', form).group(1)
    return data


def test_print_page_prints_straight_away(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Oak Loop", PLACED, kind="drive", visibility="public")
    page = client().get(f"/routes/{rid}/print").get_data(as_text=True)
    assert ">Print Course</h1>" in page and "Get a printable copy of this course." in page
    assert 'id="pr-name">Oak Loop</h2>' in page and "mini-map" in page                    # the route at a glance
    assert "data-direct" in page and 'name="autoprint" value="1"' in page and 'target="pr-frame"' in page
    assert 'value="participant" checked' in page and 'value="map"' in page                # Driver sheet and Map
    for opt in ("show_leg", "hide_headings", "hide_miles"):                               # More options
        assert f'name="{opt}"' in page
    assert "data-pdf" in page and "Download PDF" in page
    assert f'href="/routes/{rid}"' in page and "View Course Details" in page
    sheet = client().post("/generate", data=form_fields(page)).get_data(as_text=True)
    assert "Left at the oak" in sheet and "window.print()" in sheet                          # prints itself
    assert 'class="sb-bar"' in sheet                                                      # the preview frame
    assert "window.print()" not in client().post("/generate", data=dict(form_fields(page), autoprint="")).get_data(as_text=True)


def test_map_only_for_routes_with_positions(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Plain Loop", DRIVE, kind="drive", visibility="public")
    page = client().get(f"/routes/{rid}/print").get_data(as_text=True)
    assert 'value="map"' not in page and "data-print-form" in page
    assert client().post(f"/routes/{rid}/map").status_code == 404


def test_map_page(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Oak Loop", PLACED, kind="drive", visibility="public")
    visitor = client()
    r = visitor.post(f"/routes/{rid}/map", data={"title": "Saturday Drive", "event_date": "2026-12-19", "autoprint": "1"},
                     csrf=False)                        # like the sheets, the print form carries no form token
    page = r.get_data(as_text=True)
    assert r.status_code == 200 and "<h1>Saturday Drive</h1>" in page and "December 19, 2026" in page
    assert json.loads(re.search(r"data-points='([^']*)'", page).group(1)) == [[39.1, -121.1], [39.12, -121.05]]
    marks = json.loads(re.search(r"data-marks='([^']*)'", page).group(1))
    assert [(m["n"], m["at"]) for m in marks] == [(1, [39.1, -121.1]), (2, [39.12, -121.05])]   # driver sheet numbers
    assert "numbered as on the driver sheet" in page and "window.autoPrint" in page
    # without its script the form still gets there: /generate passes a map on, keeping the POST
    r = visitor.post("/generate", data={"mode": "map", "route_id": str(rid), "title": "x"})
    assert r.status_code == 307 and r.headers["Location"].endswith(f"/routes/{rid}/map")
    assert visitor.post("/pdf", data={"mode": "map", "route_id": str(rid)}).status_code == 400
    private = make_route(bob, "Secret", PLACED, kind="drive")
    assert client().signup("Cy", "cy@example.com").post(f"/routes/{private}/map").status_code == 404


def test_editors_print_card_previews_first(app, client):
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Oak Loop", PLACED, kind="drive", visibility="public")
    page = bob.get(f"/routes/{rid}").get_data(as_text=True)
    card = page[page.index('id="print"'):page.index("</form>", page.index('id="print"'))]
    assert "data-print-form" in card and "data-direct" not in card and 'target="_blank"' in card
    assert 'name="autoprint"' not in card and ">Preview</span>" in card
    assert 'value="measure"' in card and 'value="map"' in card                           # every sheet, and the map
    sheet = bob.post("/generate", data=dict(form_fields(page[page.index('id="print"'):]), data="[ROUTE]\n1.0 | Left\nbad | line\n")).get_data(as_text=True)
    assert 'class="sb-err"' in sheet and "Problems found" in sheet and "window.print()" not in sheet
