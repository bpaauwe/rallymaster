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
    assert "would add  Foothills Loop  [public, 41.4 mi" in dry.output
    assert "checkpoint line" in dry.output and "rally master only line" in dry.output
    assert "unreadable mileage 'x.y'" in dry.output and "Nothing was saved" in dry.output
    assert row(app, "SELECT COUNT(*) n FROM routes")["n"] == 0

    res = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert res.exit_code == 0, res.output
    r1 = row(app, "SELECT * FROM routes WHERE name = 'Foothills Loop'")
    assert (r1["kind"], r1["author_name"], r1["visibility"]) == ("drive", "J. Founder", "public")
    assert r1["description"] == ""
    assert "route 1, dated 2019-05-04" in r1["attribution_note"]
    v = row(app, "SELECT * FROM route_versions WHERE route_id = ?", r1["id"])
    assert v["distance_mi"] == 41.4 and v["perfect_time_s"] == 5400
    assert v["extra_info"] == "An easy loop through the foothills."
    text = v["text"]
    assert text.startswith("Type: Group drive\nTitle: Foothills Loop\n\n[BEFORE]\nMeet at the market at 8:30.\n\nCoffee provided.")
    assert "NOTE | REGROUP at the vista" in text and "# CP (checkpoint): Checkpoint 1 at the barn" in text
    assert "1.2 | Left at the signal onto Oak Rd | watch the speed bump" in text
    assert "[AFTER]\nLunch at the diner.\n\nMap: https://maps.example.com/loop" in text
    assert v["n_instructions"] == 5          # the note, CP and RM lines are not numbered
    r2 = row(app, "SELECT * FROM routes WHERE name = 'Delta Run'")
    assert r2["visibility"] == "private"
    assert row(app, "SELECT perfect_time_s FROM route_versions WHERE route_id = ?", r2["id"])["perfect_time_s"] == 5400

    # the imported routes work in the app, and keep their distance and time when edited
    bob = client(); bob.login("bpaauwe@yahoo.com")
    page = client().get(f"/routes/{r1['id']}").data
    assert b"Driving time" in page and b"1:30:00" in page and b"41.40 mi" in page
    assert bob.get(f"/routes/{r1['id']}/download/participant.pdf").data.startswith(b"%PDF-")
    bob.post(f"/routes/{r2['id']}/save", {"title": "Delta Run", "data": "[ROUTE]\n| Left at the levee\n"})
    assert row(app, "SELECT perfect_time_s FROM route_versions WHERE route_id = ?", r2["id"])["perfect_time_s"] == 5400

    again = runner.invoke(args=["import-routes", str(out), "--owner", "bpaauwe@yahoo.com"])
    assert "skip  Foothills Loop (already imported)" in again.output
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
