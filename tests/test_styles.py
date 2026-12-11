"""The site's colors come from the tokens at the top of static/site.css, and nowhere else.

A new hard-coded color (#hex, rgb(), hsl()) in a stylesheet, a template's <style> block or a style=""
attribute fails here: add a token (or use one that fits) instead, so the brand stays consistent. The
brand colors, the button orange, the warning amber, white and black are valid anywhere (ALLOWED).
Printed sheets keep their own print colors, matched to pdf_output.py, and are left out.
"""
import os
import pathlib
import re

APP = pathlib.Path(__file__).resolve().parent.parent / "tsd_rally"
PRINTED = {"output.html", "team_cards.html", "drive_cards.html"}
# Valid anywhere: navy, rally orange, sky blue, light gray; the darker orange for buttons with white text;
# warning amber; white; black
ALLOWED = {"#0e3a5f", "#f26522", "#b7d0e3", "#e5e7eb", "#c94c15", "#f59e0b",
           "#fff", "#ffffff", "#000", "#000000"}
COLOR = re.compile(r"(?<!&)#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(")
TOKEN = re.compile(r"var\(--([\w-]+)")


def site_css():
    return (APP / "static" / "site.css").read_text()


def token_blocks(css):
    """The :root block and the dark-mode override block, where colors are written as values."""
    root = re.search(r"^:root\{.*?^\}", css, re.S | re.M).group(0)
    dark = re.search(r"^@media \(prefers-color-scheme:dark\)\{.*?^\}", css, re.S | re.M).group(0)
    return root, dark


def css_regions(path):
    text = path.read_text()
    if path.suffix == ".css":
        if path.name == "site.css":
            for block in token_blocks(text):
                text = text.replace(block, "")
        return [re.sub(r"/\*.*?\*/", "", text, flags=re.S)]
    return re.findall(r"<style[^>]*>(.*?)</style>", text, re.S) + re.findall(r'style="([^"]*)"', text)


def styled_files():
    files = sorted((APP / "static").glob("*.css")) + sorted((APP / "templates").rglob("*.html"))
    return [f for f in files if f.name not in PRINTED]


def test_colors_only_in_the_tokens():
    found = []
    for f in styled_files():
        for region in css_regions(f):
            for m in COLOR.finditer(region):
                if m.group(0).lower() in ALLOWED:
                    continue
                found.append(f"{f.relative_to(APP)}: ...{region[max(0, m.start() - 40):m.end() + 12]}...")
    assert not found, "Hard-coded colors (use a token from site.css):\n" + "\n".join(found)


def test_every_token_used_is_defined():
    root, _ = token_blocks(site_css())
    defined = set(re.findall(r"--([\w-]+)\s*:", root))
    for f in styled_files():     # local sizes such as stop-editor.css's --tap and the carousel's --per
        defined |= set(re.findall(r"--([\w-]+)\s*:", f.read_text()))   # (a color there fails the test above)
    missing = []
    for f in styled_files():
        text = re.sub(r"/\*.*?\*/", "", f.read_text(), flags=re.S)
        for name in set(TOKEN.findall(text)) - defined:
            missing.append(f"{f.relative_to(APP)}: --{name}")
    assert not missing, "Tokens used but not defined in site.css:\n" + "\n".join(sorted(missing))


def test_brand_colors():
    root, _ = token_blocks(site_css())
    for name, value in {"brand-navy": "#0e3a5f", "brand-orange": "#f26522", "brand-sky": "#b7d0e3", "brand-gray": "#e5e7eb",
                        "orange-600": "#c94c15", "warn-strong": "#f59e0b"}.items():
        assert re.search(rf"--{name}:{value};", root, re.I), name
        assert value in ALLOWED


def test_stylesheet_links_are_versioned(app):
    with app.test_request_context():
        from styleurl import css_url
        url = css_url("site.css")
    assert re.fullmatch(r"/static/site\.css\?v=[0-9a-f]{10}", url)
    page = app.test_client().get("/login").data.decode()
    assert url in page
