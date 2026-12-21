#!/usr/bin/env python3
"""Creates a test folder with files of several types, for manual testing.

These files used to be committed in `test_organize/`. They were taken out of
the repository for two reasons:

  - The automated tests never used them: they create their own files in a
    temporary directory (`tmp_path`), so they were dead weight in every clone.
  - They are exactly the kind of loose file the organizer moves. Running the
    tool on its own repository ended up reorganizing them and dirtying the
    git state.

Usage:
    python scripts/crear_carpeta_de_prueba.py [destination]

By default it creates `./test_organize`, which is in .gitignore.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Name -> content. The content differs on purpose for each file: with the
# same text in all of them, the duplicate detector would mark them as copies
# and the manual test would not show the normal classification.
ARCHIVOS = {
    "notes.txt": "Loose notes.",
    "document.pdf": "%PDF-1.4 sample document",
    "report.docx": "Sample report",
    "spreadsheet.xlsx": "Sample sheet",
    "image1.jpg": "image one",
    "photo.png": "image two",
    "song.mp3": "audio one",
    "audio.wav": "audio two",
    "movie.mkv": "video one",
    "video.mp4": "video two",
    "backup.zip": "archive one",
    "archive.rar": "archive two",
}


def main(argv: list[str]) -> int:
    destino = Path(argv[1]) if len(argv) > 1 else Path("test_organize")
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in ARCHIVOS.items():
        (destino / nombre).write_text(contenido, encoding="utf-8")
    print(f"{len(ARCHIVOS)} files created in {destino.resolve()}")
    print("Try it with:  python main.py analyze --path", destino)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
