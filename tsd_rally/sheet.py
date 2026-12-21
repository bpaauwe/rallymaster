"""The printable sheet as a plain data model.

build_sheet() turns the form fields into a dict of headings, banners and tables. The HTML page
(templates/output.html) and the PDF (pdf_output.py) both draw from this one model, so they
always show the same text.
"""
import re
from datetime import datetime
import base64

import kinds
import tsd

# **bold**, *italic* and ***bold italic*** markup (used by the HTML page and the PDF)
BOLD_ITALIC_RE = re.compile(r"\*\*\*(.+?)\*\*\*")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
ITALIC_RE = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<![\s*])\*(?![\w*])")

def apply_markup(escaped, bold_italic, bold, italic):
    """Replace the markup in already-escaped text. Each argument is a re.sub template using \\1."""
    s = BOLD_ITALIC_RE.sub(bold_italic, escaped)
    s = BOLD_RE.sub(bold, s)
    return ITALIC_RE.sub(italic, s)


# A logo travels as a data URL; only PNG/JPEG in this exact shape is accepted
LOGO_RE = re.compile(r"data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=]+)")

def logo_bytes(url):
    """Decoded image bytes of a valid logo data URL, else None."""
    m = LOGO_RE.fullmatch(url or "")
    if not m:
        return None
    try:
        return base64.b64decode(m.group(1), validate=True)
    except ValueError:
        return None

def pretty_date(s):
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y", "%d %B %Y"):
        try:
            d = datetime.strptime(s.strip(), fmt).date()
            return f"{d:%A, %B} {d.day}, {d.year}"
        except ValueError:
            pass
    return s or ""   # free text is shown as typed


def read_settings(f, errors):
    """Header lines in the text (Title:, Subtitle:, Date:, Start time:) override the form fields.
    Returns (text without header lines, meta, start seconds, car number)."""
    meta, text = tsd.extract_header(f.get("data", ""))
    try:
        start = tsd.parse_time_text(meta["start"]) if "start" in meta else None
    except ValueError as e:
        errors.append(f"Header: {e}; using the form's start time")
        start = None
    if start is None:
        start = tsd.parse_clock(f.get("start_time") or "09:00:00")
    try:
        car = max(int(float(f.get("car") or 0)), 0)
    except ValueError:
        car = 0
    return text, meta, start, car


RI_HEADING = "RI\u00a0#"   # route instruction number; the non-breaking space keeps it on one line


def _mile_text(r, mode):
    if r.is_note or r.mileage is None:
        return ""
    if r.hide_mileage and mode == "participant":
        return ""
    return "%.2f" % r.mileage + ("*" if r.hide_mileage else "")


def text_blocks(text, title=""):
    """Free text with markup (a blank line starts a paragraph, '- ' a bullet, **bold**, *italic*)
    as a sheet 'text' block, like a group drive's Before and After boxes. None if empty."""
    import drive
    paras = drive.text_items((text or "").replace("\r\n", "\n").split("\n"))
    return {"type": "text", "title": title, "paras": paras} if paras else None


def info_sheet(f):
    """The route's additional information (question answers and the like) as its own sheet."""
    title = f.get("title") or "Route"
    date_text = pretty_date(f.get("event_date", ""))
    block = text_blocks(f.get("extra_info"))
    label = "Additional Information"
    return {
        "kind": "info", "mode": "participant", "label": label, "title": title,
        "subtitle": (f.get("subtitle") or "").strip(), "date_text": date_text, "notes": [],
        "errors": [] if block else ["This course has no additional information yet."],
        "blocks": [block] if block else [],
        "footer_left": f"{title} - {label}", "footer_right": date_text,
        "logo": f.get("logo") if logo_bytes(f.get("logo")) else "",
    }


def build_sheet(f):
    """The sheet model for form-like data. With editor_qr (a route id) and someone who may edit
    that route printing it, the header also gets a QR code to the route's stop editor (see
    stop_editor.editor_qr): draft sheets carried along the route open the editor on a phone."""
    model = _build_sheet(f)
    if f.get("editor_qr"):
        import stop_editor
        model["editor_qr"] = stop_editor.editor_qr(f.get("editor_qr"))
    return model


def _build_sheet(f):
    if f.get("mode") == "info":      # the route's additional information
        return info_sheet(f)
    if kinds.is_drive_layout(f.get("kind")):   # group drive layout: driver or measure sheet, no timing
        import drive
        return drive.build_sheet(f)
    mode = f.get("mode", "participant")
    decimal = f.get("resolution") in ("decimal", "minute")   # decimal minutes (1/100 min)
    show_leg = bool(f.get("show_leg"))
    headings = not (mode == "participant" and f.get("hide_headings"))   # participant sheet only
    header_errors = []
    text, meta, start, car = read_settings(f, header_errors)
    segments, errors = tsd.parse_input(text)
    errors = header_errors + errors
    if mode != "measure":   # the measure sheet does no calculations (mileages may be blank)
        tsd.compute(segments, errors, start, car)

    clock = lambda t: tsd.fmt_clock(t, decimal)
    elapsed = lambda s: tsd.fmt_elapsed(s, decimal)
    cptime = lambda s: "" if s is None else tsd.fmt_ms(s, decimal)

    # Instruction numbers, then <label> references to them (e.g. "transit zone to RI <TZ1>")
    tsd.number_rows(segments)
    targets = tsd.ref_targets(segments, errors)
    for seg in segments:
        for r in seg.rows:
            r.instruction = tsd.fill_refs(r.instruction, targets)
            r.suffix = tsd.fill_refs(r.suffix, targets)
            r.general = tsd.fill_refs(r.general, targets)

    # Text of each instruction: instruction, then pause, out time, CAST, suffix (e.g. FLR)
    for seg in segments:
        for r in seg.rows:
            instr = re.sub(r"(\s*\\n)+\s*$", "", r.instruction)   # ignore trailing line breaks
            bits = [instr] if instr else []
            if r.next_min:
                bits.append("**Next minute out**")
            elif r.pause:
                bits.append("**Pause %g**" % r.pause)
            if r.is_out and r.out_kind in ("tod", "czt"):   # a CZT one at its time from the car zero time
                # the measure sheet skips tsd.compute, which sets a CZT out point's time: work it out here
                at = r.out_time if r.out_time is not None else (
                    start + r.out_rel if r.out_kind == "czt" and r.out_rel is not None else None)
                bits.append("**Out time %s + car number**" % tsd.fmt_tod(at) if at is not None else "**Out point**")
            elif r.is_out and r.out_kind == "nextmin":
                bits.append("**Next minute out**")
            if r.speed is not None:
                bits.append("**CAST %g**" % r.speed)
            if r.suffix:
                bits.append(r.suffix)
            r.raw_lines = tsd.split_lines(", ".join(bits))

    for seg in segments:
        for r in seg.rows:
            r.leg_vis, r.hide_leg = r.leg_dist, r.hide_mileage
        # Participant legs skip the hidden checkpoint rows, and a leg next to a hidden mileage
        # would give that mileage away.
        vis = [r for r in seg.rows if not r.is_cp and not r.is_note and r.mileage is not None]
        for i, r in enumerate(vis if mode != "measure" else []):
            if i > 0:
                r.leg_vis = round(max(r.mileage - vis[i - 1].mileage, 0), 2)
                r.hide_leg = r.hide_mileage or vis[i - 1].hide_mileage

    master = mode == "master"
    has_leg = master or (mode == "participant" and show_leg)
    min_ = " (min)" if decimal else ""
    blocks = []
    for seg in segments:
        if seg.kind != "rally":
            if headings:
                blocks.append({"type": "heading", "text": seg.heading + (" (not timed)" if master else "")})
            if not seg.rows:
                continue
            head = [{"t": RI_HEADING, "cls": "c"}, {"t": "Mileage"}, {"t": "Instruction"}] + ([{"t": "Notes"}] if master else [])
            rows = []
            for r in seg.rows:
                if r.is_cp and not master:      # a time check (the only checkpoint allowed here): rally master only
                    continue
                cells = [{"t": str(r.num), "cls": "c"}, {"t": _mile_text(r, mode), "cls": "n"},
                         {"lines": r.raw_lines}]
                if master:
                    cells.append({"t": r.general, "rich": True})
                rows.append({"cls": "", "cells": cells})
            # A route that ends inside a transit zone just ends: its last instruction is the finish.
            blocks.append({"type": "table", "head": head, "rows": rows})
            continue
        first = seg.rows[0]
        # the measure sheet has the checkpoints, to write in their mileages; a time check has no mileage
        # (only a position), so like every checkpoint for participants it's on the rally master sheet only
        shown = (seg.rows if master else [r for r in seg.rows if r.cp_kind != "check"] if mode == "measure"
                 else [r for r in seg.rows if not r.is_cp])
        if (len(segments) > 1 or seg.label) and headings:
            blocks.append({"type": "heading", "text": seg.heading})
        if first.is_out and master:
            if first.out_kind == "tod":
                note = f"TOD {tsd.fmt_tod(first.out_time)} + car number {car}"
            elif first.out_kind == "czt":
                note = f"{tsd.fmt_czt(first.out_rel)}: {tsd.fmt_tod(first.out_time)} + car number {car}"
            elif first.out_kind == "nextmin":
                note = "next minute after arrival; times assume arrival at " + clock(seg.out_arrival)
            else:
                note = ""
            blocks.append({"type": "banner", "parts": [
                {"label": "Out point:", "text": " ".join(l for l in tsd.split_lines(first.instruction) if l), "rich": True},
                {"label": "Out time:", "text": clock(seg.base) + (f" ({note})" if note else "")},
                {"label": "First leg speed:", "text": "%g mph" % first.speed}]})
        head = [{"t": RI_HEADING, "cls": "c"}, {"t": "Mileage"}]
        if has_leg:
            head.append({"t": "Leg"})
        head.append({"t": "Instruction"})
        if master:
            head += [{"t": "Time to instr." + min_}, {"t": "Elapsed" + min_}, {"t": "Perfect time"},
                     {"t": "Out time"}, {"t": "CP time" + min_}, {"t": "Notes"}]
        rows = []
        sub, split = "", False   # a [RALLY: title] partway through: its heading goes above the next line shown
        shown_ids = {id(r) for r in shown}
        for r in seg.rows:
            sub = r.heading or sub
            if id(r) not in shown_ids:
                continue
            if sub and headings:          # end the table so far and start a new one under the heading
                if rows:
                    blocks.append({"type": "table", "head": head, "rows": rows})
                    rows, split = [], True
                blocks.append({"type": "heading", "text": sub})
            sub = ""
            cells = [{"t": str(r.num), "cls": "c"}, {"t": _mile_text(r, mode), "cls": "n"}]
            if has_leg:
                blank = r.is_note or r.mileage is None or (mode == "participant" and r.hide_leg)
                leg = r.leg_dist if master else r.leg_vis
                cells.append({"t": "" if blank else "%.2f" % leg, "cls": "n"})
            cells.append({"lines": r.raw_lines})
            if master:
                timed = not r.is_note and r.cp_kind != "off"      # an off-course checkpoint is never timed
                mark = {"last": " (CP)", "out": " (CP from out)", "check": " (TC)"}.get(r.cp_kind, "")
                cells += [
                    {"t": elapsed(r.leg_sec) if timed else "", "cls": "n"},
                    {"t": elapsed(r.arrive) if timed else "", "cls": "n"},
                    {"t": (clock(r.arrive_clock) + mark) if timed else ("off course" if r.cp_kind == "off" else ""), "cls": "n"},
                    {"t": clock(r.depart_clock) if timed and r.depart != r.arrive else "", "cls": "n"},
                    {"t": cptime(r.cp_sec) if r.is_cp and r.cp_sec is not None else "", "cls": "n"},
                    {"t": r.general, "rich": True},
                ]
            cls = "out" if r.is_out else ("cp" if r.is_cp and mode in ("master", "measure") else "")
            rows.append({"cls": cls, "cells": cells})
        if rows or not split:
            blocks.append({"type": "table", "head": head, "rows": rows})

    title = meta.get("title", f.get("title", "Rally"))
    date_text = pretty_date(meta.get("date", f.get("event_date", "")))
    label = {"master": "Rally Master Sheet", "measure": "Measure Sheet"}.get(mode, "Route Instructions")
    notes = []
    if mode in ("master", "measure"):
        notes.append("* = mileage is not shown to participants")
    if master and decimal:
        notes.append("Decimal minutes: clock times are hh:mm.hh (hundredths of a minute); durations are in minutes.")
    return {
        "mode": mode, "label": label, "title": title,
        "subtitle": meta.get("subtitle", f.get("subtitle", "")).strip(),
        "date_text": date_text, "notes": notes, "errors": errors, "blocks": blocks,
        "footer_left": f"{title} - {label}", "footer_right": date_text,
        "logo": f.get("logo") if logo_bytes(f.get("logo")) else "",
    }
