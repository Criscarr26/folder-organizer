"""Pruebas de la capa de presentación.

Este módulo no tenía pruebas propias: sólo se ejercitaba de rebote desde el CLI,
y así se coló un `PlannedMove` usado en una anotación sin estar importado. No
llegaba a fallar en ejecución porque el módulo usa `from __future__ import
annotations`, pero era un nombre inexistente. Estas pruebas llaman directamente
a las funciones para que un fallo así salte aquí y no en producción.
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


def _plan_de_organizacion(root: Path) -> OrganizePlan:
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


def _plan_de_deshacer(root: Path, carpetas: int = 2) -> OrganizePlan:
    plan = OrganizePlan(root=root)
    for i in range(carpetas):
        origen = root / f"p{i}" / "Documentos" / f"{i}.pdf"
        plan.moves.append(
            PlannedMove(origen, root / f"p{i}" / f"{i}.pdf", "Documentos", MoveReason.UNDO)
        )
    return plan


# --- human_size ---------------------------------------------------------------

def test_human_size_escala_por_unidad():
    assert human_size(0) == "0 B"
    assert human_size(512) == "512 B"
    assert human_size(2048) == "2.0 KB"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"


# --- plan_lines ---------------------------------------------------------------

def test_plan_lines_menciona_el_original_de_cada_duplicado(tmp_path):
    lineas = "\n".join(plan_lines(_plan_de_organizacion(tmp_path)))
    assert "Documentos/" in lineas
    assert "copia de" in lineas, "un duplicado debe decir de qué archivo es copia"


def test_plan_lines_avisa_cuando_no_hay_nada_que_mover(tmp_path):
    lineas = plan_lines(OrganizePlan(root=tmp_path))
    assert any("No hay nada que mover" in linea for linea in lineas)


def test_plan_lines_recorta_la_lista_con_limit(tmp_path):
    plan = OrganizePlan(root=tmp_path)
    for i in range(10):
        plan.moves.append(
            PlannedMove(tmp_path / f"{i}.pdf", tmp_path / "Documentos" / f"{i}.pdf", "Documentos")
        )
    lineas = "\n".join(plan_lines(plan, limit=3))
    assert "... y 7 más" in lineas


# --- undo_lines (la función donde estaba el nombre sin importar) ---------------

def test_undo_lines_agrupa_por_carpeta_de_origen(tmp_path):
    lineas = "\n".join(undo_lines(_plan_de_deshacer(tmp_path, carpetas=2)))
    assert "->" in lineas
    assert "2 carpeta(s) de categoría" in lineas
    assert "2 archivo(s) a devolver" in lineas


def test_undo_lines_avisa_cuando_no_hay_nada_que_deshacer(tmp_path):
    lineas = undo_lines(OrganizePlan(root=tmp_path))
    assert any("No hay carpetas de categoría que deshacer" in linea for linea in lineas)


def test_undo_lines_recorta_con_limit(tmp_path):
    lineas = "\n".join(undo_lines(_plan_de_deshacer(tmp_path, carpetas=5), limit=2))
    assert "... y 3 carpeta(s) más" in lineas


# --- execution_lines ----------------------------------------------------------

def test_execution_lines_distingue_simulacion_de_ejecucion_real():
    simulado = "\n".join(execution_lines(ExecutionResult(dry_run=True, moved=3)))
    real = "\n".join(execution_lines(ExecutionResult(dry_run=False, moved=3)))
    assert simulado != real, "una simulación no puede leerse igual que un movimiento real"


def test_execution_lines_muestra_los_errores():
    resultado = ExecutionResult(moved=1, errors=["no se pudo mover x.pdf"])
    assert any("x.pdf" in linea for linea in execution_lines(resultado))


# --- analysis_lines -----------------------------------------------------------

_DOCUMENTOS = Category("documentos", "Documentos", frozenset({".pdf"}))


def test_analysis_lines_resume_cada_categoria_con_su_tamano(tmp_path):
    agrupado = {
        _DOCUMENTOS: [
            FileInfo.from_path(write(tmp_path / "a.pdf", "x" * 2048)),
            FileInfo.from_path(write(tmp_path / "b.pdf", "y" * 1024)),
        ]
    }
    lineas = "\n".join(analysis_lines(agrupado, tmp_path))

    assert "Documentos  (2 archivo(s), 3.0 KB)" in lineas
    assert "a.pdf" in lineas and "b.pdf" in lineas
    assert "Total: 2 archivo(s) en 1 categoría(s)" in lineas


def test_analysis_lines_recorta_con_limit(tmp_path):
    archivos = [FileInfo.from_path(write(tmp_path / f"{i}.pdf")) for i in range(8)]
    lineas = "\n".join(analysis_lines({_DOCUMENTOS: archivos}, tmp_path, limit=3))
    assert "... y 5 más" in lineas


# --- write_markdown_report ----------------------------------------------------

def test_el_informe_markdown_se_escribe_y_es_legible(tmp_path):
    plan = _plan_de_organizacion(tmp_path)
    plan.skipped.append(
        SkippedFile(FileInfo.from_path(write(tmp_path / "quieto.txt")), "regla no aplicable")
    )
    destino = tmp_path / "salida" / "informe.md"

    write_markdown_report(destino, plan, ExecutionResult(moved=2))

    texto = destino.read_text(encoding="utf-8")
    assert destino.exists(), "debe crear también las carpetas intermedias"
    assert texto.startswith("# Informe de organización")
    assert str(plan.root) in texto
    assert "quieto.txt" in texto, "los archivos sin tocar deben aparecer en el informe"


def test_el_informe_indica_cuando_fue_una_simulacion(tmp_path):
    destino = tmp_path / "informe.md"
    write_markdown_report(destino, _plan_de_organizacion(tmp_path), ExecutionResult(dry_run=True))
    assert "simulación" in destino.read_text(encoding="utf-8")
