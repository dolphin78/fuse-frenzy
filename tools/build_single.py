"""Bundle the game into one self-contained HTML file: dist/fuse-frenzy.html.

Inlines assets/sheet.webp (as a data URI), assets/sheet.json, and the Fredoka
font (fetched once from Google Fonts and cached in tools/.font-cache/).
Usage: python tools/build_single.py <project_dir>
"""
import base64, json, re, sys, urllib.request
from pathlib import Path

ROOT = Path(sys.argv[1])
html = (ROOT / "index.html").read_text(encoding="utf-8")

# 1. sprite sheet + atlas
img = base64.b64encode((ROOT / "assets/sheet.webp").read_bytes()).decode()
atlas = json.dumps(json.loads((ROOT / "assets/sheet.json").read_text()), separators=(",", ":"))
for old, new in [
    ('fetch("assets/sheet.json").then(r => r.json())', f"Promise.resolve({atlas})"),
    ('sheet.src = "assets/sheet.webp"', f'sheet.src = "data:image/webp;base64,{img}"'),
]:
    assert old in html, old
    html = html.replace(old, new)
html = html.replace("Serve this folder over HTTP, for example with <kbd>python -m http.server</kbd>.",
                    "The embedded sprite data could not be decoded.")

# 2. font: replace the Google Fonts <link>s with inline @font-face rules
FONT_CSS = "https://fonts.googleapis.com/css2?family=Fredoka:wght@500;600;700&display=swap"
cache = ROOT / "tools/.font-cache"
cache.mkdir(exist_ok=True)
css_file = cache / "fredoka.css"
try:
    if not css_file.exists():
        req = urllib.request.Request(FONT_CSS, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130"})
        css_file.write_text(urllib.request.urlopen(req, timeout=20).read().decode())
    css = css_file.read_text()
    # subset-commented css (woff2) -> keep the latin blocks; plain css (ttf) -> keep all
    tagged = re.findall(r"/\* ([\w-]+) \*/\s*(@font-face\s*{[^}]*})", css)
    blocks = [b for t, b in tagged if t == "latin"] if tagged else re.findall(r"@font-face\s*{[^}]*}", css)
    out = []
    for block in blocks:
        url = re.search(r"url\((https://[^)]+\.(woff2|ttf))\)", block).group(1)
        f = cache / url.rsplit("/", 1)[1]
        if not f.exists():
            f.write_bytes(urllib.request.urlopen(url, timeout=20).read())
        data = base64.b64encode(f.read_bytes()).decode()
        mime = "font/woff2" if url.endswith(".woff2") else "font/ttf"
        out.append(block.replace(url, f"data:{mime};base64,{data}"))
    if not out:
        raise RuntimeError("no latin @font-face blocks found")
    font_style = "<style>\n" + "\n".join(out) + "\n</style>"
    html = re.sub(r'<link rel="preconnect"[^>]*>\n', "", html)
    html = html.replace(f'<link href="{FONT_CSS}" rel="stylesheet">', font_style)
    font_note = f"embedded {len(out)} font face(s)"
except Exception as e:  # offline: keep the Google Fonts link, system fonts as fallback
    font_note = f"font not embedded ({e}); kept Google Fonts link"

# 3. drop home-screen (PWA) support: it needs the manifest, icons and sw.js beside the page
html, n = re.subn(r"<!-- pwa -->.*?<!-- /pwa -->\n", "", html, flags=re.S)
assert n == 1, "PWA head block not found"
sw = re.search(r"// home screen / offline support.*?\n}\n", html, flags=re.S)
assert sw, "service worker block not found"
html = html.replace(sw.group(0), "")

assert "assets/" not in html and "sw.js" not in html and "icons/" not in html, "an asset path is still referenced"
dist = ROOT / "dist"
dist.mkdir(exist_ok=True)
out_file = dist / "fuse-frenzy.html"
out_file.write_text(html, encoding="utf-8")
print(f"{out_file}  {out_file.stat().st_size / 1024:.0f} KB  ({font_note})")
