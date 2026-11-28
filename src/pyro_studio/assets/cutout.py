"""Cut a product out of a shop photo that sits on a white background.

Only white connected to the image border becomes transparent, so white parts inside the product
(a skull, a label) stay. This is a deterministic tool for studio-style product photos; photos
with a busy background need a matting model instead.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MARKER = (255, 0, 255)


class CutoutError(RuntimeError):
    pass


def _near_white(pixel: tuple[int, int, int], tolerance: int) -> bool:
    return all(channel >= 255 - tolerance for channel in pixel)


def white_to_alpha(
    src: Path,
    dst: Path,
    *,
    tolerance: int = 30,
    feather: float = 1.0,
    margin: int = 8,
    min_width: int = 0,
) -> Path:
    """Write `dst` (PNG with alpha) cropped to the product plus `margin` pixels.

    `min_width` upscales a smaller photo first (Lanczos), so edges stay smooth at card size.
    """
    image = Image.open(src).convert("RGB")
    if image.width < min_width:  # small listing photos: smooth upscale before cutting
        scale = min_width / image.width
        image = image.resize((min_width, round(image.height * scale)), Image.Resampling.LANCZOS)
    width, height = image.size
    work = image.copy()
    seeds = [(0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)]
    seeded = 0
    for seed in seeds:
        pixel = work.getpixel(seed)
        if isinstance(pixel, tuple) and _near_white(pixel[:3], tolerance):  # type: ignore[arg-type]
            ImageDraw.floodfill(work, seed, MARKER, thresh=tolerance)
            seeded += 1
    if seeded == 0:
        raise CutoutError("no white corner found: this photo does not have a white background")
    background = (np.asarray(work) == MARKER).all(axis=2)
    alpha = Image.fromarray(np.where(background, 0, 255).astype(np.uint8), "L")
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(feather))
    rgba = image.convert("RGBA")
    rgba.putalpha(alpha)
    box = alpha.point(lambda v: 255 if v > 8 else 0).getbbox()
    if box is None:
        raise CutoutError("nothing left after removing the background")
    left, top, right, bottom = box
    rgba = rgba.crop(
        (
            max(0, left - margin),
            max(0, top - margin),
            min(width, right + margin),
            min(height, bottom + margin),
        )
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(dst, "PNG")
    return dst
