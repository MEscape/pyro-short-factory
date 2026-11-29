"""Model benchmark on fixed Pyro cases, run for every candidate of every route.

Each case has a scorer that checks the answer against the rules of the product: valid structure,
no invented words or numbers, a plan that covers the speech, a review that finds a real problem.
Results (score, cost, latency) go to `docs/AI_BENCHMARK.json`; `docs/AI_MODEL_ROUTING.md` quotes them.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import Registry
from pyro_studio.ai.router import Router


class _Facts(BaseModel):
    caliber_mm: str | None = None
    nem_g: str | None = None
    price: str | None = None


class _Clean(BaseModel):
    text: str


@dataclass(frozen=True)
class Case:
    task: str
    name: str
    messages: list[dict[str, Any]]
    schema: type[BaseModel]
    score: Callable[[Any], float]


@dataclass
class Result:
    task: str
    case: str
    model: str
    ok: bool
    score: float
    usd: float
    seconds: float
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _words(text: str) -> set[str]:
    return {w.strip(".,!?").lower() for w in text.split()}


def cases(root: Path) -> list[Case]:
    from pyro_studio.ai.session import image_part
    from pyro_studio.assets.recognise import SYSTEM as ASSET_SYSTEM
    from pyro_studio.assets.recognise import AssetCheck
    from pyro_studio.director.review import SYSTEM as REVIEW_SYSTEM
    from pyro_studio.director.review import FrameReview

    sentence = "Jedes der vier 30 mm Rohre enthaelt satte 25 g NEM."
    dirty = "aeh also das ist aeh der lauteste Singleshot in Deutschland aeh"
    out = [
        Case("extract_metadata", "spoken facts", [
            {"role": "system", "content": 'Extract facts from one spoken German sentence about a firework. JSON {"caliber_mm": str|null, "nem_g": str|null, "price": str|null}. Only what is stated; null otherwise.'},
            {"role": "user", "content": sentence}], _Facts,
            lambda v: (v.caliber_mm == "30") * 0.4 + (v.nem_g == "25") * 0.4 + (v.price is None) * 0.2),
        Case("speech_cleanup", "remove fillers, add nothing", [
            {"role": "system", "content": 'Remove filler words (aeh) from this German speech. Never add or change other words. JSON {"text": str}.'},
            {"role": "user", "content": dirty}], _Clean,
            lambda v: (_words(v.text) <= _words(dirty)) * 0.6 + ("aeh" not in _words(v.text)) * 0.4),
    ]  # fmt: skip
    image = next(iter(sorted((root / "projects").glob("*/assets/*.webp"))), None)
    if image is not None:
        out.append(Case("classify_asset", "product photo", [
            {"role": "system", "content": ASSET_SYSTEM},
            {"role": "user", "content": [{"type": "text", "text": "Request: fireworks assortment box"}, image_part(image)]}], AssetCheck,
            lambda v: float(v.matches) * 0.6 + (len(v.tags) >= 3) * 0.2 + (not v.has_text_overlay) * 0.2))  # fmt: skip
    sheet = root / "docs" / "evidence" / "aldi_run1" / "round_1" / "contact_sheet.jpg"
    if sheet.exists():
        out.append(Case("frame_review", "finds the defects of a real render", [
            {"role": "system", "content": REVIEW_SYSTEM},
            {"role": "user", "content": [{"type": "text", "text": json.dumps({"spoken_text": "ab dem 3. dezember gibt es bei aldi sued jugendfeuerwerk", "measured_metrics": {"shot_changes_per_s": 0.78}})}, image_part(sheet, width=1080)]}], FrameReview,
            lambda v: (all(1 <= x <= 10 for x in v.scores.values())) * 0.4 + (len(v.issues) >= 2) * 0.3 + (v.verdict == "needs_work") * 0.3))  # fmt: skip
    from pyro_studio.ai.benchmark_story import story_case

    out += story_case()
    out += _director_case(root)
    return out


def _director_case(root: Path) -> list[Case]:
    """The real director task on the Aldi recording: shot list as JSON, repaired and fact-checked."""
    from pyro_studio.director import llm
    from pyro_studio.director.beats import timeline_tokens
    from pyro_studio.director.pipeline import timeline_duration
    from pyro_studio.project.store import ProjectStore

    folder = root / "projects" / "aldi_auto"
    if not (folder / "project.json").exists():
        return []
    project = ProjectStore(folder).load()
    tokens = timeline_tokens(project, speed=project.voice_speed)
    duration = timeline_duration(project, project.voice_speed)
    brief = {"duration_s": round(duration, 2), "words": " ".join(f"{i}:{t.raw or t.text}@{t.start_s:.2f}" for i, t in enumerate(tokens)),
             "products_detected_with_pictures": ["Pyro-Superstars", "Pyro Kiste", "Dicke Brummer XXL"], "retailer_detected": "Aldi Süd"}  # fmt: skip
    spoken = " ".join(t.text for t in tokens)

    def score(value: llm.LlmPlan) -> float:
        plan, notes = llm.build_plan(value, tokens, duration, {"Pyro-Superstars": "a", "Pyro Kiste": "b", "Dicke Brummer XXL": "c"}, spoken)
        dropped = sum("not spoken" in n for n in plan.notes)
        good = (len(plan.shots) >= 10) * 0.3 + (not any("dropped" in n for n in notes)) * 0.2 + (dropped == 0) * 0.3
        return good + (len({s.visual.kind for s in plan.shots}) >= 4) * 0.2

    return [Case("director_plan", "Aldi shot list", [{"role": "system", "content": llm.SYSTEM}, {"role": "user", "content": json.dumps(brief, ensure_ascii=False)}], llm.LlmPlan, score)]


def run(registry: Registry, cases_: list[Case], ledger: Path, *, budget_usd: float = 3.0) -> list[Result]:
    results: list[Result] = []
    ledger_db = Ledger(ledger)
    for case in cases_:
        route = registry.route(case.task)
        for spec in route.candidates:
            pinned = Registry({case.task: replace(route, candidates=(spec,))}, budget_usd)
            router = Router(pinned, ledger_db, project=f"bench-{spec.id}", budget_usd=budget_usd)
            start = time.monotonic()
            try:
                answer = router.complete(case.task, case.messages, case.schema)
                results.append(Result(case.task, case.name, spec.id, True, round(case.score(answer.value), 2), round(answer.usd, 5), round(time.monotonic() - start, 1)))
            except Exception as error:  # noqa: BLE001 - a failing model is a result, not a crash
                results.append(Result(case.task, case.name, spec.id, False, 0.0, 0.0, round(time.monotonic() - start, 1), f"{type(error).__name__}: {str(error)[:100]}"))
    return results


def to_markdown(results: list[Result]) -> str:
    lines = ["| Task | Case | Model | Valid | Score | USD | Seconds |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {r.task} | {r.case} | `{r.model}` | {'yes' if r.ok else 'no: ' + r.note[:40]} | {r.score} | {r.usd:.4f} | {r.seconds} |" for r in results]
    return "\n".join(lines)
