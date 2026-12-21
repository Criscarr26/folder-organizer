"""Detecting and relocating code projects.

A project is not "a folder with .py files inside": a folder with a virtual
environment has thousands and is not a project. What identifies a project is
a marker file of its own (`package.json`, `pyproject.toml`, `.git`...) or its
own source code outside the dependency folders.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .executor import move_directory
from .paths import is_within
from .scanner import ScanFilter

logger = logging.getLogger(__name__)

#: Marker file → the technology it gives away.
PROJECT_MARKERS: dict[str, str] = {
    ".git": "git",
    "package.json": "Node.js",
    "requirements.txt": "Python",
    "pyproject.toml": "Python",
    "setup.py": "Python",
    "Pipfile": "Python",
    "environment.yml": "conda",
    "Cargo.toml": "Rust",
    "go.mod": "Go",
    "pom.xml": "Maven",
    "build.gradle": "Gradle",
    "composer.json": "PHP",
    "Gemfile": "Ruby",
    "project.godot": "Godot",
    "Dockerfile": "Docker",
    "CMakeLists.txt": "CMake",
}

#: Same as above, but by pattern instead of exact name.
MARKER_PATTERNS: dict[str, str] = {
    "*.sln": "Visual Studio",
    "*.csproj": ".NET",
    "*.ino": "Arduino",
    "*.uproject": "Unreal",
}

SOURCE_SUFFIXES: frozenset[str] = frozenset({
    ".py", ".ipynb", ".js", ".ts", ".tsx", ".jsx", ".java", ".cs", ".cpp",
    ".c", ".h", ".hpp", ".sql", ".gd", ".ino", ".rs", ".go", ".rb", ".php",
    ".swift", ".kt", ".m", ".r", ".sh", ".ps1",
})


class MoveStatus(str, Enum):
    MOVED = "moved"
    COPIED_NOT_REMOVED = "copied, but leftovers remain at the source"
    ALREADY_THERE = "already at the destination"
    CONFLICT = "a folder with that name already exists at the destination"
    INVALID = "invalid destination"
    ERROR = "error"

    @property
    def is_success(self) -> bool:
        """True if the files are at the destination, even if something is left behind."""
        return self in {MoveStatus.MOVED, MoveStatus.COPIED_NOT_REMOVED}


@dataclass(frozen=True)
class ProjectCandidate:
    """A folder that looks like a project, with the evidence that suggests it."""

    path: Path
    markers: tuple[str, ...]
    source_files: int

    @property
    def is_git_repo(self) -> bool:
        return "git" in self.markers

    @property
    def confidence(self) -> str:
        if self.is_git_repo or (self.markers and self.source_files):
            return "high"
        if self.markers or self.source_files >= 5:
            return "medium"
        return "low"

    def describe(self) -> str:
        parts = list(self.markers) or ["no markers"]
        return f"{', '.join(parts)} · {self.source_files} code file(s)"


@dataclass(frozen=True)
class ProjectMoveResult:
    candidate: ProjectCandidate
    status: MoveStatus
    destination: Path | None = None
    detail: str = ""


class ProjectDetector:
    """Looks for projects among the subfolders of one or more roots."""

    def __init__(
        self,
        scan_filter: ScanFilter | None = None,
        *,
        nested_depth: int = 3,
        monorepo_threshold: int = 2,
    ) -> None:
        self._filter = scan_filter or ScanFilter()
        self._nested_depth = nested_depth
        self._monorepo_threshold = monorepo_threshold

    def detect(self, root: Path) -> list[ProjectCandidate]:
        """Projects under `root`.

        If a subfolder is not a project, it looks one level further down: that
        finds `GD/genetic-dash-og` without dragging along the container folder,
        which may hold recordings and spreadsheets that are not part of the code.
        """
        root = Path(root)
        if not root.is_dir():
            logger.warning("The folder %s does not exist", root)
            return []
        return self._detect_in(root, depth=self._nested_depth)

    def _detect_in(self, folder: Path, depth: int) -> list[ProjectCandidate]:
        found: list[ProjectCandidate] = []
        for child in self._subdirectories(folder):
            candidate = self.inspect(child)
            if candidate is not None:
                found.append(candidate)
                continue
            if depth <= 1:
                continue

            nested = self._detect_in(child, depth - 1)
            if len(nested) >= self._monorepo_threshold:
                # Several sibling projects under a folder that is not a project:
                # it is a monorepo, and moving them separately would break it.
                found.append(self._as_monorepo(child, nested))
            else:
                found.extend(nested)
        return found

    def inspect(self, folder: Path) -> ProjectCandidate | None:
        """Examines one folder. Returns None if it does not look like a project.

        Only what sits at the first level of the folder counts. Looking further
        down would make any folder that *contains* a project look like a project
        itself, and too much would be moved.
        """
        if not folder.is_dir():
            return None
        markers = self._find_markers(folder)
        source_files = self._count_source_files(folder)
        if not markers and source_files == 0:
            return None
        return ProjectCandidate(
            path=folder, markers=tuple(sorted(set(markers))), source_files=source_files
        )

    @staticmethod
    def _as_monorepo(folder: Path, nested: list[ProjectCandidate]) -> ProjectCandidate:
        markers = {"monorepo"}
        for candidate in nested:
            markers.update(candidate.markers)
        return ProjectCandidate(
            path=folder,
            markers=tuple(sorted(markers)),
            source_files=sum(candidate.source_files for candidate in nested),
        )

    def _find_markers(self, folder: Path) -> list[str]:
        markers: list[str] = []
        if (folder / ".git").exists():
            markers.append(PROJECT_MARKERS[".git"])
        for name, technology in PROJECT_MARKERS.items():
            if name != ".git" and (folder / name).is_file():
                markers.append(technology)
        for pattern, technology in MARKER_PATTERNS.items():
            if any(folder.glob(pattern)):
                markers.append(technology)
        return markers

    @staticmethod
    def _count_source_files(folder: Path) -> int:
        try:
            entries = list(folder.iterdir())
        except OSError as exc:
            logger.warning("Could not read %s: %s", folder, exc)
            return 0
        return sum(
            1
            for entry in entries
            if entry.is_file() and entry.suffix.lower() in SOURCE_SUFFIXES
        )

    def _subdirectories(self, folder: Path) -> list[Path]:
        try:
            return sorted(
                child
                for child in folder.iterdir()
                if child.is_dir() and self._filter.allows_dir(child)
            )
        except OSError as exc:
            logger.warning("Could not read %s: %s", folder, exc)
            return []


class ProjectMover:
    """Moves project folders to the destination without overwriting anything.

    On a name collision it does not invent a new name: it warns and touches
    nothing. Two folders with the same name are usually two versions of the
    same project, and merging them blindly is exactly what must not happen.
    """

    def __init__(self, destination: Path, *, dry_run: bool = False) -> None:
        self.destination = Path(destination).resolve()
        self._dry_run = dry_run

    def move(self, candidate: ProjectCandidate) -> ProjectMoveResult:
        source = candidate.path.resolve()

        if is_within(source, self.destination):
            return ProjectMoveResult(candidate, MoveStatus.ALREADY_THERE)
        if is_within(self.destination, source):
            return ProjectMoveResult(
                candidate, MoveStatus.INVALID,
                detail="the destination is inside the folder that would be moved",
            )

        target = self.destination / source.name
        if target.exists():
            return ProjectMoveResult(
                candidate, MoveStatus.CONFLICT, destination=target,
                detail=f"{target} already exists",
            )

        try:
            fully_moved = move_directory(source, target, dry_run=self._dry_run)
        except OSError as exc:
            logger.error("Could not move %s: %s", source, exc)
            return ProjectMoveResult(candidate, MoveStatus.ERROR, detail=str(exc))

        if fully_moved:
            return ProjectMoveResult(candidate, MoveStatus.MOVED, destination=target)
        return ProjectMoveResult(
            candidate,
            MoveStatus.COPIED_NOT_REMOVED,
            destination=target,
            detail=f"check and delete by hand: {source}",
        )

    def move_all(self, candidates: list[ProjectCandidate]) -> list[ProjectMoveResult]:
        return [self.move(candidate) for candidate in candidates]
