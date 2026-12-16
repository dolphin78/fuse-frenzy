# Fuse Frenzy

An original arena bomb game for the browser: drop bombs, blast crates, grab power-ups and be the last robot standing. First to 3 round wins takes the match.

**Play:** https://dolphin78.github.io/fuse-frenzy/

## Controls
- **Solo:** WASD or arrow keys to move, Space to drop a bomb
- **2 players:** P1 WASD + Space, P2 arrow keys + Enter
- **P** pauses
- **Phones and tablets:** move with the fixed thumbstick in the bottom-left corner (a touch anywhere on the left half grabs it), tap the right half to drop a bomb. Add it to your home screen to play full-screen and offline (Safari: Share → Add to Home Screen; Chrome: menu → Add to Home screen / Install app).
- 1 or 2 players against CPU robots, with Easy, Normal, Hard and Expert difficulty

## Project layout
- `index.html`: the whole game (canvas + JS, no dependencies)
- `assets/sheet.webp`, `assets/sheet.json`: sprite atlas
- `tools/render_robots.py`, `tools/render_explosion.py`: Blender scripts for the robots, bomb and volumetric explosion (`blender -b -P tools/render_robots.py`)
- `tools/make_sprites.py`: builds the atlas from `raw/` (ChatGPT-generated arena and items) and `renders/` (Blender output): `python tools/make_sprites.py .`
- `manifest.webmanifest`, `sw.js`, `icons/`: home-screen install and offline play (`tools/make_icons.py` builds the icons from a Blender render)
- `tools/build_single.py`: writes a self-contained `dist/fuse-frenzy.html` with everything embedded

Run locally: `python -m http.server` and open http://localhost:8000.
