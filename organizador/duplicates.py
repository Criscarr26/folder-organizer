"""Detecting duplicate files by content.

Two important decisions in this module:

* Files are grouped by size before hashing. Two files of different sizes
  cannot be equal, so most files are never read.
* Files that OneDrive keeps only in the cloud are not hashed. Reading them
  would force a download, and sorting a folder should not use up the user's
  disk or data.
"""

from __future__ import annotations

import hashlib
import logging
from enum import Enum
from pathlib import Path

from .models import FileInfo

logger = logging.getLogger(__name__)

#: Quarantine folder. Duplicates are moved here; they are never deleted.
QUARANTINE_FOLDER = "_Duplicados"

_CHUNK_SIZE = 1024 * 1024

# Windows attributes that mark a file as "cloud-only".
_FILE_ATTRIBUTE_OFFLINE = 0x00001000
_FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
_FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
_CLOUD_ATTRIBUTES = (
    _FILE_ATTRIBUTE_OFFLINE
    | _FILE_ATTRIBUTE_RECALL_ON_OPEN
    | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)


class DuplicatePolicy(str, Enum):
    """What to do with a file whose content already appeared earlier.

    There is no delete policy: the quarantine leaves the decision to delete in
    the hands of the user, who is the one who can judge which copy matters.
    """

    QUARANTINE = "quarantine"
    REPORT = "report"
    IGNORE = "ignore"


def is_cloud_placeholder(path: Path) -> bool:
    """True if the file is not downloaded (OneDrive Files On-Demand)."""
    try:
        attributes = getattr(path.stat(), "st_file_attributes", 0)
    except OSError:
        return False
    return bool(attributes & _CLOUD_ATTRIBUTES)


def file_digest(path: Path) -> str:
    """SHA-256 of the content, read in blocks so it is not loaded into memory."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


class DuplicateIndex:
    """Remembers what it has seen and answers whether a new file copies another."""

    def __init__(self) -> None:
        # size → [(path, hash or None if not computed yet)]
        self._by_size: dict[int, list[tuple[Path, str | None]]] = {}
        self.skipped_cloud: list[Path] = []

    def find_duplicate(self, file: FileInfo) -> Path | None:
        """Registers the file and returns the original if it was seen before.

        Empty files are not considered duplicates of each other: they are
        identical by definition and are almost always intentional markers.
        """
        if file.size == 0:
            return None

        bucket = self._by_size.setdefault(file.size, [])
        if not bucket:
            bucket.append((file.path, None))
            return None

        if is_cloud_placeholder(file.path):
            self.skipped_cloud.append(file.path)
            bucket.append((file.path, None))
            return None

        try:
            incoming = file_digest(file.path)
        except OSError as exc:
            logger.warning("Could not hash %s: %s", file.path, exc)
            bucket.append((file.path, None))
            return None

        for index, (path, known) in enumerate(bucket):
            if known is None:
                if is_cloud_placeholder(path):
                    self.skipped_cloud.append(path)
                    continue
                try:
                    known = file_digest(path)
                except OSError as exc:
                    logger.warning("Could not hash %s: %s", path, exc)
                    continue
                bucket[index] = (path, known)
            if known == incoming:
                return path

        bucket.append((file.path, incoming))
        return None
