"""Settings dialog for managing event folders and application configuration."""

import logging
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QListWidget, QListWidgetItem,
    QFileDialog, QMessageBox, QGroupBox,
    QDialogButtonBox, QTabWidget, QWidget, QFormLayout,
    QSpinBox, QLineEdit,
)
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtGui import QColor, QBrush

from app.models.folder import FolderRepository, WatchedFolder
from app.settings import AppConfig

logger = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    """Settings dialog for managing watched folders and app config."""

    folder_removed = pyqtSignal(int)  # folder_id
    folders_changed = pyqtSignal()

    def __init__(
        self, folder_repo: FolderRepository, config: AppConfig,
        parent=None,
    ):
        super().__init__(parent)
        self.folder_repo = folder_repo
        self.config = config

        self.setWindowTitle("设置")
        self.setMinimumSize(550, 420)
        self._init_ui()
        self._load_data()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Tab widget
        tabs = QTabWidget()

        # --- Events tab ---
        event_tab = QWidget()
        event_layout = QVBoxLayout(event_tab)

        event_header = QLabel(
            "管理事件文件夹\n"
            "每个事件文件夹对应一个照片集合（如旅行、项目等）。"
        )
        event_header.setStyleSheet("color: #666;")
        event_layout.addWidget(event_header)

        self.folder_list = QListWidget()
        self.folder_list.setAlternatingRowColors(True)
        self.folder_list.setMinimumHeight(200)
        event_layout.addWidget(self.folder_list)

        # Folder action buttons
        folder_btn_layout = QHBoxLayout()
        add_btn = QPushButton("📁 添加文件夹")
        add_btn.clicked.connect(self._add_folder)
        remove_btn = QPushButton("🗑️ 移除选中")
        remove_btn.clicked.connect(self._remove_folder)
        folder_btn_layout.addWidget(add_btn)
        folder_btn_layout.addWidget(remove_btn)
        folder_btn_layout.addStretch()
        event_layout.addLayout(folder_btn_layout)

        tabs.addTab(event_tab, "事件文件夹")

        # --- Display tab ---
        display_tab = QWidget()
        display_layout = QFormLayout(display_tab)
        display_layout.setSpacing(10)

        self.thumb_size_spin = QSpinBox()
        self.thumb_size_spin.setRange(80, 320)
        self.thumb_size_spin.setValue(self.config.thumbnail_size)
        self.thumb_size_spin.setSuffix(" px")
        display_layout.addRow("缩略图尺寸:", self.thumb_size_spin)

        self.cache_dir_edit = QLineEdit(self.config.thumbnail_cache_dir)
        cache_browse = QPushButton("浏览...")
        cache_browse.clicked.connect(self._browse_cache_dir)
        cache_row = QHBoxLayout()
        cache_row.addWidget(self.cache_dir_edit)
        cache_row.addWidget(cache_browse)
        display_layout.addRow("缩略图缓存:", cache_row)

        tabs.addTab(display_tab, "显示")

        # --- About tab ---
        about_tab = QWidget()
        about_layout = QVBoxLayout(about_tab)
        about_label = QLabel(
            "<h2>双维度照片管理器</h2>"
            "<p>版本 1.0</p>"
            "<p>📅 <b>时间维度</b>：按拍摄日期以年/月浏览照片</p>"
            "<p>📂 <b>事件维度</b>：按事件文件夹浏览照片</p>"
            "<hr>"
            "<p style='color: #888;'>数据库: 照片索引存储于本地 SQLite</p>"
            "<p style='color: #888;'>照片文件保留在原位置，不会复制</p>"
        )
        about_label.setWordWrap(True)
        about_layout.addWidget(about_label)
        about_layout.addStretch()

        tabs.addTab(about_tab, "关于")

        layout.addWidget(tabs)

        # Dialog buttons
        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _load_data(self) -> None:
        """Populate the folder list from the database."""
        self.folder_list.clear()
        folders = self.folder_repo.find_all()

        for folder in folders:
            item = QListWidgetItem()
            text = (
                f"📁 {folder.event_name}\n"
                f"   📂 {folder.folder_path}\n"
                f"   🏷️ 类型: {folder.event_type}"
            )
            item.setText(text)
            item.setData(Qt.ItemDataRole.UserRole, folder.id)
            # Color indicator
            color = QColor(folder.icon_color)
            item.setForeground(QBrush(color))
            self.folder_list.addItem(item)

    def _add_folder(self) -> None:
        """Add a new event folder."""
        folder_path = QFileDialog.getExistingDirectory(
            self, "选择事件照片文件夹", str(Path.home()),
        )

        if not folder_path:
            return

        # Check for duplicate
        existing = self.folder_repo.find_by_path(folder_path)
        if existing:
            QMessageBox.information(
                self, "已存在",
                f"该文件夹已作为事件导入。",
            )
            return

        # Use folder name as event name
        event_name = Path(folder_path).name

        folder = WatchedFolder(
            folder_path=folder_path,
            event_name=event_name,
        )
        self.folder_repo.add(folder)
        self._load_data()
        self.folders_changed.emit()

    def _remove_folder(self) -> None:
        """Remove the selected event folder."""
        current = self.folder_list.currentItem()
        if not current:
            return

        folder_id = current.data(Qt.ItemDataRole.UserRole)
        folder = self.folder_repo.find_by_id(folder_id)

        if not folder:
            return

        reply = QMessageBox.question(
            self,
            "确认移除",
            f"确定要移除事件 '{folder.event_name}' 吗？\n\n"
            "照片文件不会被删除，但将从索引中移除此事件的"
            "所有照片记录。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.folder_removed.emit(folder_id)
            self.folder_repo.remove(folder_id)
            self._load_data()
            self.folders_changed.emit()

    def _browse_cache_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "选择缩略图缓存目录", self.cache_dir_edit.text(),
        )
        if folder:
            self.cache_dir_edit.setText(folder)

    def _on_accept(self) -> None:
        """Save settings and accept."""
        self.config.thumbnail_size = self.thumb_size_spin.value()
        self.config.thumbnail_cache_dir = self.cache_dir_edit.text()
        self.accept()

    def get_config(self) -> AppConfig:
        return self.config
