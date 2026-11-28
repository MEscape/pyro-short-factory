"""In-app Claude agent through the official Claude Agent SDK.

Authentication is an Anthropic API key, or OpenRouter's Anthropic-compatible endpoint with an
OpenRouter key. A Claude subscription login is deliberately not used for a third-party app. The
agent runs in a `Sandbox`, may only call the Pyro MCP tools and read or write drafts, has a hard
budget and turn limit, and never loads the user's own Claude Code settings.
"""

import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
)

from pyro_studio.agents.port import AgentInfo, AgentResult, Capability
from pyro_studio.agents.sandbox import Sandbox

OPENROUTER_BASE = "https://openrouter.ai/api"
SYSTEM_PROMPT = (
    "You create motion-graphics components for Pyro Studio, a tool that makes German YouTube Shorts "
    "about fireworks. Work only in the drafts folder. A component is a JSON template: look at "
    "examples/ first, write your draft to drafts/<name>.json, call validate_draft, then call "
    "preview_draft and LOOK at the frame. Iterate until it is clear, well placed, inside the safe "
    "area (x 40-1040, y 130-1700 on a 1080x1920 canvas) and consistent with the MESC identity: dark "
    "blue-black grid ground, white bold italic condensed type with a soft glow, signal yellow price tags, white arrows, red circles. Use inspect_project and snapshot to see how existing Shorts "
    "look. Never claim a component is good without having previewed it. You cannot run commands or "
    "reach other files; a person approves a draft before it joins the library. Finish with a short "
    "summary: draft name, parameters, what you checked."
)


class NotConfiguredError(RuntimeError):
    pass


@dataclass(frozen=True)
class ClaudeAuth:
    mode: str  # "anthropic" or "openrouter"
    env: Mapping[str, str]


def resolve_auth(environ: Mapping[str, str] | None = None) -> ClaudeAuth:
    env = os.environ if environ is None else environ
    if env.get("ANTHROPIC_API_KEY", "").strip():
        return ClaudeAuth("anthropic", {"ANTHROPIC_API_KEY": env["ANTHROPIC_API_KEY"]})
    for name in ("OPENROUTER_API_KEY", "MEDIA_HOUSE_SECRET_OPENROUTER_API_KEY"):
        if env.get(name, "").strip():
            return ClaudeAuth(
                "openrouter",
                {
                    "ANTHROPIC_BASE_URL": OPENROUTER_BASE,
                    "ANTHROPIC_AUTH_TOKEN": env[name],
                    "ANTHROPIC_API_KEY": "",
                },
            )
    raise NotConfiguredError(
        "set ANTHROPIC_API_KEY or OPENROUTER_API_KEY; a Claude subscription login is not used"
    )


def available(environ: Mapping[str, str] | None = None) -> bool:
    try:
        resolve_auth(environ)
    except NotConfiguredError:
        return False
    return True


class ClaudeCreativeAgent:
    info = AgentInfo(
        key="claude",
        title="Claude Code (creative engineering)",
        capabilities=frozenset(
            {
                Capability.INSPECT,
                Capability.EDIT_STORY,
                Capability.CREATE_COMPONENT,
                Capability.REVIEW,
            }
        ),
        credentials=("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"),
        cost_note="billed per token to your Anthropic or OpenRouter account; capped by max_budget_usd",
    )

    def __init__(
        self,
        sandbox: Sandbox,
        projects: Path,
        library: Path,
        *,
        model: str | None = None,
        max_budget_usd: float = 0.5,
        max_turns: int = 25,
        auth: ClaudeAuth | None = None,
        client_factory: Callable[[ClaudeAgentOptions], Any] = ClaudeSDKClient,
    ) -> None:
        self.sandbox, self.projects, self.library = sandbox, projects, library
        self.model, self.max_budget_usd, self.max_turns = model, max_budget_usd, max_turns
        self.auth = auth
        self._factory = client_factory

    def options(self, auth: ClaudeAuth) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            cwd=str(self.sandbox.root),
            tools=["Read", "Write", "Edit", "Glob", "Grep"],
            mcp_servers={
                "pyro": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": [
                        "-m",
                        "pyro_studio.mcp_server",
                        str(self.projects),
                        str(self.sandbox.drafts),
                        str(self.library),
                    ],
                }
            },
            can_use_tool=self.sandbox.permission_callback(),
            permission_mode="default",
            system_prompt=SYSTEM_PROMPT,
            max_turns=self.max_turns,
            max_budget_usd=self.max_budget_usd,
            setting_sources=[],  # never load the user's own CLAUDE.md, hooks or MCP servers
            env=dict(auth.env),
            model=self.model,
        )

    async def run(self, task: str) -> AgentResult:
        auth = self.auth or resolve_auth()
        texts: list[str] = []
        result: ResultMessage | None = None
        async with self._factory(self.options(auth)) as client:
            await client.query(task)
            async for message in client.receive_response():
                if isinstance(message, AssistantMessage):
                    texts += [b.text for b in message.content if isinstance(b, TextBlock)]
                elif isinstance(message, ResultMessage):
                    result = message
        if result is None:
            return AgentResult(
                "the agent ended without a result", False, None, 0, self.sandbox.audit_log
            )
        summary = (result.result or "\n".join(texts[-1:])).strip()
        return AgentResult(
            summary,
            not result.is_error,
            result.total_cost_usd,
            result.num_turns,
            self.sandbox.audit_log,
        )
