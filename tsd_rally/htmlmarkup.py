"""HTML to the sheets' plain-text markup, for text imported from older systems.

    <b>, <strong>                   **bold**
    <i>, <em>                       *italic*
    <p>, <div>, <h1>-<h6>, <hr>     a paragraph (blank line); headings are also bold
    <br>                            a new line
    <ul><li>                        "- " bullets;  <ol><li>  "1. ", "2. " lines
    <a href="url">text</a>          text (url)
    <table> rows                    one line per row, cells joined with " | "
    <script>, <style>               dropped;  other tags dropped, their text kept
    &amp; &nbsp; ...                the characters

Text with only inline tags (<b>, <i>, <a> ...) and plain line breaks is converted line by line,
keeping its line breaks, as older systems often stored it that way. Text with no tags only has its
character codes (&amp;) decoded.
"""
import html
import re
from html.parser import HTMLParser

TAG_RE = re.compile(r"</?(?:b|strong|i|em|u|p|div|br|span|font|ul|ol|li|a|h[1-6]|hr|table|tr|td|th|tbody|thead|"
                    r"center|blockquote|pre|small|big|sup|sub|img|script|style)\b[^>]*>", re.I)
BLOCK_RE = re.compile(r"<(?:p|br|div|li|ul|ol|h[1-6]|table|tr|hr|pre|blockquote|center)\b", re.I)
ENTITY_RE = re.compile(r"&(?:#\d+|#x[0-9a-f]+|[a-z]+);", re.I)
BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "blockquote", "center", "pre", "hr"}


def looks_like_html(text):
    return bool(TAG_RE.search(text or ""))


class _Converter(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []          # finished lines; "" between paragraphs
        self.spans = []          # open bold/italic: (marker, buffer start index)
        self.buf = []            # text of the current line
        self.lists = []          # ["ul"] or ["ol", n]
        self.skip = 0
        self.links = []
        self.cells = None
        self.pre = 0

    # -- lines and paragraphs
    def _end_line(self):
        line = "".join(self.buf).strip()
        if not self.pre:
            line = re.sub(r"[ \t]+", " ", line)
        self.buf = []
        if line:
            self.lines.append(line)

    def _paragraph(self):
        self._end_line()
        if self.lines and self.lines[-1] != "":
            self.lines.append("")

    # -- tags
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "br":
            self._end_line()
        elif tag in BLOCK:
            self._paragraph()
            if tag == "ul":
                self.lists.append(["ul", 0])
            elif tag == "ol":
                self.lists.append(["ol", int(a.get("start") or 1) - 1])
            elif tag == "pre":
                self.pre += 1
            elif tag.startswith("h"):
                self.spans.append(("**", len(self.buf)))
        elif tag == "li":
            self._end_line()
            kind = self.lists[-1] if self.lists else ["ul", 0]
            if kind[0] == "ol":
                kind[1] += 1
                self.buf.append(f"{kind[1]}. ")
            else:
                self.buf.append("- ")
        elif tag in ("b", "strong"):
            self.spans.append(("**", len(self.buf)))
        elif tag in ("i", "em"):
            self.spans.append(("*", len(self.buf)))
        elif tag == "a":
            self.links.append((a.get("href") or "", len(self.buf)))
        elif tag == "tr":
            self._end_line()
            self.cells = []
        elif tag in ("td", "th") and self.cells is not None:
            self.cells.append(len(self.buf))

    def _close_span(self, marker):
        for k in range(len(self.spans) - 1, -1, -1):
            if self.spans[k][0] == marker:
                _, start = self.spans.pop(k)
                text = "".join(self.buf[start:])
                core = text.strip()
                if core:
                    lead, trail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
                    self.buf[start:] = [f"{lead}{marker}{core}{marker}{trail}"]
                return

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(self.skip - 1, 0)
        elif tag in ("b", "strong"):
            self._close_span("**")
        elif tag in ("i", "em"):
            self._close_span("*")
        elif tag == "a" and self.links:
            href, start = self.links.pop()
            text = "".join(self.buf[start:]).strip()
            if href and not href.startswith(("#", "javascript:")) and href.rstrip("/") != text.rstrip("/"):
                self.buf.append(f" ({href})" if text else href)
        elif tag == "li":
            self._end_line()
        elif tag == "tr" and self.cells is not None:
            starts = self.cells + [len(self.buf)]
            parts = ["".join(self.buf[starts[k]:starts[k + 1]]).strip() for k in range(len(self.cells))]
            self.buf = ["".join(self.buf[:starts[0]]) + " | ".join(p for p in parts if p)]
            self._end_line()
            self.cells = None
        elif tag in BLOCK:
            if tag.startswith("h"):
                self._close_span("**")
            if tag in ("ul", "ol") and self.lists:
                self.lists.pop()
            if tag == "pre":
                self.pre = max(self.pre - 1, 0)
            self._paragraph()

    def handle_data(self, data):
        if self.skip:
            return
        if self.pre:
            parts = data.split("\n")
            for k, part in enumerate(parts):
                if k:
                    self._end_line()
                self.buf.append(part)
        else:
            self.buf.append(re.sub(r"\s+", " ", data))

    def result(self):
        self._end_line()
        while self.lines and self.lines[-1] == "":
            self.lines.pop()
        while self.lines and self.lines[0] == "":
            self.lines.pop(0)
        return "\n".join(self.lines)


def _convert(text):
    c = _Converter()
    c.feed(text)
    c.close()
    return c.result()


def to_markup(text):
    """Text with HTML -> text with the sheets' markup."""
    text = text or ""
    if not looks_like_html(text):
        return html.unescape(text) if ENTITY_RE.search(text) else text
    if not BLOCK_RE.search(text):           # inline tags only: keep the text's own line breaks
        return "\n".join(_convert(line) if line.strip() else "" for line in text.replace("\r\n", "\n").split("\n"))
    return _convert(text)


def to_markup_inline(text):
    """For one route instruction: the same conversion, with line breaks as \\n."""
    if not looks_like_html(text):
        return to_markup(text)
    return "\\n".join(l for l in to_markup(text).split("\n") if l.strip())
