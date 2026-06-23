"""Central controller orchestrating models and views."""

import logging
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSlot, QTimer
from PyQt6.QtWidgets import (
    QFileDialog, QMessageBox, QInputDialog, QApplication,
)

from app.models.database import DatabaseManager
from app.models.photo import Photo, PhotoRepository
from app.models.folder import FolderRepository, WatchedFolder
from app.models.indexer import PhotoIndexer
from app.utils.thumbnailer import Thumbnailer
from app.utils.workers import ScanWorker, ThumbnailWorker, ExportWorker
from app.settings import ConfigManager, AppConfig
from app.constants import (
    DATA_DIR, DEFAULT_DB_PATH, DEFAULT_THUMBNAIL_DIR, MONTH_NAMES,
)

logger = logging.getLogger(__name__)


class AppController(QObject):
    """Central controller — wires together all models and views.

    Responsibilities:
    - Application lifecycle (startup, shutdown)
    - Coordinate model operations on background threads
    - Route user actions from views to appropriate model methods
    - Update views with model results
    - Manage the current browse context (time vs event dimension)
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        # Load config
        self.config_mgr = ConfigManager()
        self.config: AppConfig = self.config_mgr.load()

        # Initialize database
        db_path = Path(self.config.database_path)
        self.db = DatabaseManager(db_path)
        self.db.initialize()

        # Repositories
        self.photo_repo = PhotoRepository(self.db)
        self.folder_repo = FolderRepository(self.db)

        # Services
        self.indexer = PhotoIndexer(self.db)
        self.thumbnailer = Thumbnailer(
            Path(self.config.thumbnail_cache_dir)
        )

        # State
        self._current_dimension = "time"
        self._current_filter: dict = {}
        self._current_photos: list[Photo] = []
        self._threads: list[QThread] = []
        self._thumbnail_queue: list[dict] = []

        # Create UI (deferred until startup to avoid import issues)
        self.main_window = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def startup(self) -> None:
        """Initialize UI, connect signals, and show the main window."""
        from app.views.main_window import MainWindow

        self.main_window = MainWindow(controller=self)
        self._connect_signals()
        self._restore_window_state()

        # Check if first run
        if self.folder_repo.get_folder_count() == 0:
            self._show_welcome()
        else:
            self._refresh_all_views()
            # Start background indexing after a short delay
            QTimer.singleShot(500, self._start_background_index)

        self.main_window.show()

    def shutdown(self) -> None:
        """Save state and clean up."""
        # Save window state
        if self.main_window:
            self.config.window_width = self.main_window.width()
            self.config.window_height = self.main_window.height()
            self.config.window_x = self.main_window.x()
            self.config.window_y = self.main_window.y()
            self.config.last_browse_dimension = (
                self.main_window.get_current_dimension()
            )

        self.config_mgr.save()

        # Stop background threads
        for thread in self._threads:
            if thread.isRunning():
                thread.quit()
                thread.wait(3000)

        logger.info("Application shutdown complete")

    def _connect_signals(self) -> None:
        """Connect main window signals to controller slots."""
        mw = self.main_window

        # Import/export/refresh
        mw.import_requested.connect(self.on_import_folder)
        mw.export_requested.connect(self.on_export)
        mw.refresh_requested.connect(self.on_refresh)

        # Tree node selection
        mw.time_browser.node_selected.connect(self.on_time_node_selected)
        mw.event_browser.node_selected.connect(
            self.on_event_node_selected
        )
        mw.event_browser.event_remove_requested.connect(
            self.on_remove_event
        )
        mw.event_browser.event_rename_requested.connect(
            self.on_rename_event
        )

        # Photo grid
        mw.photo_grid.photo_double_clicked.connect(self.open_viewer)

        # Tab switch
        mw.sidebar_tabs.currentChanged.connect(self._on_tab_changed)

    def _restore_window_state(self) -> None:
        """Restore window size and position from config."""
        mw = self.main_window
        if self.config.window_width and self.config.window_height:
            mw.resize(self.config.window_width, self.config.window_height)
        if self.config.window_x is not None and self.config.window_y is not None:
            mw.move(self.config.window_x, self.config.window_y)

        # Restore last browse dimension
        if self.config.last_browse_dimension == "event":
            mw.sidebar_tabs.setCurrentIndex(1)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------

    @pyqtSlot()
    def on_import_folder(self) -> None:
        """Open folder picker and add a new event folder."""
        start_path = self.config.last_import_path or str(Path.home())
        folder_path = QFileDialog.getExistingDirectory(
            self.main_window,
            "选择事件照片文件夹",
            start_path,
        )

        if not folder_path:
            return

        # Save last path
        self.config.last_import_path = folder_path

        # Check for duplicate
        existing = self.folder_repo.find_by_path(folder_path)
        if existing:
            QMessageBox.information(
                self.main_window,
                "已存在",
                f"该文件夹已作为事件 '{existing.event_name}' 导入。",
            )
            return

        # Ask for event name
        default_name = Path(folder_path).name
        event_name, ok = QInputDialog.getText(
            self.main_window,
            "事件名称",
            "请为此事件文件夹命名：",
            text=default_name,
        )
        if not ok or not event_name.strip():
            return

        event_name = event_name.strip()

        # Ask for event type
        event_types = ["通用", "旅行", "调研", "家庭"]
        type_keys = ["general", "trip", "research", "family"]
        type_idx = 0  # Default: 通用

        type_name, ok = QInputDialog.getItem(
            self.main_window,
            "事件类型",
            "选择事件类型：",
            event_types,
            current=0,
            editable=False,
        )
        if ok and type_name:
            type_idx = event_types.index(type_name)

        # Create watched folder
        folder = WatchedFolder(
            folder_path=folder_path,
            event_name=event_name,
            event_type=type_keys[type_idx],
        )
        folder_id = self.folder_repo.add(folder)

        self.main_window.update_status(
            f"正在索引 '{event_name}' ..."
        )

        # Start background scan
        self._run_scan(folder_id, folder_path)

        # Refresh event tree immediately
        self._refresh_event_tree()

    @pyqtSlot()
    def on_export(self) -> None:
        """Open export dialog for time-based folder export."""
        from app.views.export_dialog import ExportDialog

        # Determine which photos to export
        photo_ids = self.main_window.get_selected_photo_ids()
        if not photo_ids:
            # If nothing selected, export all currently displayed
            photo_ids = self.main_window.photo_grid.get_photo_ids()

        if not photo_ids:
            QMessageBox.information(
                self.main_window,
                "无可导出照片",
                "当前没有可导出的照片。请先导入事件文件夹。",
            )
            return

        dialog = ExportDialog(
            photo_count=len(photo_ids),
            last_export_path=self.config.last_export_path,
            parent=self.main_window,
        )
        dialog.export_requested.connect(
            lambda dest, opts: self._start_export(dest, photo_ids, opts)
        )
        dialog.exec()

    def _start_export(
        self, dest_path: str, photo_ids: list, options: dict
    ) -> None:
        """Run export on a background thread."""
        self.config.last_export_path = dest_path

        thread = QThread()
        self._threads.append(thread)

        worker = ExportWorker(self.photo_repo)
        worker.moveToThread(thread)

        # Connect signals
        def on_complete(copied, skipped, errors):
            self.main_window.update_status(
                f"导出完成：{copied} 张已复制, {skipped} 张已跳过, "
                f"{errors} 张出错"
            )
            QMessageBox.information(
                self.main_window,
                "导出完成",
                f"照片已按日期组织到目标文件夹：\n{dest_path}\n\n"
                f"✅ 已复制: {copied} 张\n"
                f"⏭️ 已跳过: {skipped} 张\n"
                f"❌ 错误: {errors} 张",
            )
            thread.quit()

        worker.export_complete.connect(on_complete)
        worker.export_error.connect(
            lambda e: logger.error("Export error: %s", e)
        )
        thread.started.connect(
            lambda: worker.run_export(dest_path, photo_ids, options)
        )

        # Clean up thread when done
        thread.finished.connect(lambda: self._threads.remove(thread))
        thread.finished.connect(thread.deleteLater)
        worker.export_complete.connect(thread.quit)

        thread.start()

    @pyqtSlot()
    def on_refresh(self) -> None:
        """Refresh all views and optionally re-scan."""
        self._refresh_all_views()
        QTimer.singleShot(200, self._start_background_index)

    # ------------------------------------------------------------------
    # Browse handlers
    # ------------------------------------------------------------------

    @pyqtSlot(int, int)
    def on_time_node_selected(self, year: int, month: int) -> None:
        """Handle time tree node selection."""
        self._current_dimension = "time"
        self._current_filter = {"year": year, "month": month}

        if month == 0:
            photos = self.photo_repo.find_by_year(year)
            label = f"{year} 年 - 全部照片"
        else:
            photos = self.photo_repo.find_by_year_month(year, month)
            label = f"{year} 年 {MONTH_NAMES[month-1]}"

        self._current_photos = photos
        self.main_window.set_photos(photos)
        self.main_window.update_status(
            f"{label} — {len(photos)} 张照片"
        )

    @pyqtSlot(int)
    def on_event_node_selected(self, event_id: int) -> None:
        """Handle event tree node selection."""
        self._current_dimension = "event"
        self._current_filter = {"event_id": event_id}

        folder = self.folder_repo.find_by_id(event_id)
        photos = self.photo_repo.find_by_event(event_id)

        self._current_photos = photos
        self.main_window.set_photos(photos)

        event_name = folder.event_name if folder else "事件"
        self.main_window.update_status(
            f"{event_name} — {len(photos)} 张照片"
        )

    @pyqtSlot(int)
    def on_remove_event(self, folder_id: int) -> None:
        """Remove an event folder from the index."""
        folder = self.folder_repo.find_by_id(folder_id)
        if not folder:
            return

        reply = QMessageBox.question(
            self.main_window,
            "确认移除",
            f"确定要移除事件 '{folder.event_name}' 吗？\n\n"
            "照片文件不会被删除，只会从索引中移除此事件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.folder_repo.remove(folder_id)
            self._refresh_all_views()
            self.main_window.update_status(
                f"已移除事件: {folder.event_name}"
            )

    @pyqtSlot(int)
    def on_rename_event(self, folder_id: int) -> None:
        """Rename an event folder."""
        folder = self.folder_repo.find_by_id(folder_id)
        if not folder:
            return

        new_name, ok = QInputDialog.getText(
            self.main_window,
            "重命名事件",
            "请输入新的事件名称：",
            text=folder.event_name,
        )

        if ok and new_name.strip():
            folder.event_name = new_name.strip()
            self.folder_repo.update(folder)
            self._refresh_event_tree()

    def _on_tab_changed(self, index: int) -> None:
        """Handle sidebar tab switching between Time (0) and Event (1)."""
        if index == 0:
            # Switched to Time tab — show last time selection or nothing
            if self._current_dimension == "time" and self._current_photos:
                self.main_window.set_photos(self._current_photos)
        else:
            # Switched to Event tab
            if self._current_dimension == "event" and self._current_photos:
                self.main_window.set_photos(self._current_photos)

    # ------------------------------------------------------------------
    # Viewer
    # ------------------------------------------------------------------

    def open_viewer(self, photo_id: int) -> None:
        """Open the full-screen photo viewer."""
        from app.views.photo_viewer import PhotoViewerDialog

        # Find the photo in the current list
        photos = self._current_photos
        start_index = 0
        for i, p in enumerate(photos):
            if p.id == photo_id:
                start_index = i
                break

        viewer = PhotoViewerDialog(
            photos, start_index=start_index,
            thumbnailer=self.thumbnailer,
            parent=self.main_window,
        )
        viewer.exec()

    # ------------------------------------------------------------------
    # Re-index
    # ------------------------------------------------------------------

    def reindex_all(self) -> None:
        """Re-index all active watched folders on background threads."""
        folders = self.folder_repo.find_all_active()
        if not folders:
            QMessageBox.information(
                self.main_window,
                "无事件文件夹",
                "没有可索引的事件文件夹。请先导入照片文件夹。",
            )
            return

        self.main_window.update_status("正在重新索引所有照片...")

        for folder in folders:
            self._run_scan(folder.id, folder.folder_path)

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def show_settings_dialog(self) -> None:
        """Open settings dialog."""
        from app.views.settings_dialog import SettingsDialog

        dialog = SettingsDialog(
            folder_repo=self.folder_repo,
            config=self.config,
            parent=self.main_window,
        )
        dialog.folder_removed.connect(self.on_remove_event)
        dialog.folders_changed.connect(self._refresh_all_views)
        if dialog.exec():
            # Config may have been updated
            self.config = dialog.get_config()
            self.config_mgr.config = self.config
            self.config_mgr.save()

    # ------------------------------------------------------------------
    # Background operations
    # ------------------------------------------------------------------

    def _run_scan(self, folder_id: int, folder_path: str) -> None:
        """Launch a background scan for a single folder."""
        thread = QThread()
        self._threads.append(thread)

        worker = ScanWorker(folder_id, folder_path, self.db)
        worker.moveToThread(thread)

        # Progress
        worker.progress.connect(
            lambda n, f: self.main_window.update_status(
                f"正在索引... ({n} 个文件) - {f}"
            )
        )

        # New photos found — add to thumbnail queue
        worker.photo_found.connect(self._on_photo_found)

        # Folder done
        worker.folder_done.connect(
            lambda fid, total: self.main_window.update_status(
                f"索引完成: {total} 个文件已处理"
            )
        )

        # Scan complete
        worker.scan_complete.connect(
            lambda n, u, d: self._on_scan_complete(n, u, d)
        )

        # Error
        worker.scan_error.connect(
            lambda e: logger.error("Scan error: %s", e)
        )

        # Cleanup
        thread.started.connect(worker.run)
        worker.scan_complete.connect(thread.quit)
        thread.finished.connect(lambda t=thread: self._cleanup_thread(t))
        thread.finished.connect(thread.deleteLater)

        thread.start()

    def _on_photo_found(self, photo_data: dict) -> None:
        """Queue a newly found photo for thumbnail generation."""
        self._thumbnail_queue.append(photo_data)

        # Process thumbnails in batches
        if len(self._thumbnail_queue) >= 50:
            self._process_thumbnail_queue()

    def _on_scan_complete(
        self, new: int, updated: int, deleted: int
    ) -> None:
        """Handle scan completion — refresh views and process thumbnails."""
        self._process_thumbnail_queue()
        self._refresh_all_views()
        total = self.photo_repo.get_total_count()
        self.main_window.update_status(
            f"索引完成 — 新增 {new}, 更新 {updated}, "
            f"删除 {deleted} — 共 {total} 张照片"
        )

    def _process_thumbnail_queue(self) -> None:
        """Start background thumbnail generation for queued photos."""
        if not self._thumbnail_queue:
            return

        queue = list(self._thumbnail_queue)
        self._thumbnail_queue.clear()

        thread = QThread()
        self._threads.append(thread)

        worker = ThumbnailWorker(self.thumbnailer)
        worker.set_queue(queue)
        worker.moveToThread(thread)

        worker.thumbnail_ready.connect(self._on_thumbnail_ready)
        worker.thumbnail_error.connect(self._on_thumbnail_error)
        worker.all_done.connect(
            lambda: logger.info("Thumbnail batch complete (%d items)", len(queue))
        )

        thread.started.connect(worker.run)
        worker.all_done.connect(thread.quit)
        thread.finished.connect(lambda t=thread: self._cleanup_thread(t))
        thread.finished.connect(thread.deleteLater)

        thread.start()

    def _on_thumbnail_ready(
        self, photo_id: int, thumb_128: str, thumb_512: str
    ) -> None:
        """Update DB and UI when a thumbnail is generated."""
        self.photo_repo.update_thumbnail_paths(photo_id, thumb_128, thumb_512)
        self.main_window.photo_grid.refresh_thumbnail(photo_id, thumb_128)

    def _on_thumbnail_error(self, photo_id: int) -> None:
        """Mark thumbnail as error in DB."""
        self.photo_repo.set_thumbnail_error(photo_id)

    def _start_background_index(self) -> None:
        """Start background index for all active folders."""
        folders = self.folder_repo.find_all_active()
        for folder in folders:
            self._run_scan(folder.id, folder.folder_path)

    # ------------------------------------------------------------------
    # View refresh
    # ------------------------------------------------------------------

    def _refresh_all_views(self) -> None:
        """Refresh time tree, event tree, and current photo display."""
        self._refresh_time_tree()
        self._refresh_event_tree()

    def _refresh_time_tree(self) -> None:
        """Refresh the time dimension tree."""
        years = self.photo_repo.get_year_counts()
        for year_entry in years:
            year_entry["months"] = self.photo_repo.get_month_counts(
                year_entry["year"]
            )
        self.main_window.set_time_tree_data(years)

    def _refresh_event_tree(self) -> None:
        """Refresh the event dimension tree."""
        events = self.folder_repo.get_event_summary()
        self.main_window.set_event_tree_data(events)

    def _cleanup_thread(self, thread: QThread) -> None:
        """Remove a finished thread from tracking."""
        if thread in self._threads:
            self._threads.remove(thread)

    # ------------------------------------------------------------------
    # Welcome / first-run
    # ------------------------------------------------------------------

    def _show_welcome(self) -> None:
        """Show welcome dialog on first run."""
        from app.views.welcome_dialog import WelcomeDialog

        dialog = WelcomeDialog(parent=self.main_window)
        dialog.folder_selected.connect(self._on_welcome_folder)
        dialog.exec()

        # After welcome, refresh views
        if self.folder_repo.get_folder_count() > 0:
            self._refresh_all_views()
            QTimer.singleShot(300, self._start_background_index)

    @pyqtSlot(str, str)
    def _on_welcome_folder(
        self, folder_path: str, event_name: str
    ) -> None:
        """Handle folder selection from welcome dialog."""
        existing = self.folder_repo.find_by_path(folder_path)
        if existing:
            return

        folder = WatchedFolder(
            folder_path=folder_path, event_name=event_name
        )
        folder_id = self.folder_repo.add(folder)
        self._run_scan(folder_id, folder_path)
