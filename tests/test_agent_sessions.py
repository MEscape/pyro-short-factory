import asyncio
import json
from pathlib import Path

import pytest

from pyro_studio.agents.port import AgentInfo, AgentResult, Capability
from pyro_studio.agents.sandbox import Sandbox
from pyro_studio.agents.sessions import (
    ApprovalRequiredError,
    ComponentLibrary,
    SessionStore,
    delegate,
    run_turn,
)
from tests.test_templates import GOOD

INFO = {
    "claude": AgentInfo("claude", "Claude", frozenset({Capability.CREATE_COMPONENT, Capability.REVIEW, Capability.INSPECT}), ("K",), "paid"),
    "codex": AgentInfo("codex", "Codex", frozenset({Capability.CODE, Capability.REVIEW}), ("K",), "paid"),
}


class _Echo:
    info = INFO["claude"]

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def run(self, task: str) -> AgentResult:
        self.prompts.append(task)
        return AgentResult(f"done {len(self.prompts)}", True, 0.01, 1)


def test_sessions_persist_and_the_next_turn_sees_the_earlier_ones(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions")
    agent = _Echo()
    s = store.create("claude", "make a price tag animation")
    asyncio.run(run_turn(store, s, agent, "make a price tag animation"))
    asyncio.run(run_turn(store, s, agent, "make it faster"))
    assert "Earlier in this session" in agent.prompts[1] and "make a price tag animation" in agent.prompts[1] and "done 1" in agent.prompts[1]
    reloaded = SessionStore(tmp_path / "sessions").get(s.id)  # survives a restart
    assert [t.role for t in reloaded.turns] == ["user", "agent", "user", "agent"] and reloaded.turns[-1].usd == 0.01


def _draft(sandbox: Sandbox, name: str, text: str) -> str:
    spec = {**GOOD, "name": name, "description": f"A tiny card, version {text}, used by the tests."}
    (sandbox.drafts / f"{name}.json").write_text(json.dumps(spec), encoding="utf-8")
    return f"{name}.json"


def test_replacing_a_component_needs_approval_and_can_be_rolled_back(tmp_path: Path) -> None:
    (tmp_path / "examples").mkdir()
    sandbox = Sandbox.create(tmp_path / "examples", tmp_path)
    lib = ComponentLibrary(tmp_path / "lib")
    first = _draft(sandbox, "tag", "one")
    lib.promote(sandbox, first, approved_by="owner")
    second = _draft(sandbox, "tag", "two")
    with pytest.raises(ApprovalRequiredError):
        lib.promote(sandbox, second, approved_by="owner")  # exists: not replaced silently
    lib.promote(sandbox, second, approved_by="owner", replace=True)
    assert "version two" in (tmp_path / "lib" / "tag.json").read_text(encoding="utf-8") and lib.versions("tag") == [1]
    lib.rollback("tag")
    assert "version one" in (tmp_path / "lib" / "tag.json").read_text(encoding="utf-8")
    assert lib.versions("tag") == [1, 2]  # the replaced file stays as a version too
    with pytest.raises(KeyError):
        lib.rollback("tag", 9)


def test_pyro_ai_delegates_with_a_reason() -> None:
    key, why = delegate("create a new price tag animation", INFO)
    assert key == "claude" and "Claude" in why
    key, why = delegate("review this", INFO, preference="codex")
    assert key == "codex" and "named by you" in why
    with pytest.raises(ValueError, match="not available"):
        delegate("x", INFO, preference="gemini")
