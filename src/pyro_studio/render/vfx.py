"""Picture effects (VFX) applied to a rendered 1080 x 1920 shot clip.

Selective blur and mosaic follow an object with an OpenCV tracker when `track` is set (ported idea
from pyro-meme-factory `tracking.py`); background removal uses rembg (u2netp, CPU) and puts the
subject on the MESC grid; green screen is a chroma key over the grid; glow, grain and light leak are
ffmpeg filters. Every effect is a pure function clip -> clip, cached by its description.
"""

import hashlib
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

from pyro_studio.director.plan import Effect

W, H = 1080, 1920


class VfxError(RuntimeError):
    pass


def _ffmpeg(args: list[str]) -> None:
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise VfxError(done.stderr.strip()[-400:])


def _fps(clip: Path) -> str:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=r_frame_rate",
            "-of",
            "csv=p=0",
            str(clip),
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    return out or "30000/1001"


def _px(box: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    x, y, w, h = box
    return int(x * W), int(y * H), max(int(w * W), 8), max(int(h * H), 8)


def track_boxes(clip: Path, box: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    """Box per frame, following the object that starts inside `box` (MIL tracker; box held if lost)."""
    cap = cv2.VideoCapture(str(clip))
    ok, frame = cap.read()
    boxes: list[tuple[int, int, int, int]] = []
    if not ok:
        return boxes
    tracker = cv2.TrackerMIL_create()
    tracker.init(frame, box)
    boxes.append(box)
    last = box
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        found, new = tracker.update(frame)
        if found:
            last = tuple(int(v) for v in new)  # type: ignore[assignment]
        boxes.append(last)
    cap.release()
    return boxes


def _pixelate(roi: np.ndarray, strength: float) -> np.ndarray:
    h, w = roi.shape[:2]
    cell = max(4, int(min(w, h) * (0.04 + 0.2 * strength)))
    small = cv2.resize(roi, (max(w // cell, 1), max(h // cell, 1)), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)


def _blur(roi: np.ndarray, strength: float) -> np.ndarray:
    k = int(max(roi.shape[:2]) * (0.1 + 0.5 * strength)) | 1
    return cv2.GaussianBlur(roi, (k, k), 0)


def region_effect(clip: Path, effect: Effect, out: Path) -> Path:
    """Blur or mosaic a box (static, or tracked through the clip), rest of the picture untouched."""
    base = _px(effect.box)
    boxes = track_boxes(clip, base) if effect.track else []
    cap = cv2.VideoCapture(str(clip))
    fps = _fps(clip)
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", fps, "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    i = 0
    assert proc.stdin is not None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        x, y, w, h = boxes[min(i, len(boxes) - 1)] if boxes else base
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
        if x1 > x0 and y1 > y0:
            roi = frame[y0:y1, x0:x1]
            frame[y0:y1, x0:x1] = (
                _pixelate(roi, effect.strength)
                if effect.kind == "mosaic"
                else _blur(roi, effect.strength)
            )
        proc.stdin.write(frame.tobytes())
        i += 1
    cap.release()
    proc.stdin.close()
    if proc.wait() != 0:
        raise VfxError("encoding the effect failed")
    return out


def remove_background_image(image: Path, out: Path, model: str = "u2netp") -> Path:
    """Subject with transparent background (rembg, CPU; the model downloads once, about 5 MB)."""
    from rembg import new_session, remove

    data = remove(image.read_bytes(), session=new_session(model))
    out.write_bytes(data)
    return out


def bg_remove(clip: Path, effect: Effect, out: Path, ground: Path) -> Path:
    """Every frame: subject kept, background replaced by the grid ground."""
    from rembg import new_session, remove

    session = new_session(effect.params.get("model", "u2netp"))
    bg = cv2.resize(cv2.imread(str(ground)), (W, H))
    cap = cv2.VideoCapture(str(clip))
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", _fps(clip), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    assert proc.stdin is not None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (W // 2, H // 2))
        mask = remove(cv2.cvtColor(small, cv2.COLOR_BGR2RGB), session=session, only_mask=True)
        alpha = cv2.resize(np.asarray(mask), (W, H))[..., None].astype(np.float32) / 255.0
        proc.stdin.write((frame * alpha + bg * (1 - alpha)).astype(np.uint8).tobytes())
    cap.release()
    proc.stdin.close()
    if proc.wait() != 0:
        raise VfxError("encoding the effect failed")
    return out


def ffmpeg_effect(clip: Path, effect: Effect, out: Path, ground: Path | None) -> Path:
    s = effect.strength
    if effect.kind == "glow":
        graph = f"[0:v]split[a][b];[b]gblur=sigma={20 + 60 * s},eq=brightness={0.04 * s}:saturation=1.3[g];[a][g]blend=all_mode=screen:all_opacity={0.25 + 0.5 * s}[v]"
        _ffmpeg(
            [
                "-i",
                str(clip),
                "-filter_complex",
                graph,
                "-map",
                "[v]",
                "-c:v",
                "libx264",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ]
        )
    elif effect.kind == "grain":
        _ffmpeg(
            [
                "-i",
                str(clip),
                "-vf",
                f"noise=alls={int(6 + 24 * s)}:allf=t",
                "-c:v",
                "libx264",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ]
        )
    elif effect.kind == "light_leak":
        graph = ("[0:v]split[a][b];[b]colorchannelmixer=rr=1:gg=0.45:bb=0.1,gblur=sigma=140,"
                 f"geq=r='r(X,Y)*(0.5+0.5*sin(2*PI*T/1.6))':g='g(X,Y)*(0.5+0.5*sin(2*PI*T/1.6))':b='b(X,Y)*(0.5+0.5*sin(2*PI*T/1.6))'[l];"
                 f"[a][l]blend=all_mode=screen:all_opacity={0.2 + 0.4 * s}[v]")  # fmt: skip
        _ffmpeg(
            [
                "-i",
                str(clip),
                "-filter_complex",
                graph,
                "-map",
                "[v]",
                "-c:v",
                "libx264",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ]
        )
    elif effect.kind == "green_screen":
        if ground is None:
            raise VfxError("green screen needs a ground picture")
        sim = effect.params.get("similarity", 0.18)
        graph = f"[1:v]scale={W}:{H}[bg];[0:v]chromakey=0x{effect.params.get('colour', '00FF00')}:{sim}:0.08[k];[bg][k]overlay=shortest=1[v]"
        _ffmpeg(
            [
                "-i",
                str(clip),
                "-loop",
                "1",
                "-i",
                str(ground),
                "-filter_complex",
                graph,
                "-map",
                "[v]",
                "-c:v",
                "libx264",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ]
        )
    else:
        raise VfxError(f"no ffmpeg implementation for {effect.kind}")
    return out


def apply_effects(
    clip: Path, effects: list[Effect], work: Path, *, ground: Path | None = None
) -> Path:
    """Apply the effects of a shot in order; the result is cached beside `work`."""
    current = clip
    for e in effects:
        key = hashlib.sha1(
            json.dumps([str(current), e.model_dump(), clip.stat().st_size], default=str).encode(),
            usedforsecurity=False,
        ).hexdigest()[:12]
        out = work / f"vfx_{e.kind}_{key}.mp4"
        if not out.exists():
            work.mkdir(parents=True, exist_ok=True)
            if e.kind in {"blur_region", "mosaic"}:
                region_effect(current, e, out)
            elif e.kind == "bg_remove":
                if ground is None:
                    raise VfxError("background removal needs a ground picture")
                bg_remove(current, e, out, ground)
            else:
                ffmpeg_effect(current, e, out, ground)
        current = out
    return current
