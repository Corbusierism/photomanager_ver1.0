"""Recursively scan directories for photo files with extension filtering and hashing."""

import hashlib
import logging
import os
from pathlib import Path
from typing import Generator

from app.constants import SUPPORTED_EXTENSIONS

logger = logging.getLogger(__name__)

# Directories to skip during scanning
SKIP_DIRS = {
    '.thumbnails', '.picasa.ini', '.bridge', '@eaDir',
    '__MACOSX', '.DS_Store',
}

# System directories that should never be scanned
SYSTEM_DIRS = {
    'Windows', 'Program Files', 'Program Files (x86)',
    'System Volume Information', '$Recycle.Bin', 'Recovery',
}


class FileScanner:
    """Recursively scan directories for photo files."""

    def scan(self, root_path: Path) -> Generator[Path, None, None]:
        """Yield absolute paths to all photo files under root_path.

        Skips hidden directories (names starting with '.') and
        common system/non-photo directories.

        Args:
            root_path: Directory to scan recursively.

        Yields:
            Path objects for each discovered photo file.
        """
        root = Path(root_path)
        if not root.exists():
            logger.warning("Scan root does not exist: %s", root)
            return

        for dirpath, dirnames, filenames in os.walk(root):
            # Filter out directories we want to skip
            dirnames[:] = [
                d for d in dirnames
                if d not in SKIP_DIRS
                and d not in SYSTEM_DIRS
                and not d.startswith('.')
            ]

            current_dir = Path(dirpath)
            for filename in filenames:
                file_path = current_dir / filename
                suffix = file_path.suffix.lower()
                if suffix in SUPPORTED_EXTENSIONS:
                    # Skip thumbnail/sidecar files
                    if self._is_sidecar(filename):
                        continue
                    yield file_path

    @staticmethod
    def compute_hash(
        file_path: Path, algorithm: str = "sha256"
    ) -> str:
        """Compute the hash digest of a file.

        Reads in 64KB chunks to handle large files efficiently.
        Returns hex digest string.
        """
        hash_obj = hashlib.new(algorithm)
        try:
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(65536)  # 64KB
                    if not chunk:
                        break
                    hash_obj.update(chunk)
            return hash_obj.hexdigest()
        except (OSError, PermissionError) as e:
            logger.error("Cannot hash %s: %s", file_path, e)
            return ""

    @staticmethod
    def get_mtime(file_path: Path) -> float:
        """Get file modification time, returns 0.0 on error."""
        try:
            return os.path.getmtime(file_path)
        except OSError:
            return 0.0

    @staticmethod
    def get_size(file_path: Path) -> int:
        """Get file size in bytes, returns 0 on error."""
        try:
            return os.path.getsize(file_path)
        except OSError:
            return 0

    @staticmethod
    def _is_sidecar(filename: str) -> bool:
        """Check if a file is likely a sidecar/thumbnail, not an original photo."""
        lower = filename.lower()
        # Skip files that look like thumbnails
        if lower.startswith('._') or lower.startswith('thumb'):
            return True
        # Skip common sidecar patterns
        if lower.endswith('.xmp'):  # Adobe sidecar (not a photo)
            return True
        return False
