#!/usr/bin/env python3
"""Crea una carpeta de prueba con archivos de varios tipos, para probar a mano.

Antes estos archivos estaban commiteados en `test_organize/`. Se sacaron del
repositorio por dos motivos:

  - Las pruebas automáticas nunca los usaron: crean sus propios archivos en un
    directorio temporal (`tmp_path`), así que eran peso muerto en cada clon.
  - Son justo el tipo de archivo suelto que el organizador mueve. Al ejecutar la
    herramienta sobre su propio repositorio, acababa reorganizándolos y
    ensuciando el estado de git.

Uso:
    python scripts/crear_carpeta_de_prueba.py [destino]

Por defecto crea `./test_organize`, que está en .gitignore.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Nombre -> contenido. El contenido es distinto en cada archivo a propósito: con
# el mismo texto en todos, el detector de duplicados los marcaría como copias y
# la prueba manual no enseñaría la clasificación normal.
ARCHIVOS = {
    "notes.txt": "Notas sueltas.",
    "document.pdf": "%PDF-1.4 documento de ejemplo",
    "report.docx": "Informe de ejemplo",
    "spreadsheet.xlsx": "Hoja de ejemplo",
    "image1.jpg": "imagen uno",
    "photo.png": "imagen dos",
    "song.mp3": "audio uno",
    "audio.wav": "audio dos",
    "movie.mkv": "video uno",
    "video.mp4": "video dos",
    "backup.zip": "comprimido uno",
    "archive.rar": "comprimido dos",
}


def main(argv: list[str]) -> int:
    destino = Path(argv[1]) if len(argv) > 1 else Path("test_organize")
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in ARCHIVOS.items():
        (destino / nombre).write_text(contenido, encoding="utf-8")
    print(f"{len(ARCHIVOS)} archivos creados en {destino.resolve()}")
    print("Pruébalo con:  python main.py analyze --path", destino)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
