"""The checkpoint positions report (tsd_report.py): where the teams' phones passed each checkpoint, from
the GPS readings they send with each time."""
import json
import math

from test_route_management import row
from test_tsd_live import post_json, running

LON_M = math.cos(math.radians(38.9)) * 111320          # meters in a degree of longitude here


def across(east_m, lat=38.90, lon=-121.00):
    """Evidence for a car driving north past (lat, lon), east_m meters east of it."""
    x = lon + east_m / LON_M
    return [[lat - 0.0005, x, 1000], [lat + 0.0005, x, 3000]]


def test_a_checkpoint_set_off_the_road(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    # CP 1 (line 3, at 38.90,-121.00): both cars pass about 40 m east of it; CP 2 (line 5): right on it
    post_json(p7, "/team/tsd/times", {"times": [{"line": 3, "at": 36000, "evidence": across(38)},
                                                {"line": 5, "at": 36600, "evidence": across(3, 38.95, -121.02)}]})
    post_json(p12, "/team/tsd/times", {"times": [{"line": 3, "at": 36060, "evidence": across(44)},
                                                 {"line": 5, "at": 36660, "evidence": across(-2, 38.95, -121.02)}]})
    page = bob.get(f"/events/{eid}/tsd/positions").get_data(as_text=True)
    cp1 = page[page.index('id="cp3"'):page.index('id="cp4"')]
    assert "Position looks off" in cp1 and "Passes</dt><dd>2" in cp1 and "east of the position" in cp1
    assert "Move its pin there" in cp1 and "38.900000, -120.99952" in cp1          # 41 m east: the median
    cp2 = page[page.index('id="cp5"'):]
    assert "Looks right" in cp2 and "Position looks off" not in cp2
    assert "1 checkpoint to look at" in bob.get(f"/events/{eid}").get_data(as_text=True)
    # moving the pin: a change on the Checkpoints page, the captured position kept
    r = bob.post(f"/events/{eid}/tsd/positions/3/pin")
    assert r.status_code == 302
    v = json.loads(row(app, "SELECT values_json FROM tsd_cp_drafts WHERE line = 3")["values_json"])
    assert (v["lat"], v["lon"]) == (38.9, -121.0) and abs(v["adj_lon"] - (-121.0 + 41 / LON_M)) < 0.00002
    assert abs(v["adj_lat"] - 38.9) < 0.00001


def test_a_phone_that_missed_one(app, client, make_club):
    bob, eid, (p7, p12) = running(app, client, make_club)
    post_json(p7, "/team/tsd/times", {"times": [{"line": 3, "at": 36000, "evidence": across(10)},
                                                {"line": 5, "at": 36600, "evidence": across(0, 38.95, -121.02)}]})
    post_json(p12, "/team/tsd/times", {"times": [{"line": 5, "at": 36660, "evidence": across(1, 38.95, -121.02)}]})
    page = bob.get(f"/events/{eid}/tsd/positions").get_data(as_text=True)
    cp1 = page[page.index('id="cp3"'):page.index('id="cp4"')]
    assert "Some phones missed it" in cp1 and "Gravel Travelers" in cp1 and "Move its pin there" not in cp1


def test_only_organizers(app, client, make_club):
    bob, eid, (p7, _) = running(app, client, make_club)
    assert client().signup("Cy", "cy@example.com").get(f"/events/{eid}/tsd/positions").status_code == 404
    assert p7.get(f"/events/{eid}/tsd/positions").status_code in (302, 404)
    page = bob.get(f"/events/{eid}/tsd/positions").get_data(as_text=True)
    assert "No times yet" in page and "No passes yet" in page
    bob.post(f"/events/{eid}/timing", {"action": "switch", "timing": "richta"})
    assert bob.get(f"/events/{eid}/tsd/positions").status_code == 404           # Richta times it: no readings
