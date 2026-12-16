"""Build the home-screen icons from a high-resolution Blender render.

  blender -b -P tools/render_robots.py -- <render_dir> 640 icon
  python tools/make_icons.py <render_dir> <project_dir>

Writes icons/icon-512.png, icons/icon-192.png and icons/apple-touch-icon.png.
The art stays inside the central 80% circle, so the same image works as a
maskable icon (Android crops it to a circle, squircle or rounded square).
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

src, root = Path(sys.argv[1]), Path(sys.argv[2])
N = 1024  # work size, downsampled at the end


def crop(path):
    im = Image.open(path).convert("RGBA")
    return im.crop(im.getbbox())


def radial(n, inner, outer, cx=0.5, cy=0.42, r=0.75):
    y, x = np.mgrid[0:n, 0:n] / n
    t = np.clip(np.hypot(x - cx, y - cy) / r, 0, 1)[..., None] ** 1.3
    c = np.array(inner) * (1 - t) + np.array(outer) * t
    return Image.fromarray(c.astype(np.uint8), "RGB").convert("RGBA")


icon = radial(N, (52, 60, 128), (16, 18, 40))

# warm glow behind the robot
glow = Image.new("RGBA", (N, N), (0, 0, 0, 0))
g = np.zeros((N, N, 4), np.uint8)
y, x = np.mgrid[0:N, 0:N] / N
a = np.clip(1 - np.hypot(x - 0.5, y - 0.55) / 0.36, 0, 1) ** 2
g[..., 0], g[..., 1], g[..., 2], g[..., 3] = 255, 170, 40, (a * 90).astype(np.uint8)
icon = Image.alpha_composite(icon, Image.fromarray(g, "RGBA"))

bot, bomb = crop(src / "bot0_down_0.png"), crop(src / "bomb.png")


def place(img, h, cx, bottom):
    w = round(img.width * h / img.height)
    img = img.resize((w, h), Image.LANCZOS)
    x, y = round(cx - w / 2), round(bottom - h)
    # soft contact shadow
    sh = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    e = Image.new("L", (N, N), 0)
    from PIL import ImageDraw
    ImageDraw.Draw(e).ellipse([cx - w * 0.42, bottom - h * 0.06, cx + w * 0.42, bottom + h * 0.05], fill=120)
    sh.putalpha(e.filter(ImageFilter.GaussianBlur(h * 0.03)))
    out = Image.alpha_composite(icon_ref[0], sh)
    out.alpha_composite(img, (x, y))
    icon_ref[0] = out


icon_ref = [icon]
place(bot, round(N * 0.56), N * 0.46, N * 0.80)     # robot, inside the safe circle
place(bomb, round(N * 0.27), N * 0.70, N * 0.82)    # bomb at its feet, lower right
icon = icon_ref[0].convert("RGB")

out = root / "icons"
out.mkdir(exist_ok=True)
for name, size in [("icon-512.png", 512), ("icon-192.png", 192), ("apple-touch-icon.png", 180)]:
    icon.resize((size, size), Image.LANCZOS).save(out / name, optimize=True)
    print(out / name)
