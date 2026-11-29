"""Codex as an alternative agent, through its own CLI (`codex exec`) in a write-restricted sandbox.

Codex uses the person's own Codex login; Pyro Studio never touches its credentials. It runs with
`--sandbox workspace-write` inside the agent workspace and can reach Pyro's tools through the same
MCP server. Verified live on 2026-11-29 (codex-cli 0.164.0, Windows) with `scripts_dev/codex_live.py`:
a read-only question about the sandbox was answered. Creating components with it was not tried.
"""

import asyncio
import json
import shutil
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

from pyro_studio.agents.port import AgentInfo, AgentResult, Capability
from pyro_studio.agents.sandbox import Sandbox

Runner = Callable[[list[str], int], Awaitable[tuple[int, str]]]


def codex_available() -> bool:
    return shutil.which("codex") is not None


async def _run(command: list[str], timeout_s: int) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    try:
        out, _ = await asyncio.wait_for(process.communicate(), timeout_s)
    except TimeoutError:
        process.kill()
        return 124, f"codex exceeded {timeout_s}s"
    return process.returncode or 0, out.decode("utf-8", "replace")


class CodexAgent:
    info = AgentInfo(
        key="codex",
        title="Codex (alternative implementation and review)",
        capabilities=frozenset(
            {Capability.INSPECT, Capability.CREATE_COMPONENT, Capability.REVIEW, Capability.CODE}
        ),
        credentials=(),  # uses the codex CLI's own login
        cost_note="uses your Codex plan; not metered by Pyro Studio; verified live for a simple task only",
    )

    def __init__(
        self,
        sandbox: Sandbox,
        projects: Path,
        library: Path,
        *,
        timeout_s: int = 600,
        runner: Runner = _run,
    ) -> None:
        self.sandbox, self.projects, self.library = sandbox, projects, library
        self.timeout_s, self._runner = timeout_s, runner

    def command(self, task: str) -> list[str]:
        server_args = [
            "-m",
            "pyro_studio.mcp_server",
            str(self.projects),
            str(self.sandbox.drafts),
            str(self.library),
        ]
        return [
            shutil.which("codex") or "codex",  # on Windows a .cmd shim: the full path is needed
            "exec",
            "--sandbox",
            "workspace-write",
            "--skip-git-repo-check",
            "--ephemeral",
            "-C",
            str(self.sandbox.root),
            "-c",
            f"mcp_servers.pyro.command={json.dumps(sys.executable)}",
            "-c",
            f"mcp_servers.pyro.args={json.dumps(server_args)}",
            task,
        ]

    async def run(self, task: str) -> AgentResult:
        code, output = await self._runner(self.command(task), self.timeout_s)
        text = output.strip().splitlines()[-1] if output.strip() else ""
        return AgentResult(
            text or "codex returned nothing", code == 0, None, 0, self.sandbox.audit_log
        )
