"""Presenting results: console and Markdown report.

Because it is separate from the planner, changing how something is shown
cannot change what is done to the files.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from .models import (
    Category,
    ExecutionResult,
    FileInfo,
    MoveReason,
    OrganizePlan,
    PlannedMove,
)
from .paths import relative_to_root
from .projects import ProjectCandidate, ProjectMoveResult

_RULE = "=" * 60


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def plan_lines(plan: OrganizePlan, *, limit: int = 6) -> list[str]:
    """Plan summary: which folder gets what, with a few examples."""
    lines = [f"Plan for: {plan.root}", _RULE]
    if not plan.moves:
        lines.append("Nothing to move.")
    for folder, moves in plan.by_category().items():
        lines.append(f"{folder}/  ({len(moves)} file(s))")
        for move in moves[:limit]:
            if move.reason is MoveReason.DUPLICATE and move.duplicate_of is not None:
                original = relative_to_root(move.duplicate_of, plan.root)
                lines.append(f"    - {move.source.name}   (copy of {original})")
            else:
                lines.append(f"    - {move.source.name}")
        if len(moves) > limit:
            lines.append(f"    ... and {len(moves) - limit} more")

    duplicates = plan.duplicate_moves
    lines.append(_RULE)
    lines.append(
        f"{plan.scanned} file(s) checked · {len(plan.moves)} to move "
        f"({len(duplicates)} duplicate(s)) · {len(plan.skipped)} unchanged"
    )
    return lines


def undo_lines(plan: OrganizePlan, *, limit: int = 12) -> list[str]:
    """Summary of which folders would be emptied and where to."""
    lines = [f"Undo organization in: {plan.root}", _RULE]
    if not plan.moves:
        lines.append("No category folders to undo.")

    por_carpeta: dict[Path, list[PlannedMove]] = {}
    for move in plan.moves:
        por_carpeta.setdefault(move.source.parent, []).append(move)

    for folder, moves in sorted(por_carpeta.items())[:limit]:
        destino = relative_to_root(folder.parent, plan.root)
        lines.append(
            f"{relative_to_root(folder, plan.root)}  ->  {destino or '.'}/"
            f"   ({len(moves)} file(s))"
        )
    if len(por_carpeta) > limit:
        lines.append(f"    ... and {len(por_carpeta) - limit} more folder(s)")

    lines.append(_RULE)
    lines.append(
        f"{len(por_carpeta)} category folder(s) · {len(plan.moves)} file(s) to return"
        + (f" · {len(plan.skipped)} untouched" if plan.skipped else "")
    )
    return lines


def execution_lines(result: ExecutionResult) -> list[str]:
    verb = "Would move" if result.dry_run else "Moved"
    lines = [
        _RULE,
        "DRY RUN — no file has been touched" if result.dry_run else "Result",
        f"  {verb}: {result.moved}",
        f"  Duplicates to quarantine: {result.duplicates}",
        f"  Errors: {result.failed}",
    ]
    lines.extend(f"    ! {error}" for error in result.errors[:10])
    if result.failed > 10:
        lines.append(f"    ... and {result.failed - 10} more errors")
    lines.append(_RULE)
    return lines


def analysis_lines(
    grouped: dict[Category, list[FileInfo]], root: Path, *, limit: int = 5
) -> list[str]:
    lines = [f"Analysis of: {root}", _RULE]
    total = sum(len(files) for files in grouped.values())
    for category, files in grouped.items():
        size = human_size(sum(file.size for file in files))
        lines.append(f"{category.folder}  ({len(files)} file(s), {size})")
        for file in files[:limit]:
            lines.append(f"    - {file.name}  ({human_size(file.size)})")
        if len(files) > limit:
            lines.append(f"    ... and {len(files) - limit} more")
    lines.append(_RULE)
    lines.append(f"Total: {total} file(s) in {len(grouped)} category(ies)")
    return lines


def project_lines(candidates: Iterable[ProjectCandidate]) -> list[str]:
    candidates = list(candidates)
    lines = [f"Projects detected: {len(candidates)}", _RULE]
    for candidate in sorted(candidates, key=lambda c: str(c.path).lower()):
        lines.append(f"[{candidate.confidence:>6}] {candidate.path}")
        lines.append(f"         {candidate.describe()}")
    if not candidates:
        lines.append("None.")
    return lines


def project_move_lines(results: Iterable[ProjectMoveResult], *, dry_run: bool) -> list[str]:
    results = list(results)
    lines = [_RULE, "DRY RUN — nothing has been moved" if dry_run else "Result", ""]
    for result in results:
        mark = "OK " if result.status.is_success else "-- "
        detail = f"  ({result.detail})" if result.detail else ""
        lines.append(f"  {mark}{result.candidate.path.name}: {result.status.value}{detail}")

    moved = sum(1 for r in results if r.status.is_success)
    lines.extend(["", f"  {moved} of {len(results)} project(s) at the destination.", _RULE])
    return lines


def write_markdown_report(path: Path, plan: OrganizePlan, result: ExecutionResult) -> None:
    """Saves the full detail, which is truncated on the console."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Organization report",
        "",
        f"- Folder: `{plan.root}`",
        f"- Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Mode: {'dry run' if result.dry_run else 'real run'}",
        f"- Files checked: {plan.scanned}",
        f"- Moves: {len(plan.moves)} ({result.moved} applied, {result.failed} with errors)",
        f"- Duplicates in quarantine: {result.duplicates}",
        "",
    ]

    for folder, moves in plan.by_category().items():
        lines.extend([f"## {folder} ({len(moves)})", ""])
        for move in moves:
            source = relative_to_root(move.source, plan.root)
            if move.reason is MoveReason.DUPLICATE and move.duplicate_of is not None:
                original = relative_to_root(move.duplicate_of, plan.root)
                lines.append(f"- `{source}` — copy of `{original}`")
            else:
                lines.append(f"- `{source}`")
        lines.append("")

    if plan.skipped:
        lines.extend([f"## Unchanged ({len(plan.skipped)})", ""])
        lines.extend(
            f"- `{relative_to_root(item.file.path, plan.root)}` — {item.reason}"
            for item in plan.skipped
        )
        lines.append("")

    if result.errors:
        lines.extend([f"## Errors ({len(result.errors)})", ""])
        lines.extend(f"- {error}" for error in result.errors)
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
