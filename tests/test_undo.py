"""Tests for undoing an organization."""

from __future__ import annotations

import os
import stat

import pytest

from organizador.executor import PlanExecutor
from organizador.rules import Ruleset
from organizador.undo import UndoPlanner, remove_empty_folders, undo_scan_filter

from .helpers import tree, write


def undo(root, *, safe_only=False, dry_run=False):
    planner = UndoPlanner(
        Ruleset.default(), undo_scan_filter(), only_sole_child=safe_only
    )
    plan = planner.plan(root)
    result = PlanExecutor(dry_run=dry_run).execute(plan)
    removed = remove_empty_folders(plan, dry_run=dry_run)
    return plan, result, removed


def test_returns_files_to_their_parent_folder(tmp_path):
    # The real case: an icon pack where `apps/*.png` ended up in
    # `apps/Imágenes/*.png` and the theme stopped finding it.
    write(tmp_path / "apps" / "Imágenes" / "3d.png")
    write(tmp_path / "apps" / "Imágenes" / "Hardware.png")

    _, result, removed = undo(tmp_path)

    assert result.moved == 2
    assert tree(tmp_path) == {"apps/3d.png", "apps/Hardware.png"}
    assert len(removed) == 1


def test_organize_then_undo_leaves_everything_as_it_was(tmp_path):
    from organizador.classifier import FileClassifier
    from organizador.planner import OrganizePlanner
    from organizador.scanner import FileScanner, ScanFilter, ScanMode

    write(tmp_path / "foto.jpg")
    write(tmp_path / "informe.docx")
    write(tmp_path / "datos.xlsx")
    original = tree(tmp_path)

    ruleset = Ruleset.default()
    scan_filter = ScanFilter.build(extra_dirs=set(ruleset.folders))
    planner = OrganizePlanner(FileClassifier(ruleset), FileScanner(scan_filter))
    PlanExecutor().execute(planner.plan(tmp_path, ScanMode.LOOSE))
    assert tree(tmp_path) != original

    undo(tmp_path)

    assert tree(tmp_path) == original


def test_does_not_overwrite_when_the_parent_already_has_that_name(tmp_path):
    write(tmp_path / "carpeta" / "notas.txt", "the outer one")
    write(tmp_path / "carpeta" / "Documentos" / "notas.txt", "the inner one")

    _, result, _ = undo(tmp_path)

    assert result.errors == []
    assert tree(tmp_path) == {"carpeta/notas.txt", "carpeta/notas_1.txt"}
    contents = {
        (tmp_path / "carpeta" / n).read_text(encoding="utf-8")
        for n in ("notas.txt", "notas_1.txt")
    }
    assert contents == {"the outer one", "the inner one"}


def test_safe_only_respects_folders_that_have_siblings(tmp_path):
    # `Resources/Imágenes` in a WinForms project: legitimate, it has siblings.
    write(tmp_path / "Resources" / "Imágenes" / "build.png")
    write(tmp_path / "Resources" / "estilos.css")
    # This one does come from the organizer: it is the only thing in its parent.
    write(tmp_path / "apps" / "Imágenes" / "3d.png")

    plan, result, _ = undo(tmp_path, safe_only=True)

    assert result.moved == 1
    assert "Resources/Imágenes/build.png" in tree(tmp_path)
    assert "apps/3d.png" in tree(tmp_path)
    assert any("may be yours" in s.reason for s in plan.skipped)


def test_without_safe_only_folders_with_siblings_are_undone_too(tmp_path):
    write(tmp_path / "Resources" / "Imágenes" / "build.png")
    write(tmp_path / "Resources" / "estilos.css")

    _, result, _ = undo(tmp_path)

    assert result.moved == 1
    assert tree(tmp_path) == {"Resources/build.png", "Resources/estilos.css"}


def test_dry_run_touches_nothing(tmp_path):
    write(tmp_path / "apps" / "Imágenes" / "3d.png")
    before = tree(tmp_path)

    plan, result, removed = undo(tmp_path, dry_run=True)

    assert tree(tmp_path) == before
    assert len(plan.moves) == 1
    assert result.moved == 1  # what it would do
    assert len(removed) == 1


def test_also_undoes_the_duplicate_quarantine(tmp_path):
    write(tmp_path / "_Duplicados" / "copia.txt")

    _, result, _ = undo(tmp_path)

    assert result.moved == 1
    assert tree(tmp_path) == {"copia.txt"}


def test_undoes_the_version_1_folders(tmp_path):
    # `Archivos` and `Ejecutables` were 1.0 categories and disappeared in 2.0.
    # Without knowing them, undo would leave behind what that version broke.
    write(tmp_path / "descargas" / "Archivos" / "backup.zip")
    write(tmp_path / "programas" / "Ejecutables" / "setup.exe")

    _, result, _ = undo(tmp_path)

    assert result.moved == 2
    assert tree(tmp_path) == {"descargas/backup.zip", "programas/setup.exe"}


@pytest.mark.skipif(
    os.name != "nt",
    reason="The Windows read-only attribute has no POSIX equivalent: there "
           "`chmod(dir, S_IREAD)` removes the execute bit and does not even allow "
           "reading what is inside, which is a different scenario.",
)
def test_deletes_the_folder_even_when_read_only(tmp_path):
    # Folders inside OneDrive often carry the read-only attribute, and
    # `rmdir` answers "Access is denied" even when they are empty.
    write(tmp_path / "apps" / "Imágenes" / "3d.png")
    os.chmod(tmp_path / "apps" / "Imágenes", stat.S_IREAD)

    _, result, removed = undo(tmp_path)

    assert result.moved == 1
    assert len(removed) == 1
    assert not (tmp_path / "apps" / "Imágenes").exists()


def test_a_long_path_does_not_prevent_shortening_it(tmp_path):
    # Undo always shortens the path. Rejecting the move because of its length
    # left the file trapped in the very folder that was being emptied.
    from organizador.executor import PlanExecutor
    from organizador.models import MoveReason, OrganizePlan, PlannedMove

    long_name = "n" * 120
    source = write(tmp_path / long_name / "Documentos" / f"{long_name}.pdf")
    destination = tmp_path / long_name / f"{long_name}.pdf"
    assert len(str(destination)) > 255, "the test case needs a long path"

    plan = OrganizePlan(root=tmp_path)
    plan.moves.append(PlannedMove(source, destination, "Documentos", MoveReason.UNDO))
    result = PlanExecutor().execute(plan)

    assert result.errors == []
    assert result.moved == 1


def test_also_returns_hidden_files(tmp_path):
    # 1.0 did not respect hidden files, so it moved them too. If undo skipped
    # them, a `.env.example` would stay inside `Otros/` forever.
    write(tmp_path / "proyecto" / "Otros" / ".env.example")
    write(tmp_path / "proyecto" / "Otros" / ".gitignore")

    _, result, removed = undo(tmp_path)

    assert result.moved == 2
    assert tree(tmp_path) == {"proyecto/.env.example", "proyecto/.gitignore"}
    assert len(removed) == 1


def test_does_not_touch_folders_that_are_not_categories(tmp_path):
    write(tmp_path / "Facturas" / "enero.pdf")

    plan, _, _ = undo(tmp_path)

    assert plan.moves == []
    assert tree(tmp_path) == {"Facturas/enero.pdf"}


def test_a_folder_with_subfolders_is_emptied_but_not_deleted(tmp_path):
    write(tmp_path / "Documentos" / "suelto.pdf")
    write(tmp_path / "Documentos" / "subcarpeta" / "dentro.pdf")

    _, result, removed = undo(tmp_path)

    assert result.moved == 1
    assert removed == []  # it still has the subfolder, rmdir fails and it stays
    assert tree(tmp_path) == {"suelto.pdf", "Documentos/subcarpeta/dentro.pdf"}


def test_does_not_enter_tool_folders(tmp_path):
    write(tmp_path / ".git" / "Documentos" / "interno.txt")
    write(tmp_path / "node_modules" / "Otros" / "paquete.js")

    plan, _, _ = undo(tmp_path)

    assert plan.moves == []
