"""Procedural paper backgrounds: our own artwork, so no third-party licence is involved."""

from pathlib import Path

import numpy as np
from PIL import Image

PALETTES: dict[str, tuple[int, int, int]] = {
    "paper": (236, 232, 222),
    "sand": (222, 196, 154),
    "dark": (28, 28, 34),
}


def _octave(rng: np.random.Generator, width: int, height: int, cells: int) -> np.ndarray:
    small = rng.random((max(2, cells * height // width), cells), dtype=np.float32)
    image = Image.fromarray((small * 255).astype(np.uint8), "L").resize(
        (width, height), Image.Resampling.BICUBIC
    )
    return np.asarray(image, dtype=np.float32) / 255.0


def paper(width: int, height: int, *, kind: str = "paper", seed: int = 7) -> Image.Image:
    """Crumpled-paper look: soft blotches, sharp creases lit from the top left, fine grain."""
    base = np.array(PALETTES[kind], dtype=np.float32)
    rng = np.random.default_rng(seed)
    blotch = sum(_octave(rng, width, height, c) * w for c, w in ((2, 0.6), (5, 0.4)))
    turbulence = sum(
        np.abs(2.0 * _octave(rng, width, height, c) - 1.0) * w
        for c, w in ((6, 0.4), (13, 0.3), (27, 0.2), (55, 0.1))
    )
    gy, gx = np.gradient(turbulence)
    lit = -gx - gy
    lit = np.clip(lit / (np.abs(lit).std() * 3.0 + 1e-9), -1.0, 1.0)
    grain = (rng.random((height, width), dtype=np.float32) - 0.5) * 0.02
    shade = 0.975 + 0.035 * (blotch - 0.5) + 0.05 * lit + grain
    rgb = np.clip(base[None, None, :] * shade[:, :, None], 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, "RGB")


def save_paper(dst: Path, width: int = 1080, height: int = 1920, **kwargs: object) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    paper(width, height, **kwargs).save(dst, "PNG")  # type: ignore[arg-type]
    return dst
