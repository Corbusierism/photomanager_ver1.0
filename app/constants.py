"""Application-wide constants, enums, and configuration defaults."""

from enum import Enum
from pathlib import Path


class ThumbnailSize(Enum):
    SMALL = 128
    LARGE = 512


class EventType(Enum):
    GENERAL = "general"
    TRIP = "trip"
    RESEARCH = "research"
    FAMILY = "family"


class BrowseDimension(Enum):
    TIME = "time"
    EVENT = "event"


# File extensions recognized as photos
SUPPORTED_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.tiff', '.tif',
    '.webp', '.bmp', '.heic', '.heif', '.cr2',
    '.nef', '.arw', '.dng', '.orf', '.rw2',
}

# EXIF tags to try when extracting the date taken, in priority order
EXIF_DATE_TAGS = [
    'EXIF DateTimeOriginal',
    'EXIF DateTimeDigitized',
    'Image DateTime',
    'EXIF DateTime',
]

# Default paths
DATA_DIR = Path.home() / '.photo_manager'
DEFAULT_THUMBNAIL_DIR = DATA_DIR / 'thumbnails'
DEFAULT_DB_PATH = DATA_DIR / 'photo_manager.db'
DEFAULT_CONFIG_PATH = DATA_DIR / 'config.json'

# Month names for display and export
MONTH_NAMES = [
    '01_January', '02_February', '03_March', '04_April',
    '05_May', '06_June', '07_July', '08_August',
    '09_September', '10_October', '11_November', '12_December',
]

# Thumbnail JPEG quality
THUMBNAIL_QUALITY = 85

# Pagination
PHOTOS_PER_PAGE = 100
