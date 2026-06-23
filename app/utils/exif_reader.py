"""Extract EXIF metadata from photo files using Pillow."""

import logging
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

from app.constants import EXIF_DATE_TAGS

logger = logging.getLogger(__name__)


@dataclass
class ExifData:
    """Structured EXIF data extracted from a photo file."""

    file_path: Path
    date_taken: Optional[datetime] = None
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
    errors: list = field(default_factory=list)


class ExifReader:
    """Extract EXIF metadata from image files using Pillow.

    Handles JPEG, TIFF, PNG, WebP, and common RAW formats.
    Gracefully degrades — files without EXIF return ExifData with date_taken=None.
    """

    def read(self, file_path: Path) -> ExifData:
        """Extract all available EXIF metadata from the given file.

        Args:
            file_path: Absolute path to the image file.

        Returns:
            ExifData with populated fields for any extractable metadata.
            Never raises — errors are captured in exif_data.errors.
        """
        data = ExifData(file_path=file_path)

        try:
            img = Image.open(file_path)
        except Exception as e:
            data.errors.append(f"Cannot open image: {e}")
            return data

        # Image dimensions
        data.image_width, data.image_height = img.size

        # Try to read EXIF
        try:
            exif_raw = img.getexif()
            if exif_raw:
                self._parse_exif(exif_raw, data)
        except Exception as e:
            data.errors.append(f"EXIF read error: {e}")

        return data

    def _parse_exif(self, exif_raw, data: ExifData) -> None:
        """Parse raw EXIF data into ExifData fields."""
        # Build a decoded dict from raw EXIF
        exif_dict = {}
        for tag_id, value in exif_raw.items():
            tag_name = TAGS.get(tag_id, tag_id)
            exif_dict[tag_name] = value

        # Date taken
        data.date_taken = self._extract_date_taken(exif_dict)

        # Camera info
        data.camera_model = exif_dict.get('Model')
        data.lens_model = exif_dict.get('LensModel')

        # Focal length
        focal = exif_dict.get('FocalLength')
        if focal is not None:
            try:
                data.focal_length = float(focal)
            except (ValueError, TypeError):
                pass

        # Aperture (FNumber)
        aperture = exif_dict.get('FNumber')
        if aperture is not None:
            try:
                data.aperture = float(aperture)
            except (ValueError, TypeError):
                pass

        # Shutter speed
        shutter = exif_dict.get('ExposureTime')
        if shutter is not None:
            try:
                data.shutter_speed = str(shutter)
            except (ValueError, TypeError):
                pass

        # ISO
        iso = exif_dict.get('ISOSpeedRatings')
        if iso is not None:
            try:
                data.iso = int(iso)
            except (ValueError, TypeError):
                pass

        # Orientation
        orientation = exif_dict.get('Orientation')
        if orientation is not None:
            try:
                data.orientation = int(orientation)
            except (ValueError, TypeError):
                pass

        # GPS
        gps_info = exif_raw.get_ifd(0x8825)  # GPSInfo IFD
        if gps_info:
            self._parse_gps(gps_info, data)

    def _extract_date_taken(self, exif_dict: dict) -> Optional[datetime]:
        """Try multiple EXIF date tags and return the first valid datetime."""
        for tag in EXIF_DATE_TAGS:
            value = exif_dict.get(tag)
            if value is None:
                continue

            # EXIF dates are typically formatted as "YYYY:MM:DD HH:MM:SS"
            date_str = str(value).strip()
            if not date_str:
                continue

            # Try common EXIF date formats
            for fmt in [
                "%Y:%m:%d %H:%M:%S",
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%Y:%m:%d %H:%M:%S.%f",
            ]:
                try:
                    return datetime.strptime(date_str, fmt)
                except ValueError:
                    continue

        return None

    def _parse_gps(self, gps_info: dict, data: ExifData) -> None:
        """Convert GPS rational values to decimal degrees."""
        try:
            gps_lat = gps_info.get(2)  # GPSLatitude
            gps_lat_ref = gps_info.get(1)  # GPSLatitudeRef
            gps_lon = gps_info.get(4)  # GPSLongitude
            gps_lon_ref = gps_info.get(3)  # GPSLongitudeRef

            if gps_lat and gps_lon:
                data.gps_latitude = self._gps_to_decimal(gps_lat, gps_lat_ref)
                data.gps_longitude = self._gps_to_decimal(gps_lon, gps_lon_ref)
        except Exception:
            pass

    @staticmethod
    def _gps_to_decimal(values, ref) -> float:
        """Convert GPS coordinates from rational tuple to decimal degrees."""
        degrees = float(values[0])
        minutes = float(values[1]) if len(values) > 1 else 0.0
        seconds = float(values[2]) if len(values) > 2 else 0.0

        decimal = degrees + minutes / 60.0 + seconds / 3600.0

        # South or West => negative
        if ref in ('S', 'W'):
            decimal = -decimal

        return decimal
