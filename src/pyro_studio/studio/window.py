"""The studio window: projects, preview, story, graphics, chat, quality and agents.

It only shows what `StudioModel` knows and calls it for every change, so a click does exactly
what the same command does on the command line. Long work (building, models, agents) runs on a
worker thread and the window stays responsive.
"""

import asyncio
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QAction
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from pyro_studio.agents.claude_agent import ClaudeCreativeAgent
from pyro_studio.agents.codex_agent import CodexAgent
from pyro_studio.agents.port import choose
from pyro_studio.agents.registry import available_agents
from pyro_studio.agents.sandbox import Sandbox, SandboxError
from pyro_studio.agents.sessions import ComponentLibrary
from pyro_studio.studio.model import StudioError, StudioModel

STYLE = """
QWidget { background: #16161a; color: #ececec; font-size: 13px; }
QMainWindow, QSplitter::handle { background: #101013; }
QPushButton { background: #26262d; border: 1px solid #3a3a44; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { border-color: #ff5a1f; }
QPushButton:disabled { color: #777; }
QPushButton#primary { background: #ff5a1f; color: #fff; border: none; font-weight: 600; }
QListWidget, QTableWidget, QPlainTextEdit, QLineEdit, QComboBox { background: #1d1d23; border: 1px solid #2f2f38; border-radius: 6px; }
QListWidget::item:selected, QTableWidget::item:selected { background: #3a2218; color: #fff; }
QHeaderView::section { background: #1d1d23; color: #aaa; border: none; padding: 4px; }
QTabBar::tab { padding: 8px 14px; background: #1d1d23; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #26262d; color: #ff5a1f; }
QLabel#stale { background: #5a3a00; color: #ffd21f; padding: 6px; border-radius: 6px; }
QProgressBar { border: none; background: #26262d; height: 4px; }
QProgressBar::chunk { background: #ff5a1f; }
"""


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    log = Signal(str)


class _Job(QRunnable):
    def __init__(self, fn: Callable[[Callable[[str], None]], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            self.signals.done.emit(self.fn(self.signals.log.emit))
        except Exception as error:  # noqa: BLE001 - shown to the person, details in the log
            self.signals.log.emit(traceback.format_exc(limit=3))
            self.signals.failed.emit(f"{type(error).__name__}: {error}")


class StudioWindow(QMainWindow):
    def __init__(self, model: StudioModel, library: Path = Path("library/components")) -> None:
        super().__init__()
        self.model, self.library = model, library
        self.sandbox: Sandbox | None = None
        self.pool = QThreadPool.globalInstance()
        self._jobs: list[_Job] = []
        self.setWindowTitle("Pyro Studio")
        self.resize(1480, 900)
        self.setStyleSheet(STYLE)
        self._build_ui()
        self.reload_projects()

    # ------------------------------------------------------------------ layout

    def _build_ui(self) -> None:
        self.toolbar = QToolBar("Main")
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)
        self.act_new = QAction("New from recording…", self)
        self.act_rebuild = QAction("Rebuild", self)
        self.act_undo = QAction("Undo", self)
        self.act_redo = QAction("Redo", self)
        for action, slot in (
            (self.act_new, self.new_project),
            (self.act_rebuild, self.rebuild),
            (self.act_undo, self.undo),
            (self.act_redo, self.redo),
        ):
            action.triggered.connect(slot)
            self.toolbar.addAction(action)

        self.projects = QListWidget()
        self.projects.currentTextChanged.connect(self.open_project)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("PROJECTS"))
        left_layout.addWidget(self.projects)

        self.video = QVideoWidget()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.play = QPushButton("Play")
        self.play.clicked.connect(self.toggle_play)
        self.scrub = QSlider(Qt.Orientation.Horizontal)
        self.scrub.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.scrub.setValue)
        self.player.durationChanged.connect(lambda d: self.scrub.setRange(0, d))
        self.stale = QLabel(
            "The story or settings changed after this video was built: press Rebuild."
        )
        self.stale.setObjectName("stale")
        self.stale.hide()
        controls = QHBoxLayout()
        controls.addWidget(self.play)
        controls.addWidget(self.scrub)
        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.addWidget(self.stale)
        center_layout.addWidget(self.video, 1)
        center_layout.addLayout(controls)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._story_tab(), "Story")
        self.tabs.addTab(self._graphics_tab(), "Graphics")
        self.tabs.addTab(self._chat_tab(), "Chat")
        self.tabs.addTab(self._quality_tab(), "Quality")
        self.tabs.addTab(self._agents_tab(), "Agents")
        self._plan_tabs()

        split = QSplitter()
        split.addWidget(left)
        split.addWidget(center)
        split.addWidget(self.tabs)
        split.setSizes([220, 640, 620])
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(110)
        self.busy = QProgressBar()
        self.busy.setRange(0, 1)
        self.busy.setTextVisible(False)
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.addWidget(split, 1)
        layout.addWidget(self.busy)
        layout.addWidget(self.log)
        self.setCentralWidget(root)

    def _story_tab(self) -> QWidget:
        self.story = QListWidget()
        self.story.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.story.setWordWrap(True)
        self.story.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.btn_remove, self.btn_up, self.btn_down = (
            QPushButton("Remove"),
            QPushButton("Up"),
            QPushButton("Down"),
        )
        self.btn_remove.clicked.connect(lambda: self.edit_story("remove"))
        self.btn_up.clicked.connect(lambda: self.edit_story("up"))
        self.btn_down.clicked.connect(lambda: self.edit_story("down"))
        self.speed = QComboBox()
        self.speed.addItems(["0.9", "1.0", "1.1", "1.2", "1.3", "1.4"])
        self.captions = QCheckBox("Captions")
        apply_settings = QPushButton("Apply settings")
        apply_settings.clicked.connect(self.apply_settings)
        self.history = QListWidget()
        self.history.setWordWrap(True)
        self.history.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        buttons = QHBoxLayout()
        for button in (self.btn_remove, self.btn_up, self.btn_down):
            buttons.addWidget(button)
        settings = QHBoxLayout()
        for widget in (QLabel("Voice speed"), self.speed, self.captions, apply_settings):
            settings.addWidget(widget)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel("Spoken phrases, in the order they play. Edits never add words."))
        layout.addWidget(self.story, 3)
        layout.addLayout(buttons)
        layout.addLayout(settings)
        layout.addWidget(QLabel("History (undo reverts the newest)"))
        layout.addWidget(self.history, 1)
        return tab

    def _plan_tabs(self) -> None:
        """Timeline, scene editor, graphics and asset browsers, audio, captions and export."""
        from pyro_studio.studio import panels
        from pyro_studio.studio.plan_model import PlanEditor

        self.editor = PlanEditor(self.model)
        self.timeline = panels.TimelineWidget(self.editor)
        self.scenes = panels.ScenePanel(self.editor, self.refresh)
        self.timeline.selected.connect(self.scenes.select)
        scene_tab = QWidget()
        box = QVBoxLayout(scene_tab)
        box.addWidget(self.timeline)
        box.addWidget(self.scenes, 1)
        self.catalogue_panel = panels.CataloguePanel(self.editor)
        self.assets_panel = panels.AssetPanel(self.editor)
        self.audio_panel = panels.AudioPanel(self.editor, self.refresh)
        self.captions_panel = panels.CaptionsPanel(self.editor, self.refresh)
        from pyro_studio.creative.learning import Profile

        self.settings_panel = panels.SettingsPanel(self.editor, self.refresh)
        self.learning_panel = panels.LearningPanel(Profile)
        self.timeline.changed.connect(self.refresh)
        self.export_panel = panels.ExportPanel(self.editor, {"Export for DaVinci Resolve (FCPXML)": self.export_resolve, "Preview: one frame per scene": self.preview_stills, "Preview: render the selected scene": self.preview_scene, "Preview: small proxy of the last build": self.preview_proxy}, self.refresh)
        for widget, name in (
            (scene_tab, "Timeline"), (self.catalogue_panel, "Graphics browser"), (self.assets_panel, "Assets"),
            (self.audio_panel, "Audio"), (self.captions_panel, "Captions"), (self.settings_panel, "Settings"), (self.learning_panel, "Learning"), (self.export_panel, "Export"),
        ):  # fmt: skip
            self.tabs.addTab(widget, name)

    def _preview_context(self):  # type: ignore[no-untyped-def]
        from pyro_studio.director import pipeline
        from pyro_studio.director.beats import timeline_tokens

        project = self.model._current()
        if project.director_plan is None:
            raise ValueError("build the Short first: there is no director plan")
        prep = pipeline.Prepared(self.model.store, project, {}, None)  # type: ignore[arg-type]
        tokens = timeline_tokens(project, speed=project.voice_speed)
        folder = self.model.folder()
        return project.director_plan, pipeline.make_context(prep, folder / "build2", tokens, quality="draft"), self.editor.export_folder()

    def preview_stills(self) -> None:
        from pyro_studio.director.scene import stills

        def work(log):  # type: ignore[no-untyped-def]
            plan, ctx, out = self._preview_context()
            return stills(plan, ctx, out / "stills.jpg")

        self.run_job(work, lambda path: self.say(f"stills sheet: {path}"))

    def preview_scene(self) -> None:
        from pyro_studio.director.scene import render_scene

        shot_id = self.scenes.selected()
        if shot_id is None:
            self.say("select a scene first")
            return

        def work(log):  # type: ignore[no-untyped-def]
            plan, ctx, out = self._preview_context()
            return render_scene(plan, ctx, shot_id, out / f"scene_{shot_id}.mp4")

        self.run_job(work, lambda path: self.say(f"scene preview: {path}"))

    def preview_proxy(self) -> None:
        from pyro_studio.director.scene import make_proxy

        video = self.model.video()
        if video is None:
            self.say("nothing built yet")
            return
        self.run_job(lambda log: make_proxy(video, self.editor.export_folder() / "proxy.mp4"), lambda path: self.say(f"proxy: {path}"))

    def export_resolve(self) -> None:
        import json

        from pyro_studio.resolve_export import export_fcpxml, validate_fcpxml

        folder = self.model.folder()
        plan = self.model._current().director_plan
        record_file = next(iter(sorted(folder.glob("*.render.json"))), None)
        base = folder / "build2" / "base.mp4"
        if plan is None or record_file is None or not base.exists():
            self.say("build the Short first: there is nothing to export yet")
            return
        record = json.loads(record_file.read_text(encoding="utf-8"))
        media: dict = {s.id: base for s in plan.shots} | {f"{s.id}#in": s.start_s for s in plan.shots}
        overlay = next(iter(sorted((folder / "build2" / "cache").glob("overlay_*.webm"))), None)
        soundtrack = folder / "build2" / "soundtrack.wav"
        if overlay:
            media["overlay"] = overlay
        if soundtrack.exists():
            media["soundtrack"] = soundtrack
        out = export_fcpxml(plan.model_dump(mode="json"), record, media, self.editor.export_folder() / "short.fcpxml")
        problems = validate_fcpxml(out, len(plan.shots), plan.duration_s)
        self.say(f"Resolve export written to {out}" + (f" with problems: {problems}" if problems else " and validated"))

    def _graphics_tab(self) -> QWidget:
        self.cues = QTableWidget(0, 5)
        self.cues.setHorizontalHeaderLabels(["From", "To", "Graphic", "Text", "Why"])
        self.cues.horizontalHeader().setStretchLastSection(True)
        self.cues.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tab = QWidget()
        QVBoxLayout(tab).addWidget(self.cues)
        return tab

    def _chat_tab(self) -> QWidget:
        self.chat_log = QPlainTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText(
            "e.g. Entferne den Satz über das letzte Jahr und mach die Stimme schneller"
        )
        self.chat_input.returnPressed.connect(self.send_chat)
        self.chat_dry = QCheckBox("Preview only")
        send = QPushButton("Send")
        send.setObjectName("primary")
        send.clicked.connect(self.send_chat)
        row = QHBoxLayout()
        for widget in (self.chat_input, self.chat_dry, send):
            row.addWidget(widget)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(self.chat_log)
        layout.addLayout(row)
        return tab

    def _quality_tab(self) -> QWidget:
        self.metrics = QLabel("No build yet.")
        self.metrics.setWordWrap(True)
        self.findings = QTableWidget(0, 3)
        self.findings.setHorizontalHeaderLabels(["Level", "Check", "Detail"])
        self.findings.horizontalHeader().setStretchLastSection(True)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(self.metrics)
        layout.addWidget(self.findings)
        return tab

    def _agents_tab(self) -> QWidget:
        self.agent_choice = QComboBox()
        self.agent_task = QLineEdit()
        self.agent_task.setPlaceholderText(
            "e.g. Create a premium product reveal with a light sweep"
        )
        self.agent_run = QPushButton("Run agent")
        self.agent_run.setObjectName("primary")
        self.agent_run.clicked.connect(self.run_agent)
        self.agent_out = QPlainTextEdit()
        self.agent_out.setReadOnly(True)
        self.drafts = QListWidget()
        promote = QPushButton("Approve draft into library…")
        promote.clicked.connect(self.promote)
        self.agent_note = QLabel()
        self.agent_note.setWordWrap(True)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel("Agent"))
        layout.addWidget(self.agent_choice)
        layout.addWidget(self.agent_note)
        layout.addWidget(self.agent_task)
        layout.addWidget(self.agent_run)
        layout.addWidget(self.agent_out, 2)
        layout.addWidget(
            QLabel("Drafts the agent made (nothing joins the library until you approve it)")
        )
        layout.addWidget(self.drafts, 1)
        layout.addWidget(promote)
        self._fill_agents()
        return tab

    # ------------------------------------------------------------------ data

    def reload_projects(self) -> None:
        self.projects.blockSignals(True)
        self.projects.clear()
        self.projects.addItems(self.model.project_names())
        self.projects.blockSignals(False)

    def open_project(self, name: str) -> None:
        if not name:
            return
        try:
            project = self.model.open(name)
        except StudioError as error:
            self.say(str(error))
            return
        self.speed.setCurrentText(f"{project.voice_speed:.1f}")
        self.captions.setChecked(project.captions)
        self.refresh()
        video = self.model.video()
        self.player.setSource(QUrl.fromLocalFile(str(video)) if video else QUrl())
        self.setWindowTitle(f"Pyro Studio · {name}")

    def refresh(self) -> None:
        rows = self.model.story_rows()
        self.story.clear()
        for row in rows:
            self.story.addItem(
                f"{row.order + 1:02d}  [{row.start_s:5.1f}-{row.end_s:5.1f}]  {row.text}"
            )
            self.story.item(self.story.count() - 1).setData(Qt.ItemDataRole.UserRole, row.id)
        self.history.clear()
        self.history.addItems(self.model.history_rows())
        self.cues.setRowCount(0)
        for cue in self.model.cue_rows():
            index = self.cues.rowCount()
            self.cues.insertRow(index)
            for column, value in enumerate(
                (f"{cue.start_s:.1f}", f"{cue.end_s:.1f}", cue.component, cue.text, cue.why)
            ):
                self.cues.setItem(index, column, QTableWidgetItem(value))
        self.findings.setRowCount(0)
        for finding in self.model.finding_rows():
            index = self.findings.rowCount()
            self.findings.insertRow(index)
            for column, value in enumerate((finding.severity, finding.code, finding.message)):
                self.findings.setItem(index, column, QTableWidgetItem(value))
        metrics = self.model.metrics()
        self.metrics.setText(
            "No build yet."
            if metrics is None
            else f"{metrics.duration_s:.1f} s · numbers shown {_pct(metrics.fact_recall)} · numbers said {_pct(metrics.fact_precision)}"
            f" · captions {_pct(metrics.caption_coverage)} · {metrics.graphics_per_second} graphics/s"
            f" · longest still {metrics.longest_still_s} s"
        )
        self.stale.setVisible(self.model.is_stale())
        for panel in (self.scenes, self.audio_panel, self.captions_panel, self.settings_panel, self.learning_panel, self.export_panel, self.assets_panel):
            panel.refresh()
        self.timeline.update()

    def say(self, text: str) -> None:
        self.log.appendPlainText(text)

    # ------------------------------------------------------------------ actions

    def _selected_segment(self) -> str | None:
        item = self.story.currentItem()
        return None if item is None else str(item.data(Qt.ItemDataRole.UserRole))

    def edit_story(self, how: str) -> None:
        segment = self._selected_segment()
        if segment is None:
            self.say("Select a phrase first.")
            return
        row = self.story.currentRow()
        try:
            if how == "remove":
                self.model.remove(segment)
            else:
                self.model.move(segment, -1 if how == "up" else 1)
        except Exception as error:  # noqa: BLE001
            self.say(f"Not applied: {error}")
            return
        self.refresh()
        self.story.setCurrentRow(min(row, self.story.count() - 1))

    def apply_settings(self) -> None:
        try:
            self.model.set_settings(float(self.speed.currentText()), self.captions.isChecked())
        except Exception as error:  # noqa: BLE001
            self.say(f"Not applied: {error}")
        self.refresh()

    def undo(self) -> None:
        self._history_step(self.model.undo)

    def redo(self) -> None:
        self._history_step(self.model.redo)

    def _history_step(self, step: Callable[[], None]) -> None:
        try:
            step()
        except Exception as error:  # noqa: BLE001
            self.say(str(error))
            return
        self.refresh()

    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play.setText("Play")
        else:
            self.player.play()
            self.play.setText("Pause")

    def new_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose the raw recording", "", "Video (*.mp4 *.mov *.mkv)"
        )
        if not path:
            return
        url, _ = QInputDialog.getText(
            self, "Payoff clip", "URL of a clip to show at the end (optional, credited):"
        )
        name = Path(path).stem.replace(" ", "_")[:48]
        self.run_job(
            lambda log: self.model.make(Path(path), name, url.strip() or None, log),
            self._built,
            name,
        )

    def rebuild(self) -> None:
        try:
            self.model.folder  # noqa: B018 - raises when no project is open
        except StudioError as error:
            self.say(str(error))
            return
        name = self.model.folder.name
        self.run_job(lambda log: self.model.rebuild(log), self._built, name)

    def _built(self, result: Any, name: str) -> None:
        self.reload_projects()
        matches = self.projects.findItems(name, Qt.MatchFlag.MatchExactly)
        if matches:
            self.projects.setCurrentItem(matches[0])
        self.open_project(name)
        self.say("QC ok" if result.report.ok else "QC found errors: see the Quality tab")

    def send_chat(self) -> None:
        request = self.chat_input.text().strip()
        if not request:
            return
        self.chat_log.appendPlainText(f"you: {request}")
        self.chat_input.clear()

        def work(log: Callable[[str], None]) -> Any:
            log("asking the model…")
            return self.model.chat_propose(request)

        self.run_job(work, self._chat_answer)

    def _chat_answer(self, proposal: Any) -> None:
        self.chat_log.appendPlainText(f"studio: {proposal.explanation}")
        if not proposal.actions:
            return
        for action in proposal.actions:
            self.chat_log.appendPlainText(f"   {action.model_dump_json()}")
        if self.chat_dry.isChecked():
            self.chat_log.appendPlainText("   (preview only: nothing applied)")
            return
        try:
            applied = self.model.chat_apply(proposal)
        except Exception as error:  # noqa: BLE001
            self.chat_log.appendPlainText(f"   not applied: {error}")
            return
        self.chat_log.appendPlainText(
            "   applied: " + "; ".join(applied) + " (Undo reverts all of it)"
        )
        self.refresh()

    # ------------------------------------------------------------------ agents

    def _fill_agents(self) -> None:
        self.agents = available_agents()
        self.agent_choice.clear()
        self.agent_choice.addItem("Automatic", "auto")
        for key, info in self.agents.items():
            self.agent_choice.addItem(info.title, key)
        if not self.agents:
            self.agent_note.setText(
                "No agent is configured. Set ANTHROPIC_API_KEY or OPENROUTER_API_KEY for Claude, "
                "or install the codex CLI. The studio works fully without one."
            )
        else:
            self.agent_note.setText(
                "Cost is billed to your own account and capped per run. "
                + " ".join(f"{i.title}: {i.cost_note}." for i in self.agents.values())
            )

    def run_agent(self) -> None:
        task = self.agent_task.text().strip()
        if not task:
            return
        try:
            key = choose(task, self.agents, str(self.agent_choice.currentData()))
        except ValueError as error:
            self.agent_out.appendPlainText(str(error))
            return
        if self.sandbox is None:
            self.sandbox = Sandbox.create(self.library)
        sandbox, projects = self.sandbox, self.model.root
        agent = (
            ClaudeCreativeAgent(sandbox, projects, self.library)
            if key == "claude"
            else CodexAgent(sandbox, projects, self.library)
        )
        self.agent_out.appendPlainText(f"[{agent.info.title}] {task}")
        from pyro_studio.agents.sessions import SessionStore, delegate, run_turn

        _, why = delegate(task, self.agents, str(self.agent_choice.currentData()))
        self.agent_out.appendPlainText(f"Pyro AI: {why}")
        store = SessionStore(self.model.folder() / "agent_sessions")
        # a session continues while the same agent is chosen: earlier turns go along as context
        open_sessions = [s for s in store.list() if s.agent == key and s.status == "open"]
        session = open_sessions[-1] if open_sessions else store.create(key, task)
        self.run_job(lambda log: asyncio.run(run_turn(store, session, agent, task)), self._agent_done)

    def _agent_done(self, result: Any) -> None:
        cost = "" if result.usd is None else f" · ${result.usd:.3f}"
        self.agent_out.appendPlainText(f"{'done' if result.ok else 'failed'}{cost}: {result.text}")
        self.drafts.clear()
        if self.sandbox is not None:
            self.drafts.addItems(sorted(p.name for p in self.sandbox.drafts.glob("*.json")))

    def _confirm_replace(self, filename: str) -> bool:
        """An existing component is replaced only after the owner says yes; the old one stays as a version."""
        if not (self.library / filename).exists():
            return False
        answer = QMessageBox.question(
            self, "Replace component", f"{filename} already exists. Replace it? The old version stays and can be restored."
        )
        return answer == QMessageBox.StandardButton.Yes

    def promote(self) -> None:
        item = self.drafts.currentItem()
        if item is None or self.sandbox is None:
            self.say("Select a draft first.")
            return
        approver, ok = QInputDialog.getText(
            self, "Approve component", "Your name (kept in the audit log):"
        )
        if not ok or not approver.strip():
            return
        try:
            target = ComponentLibrary(self.library).promote(
                self.sandbox, item.text(), approved_by=approver.strip(), replace=self._confirm_replace(item.text())
            )
        except SandboxError as error:
            QMessageBox.warning(self, "Not approved", str(error))
            return
        self.say(f"Approved: {target.name} is now in the library (commit it to keep it).")

    # ------------------------------------------------------------------ background work

    def run_job(
        self, fn: Callable[[Callable[[str], None]], Any], done: Callable[..., None], *extra: Any
    ) -> None:
        job = _Job(fn)
        self._jobs.append(job)
        self.busy.setRange(0, 0)
        self.toolbar.setEnabled(False)
        job.signals.log.connect(self.say)

        def finished(result: Any) -> None:
            self._finish(job)
            done(result, *extra)

        def failed(message: str) -> None:
            self._finish(job)
            self.say(f"Failed: {message}")

        job.signals.done.connect(finished)
        job.signals.failed.connect(failed)
        self.pool.start(job)

    def _finish(self, job: _Job) -> None:
        self.busy.setRange(0, 1)
        self.toolbar.setEnabled(True)
        if job in self._jobs:
            self._jobs.remove(job)

    def closeEvent(self, event: Any) -> None:  # noqa: N802 - Qt name
        self.player.stop()
        if self.sandbox is not None:
            self.sandbox.cleanup()
        super().closeEvent(event)


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"
