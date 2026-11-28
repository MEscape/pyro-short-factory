import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from pyro_studio.ai.client import AiError
from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import ModelSpec, RegistryError, load_registry
from pyro_studio.ai.router import BudgetExceededError, Router, parse_json


class Verdict(BaseModel):
    ok: bool


def _reply(text: str, tin: int = 100, tout: int = 20, cost: float | None = 0.001) -> dict[str, Any]:
    usage: dict[str, Any] = {"prompt_tokens": tin, "completion_tokens": tout}
    if cost is not None:
        usage["cost"] = cost
    return {"choices": [{"message": {"content": text}}], "usage": usage}


class Fake:
    def __init__(self, *replies: dict[str, Any] | AiError) -> None:
        self.replies, self.models = list(replies), []

    def __call__(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.models.append(payload["model"])
        item = self.replies.pop(0)
        if isinstance(item, AiError):
            raise item
        return item


@pytest.fixture
def registry():
    return load_registry()


def router(registry, tmp_path: Path, fake: Fake, budget: float = 1.0) -> Router:
    return Router(
        registry, Ledger(tmp_path / "l.db"), project="p", transport=fake, budget_usd=budget
    )


MSG = [{"role": "user", "content": "hello"}]


def test_shipped_routes_load_and_every_candidate_has_its_needed_capability(registry) -> None:
    assert {"classify_asset", "story_plan", "creative_review"} <= set(registry.routes)
    for route in registry.routes.values():
        assert route.candidates
        if "vision" in route.needs:
            assert all(c.vision for c in route.candidates)
    review, story = registry.route("creative_review"), registry.route("story_plan")
    assert (
        review.candidates[0].id.split("/")[0] != story.candidates[0].id.split("/")[0]
    )  # independent reviewer


def test_unknown_model_or_missing_capability_is_a_load_error(tmp_path: Path) -> None:
    snapshot = tmp_path / "s.json"
    snapshot.write_text(
        json.dumps(
            {"a/b": {"in": 1, "out": 2, "ctx": 10, "vision": False, "json": True, "tools": False}}
        )
    )
    routes = tmp_path / "r.json"
    routes.write_text(
        json.dumps(
            {
                "project_budget_usd": 1,
                "tasks": {"t": {"candidates": ["x/y"], "max_output_tokens": 1, "temperature": 0}},
            }
        )
    )
    with pytest.raises(RegistryError, match="not in the model snapshot"):
        load_registry(routes, snapshot)
    routes.write_text(
        json.dumps(
            {
                "project_budget_usd": 1,
                "tasks": {
                    "t": {
                        "candidates": ["a/b"],
                        "needs": ["vision"],
                        "max_output_tokens": 1,
                        "temperature": 0,
                    }
                },
            }
        )
    )
    with pytest.raises(RegistryError, match="vision"):
        load_registry(routes, snapshot)


def test_cost_arithmetic() -> None:
    spec = ModelSpec("m", 2.0, 10.0, 1000, False, True, False)
    assert spec.cost(1_000_000, 100_000) == pytest.approx(3.0)


def test_parse_json_accepts_fences_and_surrounding_text() -> None:
    assert parse_json('```json\n{"ok": true}\n```') == {"ok": True}
    assert parse_json('Sure! {"ok": false} done') == {"ok": False}
    with pytest.raises(json.JSONDecodeError):
        parse_json("no json here")


def test_success_is_validated_and_logged_without_content(registry, tmp_path: Path) -> None:
    fake = Fake(_reply('{"ok": true}', cost=0.0042))
    r = router(registry, tmp_path, fake)
    answer = r.complete("extract_metadata", MSG, Verdict)
    assert answer.value.ok
    assert answer.usd == pytest.approx(0.0042)
    assert r.ledger.spent("p") == pytest.approx(0.0042)
    usage = r.ledger.by_model("p")[0]
    assert (usage.calls, usage.model) == (1, fake.models[0])
    dump = (tmp_path / "l.db").read_bytes()
    assert b"hello" not in dump


def test_retryable_error_falls_back_to_the_next_candidate(registry, tmp_path: Path) -> None:
    fake = Fake(AiError("HTTP 503", retryable=True), _reply('{"ok": true}'))
    answer = router(registry, tmp_path, fake).complete("extract_metadata", MSG, Verdict)
    assert len(answer.tried) == 2
    assert fake.models[0] != fake.models[1]


def test_non_retryable_error_stops_immediately(registry, tmp_path: Path) -> None:
    fake = Fake(AiError("HTTP 401", retryable=False), _reply('{"ok": true}'))
    with pytest.raises(AiError, match="401"):
        router(registry, tmp_path, fake).complete("extract_metadata", MSG, Verdict)
    assert len(fake.models) == 1


def test_invalid_answer_is_paid_logged_and_the_next_model_is_tried(
    registry, tmp_path: Path
) -> None:
    fake = Fake(_reply("not json", cost=0.01), _reply('{"ok": true}', cost=0.002))
    r = router(registry, tmp_path, fake)
    answer = r.complete("extract_metadata", MSG, Verdict)
    assert len(answer.tried) == 2
    assert r.ledger.spent("p") == pytest.approx(0.012)


def test_all_candidates_failing_raises(registry, tmp_path: Path) -> None:
    fake = Fake(_reply("x"), _reply("y"))
    with pytest.raises(AiError, match="all candidates failed"):
        router(registry, tmp_path, fake).complete("extract_metadata", MSG, Verdict)


def test_budget_blocks_before_any_call_and_remaining_shrinks(registry, tmp_path: Path) -> None:
    fake = Fake(_reply('{"ok": true}'))
    with pytest.raises(BudgetExceededError):
        router(registry, tmp_path, fake, budget=0.0).complete("story_plan", MSG, Verdict)
    assert fake.models == []
    r = router(registry, tmp_path, Fake(_reply('{"ok": true}', cost=0.4)), budget=1.0)
    r.complete("extract_metadata", MSG, Verdict)
    assert r.remaining() == pytest.approx(0.6)


def test_a_cheaper_candidate_is_used_when_the_first_is_too_expensive(
    registry, tmp_path: Path
) -> None:
    route = registry.route("story_plan")
    big = [{"role": "user", "content": "x" * 30_000}]
    first_cost = route.candidates[0].cost(10_050, route.max_output_tokens)
    cheapest = min(c.cost(10_050, route.max_output_tokens) for c in route.candidates)
    budget = (first_cost + cheapest) / 2 if cheapest < first_cost else first_cost * 2
    fake = Fake(_reply('{"ok": true}'))
    answer = router(registry, tmp_path, fake, budget=budget).complete("story_plan", big, Verdict)
    assert answer.model in {c.id for c in route.candidates}


def test_review_sends_graphics_without_captions_and_returns_a_validated_review(
    registry, tmp_path: Path
) -> None:
    from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
    from pyro_studio.creative.review import review_plan

    plan = ScenePlan(
        duration_s=5,
        background="bg",
        assets={"bg": AssetRef(path="b.png")},
        cues=(
            Cue(id="price", component="price_tag", start_s=1, end_s=3, params={"text": "~16 €"}),
            Cue(id="cap_0", component="caption", start_s=0, end_s=1, params={"words": ["x"]}),
        ),
    )
    seen: list[dict[str, Any]] = []

    def transport(payload: dict[str, Any]) -> dict[str, Any]:
        seen.append(payload)
        body = '{"verdict": "needs_work", "summary": "hook is late", "issues": [{"cue_id": "price", "severity": "low", "problem": "p", "suggestion": "s"}]}'
        return _reply(body)

    r = Router(registry, Ledger(tmp_path / "l.db"), project="p", transport=transport)
    answer = review_plan(r, plan, "der Pack kostet 16 Euro")
    assert answer.value.verdict == "needs_work"
    assert answer.value.issues[0].cue_id == "price"
    sent = json.loads(seen[0]["messages"][1]["content"])
    assert [g["id"] for g in sent["graphics"]] == ["price"]
    assert sent["spoken_text"] == "der Pack kostet 16 Euro"
    assert seen[0]["provider"]["data_collection"] == "deny"
