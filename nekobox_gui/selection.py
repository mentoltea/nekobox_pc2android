from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from pc2android import field, ordered_profile_ids


class ProfileSelection(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        controls = QHBoxLayout()
        for title, state in (
            ("Выбрать все", Qt.CheckState.Checked),
            ("Снять все", Qt.CheckState.Unchecked),
        ):
            button = QPushButton(title)
            button.clicked.connect(lambda _checked=False, state=state: self.set_all(state))
            controls.addWidget(button)
        controls.addStretch()
        self.summary = QLabel()
        self.summary.setProperty("muted", True)
        controls.addWidget(self.summary)
        layout.addLayout(controls)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(22)
        self.tree.setAccessibleName("Группы и подключения")
        self.tree.itemChanged.connect(self.update_summary)
        layout.addWidget(self.tree, 1)
        self.changed.connect(self.update_summary)

    def load(self, settings):
        groups, grouped, _ = settings
        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            for group_id, (name, members) in groups.items():
                group = QTreeWidgetItem(self.tree, [name or f"Group {group_id}"])
                group.setData(0, Qt.ItemDataRole.UserRole, group_id)
                entries = grouped[group_id]
                for profile_id in ordered_profile_ids(entries, members):
                    path, entity, bean = entries[profile_id]
                    name = field(bean, "name", field(entity, "name", ""))
                    profile = QTreeWidgetItem(group, [name or f"Profile {path.stem}"])
                    profile.setData(0, Qt.ItemDataRole.UserRole, profile_id)
                    profile.setCheckState(0, Qt.CheckState.Checked)
                if group.childCount():
                    group.setFlags(group.flags() | Qt.ItemFlag.ItemIsAutoTristate)
                group.setCheckState(0, Qt.CheckState.Checked)
        finally:
            self.tree.blockSignals(False)
        self.changed.emit()

    def groups(self):
        return (self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount()))

    def set_all(self, state):
        self.tree.blockSignals(True)
        try:
            for group in self.groups():
                group.setCheckState(0, state)
        finally:
            self.tree.blockSignals(False)
        self.changed.emit()

    def selected_profiles(self):
        selection = {}
        for group in self.groups():
            if group.checkState(0) == Qt.CheckState.Unchecked:
                continue
            children = (group.child(index) for index in range(group.childCount()))
            selection[group.data(0, Qt.ItemDataRole.UserRole)] = {
                item.data(0, Qt.ItemDataRole.UserRole) for item in children
                if item.checkState(0) == Qt.CheckState.Checked
            }
        return selection

    def update_summary(self):
        selection = self.selected_profiles()
        count = sum(map(len, selection.values()))
        self.summary.setText(f"Групп: {len(selection)}   ·   Подключений: {count}")
