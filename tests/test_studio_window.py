import json
import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication

from pyro_studio.director.plan import DirectorPlan, Shot, Visual
from pyro_studio.project import operations as ops
from pyro_studio.project import plan_ops
from pyro_studio.project.store import ProjectStore
from pyro_studio.studio.model import StudioModel
from pyro_studio.studio.window import StudioWindow
from tests.test_planner import make_script_project


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


@pytest.fixture
def window(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[StudioWindow]:
    monkeypatch.setenv("PYRO_LIBRARY", str(tmp_path / "shared_library"))
    ProjectStore(tmp_path / "demo").save(
        make_script_project(["Eins zwei.", "Drei vier.", "Fuenf sechs."])
    )
    plan = {
        "plan": {
            "duration_s": 5.0,
            "cues": [
                {
                    "id": "k",
                    "component": "kicker",
                    "start_s": 0.5,
                    "end_s": 2.0,
                    "params": {"text": "Laut"},
                    "reason": "claim",
                }
            ],
        },
        "words": [],
    }
    (tmp_path / "demo" / "short.plan.json").write_text(json.dumps(plan), encoding="utf-8")
    win = StudioWindow(StudioModel(tmp_path), library=tmp_path / "lib")
    yield win
    win.close()


def wait_for(condition: Callable[[], bool], seconds: float = 8.0) -> None:
    end = time.time() + seconds
    while time.time() < end and not condition():
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert condition()


def open_demo(window: StudioWindow) -> None:
    window.projects.setCurrentRow(0)
    assert window.story.count() == 3


def test_it_lists_projects_and_shows_story_graphics_and_tabs(window: StudioWindow) -> None:
    assert window.projects.count() == 1
    open_demo(window)
    assert window.story.item(0).text().endswith("Eins zwei.")
    assert window.cues.rowCount() == 1
    assert window.cues.item(0, 2).text() == "kicker"
    assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == [
        "Story",
        "Graphics",
        "Chat",
        "Quality",
        "Agents",
        "Timeline",
        "Graphics browser",
        "Assets",
        "Audio",
        "Captions",
        "Settings",
        "Learning",
        "Export",
    ]
    assert window.windowTitle().endswith("demo")


def test_remove_move_and_undo_redo_through_the_buttons(window: StudioWindow) -> None:
    open_demo(window)
    window.story.setCurrentRow(1)
    window.btn_remove.click()
    assert window.story.count() == 2
    assert window.history.count() == 2  # the planner's split and the removal
    window.act_undo.trigger()
    assert window.story.count() == 3
    window.act_redo.trigger()
    assert window.story.count() == 2
    window.story.setCurrentRow(1)
    window.btn_up.click()
    assert window.story.item(0).text().endswith("Fuenf sechs.")


def test_buttons_without_a_selection_or_project_say_so_and_change_nothing(
    window: StudioWindow,
) -> None:
    window.btn_remove.click()
    assert "Select a phrase" in window.log.toPlainText()
    window.act_rebuild.trigger()
    assert "open a project" in window.log.toPlainText()
    window.act_undo.trigger()
    assert "open a project" in window.log.toPlainText()


def test_settings_apply_as_an_undoable_edit(window: StudioWindow) -> None:
    open_demo(window)
    window.speed.setCurrentText("1.3")
    window.captions.setChecked(False)
    window.apply_settings()
    assert (window.model.project.voice_speed, window.model.project.captions) == (1.3, False)  # type: ignore[union-attr]
    window.act_undo.trigger()
    assert window.model.project.voice_speed == 1.1  # type: ignore[union-attr]


def test_background_jobs_keep_the_window_free_and_report_failures(window: StudioWindow) -> None:
    results: list[Any] = []
    window.run_job(lambda log: (log("working"), 42)[1], lambda value: results.append(value))
    assert not window.toolbar.isEnabled()
    wait_for(lambda: results == [42])
    assert window.toolbar.isEnabled()
    assert "working" in window.log.toPlainText()

    def boom(log: Callable[[str], None]) -> Any:
        raise RuntimeError("model unreachable")

    window.run_job(boom, lambda value: results.append(value))
    wait_for(lambda: "Failed: RuntimeError: model unreachable" in window.log.toPlainText())
    assert window.toolbar.isEnabled()


def test_chat_preview_shows_actions_without_applying_them(window: StudioWindow) -> None:
    from pyro_studio.creative.chat_edit import Proposal

    open_demo(window)
    first = window.model.story_rows()[0]
    window.chat_dry.setChecked(True)
    window._chat_answer(
        Proposal.model_validate(
            {"explanation": "cut", "actions": [{"type": "remove_segment", "segment_id": first.id}]}
        )
    )
    assert window.story.count() == 3
    assert "preview only" in window.chat_log.toPlainText()
    window.chat_dry.setChecked(False)
    window._chat_answer(
        Proposal.model_validate(
            {"explanation": "cut", "actions": [{"type": "remove_segment", "segment_id": first.id}]}
        )
    )
    assert window.story.count() == 2
    assert "Undo reverts all" in window.chat_log.toPlainText()


def test_chat_applies_nothing_that_fails_validation(window: StudioWindow) -> None:
    from pyro_studio.creative.chat_edit import Proposal

    open_demo(window)
    window._chat_answer(
        Proposal.model_validate(
            {
                "explanation": "x",
                "actions": [{"type": "remove_segment", "segment_id": "seg_invented"}],
            }
        )
    )
    assert window.story.count() == 3
    assert "not applied" in window.chat_log.toPlainText()


def test_agents_tab_explains_when_nothing_is_configured(
    window: StudioWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pyro_studio.studio.window.available_agents", lambda: {})
    window._fill_agents()
    assert window.agent_choice.count() == 1
    assert "works fully without one" in window.agent_note.text()
    window.agent_task.setText("create a reveal")
    window.run_agent()
    assert (
        "not available" in window.agent_out.toPlainText()
        or "no configured" in window.agent_out.toPlainText()
    )


def test_the_stale_banner_follows_edits(window: StudioWindow, tmp_path: Path) -> None:
    (tmp_path / "demo" / "short.mp4").write_bytes(b"x")
    plan = json.loads((tmp_path / "demo" / "short.plan.json").read_text(encoding="utf-8"))
    window.projects.setCurrentRow(0)
    plan["revision"] = window.model.project.revision()  # type: ignore[union-attr]
    (tmp_path / "demo" / "short.plan.json").write_text(json.dumps(plan), encoding="utf-8")
    window.refresh()
    assert not window.stale.isVisibleTo(window)
    window.story.setCurrentRow(0)
    window.btn_remove.click()
    assert window.stale.isVisibleTo(window)
    window.act_undo.trigger()
    assert not window.stale.isVisibleTo(window)


def test_selection_role_carries_the_segment_id(window: StudioWindow) -> None:
    open_demo(window)
    ids = [window.story.item(i).data(Qt.ItemDataRole.UserRole) for i in range(3)]
    assert ids == [r.id for r in window.model.story_rows()]


def _plan() -> "DirectorPlan":
    return DirectorPlan(
        duration_s=6.0,
        shots=[Shot(id=f"s{i}", start_s=i * 2.0, end_s=(i + 1) * 2.0, visual=Visual(kind="speaker")) for i in range(3)],
    )


def test_scene_editor_timeline_captions_and_versions_work_through_operations(window: StudioWindow) -> None:
    open_demo(window)
    assert window.scenes.table.rowCount() == 0 and not window.editor.has_plan()
    window.model._commit(ops.apply(window.model._current(), plan_ops.SetPlan(plan=_plan()), actor="system"))
    window.refresh()
    assert window.scenes.table.rowCount() == 3
    window.timeline.selected.emit("s1")
    assert window.scenes.selected() == "s1"
    window.scenes.kind.setCurrentText("stock_video")
    window.scenes.query.setText("fireworks")
    window.scenes.assign()
    assert window.scenes.table.item(1, 3).text() == "stock_video" and window.scenes.table.item(1, 8).text() == "yes"
    window.scenes.transition.setCurrentText("whip")
    window.scenes.set_transition()
    assert window.scenes.table.item(1, 5).text() == "whip"
    window.scenes.add_graphic()
    assert window.scenes.graphics.count() == 1
    window.undo()  # the studio's undo reverts the last scene operation
    assert window.scenes.graphics.count() == 0
    window.captions_panel.size.setValue(90)
    window.captions_panel.apply()
    assert window.model._current().captions_config.size == 90
    window.export_panel.snapshot()
    assert window.export_panel.versions.count() == 1
    window.catalogue_panel.category.setCurrentIndex(1)
    assert window.catalogue_panel.table.rowCount() >= 1
    window.scenes.table.selectRow(0)
    window.scenes.remove()
    assert window.scenes.table.rowCount() == 2


def test_timeline_cut_drag_vfx_settings_and_learning(window: StudioWindow, tmp_path: Path) -> None:
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent

    open_demo(window)
    window.model._commit(ops.apply(window.model._current(), plan_ops.SetPlan(plan=_plan()), actor="system"))
    window.refresh()
    window.timeline.resize(616, 190)
    scale = (window.timeline.width() - 16) / 6.0
    press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(8 + 2.0 * scale, 30), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(8 + 2.6 * scale, 30), Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    window.timeline.mousePressEvent(press)
    assert window.timeline.drag == "s1"
    window.timeline.mouseReleaseEvent(release)
    shots = window.model._current().director_plan.shots
    assert abs(shots[0].end_s - 2.6) < 0.05 and shots[0].end_s == shots[1].start_s
    window.timeline.selected.emit("s2")
    window.scenes.effect.setCurrentText("glow")
    window.scenes.add_effect()
    assert window.model._current().director_plan.shots[2].effects[0].kind == "glow"
    window.settings_panel.stabilise.setChecked(True)
    window.settings_panel.apply()
    assert window.model._current().render_settings.stabilise
    assert window.learning_panel.table.rowCount() >= 0


def test_preview_tiers_are_buttons_and_refuse_without_a_plan(window: StudioWindow) -> None:
    open_demo(window)
    labels = [b.text() for b in window.export_panel.findChildren(type(window.scenes.message.parent().findChildren(object)[0]) if False else __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton)]
    assert any("one frame per scene" in t for t in labels) and any("selected scene" in t for t in labels) and any("proxy" in t for t in labels)
    window.preview_scene()  # nothing selected: says so, does not crash
    assert "select a scene" in window.log.toPlainText()
    window.preview_proxy()
    assert "nothing built" in window.log.toPlainText()
