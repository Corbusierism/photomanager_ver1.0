"""Generate and cache photo thumbnails on disk."""

import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, Future
from typing import Optional

from PIL import Image, ImageOps

from app.constants import ThumbnailSize, THUMBNAIL_QUALITY

logger = logging.getLogger(__name__)


class Thumbnailer:
    """Generate and cache photo thumbnails on disk.

    Thumbnails are stored under:
        {cache_dir}/{file_hash[:2]}/{file_hash}/{size}.jpg

    The two-level hash directory prevents too many entries in a single
    directory. Uses EXIF orientation to auto-rotate thumbnails.
    """

    def __init__(
        self, cache_dir: Path, max_workers: int = 4
    ):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._executor = ThreadPoolExecutor(max_workers=max_workers)

    def get_or_generate(
        self, file_path: Path, file_hash: str, size: ThumbnailSize
    ) -> Optional[Path]:
        """Return path to cached thumbnail, generating it if needed.

        Args:
            file_path: Path to the source image.
            file_hash: SHA-256 hex digest of the file.
            size: Desired thumbnail dimension.

        Returns:
            Path to the cached thumbnail file, or None on error.
        """
        thumb_path = self._thumbnail_path(file_hash, size)

        if thumb_path.exists():
            return thumb_path

        success = self._generate_thumbnail(file_path, thumb_path, size)
        return thumb_path if success else None

    def generate_async(
        self,
        file_path: Path,
        file_hash: str,
        on_complete=None,
    ) -> Future:
        """Generate thumbnail asynchronously.

        Args:
            file_path: Source image path.
            file_hash: SHA-256 hex digest.
            on_complete: Optional callback(file_hash, thumb_128_path, thumb_512_path, success).

        Returns:
            Future that resolves to (thumb_128_path, thumb_512_path, success).
        """
        return self._executor.submit(
            self._generate_both, file_path, file_hash, on_complete
        )

    def _generate_both(
        self, file_path: Path, file_hash: str, on_complete=None
    ) -> tuple:
        """Generate both 128 and 512 thumbnails."""
        thumb_128 = self._thumbnail_path(file_hash, ThumbnailSize.SMALL)
        thumb_512 = self._thumbnail_path(file_hash, ThumbnailSize.LARGE)

        ok_128 = self._generate_thumbnail(
            file_path, thumb_128, ThumbnailSize.SMALL
        )
        ok_512 = self._generate_thumbnail(
            file_path, thumb_512, ThumbnailSize.LARGE
        )
        success = ok_128 and ok_512

        result = (
            str(thumb_128) if ok_128 else None,
            str(thumb_512) if ok_512 else None,
            success,
        )

        if on_complete:
            try:
                on_complete(file_hash, *result)
            except Exception as e:
                logger.error("on_complete callback error: %s", e)

        return result

    def _thumbnail_path(
        self, file_hash: str, size: ThumbnailSize
    ) -> Path:
        """Compute cache path: {cache_dir}/{hash[:2]}/{hash}/{size}.jpg"""
        if len(file_hash) < 3:
            # Fallback for invalid hashes
            sub = file_hash or "xx"
            return self.cache_dir / sub / file_hash / f"{size.value}.jpg"

        return (
            self.cache_dir
            / file_hash[:2]
            / file_hash
            / f"{size.value}.jpg"
        )

    def _generate_thumbnail(
        self, file_path: Path, dest_path: Path, size: ThumbnailSize
    ) -> bool:
        """Open image, apply EXIF orientation, center-crop to square,
        resize, and save as JPEG.

        Returns True on success.
        """
        try:
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            with Image.open(file_path) as img:
                # Apply EXIF orientation
                img = ImageOps.exif_transpose(img)

                # Convert to RGB for JPEG output
                if img.mode in ("RGBA", "P", "LA"):
                    img = img.convert("RGB")
                elif img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")

                # Center-crop to square
                img = self._center_crop(img)

                # Resize to target dimension
                target = size.value
                img.thumbnail((target, target), Image.LANCZOS)

                # Save as JPEG
                img.save(dest_path, "JPEG", quality=THUMBNAIL_QUALITY)

            return True

        except FileNotFoundError:
            logger.warning("Source file not found: %s", file_path)
            return False
        except Exception as e:
            logger.error(
                "Thumbnail generation failed for %s: %s", file_path, e
            )
            return False

    @staticmethod
    def _center_crop(img: Image.Image) -> Image.Image:
        """Center-crop an image to a square."""
        width, height = img.size
        if width == height:
            return img

        min_dim = min(width, height)
        left = (width - min_dim) // 2
        top = (height - min_dim) // 2
        right = left + min_dim
        bottom = top + min_dim

        return img.crop((left, top, right, bottom))

    def clear_cache(self) -> int:
        """Delete all cached thumbnails. Returns count of deleted files."""
        count = 0
        if not self.cache_dir.exists():
            return 0

        for item in self.cache_dir.iterdir():
            if item.is_dir():
                for thumb_file in item.rglob("*.jpg"):
                    try:
                        thumb_file.unlink()
                        count += 1
                    except OSError:
                        pass
                # Clean up empty directories
                for dirpath in sorted(
                    item.rglob("*"), reverse=True
                ):
                    if dirpath.is_dir():
                        try:
                            dirpath.rmdir()
                        except OSError:
                            pass
                try:
                    item.rmdir()
                except OSError:
                    pass
        return count
