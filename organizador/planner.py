"""Building the organization plan.

The planner decides; it moves nothing. All the logic that used to be mixed
with `shutil.move` lives here, where it can be tested and where `--dry-run`
cannot diverge from the real run, because both use this same plan.
"""

from __future__ import annotations

import logging
from pathlib import Path

from .classifier import FileClassifier
from .duplicates import QUARANTINE_FOLDER, DuplicateIndex, DuplicatePolicy
from .models import FileInfo, MoveReason, OrganizePlan, PlannedMove, SkippedFile
from .paths import unique_path
from .scanner import FileScanner, ScanMode

logger = logging.getLogger(__name__)


class OrganizePlanner:
    """Turns a folder into a list of proposed moves."""

    def __init__(
        self,
        classifier: FileClassifier,
        scanner: FileScanner,
        *,
        duplicate_policy: DuplicatePolicy = DuplicatePolicy.QUARANTINE,
        quarantine_folder: str = QUARANTINE_FOLDER,
    ) -> None:
        self._classifier = classifier
        self._scanner = scanner
        self._policy = duplicate_policy
        self._quarantine_folder = quarantine_folder

    def plan(self, root: Path, mode: ScanMode = ScanMode.LOOSE) -> OrganizePlan:
        root = Path(root).resolve()
        plan = OrganizePlan(root=root)
        index = DuplicateIndex()
        claimed: set[Path] = set()

        for anchor, files in self._scanner.groups(root, mode):
            self._plan_group(anchor, files, plan, index, claimed)

        if index.skipped_cloud:
            logger.info(
                "%d file(s) are cloud-only: they will be moved, but they were not "
                "checked for duplicates (that would mean downloading them).",
                len(index.skipped_cloud),
            )
        logger.info(
            "Plan ready: %d move(s), %d unchanged.",
            len(plan.moves), len(plan.skipped),
        )
        return plan

    def _plan_group(
        self,
        anchor: Path,
        files: list[FileInfo],
        plan: OrganizePlan,
        index: DuplicateIndex,
        claimed: set[Path],
    ) -> None:
        for file in files:
            # Classification comes first. A file the rules do not cover is not
            # touched at all, and that includes not sending it to the duplicate
            # quarantine: when sorting notes inside a folder that also holds an
            # installed program, its repeated .dll files and icons are
            # legitimate copies, and moving them breaks the installation.
            category = self._classifier.classify(file)
            if category is None:
                plan.skipped.append(SkippedFile(file, "its extension is not in the rules"))
                continue

            duplicate_of = self._duplicate_of(file, index)
            if duplicate_of is not None:
                self._plan_duplicate(anchor, file, duplicate_of, plan, claimed)
                continue

            target_folder = anchor / category.folder
            if file.path.parent == target_folder:
                plan.skipped.append(SkippedFile(file, "already in its folder"))
                continue

            destination = unique_path(target_folder / file.name, claimed)
            claimed.add(destination)
            plan.moves.append(
                PlannedMove(
                    source=file.path,
                    destination=destination,
                    category=category.folder,
                    reason=MoveReason.CLASSIFIED,
                )
            )

    def _plan_duplicate(
        self,
        anchor: Path,
        file: FileInfo,
        duplicate_of: Path,
        plan: OrganizePlan,
        claimed: set[Path],
    ) -> None:
        if self._policy is DuplicatePolicy.REPORT:
            plan.skipped.append(SkippedFile(file, f"duplicate of {duplicate_of.name}"))
            return

        destination = unique_path(anchor / self._quarantine_folder / file.name, claimed)
        claimed.add(destination)
        plan.moves.append(
            PlannedMove(
                source=file.path,
                destination=destination,
                category=self._quarantine_folder,
                reason=MoveReason.DUPLICATE,
                duplicate_of=duplicate_of,
            )
        )

    def _duplicate_of(self, file: FileInfo, index: DuplicateIndex) -> Path | None:
        if self._policy is DuplicatePolicy.IGNORE:
            return None
        return index.find_duplicate(file)
