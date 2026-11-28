"""Independent creative review by a language model from a different family than the planner.

The review only reads what the plan says and what was spoken. It reports issues; it never edits
the plan, so a person decides what to change.
"""

import json
from typing import Literal

from pydantic import BaseModel

from pyro_studio.ai.router import Answer, Router
from pyro_studio.creative.plan import ScenePlan

SYSTEM = (
    "You are a strict editor of German YouTube Shorts about fireworks. You get the spoken text and "
    "the list of on-screen graphics with their times. Judge hook, pacing, clarity and whether every "
    "fact on screen was said. Never invent product facts. Answer with JSON only, in this shape: "
    '{"verdict": "good" | "needs_work", "summary": str, "issues": [{"cue_id": str | null, '
    '"severity": "high" | "medium" | "low", "problem": str, "suggestion": str}]}. '
    "Report at most 6 issues, most important first. If there is nothing to fix, return an empty list."
)


class Issue(BaseModel):
    cue_id: str | None = None
    severity: Literal["high", "medium", "low"]
    problem: str
    suggestion: str


class Review(BaseModel):
    verdict: Literal["good", "needs_work"]
    summary: str
    issues: list[Issue] = []


def _brief(plan: ScenePlan, spoken: str) -> str:
    cues = [
        {
            "id": c.id,
            "component": c.component,
            "from": c.start_s,
            "to": c.end_s,
            "text": c.params.get("text") or c.params.get("words") or c.params.get("label"),
        }
        for c in plan.cues
        if c.component != "caption"
    ]
    return json.dumps(
        {"duration_s": plan.duration_s, "spoken_text": spoken, "graphics": cues}, ensure_ascii=False
    )


def review_plan(router: Router, plan: ScenePlan, spoken: str) -> Answer[Review]:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": _brief(plan, spoken)},
    ]
    return router.complete("creative_review", messages, Review)
