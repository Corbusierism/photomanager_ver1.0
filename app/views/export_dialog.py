"""Export dialog for organizing photos by date into a folder hierarchy."""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QProgressBar, QFileDialog,
    QCheckBox, QGroupBox, QLineEdit, QDialogButtonBox,
)
from PyQt6.QtCore import pyqtSignal, Qt


class ExportDialog(QDialog):
    """Dialog for exporting photos organized by date.

    Folder structure: YYYY / YYYY-MM_MonthName / filename
    Example: 2024/2024-03_March/IMG_001.jpg
    """

    export_requested = pyqtSignal(str, dict)  # dest_path, options

    def __init__(
        self, photo_count: int = 0,
        last_export_path: str = "", parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("按日期导出照片")
        self.setMinimumWidth(520)
        self._photo_count = photo_count
        self._last_export_path = last_export_path
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        # --- Header ---
        header = QLabel(
            f"将 {self._photo_count} 张照片按拍摄日期导出到目标文件夹"
        )
        header.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(header)

        # --- Destination ---
        dest_group = QGroupBox("目标文件夹")
        dest_layout = QHBoxLayout(dest_group)

        self.dest_edit = QLineEdit()
        self.dest_edit.setPlaceholderText("选择导出目标文件夹...")
        if self._last_export_path:
            self.dest_edit.setText(self._last_export_path)
        dest_layout.addWidget(self.dest_edit)

        browse_btn = QPushButton("浏览...")
        browse_btn.clicked.connect(self._browse_dest)
        dest_layout.addWidget(browse_btn)

        layout.addWidget(dest_group)

        # --- Structure preview ---
        preview_group = QGroupBox("文件夹结构预览")
        preview_layout = QVBoxLayout(preview_group)

        preview_label = QLabel(
            "📁 目标文件夹/\n"
            "  ├── 📁 2024/\n"
            "  │   ├── 📁 2024-01_January/\n"
            "  │   │   ├── 🖼️ IMG_0001.jpg\n"
            "  │   │   └── 🖼️ IMG_0002.jpg\n"
            "  │   └── 📁 2024-02_February/\n"
            "  │       └── ...\n"
            "  └── 📁 2023/\n"
            "      └── ...\n\n"
            "照片将按 年/年月_月份名 的结构组织。"
        )
        preview_label.setStyleSheet(
            "background: #F5F5F5; padding: 12px; border-radius: 4px; "
            "font-family: monospace; font-size: 12px;"
        )
        preview_layout.addWidget(preview_label)

        layout.addWidget(preview_group)

        # --- Options ---
        opt_group = QGroupBox("导出选项")
        opt_layout = QVBoxLayout(opt_group)

        self.preserve_name_cb = QCheckBox("保留原始文件名")
        self.preserve_name_cb.setChecked(True)
        opt_layout.addWidget(self.preserve_name_cb)

        self.skip_dup_cb = QCheckBox("跳过重复文件（同名即跳过）")
        self.skip_dup_cb.setChecked(True)
        opt_layout.addWidget(self.skip_dup_cb)

        self.no_exif_cb = QCheckBox(
            "无EXIF日期的照片使用文件修改时间"
        )
        self.no_exif_cb.setChecked(True)
        self.no_exif_cb.setEnabled(False)  # Always on
        opt_layout.addWidget(self.no_exif_cb)

        layout.addWidget(opt_group)

        # --- Progress ---
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("color: #666;")
        self.progress_label.setVisible(False)
        layout.addWidget(self.progress_label)

        # --- Buttons ---
        btn_box = QDialogButtonBox()
        self.start_btn = QPushButton("🚀 开始导出")
        self.start_btn.setStyleSheet(
            "QPushButton { padding: 8px 20px; font-size: 14px; }"
        )
        self.start_btn.clicked.connect(self._on_start)
        self.start_btn.setEnabled(False)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)

        btn_box.addButton(self.start_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        btn_box.addButton(cancel_btn, QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(btn_box)

        # Enable start button when destination is set
        self.dest_edit.textChanged.connect(
            lambda t: self.start_btn.setEnabled(bool(t.strip()))
        )

    def _browse_dest(self) -> None:
        start = self.dest_edit.text() or self._last_export_path or ""
        folder = QFileDialog.getExistingDirectory(
            self, "选择导出目标文件夹", start,
        )
        if folder:
            self.dest_edit.setText(folder)

    def _on_start(self) -> None:
        dest = self.dest_edit.text().strip()
        if not dest:
            return

        options = {
            "preserve_filename": self.preserve_name_cb.isChecked(),
            "skip_duplicates": self.skip_dup_cb.isChecked(),
        }

        self.start_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_label.setVisible(True)

        self.export_requested.emit(dest, options)

    def update_progress(
        self, current: int, total: int, current_file: str
    ) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)
        self.progress_label.setText(
            f"正在复制 ({current}/{total}): {current_file}"
        )

    def set_complete(self, copied: int, skipped: int, errors: int) -> None:
        self.progress_bar.setValue(self.progress_bar.maximum())
        if errors == 0:
            self.progress_label.setText(
                f"✅ 导出完成！已复制 {copied} 张，跳过 {skipped} 张。"
            )
        else:
            self.progress_label.setText(
                f"⚠️ 导出完成。已复制 {copied} 张，跳过 {skipped} 张，"
                f"错误 {errors} 张。"
            )
        self.start_btn.setText("完成")
        self.start_btn.setEnabled(True)
        self.start_btn.clicked.disconnect()
        self.start_btn.clicked.connect(self.accept)
