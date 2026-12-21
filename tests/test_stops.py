"""The [STOPS] section (stops.py) and how the drive-layout parser reads it (drive.parse_route)."""
import pytest

import drive
import kinds
import routeinfo
import stops

ROUTE = """[BEFORE]
Meet at the Grange.
[ROUTE]
0.00 | Right onto Main St
4.25 | Left on Carson Rd | C1
6.10 | Right on Larsen Dr
[STOPS]
# key | kind | where | options | text
C1 | card | @C1 +0.40 | shown r=250ft | Card at the fruit stand
C2 | card | 38.7421,-120.7987 | hidden r=60m
C3 | card | qr | shown | Staffed at the Grange
C4 | card
[AFTER]
Lunch at the Grange.
"""


def test_parse_stops_in_a_live_route():
    sections, found, errors = drive.parse_route(ROUTE, "poker")
    assert errors == []
    assert [s.kind for s in sections] == ["before", "route", "stops", "after"]
    c1, c2, c3, c4 = found
    assert (c1.place, c1.ref, c1.offset, c1.mileage, c1.shown) == ("offset", "C1", 0.4, 4.65, True)
    assert c1.radius_m == 76.2 and c1.text == "Card at the fruit stand"
    assert (c2.place, c2.lat, c2.lon, c2.radius_m, c2.shown) == ("coords", 38.7421, -120.7987, 60.0, False)
    assert c3.place == "qr" and c4.place == "" and c4.radius_m is None
    # the stops never become route lines, and the route still numbers 1-3
    assert [r.instruction for s in sections for r in s.rows] == ["Right onto Main St", "Left on Carson Rd",
                                                                 "Right on Larsen Dr"]


def test_stops_section_is_an_error_in_a_group_drive():
    _, errors = drive.parse_input(ROUTE, "drive")
    assert errors == ["Line 7: [STOPS] is only used in live event courses (photo rally, poker run...)"]
    _, found, _ = drive.parse_route(ROUTE, "drive")
    assert found == []


@pytest.mark.parametrize("line, message", [
    ("1x | card", "the key ('1x') should be a letter"),
    ("C9 | marker", "'marker' stops aren't used in this course type (use card)"),
    ("C9 | card | nowhere", "can't read where 'nowhere'"),
    ("C9 | card | 95,10", "position '95,10' is out of range"),
    ("C9 | card | | r=abc", "can't read distance 'abc'"),
    ("C9 | card | | r=9000ft", "is out of range (up to 2000 m)"),
    ("C9 | card | | pts=3", "pts= isn't used by card stops"),
    ("C9 | card | | loud", "unknown option 'loud'"),
    ("C9 | card | @NOPE", "@NOPE refers to no course line"),
    ("C1 | card", "stop C1 is already used on line 9"),
])
def test_stop_line_problems(line, message):
    text = ROUTE.replace("[AFTER]", line + "\n[AFTER]")
    _, errors = drive.parse_input(text, "poker")
    assert any(message in e for e in errors), errors


def test_question_and_marker_options():
    text = "[ROUTE]\n1.00 | Left at the church | CH\n[STOPS]\n" \
           "Q1 | question | | pts=2 unlock=Q2 ans=red; Maroon ; dark red | What color is the barn?\n" \
           "Q2 | question | @CH -0.1 | | Which way is the steeple facing?\n"
    _, found, errors = drive.parse_route(text, "hunt")
    assert errors == []
    q1, q2 = found
    assert q1.points == 2 and q1.unlock == "Q2" and q1.answers == ["red", "Maroon", "dark red"]
    assert q1.text == "What color is the barn?" and q2.mileage == 0.9
    _, found, errors = drive.parse_route("[STOPS]\nM1 | marker | | pts=-3 branch=Trap1 hidden | Turn around\n", "markers")
    assert errors == [] and found[0].points == -3 and found[0].branch == "Trap1" and not found[0].shown
    _, errors = drive.parse_input("[STOPS]\nQ1 | question | | unlock=Q7 | Where?\n", "hunt")
    assert errors == ["Line 2: unlock=Q7 names no stop"]


def test_distances_default_to_feet():
    assert stops.parse_distance("200") == stops.parse_distance("200ft") == 61.0
    assert stops.parse_distance("60m") == stops.parse_distance("60 meters") == 60.0
    with pytest.raises(ValueError):
        stops.parse_distance("0")


def test_strip_removes_only_the_stops_section():
    out = stops.strip(ROUTE)
    assert "[STOPS]" not in out and "Larsen" in out and "38.7421" not in out and "Staffed" not in out
    assert out.endswith("[AFTER]\nLunch at the Grange.\n")
    assert stops.strip("0.00 | Start\n") == "0.00 | Start\n"
    assert stops.strip("") == "" and stops.strip(None) == ""
    assert stops.has_section(ROUTE) and not stops.has_section(out)
    assert routeinfo.for_viewer(ROUTE, True) == ROUTE and routeinfo.for_viewer(ROUTE, False) == out


def test_kinds_registry():
    assert routeinfo.KIND_LABELS == {"tsd": "TSD rally", "drive": "Group drive", "photo": "Photo rally", "hunt": "Q&A rally",
                                     "poker": "Poker run", "markers": "Course marker rally",
                                     "trail": "Clue trail"}
    assert kinds.label("photo") == "Photo rally" and kinds.is_drive_layout("poker")
    assert kinds.get("nonsense").key == "tsd" and kinds.from_label("Poker run") == "poker"
    assert kinds.in_sentence("tsd") == "TSD rally" and kinds.in_sentence("drive") == "group drive"
    assert routeinfo.compose("photo", "Loop", "0.00 | Start").startswith("Type: Photo rally\nTitle: Loop\n")


def test_live_route_csv_and_stats_and_sheet():
    text = routeinfo.compose("poker", "Loop", ROUTE)
    rows = routeinfo.to_csv("poker", text).splitlines()
    assert rows[1] == "Title,Loop" and rows[2] == "Mileage,Instruction,Label,Position"
    assert "C2 | card | 38.7421,-120.7987 | hidden r=60m" in "\n".join(rows)     # one-cell row, kept as typed
    assert routeinfo.stats("poker", text)["n_instructions"] == 3
    import sheet
    model = sheet.build_sheet({"data": ROUTE, "kind": "poker", "mode": "participant", "title": "Loop"})
    assert model["errors"] == []
    page = repr(model["blocks"])
    assert "Larsen" in page and "38.7421" not in page and "fruit stand" not in page


def test_drive_mileage_may_restart_in_a_new_section():
    text = "[ROUTE]\n0.00 | Start\n5.00 | Lunch\n[ROUTE: After lunch]\n0.00 | Reset odometer\n1.00 | Left\n"
    assert drive.parse_input(text)[1] == []
    assert drive.parse_input(text.replace("1.00 | Left", "1.00 | Left\n0.50 | Back"))[1] == [
        "Line 7: mileage 0.50 is less than previous 1.00"]


def test_photo_spot_name_and_description():
    got, errors = stops.parse([(1, "P1 | photo | | | Red barn | A red barn with a quilt block | on the end wall"),
                               (2, "P2 | photo | | shown | Water tower"),
                               (3, "C1 | card | | | Fruit stand | the one with the flag"),
                               (4, "M1 | marker | 38.9,-121.0 | | Marker A | then B")], ["photo", "card", "marker"])
    assert errors == []
    assert (got[0].text, got[0].details) == ("Red barn", "A red barn with a quilt block | on the end wall")
    assert (got[1].text, got[1].details) == ("Water tower", "")
    assert (got[2].text, got[2].details) == ("Fruit stand", "the one with the flag")      # card stops too
    assert (got[3].text, got[3].details) == ("Marker A", "then B")                       # and markers (the message)
