"""Rhythm metrics of a finished Short, checked against the targets taken from the reference Shorts
(docs/REFERENCE_ANALYSIS.md). Two views: from the render record (plan truth) and from the pixels
(ffmpeg scene detection), so a plan that did not reach the screen is caught.
"""

import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

TARGETS = {
    "shot_changes_per_s": 0.7,
    "visual_events_per_s": 1.2,
    "longest_still_s": 2.5,
    "transition_kinds": 4,
    "speaker_share_max": 0.40,
    "footage_share_min": 0.20,
    "lufs_range": (-15.0, -10.5),
}
FOOTAGE = {"stock_video", "product_video", "payoff", "meme"}
NOT_EVENTS = {"mesc_caption", "mesc_credit"}


@dataclass(frozen=True)
class RhythmReport:
    duration_s: float
    shots: int
    shot_changes_per_s: float
    visual_events_per_s: float
    longest_still_s: float
    transition_kinds: int
    speaker_share: float
    footage_share: float
    pixel_cuts_per_s: float | None = None
    lufs: float | None = None

    def failures(self) -> list[str]:
        t, out = TARGETS, []
        if self.shot_changes_per_s < t["shot_changes_per_s"]:  # type: ignore[operator]
            out.append(f"shot changes {self.shot_changes_per_s:.2f}/s < {t['shot_changes_per_s']}")
        if self.visual_events_per_s < t["visual_events_per_s"]:  # type: ignore[operator]
            out.append(
                f"visual events {self.visual_events_per_s:.2f}/s < {t['visual_events_per_s']}"
            )
        if self.longest_still_s > t["longest_still_s"]:  # type: ignore[operator]
            out.append(f"longest still {self.longest_still_s:.1f}s > {t['longest_still_s']}s")
        if self.transition_kinds < t["transition_kinds"]:  # type: ignore[operator]
            out.append(f"{self.transition_kinds} transition kinds < {t['transition_kinds']}")
        if self.speaker_share > t["speaker_share_max"]:  # type: ignore[operator]
            out.append(f"speaker share {self.speaker_share:.0%} > {t['speaker_share_max']:.0%}")
        if self.footage_share < t["footage_share_min"]:  # type: ignore[operator]
            out.append(f"footage share {self.footage_share:.0%} < {t['footage_share_min']:.0%}")
        lo, hi = t["lufs_range"]  # type: ignore[misc]
        if self.lufs is not None and not lo <= self.lufs <= hi:
            out.append(f"loudness {self.lufs:.1f} LUFS outside {lo} to {hi}")
        return out

    def to_dict(self) -> dict:
        return {
            **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in asdict(self).items()},
            "failures": self.failures(),
        }


def from_record(record: dict) -> RhythmReport:
    """Metrics of the render record written by the director pipeline (`*.render.json`)."""
    dur = record["duration_s"]
    shots = record["shots"]
    changes = [s["start_s"] for s in shots[1:]]
    events = sorted(
        {round(t, 2) for t in changes}
        | {round(g["start_s"], 2) for g in record["graphics"] if g["skin"] not in NOT_EVENTS}
    )
    gaps = [b - a for a, b in zip([0.0, *events], [*events, dur], strict=True)]
    speaker = sum(s["end_s"] - s["start_s"] for s in shots if s["kind"] == "speaker")
    footage = sum(s["end_s"] - s["start_s"] for s in shots if s["kind"] in FOOTAGE)
    kinds = {s["transition"] for s in shots[1:] if s["transition"] != "cut"}
    return RhythmReport(
        dur,
        len(shots),
        len(changes) / dur,
        len(events) / dur,
        max(gaps),
        len(kinds),
        speaker / dur,
        footage / dur,
    )


def pixel_cuts_per_s(video: Path, threshold: float = 0.25) -> float:
    err = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(video),
            "-vf",
            f"select='gt(scene,{threshold})',showinfo",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    times = [float(m) for m in re.findall(r"pts_time:([\d.]+)", err)]
    dedup = [t for i, t in enumerate(times) if i == 0 or t - times[i - 1] > 0.15]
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
    return len(dedup) / dur


def loudness(video: Path) -> float | None:
    err = subprocess.run(
        ["ffmpeg", "-i", str(video), "-af", "ebur128", "-vn", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return float(found[-1]) if found else None


def evaluate(record_path: Path, video: Path | None = None) -> RhythmReport:
    report = from_record(json.loads(record_path.read_text(encoding="utf-8")))
    if video is not None:
        report = RhythmReport(
            **{
                **asdict(report),
                "pixel_cuts_per_s": pixel_cuts_per_s(video),
                "lufs": loudness(video),
            }
        )
    return report
