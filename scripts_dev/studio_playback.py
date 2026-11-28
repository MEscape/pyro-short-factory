"""Check that the studio's player really decodes the built video (a screenshot cannot show it)."""

import sys
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from pyro_studio.studio.model import StudioModel
from pyro_studio.studio.window import StudioWindow

app = QApplication([])
win = StudioWindow(StudioModel(Path("projects")))
win.show()
names = [win.projects.item(i).text() for i in range(win.projects.count())]
frames: list[tuple[int, int]] = []
win.video.videoSink().videoFrameChanged.connect(
    lambda f: frames.append((f.width(), f.height())) if f.isValid() else None
)
win.projects.setCurrentRow(names.index(sys.argv[1]))
win.player.play()
end = time.time() + 6
while time.time() < end and len(frames) < 5:
    QCoreApplication.processEvents()
print(
    "status:",
    win.player.mediaStatus().name,
    "| error:",
    win.player.error().name,
    "| duration_ms:",
    win.player.duration(),
)
print("frames decoded:", len(frames), "size:", frames[0] if frames else None)
print("playing:", win.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)
