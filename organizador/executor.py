"""Applying a plan to the disk.

This is the only module that writes. Each move is isolated: if one fails, it
is recorded and the rest continue, instead of leaving the folder half sorted.
"""

from __future__ import annotations

import logging
import os
import shutil
import stat
import sys
from pathlib import Path

from .models import ExecutionResult, MoveReason, OrganizePlan, PlannedMove
from .paths import MAX_PATH_LENGTH, is_too_long

logger = logging.getLogger(__name__)


class PlanExecutor:
    """Runs the moves of an `OrganizePlan`."""

    def __init__(self, *, dry_run: bool = False) -> None:
        self._dry_run = dry_run

    def execute(self, plan: OrganizePlan) -> ExecutionResult:
        result = ExecutionResult(dry_run=self._dry_run)
        for move in plan.moves:
            try:
                self._apply(move)
            except OSError as exc:
                logger.error("Could not move %s: %s", move.source, exc)
                result.errors.append(f"{move.source.name}: {exc}")
                continue
            if move.reason is MoveReason.DUPLICATE:
                result.duplicates += 1
            else:
                result.moved += 1
        return result

    def _apply(self, move: PlannedMove) -> None:
        prefix = "[dry run] " if self._dry_run else ""
        logger.info("%s%s → %s/", prefix, move.source.name, move.destination.parent.name)
        if self._dry_run:
            return

        if not move.source.exists():
            raise FileNotFoundError(f"the file no longer exists ({move.source})")
        # It only gets in the way if the destination is LONGER than the source.
        # If the source already exists at that length, the system tolerates it,
        # and when undoing an organization the destination is always shorter:
        # rejecting it left files trapped in the folder being emptied.
        if is_too_long(move.destination) and len(str(move.destination)) > len(str(move.source)):
            raise OSError(
                f"the destination path is longer than {MAX_PATH_LENGTH} characters "
                f"({len(str(move.destination))})"
            )

        move.destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(move.source), str(move.destination))


def remove_tree(path: Path) -> bool:
    """Deletes a folder tree. Returns False if anything is left.

    `shutil.rmtree` gets stuck on Windows with read-only files, which is
    exactly what lives inside `.git/objects` and many dependencies. Here the
    attribute is cleared and the delete retried, and if something is still
    locked (a process holding the file open) it warns instead of assuming the
    delete worked.
    """

    def handle(func, target, _exc) -> None:
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError as exc:
            logger.warning("Could not delete %s: %s", target, exc)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=handle)
    else:
        shutil.rmtree(path, onerror=handle)
    return not Path(path).exists()


def move_directory(source: Path, destination: Path, *, dry_run: bool = False) -> bool:
    """Moves a whole folder. Used when relocating projects.

    Returns True if the source ended up empty, and False if the copy is
    complete but the source could not be fully deleted. Telling the two apart
    matters: treating a correct copy as a failure would lead the user to retry
    and to think their files did not arrive, when they did.
    """
    if dry_run:
        logger.info("[dry run] folder %s → %s", source.name, destination)
        return True

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        # On the same volume this is instant, without copying a single byte.
        os.rename(source, destination)
        return True
    except OSError as exc:
        logger.debug("Could not rename (%s); copying and deleting the source.", exc)

    shutil.copytree(source, destination, symlinks=True)
    return remove_tree(source)
