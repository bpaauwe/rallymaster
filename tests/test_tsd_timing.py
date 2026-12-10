"""Live TSD timing, step 2: checkpoint kinds in the route, and each car's due times (tsd.py, tsd_timing.py)."""
import tsd
import tsd_timing as tt

ROUTE = """[RALLY]
OUTPOINT | 0.00 | Out: Joe's Diner | TOD 09:50 | 30
2.00 | Left at the Y | | | | CP 1
3.00 | Right at the barn | | | | TIME CHECK | 38.9,-121 | Compare with your clock
 | Mill Rd | | | | CP 2 off course | 38.91,-121.01 | Wrong road: turn around
4.00 | Left at the church | | | | CP 3
5.00 | Pass the school | | | | CP 4 from out
OUTPOINT | 6.00 | Out: Fire Station | NEXTMIN | 60
7.00 | Right | | | | CP 5
"""


def hms(s):
    h, m = s.split(":")[:2]
    sec = s.split(":")[2] if s.count(":") == 2 else 0
    return int(h) * 3600 + int(m) * 60 + int(sec)


def test_kinds_and_messages():
    segs, errors = tt.timed_route(ROUTE)
    assert errors == []
    cps = [(r.line_no, r.cp_kind, r.cp_sec, r.message, r.where) for s in segs for r in s.rows if r.is_cp]
    assert cps == [(3, "last", 240, "", None), (4, "check", 120, "Compare with your clock", (38.9, -121.0)),
                   (5, "off", None, "Wrong road: turn around", (38.91, -121.01)), (6, "last", 120, "", None),
                   (7, "out", 600, "", None), (9, "last", 60, "", None)]


def test_set_cp_kind():
    assert tsd.set_cp_kind("CP 2 - hidden", "out") == "CP 2 from out - hidden"
    assert tsd.set_cp_kind("CP 2 from out - hidden", "last") == "CP 2 - hidden"
    assert tsd.set_cp_kind("CP 2", "off") == "CP 2 off course"
    assert tsd.set_cp_kind("CP 2 - hidden", "check") == "TIME CHECK - hidden"
    assert tsd.set_cp_kind("TIME CHECK", "last") == "CP"
    for g in ("CP 2", "CP 2 from out", "CP 2 off course", "TIME CHECK"):
        for k in tsd.CP_KINDS:
            row = tsd._finish(tsd.Row(1, 1.0, "x", general=tsd.set_cp_kind(g, k)))
            assert row.is_cp and row.cp_kind == k, (g, k)


def test_due_times_tod_and_chains():
    segs, _ = tt.timed_route(ROUTE)
    out7 = hms("09:57:00")                               # TOD 09:50 + car 7
    due = tt.due_times(segs, 7)
    assert due[3] == out7 + 240 and due[4] == due[3] + 120 and due[5] is None
    assert due[7] == out7 + 600                          # from the out
    assert 9 not in due or due[9] is None                # NEXTMIN: not reached yet
    # 3 s late at CP 1: the time check and CP 3 are timed from when it really passed
    due = tt.due_times(segs, 7, passed={3: out7 + 243})
    assert due[4] == out7 + 243 + 120 and due[6] == due[4] + 120 and due[7] == out7 + 600
    # the time check counts as "the last checkpoint" too
    due = tt.due_times(segs, 7, passed={3: out7 + 240, 4: out7 + 365})
    assert due[6] == out7 + 365 + 120


def test_nextmin():
    segs, _ = tt.timed_route(ROUTE)
    assert tt.nextmin_out(hms("10:24:50"), 15) == hms("10:26:00")
    assert tt.nextmin_out(hms("10:24:20"), 30) == hms("10:25:00")
    assert tt.nextmin_out(hms("10:24:20"), 30, taken={hms("10:25:00"), hms("10:26:00")}) == hms("10:27:00")
    out = hms("10:30:00")
    assert tt.due_times(segs, 7, outs={8: out})[9] == out + 60


def test_sheets_show_the_kinds(client):
    from test_route_management import make_route
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", ROUTE, kind="tsd")
    import json
    import re
    r = bob.c.post("/generate", data={"data": ROUTE, "mode": "master", "kind": "tsd"})
    page = r.data.decode()
    assert "(CP from out)" in page and "(TC)" in page and "off course" in page
    import io
    import pypdf
    pdf = bob.get(f"/routes/{rid}/download/participant.pdf").data
    part = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
    assert "Left at the Y" not in part and "Mill Rd" not in part and "Wrong road" not in part and "Fire Station" in part
    csv = bob.get(f"/routes/{rid}/download/checkpoints").data.decode("utf-8-sig").splitlines()
    assert "TC 1,Right at the barn,3.00,38.900000,-121.000000,Time check,,Compare with your clock" in csv
    assert "CP 2,Mill Rd,,38.910000,-121.010000,Off-course checkpoint,,Wrong road: turn around" in csv
    assert 'CP 4,Pass the school,5.00,,,"Timing control, from the out",,' in csv
    del json, re


def test_checkpoints_page(app, client):
    """The Checkpoints page: a list and a map; one at a time, its kind, message, position (a pair pasted into
    Latitude is split), pin, radius and direction, kept as drafts until Save version."""
    from test_route_management import make_route, row
    bob = client().signup("Bob", "bob@example.com")
    rid = make_route(bob, "Loop", ROUTE, kind="tsd")
    page = bob.get(f"/routes/{rid}/checkpoints").data.decode()
    assert page.count('<li id="cp') == 8 and 'id="cp-map"' in page
    assert f'href="/routes/{rid}/checkpoints"' in bob.get(f"/routes/{rid}").data.decode()
    one = bob.get(f"/routes/{rid}/checkpoints/3").data.decode()
    assert 'name="kind"' in one and 'id="radius_ft"' in one and 'name="dir_mode"' in one and 'id="adj-start"' in one
    out = bob.get(f"/routes/{rid}/checkpoints/2").data.decode()
    assert 'name="kind"' not in out and 'name="dir_mode"' not in out and 'id="radius_ft"' in out    # an out point
    assert 'name="note"' not in one
    vid = row(app, "SELECT current_version_id AS v FROM routes")["v"]
    base = {"radius_ft": "200", "dir_mode": "any"}
    bob.post(f"/routes/{rid}/checkpoints/3", dict(base, kind="out", message="Nice | work", lat="38.95, -121.02",
                                                     radius_ft="150", dir_mode="set", direction="45"))
    bob.post(f"/routes/{rid}/checkpoints/4", dict(base, kind="check", message="Compare with your clock", lat="38.9", lon="-121"))
    bob.post(f"/routes/{rid}/checkpoints/5", dict(base, kind="off", message="Wrong road: turn around", lat="38.91", lon="-121.01",
                                                     adj_lat="38.9101", adj_lon="-121.0102"))
    bob.post(f"/routes/{rid}/checkpoints/6", dict(base, kind="check"))
    bob.post(f"/routes/{rid}/checkpoints/2", dict(base, lat="38.80", lon="-121.10", message="Leave on your minute"))
    assert row(app, "SELECT current_version_id AS v FROM routes")["v"] == vid                  # drafts, no version yet
    page = bob.get(f"/routes/{rid}/checkpoints").data.decode()
    assert "4 changes</b> not saved" in page and "heading northeast" in page
    r = bob.post(f"/routes/{rid}/checkpoints/7", dict(base, radius_ft="5"))
    assert r.status_code == 400 and "The radius must be" in r.data.decode()
    bob.post(f"/routes/{rid}/checkpoints/save", {"action": "save"})
    text = row(app, "SELECT text FROM route_versions WHERE id = (SELECT current_version_id FROM routes)")["text"]
    lines = text.splitlines()
    assert "OUTPOINT | 0.00 | Out: Joe's Diner | TOD 09:50 | 30 |  |  | 38.800000,-121.100000 | Leave on your minute" in lines
    assert "2.00 | Left at the Y | | | | CP 1 from out | 38.950000,-121.020000 r=150ft dir=45 | Nice / work" in lines
    assert "4.00 | Left at the church | | | | TIME CHECK" in lines
    assert "3.00 | Right at the barn | | | | TIME CHECK | 38.9,-121 | Compare with your clock" in lines     # unchanged
    assert " | Mill Rd | | | | CP 2 off course | 38.910000,-121.010000 pin=38.910100,-121.010200 | Wrong road: turn around" in lines
    assert row(app, "SELECT COUNT(*) n FROM tsd_cp_drafts")["n"] == 0
    import routeinfo
    segs, errors = tt.timed_route(routeinfo.split_header(text)[1])
    r5 = next(r for s in segs for r in s.rows if r.line_no == 5)
    assert r5.where == (38.9101, -121.0102) and r5.captured == (38.91, -121.01)            # the pin counts
    bob.post(f"/routes/{rid}/checkpoints/3", dict(base, kind="out"))                       # a draft on an old version...
    with app.app_context():
        import db
        db.run("UPDATE tsd_cp_drafts SET base_version_id = 1")
    assert "made on an older version" in bob.get(f"/routes/{rid}/checkpoints", follow_redirects=True).data.decode()
    ann = client().signup("Ann", "ann@example.com")
    assert ann.get(f"/routes/{rid}/checkpoints").status_code == 403
    drive_rid = make_route(bob, "Drive", "[ROUTE]\n0.00 | Start", kind="drive")
    assert bob.get(f"/routes/{drive_rid}/checkpoints").status_code == 404


def test_position_options_and_a_nextmin_pause():
    """A position field's radius, direction and pin; and NEXTMIN in a line's pause field, an out point for live
    timing: the section splits there."""
    import measuring
    import tsd
    p, problems = tsd.parse_position("38.9,-121.0 r=150ft dir=45 pin=38.91,-121.01")
    assert p == {"where": (38.9, -121.0), "pin": (38.91, -121.01), "radius_ft": 150, "direction": 45.0} and problems == []
    assert tsd.parse_position("38.9,-121 r=5ft")[1] and tsd.parse_position("38.9,-121 wobble")[1]
    assert tsd.fmt_position(**p) == "38.900000,-121.000000 r=150ft dir=45 pin=38.910000,-121.010000"
    route = """[RALLY]
OUTPOINT | 0.00 | Out | TOD 09:50 | 30
2.00 | Left at the Y | | | | CP 1 | 38.9,-121.0 r=150ft
3.00 | Stop at the store | | NEXTMIN | | | 38.92,-121.0
4.00 | Left | | | | CP 2
5.00 | Right | | | | CP 3 from out
"""
    segs, errors = tt.timed_route(route)
    assert errors == [] and len(segs) == 2 and segs[1].rows[0].is_out and segs[1].rows[0].out_kind == "nextmin"
    assert [(r.line_no, r.cp_sec) for r in segs[1].rows if r.is_cp] == [(5, 120), (6, 240)]
    assert tt.due_times(segs, 7, {4: 36000}) == {3: 9 * 3600 + 57 * 60 + 240, 5: 36120, 6: 36240}
    assert [(c["n"], c["out"]) for c in measuring.checkpoints(route) if c["kind"] == "outpoint"] == [("Out point", "TOD"), ("Out point", "NEXTMIN")]
    moved = measuring.set_fields(route, "tsd", {3: ("39.000000,-121.500000", None)})
    assert "CP 1 | 39.000000,-121.500000 r=150ft" in moved                                  # measuring keeps the radius


def test_nextmin_still_to_come():
    # arrived 10:24:55 with no wait, seen at 10:25:03: not 10:25:00, already gone
    assert tt.nextmin_out(hms("10:24:55"), 0, not_before=hms("10:25:03")) == hms("10:26:00")
    assert tt.nextmin_out(hms("10:24:20"), 30, not_before=hms("10:24:25")) == hms("10:25:00")
