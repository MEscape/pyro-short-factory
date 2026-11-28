import json
from pathlib import Path
from typing import Any

import pytest

from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import load_registry
from pyro_studio.ai.router import Router
from pyro_studio.project.store import ProjectStore
from pyro_studio.studio.model import StudioError, StudioModel
from tests.test_planner import make_script_project


@pytest.fixture
def model(tmp_path: Path) -> StudioModel:
    ProjectStore(tmp_path / "demo").save(
        make_script_project(["Eins zwei.", "Drei vier.", "Fuenf sechs."])
    )
    plan = {
        "plan": {
            "duration_s": 5.0,
            "cues": [
                {
                    "id": "p",
                    "component": "price_tag",
                    "start_s": 2.0,
                    "end_s": 4.0,
                    "params": {"text": "16 €"},
                    "reason": "spoken",
                },
                {
                    "id": "k",
                    "component": "kicker",
                    "start_s": 0.5,
                    "end_s": 2.0,
                    "params": {"text": "Laut"},
                    "reason": "claim",
                },
                {
                    "id": "c",
                    "component": "caption",
                    "start_s": 0.0,
                    "end_s": 1.0,
                    "params": {"words": ["x"]},
                },
            ],
        },
        "words": [["16", 2.1, 2.3]],
    }
    (tmp_path / "demo" / "short.plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (tmp_path / "demo" / "short.qc.json").write_text(
        json.dumps(
            {
                "ok": True,
                "findings": [{"severity": "warning", "code": "silence", "message": "quiet"}],
            }
        ),
        encoding="utf-8",
    )
    m = StudioModel(tmp_path)
    m.open("demo")
    return m


def test_projects_are_listed_and_a_missing_one_is_an_error(
    model: StudioModel, tmp_path: Path
) -> None:
    assert model.project_names() == ["demo"]
    with pytest.raises(StudioError, match="no project"):
        model.open("nope")
    with pytest.raises(StudioError, match="open a project"):
        StudioModel(tmp_path).story_rows()


def test_views_show_story_graphics_without_captions_and_findings(model: StudioModel) -> None:
    assert [r.text for r in model.story_rows()] == ["Eins zwei.", "Drei vier.", "Fuenf sechs."]
    assert [(c.component, c.text) for c in model.cue_rows()] == [
        ("kicker", "Laut"),
        ("price_tag", "16 €"),
    ]
    assert model.finding_rows()[0].code == "silence"
    assert model.video() is None
    metrics = model.metrics()
    assert metrics is not None
    assert metrics.fact_recall == 1.0


def test_edits_are_validated_saved_and_undoable(model: StudioModel, tmp_path: Path) -> None:
    first, second, _ = model.story_rows()
    model.remove(first.id)
    assert [r.text for r in model.story_rows()] == ["Drei vier.", "Fuenf sechs."]
    assert ProjectStore(tmp_path / "demo").load().story == model.project.story  # type: ignore[union-attr]
    model.move(second.id, +1)
    assert [r.text for r in model.story_rows()] == ["Fuenf sechs.", "Drei vier."]
    model.undo()
    model.undo()
    assert [r.text for r in model.story_rows()] == ["Eins zwei.", "Drei vier.", "Fuenf sechs."]
    model.redo()
    assert len(model.story_rows()) == 2
    assert model.history_rows()[0].startswith("user: remove_segment")


def test_moving_past_the_ends_does_nothing_and_unknown_segments_are_refused(
    model: StudioModel,
) -> None:
    rows = model.story_rows()
    before = len(model.project.history)  # type: ignore[union-attr]
    model.move(rows[0].id, -1)
    model.move(rows[-1].id, +1)
    assert len(model.project.history) == before  # type: ignore[union-attr]
    with pytest.raises(StudioError, match="unknown segment"):
        model.move("seg_nope", 1)


def test_settings_are_an_undoable_edit(model: StudioModel) -> None:
    model.set_settings(1.25, False)
    assert (model.project.voice_speed, model.project.captions) == (1.25, False)  # type: ignore[union-attr]
    model.undo()
    assert model.project.voice_speed == 1.1  # type: ignore[union-attr]


def test_the_video_is_stale_only_when_the_edit_state_differs_from_the_build(
    model: StudioModel, tmp_path: Path
) -> None:
    folder = tmp_path / "demo"
    (folder / "short.mp4").write_bytes(b"x")
    plan = json.loads((folder / "short.plan.json").read_text(encoding="utf-8"))
    plan["revision"] = model.project.revision()  # type: ignore[union-attr]
    (folder / "short.plan.json").write_text(json.dumps(plan), encoding="utf-8")
    assert not model.is_stale()  # just built, even if the project file is saved afterwards
    model.remove(model.story_rows()[0].id)
    assert model.is_stale()
    model.undo()
    assert not model.is_stale()  # back to exactly what was built
    model.set_settings(1.3, True)
    assert model.is_stale()


def test_a_plan_without_a_recorded_revision_is_not_called_stale(
    model: StudioModel, tmp_path: Path
) -> None:
    (tmp_path / "demo" / "short.mp4").write_bytes(b"x")
    model.remove(model.story_rows()[0].id)
    assert not model.is_stale()


def test_chat_proposal_is_applied_as_one_undo_step(model: StudioModel, tmp_path: Path) -> None:
    first = model.story_rows()[0]
    body = json.dumps(
        {
            "explanation": "cut it",
            "actions": [
                {"type": "remove_segment", "segment_id": first.id},
                {"type": "set_captions", "value": False},
            ],
        }
    )

    def transport(payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "choices": [{"message": {"content": body}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001},
        }

    router = Router(load_registry(), Ledger(tmp_path / "l.db"), project="p", transport=transport)
    proposal = model.chat_propose("schneide den ersten Satz weg", router)
    applied = model.chat_apply(proposal)
    assert len(applied) == 2
    assert not model.project.captions  # type: ignore[union-attr]
    model.undo()
    assert model.project.captions  # type: ignore[union-attr]
    assert len(model.story_rows()) == 3
