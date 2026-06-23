"""Scrollable thumbnail grid for photo browsing."""

import logging
from pathlib import Path

from PyQt6.QtWidgets import (
    QListView, QAbstractItemView, QWidget, QVBoxLayout, QLabel,
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QSize, QAbstractListModel, QModelIndex,
)
from PyQt6.QtGui import QPixmap, QIcon, QColor, QPainter

from app.constants import ThumbnailSize

logger = logging.getLogger(__name__)

# Placeholder color for thumbnails not yet generated
PLACEHOLDER_COLOR = QColor(220, 220, 220)


class PhotoListModel(QAbstractListModel):
    """Model backing the photo grid.

    Stores a list of Photo objects and loads thumbnail pixmaps lazily.
    """

    def __init__(self, thumbnailer=None, parent=None):
        super().__init__(parent)
        self._photos: list = []
        self._thumbnailer = thumbnailer
        self._pixmap_cache: dict[str, QPixmap] = {}
        self._placeholder = self._create_placeholder(160)

    def rowCount(self, parent=QModelIndex()) -> int:
        return len(self._photos)

    def data(self, index, role):
        if not index.isValid():
            return None

        photo = self._photos[index.row()]

        if role == Qt.ItemDataRole.DisplayRole:
            return photo.file_name

        elif role == Qt.ItemDataRole.DecorationRole:
            return self._get_icon(photo)

        elif role == Qt.ItemDataRole.UserRole:
            return photo

        elif role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip(photo)

        return None

    def set_photos(self, photos: list) -> None:
        self.beginResetModel()
        self._photos = list(photos)
        self._pixmap_cache.clear()
        self.endResetModel()

    def get_photo_at(self, row: int):
        """Return the Photo at the given row, or None."""
        if 0 <= row < len(self._photos):
            return self._photos[row]
        return None

    def get_photos(self) -> list:
        return list(self._photos)

    def _get_icon(self, photo) -> QIcon:
        """Load thumbnail from cache or disk, with placeholder fallback."""
        thumb_path = photo.thumb_128_path

        # Check memory cache
        if thumb_path and thumb_path in self._pixmap_cache:
            return QIcon(self._pixmap_cache[thumb_path])

        # Try to load from disk
        if thumb_path:
            pixmap = QPixmap(thumb_path)
            if not pixmap.isNull():
                self._pixmap_cache[thumb_path] = pixmap
                return QIcon(pixmap)

        # Use placeholder
        return QIcon(self._placeholder)

    def refresh_thumbnail(self, photo_id: int, thumb_path: str) -> None:
        """Update a specific photo's thumbnail in the model."""
        for row, photo in enumerate(self._photos):
            if photo.id == photo_id:
                # Clear from cache so it reloads
                self._pixmap_cache.pop(photo.thumb_128_path, None)
                photo.thumb_128_path = thumb_path
                photo.thumbnail_status = "ready"
                index = self.index(row, 0)
                self.dataChanged.emit(index, index, [Qt.ItemDataRole.DecorationRole])
                break

    def refresh_photos(self, photo_ids: list[int] = None) -> None:
        """Force refresh of all (or specific) photos' thumbnails."""
        if photo_ids is None:
            self._pixmap_cache.clear()
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._photos) - 1, 0),
            )
        else:
            for row, photo in enumerate(self._photos):
                if photo.id in photo_ids:
                    self._pixmap_cache.pop(photo.thumb_128_path, None)
                    index = self.index(row, 0)
                    self.dataChanged.emit(index, index)

    @staticmethod
    def _tooltip(photo) -> str:
        """Build a tooltip with photo metadata."""
        parts = [photo.file_name]
        if photo.date_taken:
            parts.append(f"拍摄日期: {photo.date_taken}")
        if photo.camera_model:
            parts.append(f"相机: {photo.camera_model}")
        if photo.image_width and photo.image_height:
            parts.append(f"尺寸: {photo.image_width}x{photo.image_height}")
        parts.append(f"文件: {photo.file_path}")
        return "\n".join(parts)

    @staticmethod
    def _create_placeholder(size: int) -> QPixmap:
        """Create a gray placeholder pixmap with an image icon."""
        pixmap = QPixmap(size, size)
        pixmap.fill(PLACEHOLDER_COLOR)
        painter = QPainter(pixmap)
        painter.setPen(QColor(180, 180, 180))
        # Draw a simple border
        painter.drawRect(0, 0, size - 1, size - 1)
        # Draw text
        painter.setPen(QColor(160, 160, 160))
        font = painter.font()
        font.setPointSize(10)
        painter.setFont(font)
        painter.drawText(
            pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "🖼️"
        )
        painter.end()
        return pixmap


class PhotoGridView(QListView):
    """Scrollable grid of photo thumbnails.

    Uses QListView with IconMode for a responsive grid layout.
    Supports:
    - Lazy thumbnail loading (only load visible items)
    - Multi-select (Ctrl+Click, Shift+Click)
    - Context menu
    - Double-click to open viewer
    - Keyboard navigation
    """

    photo_double_clicked = pyqtSignal(int)   # photo_id
    selection_changed_signal = pyqtSignal(list)  # list of photo_ids

    def __init__(self, thumbnailer=None, parent=None):
        super().__init__(parent)

        self._model = PhotoListModel(thumbnailer)
        self.setModel(self._model)

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setIconSize(QSize(160, 160))
        self.setGridSize(QSize(180, 200))
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.setWrapping(True)
        self.setUniformItemSizes(True)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.setDragEnabled(False)

        # Signals
        self.doubleClicked.connect(self._on_double_click)
        self.selectionModel().selectionChanged.connect(
            self._on_selection_changed
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_photos(self, photos: list) -> None:
        """Replace the current photo list with new data."""
        self._model.set_photos(photos)
        if photos:
            self.setCurrentIndex(self._model.index(0, 0))

    def append_photos(self, photos: list) -> None:
        """Append more photos for infinite scroll (future use)."""
        # Not implemented in MVP; handled via pagination in controller
        self.set_photos(self._model.get_photos() + photos)

    def get_selected_ids(self) -> list[int]:
        """Get list of currently selected photo IDs."""
        ids = []
        for index in self.selectedIndexes():
            photo = self._model.get_photo_at(index.row())
            if photo and photo.id:
                ids.append(photo.id)
        return ids

    def get_photo_ids(self) -> list[int]:
        """Get all photo IDs currently displayed."""
        return [
            p.id for p in self._model.get_photos() if p.id is not None
        ]

    def refresh_thumbnail(self, photo_id: int, thumb_path: str) -> None:
        """Update a photo's thumbnail after async generation completes."""
        self._model.refresh_thumbnail(photo_id, thumb_path)

    def set_thumbnail_size(self, size: int) -> None:
        """Zoom in/out: set icon size and adjust grid."""
        self.setIconSize(QSize(size, size))
        self.setGridSize(QSize(size + 20, size + 40))

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _on_double_click(self, index) -> None:
        photo = self._model.data(index, Qt.ItemDataRole.UserRole)
        if photo and photo.id:
            self.photo_double_clicked.emit(photo.id)

    def _on_selection_changed(self) -> None:
        ids = self.get_selected_ids()
        self.selection_changed_signal.emit(ids)
