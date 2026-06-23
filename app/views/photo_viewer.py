"""Full-screen photo viewer with zoom, pan, navigation, and EXIF overlay."""

import logging
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QSlider, QWidget, QFrame,
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QPoint, QTimer, QRectF,
)
from PyQt6.QtGui import (
    QPixmap, QKeyEvent, QWheelEvent, QMouseEvent,
    QAction, QShortcut, QKeySequence, QPalette, QColor,
)

from app.constants import ThumbnailSize

logger = logging.getLogger(__name__)


class ZoomableImageLabel(QLabel):
    """A QLabel that supports zoom and pan for displaying images."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._zoom = 1.0
        self._pan_offset = QPoint(0, 0)
        self._last_mouse_pos = QPoint(0, 0)
        self._panning = False
        self._original_pixmap: QPixmap | None = None

        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMouseTracking(True)
        self.setMinimumSize(200, 200)

    def set_pixmap(self, pixmap: QPixmap) -> None:
        """Set the original (unscaled) pixmap and reset zoom/pan."""
        self._original_pixmap = pixmap
        self._zoom = 1.0
        self._pan_offset = QPoint(0, 0)
        self._apply_transform()

    def zoom_in(self, factor: float = 1.2) -> None:
        self._zoom = min(self._zoom * factor, 10.0)
        self._apply_transform()

    def zoom_out(self, factor: float = 1.2) -> None:
        self._zoom = max(self._zoom / factor, 0.1)
        self._apply_transform()

    def fit_to_window(self) -> None:
        """Scale the image to fit the current window."""
        if self._original_pixmap is None or self._original_pixmap.isNull():
            return

        pw = self._original_pixmap.width()
        ph = self._original_pixmap.height()
        vw = self.width() - 40  # margin
        vh = self.height() - 40

        if pw <= 0 or ph <= 0:
            return

        scale_w = vw / pw
        scale_h = vh / ph
        self._zoom = min(scale_w, scale_h, 1.0)
        self._pan_offset = QPoint(0, 0)
        self._apply_transform()

    def _apply_transform(self) -> None:
        """Apply current zoom and pan to the displayed pixmap."""
        if self._original_pixmap is None:
            return

        scaled = self._original_pixmap.scaled(
            int(self._original_pixmap.width() * self._zoom),
            int(self._original_pixmap.height() * self._zoom),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        # Create a larger pixmap to accommodate panning
        display = QPixmap(scaled.width(), scaled.height())
        display.fill(Qt.GlobalColor.transparent)

        super().setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Re-fit if zoom was 1.0 (default state)
        if self._original_pixmap and abs(self._zoom - 1.0) < 0.01:
            self.fit_to_window()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._panning = True
            self._last_mouse_pos = event.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._panning:
            delta = event.pos() - self._last_mouse_pos
            self._pan_offset += delta
            self._last_mouse_pos = event.pos()
            self._apply_transform()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor)


class PhotoViewerDialog(QDialog):
    """Full-screen photo viewer.

    Features:
    - Display full-resolution photo from high-res thumbnail (512px)
      or original file
    - Zoom in/out with mouse wheel
    - Pan with mouse drag
    - Prev/Next navigation with arrow keys or buttons
    - EXIF info overlay (toggle with 'I' key)
    - Fullscreen toggle (F11 or F)
    - Slideshow mode

    Keyboard shortcuts:
    - ← → : Previous / Next photo
    - Escape: Close viewer
    - F / F11: Toggle fullscreen
    - I: Toggle EXIF info overlay
    - +/- or Ctrl+Scroll: Zoom in/out
    - 0: Fit to window
    - Space: Start/stop slideshow
    """

    closed = pyqtSignal()

    def __init__(
        self, photos: list, start_index: int = 0,
        thumbnailer=None, parent=None,
    ):
        super().__init__(parent)
        self._photos = list(photos)
        self._current_index = start_index
        self._thumbnailer = thumbnailer
        self._slideshow_timer = QTimer(self)
        self._slideshow_timer.timeout.connect(self._next)
        self._slideshow_active = False
        self._info_visible = False

        self._init_ui()
        self._load_current()

    def _init_ui(self) -> None:
        self.setWindowTitle("Photo Viewer")
        self.setWindowFlags(
            Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
        )
        self.setStyleSheet("background-color: #1a1a1a;")
        self.showFullScreen()

        # Central image
        self.image_label = ZoomableImageLabel()

        # Scroll area for large images
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setStyleSheet(
            "QScrollArea { background-color: #1a1a1a; border: none; }"
        )
        self.scroll_area.setWidget(self.image_label)

        # Info overlay
        self.info_label = QLabel(self)
        self.info_label.setStyleSheet(
            "background: rgba(0,0,0,200); color: #DDD; padding: 12px; "
            "border-radius: 4px; font-size: 13px;"
        )
        self.info_label.setVisible(False)
        self.info_label.setMaximumWidth(350)

        # Navigation buttons (semi-transparent overlay at bottom)
        nav_container = QWidget()
        nav_container.setStyleSheet(
            "background: rgba(0,0,0,180); border-radius: 4px;"
        )
        nav_layout = QHBoxLayout(nav_container)
        nav_layout.setContentsMargins(12, 6, 12, 6)

        self.prev_btn = self._make_nav_button("◀ 上一张")
        self.next_btn = self._make_nav_button("下一张 ▶")
        self.count_label = QLabel()
        self.count_label.setStyleSheet(
            "color: #CCC; font-size: 13px; background: transparent;"
        )
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.zoom_out_btn = self._make_nav_button("🔍−")
        self.fit_btn = self._make_nav_button("⊞ 适应")
        self.zoom_in_btn = self._make_nav_button("🔍+")
        self.slideshow_btn = self._make_nav_button("▶ 幻灯")
        self.close_btn = self._make_nav_button("✕ 关闭")

        self.prev_btn.clicked.connect(self._prev)
        self.next_btn.clicked.connect(self._next)
        self.zoom_out_btn.clicked.connect(
            lambda: self.image_label.zoom_out()
        )
        self.fit_btn.clicked.connect(self.image_label.fit_to_window)
        self.zoom_in_btn.clicked.connect(
            lambda: self.image_label.zoom_in()
        )
        self.slideshow_btn.clicked.connect(self._toggle_slideshow)
        self.close_btn.clicked.connect(self.close)

        nav_layout.addWidget(self.prev_btn)
        nav_layout.addWidget(self.count_label, 1)
        nav_layout.addWidget(self.next_btn)
        nav_layout.addSpacing(20)
        nav_layout.addWidget(self.zoom_out_btn)
        nav_layout.addWidget(self.fit_btn)
        nav_layout.addWidget(self.zoom_in_btn)
        nav_layout.addSpacing(20)
        nav_layout.addWidget(self.slideshow_btn)
        nav_layout.addWidget(self.close_btn)

        # Main layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 10)
        layout.addWidget(self.scroll_area, 1)
        layout.addWidget(nav_container, 0,
                         Qt.AlignmentFlag.AlignCenter)

        # Position info overlay
        self.info_label.move(15, 15)

        # Mouse tracking to show/hide controls
        self.setMouseTracking(True)
        self._hide_controls_timer = QTimer(self)
        self._hide_controls_timer.setSingleShot(True)
        self._hide_controls_timer.timeout.connect(
            lambda: nav_container.hide()
        )

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def _load_current(self) -> None:
        """Load the photo at _current_index into the viewer."""
        if not self._photos:
            return

        photo = self._photos[self._current_index]
        self.count_label.setText(
            f"{self._current_index + 1} / {len(self._photos)}"
        )

        # Try to load high-res thumbnail first, then original
        pixmap = self._load_pixmap(photo)
        if pixmap and not pixmap.isNull():
            self.image_label.set_pixmap(pixmap)
        else:
            self.image_label.setText("⚠️ 无法加载图片")

        # Update EXIF overlay
        self._update_info(photo)

    def _load_pixmap(self, photo) -> QPixmap | None:
        """Load the best available version of a photo."""
        # Try 512px thumbnail first (fast)
        if photo.thumb_512_path:
            pixmap = QPixmap(photo.thumb_512_path)
            if not pixmap.isNull():
                return pixmap

        # Try 128px thumbnail
        if photo.thumb_128_path:
            pixmap = QPixmap(photo.thumb_128_path)
            if not pixmap.isNull():
                return pixmap

        # Try original file
        file_path = Path(photo.file_path)
        if file_path.exists():
            try:
                pixmap = QPixmap(str(file_path))
                if not pixmap.isNull():
                    # Scale down if too large
                    if pixmap.width() > 2560 or pixmap.height() > 1600:
                        pixmap = pixmap.scaled(
                            2560, 1600,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    return pixmap
            except Exception:
                pass

        return None

    def _update_info(self, photo) -> None:
        """Update the EXIF info overlay."""
        lines = [f"📷 {photo.file_name}"]
        if photo.date_taken:
            lines.append(f"📅 拍摄日期: {photo.date_taken}")
        if photo.camera_model:
            lines.append(f"📸 相机: {photo.camera_model}")
        if photo.focal_length:
            lines.append(f"🔍 焦距: {photo.focal_length}mm")
        if photo.aperture:
            lines.append(f"⭕ 光圈: f/{photo.aperture}")
        if photo.shutter_speed:
            lines.append(f"⏱️ 快门: {photo.shutter_speed}s")
        if photo.iso:
            lines.append(f"💡 ISO: {photo.iso}")
        if photo.image_width and photo.image_height:
            lines.append(f"📐 尺寸: {photo.image_width}x{photo.image_height}")
        if photo.gps_latitude is not None:
            lines.append(
                f"📍 GPS: {photo.gps_latitude:.4f}, {photo.gps_longitude:.4f}"
            )

        self.info_label.setText("\n".join(lines))

    def _prev(self) -> None:
        if self._photos:
            self._current_index = (
                self._current_index - 1
            ) % len(self._photos)
            self._load_current()

    def _next(self) -> None:
        if self._photos:
            self._current_index = (
                self._current_index + 1
            ) % len(self._photos)
            self._load_current()

    def _toggle_slideshow(self) -> None:
        if self._slideshow_active:
            self._slideshow_timer.stop()
            self._slideshow_active = False
            self.slideshow_btn.setText("▶ 幻灯")
        else:
            self._slideshow_timer.start(3000)  # 3 seconds
            self._slideshow_active = True
            self.slideshow_btn.setText("⏸ 停止")

    # ------------------------------------------------------------------
    # Keyboard / mouse input
    # ------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()

        if key == Qt.Key.Key_Escape:
            self.close()
        elif key == Qt.Key.Key_Left:
            self._prev()
        elif key == Qt.Key.Key_Right:
            self._next()
        elif key in (Qt.Key.Key_F11, Qt.Key.Key_F):
            self._toggle_fullscreen()
        elif key == Qt.Key.Key_I:
            self._info_visible = not self._info_visible
            self.info_label.setVisible(self._info_visible)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.image_label.zoom_in()
        elif key == Qt.Key.Key_Minus:
            self.image_label.zoom_out()
        elif key == Qt.Key.Key_0:
            self.image_label.fit_to_window()
        elif key == Qt.Key.Key_Space:
            self._toggle_slideshow()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Ctrl+Scroll for zoom, regular scroll for prev/next."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # Zoom
            if event.angleDelta().y() > 0:
                self.image_label.zoom_in(1.1)
            else:
                self.image_label.zoom_out(1.1)
        else:
            # Navigate
            if event.angleDelta().y() < 0:
                self._next()
            else:
                self._prev()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self._toggle_fullscreen()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Show controls on mouse move, auto-hide after 2 seconds."""
        # Find the nav container (bottom widget)
        for child in self.children():
            if isinstance(child, QWidget) and child.layout() is not None:
                if child.layout().count() >= 6:
                    child.show()
                    self._hide_controls_timer.start(2000)
        super().mouseMoveEvent(event)

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
            self.showMaximized()
        else:
            self.showFullScreen()

    def _make_nav_button(self, text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setStyleSheet(
            "QPushButton {"
            "  color: #CCC; background: transparent; border: none; "
            "  padding: 6px 12px; font-size: 14px; border-radius: 3px;"
            "}"
            "QPushButton:hover {"
            "  background: rgba(255,255,255,40); color: #FFF;"
            "}"
        )
        return btn

    def closeEvent(self, event) -> None:
        self._slideshow_timer.stop()
        self.closed.emit()
        super().closeEvent(event)
