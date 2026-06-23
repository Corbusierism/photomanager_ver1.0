"""Main application window with dual-dimension sidebar and photo grid."""

from PyQt6.QtWidgets import (
    QMainWindow, QMenuBar, QToolBar, QStatusBar,
    QSplitter, QTabWidget, QWidget, QLabel,
    QLineEdit, QMessageBox,
)
from PyQt6.QtCore import Qt, QSize, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence, QIcon

from app.views.time_browser import TimeBrowserWidget
from app.views.event_browser import EventBrowserWidget
from app.views.photo_grid import PhotoGridView


class MainWindow(QMainWindow):
    """Application main window.

    Layout:
    - Vertical splitter between left sidebar and center panel
    - Left sidebar: QTabWidget with TimeBrowser and EventBrowser tabs
    - Center panel: PhotoGridView (thumbnail grid)
    - Menu bar, toolbar, status bar
    """

    # Signals for the controller
    time_node_selected = pyqtSignal(int, int)  # year, month (0=all)
    event_node_selected = pyqtSignal(int)       # watched_folder_id
    export_requested = pyqtSignal()
    import_requested = pyqtSignal()
    refresh_requested = pyqtSignal()
    search_requested = pyqtSignal(str)          # search text
    dimension_changed = pyqtSignal(str)         # "time" or "event"

    def __init__(self, controller=None, parent=None):
        super().__init__(parent)
        self.controller = controller
        self._init_ui()

    def _init_ui(self) -> None:
        self.setWindowTitle("Photo Manager - 双维度照片管理器")
        self.setMinimumSize(QSize(1024, 680))
        self.resize(1200, 800)

        self._create_menu_bar()
        self._create_toolbar()
        self._create_status_bar()
        self._create_central_layout()

    def _create_menu_bar(self) -> None:
        mb = self.menuBar()

        # File menu
        file_menu = mb.addMenu("&文件 (File)")
        file_menu.addAction(
            "&导入事件文件夹... (Import Event Folder)",
            self._on_import,
            QKeySequence("Ctrl+I"),
        )
        file_menu.addAction(
            "&按日期导出... (Export by Date)",
            self._on_export,
            QKeySequence("Ctrl+E"),
        )
        file_menu.addSeparator()
        file_menu.addAction(
            "退&出 (Exit)",
            self.close,
            QKeySequence("Ctrl+Q"),
        )

        # View menu
        view_menu = mb.addMenu("&视图 (View)")
        view_menu.addAction(
            "&刷新索引 (Refresh)",
            self._on_refresh,
            QKeySequence("F5"),
        )
        view_menu.addAction(
            "&设置... (Settings)",
            self._on_settings,
        )

        # Tools menu
        tools_menu = mb.addMenu("&工具 (Tools)")
        tools_menu.addAction(
            "重新索引全部照片 (Re-index All)",
            self._on_reindex_all,
        )

        # Help menu
        help_menu = mb.addMenu("&帮助 (Help)")
        help_menu.addAction(
            "&关于 (About)",
            self._on_about,
        )

    def _create_toolbar(self) -> None:
        tb = self.addToolBar("主工具栏")
        tb.setIconSize(QSize(24, 24))
        tb.setMovable(False)

        tb.addAction("📁 导入事件", self._on_import)
        tb.addAction("🔄 刷新", self._on_refresh)
        tb.addAction("📤 导出", self._on_export)
        tb.addSeparator()

        # Search box
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("搜索照片...")
        self.search_box.setMaximumWidth(200)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.returnPressed.connect(self._on_search)
        tb.addWidget(self.search_box)

        # Add stretch to push remaining items to the right
        spacer = QWidget()
        spacer.setMinimumWidth(20)
        tb.addWidget(spacer)

    def _create_status_bar(self) -> None:
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel("就绪 (Ready)")
        self.status_bar.addWidget(self.status_label)

        self.photo_count_label = QLabel("")
        self.status_bar.addPermanentWidget(self.photo_count_label)

    def _create_central_layout(self) -> None:
        # Left sidebar: tab widget for switching time/event dimensions
        self.sidebar_tabs = QTabWidget()
        self.sidebar_tabs.setMaximumWidth(300)

        self.time_browser = TimeBrowserWidget()
        self.event_browser = EventBrowserWidget()

        self.sidebar_tabs.addTab(self.time_browser, "📅 按日期")
        self.sidebar_tabs.addTab(self.event_browser, "📂 按事件")

        # Center: photo grid
        self.photo_grid = PhotoGridView()

        # Splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.sidebar_tabs)
        self.splitter.addWidget(self.photo_grid)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([260, 940])

        self.setCentralWidget(self.splitter)

    # ------------------------------------------------------------------
    # Public API for controller
    # ------------------------------------------------------------------

    def set_time_tree_data(self, years: list[dict]) -> None:
        """Populate the time tree.

        Args:
            years: List of {year, count, months: [{month, count}]}.
        """
        self.time_browser.populate(years)

    def set_event_tree_data(self, events: list[dict]) -> None:
        """Populate the event tree.

        Args:
            events: List of {id, event_name, event_type, icon_color, count}.
        """
        self.event_browser.populate(events)

    def set_photos(self, photos: list) -> None:
        """Display photos in the grid."""
        self.photo_grid.set_photos(photos)
        count = len(photos)
        self.photo_count_label.setText(f"显示 {count} 张照片")

    def update_status(self, text: str) -> None:
        self.status_label.setText(text)

    def get_selected_photo_ids(self) -> list[int]:
        """Get list of currently selected photo IDs."""
        return self.photo_grid.get_selected_ids()

    def get_current_dimension(self) -> str:
        """Return 'time' or 'event' based on active tab."""
        return "time" if self.sidebar_tabs.currentIndex() == 0 else "event"

    # ------------------------------------------------------------------
    # Internal slots
    # ------------------------------------------------------------------

    def _on_import(self) -> None:
        self.import_requested.emit()

    def _on_export(self) -> None:
        self.export_requested.emit()

    def _on_refresh(self) -> None:
        self.refresh_requested.emit()

    def _on_settings(self) -> None:
        if self.controller:
            self.controller.show_settings_dialog()

    def _on_reindex_all(self) -> None:
        if self.controller:
            reply = QMessageBox.question(
                self,
                "确认重新索引",
                "将重新扫描所有事件文件夹并更新索引。\n这可能需要一些时间。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.controller.reindex_all()

    def _on_search(self) -> None:
        text = self.search_box.text().strip()
        if text:
            self.search_requested.emit(text)

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            "关于 Photo Manager",
            "双维度照片管理器 v1.0\n\n"
            "📅 时间维度：按拍摄日期以年/月浏览照片\n"
            "📂 事件维度：按事件文件夹浏览照片\n\n"
            "以拍摄时间为经，以事件为纬，双维度管理你的照片。",
        )
