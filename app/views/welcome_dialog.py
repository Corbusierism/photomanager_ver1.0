"""First-run welcome dialog for selecting initial event folders."""

from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QListWidget, QListWidgetItem,
    QFileDialog, QDialogButtonBox, QMessageBox,
)
from PyQt6.QtCore import pyqtSignal, Qt


class WelcomeDialog(QDialog):
    """Welcome dialog shown on first run.

    Guides the user to add their first event photo folder.
    """

    folder_selected = pyqtSignal(str, str)  # folder_path, event_name

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome - Photo Manager")
        self.setMinimumSize(500, 400)
        self._selected_folders: list[tuple[str, str]] = []
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        welcome_label = QLabel(
            "<h1>Photo Manager</h1>"
            "<h2>Dual-Dimension Photo Organizer</h2>"
        )
        welcome_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(welcome_label)

        intro_label = QLabel(
            "<p>Organize your photos in <b>two dimensions</b>:</p>"
            "<ul>"
            "<li><b>Time</b> - Browse by shooting date (Year/Month)</li>"
            "<li><b>Event</b> - Browse by event folder (trip, research, etc.)</li>"
            "</ul>"
            "<p><b>Getting started:</b> Add your first photo folder below.</p>"
            "<p style='color: #888;'>"
            "Each folder becomes an event. Photos are NOT copied."
            "</p>"
        )
        intro_label.setWordWrap(True)
        layout.addWidget(intro_label)

        self.folder_list = QListWidget()
        self.folder_list.setMinimumHeight(100)
        self.folder_list.setAlternatingRowColors(True)
        layout.addWidget(self.folder_list)

        add_layout = QHBoxLayout()
        add_btn = QPushButton("Add Photo Folder")
        add_btn.setStyleSheet("padding: 10px 20px; font-size: 14px;")
        add_btn.clicked.connect(self._add_folder)
        add_layout.addWidget(add_btn)
        add_layout.addStretch()
        layout.addLayout(add_layout)

        btn_box = QDialogButtonBox()
        self.start_btn = QPushButton("Start Using")
        self.start_btn.setStyleSheet(
            "padding: 8px 16px; font-size: 14px; font-weight: bold;"
        )
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._on_start)

        skip_btn = QPushButton("Skip, add later")
        skip_btn.clicked.connect(self.accept)

        btn_box.addButton(
            self.start_btn, QDialogButtonBox.ButtonRole.AcceptRole
        )
        btn_box.addButton(
            skip_btn, QDialogButtonBox.ButtonRole.RejectRole
        )
        layout.addWidget(btn_box)

    def _add_folder(self) -> None:
        folder_path = QFileDialog.getExistingDirectory(
            self, "Select Photo Folder", str(Path.home()),
        )
        if not folder_path:
            return

        event_name = Path(folder_path).name
        item = QListWidgetItem()
        item.setText(f"{event_name}\n  {folder_path}")
        item.setData(
            Qt.ItemDataRole.UserRole, (folder_path, event_name)
        )
        self.folder_list.addItem(item)
        self._selected_folders.append((folder_path, event_name))
        self.start_btn.setEnabled(True)

    def _on_start(self) -> None:
        if not self._selected_folders:
            reply = QMessageBox.question(
                self,
                "No folders added",
                "You have not added any photo folders yet. Skip for now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.accept()
            return

        for folder_path, event_name in self._selected_folders:
            self.folder_selected.emit(folder_path, event_name)
        self.accept()
