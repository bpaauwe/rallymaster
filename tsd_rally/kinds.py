"""Route types: what each one's text looks like.

Every route type shares three common fields, mileage, instruction and general (organizer-only
notes and <LABEL> labels), and adds its own. Column positions differ, so saved routes never
change; the parser for each layout maps its columns onto tsd.Row:

  tsd     mileage | instruction | speed | pause | suffix | general
  drive   mileage | instruction | general        (plus [BEFORE] / [ROUTE] / [AFTER] sections)

The live event types use the drive layout plus a [STOPS] section (see stops.py). They are
registered here so their routes parse, print, filter and convert, but they aren't offered in
the editor or library until each one's event code is built (`enabled`). A test site can offer
them early with RALLY_PREVIEW_TYPES (e.g. "photo"; see set_preview).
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


DRIVE_COLUMNS = ("Mileage", "Instruction", "Label", "Position")

KINDS = {k.key: k for k in (
    Kind("tsd", "TSD rally", "tsd", ("Mileage", "Instruction", "Speed", "Pause", "Suffix", "General", "Position")),
    Kind("drive", "Group drive", "drive", DRIVE_COLUMNS),
    Kind("photo", "Photo rally", "drive", DRIVE_COLUMNS, ("photo",)),
    Kind("hunt", "Q&A rally", "drive", DRIVE_COLUMNS, ("question",)),
    Kind("poker", "Poker run", "drive", DRIVE_COLUMNS, ("card",), enabled=True),
    Kind("markers", "Course marker rally", "drive", DRIVE_COLUMNS, ("marker",), enabled=True),
    Kind("trail", "Clue trail", "drive", DRIVE_COLUMNS, ("place",), enabled=True),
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


_preview = set()


def set_preview(keys):
    """Offer these not-yet-enabled types too (RALLY_PREVIEW_TYPES, for trying them on a test site).
    Called when the app starts; unknown keys are ignored."""
    _preview.clear()
    _preview.update(k for k in keys if k in KINDS)


def enabled_labels():
    """{key: label} for the types people can pick today (plus any being previewed)."""
    return {k.key: k.label for k in KINDS.values() if k.enabled or k.key in _preview}


def from_label(text):
    """The key for a 'Type:' header value such as 'Group drive'; None if not recognized."""
    t = (text or "").strip().lower()
    for k in KINDS.values():
        if t in (k.key, k.label.lower()):
            return k.key
    return None
