"""Automatic folder organizer.

Sorts files by type and gathers code projects into a single folder.
No external dependencies: only the Python standard library.

Package structure, from the inside out:

* `models`, `rules`, `paths` — data and utilities, no side effects.
* `scanner`, `classifier`, `duplicates` — read the disk and decide what is what.
* `planner` — turns a folder into a list of proposed moves.
* `executor` — the only module that writes.
* `projects` — detects and relocates project folders.
* `settings`, `logging_setup`, `reporting`, `cli` — input and output.
"""

__version__ = "2.2.1"
__all__ = ["__version__"]
