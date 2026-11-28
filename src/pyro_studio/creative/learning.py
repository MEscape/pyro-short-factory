"""Creative learning: a persistent profile of what the owner approved and rejected.

Entries have a scope (global, project, or a context such as `hook`, `transition`, `b-roll`), the
decision (`prefer` or `avoid`), a subject (for example "transition:whip" or "visual:meme") and where
it came from. Nothing learned is used until the owner approves it: observations stay `pending`; the
directors only read approved entries. The owner can list, edit, approve, reject and delete entries.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

Scope = Literal["global", "project", "context"]
Decision = Literal["prefer", "avoid"]
DEFAULT = Path(__file__).resolve().parents[3] / "library" / "creative_profile.json"


@dataclass
class Entry:
    id: int
    subject: str  # "transition:whip", "visual:meme", "pace:fast", free text
    decision: Decision
    scope: Scope = "global"
    context: str = ""  # hook | transition | b-roll | music | graphics | captions ...
    project: str = ""
    status: Literal["pending", "approved", "rejected"] = "pending"
    evidence: str = ""  # which approval or rejection taught it
    count: int = 1
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


class Profile:
    def __init__(self, path: Path = DEFAULT) -> None:
        self.path = path
        self.entries: list[Entry] = []
        if path.exists():
            self.entries = [Entry(**e) for e in json.loads(path.read_text(encoding="utf-8"))]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(e) for e in self.entries], ensure_ascii=False, indent=1), encoding="utf-8")

    def observe(self, subject: str, decision: Decision, *, scope: Scope = "global", context: str = "", project: str = "", evidence: str = "") -> Entry:
        """A decision of the owner (approved or rejected something). Repeats raise the count; a
        new observation is `pending` until the owner approves it."""
        for e in self.entries:
            if (e.subject, e.decision, e.scope, e.context, e.project) == (subject, decision, scope, context, project) and e.status != "rejected":
                e.count += 1
                self._save()
                return e
        entry = Entry(max((e.id for e in self.entries), default=0) + 1, subject, decision, scope, context, project, "pending", evidence)
        self.entries.append(entry)
        self._save()
        return entry

    def _get(self, entry_id: int) -> Entry:
        found = next((e for e in self.entries if e.id == entry_id), None)
        if found is None:
            raise KeyError(entry_id)
        return found

    def approve(self, entry_id: int) -> None:
        self._get(entry_id).status = "approved"
        self._save()

    def reject(self, entry_id: int) -> None:
        self._get(entry_id).status = "rejected"
        self._save()

    def edit(self, entry_id: int, **changes: str) -> Entry:
        e = self._get(entry_id)
        for k, v in changes.items():
            if k not in {"subject", "decision", "scope", "context", "project"}:
                raise ValueError(f"cannot edit {k}")
            setattr(e, k, v)
        e.status = "approved"  # an edit by the owner is an approval
        self._save()
        return e

    def delete(self, entry_id: int) -> None:
        self.entries.remove(self._get(entry_id))
        self._save()

    def active(self, *, project: str = "", context: str = "") -> list[Entry]:
        """Approved entries that apply: global ones, this project's, and the asked context's."""
        return [
            e for e in self.entries
            if e.status == "approved"
            and (e.scope == "global" or (e.scope == "project" and e.project == project) or (e.scope == "context" and e.context == context))
        ]  # fmt: skip

    def brief(self, *, project: str = "") -> str:
        """Approved preferences as text for a director prompt (empty when nothing is approved)."""
        lines = [f"{'prefer' if e.decision == 'prefer' else 'avoid'} {e.subject}" + (f" ({e.context})" if e.context else "") for e in self.active(project=project)]
        return "Owner's approved preferences: " + "; ".join(lines) if lines else ""

    def learn_from_plan_decision(self, plan_shots: list[dict], approved: bool, *, project: str = "") -> list[Entry]:
        """The owner approved or rejected a whole plan: observe its visual kinds and transitions."""
        decision: Decision = "prefer" if approved else "avoid"
        subjects = {f"transition:{s['transition_in']}" for s in plan_shots if s.get("transition_in", "cut") != "cut"}
        subjects |= {f"visual:{s['visual']['kind']}" for s in plan_shots}
        return [self.observe(sub, decision, scope="project", project=project, evidence="plan decision") for sub in sorted(subjects)]
