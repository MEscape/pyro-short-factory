"""Narrow, validated operations for coding agents (served over MCP by `mcp_server.py`).

An agent can inspect a project, read its plan, search its assets, list the graphics components,
look at rendered frames, run quality control and make reversible story edits. It cannot read or
write arbitrary files, run commands, see credentials, or leave the projects folder: every project
is addressed by a plain name that is checked before use.
"""

import json
import re
import tempfile
from pathlib import Path
from typing import Any

from pyro_studio.assets.textures import save_paper
from pyro_studio.creative.plan import AssetRef, Cue, ScenePlan
from pyro_studio.graphics import hyperframes
from pyro_studio.graphics.components import CATALOG, LIBRARY_RENDERERS
from pyro_studio.graphics.compose import build_project
from pyro_studio.graphics.templates import TemplateError, load_template
from pyro_studio.project import operations as ops
from pyro_studio.project.models import Project
from pyro_studio.project.store import ProjectStore
from pyro_studio.quality.checks import check_video

NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
STEM = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_FRAMES = 6
DRAFT = re.compile(r"^[a-z][a-z0-9_]{2,31}\.json$")
EDIT_OPS = {"remove_segment", "reorder_segment"}  # no wholesale set_story for agents
PLAN_EDIT_OPS = {"split_shot", "remove_shot", "reorder_shot", "assign_asset", "add_graphic", "modify_graphic", "remove_graphic", "add_sfx", "add_vfx", "change_transition"}


class ToolError(ValueError):
    """The request was refused; the message is safe to show to the agent."""


class Workspace:
    def __init__(self, root: Path, drafts: Path | None = None) -> None:
        self.root = root.resolve()
        self.drafts = drafts.resolve() if drafts else None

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

    # ------------------------------------------------------------------ component drafts

    def _draft(self, filename: str) -> Path:
        if self.drafts is None:
            raise ToolError("this server has no drafts folder")
        if not DRAFT.match(filename):
            raise ToolError(
                "a draft file is named like 'ember_chip.json' (lower case, digits, '_')"
            )
        path = (self.drafts / filename).resolve()
        if path.parent != self.drafts or not path.exists():
            raise ToolError(f"{filename} does not exist in the drafts folder")
        return path

    def list_drafts(self) -> list[str]:
        if self.drafts is None:
            return []
        return sorted(p.name for p in self.drafts.glob("*.json") if DRAFT.match(p.name))

    def validate_draft(self, filename: str) -> dict[str, Any]:
        try:
            component = load_template(self._draft(filename))
        except TemplateError as error:
            raise ToolError(str(error)) from error
        return {
            "ok": True,
            "name": component.spec.name,
            "parameters": component.params.model_json_schema(),
        }

    def preview_draft(self, filename: str, params: dict[str, Any], at_s: float = 1.2) -> Path:
        """Render the draft on the paper background and return one PNG frame of it."""
        try:
            component = load_template(self._draft(filename))
        except TemplateError as error:
            raise ToolError(str(error)) from error
        if not 0.0 <= at_s <= 2.6:
            raise ToolError("the preview lasts 3 seconds: choose at_s between 0 and 2.6")
        name = component.spec.name
        cue = Cue(id="preview", component=name, start_s=0.2, end_s=2.8, params=params)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            paper = save_paper(work / "paper.png")
            plan = ScenePlan(
                duration_s=3.0,
                background="paper",
                assets={"paper": AssetRef(path=str(paper))},
                cues=(cue,),
            )
            LIBRARY_RENDERERS[name] = component.render
            try:
                scene = build_project(plan, work / "scene", gsap_js=hyperframes.locate().gsap)
                frames = hyperframes.snapshot(scene, [at_s], work / "snap")
                out = self.drafts / f"{name}.preview.png"  # type: ignore[union-attr]
                out.write_bytes(frames[0].read_bytes())
            except (TemplateError, hyperframes.RendererError, ValueError) as error:
                raise ToolError(f"preview failed: {str(error)[:300]}") from error
            finally:
                LIBRARY_RENDERERS.pop(name, None)
        return out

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

    def read_director_plan(self, name: str) -> dict[str, Any]:
        _, project = self._load(name)
        if project.director_plan is None:
            raise ToolError("this project has no director plan yet")
        plan = project.director_plan
        return {
            "duration_s": plan.duration_s, "music_mood": plan.music_mood, "avoid": plan.avoid, "notes": plan.notes,
            "locked_by_hand": sorted(ops.manual_overrides(project)),
            "shots": [{"id": s.id, "from": s.start_s, "to": s.end_s, "visual": s.visual.model_dump(), "camera": s.camera,
                       "transition": s.transition_in, "graphics": [g.skin for g in s.graphics], "reason": s.reason} for s in plan.shots],
        }  # fmt: skip

    def plan_edit(self, name: str, operation: dict[str, Any], reason: str) -> dict[str, Any]:
        """A scene operation on the director plan by an agent: reversible, refused on what a person set."""
        if operation.get("type") not in PLAN_EDIT_OPS:
            raise ToolError(f"agents may only use {sorted(PLAN_EDIT_OPS)}")
        if not reason.strip():
            raise ToolError("give a reason: it is stored with the edit")
        store, project = self._load(name)
        try:
            project = ops.apply(project, ops.parse_operation(operation), actor="agent", reason=reason.strip())
        except (ops.OperationError, ValueError) as error:
            raise ToolError(str(error)) from error
        store.save(project)
        return self.read_director_plan(name)

    def render_scene_preview(self, name: str, shot_id: str, at_s: float = 0.6) -> Path:
        """Render ONE scene of the plan (picture and graphics, draft quality) and return a frame of it."""
        import subprocess

        from pyro_studio.director import pipeline
        from pyro_studio.director.beats import timeline_tokens
        from pyro_studio.director.scene import render_scene

        store, project = self._load(name)
        if project.director_plan is None:
            raise ToolError("this project has no director plan yet")
        if not any(s.id == shot_id for s in project.director_plan.shots):
            raise ToolError(f"unknown scene {shot_id}")
        prep = pipeline.Prepared(store, project, {}, None)
        tokens = timeline_tokens(project, speed=project.voice_speed)
        folder = self._dir(name)
        ctx = pipeline.make_context(prep, folder / "build2", tokens, quality="draft", log=lambda m: None)
        out = render_scene(project.director_plan, ctx, shot_id, folder / "build2" / f"scene_{shot_id}_preview.mp4")
        frame = out.with_suffix(".png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at_s:.2f}", "-i", str(out), "-frames:v", "1", str(frame)], check=True)
        return frame

    @staticmethod
    def graphics_catalogue() -> list[dict[str, Any]]:
        from pyro_studio.graphics import catalogue

        return [{"id": e.id, "name": e.name, "category": e.category, "skin": e.skin, "params": e.params} for e in catalogue.ENTRIES]

    def undo(self, name: str) -> dict[str, Any]:
        store, project = self._load(name)
        try:
            project = ops.undo(project)
        except ops.OperationError as error:
            raise ToolError(str(error)) from error
        store.save(project)
        return self.inspect_project(name)
