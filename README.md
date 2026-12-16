# Fuse Frenzy

An original arena bomb game for the browser: drop bombs, blast crates, grab power-ups and be the last robot standing. First to 3 round wins takes the match.

**Play:** https://dolphin78.github.io/fuse-frenzy/

## Controls
- **Solo:** WASD or arrow keys to move, Space to drop a bomb
- **2 players:** P1 WASD + Space, P2 arrow keys + Enter
- **P** pauses
- 1 or 2 players against CPU robots, with Easy, Normal, Hard and Expert difficulty

## Project layout
- `index.html`: the whole game (canvas + JS, no dependencies)
- `assets/sheet.webp`, `assets/sheet.json`: sprite atlas
- `tools/render_robots.py`, `tools/render_explosion.py`: Blender scripts for the robots, bomb and volumetric explosion (`blender -b -P tools/render_robots.py`)
- `tools/make_sprites.py`: builds the atlas from `raw/` (ChatGPT-generated arena and items) and `renders/` (Blender output): `python tools/make_sprites.py .`
- `tools/build_single.py`: writes a self-contained `dist/fuse-frenzy.html` with everything embedded

Run locally: `python -m http.server` and open http://localhost:8000.
