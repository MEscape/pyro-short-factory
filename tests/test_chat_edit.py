import json
from pathlib import Path
from typing import Any

import pytest

from pyro_studio.ai.client import AiError
from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import load_registry
from pyro_studio.ai.router import Router
from pyro_studio.creative.chat_edit import Proposal, apply_proposal, propose
from pyro_studio.project import operations as ops
from tests.test_planner import make_script_project


def _router(tmp_path: Path, *bodies: str) -> tuple[Router, list[dict[str, Any]]]:
    sent: list[dict[str, Any]] = []
    queue = list(bodies)

    def transport(payload: dict[str, Any]) -> dict[str, Any]:
        sent.append(payload)
        return {
            "choices": [{"message": {"content": queue.pop(0)}}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 20, "cost": 0.001},
        }

    return Router(
        load_registry(), Ledger(tmp_path / "l.db"), project="p", transport=transport
    ), sent


def test_the_model_sees_segment_ids_and_settings_and_its_answer_is_validated(
    tmp_path: Path,
) -> None:
    project = make_script_project(["Der Pack kostet 16 Euro.", "Aber jetzt los."])
    first = sorted(project.story, key=lambda s: s.order)[0]
    body = json.dumps(
        {
            "explanation": "cut the outro",
            "actions": [{"type": "remove_segment", "segment_id": first.id}],
        }
    )
    router, sent = _router(tmp_path, body)
    proposal = propose(router, project, "entferne den ersten Satz")
    assert proposal.actions[0].type == "remove_segment"  # type: ignore[union-attr]
    brief = sent[0]["messages"][1]["content"]
    assert first.id in brief
    assert "Der Pack kostet" in brief
    assert '"voice_speed": 1.1' in brief
    assert "Never invent" in sent[0]["messages"][0]["content"]


def test_actions_are_applied_through_the_operation_log_and_can_be_undone() -> None:
    project = make_script_project(["Eins zwei.", "Drei vier.", "Fuenf sechs."])
    ids = [s.id for s in sorted(project.story, key=lambda s: s.order)]
    proposal = Proposal.model_validate(
        {
            "explanation": "tighten",
            "actions": [
                {"type": "remove_segment", "segment_id": ids[1]},
                {"type": "move_segment", "segment_id": ids[2], "new_index": 0},
                {"type": "set_voice_speed", "value": 1.25},
                {"type": "set_captions", "value": False},
            ],
        }
    )
    after, applied = apply_proposal(project, proposal)
    assert [s.id for s in sorted(after.story, key=lambda s: s.order)] == [ids[2], ids[0]]
    assert (after.voice_speed, after.captions) == (1.25, False)
    assert len(applied) == 4
    assert all(r.actor == "chat" for r in after.history[len(project.history) :])
    restored = ops.undo(after)  # the four actions of one request undo together
    assert restored.story == project.story
    assert (restored.voice_speed, restored.captions) == (project.voice_speed, project.captions)


def test_a_rejected_action_leaves_the_project_untouched() -> None:
    project = make_script_project(["Eins zwei.", "Drei vier."])
    proposal = Proposal.model_validate(
        {
            "explanation": "x",
            "actions": [
                {"type": "set_voice_speed", "value": 1.2},
                {"type": "remove_segment", "segment_id": "seg_invented"},
            ],
        }
    )
    with pytest.raises(ops.OperationError, match="unknown segment"):
        apply_proposal(project, proposal)
    assert project.voice_speed == 1.1
    assert len(project.history) == 1


def test_out_of_range_or_unknown_actions_never_validate() -> None:
    for action in (
        {"type": "set_voice_speed", "value": 3.0},
        {"type": "rewrite_speech", "text": "hi"},
        {"type": "move_segment", "segment_id": "s", "new_index": -1},
    ):
        with pytest.raises(ValueError, match="validation"):
            Proposal.model_validate({"explanation": "x", "actions": [action]})


def test_a_model_that_proposes_invalid_actions_is_not_trusted(tmp_path: Path) -> None:
    project = make_script_project(["Eins zwei."])
    bad = json.dumps({"explanation": "x", "actions": [{"type": "set_voice_speed", "value": 9}]})
    router, _ = _router(tmp_path, bad, bad)
    with pytest.raises(AiError, match="all candidates failed"):
        propose(router, project, "schneller")


def test_a_proposal_without_actions_is_a_valid_answer() -> None:
    project = make_script_project(["Eins zwei."])
    same, applied = apply_proposal(project, Proposal(explanation="cannot do that"))
    assert same is project
    assert applied == []


def test_settings_survive_save_and_load(tmp_path: Path) -> None:
    from pyro_studio.project.store import ProjectStore

    project = ops.apply(
        make_script_project(["Eins zwei."]), ops.SetSettings(voice_speed=1.3, captions=False)
    )
    store = ProjectStore(tmp_path)
    store.save(project)
    loaded = store.load()
    assert (loaded.voice_speed, loaded.captions) == (1.3, False)


def test_one_request_is_one_undo_and_one_redo() -> None:
    project = make_script_project(["Eins zwei.", "Drei vier.", "Fuenf sechs."])
    ids = [s.id for s in sorted(project.story, key=lambda s: s.order)]
    proposal = Proposal.model_validate(
        {
            "explanation": "tighten",
            "actions": [
                {"type": "remove_segment", "segment_id": ids[1]},
                {"type": "set_voice_speed", "value": 1.3},
                {"type": "set_captions", "value": False},
            ],
        }
    )
    after, _ = apply_proposal(project, proposal)
    manual = ops.apply(
        after, ops.SetSettings(voice_speed=1.0, captions=True)
    )  # a later manual edit
    undone_manual = ops.undo(manual)
    assert (undone_manual.voice_speed, undone_manual.captions) == (
        1.3,
        False,
    )  # only the manual edit
    restored = ops.undo(undone_manual)  # now the whole chat request goes at once
    assert restored.story == project.story
    assert (restored.voice_speed, restored.captions) == (project.voice_speed, project.captions)
    assert len(restored.redo) == 4  # the undone manual edit, then the three chat actions
    replayed = ops.redo(restored)
    assert [s.id for s in replayed.story] == [ids[0], ids[2]]
    assert (replayed.voice_speed, replayed.captions) == (1.3, False)
    assert len(replayed.history) == len(after.history)


def test_the_model_can_propose_a_hook_and_retake_restructure() -> None:
    from pyro_studio.creative.chat_edit import RESTRUCTURE_REQUEST, Proposal, suggest_restructure
    from tests.helpers import make_project

    seen: list[str] = []

    class Stub:
        def complete(self, task, messages, schema):  # type: ignore[no-untyped-def]
            seen.append(messages[1]["content"])

            class A:
                value = Proposal(explanation="the second sentence is stronger", actions=[])

            return A()

    proposal = suggest_restructure(Stub(), make_project())  # type: ignore[arg-type]
    assert proposal.explanation and RESTRUCTURE_REQUEST in seen[0]
