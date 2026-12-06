import sys

from PySide6.QtWidgets import QApplication

from nekobox_gui.theme import STYLESHEET
from nekobox_gui.wizard import Wizard


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("NekoBox Backup")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    window = Wizard()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
