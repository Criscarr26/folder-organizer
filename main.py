#!/usr/bin/env python3
"""Entry point of the Automatic Folder Organizer.

    python main.py organize --path "C:/path" --dry-run
    python main.py move-projects --path "C:/path" --destination "C:/Github repository"
"""

from organizador.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
