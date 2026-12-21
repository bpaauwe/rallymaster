"""Paper sheets for the live route types, for running them without phones (a Free member's paper photo
rally, Q&A rally or poker run), from the route's print form (_print_options.html):

  photo   photos      Photo sheet: the spots' photos, numbered, with room to write where each was seen
          photo_key   Photo answer key: each photo with its name, where it is and its description
  hunt    questions   Question sheet: each question with room for the answer (boxes for choices)
          answers     Answer key: each question's accepted answers and where it is
  poker   scorecard   Scorecards: one per car (two to a page), a box for each stop's card and the
                      dealer's initials, and the best hand
          card_stops  Card stop list: where each stop is and how its card is dealt, for the helpers

They read the route's stops (stopstore), so they're made from the route, not from posted text, and
like the route's photos they're for the people with full print rights: its editors and the people
running its events. Each is an HTML page (paper_output.html, in the preview frame) and a PDF.
"""
import io
import math
import os
from xml.sax.saxutils import escape

import drive_positions
import positions
import stopstore

MODES = {
    "photo": {"photos": "Photo sheet", "photo_key": "Photo answer key"},
    "hunt": {"questions": "Question sheet", "answers": "Answer key"},
    "poker": {"scorecard": "Scorecards", "card_stops": "Card stop list"},
}
ALL = {k: v for m in MODES.values() for k, v in m.items()}
ABOUT = {
    "photos": "The photo sheet has each photo spot's photo, numbered, with room for teams to write the "
              "instruction or mileage where they saw it.",
    "photo_key": "The answer key has each photo with its name, where it is and its description, for scoring.",
    "questions": "The question sheet has every question, numbered, with room for the answer (boxes for "
                 "multiple choice).",
    "answers": "The answer key has each question's accepted answers, its points and where it is, for scoring.",
    "scorecard": "Scorecards, two to a page: a box for each stop's card and the dealer's initials, and the "
                 "best hand. Print one for each car.",
    "card_stops": "The card stop list says where each stop is and how its card is dealt, for the helpers.",
}


def modes_for(kind):
    return dict(MODES.get(kind, {}))


# ---------------------------------------------------------------- where a stop is

def _dist_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def where_text(stop, lines):
    """'Near instruction 7', 'Mile 12.40', 'Staffed (QR code)' or a position, nearest instruction first."""
    if stop.near is not None:
        return f"Near instruction {stop.near}"
    if stop.place in ("qr", "code"):
        return "Staffed (" + ("QR code" if stop.place == "qr" else "check-in code") + ")"
    if stop.lat is not None and stop.lon is not None:
        placed = [x for x in lines if x["where"] and x["num"] is not None]
        if placed:
            best = min(placed, key=lambda x: _dist_m(x["where"], (stop.lat, stop.lon)))
            d = _dist_m(best["where"], (stop.lat, stop.lon))
            if d <= 1609:
                return f"Near instruction {best['num']}"
        return f"{stop.lat:.5f}, {stop.lon:.5f}"
    if stop.mileage is not None:
        return f"Mile {stop.mileage:.2f}"
    return "Along the course" if getattr(stop, "along", False) else ""


# ---------------------------------------------------------------- the model

def model(route, version, mode, f, body):
    """{title, subtitle, date_text, logo, label, mode, items, show_names, footer_left, footer_right}"""
    import sheet
    vid = version["id"]
    found = stopstore.stops_of(vid, route["kind"], version["text"])
    files = {r["stop_key"].upper(): r["photo"] for r in stopstore.rows(vid)}
    try:
        lines = drive_positions.rows(route["kind"], body)
    except Exception:
        lines = []
    want = {"photos": "photo", "photo_key": "photo", "questions": "question", "answers": "question",
            "scorecard": "card", "card_stops": "card"}[mode]
    items = []
    for s in (x for x in found if x.kind == want):
        items.append({"n": len(items) + 1, "key": s.key, "name": s.text, "details": s.details,
                      "where": where_text(s, lines), "photo": files.get(s.key.upper()) or "",
                      "shown": s.shown, "points": s.points, "qtype": s.qtype or ("choice" if s.choices else "text"),
                      "choices": list(s.choices), "answers": list(s.answers), "within": s.within,
                      "how": s.how or ("staff" if s.place in ("qr", "code") else "auto")})
    title = (f.get("title") or "").strip() or route["name"]
    date_text = sheet.pretty_date(f.get("event_date", ""))
    label = ALL[mode]
    return {"title": title, "subtitle": (f.get("subtitle") or "").strip(), "date_text": date_text,
            "logo": f.get("logo") if sheet.logo_bytes(f.get("logo")) else "", "label": label, "mode": mode,
            "kind": route["kind"], "items": items, "show_names": bool(f.get("show_names")),
            "footer_left": f"{title} - {label}", "footer_right": date_text}


HOW = {"auto": "Dealt by the phone as the car passes (on paper: a helper at the stop)",
       "mark": "The team checks in at the stop (on paper: a helper at the stop)",
       "staff": "A helper at the stop deals the card"}
POINTS = lambda p: "" if p is None else f"{p} pt" + ("" if abs(p) == 1 else "s")


# ---------------------------------------------------------------- PDF

def build_pdf(m):
    """The sheet as PDF bytes, with the sheets' header and page-numbered footer (pdf_output)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import (HRFlowable, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)
    import pdf_output as po

    LH = 1.2
    W = po.PAGE_W
    reg, bld = po.fonts()
    head = [Paragraph(escape(m["title"]), po.style(26, True, leading=26 * LH))]
    if m["subtitle"]:
        head += [Spacer(1, 3), Paragraph(escape(m["subtitle"]), po.style(18, leading=18 * LH))]
    meta = (m["date_text"] + " &middot; " if m["date_text"] else "") + escape(m["label"])
    head += [Spacer(1, 4), Paragraph(meta, po.style(14, leading=14 * LH))]
    story = po._header(head, m.get("logo"), 1) + [Spacer(1, 6), HRFlowable(width="100%", thickness=2.25, color=colors.black,
                                                                         spaceBefore=0, spaceAfter=12)]
    p = lambda t, size=11, b=False: Paragraph(t, po.style(size, b, leading=size * 1.3))
    grid = [("GRID", (0, 0), (-1, -1), 0.75, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb"))]

    def picture(name, w, h):
        if not name:
            return p("<i>No photo yet</i>", 10)
        try:
            data = open(os.path.join(positions.photo_dir(), name), "rb").read()
            iw, ih = ImageReader(io.BytesIO(data)).getSize()
            s = min(w / iw, h / ih)
            return Image(io.BytesIO(data), iw * s, ih * s)
        except Exception:
            return p("<i>Photo missing</i>", 10)

    items, mode = m["items"], m["mode"]
    if not items:
        story.append(p("This course has no " + {"photos": "photo spots", "photo_key": "photo spots",
                                               "questions": "questions", "answers": "questions",
                                               "scorecard": "card stops", "card_stops": "card stops"}[mode] + " yet."))
    elif mode == "photos":                 # two across, three down: number, photo, room to write
        cw, ph = W / 2, 2.25 * 72
        cells = []
        for it in items:
            label = f"<b>{it['n']}</b>" + (f" &nbsp;{escape(it['name'])}" if m["show_names"] else "")
            cells.append([p(label, 13), Spacer(1, 3), picture(it["photo"], cw - 16, ph), Spacer(1, 6),
                          p("Instruction no. ________ &nbsp; Mileage ________", 10)])
        rows = [cells[i:i + 2] + [""] * (2 - len(cells[i:i + 2])) for i in range(0, len(cells), 2)]
        t = Table(rows, colWidths=[cw, cw], rowHeights=[ph + 58] * len(rows))
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.grey), ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.grey),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story.append(t)
    elif mode == "photo_key":
        rows = [[p("No.", 10, True), p("Photo", 10, True), p("Name and description", 10, True), p("Where", 10, True)]]
        for it in items:
            rows.append([p(str(it["n"]), 11, True), picture(it["photo"], 1.3 * 72, 1.0 * 72),
                         p(f"<b>{escape(it['name'])}</b>" + (f"<br/>{escape(it['details'])}" if it["details"] else ""), 10),
                         p(escape(it["where"]) or "&ndash;", 10)])
        t = Table(rows, colWidths=[0.45 * 72, 1.45 * 72, W - 3.9 * 72, 2.0 * 72], repeatRows=1)
        t.setStyle(TableStyle(grid))
        story.append(t)
    elif mode == "questions":
        for it in items:
            meta = " &middot; ".join(x for x in (escape(it["where"]) if it["where"].startswith("Near") else "",
                                                 POINTS(it["points"])) if x)
            parts = [p(f"<b>{it['n']}.</b> {escape(it['name'])}" + (f" <font size=9 color='#555555'>({meta})</font>" if meta else ""), 12)]
            if it["qtype"] == "choice" or it["choices"]:
                parts += [Spacer(1, 4), p(" &nbsp;&nbsp; ".join(f"&#9744; {escape(c)}" for c in it["choices"]), 11)]
            elif it["qtype"] == "photo":
                parts += [Spacer(1, 4), p("<i>Photo answer: show it at the finish.</i>", 10)]
            else:
                parts += [Spacer(1, 14), HRFlowable(width="70%" if it["qtype"] == "number" else "100%", thickness=0.75,
                                                    color=colors.black, hAlign="LEFT", spaceBefore=0, spaceAfter=0)]
            story += [KeepTogether(parts), Spacer(1, 14)]
    elif mode == "answers":
        rows = [[p("No.", 10, True), p("Question", 10, True), p("Accepted answers", 10, True), p("Points", 10, True), p("Where", 10, True)]]
        for it in items:
            ans = escape("; ".join(it["answers"])) or ("Judge the photo" if it["qtype"] == "photo" else "&ndash;")
            if it["within"]:
                ans += f" (&plusmn;{it['within']:g})"
            rows.append([p(str(it["n"]), 11, True), p(escape(it["name"]), 10), p(ans, 10),
                         p(str(it["points"] if it["points"] is not None else 1), 10), p(escape(it["where"]) or "&ndash;", 10)])
        t = Table(rows, colWidths=[0.45 * 72, W - 5.05 * 72, 2.1 * 72, 0.6 * 72, 1.9 * 72], repeatRows=1)
        t.setStyle(TableStyle(grid))
        story.append(t)
    elif mode == "scorecard":              # two cards a page, cut between them
        def card():
            rows = [[p("Stop", 10, True), p("Card", 10, True), p("Dealer's initials", 10, True)]]
            for it in items:
                rows.append([p(f"<b>{it['n']}</b> &nbsp;" + (escape(it["name"]) if it["shown"] else "Stop " + str(it["n"])), 11), "", ""])
            t = Table(rows, colWidths=[W - 3.4 * 72, 1.6 * 72, 1.8 * 72], rowHeights=[None] + [26] * len(items))
            t.setStyle(TableStyle(grid + [("VALIGN", (0, 1), (-1, -1), "MIDDLE")]))
            return [p(f"<b>{escape(m['title'])}</b>", 15), Spacer(1, 4),
                    p("Car no. __________ &nbsp;&nbsp; Team ______________________________", 11), Spacer(1, 8), t,
                    Spacer(1, 10), p("Best hand: ______________________________________", 12)]
        two = len(items) <= 9
        story += card()
        if two:
            story += [Spacer(1, 18), HRFlowable(width="100%", thickness=0.75, color=colors.grey, dash=(4, 3), spaceAfter=18)] + card()
    elif mode == "card_stops":
        rows = [[p("No.", 10, True), p("Stop", 10, True), p("Where", 10, True), p("How the card is dealt", 10, True)]]
        for it in items:
            rows.append([p(str(it["n"]), 11, True),
                         p(f"<b>{escape(it['name'])}</b>" + (f"<br/>{escape(it['details'])}" if it["details"] else "")
                           + ("" if it["shown"] else "<br/><i>Hidden: not named on the scorecards</i>"), 10),
                         p(escape(it["where"]) or "&ndash;", 10), p(escape(HOW.get(it["how"], "")), 10)])
        t = Table(rows, colWidths=[0.45 * 72, W - 4.85 * 72, 2.0 * 72, 2.4 * 72], repeatRows=1)
        t.setStyle(TableStyle(grid))
        story.append(t)

    buf = io.BytesIO()
    pad = 6
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=po.MARGIN_X - pad, rightMargin=po.MARGIN_X - pad,
                            topMargin=po.MARGIN_TOP - pad, bottomMargin=po.MARGIN_BOTTOM - pad,
                            title=f"{m['title']} - {m['label']}")
    doc.build(story, canvasmaker=po._canvas_class(m["footer_left"], m["footer_right"]))
    return buf.getvalue()
