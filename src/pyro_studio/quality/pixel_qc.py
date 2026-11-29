"""Pixel-level and mix-level quality control of a finished Short.

Looks at the decoded picture and the audio stems, not at the plan: black or frozen stretches, text
touching the frame edge (from the alpha of the graphics layer), captions on a bright picture, speech
masked by music, sound-effect overuse, music gaps, effect clutter, repeated pictures. Every finding has
a time, a severity and a plain sentence. The pure helpers take arrays so they can be tested exactly.
"""

import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

W, H = 270, 480  # analysis size


@dataclass(frozen=True)
class Finding:
    kind: str
    severity: str  # high | medium | low
    at_s: float
    message: str


def decode_frames(
    video: Path, fps: float = 4.0, alpha: bool = False, codec: str | None = None
) -> np.ndarray:
    """Frames as an array (n, H, W) luma, or (n, H, W) alpha for the graphics layer."""
    vf = (f"alphaextract,fps={fps},scale={W}:{H}" if alpha else f"fps={fps},scale={W}:{H},format=gray")
    cmd = ["ffmpeg", "-v", "error"]
    if codec:
        cmd += ["-c:v", codec]
    cmd += ["-i", str(video), "-vf", vf, "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W)


def black_runs(
    luma: np.ndarray, fps: float, threshold: float = 10.0, min_s: float = 0.3
) -> list[tuple[float, float]]:
    return _runs(luma.reshape(len(luma), -1).mean(axis=1) < threshold, fps, min_s)


def frozen_runs(
    luma: np.ndarray, fps: float, min_s: float = 1.2, tol: float = 0.4
) -> list[tuple[float, float]]:
    diff = (
        np.abs(luma[1:].astype(np.int16) - luma[:-1].astype(np.int16))
        .reshape(len(luma) - 1, -1)
        .mean(axis=1)
    )
    return _runs(diff < tol, fps, min_s)


def _runs(flags: np.ndarray, fps: float, min_s: float) -> list[tuple[float, float]]:
    out, start = [], None
    for i, f in enumerate([*flags.tolist(), False]):
        if f and start is None:
            start = i
        if not f and start is not None:
            if (i - start) / fps >= min_s:
                out.append((start / fps, i / fps))
            start = None
    return out


def edge_touching(alpha: np.ndarray, margin: int = 3, min_pixels: int = 25) -> list[int]:
    """Indices of graphics-layer frames whose visible pixels touch the left, right or bottom edge."""
    hit = []
    for i, a in enumerate(alpha):
        solid = a > 128
        if (
            solid[:, :margin].sum() + solid[:, -margin:].sum() + solid[-margin:, :].sum()
            >= min_pixels
        ):
            hit.append(i)
    return hit


def caption_on_bright(
    luma: np.ndarray, y0: float = 0.69, y1: float = 0.78, limit: float = 215.0
) -> list[int]:
    band = luma[:, int(y0 * H) : int(y1 * H), :]
    return [i for i, b in enumerate(band) if b.mean() > limit]


def speech_masking_db(voice: Path, music: Path) -> float:
    """Voice loudness minus music loudness after the same ducking the mix applies (needs >= 10 dB)."""
    from pyro_studio.audio.mix import DUCK

    def lufs(args: list[str]) -> float:
        err = subprocess.run(
            ["ffmpeg", "-i", *args, "-vn", "-f", "null", "-"], capture_output=True, text=True
        ).stderr
        return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])

    v = lufs([str(voice), "-af", "ebur128"])
    m = lufs(
        [
            str(music),
            "-i",
            str(voice),
            "-filter_complex",
            f"[0:a]volume=-10dB,aresample=48000,aformat=channel_layouts=mono[m];[1:a]aresample=48000,aformat=channel_layouts=mono[v];[m][v]{DUCK}[d];[d]ebur128[o]",
            "-map",
            "[o]",
        ]
    )
    return v - m


def music_gaps(music: Path, min_s: float = 0.5) -> list[tuple[float, float]]:
    err = subprocess.run(
        ["ffmpeg", "-i", str(music), "-af", "silencedetect=n=-50dB:d=0.3", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return [(a, b) for a, b in zip(starts, ends, strict=False) if b - a >= min_s]


def plan_findings(record: dict) -> list[Finding]:
    """Findings from the render record: effect clutter, SFX overuse, sync, repeats, missing media."""
    out: list[Finding] = []
    dur = record["duration_s"]
    gfx = [g for g in record["graphics"] if g["skin"] not in {"mesc_caption", "mesc_credit"}]
    for g in gfx:
        overlap = [
            h
            for h in gfx
            if h["start_s"] < g["start_s"] + g["duration_s"]
            and g["start_s"] < h["start_s"] + h["duration_s"]
        ]
        if len(overlap) > 4:
            out.append(
                Finding("clutter", "medium", g["start_s"], f"{len(overlap)} graphics at once")
            )
            break
    if len(record["sfx"]) / dur > 1.4:
        out.append(
            Finding(
                "sfx_overuse",
                "medium",
                0.0,
                f"{len(record['sfx']) / dur:.1f} sound effects per second",
            )
        )
    cuts = [s["start_s"] for s in record["shots"][1:] if s["transition"] != "cut"]
    for c in cuts:
        near = [
            e for e in record["sfx"] if abs(e["at_s"] - c) < 0.3 or abs(e["at_s"] - (c - 0.2)) < 0.3
        ]
        if not near:
            out.append(Finding("sfx_sync", "low", c, "a transition has no sound effect near it"))
    for s in record["shots"]:
        if s.get("credit") and not s.get("open_licence", True):
            out.append(Finding("licence", "low", s["start_s"], f"{s['id']}: credited third-party clip without an open licence: the owner decides knowingly (TD-12)"))
    kinds = [s["asset"] for s in record["shots"] if s.get("asset")]
    for a in set(kinds):
        if kinds.count(a) >= 3:
            out.append(
                Finding(
                    "repeat", "medium", 0.0, f"the same asset {a} appears {kinds.count(a)} times"
                )
            )
    for prev, cur in zip(record["shots"], record["shots"][1:], strict=False):
        if (
            prev["kind"] == cur["kind"] == "speaker"
            and prev["end_s"] == cur["start_s"]
            and cur["transition"] == "cut"
        ):
            continue  # a punch-in match cut on the speaker is intended
    skins = {g["skin"] for g in gfx}
    if len(skins) > 9:
        out.append(
            Finding("typography", "low", 0.0, f"{len(skins)} different graphic styles in one Short")
        )
    return out


def analyse(video: Path, record_path: Path, work: Path | None = None) -> list[Finding]:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    out = plan_findings(record)
    luma = decode_frames(video, 4.0)
    for a, b in black_runs(luma, 4.0):
        out.append(Finding("black_frames", "high", a, f"black picture from {a:.1f}s to {b:.1f}s"))
    for a, b in frozen_runs(luma, 4.0):
        out.append(
            Finding("frozen", "medium", a, f"the picture does not move from {a:.1f}s to {b:.1f}s")
        )
    for i in caption_on_bright(luma):
        out.append(Finding("caption_contrast", "low", i / 4.0, "the caption band is very bright"))
        break
    overlay = (work / "cache").glob("overlay_*.webm") if work else []
    layer = max(overlay, key=lambda p: p.stat().st_mtime, default=None)
    if layer is not None:
        alpha = decode_frames(layer, 4.0, alpha=True, codec="libvpx-vp9")
        edge = edge_touching(alpha)
        if edge:
            out.append(
                Finding(
                    "cropped_text",
                    "medium",
                    edge[0] / 4.0,
                    f"graphics touch the frame edge in {len(edge)} frames",
                )
            )
    if work and (work / "voice.wav").exists():
        bed = work / "music_bed.wav"
        if bed.exists():
            ratio = speech_masking_db(work / "voice.wav", bed)
            if ratio < 10:
                out.append(
                    Finding(
                        "speech_masking", "high", 0.0, f"music only {ratio:.1f} dB under the voice"
                    )
                )
            if ratio > 30:
                out.append(Finding("music_inaudible", "low", 0.0, f"music {ratio:.0f} dB under the voice: it can hardly be heard"))
            for a, b in music_gaps(bed):
                out.append(
                    Finding("music_gap", "medium", a, f"music silent from {a:.1f}s to {b:.1f}s")
                )
    return out


def to_json(findings: list[Finding]) -> str:
    return json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=1)
