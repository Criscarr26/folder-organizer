"""Loading configuration: environment variables and JSON rules.

Unlike the previous version, loading the configuration does not configure
logging as a side effect. That made creating two `ConfigManager` objects
duplicate the log lines; now whoever starts the application decides when to
configure logging, once.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from .duplicates import DuplicatePolicy
from .rules import DEFAULT_RULES, FALLBACK_CATEGORY, Ruleset

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_FILE = Path("config/rules.json")


@dataclass(frozen=True)
class Settings:
    """Run settings, resolved from the environment."""

    config_file: Path = DEFAULT_CONFIG_FILE
    log_level: str = "INFO"
    log_file: Path | None = None
    duplicate_policy: DuplicatePolicy = DuplicatePolicy.QUARANTINE
    projects_destination: Path | None = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        env = dict(os.environ if env is None else env)
        log_file = env.get("LOG_FILE") or None
        destination = env.get("PROJECTS_DESTINATION") or None
        return cls(
            config_file=Path(env.get("CONFIG_FILE") or DEFAULT_CONFIG_FILE),
            log_level=env.get("LOG_LEVEL", "INFO").upper(),
            log_file=Path(log_file) if log_file else None,
            duplicate_policy=_parse_policy(env.get("DUPLICATE_POLICY")),
            projects_destination=Path(destination) if destination else None,
        )


def _parse_policy(raw: str | None) -> DuplicatePolicy:
    if not raw:
        return DuplicatePolicy.QUARANTINE
    try:
        return DuplicatePolicy(raw.strip().lower())
    except ValueError:
        logger.warning("DUPLICATE_POLICY='%s' is not valid; using 'quarantine'.", raw)
        return DuplicatePolicy.QUARANTINE


def load_dotenv(path: Path = Path(".env")) -> None:
    """Loads a simple `.env` without external dependencies.

    Variables already present in the environment take priority: what the user
    types on the command line should not lose to a file.
    """
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not read %s: %s", path, exc)
        return

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def load_ruleset(config_file: Path | None, *, con_comodin: bool = True) -> Ruleset:
    """Reads the rules from the given JSON; uses the defaults if it cannot.

    A corrupt JSON warns and does not stop the run: the user wants their folder
    sorted, and the default rules are a reasonable result.

    With `con_comodin=False` (no catch-all), files whose extension does not
    appear in the rules stay where they are instead of going to `Otros/`.
    """
    comodin = FALLBACK_CATEGORY if con_comodin else None
    if config_file is None:
        return Ruleset.from_mapping(DEFAULT_RULES, comodin)

    path = Path(config_file)
    if not path.is_file():
        logger.info("No configuration at %s; using the default rules.", path)
        return Ruleset.from_mapping(DEFAULT_RULES, comodin)

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read %s (%s); using the default rules.", path, exc)
        return Ruleset.from_mapping(DEFAULT_RULES, comodin)

    if not isinstance(raw, dict) or not raw:
        logger.warning("%s does not contain a rules object; using the defaults.", path)
        return Ruleset.from_mapping(DEFAULT_RULES, comodin)

    logger.info("Rules loaded from %s (%d categories).", path, len(raw))
    return Ruleset.from_mapping(raw, comodin)


def write_default_config(path: Path, *, overwrite: bool = False) -> bool:
    """Writes the default rules. False if the file already existed."""
    path = Path(path)
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(DEFAULT_RULES, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return True
