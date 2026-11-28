"""Start the studio: `python -m pyro_studio.studio [projects folder]`."""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from pyro_studio.studio.model import StudioModel
from pyro_studio.studio.window import StudioWindow


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path("projects")
    app = QApplication(sys.argv[:1])
    window = StudioWindow(StudioModel(root))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
