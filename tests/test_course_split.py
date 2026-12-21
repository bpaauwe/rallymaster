"""Splitting route text into a course and an event layer, and composing it back (course.py)."""
import dataclasses
import re

import pytest

import course
import examples
import tsd


def tsd_model(text):
    """What a TSD route's text means: its header and its parsed rows (without line numbers)."""
    meta, body = tsd.extract_header(text)
    segments, errors = tsd.parse_input(body)
    rows = [[{k: v for k, v in dataclasses.asdict(r).items() if k != "line_no"} for r in s.rows] for s in segments]
    segs = [(s.kind, s.label, s.has_out, s.ends_route) for s in segments]
    return meta, segs, rows, [re.sub(r"Line \d+", "Line", e) for e in errors]


TSD = [k for k, v in examples.EXAMPLES.items() if v.get("kind", "tsd") == "tsd"]


@pytest.mark.parametrize("name", TSD)
def test_tsd_examples_round_trip(name):
    text = examples.EXAMPLES[name]["text"]
    course_text, uids, layer = course.split(text, "tsd")
    assert tsd_model(course.compose(course_text, uids, layer, "tsd")) == tsd_model(text)
    assert len(uids) == len(course.course_lines(course_text))


def test_the_course_of_a_tsd_rally():
    course_text, uids, layer = course.split(examples.EXAMPLES["sample"]["text"], "tsd")
    lines = course.course_lines(course_text)
    texts = [c["text"] for c in lines]
    # instructions and out points are the course; checkpoints, notes and sections are the layer
    assert "Left at Y" in texts and "Out point: Joe's Diner parking lot" in texts
    assert not any("Checkpoint" in t for t in texts) and not any("farm equipment" in t for t in texts)
    assert [c["section"] for c in lines[:4]] == ["odo"] * 4 and lines[4]["section"] == "route"
    assert "[ODOMETER CHECK]" in course_text and "[RALLY]" not in course_text and "TOD" not in course_text
    # hidden mileage and speeds stay with the layer
    bear = uids[texts.index("Bear left at fork (mileage hidden from participants)")]
    assert layer["lines"][bear]["hide"] is True
    oak = uids[texts.index("Right at T onto County Rd 5")]
    assert layer["lines"][oak]["rest"][0] == "35"


def test_a_course_change_carries_through():
    """A new mileage in the course changes the composed route; the layer stays as it was."""
    text = examples.EXAMPLES["sample"]["text"]
    course_text, uids, layer = course.split(text, "tsd")
    fixed = course_text.replace("7.80 | Left at Y", "7.85 | Left at Y")
    out = course.compose(fixed, uids, layer, "tsd")
    assert "7.85 | Left at Y | 25 | NEXTMIN" in out


def test_extras_follow_a_deleted_line():
    text = "[RALLY]\n1.00 | One | 30\nNOTE | Before two\n2.00 | Two\n3.00 | Three\n"
    course_text, uids, layer = course.split(text, "tsd")
    lines = course_text.splitlines()
    shorter = "\n".join(l for l in lines if "Two" not in l) + "\n"
    out = course.compose(shorter, [u for u, c in zip(uids, course.course_lines(course_text)) if c["text"] != "Two"],
                         layer, "tsd")
    assert out.index("NOTE | Before two") < out.index("3.00 | Three") and "Two" not in out.replace("Before two", "")


@pytest.mark.parametrize("name", [k for k in examples.EXAMPLES if k not in TSD])
def test_other_types_are_course_text(name):
    ex = examples.EXAMPLES[name]
    course_text, uids, layer = course.split(ex["text"], ex.get("kind"))
    assert course.compose(course_text, uids, layer, ex.get("kind")) == ex["text"]


def test_check_courses_command(app, client):
    from test_route_management import make_route
    bob = client().signup("Bob", "bob@example.com")
    for name, ex in examples.EXAMPLES.items():
        make_route(bob, name, ex["text"], kind=ex.get("kind") or "tsd")
    with app.app_context():
        assert course.check_all() == []
    out = app.test_cli_runner().invoke(args=["check-courses"]).output
    assert f"{len(examples.EXAMPLES)} of {len(examples.EXAMPLES)} course versions split and compose back the same." in out


def test_a_line_with_a_mistake_still_round_trips():
    """A bad line gives the same warning either way (its quoted text spaced differently doesn't count)."""
    text = "[RALLY]\n1.00|One|30\nx.y  |  Bad mileage\n2.00 | Two\n"
    assert course.check_version(text, "tsd") is None


def test_the_check_says_what_differs():
    text = "[RALLY]\n1.00 | One | 30\n2.00 | Two\n"
    assert "speed 30.0 became 31.0" in course.difference(text, text.replace("| 30", "| 31"))


@pytest.mark.parametrize("text", [
    "[RALLY]\nJust some words\n1.00 | One\n",                                          # a line TSD can't read
    "[BEFORE]\nMeet at Raley's\n\n[ROUTE]\n1.00 | Left on Main\n[AFTER]\nLunch\n",     # a group drive made TSD
    "[RALLY]\r\n1.00 | One | 30\r\nnote | Watch out\r\n",                              # CRLF, lower-case NOTE
    "1.00 | One | 30\n[TRANSIT]\n2.00 | Two\nOUTPOINT | 3.00 | Out | +5 | 30\n",       # lines before a header
    "[RALLY]\n1.00 | One | 30\n2.00 | CP here | | | | @CP 2\n",                         # legacy @ on general
])
def test_unusual_tsd_texts_round_trip(text):
    assert course.check_version(text, "tsd") is None


def test_line_ids_are_kept_across_revisions():
    text = examples.EXAMPLES["sample"]["text"]
    c1, u1, l1 = course.split(text, "tsd")
    texts = [c["text"] for c in course.course_lines(c1)]
    # re-measured, a line inserted, a line deleted, a typo fixed
    new = (text.replace("7.80 | Left at Y", "7.85 | Left at Y")
               .replace("9.50 | Straight at 4-way.", "9.10 | Right at the church\n9.50 | Straight at 4-way.")
               .replace("15.00 | Left at light\n", "")
               .replace("Right at T onto County Rd 5", "Right at T onto County Road 5"))
    c2, u2, l2 = course.resplit(new, "tsd", c1, u1)
    t2 = [c["text"] for c in course.course_lines(c2)]
    same = lambda a, b: u1[texts.index(a)] == u2[t2.index(b)]
    assert same("Left at Y", "Left at Y")
    assert same("Right at T onto County Rd 5", "Right at T onto County Road 5")
    assert u2[t2.index("Right at the church")] not in u1
    assert "Left at light" not in t2 and len(set(u2)) == len(u2)
    # the layer follows: speeds and NEXTMIN still on their lines
    assert l2["lines"][u2[t2.index("Left at Y")]]["rest"][:2] == ["25", "NEXTMIN"]
    assert tsd_model(course.compose(c2, u2, l2, "tsd")) == tsd_model(new)


def test_moved_lines_and_repeated_words():
    old = "[ROUTE]\n1.00 | Left at stop\n2.00 | Right at stop\n3.00 | Left at stop\n"
    c1, u1, _ = course.split(old, "drive")
    new = "[ROUTE]\n1.00 | Left at stop\n2.50 | Straight at light\n3.00 | Right at stop\n4.00 | Left at stop\n"
    u2 = course.carry(c1, u1, new)
    assert u2[0] == u1[0] and u2[2] == u1[1] and u2[3] == u1[2] and u2[1] not in u1


def test_versions_keep_their_course_and_layer(app, client):
    """Each saved version stores its course revision and layer; a version that changes only the layer
    shares the course revision; a re-measured line keeps its id."""
    import json
    from test_route_management import make_route, row
    bob = client().signup("Bob", "bob@example.com")
    text = examples.EXAMPLES["sample"]["text"]
    rid = make_route(bob, "Sample", text, kind="tsd")

    def save(t):
        bob.post(f"/routes/{rid}/save", {"title": "Sample", "data": t, "action": "new_version"})
        return row(app, "SELECT * FROM route_versions WHERE route_id = ? ORDER BY number DESC", rid)

    v1 = row(app, "SELECT * FROM route_versions WHERE route_id = ?", rid)
    v2 = save(text.replace("7.80 | Left at Y | 25", "7.80 | Left at Y | 30"))         # layer only
    v3 = save(text.replace("7.80 | Left at Y | 25", "7.85 | Left at Y | 30"))         # re-measured
    assert v1["course_revision_id"] and v2["course_revision_id"] == v1["course_revision_id"]
    assert v3["course_revision_id"] != v2["course_revision_id"]
    with app.app_context():
        c1, u1, _ = course.stored(v1["id"])
        c3, u3, l3 = course.stored(v3["id"])
    t1 = [c["text"] for c in course.course_lines(c1)]
    t3 = [c["text"] for c in course.course_lines(c3)]
    assert u1[t1.index("Left at Y")] == u3[t3.index("Left at Y")]
    assert l3["lines"][u3[t3.index("Left at Y")]]["rest"][0] == "30"
    with app.app_context():
        assert course.check_all() == []
    assert json.loads(v1["layer_json"])["kind"] == "tsd"


def test_backfill_on_start(app):
    """Versions saved before this change get their course and layer when the app starts."""
    import db
    with app.app_context():
        db.run("INSERT INTO users (email, name, password_hash, created_at) VALUES ('x@example.com', 'X', 'x', ?)", db.now())
        uid = db.one("SELECT id FROM users")["id"]
        rid = db.run("INSERT INTO routes (name, kind, owner_user_id, visibility, created_at, updated_at) "
                     "VALUES ('Old', 'tsd', ?, 'private', ?, ?)", uid, db.now(), db.now())
        vid = db.run("INSERT INTO route_versions (route_id, number, text, created_at) VALUES (?, 1, ?, ?)",
                     rid, examples.EXAMPLES["simple"]["text"], db.now())
        assert db.one("SELECT course_revision_id FROM route_versions WHERE id = ?", vid)["course_revision_id"] is None
        con = db.get()
        course.migrate(con)
        assert db.one("SELECT course_revision_id FROM route_versions WHERE id = ?", vid)["course_revision_id"]
        assert course.check_all() == []


def test_the_course_page(app, client):
    from test_route_management import make_route, row
    bob = client().signup("Bob", "bob@example.com")
    text = examples.EXAMPLES["sample"]["text"]
    rid = make_route(bob, "Sample", text, kind="tsd")
    page = bob.get(f"/routes/{rid}/course").get_data(as_text=True)
    assert "[ODOMETER CHECK]" in page and "7.80 | Left at Y" in page and "NEXTMIN" not in page
    assert f"/routes/{rid}/course" in bob.get(f"/routes/{rid}").get_data(as_text=True)
    with app.app_context():
        c, _, _ = course.stored(row(app, "SELECT current_version_id AS v FROM routes WHERE id = ?", rid)["v"])
    bob.post(f"/routes/{rid}/course", {"course": c.replace("7.80 | Left at Y", "7.85 | Left at Y"), "note": "Re-measured"})
    now = row(app, "SELECT v.text, v.note FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    assert "7.85 | Left at Y | 25 | NEXTMIN" in now["text"] and now["note"] == "Re-measured"
    assert tsd_model(now["text"]) != tsd_model(text) and "CP 1" in now["text"]


@pytest.mark.parametrize("name", TSD)
def test_table_rows_round_trip(name):
    text = examples.EXAMPLES[name]["text"]
    assert tsd_model(course.table_text(course.table_rows(text))) == tsd_model(text)


def test_table_rows_kinds():
    rows = course.table_rows(examples.EXAMPLES["sample"]["text"])
    types = {r["type"] for r in rows}
    assert {"line", "out", "cp", "note", "section"} <= types
    out = next(r for r in rows if r["type"] == "out")
    assert out["outtime"].startswith("TOD") and out["text"] == "Out point: Joe's Diner parking lot"
    # a pipe or a line break typed in a cell can't break the line
    assert course.table_text([{"type": "line", "mileage": "1.00", "text": "Left | at\nstop", "speed": "30"}]) \
        == "1.00 | Left / at stop | 30\n"


def test_the_table_editor(app, client):
    import json
    from test_route_management import make_route, row
    bob = client().signup("Bob", "bob@example.com")
    text = examples.EXAMPLES["sample"]["text"]
    rid = make_route(bob, "Sample", text, kind="tsd")
    page = bob.get(f"/routes/{rid}/table").get_data(as_text=True)
    assert 'id="tt-data"' in page and "Left at Y" in page and f"/routes/{rid}/table" in bob.get(f"/routes/{rid}").get_data(as_text=True)
    rows = course.table_rows(text)
    i = next(k for k, r in enumerate(rows) if r.get("text") == "Left at Y")
    rows.insert(i + 1, {"type": "line", "mileage": "7.95", "text": "Straight at the church"})     # add a line
    del rows[next(k for k, r in enumerate(rows) if r.get("text") == "Left at light")]           # delete one
    rows[i]["speed"] = "28"
    bob.post(f"/routes/{rid}/table", {"rows": json.dumps(rows), "note": "Church"})
    v = row(app, "SELECT v.* FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", rid)
    assert v["number"] == 2 and v["note"] == "Church"
    assert "7.80 | Left at Y | 28 | NEXTMIN" in v["text"] and "7.95 | Straight at the church" in v["text"]
    assert "Left at light" not in v["text"] and "Title: Sample" in v["text"]
    with app.app_context():
        assert course.check_all() == []


def test_the_table_in_an_event_copy(app, client):
    import json
    from test_route_management import make_route, row
    from test_event_copies import premium, event_route
    bob = client().signup("Bob", "bob@example.com")
    text = examples.EXAMPLES["sample"]["text"]
    rid = make_route(bob, "Sample", text, kind="tsd", visibility="public")
    ann = client().signup("Ann", "ann@example.com")
    premium(app, "ann@example.com")
    ann.post("/events/new", {"club_id": "personal", "route_id": rid, "title": "Ann's TSD", "event_date": "2030-12-06"})
    eid = row(app, "SELECT id FROM events")["id"]
    ann.post(f"/events/{eid}/route/own-copy")
    cid = event_route(app, eid)["id"]
    assert 'data-locked="1"' in ann.get(f"/routes/{cid}/table").get_data(as_text=True)
    import routeinfo
    rows = course.table_rows(routeinfo.body(row(app, "SELECT v.text FROM routes r JOIN route_versions v "
                                                            "ON v.id = r.current_version_id WHERE r.id = ?", cid)["text"]))
    i = next(k for k, r in enumerate(rows) if r.get("text") == "Left at Y")
    rows[i]["speed"] = "28"                                                    # the layer: fine
    rows.insert(i + 1, {"type": "cp", "mileage": "7.90", "text": "Checkpoint 9", "general": "CP 9"})
    ann.post(f"/routes/{cid}/table", {"rows": json.dumps(rows)})
    t = row(app, "SELECT v.text FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?", cid)["text"]
    assert "Left at Y | 28" in t and "7.90 | Checkpoint 9 | | | | CP 9" in t
    rows[i]["mileage"] = "7.70"                                                # the course: refused
    r = ann.post(f"/routes/{cid}/table", {"rows": json.dumps(rows)}, follow_redirects=True)
    assert "Not saved" in r.get_data(as_text=True)
