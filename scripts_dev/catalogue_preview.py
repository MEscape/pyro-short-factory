"""Render a snapshot of every catalogue entry: python scripts_dev/catalogue_preview.py out_dir"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

from pyro_studio.graphics import catalogue, hyperframes, overlay
from pyro_studio.render.background import grid_background

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
cues, times = [], []
t = 0.0
for e in catalogue.ENTRIES:
    cues.append(catalogue.to_cue(e, t, e.duration_s))
    times.append(t + min(e.duration_s * 0.75, 2.0))
    t += e.duration_s + 0.2
proj = overlay.build(cues, out / "proj", gsap_js=hyperframes.locate().gsap, total_s=t)
snaps = hyperframes.snapshot(proj, times, out / "snaps")
bg = Image.open(grid_background(out / "bg.png", seed=4)).convert("RGBA")
cols, w, h = 8, 180, 320
rows = -(-len(snaps) // cols)
sheet = Image.new("RGB", (cols * w, rows * h), "black")
for i, p in enumerate(snaps):
    tile = Image.alpha_composite(bg, Image.open(p).convert("RGBA").resize(bg.size)).resize((w, h))
    ImageDraw.Draw(tile).text((4, 4), catalogue.ENTRIES[i].id, fill="yellow")
    sheet.paste(tile.convert("RGB"), ((i % cols) * w, (i // cols) * h))
sheet.save(out / "catalogue.jpg", quality=80)
print(len(snaps), "previews")
