"""Walking the disk: decides which files and folders are candidates.

Separating the walk from classification is what allows whole folders
(`.git`, `node_modules`, `Github repository`) to be excluded in a single
place, instead of repeating checks in every operation.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from .models import FileInfo

logger = logging.getLogger(__name__)


class ScanMode(str, Enum):
    """How to walk a path."""

    #: Only the files sitting directly in the root. It does not enter
    #: subfolders, so it cannot flatten an existing hierarchy.
    LOOSE = "loose"

    #: The whole tree, sorting each folder's files inside that same folder.
    #: It preserves the hierarchy (useful for one-folder-per-course layouts).
    PER_FOLDER = "per-folder"


#: Folders that are never entered: tool metadata, virtual environments,
#: downloaded dependencies and the duplicate quarantine.
DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset({
    ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".conda", "site-packages",
    "node_modules", "bower_components", "vendor",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".idea", ".vs", ".vscode", ".claude", ".cache",
    "dist", "build", ".next", ".nuxt", ".expo", ".gradle",
    "_duplicados",
    # The projects' destination: the organizer never reorders its contents.
    "github repository",
})

#: System files that would break something if moved.
PROTECTED_FILENAMES: frozenset[str] = frozenset({
    "desktop.ini", "thumbs.db", ".ds_store", "icon\r", "organizer.log",
})

#: Shortcuts and bookmarks: they point to something else from where they are,
#: so moving them sorts nothing; it only breaks the user's reference.
PROTECTED_SUFFIXES: frozenset[str] = frozenset({".lnk", ".url", ".tmp", ".crdownload", ".part"})


@dataclass(frozen=True)
class ScanFilter:
    """What may be touched. Case-insensitive comparisons (Windows)."""

    excluded_dirs: frozenset[str] = DEFAULT_EXCLUDED_DIRS
    excluded_paths: frozenset[Path] = frozenset()
    protected_filenames: frozenset[str] = PROTECTED_FILENAMES
    protected_suffixes: frozenset[str] = PROTECTED_SUFFIXES
    skip_hidden: bool = True

    _normalized_dirs: frozenset[str] = field(init=False, repr=False, compare=False)
    _normalized_paths: frozenset[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "_normalized_dirs", frozenset(d.casefold() for d in self.excluded_dirs)
        )
        object.__setattr__(
            self,
            "_normalized_paths",
            frozenset(os.path.normcase(os.path.abspath(p)) for p in self.excluded_paths),
        )

    @classmethod
    def build(
        cls,
        extra_dirs: frozenset[str] | set[str] | None = None,
        excluded_paths: frozenset[Path] | set[Path] | None = None,
    ) -> ScanFilter:
        """Combines the default exclusions with the ones the caller asks for."""
        return cls(
            excluded_dirs=DEFAULT_EXCLUDED_DIRS | frozenset(extra_dirs or ()),
            excluded_paths=frozenset(excluded_paths or ()),
        )

    def allows_dir(self, path: Path) -> bool:
        if path.name.casefold() in self._normalized_dirs:
            return False
        if self.skip_hidden and path.name.startswith("."):
            return False
        return not self._is_excluded_path(path)

    def allows_file(self, path: Path) -> bool:
        name = path.name
        if name.casefold() in self.protected_filenames:
            return False
        if path.suffix.casefold() in self.protected_suffixes:
            return False
        if self.skip_hidden and name.startswith("."):
            return False
        return not self._is_excluded_path(path)

    def _is_excluded_path(self, path: Path) -> bool:
        return os.path.normcase(os.path.abspath(path)) in self._normalized_paths


class FileScanner:
    """Produces `FileInfo` for the files the filter allows."""

    def __init__(self, scan_filter: ScanFilter | None = None) -> None:
        self._filter = scan_filter or ScanFilter()

    def groups(self, root: Path, mode: ScanMode) -> list[tuple[Path, list[FileInfo]]]:
        """Returns pairs of (anchor folder, files that belong to it).

        The anchor folder is where the category subfolders will be created.
        The whole tree is walked before returning anything, so that creating
        folders during the run does not change what is being walked.
        """
        if mode is ScanMode.LOOSE:
            files = self._files_in(root)
            return [(root, files)] if files else []
        return self._walk(root)

    def _walk(self, root: Path) -> list[tuple[Path, list[FileInfo]]]:
        groups: list[tuple[Path, list[FileInfo]]] = []
        for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=self._on_error):
            current = Path(dirpath)
            # Prune in place: os.walk does not enter what we remove from `dirnames`.
            dirnames[:] = sorted(d for d in dirnames if self._filter.allows_dir(current / d))
            files = self._files_in(current, filenames)
            if files:
                groups.append((current, files))
        return groups

    def _files_in(self, directory: Path, names: list[str] | None = None) -> list[FileInfo]:
        if names is None:
            try:
                names = [entry.name for entry in directory.iterdir() if entry.is_file()]
            except OSError as exc:
                logger.warning("Could not read the folder %s: %s", directory, exc)
                return []

        files: list[FileInfo] = []
        for name in sorted(names):
            path = directory / name
            if not self._filter.allows_file(path):
                continue
            try:
                files.append(FileInfo.from_path(path))
            except OSError as exc:  # broken links, permissions, path too long
                logger.warning("Could not read the file %s: %s", path, exc)
        return files

    @staticmethod
    def _on_error(exc: OSError) -> None:
        logger.warning("Could not walk %s: %s", getattr(exc, "filename", "?"), exc)
