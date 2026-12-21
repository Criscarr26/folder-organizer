"""Undoing an organization: returning files to their parent folder.

It exists because version 1.0 walked the whole tree and created category
folders inside any folder it touched. In an icon pack, for example,
`32x32/apps/*.png` ended up in `32x32/apps/Imágenes/*.png`, where no program
using the theme can find it anymore.

It reuses `OrganizePlan` and `PlanExecutor`, so it inherits the same
guarantees as `organize`: the simulation builds the real plan, and no file is
ever overwritten.
"""

from __future__ import annotations

import logging
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .duplicates import QUARANTINE_FOLDER
from .models import FileInfo, MoveReason, OrganizePlan, PlannedMove, SkippedFile
from .paths import unique_path
from .rules import Ruleset
from .scanner import DEFAULT_EXCLUDED_DIRS, ScanFilter

logger = logging.getLogger(__name__)


#: Folders that version 1.0 created and 2.0 no longer uses. Undoing this
#: program's organization includes undoing what it did in its youth: if they
#: were not here, an `Archivos/` from 2026 would stay untouched forever.
LEGACY_FOLDERS: frozenset[str] = frozenset({"Archivos", "Ejecutables"})


def undo_scan_filter(
    extra_dirs: set[str] | None = None,
    excluded_paths: set | None = None,
) -> ScanFilter:
    """Filter for undoing: it has to be able to *enter* the category folders.

    The `organize` filter excludes them to be idempotent; here they are
    exactly what we are looking for, including the duplicate quarantine.

    No file is protected by name or for being hidden either. The undo rule is
    "whatever is inside a category folder was put there by the organizer, so
    it goes back": version 1.0 did not respect hidden files, and if we skipped
    them here a `.env.example` or the `.cs` of an `obj/Debug` would stay inside
    forever.
    """
    # The filter is built by hand instead of with `ScanFilter.build`, because
    # build adds the default exclusions back and would undo the subtraction.
    excluded = (set(DEFAULT_EXCLUDED_DIRS) - {"_duplicados"}) | set(extra_dirs or ())
    return ScanFilter(
        excluded_dirs=frozenset(excluded),
        excluded_paths=frozenset(excluded_paths or ()),
        protected_filenames=frozenset(),
        protected_suffixes=frozenset(),
        skip_hidden=False,
    )


@dataclass(frozen=True)
class UndoCandidate:
    """A category folder that can be emptied into its parent."""

    folder: Path
    files: tuple[FileInfo, ...]
    sole_child: bool
    has_subfolders: bool

    @property
    def parent(self) -> Path:
        return self.folder.parent

    @property
    def confidence(self) -> str:
        """`sole_child` is the strong signature: the organizer made it.

        If the category folder is the only thing in its parent, it took all
        the contents. A folder created by hand (a project's
        `Resources/Imágenes`, for example) almost always lives next to
        siblings.
        """
        if self.sole_child and not self.has_subfolders:
            return "high"
        if self.sole_child or not self.has_subfolders:
            return "medium"
        return "low"


class UndoPlanner:
    """Finds category folders and plans returning their contents."""

    def __init__(
        self,
        ruleset: Ruleset,
        scan_filter: ScanFilter | None = None,
        *,
        only_sole_child: bool = False,
    ) -> None:
        self._folders = {name.casefold() for name in ruleset.folders}
        self._folders.add(QUARANTINE_FOLDER.casefold())
        self._folders.update(name.casefold() for name in LEGACY_FOLDERS)
        self._filter = scan_filter or undo_scan_filter()
        self._only_sole_child = only_sole_child

    def find(self, root: Path) -> list[UndoCandidate]:
        root = Path(root).resolve()
        candidates: list[UndoCandidate] = []

        for dirpath, dirnames, filenames in os.walk(root, topdown=True):
            current = Path(dirpath)
            dirnames[:] = [d for d in dirnames if self._filter.allows_dir(current / d)]
            if current == root or current.name.casefold() not in self._folders:
                continue

            files = self._readable_files(current, filenames)
            if not files:
                continue

            try:
                sole_child = len(os.listdir(current.parent)) == 1
            except OSError:
                sole_child = False

            candidates.append(
                UndoCandidate(
                    folder=current,
                    files=tuple(files),
                    sole_child=sole_child,
                    has_subfolders=bool(dirnames),
                )
            )

        # Deepest first: if there were nested categories, the inner one is
        # resolved before the outer one moves.
        candidates.sort(key=lambda c: len(c.folder.parts), reverse=True)
        return candidates

    def plan(self, root: Path) -> OrganizePlan:
        root = Path(root).resolve()
        plan = OrganizePlan(root=root)
        claimed: set[Path] = set()

        for candidate in self.find(root):
            if self._only_sole_child and not candidate.sole_child:
                for file in candidate.files:
                    plan.skipped.append(
                        SkippedFile(file, "the folder has siblings: it may be yours")
                    )
                continue

            for file in candidate.files:
                destination = unique_path(candidate.parent / file.name, claimed)
                claimed.add(destination)
                plan.moves.append(
                    PlannedMove(
                        source=file.path,
                        destination=destination,
                        category=candidate.folder.name,
                        reason=MoveReason.UNDO,
                    )
                )

        logger.info(
            "Undo: %d file(s) would go back to their parent folder, %d untouched.",
            len(plan.moves), len(plan.skipped),
        )
        return plan

    def _readable_files(self, directory: Path, names: list[str]) -> list[FileInfo]:
        files = []
        for name in sorted(names):
            path = directory / name
            if not self._filter.allows_file(path):
                continue
            try:
                files.append(FileInfo.from_path(path))
            except OSError as exc:
                logger.warning("Could not read %s: %s", path, exc)
        return files


def remove_empty_folders(plan: OrganizePlan, *, dry_run: bool = False) -> list[Path]:
    """Deletes the category folders left empty after undoing.

    It uses `rmdir`, which fails if anything is left inside: it cannot sweep
    away a file that was not moved.

    The read-only attribute is cleared first. On Windows, folders inside
    OneDrive very often carry it, and `rmdir` answers flatly with
    "Access is denied" even when the folder is empty.
    """
    folders = {move.source.parent for move in plan.moves}
    removed: list[Path] = []
    for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        if dry_run:
            removed.append(folder)
            continue
        try:
            folder.rmdir()
        except PermissionError:
            try:
                os.chmod(folder, stat.S_IWRITE)
                folder.rmdir()
            except OSError as exc:
                logger.debug("Could not delete %s: %s", folder, exc)
                continue
        except OSError as exc:
            logger.debug("The folder %s was not left empty: %s", folder, exc)
            continue
        removed.append(folder)
    return removed
