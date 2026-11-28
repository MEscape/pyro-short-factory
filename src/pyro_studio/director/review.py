"""Independent visual review of a rendered Short: frames and metrics go to a vision model from a
different family than the director, which scores the result against the reference targets and
lists concrete defects per shot. The review only reports; the director revises."""

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel

from pyro_studio.ai.router import Router
from pyro_studio.ai.session import image_part
from pyro_studio.quality.rhythm import RhythmReport

SYSTEM = """You are a strict editor reviewing a finished German fireworks YouTube Short (1080x1920) from
contact sheets (each tile is labelled with its time in seconds) and measured metrics. The reference is the
PyroStop style: a new picture about every 1.2 s, B-roll and product shots between the speaker, bold MESC
graphics (dark blue grid, white italic headlines with glow, yellow price tags, white arrows), readable
captions in the lower third, nothing cropped, nothing irrelevant, no empty dead frames. Judge only what you see.
Answer with JSON only: {"scores": {"hook": 1-10, "rhythm": 1-10, "relevance": 1-10, "identity": 1-10,
"readability": 1-10, "polish": 1-10}, "verdict": "good" | "needs_work", "summary": str,
"issues": [{"time_s": number, "severity": "high" | "medium" | "low", "problem": str, "fix": str}]}.
At most 8 issues, most important first. "good" only when no high issue remains and the average is 8 or more."""


class Issue(BaseModel):
    time_s: float = 0.0
    severity: Literal["high", "medium", "low"] = "medium"
    problem: str
    fix: str = ""


class FrameReview(BaseModel):
    scores: dict[str, float]
    verdict: Literal["good", "needs_work"]
    summary: str = ""
    issues: list[Issue] = []

    @property
    def average(self) -> float:
        return sum(self.scores.values()) / max(len(self.scores), 1)


def contact_sheets(
    video: Path, out_dir: Path, *, per_sheet: int = 12, sheets: int = 2
) -> list[Path]:
    """`sheets` JPEGs of `per_sheet` evenly spaced, time-labelled frames each."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dur = float(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                str(video),
            ],
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    total = per_sheet * sheets
    w, h, cols = 270, 480, 6
    paths = []
    with tempfile.TemporaryDirectory() as tmp:
        for s in range(sheets):
            img = Image.new("RGB", (cols * w, -(-per_sheet // cols) * h), "black")
            for i in range(per_sheet):
                t = dur * (s * per_sheet + i + 0.5) / total
                f = Path(tmp) / f"{s}_{i}.png"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-y",
                        "-ss",
                        f"{t:.2f}",
                        "-i",
                        str(video),
                        "-frames:v",
                        "1",
                        "-vf",
                        f"scale={w}:{h}",
                        str(f),
                    ],
                    check=True,
                )
                tile = Image.open(f)
                ImageDraw.Draw(tile).text((6, 6), f"{t:.1f}s", fill="yellow")
                img.paste(tile, ((i % cols) * w, (i // cols) * h))
            p = out_dir / f"sheet_{s}.jpg"
            img.save(p, quality=78)
            paths.append(p)
    return paths


def review_video(
    router: Router, video: Path, report: RhythmReport, spoken: str, out_dir: Path
) -> tuple[FrameReview, list[Path]]:
    sheets = contact_sheets(video, out_dir)
    brief = {
        "spoken_text": spoken,
        "measured_metrics": report.to_dict(),
        "metric_targets": "shot changes >= 0.7/s, visual events >= 1.2/s, longest still <= 2.5 s, >= 4 transition kinds, speaker <= 40 %",
    }
    content = [
        {"type": "text", "text": json.dumps(brief, ensure_ascii=False)},
        *(image_part(p, width=1620) for p in sheets),
    ]
    answer = router.complete(
        "frame_review",
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        FrameReview,
    )
    return answer.value, sheets
