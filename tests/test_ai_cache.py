import threading
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pyro_studio.ai.cache import AnswerCache
from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import ModelSpec, Registry, Route
from pyro_studio.ai.router import Router


class Out(BaseModel):
    x: int


def _router(tmp_path: Path, calls: list[int], temperature: float = 0.0) -> Router:
    spec = ModelSpec("m/a", 1.0, 1.0, 100_000, False, True, False)
    registry = Registry({"t": Route("t", (spec,), ("json",), 100, temperature)}, 1.0)

    def transport(payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(1)
        time.sleep(0.05)
        return {"choices": [{"message": {"content": '{"x": 7}'}}], "usage": {"prompt_tokens": 5, "completion_tokens": 3, "cost": 0.001}}

    return Router(registry, Ledger(tmp_path / "l.db"), project="p", transport=transport, cache=AnswerCache(tmp_path / "c.db"))


def test_identical_requests_are_answered_from_the_cache(tmp_path: Path) -> None:
    calls: list[int] = []
    router = _router(tmp_path, calls)
    msgs = [{"role": "user", "content": "hi"}]
    first = router.complete("t", msgs, Out)
    second = router.complete("t", msgs, Out)
    assert first.value == second.value == Out(x=7) and len(calls) == 1
    assert second.usd == 0.0 and second.tried == ("cache",)
    router.complete("t", [{"role": "user", "content": "different"}], Out)
    assert len(calls) == 2


def test_concurrent_duplicates_make_one_call_and_creative_tasks_are_not_cached(tmp_path: Path) -> None:
    calls: list[int] = []
    router = _router(tmp_path, calls)
    msgs = [{"role": "user", "content": "same"}]
    threads = [threading.Thread(target=router.complete, args=("t", msgs, Out)) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(calls) == 1
    creative = _router(tmp_path / "x", calls, temperature=0.5)
    creative.complete("t", msgs, Out)
    creative.complete("t", msgs, Out)
    assert len(calls) == 3
