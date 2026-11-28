"""Persistent agent sessions, approval before replacing, versioned components with rollback, and
delegation by Pyro AI.

A session keeps every turn on disk (task, feedback, answer, audit log) so work continues after a
restart and the agent gets the earlier turns as context. A component that already exists is never
replaced without a named approval; the old file is kept as a numbered version and can be restored.
`delegate` is Pyro AI choosing between the configured agents (Claude, Codex) and saying why.
"""

import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pyro_studio.agents.port import Agent, AgentInfo, AgentResult, Capability, choose
from pyro_studio.agents.sandbox import Sandbox, SandboxError
from pyro_studio.graphics.templates import TemplateError, load_template


class ApprovalRequiredError(RuntimeError):
    """Replacing an existing component needs an explicit approval by a named person."""


@dataclass
class Turn:
    role: str  # user | agent
    text: str
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    ok: bool = True
    usd: float | None = None


@dataclass
class Session:
    id: str
    agent: str
    task: str
    turns: list[Turn] = field(default_factory=list)
    drafts: list[str] = field(default_factory=list)
    status: str = "open"


class SessionStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def _file(self, session_id: str) -> Path:
        return self.root / f"{session_id}.json"

    def save(self, s: Session) -> None:
        self._file(s.id).write_text(json.dumps(asdict(s), ensure_ascii=False, indent=1), encoding="utf-8")

    def create(self, agent: str, task: str) -> Session:
        s = Session(f"ses_{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%f')}", agent, task, [Turn("user", task)])
        self.save(s)
        return s

    def get(self, session_id: str) -> Session:
        raw = json.loads(self._file(session_id).read_text(encoding="utf-8"))
        return Session(**{**raw, "turns": [Turn(**t) for t in raw["turns"]]})

    def list(self) -> list[Session]:
        return [self.get(p.stem) for p in sorted(self.root.glob("ses_*.json"))]

    def context(self, s: Session, limit: int = 6) -> str:
        """The earlier turns as text the agent receives when the session continues."""
        return "\n".join(f"[{t.role}] {t.text[:600]}" for t in s.turns[-limit:])


async def run_turn(store: SessionStore, session: Session, agent: Agent, message: str) -> AgentResult:
    """One more round: the new feedback plus the earlier turns go to the agent; both are stored."""
    prompt = f"Earlier in this session:\n{store.context(session)}\n\nNew instruction:\n{message}" if len(session.turns) > 1 or message != session.task else message
    session.turns.append(Turn("user", message)) if message != session.task or len(session.turns) > 1 else None
    result = await agent.run(prompt)
    session.turns.append(Turn("agent", result.text, ok=result.ok, usd=result.usd))
    if result.audit_log is not None:
        session.drafts.append(str(result.audit_log))
    store.save(session)
    return result


class ComponentLibrary:
    """Approved components with numbered versions: replace only with approval, roll back any time."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.history = folder / ".versions"

    def _versions(self, name: str) -> list[Path]:
        d = self.history / name
        return sorted(d.glob("v*.json")) if d.exists() else []

    def versions(self, name: str) -> list[int]:
        return [int(p.stem[1:]) for p in self._versions(name)]

    def promote(self, sandbox: Sandbox, filename: str, *, approved_by: str, replace: bool = False) -> Path:
        if not approved_by.strip():
            raise SandboxError("name the person who approves this component")
        source = sandbox.drafts / filename
        if source.resolve().parent != sandbox.drafts.resolve() or not source.exists():
            raise SandboxError(f"{filename} is not a draft")
        try:
            name = load_template(source).spec.name
        except TemplateError as error:
            raise SandboxError(f"draft is invalid: {error}") from error
        target = self.folder / f"{name}.json"
        if target.exists():
            if not replace:
                raise ApprovalRequiredError(f"{name} already exists; replacing it needs an approval (replace=True by {approved_by or 'a person'})")
            self.history.joinpath(name).mkdir(parents=True, exist_ok=True)
            number = (self.versions(name) or [0])[-1] + 1
            shutil.copyfile(target, self.history / name / f"v{number}.json")
        shutil.copyfile(source, target)
        with sandbox.audit_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"at": datetime.now(UTC).isoformat(timespec="seconds"), "promoted": target.name, "approved_by": approved_by, "replaced": target.exists() and replace}) + "\n")
        return target

    def rollback(self, name: str, number: int | None = None) -> int:
        """Restore a numbered version (the newest if none given); the current file becomes a new version."""
        versions = self.versions(name)
        if not versions:
            raise KeyError(f"no earlier version of {name}")
        number = number or versions[-1]
        if number not in versions:
            raise KeyError(f"{name} has no version {number}")
        target = self.folder / f"{name}.json"
        new = versions[-1] + 1
        shutil.copyfile(target, self.history / name / f"v{new}.json")
        shutil.copyfile(self.history / name / f"v{number}.json", target)
        return new


def delegate(task: str, available: dict[str, AgentInfo], preference: str = "auto") -> tuple[str, str]:
    """(agent key, the reason Pyro AI gives) for a task; raises when no agent can take it."""
    key = choose(task, available, preference)
    caps = ", ".join(sorted(c.value for c in available[key].capabilities))
    why = f"{available[key].title} takes this: it can {caps}" + (" (named by you)" if preference != "auto" else " and fits the task")
    if Capability.CODE in available[key].capabilities and preference == "auto":
        why += "; it can also change source code, which Pyro AI only allows in development"
    return key, why
