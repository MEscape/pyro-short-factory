"""The MESC ground: dark blue-black technical grid with diagonal light bars, plus glow cut-outs.

Drawn with Pillow and NumPy, deterministic by seed. The grid and the bars are the channel's look
(reference thumbnails in media-house `scratch/_sheet_mesc.jpg`); product and flyer pictures sit
on it with a soft blue-white glow behind their silhouette.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 1080, 1920


def grid_background(path: Path, *, seed: int = 0, hue: float = 0.0) -> Path:
    """1080 x 1920 PNG. `hue` shifts the bar tint (0 blue, 1 warm) so cards do not all look alike."""
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 1, H)[:, None]
    base = np.zeros((H, W, 3), dtype=np.float32)
    base[..., 0] = 6 + 10 * (1 - y)
    base[..., 1] = 10 + 22 * (1 - y)
    base[..., 2] = 22 + 50 * (1 - y)
    img = Image.fromarray(base.astype(np.uint8))
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(grid)
    step = 90
    ox, oy = int(rng.integers(0, step)), int(rng.integers(0, step))
    for x in range(-step + ox, W, step):
        d.line([(x, 0), (x, H)], fill=(120, 170, 255, 26), width=2)
    for yy in range(-step + oy, H, step):
        d.line([(0, yy), (W, yy)], fill=(120, 170, 255, 26), width=2)
    img = Image.alpha_composite(img.convert("RGBA"), grid)
    tint = (255, 190, 120) if hue > 0.5 else (170, 205, 255)
    bars = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    b = ImageDraw.Draw(bars)
    shift = int(rng.integers(-80, 80))
    b.polygon([(W - 520 + shift, 0), (W - 300 + shift, 0), (W, 360), (W, 560)], fill=(*tint, 70))
    b.polygon([(0, H - 640 - shift), (0, H - 440 - shift), (420, H), (640, H)], fill=(*tint, 60))
    b.polygon([(W - 760 + shift, 0), (W - 700 + shift, 0), (W, 200), (W, 250)], fill=(*tint, 40))
    bars = bars.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img, bars)
    vignette = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vignette).ellipse([-W * 0.25, -H * 0.1, W * 1.25, H * 1.1], fill=255)
    vignette = vignette.filter(ImageFilter.GaussianBlur(220))
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    out = Image.composite(img, dark, vignette.point(lambda v: 90 + v * 165 // 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.convert("RGB").save(path)
    return path


def glow_card(
    background: Path,
    picture: Path,
    path: Path,
    *,
    box: tuple[int, int, int, int] | None = None,
    glow: bool = True,
) -> Path:
    """Place `picture` inside `box` (left, top, right, bottom) on the ground with a glow behind it."""
    left, top, right, bottom = box or (60, 380, W - 60, H - 560)
    ground = Image.open(background).convert("RGBA")
    pic = Image.open(picture).convert("RGBA")
    pic.thumbnail((right - left, bottom - top), Image.Resampling.LANCZOS)
    x, y = left + (right - left - pic.width) // 2, top + (bottom - top - pic.height) // 2
    if glow:
        alpha = pic.getchannel("A")
        halo = Image.new("L", ground.size, 0)
        halo.paste(alpha, (x, y))
        wide = halo.filter(ImageFilter.GaussianBlur(46))
        wide = wide.point(lambda v: min(255, v * 2))
        tint = Image.new("RGBA", ground.size, (130, 180, 255, 0))
        tint.putalpha(wide.point(lambda v: v * 150 // 255))
        ground = Image.alpha_composite(ground, tint)
        shadow = ImageChops.offset(halo.filter(ImageFilter.GaussianBlur(14)), 0, 18)
        black = Image.new("RGBA", ground.size, (0, 0, 0, 0))
        black.putalpha(shadow.point(lambda v: v * 150 // 255))
        ground = Image.alpha_composite(ground, black)
    ground.alpha_composite(pic, (x, y))
    path.parent.mkdir(parents=True, exist_ok=True)
    ground.convert("RGB").save(path)
    return path
