"""The one-off import from the old route database: tools/export_old_routes.py, then
`flask import-routes`."""
import json
import os
import sqlite3
import subprocess
import sys

from test_route_management import row

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT = os.path.join(os.path.dirname(HERE), "tsd_rally", "tools", "export_old_routes.py")

OLD_SCHEMA = """CREATE TABLE routes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        date TEXT,
        owner TEXT NOT NULL,
        description TEXT,
        route TEXT,
        footer TEXT,
        info TEXT,
        map_url, TEXT,
        map, BLOB,
        distance REAL,
        duration TEXT,
        rating INTEGER,
        public INTEGER
        );"""

FOOTHILLS = """0.0|Right out of the parking lot onto Main St|
1.2|Left at the signal onto Oak Rd|watch the speed bump
-|REGROUP at the vista|
CP|Checkpoint 1 at the barn|
RM|Sweep car waits here 5 minutes|
5.6|Right onto Ridge Rd|
|Stay in the right lane|
8.95|Finish at the market|"""


def make_old_db(path):
    con = sqlite3.connect(path)
    con.execute(OLD_SCHEMA)
    con.execute("INSERT INTO routes (title, date, owner, description, route, footer, info, map_url, map, distance, "
                "duration, rating, public) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("Foothills Loop", "2019-05-04", "J. Founder", "Meet at the market at 8:30.\n\nCoffee provided.",
                 FOOTHILLS, "Lunch at the diner.", "An easy loop through the foothills.",
                 "https://maps.example.com/loop", b"\x89PNG...", 41.4, "1:30", 4, 1))
    con.execute("INSERT INTO routes (title, owner, route, distance, duration, public) VALUES (?,?,?,?,?,?)",
                ("Delta Run", "A. Member", "x.y|Odd mileage|\n2.0|Left at the levee|", None, "90 min", 0))
    con.commit()
    con.close()


def test_export_then_import(app, client, tmp_path):
    client().signup("Bob", "bpaauwe@yahoo.com")
    old = tmp_path / "old.db"
    make_old_db(old)
    out = tmp_path / "routes.json"
    r = subprocess.run([sys.executable, EXPORT, "--sqlite", str(old), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    recs = json.loads(out.read_text())
    assert len(recs) == 2 and recs[0]["has_map"] is True and "map" not in recs[0]

    runner = app.test_cli_runner()
    dry = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert "would add  Foothills Loop  [old 1]  public, 41.4 mi" in dry.output
    assert "checkpoint line" in dry.output and "rally master only line" in dry.output
    assert "unreadable mileage 'x.y'" in dry.output and "Nothing was saved" in dry.output
    assert "would add  Delta Run  [old 2]  private, no distance" in dry.output and "set it in Route details" in dry.output
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 0

    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert res.exit_code == 0, res.output
    r1 = row(app, "SELECT * FROM routes WHERE name = 'Foothills Loop'")
    assert (r1["kind"], r1["author_name"], r1["visibility"]) == ("drive", "J. Founder", "public")
    assert r1["description"] == ""
    assert "route 1, dated 2019-05-04" in r1["attribution_note"]
    v = row(app, "SELECT * FROM route_versions WHERE route_id = ?", r1["id"])
    assert (r1["distance"], r1["driving_time_s"]) == (41.4, 5400)            # editable in Route details
    assert v["distance_mi"] == 8.95 and v["perfect_time_s"] is None          # what the mileages give
    assert v["extra_info"] == "An easy loop through the foothills."
    text = v["text"]
    assert text.startswith("Type: Group drive\nTitle: Foothills Loop\n\n[BEFORE]\nMeet at the market at 8:30.\n\nCoffee provided.")
    assert "NOTE | REGROUP at the vista" in text and "# CP (checkpoint): Checkpoint 1 at the barn" in text
    assert "1.2 | Left at the signal onto Oak Rd | watch the speed bump" in text
    assert "[AFTER]\nLunch at the diner.\n\nMap: https://maps.example.com/loop" in text
    assert v["n_instructions"] == 5          # the note, CP and RM lines are not numbered
    r2 = row(app, "SELECT * FROM routes WHERE name = 'Delta Run'")
    assert r2["visibility"] == "private"
    assert (r2["distance"], r2["driving_time_s"]) == (None, 5400)

    # the imported routes work in the app, and keep their distance and time when edited
    bob = client(); bob.login("bpaauwe@yahoo.com")
    page = client().get(f"/routes/{r1['id']}").data
    assert b"Driving time" in page and b"1 h 30 min" in page and b"41.40 mi" in page
    assert bob.get(f"/routes/{r1['id']}/download/participant.pdf").data.startswith(b"%PDF-")
    bob.post(f"/routes/{r2['id']}/save", {"title": "Delta Run", "data": "[ROUTE]\n| Left at the levee\n"})
    assert row(app, "SELECT driving_time_s FROM routes WHERE id = ?", r2["id"])["driving_time_s"] == 5400

    again = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert "skip  Foothills Loop  [old 1] (already imported)" in again.output
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 2


def test_unknown_owner(app, tmp_path):
    out = tmp_path / "r.json"
    out.write_text("[]")
    res = app.test_cli_runner().invoke(args=["import-routes", str(out), "--owner", "nobody@example.com"])
    assert res.exit_code != 0 and "No account has the email" in res.output


def test_durations():
    from importer import parse_duration
    for s, want in [("1:30", 5400), ("1:30:15", 5415), ("90", 5400), ("90 min", 5400), ("1.5 h", 5400),
                    ("1 hr 30 min", 5400), ("2 hours", 7200), ("", None), ("about an hour", None)]:
        assert parse_duration(s) == want, s


def test_rerun_moves_info_out_of_the_description(app, client, tmp_path):
    """Routes imported by the first version had `info` in the description: a re-run moves it."""
    client().signup("Bob", "bpaauwe@yahoo.com")
    out = tmp_path / "routes.json"
    out.write_text(json.dumps([{"id": 7, "title": "Quiz Drive", "owner": "J. Founder", "route": "1.0|Left|",
                                "info": "Answers:\n- 1. Red barn\n- 2. **Seven** cows"}]))
    runner = app.test_cli_runner()
    runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    import db
    with app.app_context():          # what the first version did
        db.run("UPDATE routes SET description = 'Answers: - 1. Red barn - 2. **Seven** cows'")
        db.run("UPDATE route_versions SET extra_info = ''")
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert "info moved from the description" in res.output
    assert row(app, "SELECT description FROM routes")["description"] == ""
    assert row(app, "SELECT extra_info FROM route_versions")["extra_info"] == "Answers:\n- 1. Red barn\n- 2. **Seven** cows"
    # an edited description is left alone
    with app.app_context():
        db.run("UPDATE routes SET description = 'My own words'")
        db.run("UPDATE route_versions SET extra_info = ''")
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert "moved" not in res.output and row(app, "SELECT description FROM routes")["description"] == "My own words"


def test_html_to_markup():
    from htmlmarkup import to_markup, to_markup_inline
    cases = {
        "<p><b>Start:</b> Bel Air Market<br>Coffee at 8:30</p><p>We leave at <strong>9:00 sharp</strong>.</p>":
            "**Start:** Bel Air Market\nCoffee at 8:30\n\nWe leave at **9:00 sharp**.",
        "<ul><li>Lunch</li><li>Map <a href='https://maps.example.com/x'>here</a></li></ul>":
            "- Lunch\n- Map here (https://maps.example.com/x)",
        "<h3>Answers</h3><ol><li>Red barn</li><li><i>Seven</i> cows</li></ol>": "**Answers**\n\n1. Red barn\n2. *Seven* cows",
        "Meet at 8:30.\n\n<b>Lunch</b> at noon &amp; coffee": "Meet at 8:30.\n\n**Lunch** at noon & coffee",
        "Fish &amp; chips": "Fish & chips",
        "<table><tr><th>Q</th><th>A</th></tr><tr><td>1</td><td>Red barn</td></tr></table>": "Q | A\n1 | Red barn",
        "<div>One<br/>Two <em> three </em></div><script>x()</script><hr><p>After&nbsp;rule</p>": "One\nTwo *three*\n\nAfter rule",
        "plain text\nsecond line": "plain text\nsecond line",
    }
    for html, want in cases.items():
        assert to_markup(html) == want, html
    assert to_markup_inline("Left at <b>Oak</b><br>watch for deer") == "Left at **Oak**\\nwatch for deer"


def test_import_converts_html_and_update_refreshes(app, client, tmp_path):
    client().signup("Bob", "bpaauwe@yahoo.com")
    recs = [{"id": 1, "title": "Html Drive", "owner": "J. Founder", "description": "<p>Meet at <b>8:30</b>.</p><p>Coffee.</p>",
             "route": "1.0|Left at <b>Oak</b>|\n2.0|Right|", "footer": "<ul><li>Lunch</li></ul>",
             "info": "<h3>Answers</h3><ol><li>Red barn</li></ol>"},
            {"id": 2, "title": "Edited Drive", "owner": "J. Founder", "route": "1.0|Left|", "info": "<b>A</b>"}]
    out = tmp_path / "routes.json"
    out.write_text(json.dumps(recs))
    runner = app.test_cli_runner()
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert "HTML in the description was turned into markup" in res.output
    v = row(app, "SELECT v.* FROM route_versions v JOIN routes r ON r.id = v.route_id WHERE r.name = 'Html Drive'")
    assert "[BEFORE]\nMeet at **8:30**.\n\nCoffee.\n" in v["text"] and "1.0 | Left at **Oak**" in v["text"]
    assert "[AFTER]\n- Lunch" in v["text"] and v["extra_info"] == "**Answers**\n\n1. Red barn"
    assert b"<strong>8:30</strong>" in client().post("/generate", {"kind": "drive", "data": v["text"]}, csrf=False).data

    # pretend the first import had no HTML conversion, and that route 2 was edited in the app since
    import db
    with app.app_context():
        db.run("UPDATE route_versions SET extra_info = '<b>raw</b>'")
        db.run("UPDATE routes SET updated_at = '2999-01-01 00:00:00' WHERE name = 'Edited Drive'")
    dry = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--update", "--dry-run"])
    assert "would update  Html Drive  [old 1]" in dry.output and "skip  Edited Drive  [old 2] (edited since" in dry.output
    assert row(app, "SELECT extra_info FROM route_versions WHERE route_id = 1")["extra_info"] == "<b>raw</b>"
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--update"])
    assert "update  Html Drive" in res.output
    assert row(app, "SELECT extra_info FROM route_versions WHERE route_id = 1")["extra_info"] == "**Answers**\n\n1. Red barn"
    assert row(app, "SELECT extra_info FROM route_versions WHERE route_id = 2")["extra_info"] == "<b>raw</b>"
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 2


def test_update_fills_distance_and_time_on_edited_routes(app, client, tmp_path):
    client().signup("Bob", "bpaauwe@yahoo.com")
    out = tmp_path / "routes.json"
    out.write_text(json.dumps([{"id": 3, "title": "Edited", "owner": "X", "route": "| Left", "distance": 12.5, "duration": "45 min"}]))
    runner = app.test_cli_runner()
    runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    import db
    with app.app_context():
        db.run("UPDATE routes SET distance = NULL, driving_time_s = NULL, updated_at = '2999-01-01 00:00:00'")
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--update"])
    assert "set its distance and driving time" in res.output
    assert (row(app, "SELECT distance FROM routes")["distance"], row(app, "SELECT driving_time_s FROM routes")["driving_time_s"]) == (12.5, 2700)


PLAIN = """Leave the lot and turn right on Main
1.2|Left at Oak
Go straight through two lights
-|Regroup at the gas station
Turn left at the barn|watch for deer
x.y|Odd mileage line
5.0|Finish"""


def test_lines_without_a_mileage_are_kept(app, client, tmp_path):
    client().signup("Bob", "bpaauwe@yahoo.com")
    out = tmp_path / "routes.json"
    out.write_text(json.dumps([{"id": 1, "title": "Old Style", "owner": "X", "route": PLAIN, "distance": 0}]))
    res = app.test_cli_runner().invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    text = row(app, "SELECT text FROM route_versions")["text"]
    for line in ("| Leave the lot and turn right on Main", "1.2 | Left at Oak", "| Go straight through two lights",
                 "NOTE | Regroup at the gas station", "| Turn left at the barn | watch for deer",
                 "| Odd mileage line | old mileage x.y", "5.0 | Finish"):
        assert line in text, line
    r = row(app, "SELECT * FROM routes")
    assert r["distance"] is None                                   # 0 in the old database: left blank
    assert row(app, "SELECT distance_mi, n_instructions FROM route_versions")["distance_mi"] == 3.8
    assert row(app, "SELECT n_instructions FROM route_versions")["n_instructions"] == 6
    assert "starts with 'Turn left at the barn' instead of a mileage" in res.output


def test_reimport_edited_keeps_the_edits_in_history(app, client, tmp_path):
    client().signup("Bob", "bpaauwe@yahoo.com")
    out = tmp_path / "routes.json"
    recs = [{"id": 1, "title": "Edited", "owner": "X", "route": PLAIN, "distance": 0},
            {"id": 2, "title": "Untouched", "owner": "X", "route": PLAIN},
            {"id": 3, "title": "Other", "owner": "X", "route": PLAIN}]
    out.write_text(json.dumps(recs))
    runner = app.test_cli_runner()
    runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    import db
    with app.app_context():      # as the first import left them: lines lost, distance 0; route 1 then edited
        db.run("UPDATE route_versions SET text = 'Type: Group drive\nTitle: X\n\n[ROUTE]\n | \n1.2 | Left at Oak\n'")
        db.run("UPDATE routes SET distance = 0")
        db.run("UPDATE routes SET description = 'My notes', updated_at = '2999-01-01 00:00:00' WHERE name = 'Edited'")
    # --update alone: the untouched routes are redone; the edited one only gets its distance fixed
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--update", "--only", "1,2"])
    assert "update  Untouched  [old 2]" in res.output and "Other" not in res.output
    assert "skip  Edited  [old 1] (edited since it was imported; not updated; set its distance)" in res.output
    assert row(app, "SELECT distance FROM routes WHERE name = 'Edited'")["distance"] is None
    assert "Go straight" in row(app, "SELECT v.text FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                                     "WHERE r.name = 'Untouched'")["text"]
    # --reimport-edited: a new version; the edited one is still there and the route details are kept
    dry = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--update", "--reimport-edited",
                              "--only", "1", "--dry-run"])
    assert "would re-import  Edited  [old 1] as version 2; your edited version 1 stays in its history" in dry.output
    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--update", "--reimport-edited",
                              "--only", "1"])
    rid = row(app, "SELECT id FROM routes WHERE name = 'Edited'")["id"]
    versions = [dict(v) for v in [row(app, "SELECT number, text, note FROM route_versions WHERE route_id = ? AND number = ?", rid, n)
                                  for n in (1, 2)]]
    assert "Go straight" not in versions[0]["text"] and "Go straight" in versions[1]["text"]
    assert "edited version: 1" in versions[1]["note"]
    assert row(app, "SELECT description FROM routes WHERE id = ?", rid)["description"] == "My notes"
    bob = client(); bob.login("bpaauwe@yahoo.com")
    bob.post(f"/routes/{rid}/v/1/restore")          # the edits can be brought back
    assert row(app, "SELECT v.number FROM routes r JOIN route_versions v ON v.id = r.current_version_id WHERE r.id = ?",
               rid)["number"] == 3
    assert runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com", "--reimport-edited"]).exit_code != 0



def test_mileages_without_a_leading_zero():
    from importer import _route_lines
    w = []
    out = _route_lines(".3|Left at the oak\n@.75|Hidden\n12.|Right\n0.5|Straight", w)
    assert out == ["0.3 | Left at the oak", "@0.75 | Hidden", "12 | Right", "0.5 | Straight"] and not w
