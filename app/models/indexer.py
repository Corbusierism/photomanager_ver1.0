"""Orchestrates photo discovery, EXIF extraction, and database insertion.

Bridge between the file system and the database. Designed to be run
on a background QThread via ScanWorker.
"""

import logging
from pathlib import Path

from app.models.database import DatabaseManager
from app.models.photo import PhotoRepository, Photo
from app.models.folder import FolderRepository, WatchedFolder
from app.utils.file_scanner import FileScanner
from app.utils.exif_reader import ExifReader

logger = logging.getLogger(__name__)


class PhotoIndexer:
    """Orchestrates photo indexing: scan → EXIF → database.

    Indexing logic:
    1. Walk the folder recursively for supported image files.
    2. For each file:
       a. Check if already indexed by file_path and file_modified.
       b. If unchanged, skip (incremental update).
       c. If new or modified, read EXIF, compute hash, upsert into DB.
    3. After scanning, mark photos whose files no longer exist as
       is_deleted=1.
    """

    def __init__(self, db: DatabaseManager):
        self.db = db
        self._scanner = FileScanner()
        self._exif = ExifReader()

    def index_folder(
        self, watched_folder_id: int
    ) -> tuple[int, int, int]:
        """Full or incremental index of a single watched folder.

        Returns (new_count, updated_count, deleted_count).
        """
        folder_repo = FolderRepository(self.db)
        photo_repo = PhotoRepository(self.db)

        folder = folder_repo.find_by_id(watched_folder_id)
        if not folder:
            logger.error("Folder not found: id=%d", watched_folder_id)
            return (0, 0, 0)

        folder_path = Path(folder.folder_path)
        if not folder_path.exists():
            logger.warning(
                "Folder path does not exist (offline?): %s", folder_path
            )
            return (0, 0, 0)

        new_count = 0
        updated_count = 0

        # Get existing indexed files for change detection
        existing = photo_repo.get_files_for_folder(watched_folder_id)
        existing_map = {e["file_path"]: e for e in existing}
        scanned_paths = set()

        for file_path in self._scanner.scan(folder_path):
            file_path_str = str(file_path)
            scanned_paths.add(file_path_str)

            # Check for incremental skip
            if file_path_str in existing_map:
                existing_entry = existing_map[file_path_str]
                current_mtime = FileScanner.get_mtime(file_path)

                if (
                    current_mtime > 0
                    and current_mtime == existing_entry["file_modified"]
                ):
                    # File unchanged — skip EXIF/hash computation
                    continue

            # Read EXIF
            exif = self._exif.read(file_path)

            # Build Photo
            photo = self._build_photo(exif, file_path, watched_folder_id)

            # Insert or update
            photo_repo.insert_or_update(photo)

            if file_path_str in existing_map:
                updated_count += 1
            else:
                new_count += 1

        # Mark deleted files (present in DB but not on disk)
        deleted_count = 0
        for file_path_str in existing_map:
            if file_path_str not in scanned_paths:
                if not Path(file_path_str).exists():
                    photo_repo.mark_deleted(file_path_str)
                    deleted_count += 1

        logger.info(
            "Index complete for '%s': %d new, %d updated, %d deleted",
            folder.event_name, new_count, updated_count, deleted_count,
        )
        return (new_count, updated_count, deleted_count)

    def reindex_all(self) -> tuple[int, int, int]:
        """Re-index all active watched folders."""
        folder_repo = FolderRepository(self.db)
        folders = folder_repo.find_all_active()

        total_new = 0
        total_updated = 0
        total_deleted = 0

        for folder in folders:
            n, u, d = self.index_folder(folder.id)
            total_new += n
            total_updated += u
            total_deleted += d

        logger.info(
            "Re-index complete: %d new, %d updated, %d deleted",
            total_new, total_updated, total_deleted,
        )
        return (total_new, total_updated, total_deleted)

    def _build_photo(
        self, exif, file_path: Path, folder_id: int
    ) -> Photo:
        """Build a Photo domain object from EXIF data and file info."""
        date_taken_str = None
        year = None
        month = None

        if exif.date_taken:
            date_taken_str = exif.date_taken.isoformat()
            year = exif.date_taken.year
            month = exif.date_taken.month
        else:
            # Fallback to file modification time
            from datetime import datetime
            mtime = FileScanner.get_mtime(file_path)
            if mtime > 0:
                dt = datetime.fromtimestamp(mtime)
                date_taken_str = dt.isoformat()
                year = dt.year
                month = dt.month

        return Photo(
            file_path=str(file_path),
            file_name=file_path.name,
            file_size=FileScanner.get_size(file_path),
            file_hash=FileScanner.compute_hash(file_path),
            file_modified=FileScanner.get_mtime(file_path),
            date_taken=date_taken_str,
            date_taken_year=year,
            date_taken_month=month,
            camera_model=exif.camera_model,
            lens_model=exif.lens_model,
            focal_length=exif.focal_length,
            aperture=exif.aperture,
            shutter_speed=exif.shutter_speed,
            iso=exif.iso,
            gps_latitude=exif.gps_latitude,
            gps_longitude=exif.gps_longitude,
            image_width=exif.image_width,
            image_height=exif.image_height,
            orientation=exif.orientation,
            watched_folder_id=folder_id,
            thumbnail_status="pending",
        )
