"""Render, review, improve: several rounds within a budget, every round's metrics kept.

Round 1 renders the director's plan (language model if a router is given, rules otherwise).
Each later round hands the independent review and the failed metrics back to the director,
renders again, and stops when the review is good and the rhythm targets hold, when the budget
is spent, or after `rounds`. Evidence per round (metrics, review, plan, a small contact sheet) is
written under `evidence_dir`, so progress is visible.
"""

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from pyro_studio.ai.router import BudgetExceededError, Router
from pyro_studio.creative.learning import Profile
from pyro_studio.creative.planner import EMPHASIS_WORDS
from pyro_studio.director import pipeline
from pyro_studio.director.edit_plan import brief_constraints
from pyro_studio.director.execute import Resolver
from pyro_studio.director.llm import direct_with_llm
from pyro_studio.director.plan import DirectorPlan
from pyro_studio.director.repair import (
    apply_constraints,
    enforce_max_shot,
    ensure_events,
    ensure_footage,
    ensure_payoff,
    ensure_variety,
)
from pyro_studio.director.review import FrameReview, review_video
from pyro_studio.quality import rhythm

Log = Callable[[str], None]


@dataclass
class Round:
    index: int
    plan_source: str
    report: rhythm.RhythmReport
    review: FrameReview | None
    video: Path
    cost_usd: float


def _frame_times(prep: pipeline.Prepared, tokens: list, n: int = 6) -> list[tuple[float, float]]:
    from pyro_studio.director.beats import PAD_US, timeline_to_source_s
    from pyro_studio.render.cut import cut_list

    ranges = cut_list(prep.project, pad_us=PAD_US)
    speed = prep.project.voice_speed
    end = tokens[-1].end_s
    out = []
    for i in range(n):
        t = end * (i + 0.5) / n
        out.append((t, timeline_to_source_s(ranges, speed, t)[1]))
    return out


def improve(
    prep: pipeline.Prepared, raw: Path, out: Path, workdir: Path, evidence_dir: Path, *, resolver: Resolver,
    router: Router | None, rounds: int = 3, log: Log = print, budget_stop_usd: float = 99.0,
    min_rounds: int = 3,
    brief: str = "", quality: str = "looks",
) -> list[Round]:  # fmt: skip
    speed = prep.project.voice_speed
    base_plan, tokens = pipeline.plan_for(prep, speed)
    spoken = " ".join(t.text for t in tokens)
    results: list[Round] = []
    feedback, previous = "", None
    for k in range(1, rounds + 1):
        spent0 = router.ledger.spent(router.project) if router else 0.0
        plan: DirectorPlan = base_plan
        if router is not None:
            try:
                plan, model = direct_with_llm(router, tokens, base_plan.duration_s, prep.product_assets, prep.retailer, raw, _frame_times(prep, tokens),
                                              previous=previous, feedback=feedback, footage={a.id: f"{a.label or a.creator or 'clip'}, credit {a.credit_text}" for a in prep.project.assets if a.kind == "footage"},
                                              assets_note=Profile().brief(project=prep.project.id) + (f" Owner brief: {brief}." if brief else "") + " Stock clips are searched by your query on Wikimedia Commons, archive.org and YouTube CC-BY; keep queries literal.")  # fmt: skip
                log(
                    f"round {k}: plan by {model}: {len(plan.shots)} shots; {'; '.join(plan.notes[1:3])}"
                )
            except (BudgetExceededError, ValueError, Exception) as error:  # noqa: BLE001 - fall back to the rules director, noting why
                log(
                    f"round {k}: language-model director failed ({type(error).__name__}: {str(error)[:120]}); using the rules plan"
                )
                plan = base_plan
        constraints = brief_constraints(brief) if brief else {"avoid": [], "require": []}
        footage_assets = {a.id: a.credit_text or "" for a in prep.project.assets if a.kind == "footage"}
        plan = ensure_payoff(plan, footage_assets, spoken)
        plan = apply_constraints(
            ensure_events(ensure_variety(ensure_footage(enforce_max_shot(plan)))), constraints["avoid"]
        )
        video = out.with_name(f"{out.stem}_r{k}{out.suffix}")
        plan, rendered = pipeline.direct(
            prep, video, workdir, resolver=resolver, plan=plan, quality=quality, log=log
        )
        report = rhythm.evaluate(video.with_suffix(".render.json"), video)
        review = None
        sheets: list[Path] = []
        if router is not None:
            try:
                review, sheets = review_video(
                    router, video, report, spoken, evidence_dir / f"round_{k}"
                )
            except Exception as error:  # noqa: BLE001
                log(f"round {k}: review failed ({type(error).__name__}: {str(error)[:120]})")
        cost = (router.ledger.spent(router.project) - spent0) if router else 0.0
        ev = evidence_dir / f"round_{k}"
        ev.mkdir(parents=True, exist_ok=True)
        (ev / "metrics.json").write_text(
            json.dumps(
                {**report.to_dict(), "plan_source": plan.source, "cost_usd": round(cost, 4)},
                indent=1,
            ),
            encoding="utf-8",
        )
        (ev / "plan.json").write_text(plan.model_dump_json(indent=1), encoding="utf-8")
        if review is not None:
            (ev / "review.json").write_text(review.model_dump_json(indent=1), encoding="utf-8")
        _small_sheet(video, ev / "contact_sheet.jpg")
        log(f"round {k}: {report.to_dict()}")
        results.append(Round(k, plan.source, report, review, video, cost))
        shutil.copyfile(video, out)
        done = k >= min_rounds and review is not None and review.verdict == "good" and not report.failures()
        if (
            done
            or (router and router.remaining() < 0.3)
            or (router and router.ledger.spent(router.project) > budget_stop_usd)
        ):
            break
        if review is not None:
            feedback = "\n".join(
                [f"[{i.severity}] t={i.time_s:.1f}s {i.problem} -> {i.fix}" for i in review.issues]
                + [f"metric: {f}" for f in report.failures()]
            )
        else:
            feedback = "\n".join(f"metric: {f}" for f in report.failures())
        previous = plan
    _ = EMPHASIS_WORDS
    return results


def _small_sheet(video: Path, out: Path) -> None:
    import subprocess
    import tempfile

    dur = rhythm_duration(video)
    cols, n, w, h = 8, 24, 135, 240
    img = Image.new("RGB", (cols * w, (n // cols) * h), "black")
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(n):
            f = Path(tmp) / f"{i}.png"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-ss",
                    f"{dur * (i + 0.5) / n:.2f}",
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
            img.paste(Image.open(f), ((i % cols) * w, (i // cols) * h))
    img.save(out, quality=70)


def rhythm_duration(video: Path) -> float:
    import subprocess

    return float(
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
