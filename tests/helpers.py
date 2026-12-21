"""Utilities shared by the tests."""

from __future__ import annotations

from pathlib import Path

from organizador.models import FileInfo


def write(path: Path, content: str | None = None) -> Path:
    """Creates the file (and its folders) with the given content.

    By default the content is the file's own name: that way two different
    files never turn out to be duplicates by accident, which is what would
    happen with one fixed content for all of them.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(path.name if content is None else content, encoding="utf-8")
    return path


def make_file_info(path: Path, content: str | None = None) -> FileInfo:
    return FileInfo.from_path(write(path, content))


def tree(root: Path) -> set[str]:
    """Relative paths of every file under `root`, with '/' as the separator."""
    return {
        str(item.relative_to(root)).replace("\\", "/")
        for item in root.rglob("*")
        if item.is_file()
    }
