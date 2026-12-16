"""Turn the ChatGPT-generated magenta-background images in raw/ into assets/sheet.png.

Usage: python -I tools/make_sprites.py <project_dir>
"""
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(sys.argv[1])
RAW, OUT = ROOT / "raw", ROOT / "assets"
F = 96  # output frame size in px (game draws a 32-unit tile at 3x)


def key_magenta(img):
    """Chroma-key the magenta background and remove magenta spill from edges."""
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = np.minimum(r, b) - g                      # how magenta a pixel is
    alpha = 1 - np.clip((m - 95) / (190 - 95), 0, 1)
    spill = np.clip(np.minimum(r, b) - g, 0, None) * (1 - alpha)
    rgb = np.stack([r - spill, g, b - spill], -1).clip(0, 255)
    rgba = np.dstack([rgb, alpha * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def cells(img, rows, cols):
    w, h = img.size
    return [[img.crop((c * w // cols, r * h // rows, (c + 1) * w // cols, (r + 1) * h // rows))
             for c in range(cols)] for r in range(rows)]


def trim(im):
    bb = im.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    return im.crop(bb) if bb else im


def fit(im, size, scale, anchor="bottom", pad=2):
    """Scale by a shared factor and place in a size x size frame."""
    w, h = im.size
    im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    frame = Image.new("RGBA", (size, size))
    x = (size - im.width) // 2
    y = size - pad - im.height if anchor == "bottom" else (size - im.height) // 2
    frame.alpha_composite(im, (x, max(0, y)))
    return frame


def square_fill(im, size):
    """For tiles: crop the opaque square and stretch it to fill the frame."""
    return trim(im).resize((size, size), Image.LANCZOS)


frames = {}

# characters: 4 rows (mint, sky, pink, gold) x 3 cols (front, back, side-right)
chars = cells(key_magenta(Image.open(RAW / "chars.png")), 4, 3)
trimmed = [[trim(c) for c in row] for row in chars]
tallest = max(c.height for row in trimmed for c in row)
widest = max(c.width for row in trimmed for c in row)
s = min((F - 4) / tallest, (F - 4) / widest)
for r, row in enumerate(trimmed):
    for c, im in enumerate(row):
        frames[f"bot{r}_{['down', 'up', 'side'][c]}"] = fit(im, F, s)

# tiles: 2x2 (floor, wall, crate, border)
tiles_path = RAW / "tiles.png"
if tiles_path.exists():
    t = cells(key_magenta(Image.open(tiles_path)), 2, 2)
    for name, im in zip(["floor", "wall", "crate", "border"], [t[0][0], t[0][1], t[1][0], t[1][1]]):
        frames[name] = square_fill(im, F)

# items: 2 rows x 3 cols (bomb, pw_bomb, pw_fire / pw_speed, blast, beam)
items_path = RAW / "items.png"
if items_path.exists():
    it = cells(key_magenta(Image.open(items_path)), 2, 3)
    names = [["bomb", "pw_bomb", "pw_fire"], ["pw_speed", "blast", "beam"]]
    for r in range(2):
        for c in range(3):
            im = trim(it[r][c])
            n = names[r][c]
            if n == "beam":
                frames[n] = im.resize((F, F), Image.LANCZOS)  # stretched across a tile
            else:
                sc = (F - 8) / max(im.size)
                frames[n] = fit(im, F, sc, anchor="center")

# glow effects on black (overrides blast/beam): brightness becomes alpha ("unmultiply" black)
fx_path = RAW / "fx.png"
if fx_path.exists():
    a = np.asarray(Image.open(fx_path).convert("RGB")).astype(np.float32)
    al = a.max(axis=2, keepdims=True)
    al = np.where(al < 10, 0, al)                     # kill JPEG-ish noise in the black
    rgb = np.where(al > 0, a * 255 / np.maximum(al, 1), 0)
    fx = Image.fromarray(np.dstack([rgb, al]).clip(0, 255).astype(np.uint8), "RGBA")
    w, h = fx.size
    left, right = fx.crop((0, 0, w // 2, h)), fx.crop((w // 2, 0, w, h))
    blast = trim(left)
    frames["blast"] = fit(blast, F, (F - 2) / max(blast.size), anchor="center", pad=0)
    # beam: keep its full glow height, cut a uniform stretch from the middle of its length
    bb = right.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
    x0, y0, x1, y1 = bb
    inset = (x1 - x0) // 6
    beam = right.crop((x0 + inset, y0, x1 - inset, y1))
    side = max(beam.height, 1)
    frame = Image.new("RGBA", (F, F))
    bh = F  # glow fills the tile height; core sits on the middle line
    frame.alpha_composite(beam.resize((F, bh), Image.LANCZOS), (0, (F - bh) // 2))
    frames["beam"] = frame

# Blender renders (tools/render_robots.py) replace the generated robots and bomb
extra = {}
meta_path = ROOT / "renders" / "meta.json"
if meta_path.exists():
    meta = json.loads(meta_path.read_text())
    rd = meta_path.parent
    bots = {n: Image.open(rd / f"{n}.png").convert("RGBA") for n in meta["files"] if n.startswith("bot")}
    for k in [k for k in frames if k.startswith("bot")]:
        del frames[k]
    # crop every robot frame to one shared box so the ground anchor stays valid
    box = None
    for im in bots.values():
        bb = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        box = bb if box is None else (min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3]))
    box = (max(0, box[0] - 2), max(0, box[1] - 2), box[2] + 2, box[3] + 2)
    for n, im in bots.items():
        frames[n] = im.crop(box)
    ax, ay = meta["anchor"]
    extra["bot"] = {"res": meta["res"], "walk": meta["walk"], "w": box[2] - box[0], "h": box[3] - box[1],
                    "anchor": [round(ax - box[0], 2), round(ay - box[1], 2)]}
    bomb = trim(Image.open(rd / "bomb.png").convert("RGBA"))
    frames["bomb"] = fit(bomb, F, (F - 6) / max(bomb.size), anchor="center")

# Blender explosion cross (tools/render_explosion.py) sliced into tiles:
# c = center, hm/he = horizontal middle/end (right arm), vm/ve = vertical (up arm).
GUTTER = {}
ex_meta = ROOT / "renders" / "explosion" / "meta.json"
if ex_meta.exists():
    em = json.loads(ex_meta.read_text())
    tp, mid = em["tile"], em["span"] // 2
    cells_at = {"c": (mid, mid), "hm": (mid + 1, mid), "he": (mid + 2, mid), "vm": (mid, mid - 1), "ve": (mid, mid - 2)}
    for f in range(em["frames"]):
        im = Image.open(ex_meta.parent / f"ex_{f:02}.png").convert("RGBA")
        for k, (cx, cy) in cells_at.items():
            name = f"ex_{k}_{f}"
            frames[name] = im.crop((cx * tp, cy * tp, (cx + 1) * tp, (cy + 1) * tp))
            GUTTER[name] = 2
    frames.pop("blast", None)
    frames.pop("beam", None)
    extra["explosion"] = {"frames": em["frames"]}


def padded(name, im):
    """Replicate edge pixels outward so tiles drawn edge-to-edge never sample a neighbour."""
    g = GUTTER.get(name, 0)
    if not g:
        return im
    a = np.pad(np.asarray(im), ((g, g), (g, g), (0, 0)), mode="edge")
    return Image.fromarray(a, "RGBA")


# pack: shelves of equal-height frames
OUT.mkdir(exist_ok=True)
W = 1024
x = y = shelf = 0
placed = {}
padded_frames = {n: padded(n, im) for n, im in frames.items()}
for name, im in sorted(padded_frames.items(), key=lambda kv: -kv[1].height):
    if x + im.width > W:
        x, y, shelf = 0, y + shelf, 0
    placed[name] = (x, y)
    x += im.width
    shelf = max(shelf, im.height)
sheet = Image.new("RGBA", (W, y + shelf))
atlas = {}
for name, (px, py) in placed.items():
    sheet.alpha_composite(padded_frames[name], (px, py))
    g = GUTTER.get(name, 0)
    atlas[name] = [px + g, py + g, frames[name].width, frames[name].height]
sheet.save(OUT / "sheet.webp", lossless=False, quality=92, method=6, alpha_quality=100)
(OUT / "sheet.json").write_text(json.dumps({"frame": F, "frames": atlas, **extra}, indent=1))
print(f"{len(frames)} frames -> {sheet.size}, {(OUT / 'sheet.webp').stat().st_size // 1024} KB webp")
