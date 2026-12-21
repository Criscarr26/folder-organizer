"""Tests for the presentation layer.

This module had no tests of its own: it was only exercised indirectly through
the CLI, and that is how a `PlannedMove` used in an annotation without being
imported slipped in. It never failed at run time because the module uses
`from __future__ import annotations`, but it was a missing name. These tests
call the functions directly so that a failure like that shows up here and not
in production.
"""

from __future__ import annotations

from pathlib import Path

from organizador.models import (
    Category,
    ExecutionResult,
    FileInfo,
    MoveReason,
    OrganizePlan,
    PlannedMove,
    SkippedFile,
)
from organizador.reporting import (
    analysis_lines,
    execution_lines,
    human_size,
    plan_lines,
    undo_lines,
    write_markdown_report,
)

from .helpers import write


def _organize_plan(root: Path) -> OrganizePlan:
    plan = OrganizePlan(root=root)
    plan.moves.append(
        PlannedMove(root / "a.pdf", root / "Documentos" / "a.pdf", "Documentos")
    )
    plan.moves.append(
        PlannedMove(
            root / "copia.pdf",
            root / "Duplicados" / "copia.pdf",
            "Duplicados",
            MoveReason.DUPLICATE,
            duplicate_of=root / "a.pdf",
        )
    )
    return plan


def _undo_plan(root: Path, folders: int = 2) -> OrganizePlan:
    plan = OrganizePlan(root=root)
    for i in range(folders):
        source = root / f"p{i}" / "Documentos" / f"{i}.pdf"
        plan.moves.append(
            PlannedMove(source, root / f"p{i}" / f"{i}.pdf", "Documentos", MoveReason.UNDO)
        )
    return plan


# --- human_size ---------------------------------------------------------------

def test_human_size_scales_by_unit():
    assert human_size(0) == "0 B"
    assert human_size(512) == "512 B"
    assert human_size(2048) == "2.0 KB"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"


# --- plan_lines ---------------------------------------------------------------

def test_plan_lines_names_the_original_of_each_duplicate(tmp_path):
    lines = "\n".join(plan_lines(_organize_plan(tmp_path)))
    assert "Documentos/" in lines
    assert "copy of" in lines, "a duplicate must say which file it copies"


def test_plan_lines_says_when_there_is_nothing_to_move(tmp_path):
    lines = plan_lines(OrganizePlan(root=tmp_path))
    assert any("Nothing to move" in line for line in lines)


def test_plan_lines_truncates_the_list_with_limit(tmp_path):
    plan = OrganizePlan(root=tmp_path)
    for i in range(10):
        plan.moves.append(
            PlannedMove(tmp_path / f"{i}.pdf", tmp_path / "Documentos" / f"{i}.pdf", "Documentos")
        )
    lines = "\n".join(plan_lines(plan, limit=3))
    assert "... and 7 more" in lines


# --- undo_lines (the function that had the missing import) ---------------------

def test_undo_lines_groups_by_source_folder(tmp_path):
    lines = "\n".join(undo_lines(_undo_plan(tmp_path, folders=2)))
    assert "->" in lines
    assert "2 category folder(s)" in lines
    assert "2 file(s) to return" in lines


def test_undo_lines_says_when_there_is_nothing_to_undo(tmp_path):
    lines = undo_lines(OrganizePlan(root=tmp_path))
    assert any("No category folders to undo" in line for line in lines)


def test_undo_lines_truncates_with_limit(tmp_path):
    lines = "\n".join(undo_lines(_undo_plan(tmp_path, folders=5), limit=2))
    assert "... and 3 more folder(s)" in lines


# --- execution_lines ----------------------------------------------------------

def test_execution_lines_tells_a_dry_run_from_a_real_run():
    simulated = "\n".join(execution_lines(ExecutionResult(dry_run=True, moved=3)))
    real = "\n".join(execution_lines(ExecutionResult(dry_run=False, moved=3)))
    assert simulated != real, "a dry run must not read the same as a real move"


def test_execution_lines_shows_the_errors():
    result = ExecutionResult(moved=1, errors=["could not move x.pdf"])
    assert any("x.pdf" in line for line in execution_lines(result))


# --- analysis_lines -----------------------------------------------------------

_DOCUMENTS = Category("documentos", "Documentos", frozenset({".pdf"}))


def test_analysis_lines_summarizes_each_category_with_its_size(tmp_path):
    grouped = {
        _DOCUMENTS: [
            FileInfo.from_path(write(tmp_path / "a.pdf", "x" * 2048)),
            FileInfo.from_path(write(tmp_path / "b.pdf", "y" * 1024)),
        ]
    }
    lines = "\n".join(analysis_lines(grouped, tmp_path))

    assert "Documentos  (2 file(s), 3.0 KB)" in lines
    assert "a.pdf" in lines and "b.pdf" in lines
    assert "Total: 2 file(s) in 1 category(ies)" in lines


def test_analysis_lines_truncates_with_limit(tmp_path):
    files = [FileInfo.from_path(write(tmp_path / f"{i}.pdf")) for i in range(8)]
    lines = "\n".join(analysis_lines({_DOCUMENTS: files}, tmp_path, limit=3))
    assert "... and 5 more" in lines


# --- write_markdown_report ----------------------------------------------------

def test_the_markdown_report_is_written_and_readable(tmp_path):
    plan = _organize_plan(tmp_path)
    plan.skipped.append(
        SkippedFile(FileInfo.from_path(write(tmp_path / "quieto.txt")), "rule does not apply")
    )
    destination = tmp_path / "salida" / "informe.md"

    write_markdown_report(destination, plan, ExecutionResult(moved=2))

    text = destination.read_text(encoding="utf-8")
    assert destination.exists(), "it must also create the intermediate folders"
    assert text.startswith("# Organization report")
    assert str(plan.root) in text
    assert "quieto.txt" in text, "untouched files must appear in the report"


def test_the_report_says_when_it_was_a_dry_run(tmp_path):
    destination = tmp_path / "informe.md"
    write_markdown_report(destination, _organize_plan(tmp_path), ExecutionResult(dry_run=True))
    assert "dry run" in destination.read_text(encoding="utf-8")
