"""Domain models of the organizer.

Everything in this module is immutable and free of side effects: it can be
built and compared in tests without touching the disk.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path


class MoveReason(str, Enum):
    """Why the planner proposed moving a file."""

    CLASSIFIED = "classified"
    DUPLICATE = "duplicate"
    UNDO = "returned to its folder"


@dataclass(frozen=True)
class Category:
    """A file category and the destination folder that goes with it."""

    name: str
    folder: str
    extensions: frozenset[str] = frozenset()


@dataclass(frozen=True)
class FileInfo:
    """File metadata, read from the disk only once."""

    path: Path
    size: int
    modified: datetime

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def extension(self) -> str:
        return self.path.suffix.lower()

    @classmethod
    def from_path(cls, path: Path) -> FileInfo:
        stat = path.stat()
        return cls(path, stat.st_size, datetime.fromtimestamp(stat.st_mtime))


@dataclass(frozen=True)
class PlannedMove:
    """A move that has been proposed but not applied yet."""

    source: Path
    destination: Path
    category: str
    reason: MoveReason = MoveReason.CLASSIFIED
    duplicate_of: Path | None = None


@dataclass(frozen=True)
class SkippedFile:
    """A file the planner decided not to touch, and why."""

    file: FileInfo
    reason: str


@dataclass
class OrganizePlan:
    """What would be moved and what would stay the same.

    It is all the executor needs, so `--dry-run` and the real run go through
    exactly the same decision code: the simulation cannot drift from what
    really happens.
    """

    root: Path
    moves: list[PlannedMove] = field(default_factory=list)
    skipped: list[SkippedFile] = field(default_factory=list)

    @property
    def scanned(self) -> int:
        return len(self.moves) + len(self.skipped)

    @property
    def duplicate_moves(self) -> list[PlannedMove]:
        return [move for move in self.moves if move.reason is MoveReason.DUPLICATE]

    def by_category(self) -> dict[str, list[PlannedMove]]:
        """Groups the moves by destination folder, in alphabetical order."""
        grouped: dict[str, list[PlannedMove]] = {}
        for move in self.moves:
            grouped.setdefault(move.category, []).append(move)
        return dict(sorted(grouped.items()))


@dataclass
class ExecutionResult:
    """What really happened when a plan was applied."""

    dry_run: bool = False
    moved: int = 0
    duplicates: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def failed(self) -> int:
        return len(self.errors)
