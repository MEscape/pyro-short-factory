from pathlib import Path

import pytest

from pyro_studio.director.plan import DirectorPlan, GraphicSpec, SfxSpec, Shot, Visual
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops, versions
from pyro_studio.project.models import Project
from pyro_studio.project.store import ProjectStore, migrate
from tests.helpers import make_project


def _plan() -> DirectorPlan:
    return DirectorPlan(
        duration_s=6.0,
        shots=[
            Shot(id="s0", start_s=0, end_s=2, visual=Visual(kind="speaker")),
            Shot(id="s1", start_s=2, end_s=4, visual=Visual(kind="stock_video", query="fireworks"), transition_in="whip", transition_s=0.16),
            Shot(id="s2", start_s=4, end_s=6, visual=Visual(kind="text_card")),
        ],
    )  # fmt: skip


def _project() -> Project:
    return ops.apply(make_project(), plan_ops.SetPlan(plan=_plan()), actor="system")


def test_every_plan_operation_is_reversible() -> None:
    p0 = _project()
    graphic = GraphicSpec(skin="mesc_headline", duration_s=1.0, content={"headline": "LAUT"})
    cases = [
        plan_ops.SplitShot(shot_id="s1", at_s=3.0),
        plan_ops.RemoveShot(shot_id="s1"),
        plan_ops.ReorderShot(shot_id="s2", new_index=0),
        plan_ops.AssignAsset(shot_id="s1", visual=Visual(kind="product_image", label="X")),
        plan_ops.AddGraphic(shot_id="s0", graphic=graphic),
        plan_ops.AddSfx(shot_id="s0", sfx=SfxSpec(name="impact")),
        plan_ops.ChangeTransition(shot_id="s2", transition="zoom"),
    ]
    for op in cases:
        after = ops.apply(p0, op)
        assert after.director_plan != p0.director_plan, op
        assert ops.undo(after).director_plan == p0.director_plan, op
        assert ops.redo(ops.undo(after)).director_plan == after.director_plan, op


def test_modify_graphic_animation_and_remove() -> None:
    p = ops.apply(
        _project(),
        plan_ops.AddGraphic(
            shot_id="s0",
            graphic=GraphicSpec(skin="mesc_arrow", duration_s=1, content={"x": 1, "y": 2}),
        ),
    )
    p = ops.apply(
        p,
        plan_ops.ModifyGraphic(
            shot_id="s0", index=0, patch={"duration_s": 0.7, "content": {"angle": 90}}
        ),
    )
    g = p.director_plan.shots[0].graphics[0]  # type: ignore[union-attr]
    assert g.duration_s == 0.7 and g.content == {"x": 1, "y": 2, "angle": 90}
    with pytest.raises(ops.OperationError, match="unknown graphic field"):
        ops.apply(p, plan_ops.ModifyGraphic(shot_id="s0", index=0, patch={"colour": "red"}))
    assert (
        not ops.apply(p, plan_ops.RemoveGraphic(shot_id="s0", index=0))
        .director_plan.shots[0]
        .graphics
    )  # type: ignore[union-attr]


def test_remove_and_reorder_keep_the_timeline_contiguous() -> None:
    p = ops.apply(_project(), plan_ops.RemoveShot(shot_id="s1"))
    shots = p.director_plan.shots  # type: ignore[union-attr]
    assert (
        [s.id for s in shots] == ["s0", "s2"]
        and shots[-1].end_s == 6.0
        and shots[1].start_s == shots[0].end_s
    )


def test_invalid_operations_are_refused() -> None:
    p = _project()
    with pytest.raises(ops.OperationError, match="unknown shot"):
        ops.apply(p, plan_ops.RemoveShot(shot_id="nope"))
    with pytest.raises(ops.OperationError, match=r"0\.3 s"):
        ops.apply(p, plan_ops.SplitShot(shot_id="s0", at_s=0.1))
    with pytest.raises(ops.OperationError, match="first shot"):
        ops.apply(p, plan_ops.ChangeTransition(shot_id="s0", transition="whip"))


def test_ai_cannot_override_a_manual_choice() -> None:
    p = ops.apply(
        _project(),
        plan_ops.AssignAsset(shot_id="s1", visual=Visual(kind="stock_video", query="my clip")),
        actor="user",
    )
    assert ops.manual_overrides(p) == {"shot:s1"}
    with pytest.raises(ops.OverrideLockedError):
        ops.apply(
            p, plan_ops.AssignAsset(shot_id="s1", visual=Visual(kind="text_card")), actor="claude"
        )
    with pytest.raises(ops.OverrideLockedError):
        ops.apply(p, plan_ops.SetPlan(plan=_plan()), actor="director")
    ok = ops.apply(
        p,
        plan_ops.AssignAsset(shot_id="s2", visual=Visual(kind="fx_card", query="sparks")),
        actor="claude",
    )
    assert ok.director_plan.shots[2].visual.kind == "fx_card"  # type: ignore[union-attr]
    assert ops.manual_overrides(ops.undo(p)) == set()  # undo releases the lock


def test_caption_and_music_settings_are_operations() -> None:
    p = ops.apply(make_project(), ops.SetCaptions(patch={"y": 1200, "size": 100}))
    assert p.captions_config.y == 1200 and ops.undo(p).captions_config.y == 1330
    with pytest.raises(ops.OperationError, match="invalid caption setting"):
        ops.apply(p, ops.SetCaptions(patch={"size": 5}))
    m = ops.apply(p, ops.SetMusic(track_id="6GUztSf_iT8"), actor="user")
    assert m.music.track_id == "6GUztSf_iT8" and m.music.user_chosen
    with pytest.raises(ops.OverrideLockedError):
        ops.apply(m, ops.SetMusic(track_id="other", user_chosen=False), actor="director")


def test_v1_documents_migrate_to_v2() -> None:
    raw = {"schema_version": 1, "id": "prj_1", "title": "old", "captions": False}
    migrated = migrate(raw)
    project = Project.model_validate(migrated)
    assert (
        project.schema_version == 2
        and project.director_plan is None
        and project.captions_config.enabled is False
    )


def test_versions_revert_backup_and_autosave(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "p")
    project = store.create("t")
    v1 = versions.snapshot(store, project, "empty")
    changed = ops.apply(project, ops.SetCaptions(patch={"y": 1000}))
    store.save(changed)
    versions.snapshot(store, changed, "captions moved")
    reverted = versions.revert(store, v1.number)
    assert reverted.captions_config.y == 1330 and store.load().captions_config.y == 1330
    labels = [v.label for v in versions.list_versions(store)]
    assert labels[-2:] == [f"before revert to v{v1.number}", f"revert to v{v1.number}"]
    rev = versions.autosave(store, changed, last_revision=None)
    assert versions.autosave(store, changed, last_revision=rev) == rev
    assert len(list((store.folder / "backup").glob("project.*.json"))) == 1
    with pytest.raises(KeyError):
        versions.revert(store, 99)


def test_moving_a_cut_and_render_settings_are_reversible_operations() -> None:
    p0 = _project()
    moved = ops.apply(p0, plan_ops.MoveCut(shot_id="s1", at_s=2.5))
    shots = moved.director_plan.shots  # type: ignore[union-attr]
    assert shots[0].end_s == 2.5 == shots[1].start_s and ops.undo(moved).director_plan == p0.director_plan
    with pytest.raises(ops.OperationError, match=r"0\.3 s"):
        ops.apply(p0, plan_ops.MoveCut(shot_id="s1", at_s=0.1))
    with pytest.raises(ops.OperationError, match="first shot"):
        ops.apply(p0, plan_ops.MoveCut(shot_id="s0", at_s=1.0))
    p = ops.apply(p0, ops.SetRenderSettings(patch={"quality": "draft", "stabilise": True}), actor="user")
    assert p.render_settings.quality == "draft" and p.render_settings.stabilise
    assert ops.undo(p).render_settings.quality == "looks"
    with pytest.raises(ops.OperationError, match="invalid render setting"):
        ops.apply(p, ops.SetRenderSettings(patch={"nonsense": 1}))
