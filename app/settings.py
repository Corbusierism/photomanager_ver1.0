"""Application configuration management: load/save config.json."""

import json
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from app.constants import DEFAULT_CONFIG_PATH, DATA_DIR

logger = logging.getLogger(__name__)


@dataclass
class AppConfig:
    """User configuration persisted to config.json."""

    # Window state
    window_width: int = 1024
    window_height: int = 680
    window_x: Optional[int] = None
    window_y: Optional[int] = None
    sidebar_width: int = 240

    # Last used paths
    last_import_path: str = ""
    last_export_path: str = ""

    # Thumbnail settings
    thumbnail_cache_dir: str = str(DATA_DIR / "thumbnails")
    thumbnail_size: int = 160

    # Database path (if customized)
    database_path: str = str(DATA_DIR / "photo_manager.db")

    # UI preferences
    show_exif_overlay: bool = True
    last_browse_dimension: str = "time"  # "time" or "event"

    def to_dict(self) -> dict:
        return {
            "window_width": self.window_width,
            "window_height": self.window_height,
            "window_x": self.window_x,
            "window_y": self.window_y,
            "sidebar_width": self.sidebar_width,
            "last_import_path": self.last_import_path,
            "last_export_path": self.last_export_path,
            "thumbnail_cache_dir": self.thumbnail_cache_dir,
            "thumbnail_size": self.thumbnail_size,
            "database_path": self.database_path,
            "show_exif_overlay": self.show_exif_overlay,
            "last_browse_dimension": self.last_browse_dimension,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        return cls(
            window_width=data.get("window_width", 1024),
            window_height=data.get("window_height", 680),
            window_x=data.get("window_x"),
            window_y=data.get("window_y"),
            sidebar_width=data.get("sidebar_width", 240),
            last_import_path=data.get("last_import_path", ""),
            last_export_path=data.get("last_export_path", ""),
            thumbnail_cache_dir=data.get(
                "thumbnail_cache_dir", str(DATA_DIR / "thumbnails")
            ),
            thumbnail_size=data.get("thumbnail_size", 160),
            database_path=data.get(
                "database_path", str(DATA_DIR / "photo_manager.db")
            ),
            show_exif_overlay=data.get("show_exif_overlay", True),
            last_browse_dimension=data.get("last_browse_dimension", "time"),
        )


class ConfigManager:
    """Load and save application configuration to JSON."""

    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH):
        self.config_path = Path(config_path)
        self.config = AppConfig()

    def load(self) -> AppConfig:
        """Load config from disk. Returns defaults if file doesn't exist."""
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.config = AppConfig.from_dict(data)
                logger.info("Config loaded from %s", self.config_path)
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Failed to load config, using defaults: %s", e)
                self.config = AppConfig()
        else:
            logger.info("No config file found, using defaults")
        return self.config

    def save(self) -> None:
        """Save current config to disk."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config.to_dict(), f, indent=2, ensure_ascii=False)
            logger.info("Config saved to %s", self.config_path)
        except OSError as e:
            logger.error("Failed to save config: %s", e)
