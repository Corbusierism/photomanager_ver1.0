"""Progress dialog shown during photo indexing."""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QProgressBar, QPushButton,
    QHBoxLayout,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer


class IndexProgressDialog(QDialog):
    """Non-modal progress dialog for photo indexing.

    Shows a progress bar and current file being processed.
    Can be cancelled by the user.
    """

    cancelled = pyqtSignal()

    def __init__(self, title: str = "正在索引照片...", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(450)
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint
        )

        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # Status label
        self.status_label = QLabel("正在扫描文件夹...")
        self.status_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(self.status_label)

        # Current file
        self.file_label = QLabel("")
        self.file_label.setStyleSheet("color: #666;")
        self.file_label.setWordWrap(True)
        layout.addWidget(self.file_label)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(0)  # Indeterminate by default
        self.progress_bar.setTextVisible(True)
        layout.addWidget(self.progress_bar)

        # Stats
        self.stats_label = QLabel("")
        self.stats_label.setStyleSheet("color: #888;")
        layout.addWidget(self.stats_label)

        # Cancel button
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self._on_cancel)
        btn_layout.addWidget(self.cancel_btn)

        layout.addLayout(btn_layout)

    def update_progress(
        self, current: int, total: int, message: str = ""
    ) -> None:
        """Update the progress bar and status."""
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)
        self.file_label.setText(message)
        self.stats_label.setText(
            f"已处理: {current} / {total}" if total > 0
            else f"已处理: {current} 个文件"
        )

    def set_status(self, text: str) -> None:
        """Update the status label."""
        self.status_label.setText(text)

    def set_stats(self, new: int, updated: int, deleted: int) -> None:
        """Show final statistics."""
        self.stats_label.setText(
            f"✅ 新增: {new} 张 | 🔄 更新: {updated} 张 | "
            f"🗑️ 移除: {deleted} 张"
        )

    def set_complete(self, new: int, updated: int, deleted: int) -> None:
        """Show completion state."""
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(100)
        self.status_label.setText("索引完成！")
        self.set_stats(new, updated, deleted)
        self.cancel_btn.setText("关闭")
        self.cancel_btn.clicked.disconnect()
        self.cancel_btn.clicked.connect(self.accept)

    def _on_cancel(self) -> None:
        self.cancelled.emit()
        self.status_label.setText("正在取消...")
        self.cancel_btn.setEnabled(False)
