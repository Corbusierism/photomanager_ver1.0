"""Event folder tree browser for the event dimension."""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QLabel, QMenu,
)
from PyQt6.QtCore import pyqtSignal, Qt, QPoint
from PyQt6.QtGui import QColor, QBrush, QAction

EVENT_TYPE_ICONS = {
    "trip": "✈️",
    "research": "🔬",
    "family": "👨‍👩‍👧‍👦",
    "general": "📁",
}


class EventBrowserWidget(QWidget):
    """Event folder tree for the event dimension.

    Tree structure:
    - ✈️ 冰岛旅行 2024  (243 photos)
    - 🔬 实验室研究项目  (87 photos)
    - 👨‍👩‍👧‍👦 家庭聚会  (156 photos)

    Clicking an event shows all photos in that event folder.
    Right-click opens context menu (rename, remove event).
    """

    node_selected = pyqtSignal(int)   # watched_folder_id
    event_remove_requested = pyqtSignal(int)  # folder_id
    event_rename_requested = pyqtSignal(int)  # folder_id

    def __init__(self, parent=None):
        super().__init__(parent)

        self._header_label = QLabel("按事件浏览")
        self._header_label.setStyleSheet(
            "font-weight: bold; padding: 6px; color: #555;"
        )

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(8)
        self.tree.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header_label)
        layout.addWidget(self.tree)
        self.setLayout(layout)

    def populate(self, events: list[dict]) -> None:
        """Populate the event tree.

        Args:
            events: [{id, event_name, event_type, icon_color, count}]
        """
        self.tree.clear()

        if not events:
            empty_item = QTreeWidgetItem(self.tree)
            empty_item.setText(0, "暂无事件文件夹\n\n点击 '导入事件' 添加")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            return

        for ev in sorted(events, key=lambda x: x["event_name"]):
            icon = EVENT_TYPE_ICONS.get(ev.get("event_type", "general"), "📁")
            item = QTreeWidgetItem(self.tree)
            item.setText(
                0,
                f"{icon} {ev['event_name']}  ({ev.get('count', 0)} 张)",
            )
            item.setData(0, Qt.ItemDataRole.UserRole, ev["id"])
            # Apply color
            color = QColor(ev.get("icon_color", "#4A90D9"))
            item.setForeground(0, QBrush(color))
            item.setToolTip(0, ev.get("event_name", ""))

    def _on_item_clicked(
        self, item: QTreeWidgetItem, column: int
    ) -> None:
        event_id = item.data(0, Qt.ItemDataRole.UserRole)
        if event_id is not None:
            self.node_selected.emit(event_id)

    def _on_context_menu(self, pos: QPoint) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return

        event_id = item.data(0, Qt.ItemDataRole.UserRole)
        if event_id is None:
            return

        menu = QMenu(self)

        rename_action = menu.addAction("✏️ 重命名事件")
        menu.addSeparator()
        remove_action = menu.addAction("🗑️ 移除此事件")

        action = menu.exec(self.tree.viewport().mapToGlobal(pos))

        if action == rename_action:
            self.event_rename_requested.emit(event_id)
        elif action == remove_action:
            self.event_remove_requested.emit(event_id)
