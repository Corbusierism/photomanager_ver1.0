"""Photo domain model and data access repository."""

import logging
from dataclasses import dataclass, field
from typing import Optional

from app.constants import PHOTOS_PER_PAGE

logger = logging.getLogger(__name__)


@dataclass
class Photo:
    """Domain model for a photo record in the database."""

    id: Optional[int] = None
    file_path: str = ""
    file_name: str = ""
    file_size: int = 0
    file_hash: str = ""
    file_modified: float = 0.0

    # EXIF
    date_taken: Optional[str] = None
    date_taken_year: Optional[int] = None
    date_taken_month: Optional[int] = None
    camera_model: Optional[str] = None
    lens_model: Optional[str] = None
    focal_length: Optional[float] = None
    aperture: Optional[float] = None
    shutter_speed: Optional[str] = None
    iso: Optional[int] = None
    gps_latitude: Optional[float] = None
    gps_longitude: Optional[float] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    orientation: int = 1

    # Event
    watched_folder_id: int = 0

    # Thumbnails
    thumb_128_path: Optional[str] = None
    thumb_512_path: Optional[str] = None
    thumbnail_status: str = "pending"

    # Indexing
    indexed_at: Optional[str] = None
    last_checked: Optional[str] = None
    is_deleted: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> "Photo":
        """Create a Photo instance from a database row dict."""
        return cls(
            id=data.get("id"),
            file_path=data.get("file_path", ""),
            file_name=data.get("file_name", ""),
            file_size=data.get("file_size", 0),
            file_hash=data.get("file_hash", ""),
            file_modified=data.get("file_modified", 0.0),
            date_taken=data.get("date_taken"),
            date_taken_year=data.get("date_taken_year"),
            date_taken_month=data.get("date_taken_month"),
            camera_model=data.get("camera_model"),
            lens_model=data.get("lens_model"),
            focal_length=data.get("focal_length"),
            aperture=data.get("aperture"),
            shutter_speed=data.get("shutter_speed"),
            iso=data.get("iso"),
            gps_latitude=data.get("gps_latitude"),
            gps_longitude=data.get("gps_longitude"),
            image_width=data.get("image_width"),
            image_height=data.get("image_height"),
            orientation=data.get("orientation", 1),
            watched_folder_id=data.get("watched_folder_id", 0),
            thumb_128_path=data.get("thumb_128_path"),
            thumb_512_path=data.get("thumb_512_path"),
            thumbnail_status=data.get("thumbnail_status", "pending"),
            indexed_at=data.get("indexed_at"),
            last_checked=data.get("last_checked"),
            is_deleted=bool(data.get("is_deleted", False)),
        )


class PhotoRepository:
    """Data access for the photos table."""

    def __init__(self, db):
        from app.models.database import DatabaseManager
        self.db: DatabaseManager = db

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def insert_or_update(self, photo: Photo) -> int:
        """Insert a new photo or update existing (matched by file_path).

        Returns the row id.
        """
        existing = self.find_by_path(photo.file_path)
        if existing:
            photo.id = existing.id
            self._update(photo)
            return existing.id
        else:
            return self._insert(photo)

    def _insert(self, photo: Photo) -> int:
        sql = """
        INSERT INTO photos (
            file_path, file_name, file_size, file_hash, file_modified,
            date_taken, date_taken_year, date_taken_month,
            camera_model, lens_model, focal_length, aperture,
            shutter_speed, iso, gps_latitude, gps_longitude,
            image_width, image_height, orientation,
            watched_folder_id, thumb_128_path, thumb_512_path,
            thumbnail_status, is_deleted
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                  ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            photo.file_path,
            photo.file_name,
            photo.file_size,
            photo.file_hash,
            photo.file_modified,
            photo.date_taken,
            photo.date_taken_year,
            photo.date_taken_month,
            photo.camera_model,
            photo.lens_model,
            photo.focal_length,
            photo.aperture,
            photo.shutter_speed,
            photo.iso,
            photo.gps_latitude,
            photo.gps_longitude,
            photo.image_width,
            photo.image_height,
            photo.orientation,
            photo.watched_folder_id,
            photo.thumb_128_path,
            photo.thumb_512_path,
            photo.thumbnail_status,
            int(photo.is_deleted),
        )
        cursor = self.db.execute(sql, params)
        return cursor.lastrowid

    def _update(self, photo: Photo) -> None:
        sql = """
        UPDATE photos SET
            file_size = ?, file_hash = ?, file_modified = ?,
            date_taken = ?, date_taken_year = ?, date_taken_month = ?,
            camera_model = ?, lens_model = ?, focal_length = ?,
            aperture = ?, shutter_speed = ?, iso = ?,
            gps_latitude = ?, gps_longitude = ?,
            image_width = ?, image_height = ?, orientation = ?,
            thumb_128_path = ?, thumb_512_path = ?,
            thumbnail_status = ?, is_deleted = ?,
            last_checked = datetime('now')
        WHERE id = ?
        """
        params = (
            photo.file_size, photo.file_hash, photo.file_modified,
            photo.date_taken, photo.date_taken_year, photo.date_taken_month,
            photo.camera_model, photo.lens_model, photo.focal_length,
            photo.aperture, photo.shutter_speed, photo.iso,
            photo.gps_latitude, photo.gps_longitude,
            photo.image_width, photo.image_height, photo.orientation,
            photo.thumb_128_path, photo.thumb_512_path,
            photo.thumbnail_status, int(photo.is_deleted),
            photo.id,
        )
        self.db.execute(sql, params)

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def find_by_id(self, photo_id: int) -> Optional[Photo]:
        row = self.db.fetch_one(
            "SELECT * FROM photos WHERE id = ? AND is_deleted = 0",
            (photo_id,),
        )
        return Photo.from_dict(row) if row else None

    def find_by_path(self, file_path: str) -> Optional[Photo]:
        row = self.db.fetch_one(
            "SELECT * FROM photos WHERE file_path = ?",
            (file_path,),
        )
        return Photo.from_dict(row) if row else None

    def find_by_hash(self, file_hash: str) -> Optional[Photo]:
        row = self.db.fetch_one(
            "SELECT * FROM photos WHERE file_hash = ? AND is_deleted = 0",
            (file_hash,),
        )
        return Photo.from_dict(row) if row else None

    def find_by_year_month(
        self, year: int, month: int,
        offset: int = 0, limit: int = PHOTOS_PER_PAGE,
    ) -> list[Photo]:
        """Paginated query for time-dimension browsing by month."""
        rows = self.db.fetch_all(
            """SELECT * FROM photos
               WHERE date_taken_year = ? AND date_taken_month = ?
                 AND is_deleted = 0
               ORDER BY date_taken ASC, file_name ASC
               LIMIT ? OFFSET ?""",
            (year, month, limit, offset),
        )
        return [Photo.from_dict(r) for r in rows]

    def find_by_year(
        self, year: int,
        offset: int = 0, limit: int = PHOTOS_PER_PAGE,
    ) -> list[Photo]:
        """All photos for a given year."""
        rows = self.db.fetch_all(
            """SELECT * FROM photos
               WHERE date_taken_year = ? AND is_deleted = 0
               ORDER BY date_taken ASC, file_name ASC
               LIMIT ? OFFSET ?""",
            (year, limit, offset),
        )
        return [Photo.from_dict(r) for r in rows]

    def find_by_event(
        self, watched_folder_id: int,
        offset: int = 0, limit: int = PHOTOS_PER_PAGE,
    ) -> list[Photo]:
        """Paginated query for event-dimension browsing."""
        rows = self.db.fetch_all(
            """SELECT * FROM photos
               WHERE watched_folder_id = ? AND is_deleted = 0
               ORDER BY date_taken ASC, file_name ASC
               LIMIT ? OFFSET ?""",
            (watched_folder_id, limit, offset),
        )
        return [Photo.from_dict(r) for r in rows]

    def get_year_counts(self) -> list[dict]:
        """Return list of {year, count} for all years with photos."""
        return self.db.fetch_all(
            """SELECT date_taken_year AS year, COUNT(*) AS count
               FROM photos
               WHERE is_deleted = 0 AND date_taken_year IS NOT NULL
               GROUP BY date_taken_year
               ORDER BY date_taken_year DESC"""
        )

    def get_month_counts(self, year: int) -> list[dict]:
        """Return list of {month, count} for a given year."""
        return self.db.fetch_all(
            """SELECT date_taken_month AS month, COUNT(*) AS count
               FROM photos
               WHERE date_taken_year = ? AND is_deleted = 0
                 AND date_taken_month IS NOT NULL
               GROUP BY date_taken_month
               ORDER BY date_taken_month ASC""",
            (year,),
        )

    def get_count_by_year_month(self, year: int, month: int) -> int:
        """Get the total count of photos in a specific year and month."""
        row = self.db.fetch_one(
            """SELECT COUNT(*) AS cnt FROM photos
               WHERE date_taken_year = ? AND date_taken_month = ?
                 AND is_deleted = 0""",
            (year, month),
        )
        return row["cnt"] if row else 0

    def get_count_by_event(self, watched_folder_id: int) -> int:
        row = self.db.fetch_one(
            """SELECT COUNT(*) AS cnt FROM photos
               WHERE watched_folder_id = ? AND is_deleted = 0""",
            (watched_folder_id,),
        )
        return row["cnt"] if row else 0

    def get_total_count(self) -> int:
        row = self.db.fetch_one(
            "SELECT COUNT(*) AS cnt FROM photos WHERE is_deleted = 0"
        )
        return row["cnt"] if row else 0

    # ------------------------------------------------------------------
    # Maintenance operations
    # ------------------------------------------------------------------

    def mark_deleted(self, file_path: str) -> None:
        """Soft-delete a photo whose file no longer exists on disk."""
        self.db.execute(
            "UPDATE photos SET is_deleted = 1 WHERE file_path = ?",
            (file_path,),
        )

    def mark_not_deleted(self, file_path: str) -> None:
        """Restore a previously soft-deleted photo."""
        self.db.execute(
            "UPDATE photos SET is_deleted = 0, last_checked = datetime('now') "
            "WHERE file_path = ?",
            (file_path,),
        )

    def delete_by_folder(self, watched_folder_id: int) -> int:
        """Soft-delete all photos in a watched folder. Returns count."""
        cursor = self.db.execute(
            "UPDATE photos SET is_deleted = 1 WHERE watched_folder_id = ?",
            (watched_folder_id,),
        )
        return cursor.rowcount

    def purge_deleted(self, watched_folder_id: int) -> None:
        """Hard-delete soft-deleted photos for a folder."""
        self.db.execute(
            "DELETE FROM photos WHERE watched_folder_id = ? AND is_deleted = 1",
            (watched_folder_id,),
        )

    def update_thumbnail_paths(
        self, photo_id: int, thumb_128: str, thumb_512: str
    ) -> None:
        self.db.execute(
            """UPDATE photos SET
                 thumb_128_path = ?, thumb_512_path = ?,
                 thumbnail_status = 'ready'
               WHERE id = ?""",
            (thumb_128, thumb_512, photo_id),
        )

    def set_thumbnail_error(self, photo_id: int) -> None:
        self.db.execute(
            "UPDATE photos SET thumbnail_status = 'error' WHERE id = ?",
            (photo_id,),
        )

    def get_pending_thumbnails(self, limit: int = 500) -> list[Photo]:
        """Get photos that still need thumbnail generation."""
        rows = self.db.fetch_all(
            """SELECT * FROM photos
               WHERE thumbnail_status = 'pending' AND is_deleted = 0
               LIMIT ?""",
            (limit,),
        )
        return [Photo.from_dict(r) for r in rows]

    def get_files_for_folder(self, watched_folder_id: int) -> list[dict]:
        """Get file_path and file_modified for all indexed photos in a folder.
        Used during re-scan to detect deleted/changed files."""
        return self.db.fetch_all(
            """SELECT id, file_path, file_modified
               FROM photos
               WHERE watched_folder_id = ? AND is_deleted = 0""",
            (watched_folder_id,),
        )
