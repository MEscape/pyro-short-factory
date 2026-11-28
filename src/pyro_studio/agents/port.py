"""One interface for every agent, without pretending they can all do the same things.

Each agent declares what it can really do. Automatic selection picks by task, never forces an
agent that lacks a capability, and an agent that is not configured is reported as unavailable
rather than silently replaced.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol


class Capability(StrEnum):
    INSPECT = "inspect"  # read projects, plans, frames, QC
    EDIT_STORY = "edit_story"  # reversible story operations
    CREATE_COMPONENT = "create_component"  # draft, validate and preview new graphics
    REVIEW = "review"  # independent critique, never edits
    CODE = "code"  # change source code (development only)


@dataclass(frozen=True)
class AgentInfo:
    key: str
    title: str
    capabilities: frozenset[Capability]
    credentials: tuple[str, ...]  # environment variables, any one of which enables it
    cost_note: str


@dataclass(frozen=True)
class AgentResult:
    text: str
    ok: bool
    usd: float | None = None
    turns: int = 0
    audit_log: Path | None = None


class Agent(Protocol):
    info: AgentInfo

    async def run(self, task: str) -> AgentResult: ...


CREATE = re.compile(
    r"\b(create|build|design|make|new|animate|animation|transition|reveal|component|graphic|diagram|motion)\b",
    re.I,
)
REVIEW = re.compile(r"\b(review|critique|check|audit|compare|second opinion|test|debug)\b", re.I)


def choose(task: str, available: dict[str, AgentInfo], preference: str = "auto") -> str:
    """Key of the agent that should take `task`. `preference` is a key or 'auto'."""
    if preference != "auto":
        if preference not in available:
            raise ValueError(
                f"{preference!r} is not available; configured agents: {sorted(available)}"
            )
        return preference
    wanted = (
        Capability.CREATE_COMPONENT
        if CREATE.search(task)
        else Capability.REVIEW
        if REVIEW.search(task)
        else Capability.EDIT_STORY
    )
    for key, info in available.items():
        if wanted in info.capabilities:
            return key
    for key, info in available.items():
        if Capability.INSPECT in info.capabilities:
            return key
    raise ValueError("no configured agent can take this task")
