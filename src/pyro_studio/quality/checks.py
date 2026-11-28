"""Quality control for a finished Short. Serious problems are reported, never hidden."""

import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from pyro_studio.assets.fetch import openly_licensed
from pyro_studio.creative.plan import Cue, ScenePlan
from pyro_studio.project.models import Project

Severity = Literal["error", "warning", "info"]
SAFE_TOP, SAFE_BOTTOM, SAFE_SIDE = 130, 1700, 40  # Shorts overlays cover the top and the bottom
TEXT_COMPONENTS = {"spec_line", "price_tag", "pictogram", "cta", "kicker", "caption", "calendar"}


@dataclass(frozen=True)
class Finding:
    severity: Severity
    code: str
    message: str


@dataclass(frozen=True)
class QcReport:
    findings: tuple[Finding, ...]

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def to_json(self) -> str:
        return json.dumps(
            {"ok": self.ok, "findings": [asdict(f) for f in self.findings]},
            indent=1,
            ensure_ascii=False,
        )


def probe(video: Path) -> dict[str, object]:
    done = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,avg_frame_rate,pix_fmt:format=duration,size",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise ValueError(f"ffprobe cannot read {video.name}")
    return json.loads(done.stdout)  # type: ignore[no-any-return]


def loudness(video: Path) -> tuple[float, float]:
    """Integrated loudness (LUFS) and true peak (dBTP) of the audio track."""
    done = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(video),
            "-vn",
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    summary = done.stderr[done.stderr.rfind("Summary:") :]
    integrated = re.search(r"^\s+I:\s+(-?[\d.]+) LUFS", summary, re.MULTILINE)
    peak = re.search(r"^\s+Peak:\s+(-?[\d.]+) dBFS", summary, re.MULTILINE)
    if not integrated or not peak:
        raise ValueError("no loudness measurement: the file may have no audio")
    return float(integrated.group(1)), float(peak.group(1))


def long_silences(video: Path, *, min_s: float = 1.2) -> list[tuple[float, float]]:
    done = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(video),
            "-vn",
            "-af",
            f"silencedetect=noise=-45dB:d={min_s}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", done.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", done.stderr)]
    return list(zip(starts, ends, strict=False))


def black_runs(video: Path, *, min_s: float = 0.8) -> list[tuple[float, float]]:
    done = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(video),
            "-an",
            "-vf",
            f"blackdetect=d={min_s}:pic_th=0.99:pix_th=0.04",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return [
        (float(a), float(b))
        for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", done.stderr)
    ]


def _box(cue: Cue) -> tuple[float, float, float, float] | None:
    p = cue.params
    if cue.component == "spec_line":
        size = float(p.get("size", 120))
        width = len(str(p["text"])) * size * 0.58 + 72
        return (540 - width / 2, float(p["y"]), 540 + width / 2, float(p["y"]) + size * 1.1)
    if cue.component == "caption":
        size, y = float(p.get("size", 76)), float(p.get("y", 1500))
        text = " ".join(p["words"])
        width = min(960.0, len(text) * size * 0.56)
        return (540 - width / 2, y, 540 + width / 2, y + size * 1.2)
    if cue.component in {"price_tag", "badge", "pictogram", "calendar"}:
        size = float(p.get("size", 400))
        cx, cy = float(p.get("cx", 540)), float(p.get("cy", 900))
        extra = 140 if cue.component == "pictogram" and p.get("label") else 0
        return (cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2 + extra)
    if cue.component in {"kicker", "cta"}:
        text = str(p["text"])
        y = float(p.get("y", 250))
        width = len(text) * 40 + 110
        return (540 - width / 2, y, 540 + width / 2, y + 100)
    return None


def layout_findings(plan: ScenePlan) -> list[Finding]:
    out: list[Finding] = []
    boxed = [
        (c, _box(c)) for c in plan.cues if c.component in TEXT_COMPONENTS or c.component == "badge"
    ]
    for cue, box in boxed:
        if box is None:
            continue
        left, top, right, bottom = box
        if left < SAFE_SIDE or right > 1080 - SAFE_SIDE or top < SAFE_TOP or bottom > SAFE_BOTTOM:
            out.append(
                Finding(
                    "warning",
                    "outside_safe_area",
                    f"{cue.id} reaches ({left:.0f},{top:.0f})-({right:.0f},{bottom:.0f}), "
                    "outside the safe area",
                )
            )
    for i, (a, box_a) in enumerate(boxed):
        for b, box_b in boxed[i + 1 :]:
            if (
                box_a is None
                or box_b is None
                or min(a.end_s, b.end_s) - max(a.start_s, b.start_s) < 0.25
            ):
                continue
            overlap_w = min(box_a[2], box_b[2]) - max(box_a[0], box_b[0])
            overlap_h = min(box_a[3], box_b[3]) - max(box_a[1], box_b[1])
            if overlap_w > 24 and overlap_h > 24:
                out.append(
                    Finding(
                        "error", "graphics_overlap", f"{a.id} and {b.id} cover each other on screen"
                    )
                )
    return out


def claim_findings(
    plan: ScenePlan, project: Project, ranges_words: list[tuple[str, float, float]]
) -> list[Finding]:
    """Numbers and category names on screen must be spoken near the moment they appear."""
    out: list[Finding] = []
    for cue in plan.cues:
        if cue.component not in {"spec_line", "price_tag", "badge"}:
            continue
        text = str(cue.params.get("text", ""))
        needed = re.findall(r"\d+(?:[.,]\d+)?", text) + [
            w for w in ("f2", "titansalut") if w in text.lower()
        ]
        window = " ".join(
            w for w, start, _ in ranges_words if cue.start_s - 3.0 <= start <= cue.start_s + 3.0
        )
        window_numbers = {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", window)}
        for item in needed:
            spoken = item.replace(",", ".") in window_numbers or item in window
            if not spoken:
                out.append(
                    Finding(
                        "error",
                        "unsupported_claim",
                        f"{cue.id} shows '{item}' but it is not spoken within 3 s of the cue",
                    )
                )
    return out


def licence_findings(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for asset in project.assets:
        if asset.origin == "third_party" and not openly_licensed(asset.license):
            out.append(
                Finding(
                    "warning",
                    "third_party_licence",
                    f"{asset.credit_text}: licence is "
                    f"'{asset.license or 'standard platform licence'}'; "
                    f"credited, but permission to reuse is not verified ({asset.source_url})",
                )
            )
    return out


def check_video(
    video: Path, plan: ScenePlan, project: Project, spoken: list[tuple[str, float, float]]
) -> QcReport:
    findings: list[Finding] = []
    info = probe(video)
    streams = {str(s["codec_type"]): s for s in info["streams"]}  # type: ignore[attr-defined]
    v, a = streams.get("video"), streams.get("audio")
    if v is None:
        findings.append(Finding("error", "no_video", "no video stream"))
    else:
        if (v["width"], v["height"]) != (1080, 1920):
            findings.append(
                Finding("error", "wrong_size", f"{v['width']}x{v['height']}, expected 1080x1920")
            )
        if v["codec_name"] != "h264" or v.get("pix_fmt") != "yuv420p":
            findings.append(
                Finding(
                    "error",
                    "wrong_codec",
                    f"{v['codec_name']}/{v.get('pix_fmt')}, expected h264/yuv420p",
                )
            )
    if a is None:
        findings.append(Finding("error", "no_audio", "no audio stream"))
    else:
        integrated, peak = loudness(video)
        if abs(integrated - (-14.0)) > 1.5:
            findings.append(
                Finding("warning", "loudness", f"{integrated:.1f} LUFS, target -14 +-1.5")
            )
        if peak > -0.5:
            findings.append(Finding("error", "clipping", f"true peak {peak:.1f} dB is too hot"))
        for start, end in long_silences(video):
            findings.append(
                Finding("warning", "silence", f"silent from {start:.1f}s to {end:.1f}s")
            )
    duration = float(info["format"]["duration"])  # type: ignore[index]
    if abs(duration - plan.duration_s) > 0.25:
        findings.append(
            Finding(
                "error", "duration", f"{duration:.2f}s rendered, plan says {plan.duration_s:.2f}s"
            )
        )
    for start, end in black_runs(video):
        findings.append(
            Finding(
                "warning",
                "black_frames",
                f"black picture from {start:.1f}s to {end:.1f}s (night shot?)",
            )
        )
    findings += layout_findings(plan)
    findings += claim_findings(plan, project, spoken)
    findings += licence_findings(project)
    return QcReport(tuple(findings))
