import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from pyro_studio.agents.claude_agent import ClaudeCreativeAgent, NotConfiguredError, resolve_auth
from pyro_studio.agents.codex_agent import CodexAgent
from pyro_studio.agents.port import Capability, choose
from pyro_studio.agents.registry import available_agents
from pyro_studio.agents.sandbox import Sandbox


@pytest.fixture
def box(tmp_path: Path):
    library = tmp_path / "lib"
    library.mkdir()
    sandbox = Sandbox.create(library, tmp_path)
    yield sandbox, tmp_path / "projects", library
    sandbox.cleanup()


def test_auth_prefers_an_anthropic_key_then_openrouter_and_never_a_subscription() -> None:
    assert resolve_auth({"ANTHROPIC_API_KEY": "k", "OPENROUTER_API_KEY": "o"}).mode == "anthropic"
    router = resolve_auth({"OPENROUTER_API_KEY": "o"})
    assert router.mode == "openrouter"
    assert router.env["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api"
    assert router.env["ANTHROPIC_AUTH_TOKEN"] == "o"
    assert router.env["ANTHROPIC_API_KEY"] == ""
    with pytest.raises(NotConfiguredError, match="subscription"):
        resolve_auth({})


def test_options_confine_the_agent(box: Any) -> None:
    sandbox, projects, library = box
    agent = ClaudeCreativeAgent(
        sandbox, projects, library, model="m", max_budget_usd=0.25, max_turns=7
    )
    options = agent.options(resolve_auth({"OPENROUTER_API_KEY": "o"}))
    assert options.cwd == str(sandbox.root)
    assert options.tools == ["Read", "Write", "Edit", "Glob", "Grep"]
    assert options.setting_sources == []  # the user's own Claude Code settings are not loaded
    assert options.max_budget_usd == 0.25
    assert options.max_turns == 7
    assert options.can_use_tool is not None
    assert options.permission_mode == "default"
    args = options.mcp_servers["pyro"]["args"]  # type: ignore[index]
    assert args[:2] == ["-m", "pyro_studio.mcp_server"]
    assert str(sandbox.drafts) in args
    assert set(options.mcp_servers) == {"pyro"}


def test_run_collects_the_summary_cost_and_turns(box: Any) -> None:
    from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

    sandbox, projects, library = box

    class FakeClient:
        def __init__(self, options: Any) -> None:
            self.options = options

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def query(self, task: str) -> None:
            self.task = task

        async def receive_response(self):
            yield AssistantMessage(content=[TextBlock(text="working")], model="m")
            yield ResultMessage(
                subtype="success",
                duration_ms=1,
                duration_api_ms=1,
                is_error=False,
                num_turns=4,
                session_id="s",
                total_cost_usd=0.0123,
                result="Draft ember_chip created and previewed.",
            )

    agent = ClaudeCreativeAgent(
        sandbox,
        projects,
        library,
        auth=resolve_auth({"OPENROUTER_API_KEY": "o"}),
        client_factory=FakeClient,
    )
    result = asyncio.run(agent.run("create a reveal"))
    assert result.ok
    assert result.usd == pytest.approx(0.0123)
    assert result.turns == 4
    assert "ember_chip" in result.text
    assert result.audit_log == sandbox.audit_log


def test_codex_command_is_write_restricted_and_points_at_the_workspace(box: Any) -> None:
    sandbox, projects, library = box
    command = CodexAgent(sandbox, projects, library).command("improve the price tag")
    assert Path(command[0]).stem.lower() == "codex" and command[1] == "exec"  # full path on Windows
    assert command[command.index("--sandbox") + 1] == "workspace-write"
    assert command[command.index("-C") + 1] == str(sandbox.root)
    assert "--dangerously-bypass-approvals-and-sandbox" not in command
    assert command[-1] == "improve the price tag"
    assert json.loads(
        command[command.index("-c") + 1].split("=", 1)[1]
    )  # python path is valid JSON
    assert "pyro_studio.mcp_server" in " ".join(command)


def test_codex_run_reports_failure_and_timeout_text(box: Any) -> None:
    sandbox, projects, library = box

    async def failing(command: list[str], timeout: int) -> tuple[int, str]:
        return 2, "boom\nlast line"

    result = asyncio.run(CodexAgent(sandbox, projects, library, runner=failing).run("x"))
    assert not result.ok
    assert result.text == "last line"


def test_only_configured_agents_are_listed() -> None:
    assert available_agents({}, codex=False) == {}
    only_claude = available_agents({"OPENROUTER_API_KEY": "o"}, codex=False)
    assert list(only_claude) == ["claude"]
    both = available_agents({"ANTHROPIC_API_KEY": "k"}, codex=True)
    assert list(both) == ["claude", "codex"]


def test_automatic_choice_follows_capability_and_never_forces_a_missing_agent() -> None:
    both = available_agents({"ANTHROPIC_API_KEY": "k"}, codex=True)
    assert choose("create a completely new premium product reveal", both) == "claude"
    assert choose("review this plan and give a second opinion", both) == "claude"
    assert choose("make the intro faster", both) in both
    assert choose("anything", both, preference="codex") == "codex"
    with pytest.raises(ValueError, match="not available"):
        choose("anything", {"claude": both["claude"]}, preference="codex")
    with pytest.raises(ValueError, match="no configured agent"):
        choose("create something", {})
    assert Capability.CREATE_COMPONENT in both["claude"].capabilities
