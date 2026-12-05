"""Builds the favicon set in ../static from pin_logo.png (the map pin with a mountain road and a
checkered flag).

    python tools/make_icons.py

The source is a full-color logo on a near-white background. The background around the pin is made
transparent (the pin's orange outline closes it off, so the white inside stays), and the pin is
trimmed and centered:

- browser tab icons (16, 32 and favicon.ico with 16/32/48): the pin on a transparent background, as
  large as it fits; its orange outline shows on light and dark tabs alike;
- home screen icons (Apple 180, Android 192 and 512): the pin on an opaque white square with a margin,
  since iOS fills transparency with black and launchers crop to their own shapes.
"""
import io
import os
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "static")
SOURCE = os.path.join(HERE, "pin_logo.png")
BG_TOLERANCE = 28        # how far from white a background pixel may be (the source's white is a little noisy)


def load_logo():
    """The pin, RGBA, with the background around it transparent and trimmed to the pin."""
    im = Image.open(SOURCE).convert("RGB")
    w, h = im.size
    # flood the background from every edge pixel that is near white, marking it with a key color
    key = (255, 0, 255)
    flood = im.copy()
    for x, y in [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] + [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]:
        r, g, b = flood.getpixel((x, y))
        if min(r, g, b) >= 255 - BG_TOLERANCE:
            ImageDraw.floodfill(flood, (x, y), key, thresh=BG_TOLERANCE)
    bg = Image.eval(ImageChops.difference(flood, Image.new("RGB", (w, h), key)).convert("L"), lambda v: 255 if v == 0 else 0)
    # a soft edge: a pixel just outside the pin takes the alpha of how far it is from white
    alpha = Image.eval(bg, lambda v: 255 - v)
    edge = ImageChops.multiply(bg, alpha.filter(ImageFilter.MaxFilter(3)))      # background pixels touching the pin
    whiteness = Image.eval(im.convert("L"), lambda v: max(0, min(255, (255 - v) * 255 // (BG_TOLERANCE * 3))))
    alpha = ImageChops.lighter(alpha, ImageChops.multiply(whiteness, edge))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out.crop(alpha.getbbox())


def place(logo, size, fill, background=None):
    """The logo scaled so its longer side is `fill` of `size`, centered on a size x size image."""
    s = size * 4                                              # draw larger, then shrink, for smooth edges
    img = Image.new("RGBA", (s, s), background or (0, 0, 0, 0))
    scale = s * fill / max(logo.size)
    lg = logo.resize((max(1, round(logo.width * scale)), max(1, round(logo.height * scale))), Image.LANCZOS)
    img.alpha_composite(lg, ((s - lg.width) // 2, (s - lg.height) // 2))
    return img.resize((size, size), Image.LANCZOS)


def write_ico(path, images):
    """A .ico holding several PNG-compressed sizes."""
    blobs = []
    for im in images:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        blobs.append((im.width, im.height, buf.getvalue()))
    head = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = b""
    for w, h, data in blobs:
        entries += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with open(path, "wb") as f:
        f.write(head + entries + b"".join(data for _, _, data in blobs))


def main():
    os.makedirs(OUT, exist_ok=True)
    logo = load_logo()
    small = {n: place(logo, n, fill=1.0) for n in (16, 32, 48)}
    small[16].save(os.path.join(OUT, "favicon-16x16.png"))
    small[32].save(os.path.join(OUT, "favicon-32x32.png"))
    write_ico(os.path.join(OUT, "favicon.ico"), [small[16], small[32], small[48]])
    white = (255, 255, 255, 255)
    place(logo, 180, 0.8, white).convert("RGB").save(os.path.join(OUT, "apple-touch-icon.png"))
    place(logo, 192, 0.78, white).save(os.path.join(OUT, "android-chrome-192x192.png"))
    place(logo, 512, 0.78, white).save(os.path.join(OUT, "android-chrome-512x512.png"))
    print("wrote icons to", OUT)


if __name__ == "__main__":
    main()
