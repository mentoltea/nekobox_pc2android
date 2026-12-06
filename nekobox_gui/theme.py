STYLESHEET = """
QWidget {
    font-family: "Segoe UI";
    font-size: 10pt;
    color: #17243b;
}
QWidget#wizard, QWidget#content { background: #f5f7fb; }
QWidget#sidebar { background: #14213a; border-radius: 14px; }
QLabel#brand { color: #ffffff; font-size: 18pt; font-weight: 700; }
QLabel#direction { color: #c4d2ec; }
QLabel[step="true"] { color: #c4d2ec; padding: 10px 12px; }
QLabel[active="true"] {
    color: #ffffff;
    background: #2c4770;
    border-radius: 8px;
    font-weight: 600;
}
QLabel[title="true"] { font-size: 21pt; font-weight: 700; }
QLabel[muted="true"] { color: #4b5c77; }
QPushButton, QLineEdit, QTreeWidget, QPlainTextEdit {
    background: #ffffff;
    border: 1px solid #cbd4e4;
    border-radius: 8px;
}
QLineEdit { padding: 9px 10px; selection-background-color: #2358b9; }
QPushButton { padding: 8px 14px; font-weight: 600; }
QPushButton:hover { background: #eaf0fb; }
QPushButton:focus, QLineEdit:focus, QTreeWidget:focus, QPlainTextEdit:focus {
    border-color: #2358b9;
}
QPushButton:disabled { color: #64748b; background: #edf1f7; }
QPushButton[primary="true"] { background: #2358b9; border-color: #2358b9; color: white; }
QPushButton[primary="true"]:hover { background: #1b4799; }
QPushButton[primary="true"]:focus { border-color: #14213a; }
QTreeWidget { padding: 6px; outline: 0; }
QTreeWidget::item { min-height: 31px; border-radius: 5px; }
QTreeWidget::item:hover { background: #eaf0fb; }
QTreeWidget::item:selected { background: #dce8fc; color: #17243b; }
QPlainTextEdit#preview { font-family: "Consolas"; padding: 8px; selection-background-color: #2358b9; }
"""
