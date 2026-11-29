"""Studio panels for the director plan: timeline, scene editor, graphics browser, asset browser,
audio, captions and export. Thin widgets over `PlanEditor`; each click is one validated operation."""

import contextlib
from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pyro_studio.director.plan import CAMERA_ZOOM, Transition, VisualKind
from pyro_studio.graphics import catalogue
from pyro_studio.studio.model import StudioError
from pyro_studio.studio.plan_model import PlanEditor

KIND_COLOUR = {
    "speaker": "#3b82f6", "product_image": "#f59e0b", "flyer": "#f59e0b", "logo_card": "#facc15",
    "stock_video": "#10b981", "product_video": "#10b981", "payoff": "#10b981", "meme": "#ec4899",
    "fx_card": "#8b5cf6", "text_card": "#64748b",
}  # fmt: skip
from typing import get_args  # noqa: E402


def _table(headers: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.horizontalHeader().setStretchLastSection(True)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    return t


def _fill(t: QTableWidget, rows: list[list[str]]) -> None:
    t.setRowCount(0)
    for r in rows:
        i = t.rowCount()
        t.insertRow(i)
        for c, v in enumerate(r):
            t.setItem(i, c, QTableWidgetItem(str(v)))


class TimelineWidget(QWidget):
    """Progressive multitrack timeline: picture, graphics, captions, sound-effect ticks, music."""

    selected = Signal(str)
    changed = Signal()

    def __init__(self, editor: PlanEditor) -> None:
        super().__init__()
        self.editor, self.current = editor, ""
        self.drag: str | None = None  # id of the shot whose start cut is being dragged
        self.setMinimumHeight(190)

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b0f1a"))
        if not self.editor.has_plan():
            p.setPen(QColor("#94a3b8"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No director plan yet")
            return
        plan = self.editor._plan()
        w, scale = self.width() - 16, (self.width() - 16) / plan.duration_s
        lanes = {"picture": 14, "graphics": 66, "captions": 108, "sound": 134, "music": 160}
        p.setPen(QColor("#94a3b8"))
        for name, y in lanes.items():
            p.drawText(2, y + 12, name[:3])
        for s in plan.shots:
            r = QRectF(8 + s.start_s * scale, lanes["picture"], max(s.duration_s * scale - 1, 2), 44)
            p.fillRect(r, QColor(KIND_COLOUR.get(s.visual.kind, "#475569")))
            if s.id == self.current:
                p.setPen(QPen(QColor("white"), 2))
                p.drawRect(r)
            p.setPen(QColor("white"))
            p.drawText(r.adjusted(3, 2, 0, 0), Qt.AlignmentFlag.AlignTop, s.visual.kind.split("_")[0][:6])
            for g in s.graphics:
                p.fillRect(QRectF(8 + (s.start_s + g.at_s) * scale, lanes["graphics"], max(g.duration_s * scale, 3), 16), QColor("#e11d48"))
            if s.transition_in != "cut":
                p.fillRect(QRectF(8 + (s.start_s - s.transition_s) * scale, lanes["picture"] + 46, max(s.transition_s * scale, 3), 5), QColor("#f8fafc"))
                p.fillRect(QRectF(8 + (s.start_s - s.transition_s) * scale, lanes["sound"], 3, 14), QColor("#fbbf24"))
            for fx in s.sfx:
                p.fillRect(QRectF(8 + (s.start_s + fx.at_s) * scale, lanes["sound"], 3, 14), QColor("#fbbf24"))
        p.fillRect(QRectF(8, lanes["captions"], w, 10), QColor("#334155"))
        p.fillRect(QRectF(8, lanes["music"], w, 14), QColor("#1d4ed8"))
        p.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if not self.editor.has_plan():
            return
        plan = self.editor._plan()
        scale = (self.width() - 16) / plan.duration_s
        t = (event.position().x() - 8) / scale
        for s in plan.shots[1:]:  # a press within 6 px of a cut grabs it
            if abs(s.start_s - t) * scale < 6 and event.position().y() < 66:
                self.drag = s.id
                return
        for s in plan.shots:
            if s.start_s <= t < s.end_s:
                self.current = s.id
                self.selected.emit(s.id)
                self.update()
                return


    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self.drag is None:
            return
        shot_id, self.drag = self.drag, None
        plan = self.editor._plan()
        t = (event.position().x() - 8) / ((self.width() - 16) / plan.duration_s)
        with contextlib.suppress(StudioError):  # a refused move leaves the plan as it was
            self.editor.move_cut(shot_id, round(t, 2))
        self.update()
        self.changed.emit()


class ScenePanel(QWidget):
    def __init__(self, editor: PlanEditor, changed: Callable[[], None]) -> None:
        super().__init__()
        self.editor, self.changed = editor, changed
        self.table = _table(["Id", "From", "To", "Picture", "What", "In", "Camera", "Gfx", "Manual"])
        self.kind = QComboBox()
        self.kind.addItems(list(get_args(VisualKind)))
        self.query = QLineEdit()
        self.query.setPlaceholderText("search words or product / retailer name")
        self.transition = QComboBox()
        self.transition.addItems(list(get_args(Transition)))
        self.split_at = QDoubleSpinBox()
        self.split_at.setRange(0, 600)
        self.split_at.setSingleStep(0.1)
        self.graphics = QListWidget()
        self.entry = QComboBox()
        for e in catalogue.ENTRIES:
            self.entry.addItem(f"{e.category}: {e.name}", e.id)
        self.effect = QComboBox()
        self.effect.addItems(["glow", "grain", "light_leak", "blur_region", "mosaic"])
        self.message = QLabel("")
        buttons = [
            ("Assign picture", self.assign), ("Set transition", self.set_transition), ("Split at", self.split),
            ("Remove scene", self.remove), ("Move up", lambda: self.move(-1)), ("Move down", lambda: self.move(1)),
            ("Add graphic", self.add_graphic), ("Remove graphic", self.remove_graphic), ("Add effect", self.add_effect),
        ]  # fmt: skip
        row = QHBoxLayout()
        for text, fn in buttons:
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        form = QHBoxLayout()
        for w in (self.kind, self.query, self.transition, self.split_at, self.entry, self.effect):
            form.addWidget(w)
        layout = QVBoxLayout(self)
        for item in (self.table, form, row, self.graphics, self.message):
            layout.addLayout(item) if hasattr(item, "addWidget") and not isinstance(item, QWidget) else layout.addWidget(item)
        self.table.itemSelectionChanged.connect(self._show_graphics)

    def refresh(self) -> None:
        if not self.editor.has_plan():
            _fill(self.table, [])
            return
        previous = self.selected()
        rows = self.editor.scene_rows()
        _fill(self.table, [[r.id, f"{r.start_s:.2f}", f"{r.end_s:.2f}", r.kind, r.what, r.transition, r.camera, r.graphics, "yes" if r.locked else ""] for r in rows])
        if previous:
            self.select(previous)
        self._show_graphics()

    def selected(self) -> str | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self.table.item(rows[0].row(), 0).text() if rows else None

    def select(self, shot_id: str) -> None:
        for i in range(self.table.rowCount()):
            if self.table.item(i, 0).text() == shot_id:
                self.table.selectRow(i)

    def _show_graphics(self) -> None:
        self.graphics.clear()
        sid = self.selected()
        if sid:
            for g in self.editor.shot_graphics(sid):
                self.graphics.addItem(f"{g.skin} at {g.at_s:.2f}s for {g.duration_s:.2f}s")

    def _do(self, fn: Callable[[str], None]) -> None:
        sid = self.selected()
        if sid is None:
            self.message.setText("select a scene first")
            return
        try:
            fn(sid)
            self.message.setText("done (Undo reverts it)")
        except StudioError as error:
            self.message.setText(str(error))
        self.changed()

    def assign(self) -> None:
        self._do(lambda s: self.editor.show(s, self.kind.currentText(), query=self.query.text(), label=self.query.text()))

    def set_transition(self) -> None:
        self._do(lambda s: self.editor.set_transition(s, self.transition.currentText()))

    def split(self) -> None:
        self._do(lambda s: self.editor.split(s, self.split_at.value()))

    def remove(self) -> None:
        self._do(self.editor.remove_scene)

    def move(self, delta: int) -> None:
        self._do(lambda s: self.editor.move_scene(s, delta))

    def add_graphic(self) -> None:
        self._do(lambda s: self.editor.add_from_catalogue(s, self.entry.currentData()))

    def add_effect(self) -> None:
        self._do(lambda s: self.editor.add_effect(s, self.effect.currentText()))

    def remove_graphic(self) -> None:
        row = self.graphics.currentRow()
        self._do(lambda s: self.editor.remove_graphic(s, max(row, 0)))


class CataloguePanel(QWidget):
    def __init__(self, editor: PlanEditor) -> None:
        super().__init__()
        self.editor = editor
        self.category = QComboBox()
        self.category.addItem("all", "")
        for c in catalogue.CATEGORIES:
            self.category.addItem(c, c)
        self.table = _table(["Id", "Name", "Category", "Skin", "Parameters"])
        layout = QVBoxLayout(self)
        layout.addWidget(self.category)
        layout.addWidget(self.table)
        self.category.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        rows = self.editor.catalogue_rows(self.category.currentData())
        _fill(self.table, [[e.id, e.name, e.category, e.skin, ", ".join(f"{k}: {v}" for k, v in e.params.items())] for e in rows])


class AssetPanel(QWidget):
    def __init__(self, editor: PlanEditor) -> None:
        super().__init__()
        self.editor = editor
        self.search = QLineEdit()
        self.search.setPlaceholderText("search the shared library")
        self.table = _table(["Id", "Kind", "Title", "Tags", "Creator", "Licence", "Manual"])
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("correct tags, comma separated")
        self.correct = QPushButton("Correct tags")
        layout = QVBoxLayout(self)
        for w in (self.search, self.table, self.tags, self.correct):
            layout.addWidget(w)
        self.search.returnPressed.connect(self.refresh)
        self.correct.clicked.connect(self.apply_correction)

    def refresh(self) -> None:
        found = self.editor.search_assets(self.search.text())
        _fill(self.table, [[a.id, a.kind, a.title[:40], ",".join(a.tags)[:50], a.creator or "", a.license or "", "yes" if a.manual else ""] for a in found])

    def apply_correction(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if rows:
            asset_id = self.table.item(rows[0].row(), 0).text()
            self.editor.correct_asset(asset_id, [t.strip() for t in self.tags.text().split(",") if t.strip()])
            self.refresh()


class AudioPanel(QWidget):
    def __init__(self, editor: PlanEditor, changed: Callable[[], None]) -> None:
        super().__init__()
        self.editor, self.changed = editor, changed
        self.table = _table(["Id", "Title", "Moods", "BPM", "Key", "LUFS", "Licence"])
        self.gain = QSlider(Qt.Orientation.Horizontal)
        self.gain.setRange(-30, -6)
        self.gain.setValue(-17)
        self.use = QPushButton("Use selected track")
        self.sfx = QListWidget()
        self.sfx.addItems([f"{name}  ({cat})" for name, cat in editor.sfx_names()])
        layout = QVBoxLayout(self)
        for w in (self.table, QLabel("Music level under the voice (dB)"), self.gain, self.use, QLabel("Sound effects"), self.sfx):
            layout.addWidget(w)
        self.use.clicked.connect(self.apply)

    def refresh(self) -> None:
        _fill(self.table, [[t.id, t.title, ",".join(t.moods), t.bpm, t.key, t.lufs, t.license] for t in self.editor.tracks()])

    def apply(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.editor.set_music(self.table.item(rows[0].row(), 0).text(), float(self.gain.value()))
            self.changed()


class CaptionsPanel(QWidget):
    def __init__(self, editor: PlanEditor, changed: Callable[[], None]) -> None:
        super().__init__()
        self.editor, self.changed = editor, changed
        self.enabled, self.y, self.size, self.words = QCheckBox("Show captions"), QSpinBox(), QSpinBox(), QSpinBox()
        self.y.setRange(0, 1800)
        self.size.setRange(40, 200)
        self.words.setRange(1, 6)
        self.color = QLineEdit()
        self.apply_button = QPushButton("Apply")
        layout = QVBoxLayout(self)
        for label, w in (("", self.enabled), ("Top of captions (px of 1920)", self.y), ("Size", self.size), ("Words per caption", self.words), ("Emphasis colour", self.color), ("", self.apply_button)):
            if label:
                layout.addWidget(QLabel(label))
            layout.addWidget(w)
        layout.addStretch(1)
        self.apply_button.clicked.connect(self.apply)

    def refresh(self) -> None:
        c = self.editor.captions()
        self.enabled.setChecked(c.enabled)
        self.y.setValue(c.y)
        self.size.setValue(c.size)
        self.words.setValue(c.max_words)
        self.color.setText(c.emphasis_color)

    def apply(self) -> None:
        try:
            self.editor.set_captions(enabled=self.enabled.isChecked(), y=self.y.value(), size=self.size.value(), max_words=self.words.value(), emphasis_color=self.color.text())
        except StudioError:
            return
        self.changed()


class ExportPanel(QWidget):
    def __init__(self, editor: PlanEditor, actions: dict[str, Callable[[], None]], changed: Callable[[], None]) -> None:
        super().__init__()
        self.editor, self.changed = editor, changed
        self.versions = QListWidget()
        layout = QVBoxLayout(self)
        for name, fn in actions.items():
            b = QPushButton(name)
            b.clicked.connect(fn)
            layout.addWidget(b)
        snap, revert = QPushButton("Save a version"), QPushButton("Revert to selected version")
        snap.clicked.connect(self.snapshot)
        revert.clicked.connect(self.revert)
        for w in (QLabel("Versions"), self.versions, snap, revert):
            layout.addWidget(w)

    def refresh(self) -> None:
        self.versions.clear()
        if self.editor.model.store is not None:
            for v in self.editor.version_rows():
                self.versions.addItem(f"v{v.number}  {v.at}  {v.label}")

    def snapshot(self) -> None:
        self.editor.snapshot("saved in the studio")
        self.refresh()

    def revert(self) -> None:
        item = self.versions.currentItem()
        if item is not None:
            self.editor.revert(int(item.text().split()[0][1:]))
            self.changed()


class SettingsPanel(QWidget):
    """Render settings of the project and the voice speed."""

    def __init__(self, editor: PlanEditor, changed: Callable[[], None]) -> None:
        super().__init__()
        self.editor, self.changed = editor, changed
        self.quality, self.grade, self.stabilise = QComboBox(), QCheckBox("Colour grade"), QCheckBox("Stabilise the speaker")
        self.quality.addItems(["draft", "looks", "delivery"])
        self.apply_button = QPushButton("Apply")
        layout = QVBoxLayout(self)
        for w in (QLabel("Render quality"), self.quality, self.grade, self.stabilise, self.apply_button):
            layout.addWidget(w)
        layout.addStretch(1)
        self.apply_button.clicked.connect(self.apply)

    def refresh(self) -> None:
        r = self.editor.render_settings()
        self.quality.setCurrentText(r.quality)
        self.grade.setChecked(r.grade)
        self.stabilise.setChecked(r.stabilise)

    def apply(self) -> None:
        try:
            self.editor.set_render_settings(quality=self.quality.currentText(), grade=self.grade.isChecked(), stabilise=self.stabilise.isChecked())
        except StudioError:
            return
        self.changed()


class LearningPanel(QWidget):
    """What the studio learned from decisions; nothing is used until the owner approves it."""

    def __init__(self, profile_factory: Callable[[], object]) -> None:
        super().__init__()
        self.profile_factory = profile_factory
        self.table = _table(["Id", "Subject", "Decision", "Scope", "Seen", "Status"])
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        for text, fn in (("Approve", lambda: self._act("approve")), ("Reject", lambda: self._act("reject")), ("Delete", lambda: self._act("delete"))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        layout.addLayout(row)

    def refresh(self) -> None:
        profile = self.profile_factory()
        _fill(self.table, [[e.id, e.subject, e.decision, e.scope, e.count, e.status] for e in profile.entries])  # type: ignore[attr-defined]

    def _act(self, what: str) -> None:
        rows = self.table.selectionModel().selectedRows()
        if rows:
            getattr(self.profile_factory(), what)(int(self.table.item(rows[0].row(), 0).text()))
            self.refresh()


__all__ = ["CAMERA_ZOOM", "AssetPanel", "AudioPanel", "CaptionsPanel", "CataloguePanel", "ExportPanel", "ScenePanel", "TimelineWidget"]
