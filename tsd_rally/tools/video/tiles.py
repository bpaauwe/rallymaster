"""Street-map tiles for the video, drawn from the app's road map (OpenStreetMap data): roads by class, with
names along them. Writes tiles/{z}/{x}/{y}.png for the Cameron Park area.

    python3 tiles.py
"""
import collections
import json
import math
import pathlib
import sqlite3

from PIL import Image, ImageDraw, ImageFont

from paths import WORK, ROAD_MAP as MAP
OUT = WORK / "tiles"
S, N, W, E = 38.625, 38.705, -121.02, -120.905
ZOOMS = range(12, 18)
BG = (242, 239, 233)
FONT = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"

# class: (width at z16 in px, fill, casing)
STYLE = {
    "motorway": (11, (233, 144, 160), (200, 100, 120)),
    "trunk": (10, (249, 178, 156), (205, 130, 110)),
    "primary": (10, (252, 214, 164), (190, 150, 100)),
    "secondary": (9, (247, 250, 191), (170, 170, 120)),
    "tertiary": (8, (255, 255, 255), (180, 180, 170)),
    "unclassified": (7, (255, 255, 255), (190, 190, 180)),
    "residential": (7, (255, 255, 255), (190, 190, 180)),
    "service": (4, (255, 255, 255), (200, 200, 190)),
    "link": (6, (240, 200, 170), (200, 150, 120)),
}
ORDER = ["service", "residential", "unclassified", "tertiary", "link", "secondary", "primary", "trunk", "motorway"]
MIN_Z = {"service": 15, "residential": 13, "unclassified": 13}


def cls(hw):
    if hw.endswith("_link"):
        return "link"
    if hw in STYLE:
        return hw
    if hw in ("living_street", "road"):
        return "residential"
    return None


def px(lat, lon, z):
    n = 256 * 2 ** z
    x = (lon + 180) / 360 * n
    r = math.radians(lat)
    y = (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n
    return x, y


def tile_of(lat, lon, z):
    x, y = px(lat, lon, z)
    return int(x // 256), int(y // 256)


def load():
    c = sqlite3.connect(MAP)
    tags = {i: json.loads(j) for i, j in c.execute("SELECT id, json FROM tagsets")}
    nodes = {i: (la, lo) for i, la, lo in c.execute(
        "SELECT id, lat, lon FROM nodes WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
        (S - .01, N + .01, W - .01, E + .01))}
    edges, seen = [], set()
    for a, b, t in c.execute("SELECT a, b, tagset FROM edges"):
        if a in nodes and b in nodes and (b, a) not in seen:
            seen.add((a, b))
            edges.append((a, b, tags[t]))
    return nodes, edges


def label_name(t):
    n = t.get("name", "")
    for long, short in ((" Road", " Rd"), (" Drive", " Dr"), (" Lane", " Ln"), (" Street", " St"),
                        (" Boulevard", " Blvd"), (" Avenue", " Ave"), (" Court", " Ct"), (" Way", " Way")):
        if n.endswith(long):
            n = n[: -len(long)] + short
    if t.get("highway") == "motorway":
        n = t.get("ref", n).replace("US ", "US ")
    return n


def chains(edges, nodes):
    """Edges of one name joined into polylines."""
    by = collections.defaultdict(list)
    for a, b, t in edges:
        n = label_name(t)
        by[(n, cls(t.get("highway", "")))].append((a, b))
    out = []
    for key, es in by.items():
        adj = collections.defaultdict(list)
        for a, b in es:
            adj[a].append(b)
            adj[b].append(a)
        used = set()
        for a, b in es:
            if (a, b) in used:
                continue
            line = [a, b]
            used |= {(a, b), (b, a)}
            for end in (1, 0):
                while True:
                    tip = line[-1] if end else line[0]
                    nxt = [n for n in adj[tip] if (tip, n) not in used]
                    if len(nxt) != 1 and len(adj[tip]) != 2:
                        break
                    if not nxt:
                        break
                    n = nxt[0]
                    used |= {(tip, n), (n, tip)}
                    if end:
                        line.append(n)
                    else:
                        line.insert(0, n)
            out.append((key, [nodes[x] for x in line]))
    return out


def render(z, nodes, lines, names):
    x0, y0 = px(N, W, z)
    x1, y1 = px(S, E, z)
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    ox, oy = tx0 * 256, ty0 * 256
    w, h = (tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256
    ss = 2                                                    # drawn at twice the size, then reduced: smooth
    im = Image.new("RGB", (w * ss, h * ss), BG)
    d = ImageDraw.Draw(im)
    k = 2 ** (z - 16)
    scale = max(.35, min(1.6, k ** .6))

    def P(ll):
        x, y = px(ll[0], ll[1], z)
        return ((x - ox) * ss, (y - oy) * ss)

    groups = collections.defaultdict(list)
    for (name, c), pts in lines:
        if c and z >= MIN_Z.get(c, 0):
            groups[c].append([P(p) for p in pts])
    for layer in ("casing", "fill"):
        for c in ORDER:
            wd, fill, casing = STYLE[c]
            width = max(1, wd * scale * ss)
            wl = int(width + 2 * ss) if layer == "casing" else int(width)
            col = casing if layer == "casing" else fill
            for pl in groups[c]:
                d.line(pl, fill=col, width=wl, joint="curve")
                for q in (pl[0], pl[-1]):
                    r = wl / 2
                    d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=col)
    if z >= 14:
        size = int((11 if z <= 14 else 12 if z == 15 else 13) * ss)
        font = ImageFont.truetype(FONT, size)
        taken = []
        for (name, c), pts in sorted(names, key=lambda x: -ORDER.index(x[0][1]) if x[0][1] else 0):
            if not name or c is None or z < MIN_Z.get(c, 0) + 1 and c in ("residential", "unclassified") and z < 15:
                continue
            P2 = [P(p) for p in pts]
            tw = d.textlength(name, font=font) + 8 * ss
            # the straightest stretch long enough for the name
            best = None
            for i in range(len(P2) - 1):
                ax, ay = P2[i]
                h0 = math.atan2(P2[i + 1][1] - ay, P2[i + 1][0] - ax)
                for j in range(i + 1, len(P2)):
                    bx, by = P2[j]
                    hj = math.atan2(by - P2[j - 1][1], bx - P2[j - 1][0])
                    dh = abs((hj - h0 + math.pi) % (2 * math.pi) - math.pi)
                    if dh > .35:
                        break
                    L = math.hypot(bx - ax, by - ay)
                    if L >= tw and (best is None or L > best[0]):
                        best = (L, (ax, ay), (bx, by))
            if not best:
                continue
            L, (ax, ay), (bx, by) = best
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            if not (0 < cx < w * ss and 0 < cy < h * ss):
                continue
            ang = math.degrees(math.atan2(by - ay, bx - ax))
            if ang > 90:
                ang -= 180
            elif ang < -90:
                ang += 180
            box = (cx - tw / 2, cy - tw / 2, cx + tw / 2, cy + tw / 2)
            if any(not (box[2] < t[0] or box[0] > t[2] or box[3] < t[1] or box[1] > t[3]) for t in taken):
                continue
            taken.append(box)
            lab = Image.new("RGBA", (int(tw + 4 * ss), int(size * 1.8)), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lab)
            ld.text((lab.width / 2, lab.height / 2), name, font=font, anchor="mm", fill=(60, 60, 60),
                    stroke_width=int(2 * ss), stroke_fill=(255, 255, 255))
            lab = lab.rotate(-ang, expand=True, resample=Image.BICUBIC)
            im.paste(lab, (int(cx - lab.width / 2), int(cy - lab.height / 2)), lab)
    im = im.resize((w, h), Image.LANCZOS)
    n = 0
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            t = im.crop(((tx - tx0) * 256, (ty - ty0) * 256, (tx - tx0 + 1) * 256, (ty - ty0 + 1) * 256))
            p = OUT / str(z) / str(tx) / f"{ty}.png"
            p.parent.mkdir(parents=True, exist_ok=True)
            t.save(p)
            n += 1
    return n


if __name__ == "__main__":
    nodes, edges = load()
    names = chains(edges, nodes)
    print(len(nodes), "nodes", len(edges), "edges", len(names), "stretches")
    import shutil
    shutil.rmtree(OUT, ignore_errors=True)
    for z in ZOOMS:
        print(z, render(z, nodes, names, names), "tiles", flush=True)
    from PIL import Image as I
    I.new("RGB", (256, 256), BG).save(OUT / "blank.png")
