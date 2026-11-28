from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from pyro_studio.assets.cutout import CutoutError, white_to_alpha
from pyro_studio.assets.textures import paper


def _product(path: Path) -> None:
    image = Image.new("RGB", (200, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 40, 140, 160), fill=(20, 20, 20))
    draw.ellipse((90, 80, 110, 100), fill="white")  # white detail inside the product
    image.save(path)


def test_cutout_removes_border_white_and_keeps_inner_white(tmp_path: Path) -> None:
    src, dst = tmp_path / "p.png", tmp_path / "out" / "p.png"
    _product(src)
    white_to_alpha(src, dst, margin=2)
    out = Image.open(dst)
    assert out.mode == "RGBA"
    assert out.width < 100 and out.height < 140  # cropped to the product
    alpha = np.asarray(out)[:, :, 3]
    assert alpha[0, 0] == 0
    centre = alpha[alpha.shape[0] // 2, alpha.shape[1] // 2]
    assert centre == 255  # the inner white ellipse is kept


def test_cutout_rejects_photo_without_white_background(tmp_path: Path) -> None:
    Image.new("RGB", (50, 50), (30, 60, 90)).save(tmp_path / "x.png")
    with pytest.raises(CutoutError, match="white"):
        white_to_alpha(tmp_path / "x.png", tmp_path / "y.png")


def test_paper_is_deterministic_light_and_textured() -> None:
    a, b = paper(180, 320, seed=1), paper(180, 320, seed=1)
    assert np.array_equal(np.asarray(a), np.asarray(b))
    assert not np.array_equal(np.asarray(a), np.asarray(paper(180, 320, seed=2)))
    arr = np.asarray(a, dtype=float)
    assert arr.mean() > 190
    assert arr.std() > 2
    assert a.size == (180, 320)
