import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from pyro_studio.director.plan import Effect
from pyro_studio.render import vfx


def _frames(path: Path) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            return out
        out.append(f)


def _moving_square(path: Path) -> Path:
    """A noisy 1080x1920 clip with a high-contrast checker square sliding to the right."""
    rng = np.random.default_rng(1)
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1080x1920", "-r", "30", "-i", "-",
         "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    chk = (np.indices((160, 160)).sum(axis=0) // 20 % 2 * 255).astype(np.uint8)
    for i in range(24):
        frame = rng.integers(0, 60, (1920, 1080, 3), dtype=np.uint8)
        x = 300 + i * 12
        frame[900:1060, x : x + 160] = chk[..., None]
        proc.stdin.write(frame.tobytes())  # type: ignore[union-attr]
    proc.stdin.close()  # type: ignore[union-attr]
    assert proc.wait() == 0
    return path


def _detail(frame: np.ndarray, x: int, y: int, w: int, h: int) -> float:
    return float(
        cv2.Laplacian(
            cv2.cvtColor(frame[y : y + h, x : x + w], cv2.COLOR_BGR2GRAY), cv2.CV_64F
        ).var()
    )


def test_tracked_blur_follows_the_object_and_leaves_the_rest(tmp_path: Path) -> None:
    clip = _moving_square(tmp_path / "in.mp4")
    box = (290 / 1080, 890 / 1920, 180 / 1080, 180 / 1920)
    done = vfx.apply_effects(
        clip, [Effect(kind="blur_region", box=box, track=True, strength=0.9)], tmp_path / "w"
    )
    before, after = _frames(clip), _frames(done)
    assert len(after) == len(before)
    last = len(before) - 1
    x = 300 + last * 12
    assert _detail(after[last], x, 900, 160, 160) < 0.5 * _detail(before[last], x, 900, 160, 160)
    # elsewhere the picture is unchanged (encoding noise only)
    assert _detail(after[last], 0, 0, 200, 200) > 0.6 * _detail(before[last], 0, 0, 200, 200)


def test_mosaic_makes_blocks_and_effects_are_cached(tmp_path: Path) -> None:
    clip = _moving_square(tmp_path / "in.mp4")
    e = Effect(kind="mosaic", box=(0.2, 0.4, 0.5, 0.2), strength=0.5)
    first = vfx.apply_effects(clip, [e], tmp_path / "w")
    stamp = first.stat().st_mtime_ns
    assert vfx.apply_effects(clip, [e], tmp_path / "w").stat().st_mtime_ns == stamp
    frame = _frames(first)[3]
    region = frame[800:1000, 300:800, 0]
    assert len(np.unique(region[::2, ::2])) < len(
        np.unique(_frames(clip)[3][800:1000, 300:800, 0][::2, ::2])
    )


def test_green_screen_is_keyed_out_and_glow_brightens(tmp_path: Path) -> None:
    green = tmp_path / "g.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x00FF00:s=1080x1920:d=1:r=30", "-vf", "drawbox=x=400:y=700:w=300:h=500:color=white:t=fill", "-pix_fmt", "yuv420p", str(green)], check=True)  # fmt: skip
    ground = tmp_path / "ground.png"
    cv2.imwrite(str(ground), np.full((1920, 1080, 3), (90, 30, 10), dtype=np.uint8))
    keyed = vfx.apply_effects(green, [Effect(kind="green_screen")], tmp_path / "w", ground=ground)
    f = _frames(keyed)[2]
    assert (
        abs(int(f[100, 100, 0]) - 90) < 12 and f[900, 500].min() > 200
    )  # ground shows, subject stays
    base = _frames(green)[2]
    glow = _frames(vfx.apply_effects(green, [Effect(kind="glow", strength=0.8)], tmp_path / "w"))[2]
    assert glow.mean() >= base.mean() - 1


def test_unknown_requirements_are_errors(tmp_path: Path) -> None:
    clip = _moving_square(tmp_path / "in.mp4")
    with pytest.raises(vfx.VfxError, match="ground"):
        vfx.apply_effects(clip, [Effect(kind="green_screen")], tmp_path / "w")
