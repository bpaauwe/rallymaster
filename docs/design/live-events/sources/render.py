import pathlib, sys
from playwright.sync_api import sync_playwright
HERE = pathlib.Path(__file__).parent
out = pathlib.Path(sys.argv[1])
sizes = {"11": (1280, 1000), "12.": (1280, 1240), "12b": (1280, 820), "13": (1280, 1180), "14": (1280, 900), "15": (390, 844)}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    for f in sorted(HERE.glob("1*.html")):
        w, h = next(v for k, v in sizes.items() if f.name.startswith(k))
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1)
        pg.goto(f.as_uri()); pg.wait_for_timeout(150)
        full = pg.evaluate("document.documentElement.scrollHeight")
        pg.screenshot(path=str(out / (f.stem + ".png")), full_page=w > 500 and full > h and "12b" not in f.name)
        pg.close()
        print(f.stem, full)
