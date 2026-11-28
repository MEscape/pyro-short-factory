"""Which agents are usable right now, from what is actually configured."""

from collections.abc import Mapping

from pyro_studio.agents.claude_agent import ClaudeCreativeAgent, available
from pyro_studio.agents.codex_agent import CodexAgent, codex_available
from pyro_studio.agents.port import AgentInfo


def available_agents(
    environ: Mapping[str, str] | None = None, *, codex: bool | None = None
) -> dict[str, AgentInfo]:
    """Agents that can run now, in order of preference for creative engineering."""
    found: dict[str, AgentInfo] = {}
    if available(environ):
        found["claude"] = ClaudeCreativeAgent.info
    if codex_available() if codex is None else codex:
        found["codex"] = CodexAgent.info
    return found
