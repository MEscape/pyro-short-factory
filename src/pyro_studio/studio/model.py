"""Everything the studio does, without Qt: load, show, edit, undo, chat, build.

The window only displays this and calls it, so each behaviour can be tested without a screen and
the same rules apply as on the command line (validated operations, saved after every change).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import load_registry
from pyro_studio.ai.router import Router
from pyro_studio.creative.build import BuildResult
from pyro_studio.creative.chat_edit import Proposal, apply_proposal, propose
from pyro_studio.creative.pipeline import make_short
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project
from pyro_studio.project.store import ProjectStore
from pyro_studio.quality.evaluation import Metrics, evaluate

BUILT = "short"  # the studio always builds to <project>/short.mp4


@dataclass(frozen=True)
class StoryRow:
    id: str
    order: int
    start_s: float
    end_s: float
    text: str


@dataclass(frozen=True)
class CueRow:
    start_s: float
    end_s: float
    component: str
    text: str
    why: str


@dataclass(frozen=True)
class FindingRow:
    severity: str
    code: str
    message: str


class StudioError(RuntimeError):
    pass


class StudioModel:
    def __init__(self, projects_root: Path) -> None:
        self.root = projects_root
        self.store: ProjectStore | None = None
        self.project: Project | None = None

    # ------------------------------------------------------------------ projects

    def project_names(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(p.name for p in self.root.iterdir() if (p / "project.json").exists())

    def open(self, name: str) -> Project:
        store = ProjectStore(self.root / name)
        if not store.file.exists():
            raise StudioError(f"no project named {name}")
        self.store, self.project = store, store.load()
        return self.project

    @property
    def folder(self) -> Path:
        if self.store is None:
            raise StudioError("open a project first")
        return self.store.folder

    def _current(self) -> Project:
        if self.project is None:
            raise StudioError("open a project first")
        return self.project

    # ------------------------------------------------------------------ views

    def story_rows(self) -> list[StoryRow]:
        project = self._current()
        words = {w.id: w.text for t in project.transcripts for w in t.words}
        return [
            StoryRow(
                s.id,
                s.order,
                s.source_range.start_us / 1e6,
                s.source_range.end_us / 1e6,
                " ".join(words[w] for w in s.word_ids),
            )
            for s in sorted(project.story, key=lambda s: s.order)
        ]

    def _saved_plan(self) -> dict | None:
        path = self.folder / f"{BUILT}.plan.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def cue_rows(self) -> list[CueRow]:
        saved = self._saved_plan()
        if saved is None:
            return []
        rows = []
        for cue in saved["plan"]["cues"]:
            if cue["component"] == "caption":
                continue
            params = cue["params"]
            text = params.get("text") or params.get("label") or params.get("kind") or ""
            rows.append(
                CueRow(
                    cue["start_s"], cue["end_s"], cue["component"], str(text), cue.get("reason", "")
                )
            )
        return sorted(rows, key=lambda r: r.start_s)

    def finding_rows(self) -> list[FindingRow]:
        path = self.folder / f"{BUILT}.qc.json"
        if not path.exists():
            return []
        return [
            FindingRow(f["severity"], f["code"], f["message"])
            for f in json.loads(path.read_text("utf-8"))["findings"]
        ]

    def metrics(self) -> Metrics | None:
        if self._saved_plan() is None:
            return None
        return evaluate(self.folder, BUILT, project_id=self._current().id)

    def video(self) -> Path | None:
        path = self.folder / f"{BUILT}.mp4"
        return path if path.exists() else None

    def history_rows(self) -> list[str]:
        return [
            f"{r.actor}: {r.op.get('type')} {r.reason}".strip()
            for r in reversed(self._current().history)
        ]

    def is_stale(self) -> bool:
        """True when the story or settings differ from what the video was built from."""
        saved = self._saved_plan()
        if self.video() is None or saved is None or "revision" not in saved:
            return False  # nothing built, or built before revisions were recorded: unknown
        return bool(saved["revision"] != self._current().revision())

    # ------------------------------------------------------------------ edits

    def _commit(self, project: Project) -> None:
        assert self.store is not None  # noqa: S101 - guarded by _current()
        self.store.save(project)
        self.project = project

    def remove(self, segment_id: str) -> None:
        self._commit(
            ops.apply(self._current(), ops.RemoveSegment(segment_id=segment_id), actor="user")
        )

    def move(self, segment_id: str, delta: int) -> None:
        rows = self.story_rows()
        index = next((i for i, r in enumerate(rows) if r.id == segment_id), None)
        if index is None:
            raise StudioError("unknown segment")
        target = min(max(index + delta, 0), len(rows) - 1)
        if target == index:
            return
        self._commit(
            ops.apply(
                self._current(),
                ops.ReorderSegment(segment_id=segment_id, new_index=target),
                actor="user",
            )
        )

    def set_settings(self, voice_speed: float, captions: bool) -> None:
        self._commit(
            ops.apply(
                self._current(),
                ops.SetSettings(voice_speed=voice_speed, captions=captions),
                actor="user",
            )
        )

    def undo(self) -> None:
        self._commit(ops.undo(self._current()))

    def redo(self) -> None:
        self._commit(ops.redo(self._current()))

    # ------------------------------------------------------------------ chat

    def router(self) -> Router:
        return Router(
            load_registry(), Ledger(self.folder / "ai_ledger.db"), project=self._current().id
        )

    def chat_propose(self, request: str, router: Router | None = None) -> Proposal:
        return propose(router or self.router(), self._current(), request)

    def chat_apply(self, proposal: Proposal) -> list[str]:
        project, applied = apply_proposal(self._current(), proposal)
        self._commit(project)
        return applied

    # ------------------------------------------------------------------ building

    def make(
        self, raw: Path, name: str, payoff_url: str | None, log: Callable[[str], None]
    ) -> BuildResult:
        folder = self.root / name
        result = make_short(raw, folder, folder / f"{BUILT}.mp4", payoff_url=payoff_url, log=log)
        self.open(name)
        return result

    def rebuild(self, log: Callable[[str], None]) -> BuildResult:
        project = self._current()
        if not project.sources:
            raise StudioError("this project has no recording to rebuild from")
        payoff = next((a.source_url for a in project.assets if a.kind == "footage"), None)
        name = self.folder.name
        result = make_short(
            Path(project.sources[0].path),
            self.folder,
            self.folder / f"{BUILT}.mp4",
            payoff_url=payoff,
            log=log,
        )
        self.open(name)
        return result
