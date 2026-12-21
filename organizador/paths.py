"""Path utilities shared by the planner and the mover.

Windows is case-insensitive and its classic path limit is 260 characters;
both are handled here, once.
"""

from __future__ import annotations

import os
from collections.abc import Container
from pathlib import Path

#: Margin under the classic Windows limit (260), leaving room for the name.
MAX_PATH_LENGTH = 255


def is_within(path: Path, parent: Path) -> bool:
    """True if `path` is `parent` or inside it, ignoring case."""
    path_norm = os.path.normcase(os.path.abspath(path))
    parent_norm = os.path.normcase(os.path.abspath(parent))
    return path_norm == parent_norm or path_norm.startswith(parent_norm + os.sep)


def unique_path(preferred: Path, claimed: Container[Path] = frozenset()) -> Path:
    """A free destination based on `preferred`, adding `_1`, `_2`...

    `claimed` holds destinations already reserved by the current plan. Without
    that set the plan would give the same name to two files and the
    simulation would lie about the real result.
    """
    candidate = preferred
    counter = 1
    while candidate in claimed or candidate.exists():
        candidate = preferred.with_name(f"{preferred.stem}_{counter}{preferred.suffix}")
        counter += 1
    return candidate


def relative_to_root(path: Path, root: Path) -> str:
    """Path relative to `root` for display; the absolute one if it is outside."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def is_too_long(path: Path) -> bool:
    return len(str(path)) > MAX_PATH_LENGTH
