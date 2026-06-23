"""Event folder domain model and data access repository."""

import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class WatchedFolder:
    """Domain model for an event folder (watched folder)."""

    id: Optional[int] = None
    folder_path: str = ""
    event_name: str = ""
    event_type: str = "general"
    description: str = ""
    icon_color: str = "#4A90D9"
    is_active: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "WatchedFolder":
        return cls(
            id=data.get("id"),
            folder_path=data.get("folder_path", ""),
            event_name=data.get("event_name", ""),
            event_type=data.get("event_type", "general"),
            description=data.get("description", ""),
            icon_color=data.get("icon_color", "#4A90D9"),
            is_active=bool(data.get("is_active", True)),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )


class FolderRepository:
    """Data access for watched_folders table."""

    def __init__(self, db):
        from app.models.database import DatabaseManager
        self.db: DatabaseManager = db

    def add(self, folder: WatchedFolder) -> int:
        """Insert a new watched folder. Returns the new id."""
        cursor = self.db.execute(
            """INSERT INTO watched_folders
               (folder_path, event_name, event_type, description,
                icon_color, is_active)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                folder.folder_path,
                folder.event_name,
                folder.event_type,
                folder.description,
                folder.icon_color,
                int(folder.is_active),
            ),
        )
        return cursor.lastrowid

    def update(self, folder: WatchedFolder) -> None:
        self.db.execute(
            """UPDATE watched_folders SET
                 event_name = ?, event_type = ?, description = ?,
                 icon_color = ?, is_active = ?,
                 updated_at = datetime('now')
               WHERE id = ?""",
            (
                folder.event_name,
                folder.event_type,
                folder.description,
                folder.icon_color,
                int(folder.is_active),
                folder.id,
            ),
        )

    def find_all(self) -> list[WatchedFolder]:
        rows = self.db.fetch_all(
            "SELECT * FROM watched_folders ORDER BY event_name"
        )
        return [WatchedFolder.from_dict(r) for r in rows]

    def find_all_active(self) -> list[WatchedFolder]:
        rows = self.db.fetch_all(
            "SELECT * FROM watched_folders WHERE is_active = 1 "
            "ORDER BY event_name"
        )
        return [WatchedFolder.from_dict(r) for r in rows]

    def find_by_id(self, folder_id: int) -> Optional[WatchedFolder]:
        row = self.db.fetch_one(
            "SELECT * FROM watched_folders WHERE id = ?",
            (folder_id,),
        )
        return WatchedFolder.from_dict(row) if row else None

    def find_by_path(self, folder_path: str) -> Optional[WatchedFolder]:
        row = self.db.fetch_one(
            "SELECT * FROM watched_folders WHERE folder_path = ?",
            (folder_path,),
        )
        return WatchedFolder.from_dict(row) if row else None

    def remove(self, folder_id: int) -> None:
        """Remove a watched folder and all its indexed photos (CASCADE)."""
        self.db.execute(
            "DELETE FROM watched_folders WHERE id = ?",
            (folder_id,),
        )

    def get_event_summary(self) -> list[dict]:
        """Return list of {id, event_name, event_type, icon_color, count}
        for populating the event tree in the UI."""
        return self.db.fetch_all(
            """SELECT
                 wf.id, wf.event_name, wf.event_type, wf.icon_color,
                 COUNT(p.id) AS count
               FROM watched_folders wf
               LEFT JOIN photos p ON p.watched_folder_id = wf.id
                 AND p.is_deleted = 0
               WHERE wf.is_active = 1
               GROUP BY wf.id
               ORDER BY wf.event_name"""
        )

    def get_folder_count(self) -> int:
        row = self.db.fetch_one(
            "SELECT COUNT(*) AS cnt FROM watched_folders WHERE is_active = 1"
        )
        return row["cnt"] if row else 0
