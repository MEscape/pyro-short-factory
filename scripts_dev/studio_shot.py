"""Screenshot of the studio with a real project, for checking the layout by eye."""

import sys
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from pyro_studio.studio.model import StudioModel
from pyro_studio.studio.window import StudioWindow

app = QApplication([])
win = StudioWindow(StudioModel(Path("projects")))
win.show()
names = [win.projects.item(i).text() for i in range(win.projects.count())]
win.projects.setCurrentRow(names.index(sys.argv[1]))
for tab, out in ((0, "story"), (1, "graphics"), (3, "quality")):
    win.tabs.setCurrentIndex(tab)
    end = time.time() + 1.5
    while time.time() < end:
        QCoreApplication.processEvents()
    win.grab().save(f"references/derived/studio_{out}.png")
