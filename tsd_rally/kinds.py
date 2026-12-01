"""Route types: what each one's text looks like.

Every route type shares three common fields, mileage, instruction and general (organizer-only
notes and <LABEL> labels), and adds its own. Column positions differ, so saved routes never
change; the parser for each layout maps its columns onto tsd.Row:

  tsd     mileage | instruction | speed | pause | suffix | general
  drive   mileage | instruction | general        (plus [BEFORE] / [ROUTE] / [AFTER] sections)

The live event types use the drive layout plus a [STOPS] section (see stops.py). They are
registered here so their routes parse, print, filter and convert, but they aren't offered in
the editor or library until each one's event code is built (`enabled`).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    key: str
    label: str
    layout: str                   # 'tsd' | 'drive': which parser and sheet builder it uses
    columns: tuple                # CSV column headings, in line order
    stop_kinds: tuple = ()        # what its [STOPS] section may hold; empty: no [STOPS] section
    enabled: bool = True          # offered in the editor, library filters and type changes


DRIVE_COLUMNS = ("Mileage", "Instruction", "Label")

KINDS = {k.key: k for k in (
    Kind("tsd", "TSD rally", "tsd", ("Mileage", "Instruction", "Speed", "Pause", "Suffix", "General")),
    Kind("drive", "Group drive", "drive", DRIVE_COLUMNS),
    Kind("photo", "Photo rally", "drive", DRIVE_COLUMNS, ("photo",), enabled=False),
    Kind("hunt", "Scavenger hunt / Q&A", "drive", DRIVE_COLUMNS, ("question",), enabled=False),
    Kind("poker", "Poker run", "drive", DRIVE_COLUMNS, ("card",), enabled=False),
    Kind("markers", "Course marker rally", "drive", DRIVE_COLUMNS, ("marker",), enabled=False),
)}


def get(key):
    """The route type for a key; unknown keys are TSD rallies, as an untyped file is."""
    return KINDS.get(key) or KINDS["tsd"]


def label(key):
    return KINDS[key].label if key in KINDS else key


def in_sentence(key):
    """The label as it reads mid-sentence: 'group drive', but 'TSD rally' keeps its capitals."""
    text = label(key)
    return text if text[:2].isupper() else text[:1].lower() + text[1:]


def layout(key):
    return get(key).layout


def is_drive_layout(key):
    return get(key).layout == "drive"


def enabled_labels():
    """{key: label} for the types people can pick today."""
    return {k.key: k.label for k in KINDS.values() if k.enabled}


def from_label(text):
    """The key for a 'Type:' header value such as 'Group drive'; None if not recognized."""
    t = (text or "").strip().lower()
    for k in KINDS.values():
        if t in (k.key, k.label.lower()):
            return k.key
    return None
