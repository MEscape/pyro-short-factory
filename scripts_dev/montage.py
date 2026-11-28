"""Montage PNG/JPG frames over a dark backdrop: python scripts_dev/montage.py out.jpg img1 img2 ..."""

import sys

from PIL import Image

out, files = sys.argv[1], sys.argv[2:]
w, h = 270, 480
sheet = Image.new("RGB", (w * len(files), h), (20, 24, 40))
for i, f in enumerate(files):
    im = Image.open(f).convert("RGBA").resize((w, h))
    bg = Image.new("RGBA", (w, h), (20, 24, 40, 255))
    sheet.paste(Image.alpha_composite(bg, im).convert("RGB"), (i * w, 0))
sheet.save(out, quality=85)
