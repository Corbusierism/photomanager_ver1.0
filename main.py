"""Dual-Dimension Photo Manager — Application Entry Point.

Photo Manager helps you organize photos in two dimensions:
  - Time: Browse by shooting date (year/month) from EXIF data
  - Event: Browse by event folders (trips, research, etc.)

Usage:
    python main.py
"""

import sys
import logging
from pathlib import Path

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from app.controllers.app_controller import AppController
from app.constants import DATA_DIR


def setup_logging() -> None:
    """Configure logging to file and console."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(
                DATA_DIR / "app.log", encoding="utf-8"
            ),
            logging.StreamHandler(),
        ],
    )

    # Suppress overly verbose PIL logging
    logging.getLogger("PIL").setLevel(logging.WARNING)


def load_stylesheet(app: QApplication) -> None:
    """Load and apply the QSS stylesheet."""
    style_path = Path(__file__).parent / "app" / "views" / "styles.qss"
    if style_path.exists():
        try:
            app.setStyleSheet(
                style_path.read_text(encoding="utf-8")
            )
        except Exception:
            pass  # Stylesheet is optional


def main() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting Photo Manager...")

    # Ensure data directory exists
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    app.setApplicationName("Photo Manager")
    app.setOrganizationName("PhotoManager")
    app.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps)

    # Apply theme
    load_stylesheet(app)

    # Initialize and run
    controller = AppController()
    controller.startup()

    logger.info("Main window displayed")
    result = app.exec()

    controller.shutdown()
    logger.info("Photo Manager exited")
    sys.exit(result)


if __name__ == "__main__":
    main()
