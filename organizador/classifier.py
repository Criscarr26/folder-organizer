"""File classification. A pure function over a `Ruleset`."""

from __future__ import annotations

from .models import Category, FileInfo
from .rules import Ruleset


class FileClassifier:
    """Maps a file to the category it belongs to.

    It does not touch the disk: it receives a `FileInfo` already read. That
    way the whole rule table can be tested without creating a single file.
    """

    def __init__(self, ruleset: Ruleset) -> None:
        self.ruleset = ruleset

    def classify(self, file: FileInfo) -> Category | None:
        """The file's category, or None if no rule covers it."""
        return self.ruleset.category_for(file.extension)

    def summarize(self, files: list[FileInfo]) -> dict[Category, list[FileInfo]]:
        """Groups files by category, for the `analyze` command.

        Files without a category do not appear: the command reports what would
        be moved, and those stay where they are.
        """
        grouped: dict[Category, list[FileInfo]] = {}
        for file in files:
            category = self.classify(file)
            if category is not None:
                grouped.setdefault(category, []).append(file)
        return dict(sorted(grouped.items(), key=lambda item: item[0].folder))
