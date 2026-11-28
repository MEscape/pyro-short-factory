"""The box an in-app agent works in.

The agent gets a temporary workspace with a `drafts/` folder it may read and write. Everything
else is refused: other paths, shell, web, sub-agents. Only the Pyro MCP tools may be called. Each
decision is appended to an audit log (tool and path, never file contents). A draft only reaches the
approved library when a person promotes it, and only if it validates.
"""

import json
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pyro_studio.graphics.templates import TemplateError, load_template

FILE_TOOLS = {"Read", "Write", "Edit", "Glob", "Grep"}
MCP_PREFIX = "mcp__pyro__"
BLOCKED_NAMES = {".env", "id_rsa", "id_ed25519"}
BLOCKED_SUFFIXES = {".pem", ".key", ".pfx", ".db"}
MAX_WRITE_BYTES = 12_000


class SandboxError(RuntimeError):
    pass


@dataclass
class Sandbox:
    root: Path
    audit_log: Path
    decisions: list[tuple[str, bool]] = field(default_factory=list)

    @property
    def drafts(self) -> Path:
        return self.root / "drafts"

    @classmethod
    def create(cls, library: Path, base: Path | None = None) -> "Sandbox":
        root = Path(tempfile.mkdtemp(prefix="pyro_agent_", dir=base)).resolve()
        (root / "drafts").mkdir()
        (root / "examples").mkdir()
        for example in library.glob("*.json"):
            shutil.copyfile(example, root / "examples" / example.name)
        (root / "README.md").write_text(
            "Write new component templates as JSON files in drafts/. Examples are in examples/.\n"
            "Use validate_draft and preview_draft to check them, and look at the preview.\n"
            "You cannot run commands or open anything outside this folder.\n",
            encoding="utf-8",
        )
        return cls(root, root / "audit.jsonl")

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    # ------------------------------------------------------------------ decisions

    def _inside(self, raw: str) -> Path | None:
        try:
            path = (
                (self.root / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
            )
        except (OSError, ValueError):
            return None
        if path != self.root and self.root not in path.parents:
            return None
        if path.name in BLOCKED_NAMES or path.suffix.lower() in BLOCKED_SUFFIXES:
            return None
        return path

    def decide(self, tool: str, tool_input: dict[str, Any]) -> tuple[bool, str]:
        """(allowed, reason) for one tool call."""
        if tool.startswith(MCP_PREFIX):
            return True, "pyro tool"
        if tool not in FILE_TOOLS:
            return False, f"{tool} is not available in this sandbox"
        target = tool_input.get("file_path") or tool_input.get("path") or "."
        path = self._inside(str(target))
        if path is None:
            return False, "path is outside the workspace or names a protected file"
        if tool in {"Write", "Edit"}:
            if self.drafts not in path.parents:
                return False, "writing is only allowed in drafts/"
            content = str(tool_input.get("content") or tool_input.get("new_string") or "")
            if len(content.encode()) > MAX_WRITE_BYTES:
                return False, f"a draft may not be larger than {MAX_WRITE_BYTES} bytes"
            if path.suffix != ".json":
                return False, "drafts are .json files"
        pattern = tool_input.get("pattern")
        if (
            tool in {"Glob", "Grep"}
            and isinstance(pattern, str)
            and (".." in pattern or pattern.startswith(("/", "\\")))
        ):
            return False, "patterns may not leave the workspace"
        return True, "inside workspace"

    def audit(self, tool: str, tool_input: dict[str, Any], allowed: bool, reason: str) -> None:
        self.decisions.append((tool, allowed))
        entry = {
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "tool": tool,
            "allowed": allowed,
            "reason": reason,
            "target": str(
                tool_input.get("file_path")
                or tool_input.get("path")
                or tool_input.get("name")
                or ""
            )[:200],
        }
        with self.audit_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def permission_callback(self) -> Callable[[str, dict[str, Any], Any], Awaitable[Any]]:
        """For the Agent SDK's `can_use_tool`: allow or deny with a message the agent can read."""
        from claude_agent_sdk.types import PermissionResultAllow, PermissionResultDeny

        async def callback(tool: str, tool_input: dict[str, Any], _context: Any) -> Any:
            allowed, reason = self.decide(tool, tool_input)
            self.audit(tool, tool_input, allowed, reason)
            if allowed:
                return PermissionResultAllow(updated_input=tool_input)
            return PermissionResultDeny(message=f"Denied: {reason}.", interrupt=False)

        return callback


def promote_draft(sandbox: Sandbox, filename: str, library: Path, *, approved_by: str) -> Path:
    """Copy a validated draft into the approved library. Only a person calls this."""
    if not approved_by.strip():
        raise SandboxError("name the person who approves this component")
    source = sandbox.drafts / filename
    if source.resolve().parent != sandbox.drafts.resolve() or not source.exists():
        raise SandboxError(f"{filename} is not a draft")
    try:
        component = load_template(source)
    except TemplateError as error:
        raise SandboxError(f"draft is invalid: {error}") from error
    target = library / f"{component.spec.name}.json"
    if target.exists():
        raise SandboxError(f"{target.name} already exists in the library; use a new name")
    library.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    with sandbox.audit_log.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "promoted": target.name,
                    "approved_by": approved_by,
                }
            )
            + "\n"
        )
    return target
