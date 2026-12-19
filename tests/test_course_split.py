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
    assert f"{len(examples.EXAMPLES)} of {len(examples.EXAMPLES)} route versions split and compose back the same." in out
