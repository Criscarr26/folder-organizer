"""Logging setup with the standard library.

The project used `loguru`; it switched to `logging` so the organizer does not
need to install anything. On a computer where `pip` sits behind a proxy that
breaks TLS, "needs no installation" is the difference between the tool
working and not working.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_CONSOLE_FORMAT = "%(message)s"
_FILE_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

_configured = False


def setup_logging(
    level: str = "INFO",
    log_file: Path | None = None,
    *,
    verbose: bool = False,
    force: bool = False,
) -> None:
    """Configures logging once per process.

    Calling it twice does not duplicate log lines, which is what used to happen
    when several configuration managers were built.
    """
    global _configured
    if _configured and not force:
        return

    resolved = logging.DEBUG if verbose else _parse_level(level)
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    root.setLevel(min(resolved, logging.INFO))

    console = logging.StreamHandler(stream=sys.stderr)
    console.setLevel(resolved)
    console.setFormatter(logging.Formatter(_CONSOLE_FORMAT))
    root.addHandler(console)

    if log_file is not None:
        try:
            log_file = Path(log_file)
            log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(logging.Formatter(_FILE_FORMAT))
            root.addHandler(file_handler)
        except OSError as exc:
            root.warning("Could not write the log to %s: %s", log_file, exc)

    _configured = True


def _parse_level(level: str) -> int:
    resolved = logging.getLevelName(str(level).upper())
    return resolved if isinstance(resolved, int) else logging.INFO
