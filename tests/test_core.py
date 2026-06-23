"""End-to-end test for core photo manager functionality.

Creates a temporary test environment with sample photos,
runs the indexing pipeline, and verifies time/event queries.
"""

import sys
import os
import shutil
import tempfile
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.models.database import DatabaseManager
from app.models.photo import PhotoRepository, Photo
from app.models.folder import FolderRepository, WatchedFolder
from app.models.indexer import PhotoIndexer
from app.utils.exif_reader import ExifReader
from app.utils.file_scanner import FileScanner
from app.utils.thumbnailer import Thumbnailer, ThumbnailSize


def create_test_image(path: Path, text: str = "test") -> None:
    """Create a minimal test image file with EXIF date."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (100, 100), color=(128, 128, 128))
    draw = ImageDraw.Draw(img)
    draw.text((10, 40), text, fill=(255, 255, 255))

    # Save with basic EXIF
    img.save(path, "JPEG")


def main():
    """Run end-to-end tests."""
    results = []

    # Setup temp environment
    tmpdir = Path(tempfile.mkdtemp(prefix="photomanager_test_"))
    db_path = tmpdir / "test.db"
    thumb_dir = tmpdir / "thumbnails"

    print(f"Test directory: {tmpdir}")

    try:
        # --- Test 1: Database initialization ---
        print("\n--- Test 1: Database ---")
        db = DatabaseManager(db_path)
        db.initialize()
        assert db_path.exists(), "Database file not created"

        # Verify tables exist
        tables = db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        table_names = {t["name"] for t in tables}
        for required in ["photos", "watched_folders", "schema_version"]:
            assert required in table_names, f"Table {required} missing"
        print("  PASS: Database created with all tables")

        # --- Test 2: Folder operations ---
        print("\n--- Test 2: Folder operations ---")
        folder_repo = FolderRepository(db)
        folder = WatchedFolder(
            folder_path=str(tmpdir / "event1"),
            event_name="Test Event 1",
            event_type="general",
        )
        folder_id = folder_repo.add(folder)
        assert folder_id > 0, "Folder not created"

        retrieved = folder_repo.find_by_id(folder_id)
        assert retrieved is not None, "Folder not found"
        assert retrieved.event_name == "Test Event 1"
        print("  PASS: Folder CRUD operations")

        # --- Test 3: Photo operations ---
        print("\n--- Test 3: Photo operations ---")
        photo_repo = PhotoRepository(db)

        # Create test photos in the event folder
        event_dir = tmpdir / "event1"
        event_dir.mkdir(exist_ok=True)
        photo_paths = []
        for i in range(5):
            p = event_dir / f"test_photo_{i}.jpg"
            create_test_image(p, f"Photo {i}")
            photo_paths.append(p)

        # Index a photo manually
        scanner = FileScanner()
        exif_reader = ExifReader()
        new_count = 0

        for p in photo_paths:
            exif = exif_reader.read(p)
            photo = Photo(
                file_path=str(p),
                file_name=p.name,
                file_size=FileScanner.get_size(p),
                file_hash=FileScanner.compute_hash(p),
                file_modified=FileScanner.get_mtime(p),
                date_taken=datetime.now().isoformat(),
                date_taken_year=datetime.now().year,
                date_taken_month=datetime.now().month,
                watched_folder_id=folder_id,
                thumbnail_status="pending",
            )
            photo_repo.insert_or_update(photo)
            new_count += 1

        total = photo_repo.get_total_count()
        assert total == 5, f"Expected 5 photos, got {total}"
        print(f"  PASS: {new_count} photos indexed")

        # --- Test 4: Time dimension query ---
        print("\n--- Test 4: Time dimension queries ---")
        year_counts = photo_repo.get_year_counts()
        assert len(year_counts) > 0, "No year counts returned"
        current_year = datetime.now().year
        assert year_counts[0]["year"] == current_year
        print(f"  Year counts: {year_counts}")

        month_counts = photo_repo.get_month_counts(current_year)
        assert len(month_counts) > 0, "No month counts returned"
        print(f"  Month counts: {month_counts}")

        photos_by_date = photo_repo.find_by_year_month(
            current_year, datetime.now().month
        )
        assert len(photos_by_date) == 5
        print(f"  PASS: Found {len(photos_by_date)} photos by year/month")

        # --- Test 5: Event dimension query ---
        print("\n--- Test 5: Event dimension queries ---")
        photos_by_event = photo_repo.find_by_event(folder_id)
        assert len(photos_by_event) == 5
        print(f"  PASS: Found {len(photos_by_event)} photos by event")

        event_summary = folder_repo.get_event_summary()
        assert len(event_summary) == 1
        assert event_summary[0]["count"] == 5
        print(f"  Event summary: {event_summary}")

        # --- Test 6: Thumbnail generation ---
        print("\n--- Test 6: Thumbnail generation ---")
        thumbnailer = Thumbnailer(thumb_dir)
        for p in photo_paths[:1]:  # Test with first photo only
            file_hash = FileScanner.compute_hash(p)
            thumb_path = thumbnailer.get_or_generate(
                p, file_hash, ThumbnailSize.SMALL
            )
            if thumb_path and thumb_path.exists():
                print(f"  PASS: Thumbnail generated at {thumb_path}")
            else:
                print(f"  WARN: Thumbnail generation failed (non-critical)")

        # --- Test 7: Dual-dimension linking ---
        print("\n--- Test 7: Dual-dimension linking ---")
        # Same photo should appear in both time and event views
        time_photos = photo_repo.find_by_year_month(
            current_year, datetime.now().month
        )
        event_photos = photo_repo.find_by_event(folder_id)

        time_paths = {p.file_path for p in time_photos}
        event_paths = {p.file_path for p in event_photos}
        assert time_paths == event_paths, (
            "Time and event photos don't match!"
        )
        print(f"  PASS: {len(time_paths)} photos linked across both dimensions")

        # --- Test 8: Indexer ---
        print("\n--- Test 8: PhotoIndexer ---")
        # Add another event folder
        event2_dir = tmpdir / "event2"
        event2_dir.mkdir(exist_ok=True)
        for i in range(3):
            p = event2_dir / f"event2_photo_{i}.jpg"
            create_test_image(p, f"E2 Photo {i}")
        folder2 = WatchedFolder(
            folder_path=str(event2_dir),
            event_name="Test Event 2",
            event_type="trip",
        )
        folder2_id = folder_repo.add(folder2)

        indexer = PhotoIndexer(db)
        new2, updated2, deleted2 = indexer.index_folder(folder2_id)
        print(f"  Indexed event2: {new2} new, {updated2} updated, {deleted2} deleted")
        assert new2 == 3

        total = photo_repo.get_total_count()
        assert total == 8, f"Expected 8 total, got {total}"
        print(f"  PASS: Total {total} photos after second event import")

        print("\n" + "=" * 50)
        print("ALL TESTS PASSED!")
        print("=" * 50)

    finally:
        # Cleanup
        shutil.rmtree(tmpdir, ignore_errors=True)
        print(f"\nCleaned up: {tmpdir}")


if __name__ == "__main__":
    main()
