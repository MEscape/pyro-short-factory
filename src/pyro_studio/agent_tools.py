"""Narrow, validated operations for coding agents (served over MCP by `mcp_server.py`).

An agent can inspect a project, read its plan, search its assets, list the graphics components,
look at rendered frames, run quality control and make reversible story edits. It cannot read or
write arbitrary files, run commands, see credentials, or leave the projects folder: every project
is addressed by a plain name that is checked before use.
"""

import json
import re
from pathlib import Path
from typing import Any

from pyro_studio.creative.plan import ScenePlan
from pyro_studio.graphics import hyperframes
from pyro_studio.graphics.components import CATALOG
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project
from pyro_studio.project.store import ProjectStore
from pyro_studio.quality.checks import check_video

NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
STEM = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_FRAMES = 6
EDIT_OPS = {"remove_segment", "reorder_segment"}  # no wholesale set_story for agents


class ToolError(ValueError):
    """The request was refused; the message is safe to show to the agent."""


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _dir(self, name: str) -> Path:
        if not NAME.match(name):
            raise ToolError("project names use letters, digits, '-' and '_' only")
        folder = (self.root / name).resolve()
        if folder.parent != self.root or not (folder / "project.json").exists():
            raise ToolError(f"no project named {name!r}")
        return folder

    def _load(self, name: str) -> tuple[ProjectStore, Project]:
        store = ProjectStore(self._dir(name))
        return store, store.load()

    def _plan(self, name: str, built: str) -> tuple[Path, dict[str, Any]]:
        if not STEM.match(built):
            raise ToolError(
                "'built' is the video's file name without extension, for example 'short'"
            )
        path = self._dir(name) / f"{built}.plan.json"
        if not path.exists():
            raise ToolError(f"{built}.plan.json does not exist: run build-short or make first")
        return path, json.loads(path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ read-only

    def list_projects(self) -> list[str]:
        return sorted(p.name for p in self.root.iterdir() if (p / "project.json").exists())

    def inspect_project(self, name: str) -> dict[str, Any]:
        _, project = self._load(name)
        words = {w.id: w.text for t in project.transcripts for w in t.words}
        return {
            "title": project.title,
            "sources": [
                {"id": s.id, "seconds": round(s.duration_us / 1e6, 1)} for s in project.sources
            ],
            "words": sum(len(t.words) for t in project.transcripts),
            "story": [
                {
                    "id": s.id,
                    "order": s.order,
                    "from_s": round(s.source_range.start_us / 1e6, 2),
                    "to_s": round(s.source_range.end_us / 1e6, 2),
                    "text": " ".join(words[w] for w in s.word_ids),
                }
                for s in sorted(project.story, key=lambda s: s.order)
            ],
            "assets": [
                {
                    "id": a.id,
                    "kind": a.kind,
                    "origin": a.origin,
                    "credit": a.credit_text,
                    "licence": a.license,
                    "source": a.source_url,
                }
                for a in project.assets
            ],
            "undo_available": len(project.history),
            "redo_available": len(project.redo),
        }

    def read_plan(self, name: str, built: str = "short") -> dict[str, Any]:
        _, saved = self._plan(name, built)
        plan = ScenePlan.model_validate(saved["plan"])
        return {
            "duration_s": plan.duration_s,
            "notes": saved.get("notes", []),
            "cues": [
                {
                    "id": c.id,
                    "component": c.component,
                    "from": c.start_s,
                    "to": c.end_s,
                    "params": c.params,
                    "sound": c.sound,
                    "why": c.reason,
                }
                for c in plan.cues
                if c.component != "caption"
            ],
            "caption_count": sum(1 for c in plan.cues if c.component == "caption"),
        }

    def search_assets(self, name: str, query: str) -> list[dict[str, Any]]:
        _, project = self._load(name)
        needle = query.strip().lower()
        if not needle:
            raise ToolError("query is empty")
        return [
            {"id": a.id, "kind": a.kind, "credit": a.credit_text, "source": a.source_url}
            for a in project.assets
            if needle
            in " ".join(
                str(x) for x in (a.id, a.kind, a.creator, a.credit_text, a.source_url)
            ).lower()
        ]

    @staticmethod
    def list_components() -> list[dict[str, Any]]:
        return [
            {
                "name": c.name,
                "description": c.description,
                "parameters": c.params.model_json_schema(),
            }
            for c in CATALOG.values()
        ]

    def snapshot(self, name: str, times_s: list[float]) -> list[Path]:
        """PNG frames of the last built scene at the given times: the visual feedback loop."""
        if not 1 <= len(times_s) <= MAX_FRAMES:
            raise ToolError(f"ask for 1 to {MAX_FRAMES} times")
        scene = self._dir(name) / "build" / "scene"
        if not (scene / "index.html").exists():
            raise ToolError("no built scene yet: run build-short or make first")
        if any(t < 0 for t in times_s):
            raise ToolError("times must be positive")
        return hyperframes.snapshot(scene, times_s, scene / "snap")

    def run_qc(self, name: str, built: str = "short") -> dict[str, Any]:
        _, project = self._load(name)
        _, saved = self._plan(name, built)
        video = self._dir(name) / f"{built}.mp4"
        if not video.exists():
            raise ToolError(f"{built}.mp4 does not exist")
        words = [(w, s, e) for w, s, e in saved.get("words", [])]
        report = check_video(video, ScenePlan.model_validate(saved["plan"]), project, words)
        return {"ok": report.ok, "findings": [vars(f) for f in report.findings]}

    # ------------------------------------------------------------------ reversible edits

    def story_edit(self, name: str, operation: dict[str, Any], reason: str) -> dict[str, Any]:
        if operation.get("type") not in EDIT_OPS:
            raise ToolError(f"agents may only use {sorted(EDIT_OPS)}")
        if not reason.strip():
            raise ToolError("give a reason: it is stored with the edit")
        store, project = self._load(name)
        try:
            project = ops.apply(
                project, ops.parse_operation(operation), actor="agent", reason=reason.strip()
            )
        except (ops.OperationError, ValueError) as error:
            raise ToolError(str(error)) from error
        store.save(project)
        return self.inspect_project(name)

    def undo(self, name: str) -> dict[str, Any]:
        store, project = self._load(name)
        try:
            project = ops.undo(project)
        except ops.OperationError as error:
            raise ToolError(str(error)) from error
        store.save(project)
        return self.inspect_project(name)
