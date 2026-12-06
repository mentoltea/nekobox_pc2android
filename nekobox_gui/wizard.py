import json
import struct
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from pc2android import build_backup, load_backup, load_pc_settings, write_backup

from .selection import ProfileSelection


JSON_FILTER = "JSON (*.json);;Все файлы (*)"


class Wizard(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("wizard")
        self.setWindowTitle("NekoBox Backup")
        self.resize(940, 600)
        self.setMinimumSize(720, 440)
        self.source_path = None
        self.settings = None
        self.backup = None
        self.preview_text = ""

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(0)
        layout.addWidget(self.create_sidebar())
        content = QWidget()
        content.setObjectName("content")
        body = QVBoxLayout(content)
        body.setContentsMargins(28, 12, 12, 4)
        body.setSpacing(18)
        layout.addWidget(content, 1)

        self.pages = QStackedWidget()
        self.create_pages()
        body.addWidget(self.pages, 1)

        navigation = QHBoxLayout()
        self.back = QPushButton("Назад")
        self.back.clicked.connect(lambda: self.show_step(self.pages.currentIndex() - 1))
        self.forward = QPushButton("Далее")
        self.forward.setProperty("primary", True)
        self.forward.clicked.connect(self.advance)
        navigation.addWidget(self.back)
        navigation.addStretch()
        navigation.addWidget(self.forward)
        body.addLayout(navigation)
        self.show_step(0)

    def create_sidebar(self):
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(190)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 14)
        brand = QLabel("NekoBox")
        brand.setObjectName("brand")
        direction = QLabel("ПК → Android")
        direction.setObjectName("direction")
        layout.addWidget(brand)
        layout.addWidget(direction)
        layout.addSpacing(24)
        self.steps = []
        for title in ("Папка NekoBox", "Подключения", "Шаблон", "Готовый бэкап"):
            label = QLabel(title)
            label.setProperty("step", True)
            self.steps.append(label)
            layout.addWidget(label)
        layout.addStretch()
        return sidebar

    def add_page(self, title, description=None):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        heading = QLabel(title)
        heading.setProperty("title", True)
        layout.addWidget(heading)
        if description:
            hint = QLabel(description)
            hint.setWordWrap(True)
            hint.setProperty("muted", True)
            layout.addWidget(hint)
        self.pages.addWidget(page)
        return layout

    def create_pages(self):
        source = self.add_page("Папка NekoBox для ПК", "Укажите корневую папку NekoBox или её подпапку settings.")
        self.source = self.path_field(source, "Путь к папке", self.choose_source)
        source.addStretch()

        selection = self.add_page("Группы и подключения", "Раскройте группу, чтобы выбрать отдельные подключения.")
        self.selection = ProfileSelection()
        selection.addWidget(self.selection, 1)

        template = self.add_page(
            "Шаблон Android-бэкапа",
            "Выберите JSON-бэкап, чтобы взять из него правила маршрутизации и настройки Android. "
            "Для переноса только групп и подключений оставьте поле пустым.",
        )
        self.template = self.path_field(template, "Путь к JSON (необязательно)", self.choose_template)
        template.addStretch()

        preview = self.add_page("Готовый бэкап")
        row = QHBoxLayout()
        row.setSpacing(12)
        self.preview = QPlainTextEdit()
        self.preview.setObjectName("preview")
        self.preview.setAccessibleName("JSON бэкапа")
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        row.addWidget(self.preview, 1)
        actions = QVBoxLayout()
        save = QPushButton("Сохранить…")
        save.setProperty("primary", True)
        save.clicked.connect(self.save)
        copy = QPushButton("Копировать")
        copy.clicked.connect(self.copy)
        actions.addWidget(save)
        actions.addWidget(copy)
        actions.addStretch()
        row.addLayout(actions)
        preview.addLayout(row, 1)
        self.status = QLabel()
        self.status.setProperty("muted", True)
        preview.addWidget(self.status)

    def path_field(self, layout, placeholder, browse):
        row = QHBoxLayout()
        entry = QLineEdit()
        entry.setPlaceholderText(placeholder)
        entry.setAccessibleName(placeholder)
        entry.setClearButtonEnabled(True)
        entry.returnPressed.connect(self.advance)
        button = QPushButton("Обзор…")
        button.clicked.connect(browse)
        row.addWidget(entry, 1)
        row.addWidget(button)
        layout.addLayout(row)
        return entry

    def choose_source(self):
        path = QFileDialog.getExistingDirectory(self, "Папка NekoBox или settings", self.source.text())
        if path:
            self.source.setText(path)

    def choose_template(self):
        path, _ = QFileDialog.getOpenFileName(self, "Шаблон Android-бэкапа", self.template.text(), JSON_FILTER)
        if path:
            self.template.setText(path)

    def show_step(self, step):
        self.pages.setCurrentIndex(step)
        for index, label in enumerate(self.steps):
            label.setProperty("active", index == step)
            label.style().unpolish(label)
            label.style().polish(label)
        self.back.setEnabled(step > 0)
        self.forward.setVisible(step < 3)
        (self.source, self.selection.tree, self.template, self.preview)[step].setFocus()

    def advance(self):
        step = self.pages.currentIndex()
        if step == 3:
            return
        try:
            if step == 0:
                self.load_source()
            elif step == 2:
                self.generate()
        except (OSError, ValueError, TypeError, struct.error) as error:
            QMessageBox.warning(self, "Проверьте входные данные", str(error))
            return
        self.show_step(step + 1)

    def load_source(self):
        value = self.source.text().strip()
        if not value:
            raise ValueError("Укажите папку NekoBox или settings.")
        path = Path(value).expanduser().resolve()
        if path != self.source_path:
            settings = load_pc_settings(path)
            self.selection.load(settings)
            self.settings = settings
            self.source_path = path

    def generate(self):
        value = self.template.text().strip()
        template = load_backup(Path(value).expanduser()) if value else None
        self.backup = build_backup(self.settings, template, self.selection.selected_profiles())
        self.preview_text = json.dumps(self.backup, ensure_ascii=False, indent=2) + "\n"
        self.preview.setPlainText(self.preview_text)
        self.status.setText(f"Групп: {len(self.backup['groups'])}   ·   Подключений: {len(self.backup['profiles'])}")

    def copy(self):
        QApplication.clipboard().setText(self.preview_text)
        self.status.setText("JSON скопирован.")

    def save(self):
        dialog = QFileDialog(self, "Сохранить бэкап NekoBox")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setFileMode(QFileDialog.FileMode.AnyFile)
        dialog.setNameFilter(JSON_FILTER)
        dialog.setDefaultSuffix("json")
        dialog.selectFile("backup-android.json")
        if dialog.exec():
            output = Path(dialog.selectedFiles()[0])
            try:
                write_backup(output, self.backup)
            except OSError as error:
                QMessageBox.warning(self, "Не удалось сохранить файл", str(error))
            else:
                self.status.setText(f"Сохранено в {output.name}")
