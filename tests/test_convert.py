"""Copy as another route type: rewriting route text (convert.py)."""
import convert
import drive
import routeinfo
import tsd
from examples import EXAMPLES

TSD = """[ODOMETER CHECK]
0.00 | Start of odometer check
3.00 | Mile marker 3 | | | | End of check
OUTPOINT | 0.00 | Out: Joe's Diner | TOD 09:50 | 30 | | Out time is TOD plus car
[RALLY: First leg]
# a comment stays
1.20 | **Left** onto Oak Rd | | | FLR
@4.20 | Bear left at fork | 35 | | | TZ1
NOTE | Watch for farm equipment | farm note
8.40 | Checkpoint 1 | | | | CP 1 - hidden
[TRANSIT: Lunch]
12.00 | Lunch at the Grange
"""


def test_tsd_to_drive():
    body, changes = convert.convert(TSD, "tsd", "drive")
    assert body.splitlines() == [
        "[ROUTE: Odometer Check]",
        "0.00 | Start of odometer check",
        "3.00 | Mile marker 3 | End of check",
        "NOTE | Out: Joe's Diner | Out time is TOD plus car",
        "[ROUTE: First leg]",
        "# a comment stays",
        "1.20 | **Left** onto Oak Rd",
        "@4.20 | Bear left at fork | TZ1",
        "NOTE | Watch for farm equipment | farm note",
        "NOTE | Checkpoint 1 | CP 1 - hidden",
        "[ROUTE: Lunch]",
        "12.00 | Lunch at the Grange",
    ]
    assert changes == [
        "Speeds, pauses and suffixes were dropped from 2 lines.",
        "1 out point became a NOTE line (out times and speeds dropped).",
        "1 checkpoint became a NOTE line.",
        "2 odometer check or transit zone sections became course sections with the same heading.",
    ]
    sections, errors = drive.parse_input(body)
    assert errors == []
    rows = [r for s in sections for r in s.rows]
    assert rows[4].hide_mileage and rows[4].general == "TZ1"          # hidden mileage and label kept


def test_drive_to_tsd():
    text = "[BEFORE: Meeting point]\nSafeway, 8:30.\n\n- Bring a pen\n[ROUTE]\n0.00 | Right onto Main | M1\n" \
           "| Follow the river\nNOTE | Regroup at the park\n[ROUTE: After lunch]\n0.00 | Left\n[AFTER]\nLunch.\n"
    body, changes = convert.convert(text, "drive", "tsd")
    assert body.splitlines() == [
        "# [BEFORE: Meeting point]", "# Safeway, 8:30.", "", "# - Bring a pen",
        "[RALLY]", "0.00 | Right onto Main | | | | M1", "| Follow the river", "NOTE | Regroup at the park",
        "[RALLY: After lunch]", "0.00 | Left", "# [AFTER]", "# Lunch.",
    ]
    assert changes[0] == "Before and After text (3 lines) is kept as # comment lines: TSD sheets have no text boxes."
    assert changes[1].startswith("Speeds are blank.")
    segments, errors = tsd.parse_input(body)
    assert errors == [] and segments[0].rows[0].general == "M1"


def test_every_example_converts_and_parses():
    for name, ex in EXAMPLES.items():
        src = ex.get("kind", "tsd")
        dst = "tsd" if src == "drive" else "drive"
        body, _ = convert.convert(routeinfo.body(ex["text"]), src, dst)
        if dst == "drive":
            _, errors = drive.parse_input(body)
            assert [e for e in errors if "less than previous" not in e] == [], name
        else:
            _, errors = tsd.parse_input(body)
            assert errors == [], name


LIVE = "[ROUTE]\n0.00 | Start | S\n[STOPS]\nP1 | photo | 38.7,-120.8 | r=200ft | Red barn\nP2 | photo\n"


def test_stops_between_route_types():
    body, changes = convert.convert(LIVE, "photo", "poker")
    assert "P1 | card | 38.7,-120.8 | r=200ft | Red barn" in body and changes == ["2 photo stops became card stops."]
    assert drive.parse_input(body, "poker")[1] == []
    body, changes = convert.convert(LIVE, "photo", "drive")
    assert "[STOPS]" not in body and "P1" not in body and "Start" in body
    assert changes == ["2 stops in [STOPS] were dropped: Group drive courses can't use them."]
    body, changes = convert.convert("[STOPS]\nQ1 | question | | | Barn color?\n", "hunt", "markers")
    assert "Q1" not in body and changes[0].startswith("1 stop in [STOPS] was dropped")
    assert convert.convert(LIVE, "photo", "photo") == (LIVE, [])


def test_preview_says_what_will_change():
    """The Copy as page and an event's Change route type show the changes before the copy is made."""
    body = "[ODOMETER CHECK]\n0.00 | Start\n1.00 | End\n[RALLY]\nOUTPOINT | 0.00 | Out | TOD 09:00 | 30\n2.00 | Left | 30 | 5\n"
    _, past = convert.convert(body, "tsd", "drive")
    _, future = convert.convert(body, "tsd", "drive", preview=True)
    assert "were dropped" in past[0] and future[0].startswith("Speeds, pauses and suffixes will be dropped")
    assert all("became" not in c and " were " not in c and " was " not in c for c in future)
    assert "will become" in " ".join(future)
    assert convert.stop_changes(["photo", "photo"], "drive", preview=True) == \
        ["2 stops will be dropped: Group drive courses can't use them."]
    assert convert.stop_changes(["photo"], "drive") == ["1 stop was dropped: Group drive courses can't use them."]
    _, future = convert.convert("[ROUTE]\n0.00 | Start\n[AFTER]\nLunch.\n", "drive", "tsd", preview=True)
    assert "will be kept as # comment lines" in future[0] and future[1].startswith("Speeds will be blank.")
