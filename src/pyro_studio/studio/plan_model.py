"""Qt-free model behind the timeline, scene editor, graphics and asset browsers, audio, captions and
export panels. Every edit is a validated operation by the actor `user` (a manual override the AI may
not replace) and is saved at once, so undo and redo of the studio work for it.
"""

from dataclasses import dataclass
from pathlib import Path

from pyro_studio.assets.library import LibAsset, Library
from pyro_studio.audio import music_library, sfx_library
from pyro_studio.director.plan import GraphicSpec, Visual
from pyro_studio.graphics import catalogue
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops, versions
from pyro_studio.studio.model import StudioError, StudioModel


@dataclass(frozen=True)
class SceneRow:
    id: str
    start_s: float
    end_s: float
    kind: str
    what: str
    transition: str
    camera: str
    graphics: int
    locked: bool
    reason: str


class PlanEditor:
    def __init__(self, model: StudioModel, library: Library | None = None) -> None:
        self.model, self._library = model, library

    @property
    def library(self) -> Library:
        if self._library is None:
            self._library = Library()
        return self._library

    def _plan(self):  # type: ignore[no-untyped-def]
        plan = self.model._current().director_plan
        if plan is None:
            raise StudioError("this project has no director plan yet: build it first")
        return plan

    def has_plan(self) -> bool:
        return self.model._current().director_plan is not None

    def scene_rows(self) -> list[SceneRow]:
        project = self.model._current()
        locked = ops.manual_overrides(project)
        return [
            SceneRow(s.id, s.start_s, s.end_s, s.visual.kind, s.visual.label or s.visual.query or "", s.transition_in, s.camera, len(s.graphics), f"shot:{s.id}" in locked, s.reason)
            for s in self._plan().shots
        ]  # fmt: skip

    def edit(self, op: ops.AnyOp) -> None:
        try:
            self.model._commit(ops.apply(self.model._current(), op, actor="user"))
        except ops.OperationError as error:
            raise StudioError(str(error)) from error

    # ---- scenes
    def split(self, shot_id: str, at_s: float) -> None:
        self.edit(plan_ops.SplitShot(shot_id=shot_id, at_s=at_s))

    def remove_scene(self, shot_id: str) -> None:
        self.edit(plan_ops.RemoveShot(shot_id=shot_id))

    def move_scene(self, shot_id: str, delta: int) -> None:
        ids = [s.id for s in self._plan().shots]
        target = min(max(ids.index(shot_id) + delta, 0), len(ids) - 1)
        if target != ids.index(shot_id):
            self.edit(plan_ops.ReorderShot(shot_id=shot_id, new_index=target))

    def show(self, shot_id: str, kind: str, query: str = "", label: str = "", asset_id: str | None = None) -> None:
        self.edit(plan_ops.AssignAsset(shot_id=shot_id, visual=Visual(kind=kind, query=query or None, label=label, asset_id=asset_id)))  # type: ignore[arg-type]

    def move_cut(self, shot_id: str, at_s: float) -> None:
        self.edit(plan_ops.MoveCut(shot_id=shot_id, at_s=at_s))

    def add_effect(self, shot_id: str, kind: str, strength: float = 0.6) -> None:
        from pyro_studio.director.plan import Effect

        self.edit(plan_ops.AddVfx(shot_id=shot_id, effect=Effect(kind=kind, strength=strength)))  # type: ignore[arg-type]

    def set_render_settings(self, **patch: object) -> None:
        self.edit(ops.SetRenderSettings(patch=patch))

    def render_settings(self):  # type: ignore[no-untyped-def]
        return self.model._current().render_settings

    def set_transition(self, shot_id: str, transition: str, length_s: float = 0.16) -> None:
        self.edit(plan_ops.ChangeTransition(shot_id=shot_id, transition=transition, length_s=length_s))  # type: ignore[arg-type]

    # ---- graphics
    def shot_graphics(self, shot_id: str) -> list[GraphicSpec]:
        return list(next(s for s in self._plan().shots if s.id == shot_id).graphics)

    def add_from_catalogue(self, shot_id: str, entry_id: str, overrides: dict | None = None) -> None:
        cue = catalogue.to_cue(entry_id, 0.0, overrides=overrides)
        entry = catalogue.BY_ID[entry_id]
        g = GraphicSpec(skin=cue.skin, at_s=0.05, duration_s=cue.duration_s, content=cue.content, scene=cue.scene, stage=cue.stage)
        _ = entry
        self.edit(plan_ops.AddGraphic(shot_id=shot_id, graphic=g))

    def modify_graphic(self, shot_id: str, index: int, patch: dict) -> None:
        self.edit(plan_ops.ModifyGraphic(shot_id=shot_id, index=index, patch=patch))

    def remove_graphic(self, shot_id: str, index: int) -> None:
        self.edit(plan_ops.RemoveGraphic(shot_id=shot_id, index=index))

    @staticmethod
    def catalogue_rows(category: str | None = None) -> list[catalogue.Entry]:
        return [e for e in catalogue.ENTRIES if category in (None, "", e.category)]

    # ---- assets
    def search_assets(self, query: str, kinds: tuple[str, ...] = ()) -> list[LibAsset]:
        return self.library.search(query, kinds) if query.strip() else self.library.all()

    def correct_asset(self, asset_id: str, tags: list[str], title: str | None = None) -> LibAsset:
        return self.library.set_manual(asset_id, tags=tags, title=title)

    # ---- audio and captions
    @staticmethod
    def tracks() -> list[music_library.Track]:
        return music_library.load()

    @staticmethod
    def sfx_names() -> list[tuple[str, str]]:
        return [(s.name, s.category) for s in sfx_library.CATALOG]

    def set_music(self, track_id: str | None, gain_db: float | None = None, mood: str | None = None) -> None:
        self.edit(ops.SetMusic(track_id=track_id, gain_db=gain_db, mood=mood, user_chosen=True))

    def captions(self):  # type: ignore[no-untyped-def]
        return self.model._current().captions_config

    def set_captions(self, **patch: object) -> None:
        self.edit(ops.SetCaptions(patch=patch))

    # ---- versions and export
    def snapshot(self, label: str) -> versions.Version:
        assert self.model.store is not None  # noqa: S101
        return versions.snapshot(self.model.store, self.model._current(), label)

    def version_rows(self) -> list[versions.Version]:
        assert self.model.store is not None  # noqa: S101
        return versions.list_versions(self.model.store)

    def revert(self, number: int) -> None:
        assert self.model.store is not None  # noqa: S101
        self.model.project = versions.revert(self.model.store, number)

    def export_folder(self) -> Path:
        folder = self.model.folder() / "exports"
        folder.mkdir(exist_ok=True)
        return folder
