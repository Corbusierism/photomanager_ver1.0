"""Background worker objects for threading with PyQt6 signals."""

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from app.utils.file_scanner import FileScanner
from app.utils.exif_reader import ExifReader, ExifData
from app.utils.thumbnailer import Thumbnailer, ThumbnailSize
from app.models.photo import Photo

logger = logging.getLogger(__name__)


class ScanWorker(QObject):
    """Worker object for background photo scanning and indexing.

    Emits signals for UI progress reporting. Runs on a QThread.
    """

    # Signals
    progress = pyqtSignal(int, str)  # file_count, current_file
    photo_found = pyqtSignal(dict)   # photo data dict for DB insert
    folder_done = pyqtSignal(int, int)  # folder_id, total_files
    scan_complete = pyqtSignal(int, int, int)  # new, updated, deleted
    scan_error = pyqtSignal(str)  # error message

    def __init__(
        self,
        folder_id: int,
        folder_path: str,
        db_manager,
        parent=None,
    ):
        super().__init__(parent)
        self.folder_id = folder_id
        self.folder_path = Path(folder_path)
        self.db = db_manager
        self._scanner = FileScanner()
        self._exif = ExifReader()
        self._cancelled = False

    @pyqtSlot()
    def run(self) -> None:
        """Main entry point for QThread.

        Scans the folder, reads EXIF for each file, and
        inserts/updates database records. Emits signals
        for UI progress.
        """
        from app.models.photo import PhotoRepository

        photo_repo = PhotoRepository(self.db)

        new_count = 0
        updated_count = 0
        deleted_count = 0
        total_processed = 0

        try:
            # Get existing files in DB for change detection
            existing = photo_repo.get_files_for_folder(self.folder_id)
            existing_paths = {e["file_path"]: e for e in existing}
            scanned_paths = set()

            # Scan and index each file
            for file_path in self._scanner.scan(self.folder_path):
                if self._cancelled:
                    logger.info("Scan cancelled by user")
                    break

                file_path_str = str(file_path)
                scanned_paths.add(file_path_str)
                total_processed += 1

                self.progress.emit(total_processed, str(file_path.name))

                # Check if file already indexed and unchanged
                if file_path_str in existing_paths:
                    existing_entry = existing_paths[file_path_str]
                    current_mtime = FileScanner.get_mtime(file_path)

                    if current_mtime == existing_entry["file_modified"]:
                        # File unchanged, skip
                        continue

                # Read EXIF
                exif = self._exif.read(file_path)

                # Build Photo object
                photo = self._build_photo(file_path, exif, self.folder_id)

                # Insert or update in DB
                photo_id = photo_repo.insert_or_update(photo)

                if file_path_str in existing_paths:
                    updated_count += 1
                else:
                    new_count += 1

                # Emit photo data for thumbnail queue
                self.photo_found.emit({
                    "id": photo_id,
                    "file_path": file_path_str,
                    "file_hash": photo.file_hash,
                })

            # Detect deleted files
            for file_path_str in existing_paths:
                if file_path_str not in scanned_paths:
                    if Path(file_path_str).exists():
                        # File still exists but wasn't scanned (maybe filtered)
                        continue
                    photo_repo.mark_deleted(file_path_str)
                    deleted_count += 1

            self.folder_done.emit(self.folder_id, total_processed)

        except Exception as e:
            logger.exception("Scan error in folder %s", self.folder_path)
            self.scan_error.emit(str(e))

        finally:
            self.scan_complete.emit(new_count, updated_count, deleted_count)

    def cancel(self) -> None:
        self._cancelled = True

    def _build_photo(
        self, file_path: Path, exif: ExifData, folder_id: int
    ) -> Photo:
        """Build a Photo domain object from file scan data."""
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


class ThumbnailWorker(QObject):
    """Worker object for background thumbnail generation.

    Processes a queue of (file_path, file_hash) tuples.
    """

    thumbnail_ready = pyqtSignal(int, str, str)  # photo_id, thumb_128, thumb_512
    thumbnail_error = pyqtSignal(int)  # photo_id
    progress = pyqtSignal(int, int)  # current, total
    all_done = pyqtSignal()

    def __init__(self, thumbnailer: Thumbnailer, parent=None):
        super().__init__(parent)
        self.thumbnailer = thumbnailer
        self._queue: list[dict] = []
        self._cancelled = False

    def set_queue(self, items: list[dict]) -> None:
        """Set the work queue.

        Each item should be a dict with 'id', 'file_path', 'file_hash'.
        """
        self._queue = list(items)

    @pyqtSlot()
    def run(self) -> None:
        """Process the queue, generating thumbnails for each item."""
        total = len(self._queue)

        for i, item in enumerate(self._queue):
            if self._cancelled:
                break

            self.progress.emit(i + 1, total)

            photo_id = item["id"]
            file_path = Path(item["file_path"])
            file_hash = item["file_hash"]

            if not file_hash:
                self.thumbnail_error.emit(photo_id)
                continue

            try:
                thumb_128 = self.thumbnailer.get_or_generate(
                    file_path, file_hash, ThumbnailSize.SMALL
                )
                thumb_512 = self.thumbnailer.get_or_generate(
                    file_path, file_hash, ThumbnailSize.LARGE
                )

                if thumb_128 and thumb_512:
                    self.thumbnail_ready.emit(
                        photo_id, str(thumb_128), str(thumb_512)
                    )
                else:
                    self.thumbnail_error.emit(photo_id)

            except Exception as e:
                logger.error(
                    "Thumbnail error for %s: %s", item["file_path"], e
                )
                self.thumbnail_error.emit(photo_id)

        self.all_done.emit()

    def cancel(self) -> None:
        self._cancelled = True


class ExportWorker(QObject):
    """Worker for exporting photos organized by date to a target folder."""

    progress = pyqtSignal(int, int, str)  # current, total, current_file
    export_complete = pyqtSignal(int, int, int)  # copied, skipped, errors
    export_error = pyqtSignal(str)

    MONTH_NAMES = [
        '01_January', '02_February', '03_March', '04_April',
        '05_May', '06_June', '07_July', '08_August',
        '09_September', '10_October', '11_November', '12_December',
    ]

    def __init__(self, photo_repo, parent=None):
        super().__init__(parent)
        self.photo_repo = photo_repo
        self._cancelled = False

    @pyqtSlot(str, list, dict)
    def run_export(
        self, dest_root: str, photo_ids: list, options: dict
    ) -> None:
        """Copy photos into a year/month folder hierarchy.

        Args:
            dest_root: Root directory for the year/month hierarchy.
            photo_ids: List of photo IDs to export.
            options: Dict with:
                - preserve_filename: bool
                - skip_duplicates: bool
        """
        import shutil
        from datetime import datetime

        dest = Path(dest_root)
        copied = skipped = errors = 0
        total = len(photo_ids)

        dest.mkdir(parents=True, exist_ok=True)

        for i, photo_id in enumerate(photo_ids):
            if self._cancelled:
                break

            photo = self.photo_repo.find_by_id(photo_id)
            if not photo or photo.is_deleted:
                errors += 1
                continue

            src_path = Path(photo.file_path)
            if not src_path.exists():
                errors += 1
                continue

            # Determine date for folder naming
            if photo.date_taken:
                try:
                    dt = datetime.fromisoformat(photo.date_taken)
                except (ValueError, TypeError):
                    dt = datetime.fromtimestamp(
                        src_path.stat().st_mtime
                    )
            else:
                dt = datetime.fromtimestamp(src_path.stat().st_mtime)

            year_dir = str(dt.year)
            month_dir = self.MONTH_NAMES[dt.month - 1]
            dest_dir = dest / year_dir / month_dir
            dest_dir.mkdir(parents=True, exist_ok=True)

            dest_path = dest_dir / src_path.name
            if dest_path.exists() and options.get("skip_duplicates", True):
                skipped += 1
                continue

            try:
                shutil.copy2(src_path, dest_path)
                copied += 1
            except OSError as e:
                logger.error("Export copy error: %s", e)
                errors += 1

            self.progress.emit(i + 1, total, src_path.name)

        self.export_complete.emit(copied, skipped, errors)

    def cancel(self) -> None:
        self._cancelled = True
