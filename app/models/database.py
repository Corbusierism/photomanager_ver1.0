"""SQLite database management: connection, schema creation, and migrations."""

import logging
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from typing import Optional

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
-- Enable WAL mode for concurrent reads during writes
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- Event folders that the user has added for indexing
CREATE TABLE IF NOT EXISTS watched_folders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_path     TEXT    NOT NULL UNIQUE,
    event_name      TEXT    NOT NULL,
    event_type      TEXT    DEFAULT 'general',
    description     TEXT    DEFAULT '',
    icon_color      TEXT    DEFAULT '#4A90D9',
    is_active       INTEGER DEFAULT 1,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_watched_folders_active
    ON watched_folders(is_active);

-- Central photo registry: one row per unique photo file
CREATE TABLE IF NOT EXISTS photos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path       TEXT    NOT NULL UNIQUE,
    file_name       TEXT    NOT NULL,
    file_size       INTEGER NOT NULL,
    file_hash       TEXT    NOT NULL,
    file_modified   REAL    NOT NULL,

    -- EXIF metadata
    date_taken      TEXT,
    date_taken_year INTEGER,
    date_taken_month INTEGER,
    camera_model    TEXT,
    lens_model      TEXT,
    focal_length    REAL,
    aperture        REAL,
    shutter_speed   TEXT,
    iso             INTEGER,
    gps_latitude    REAL,
    gps_longitude   REAL,
    image_width     INTEGER,
    image_height    INTEGER,
    orientation     INTEGER DEFAULT 1,

    -- Event dimension FK
    watched_folder_id INTEGER NOT NULL REFERENCES watched_folders(id) ON DELETE CASCADE,

    -- Thumbnail flags
    thumb_128_path  TEXT,
    thumb_512_path  TEXT,
    thumbnail_status TEXT DEFAULT 'pending',

    -- Indexing metadata
    indexed_at      TEXT NOT NULL DEFAULT (datetime('now')),
    last_checked    TEXT NOT NULL DEFAULT (datetime('now')),
    is_deleted      INTEGER DEFAULT 0
);

-- Critical indexes for browsing performance
CREATE INDEX IF NOT EXISTS idx_photos_year_month
    ON photos(date_taken_year, date_taken_month);
CREATE INDEX IF NOT EXISTS idx_photos_year
    ON photos(date_taken_year);
CREATE INDEX IF NOT EXISTS idx_photos_watched_folder
    ON photos(watched_folder_id);
CREATE INDEX IF NOT EXISTS idx_photos_file_hash
    ON photos(file_hash);
CREATE INDEX IF NOT EXISTS idx_photos_thumb_status
    ON photos(thumbnail_status);
CREATE INDEX IF NOT EXISTS idx_photos_not_deleted
    ON photos(is_deleted) WHERE is_deleted = 0;

-- User-assigned tags for photos (optional future use)
CREATE TABLE IF NOT EXISTS photo_tags (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    photo_id    INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
    tag_name    TEXT    NOT NULL,
    UNIQUE(photo_id, tag_name)
);

CREATE INDEX IF NOT EXISTS idx_photo_tags_tag
    ON photo_tags(tag_name);

-- Schema version tracking for migrations
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

CURRENT_SCHEMA_VERSION = 1


class DatabaseManager:
    """Manages SQLite connection, schema creation, and migrations.

    The database file uses WAL mode for concurrent reads during write operations.
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path

    def initialize(self) -> None:
        """Create the database file, enable WAL mode, create tables if needed,
        and run any pending migrations."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        with self.get_connection() as conn:
            conn.executescript(SCHEMA_SQL)

            # Check and apply migrations
            cursor = conn.execute(
                "SELECT MAX(version) FROM schema_version"
            )
            row = cursor.fetchone()
            current_version = row[0] if row and row[0] is not None else 0

            if current_version < CURRENT_SCHEMA_VERSION:
                self._run_migrations(conn, current_version)

            conn.commit()

        logger.info("Database initialized at %s", self.db_path)

    @contextmanager
    def get_connection(self):
        """Context manager yielding a sqlite3.Connection.

        Handles commit/rollback automatically. The connection has
        row_factory set to sqlite3.Row for dict-like access.
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """Execute a single SQL statement and return the cursor."""
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            conn.commit()
            return cursor

    def execute_many(self, sql: str, params_list: list) -> None:
        """Execute a SQL statement with many parameter sets (for bulk inserts)."""
        with self.get_connection() as conn:
            conn.executemany(sql, params_list)
            conn.commit()

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        """Execute a SELECT and return results as a list of dicts."""
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def fetch_one(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """Execute a SELECT and return the first row as a dict, or None."""
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            row = cursor.fetchone()
            return dict(row) if row else None

    def _run_migrations(self, conn, from_version: int) -> None:
        """Apply any pending migration scripts."""
        # For future use: when CURRENT_SCHEMA_VERSION > 1, add migration steps here.
        # Migration 1→2 example:
        # if from_version < 2:
        #     conn.execute("ALTER TABLE photos ADD COLUMN new_field TEXT")
        #     conn.execute("INSERT INTO schema_version (version) VALUES (2)")

        # Ensure version record exists
        conn.execute(
            "INSERT OR IGNORE INTO schema_version (version) VALUES (?)",
            (CURRENT_SCHEMA_VERSION,)
        )
        logger.info("Database schema is at version %d", CURRENT_SCHEMA_VERSION)
