"""Measurable quality of a finished Short, so changes can be compared with numbers.

Metrics (all from the saved plan and the project, no model involved):
- fact_recall: share of numbers the speaker said that appear in a graphic
- fact_precision: share of numbers in graphics that were said (1.0 means nothing is invented)
- caption_coverage: share of spoken words that sit inside a caption's time window
- graphics_per_second: how often a new graphic starts (the references manage 0.5 to 1)
- longest_still_s: longest stretch in which no new graphic or caption starts
- usd_per_minute: model cost per finished minute, from the ledger
"""

import itertools
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pyro_studio.ai.ledger import Ledger

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
FACT_COMPONENTS = {"spec_line", "price_tag", "badge", "calendar"}


@dataclass(frozen=True)
class Metrics:
    fact_recall: float | None  # None: the plan was saved without timed words
    fact_precision: float | None
    caption_coverage: float | None
    graphics_per_second: float
    longest_still_s: float
    duration_s: float
    usd_per_minute: float | None
    graphics: int
    captions: int


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in NUMBER.findall(text)}


def measure(saved: dict[str, Any], *, usd: float | None = None) -> Metrics:
    plan = saved["plan"]
    cues = plan["cues"]
    words: list[list[Any]] = saved.get("words", [])
    duration = float(plan["duration_s"])
    graphics = [c for c in cues if c["component"] != "caption"]
    captions = [c for c in cues if c["component"] == "caption"]

    known = "words" in saved
    said = _numbers(" ".join(w for w, _, _ in words))
    shown: set[str] = set()
    for cue in graphics:
        if cue["component"] in FACT_COMPONENTS:
            params = cue["params"]
            shown |= _numbers(str(params.get("text", "")) + " " + str(params.get("day", "")))
    recall = (len(said & shown) / len(said) if said else 1.0) if known else None
    precision = (len(shown & said) / len(shown) if shown else 1.0) if known else None

    covered = sum(
        1
        for _, start, _ in words
        if any(c["start_s"] - 0.1 <= start <= c["end_s"] + 0.1 for c in captions)
    )
    coverage = (covered / len(words) if words else 1.0) if known else None

    starts = sorted(c["start_s"] for c in cues)
    edges = [0.0, *starts, duration]
    longest = max(b - a for a, b in itertools.pairwise(edges))
    per_minute = None if usd is None else usd / (duration / 60)
    return Metrics(
        None if recall is None else round(recall, 3),
        None if precision is None else round(precision, 3),
        None if coverage is None else round(coverage, 3),
        round(len(graphics) / duration, 2),
        round(longest, 2),
        round(duration, 2),
        None if per_minute is None else round(per_minute, 4),
        len(graphics),
        len(captions),
    )


def evaluate(project_dir: Path, built: str, *, project_id: str | None = None) -> Metrics:
    saved = json.loads((project_dir / f"{built}.plan.json").read_text(encoding="utf-8"))
    usd = None
    ledger_file = project_dir / "ai_ledger.db"
    if ledger_file.exists() and project_id:
        usd = Ledger(ledger_file).spent(project_id)
    return measure(saved, usd=usd)


def as_dict(metrics: Metrics) -> dict[str, Any]:
    return asdict(metrics)
