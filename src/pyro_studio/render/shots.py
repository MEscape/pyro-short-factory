"""One shot of the Short as a 1080 x 1920 clip: speaker crop, still picture or video, with a camera move.

Every shot renders on its own into a cache folder keyed by its full description plus the source
file's size and modification time, so a changed plan re-renders only the shots that changed.
"""

import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

W, H = 1080, 1920


class ShotError(RuntimeError):
    pass


@dataclass(frozen=True)
class ShotSpec:
    kind: str  # speaker | still | video
    duration_s: float
    src: str
    src_start_s: float = 0.0
    fx: float = 0.5  # focus x, fraction of the source width that stays centred
    fy: float = 0.4  # focus y, fraction of the source height
    focus_y_px: int = 700  # where the focus point lands in the 1920 px tall frame
    z0: float = 1.0  # camera move: scale at the start and at the end of the shot
    z1: float = 1.0
    speed: float = 1.0
    grade: str = "none"  # none | speaker | footage
    fps: str = "30000/1001"
    extra: dict[str, str] = field(default_factory=dict)  # free marker, part of the cache key


GRADES = {
    "none": "",
    # gentle: a little contrast and colour, light denoise, light sharpen (talking head)
    "speaker": ",hqdn3d=1.5:1.5:3:3,eq=contrast=1.07:saturation=1.12:gamma=0.97,unsharp=5:5:0.5:5:5:0.0",
    "footage": ",eq=contrast=1.05:saturation=1.1,unsharp=5:5:0.4:5:5:0.0",
}


def cache_key(spec: ShotSpec) -> str:
    stat = Path(spec.src).stat()
    blob = json.dumps([asdict(spec), stat.st_size, int(stat.st_mtime)], sort_keys=True)
    return hashlib.sha1(blob.encode(), usedforsecurity=False).hexdigest()[:16]


def _filter(spec: ShotSpec) -> str:
    d = max(spec.duration_s, 0.05)
    zoom = f"({spec.z0}+({spec.z1}-{spec.z0})*min(t/{d:.4f},1))"
    cover = (
        f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase:flags=lanczos"
        if spec.kind == "still"
        else f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos"
    )
    cw, ch = (W * 2, H * 2) if spec.kind == "still" else (W, H)
    px = spec.focus_y_px * ch // H
    speed = f",setpts=PTS/{spec.speed:.4f}" if abs(spec.speed - 1) > 1e-3 else ""
    stab = ",deshake=rx=32:ry=32:edge=mirror" if spec.extra.get("stabilise") == "1" else ""  # optional
    return (
        f"[0:v]fps={spec.fps}{speed}{stab},{cover},"
        f"scale=w='trunc(iw*{zoom}/2)*2':h='trunc(ih*{zoom}/2)*2':eval=frame:flags=bilinear,"
        f"crop={cw}:{ch}:x='clip({spec.fx}*iw-{cw // 2},0,iw-{cw})':y='clip({spec.fy}*ih-{px},0,ih-{ch})',"
        f"scale={W}:{H}:flags=lanczos,setsar=1{GRADES[spec.grade]},format=yuv420p[v]"
    )


def render_shot(spec: ShotSpec, cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"{spec.kind}_{cache_key(spec)}.mp4"
    if out.exists():
        return out
    pre = (
        ["-loop", "1", "-framerate", spec.fps]
        if spec.kind == "still"
        else ["-stream_loop", "-1", "-ss", f"{spec.src_start_s:.3f}"]
    )
    cmd = [
        "ffmpeg", "-v", "error", "-y", *pre, "-i", spec.src,
        "-filter_complex", _filter(spec), "-map", "[v]",
        "-t", f"{spec.duration_s:.3f}",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-r", spec.fps, str(out),
    ]  # fmt: skip
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0 or not out.exists():
        out.unlink(missing_ok=True)
        raise ShotError(done.stderr.strip()[-500:])
    return out
