"""Classification rules: which extension ends up in which folder."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from typing import Any

from .models import Category

logger = logging.getLogger(__name__)

FALLBACK_CATEGORY = Category(name="otros", folder="Otros")

#: Default rules. The format matches the configuration JSON, so `init-config`
#: can dump them as they are and the user can edit them. The folder names are
#: in Spanish because they are the folders the tool creates on disk.
DEFAULT_RULES: dict[str, dict[str, Any]] = {
    "imagenes": {
        "folder": "Imágenes",
        "extensions": [
            ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
            ".svg", ".heic", ".tif", ".tiff", ".ico",
        ],
    },
    "documentos": {
        "folder": "Documentos",
        "extensions": [
            ".pdf", ".doc", ".docx", ".txt", ".odt",
            ".rtf", ".md", ".tex", ".epub",
        ],
    },
    "hojas_de_calculo": {
        "folder": "Hojas de cálculo",
        "extensions": [".xls", ".xlsx", ".xlsm", ".csv", ".tsv", ".ods"],
    },
    "presentaciones": {
        "folder": "Presentaciones",
        "extensions": [".ppt", ".pptx", ".odp", ".key"],
    },
    "videos": {
        "folder": "Videos",
        "extensions": [".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v"],
    },
    "audio": {
        "folder": "Audio",
        "extensions": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"],
    },
    "comprimidos": {
        "folder": "Comprimidos",
        "extensions": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"],
    },
    "codigo": {
        "folder": "Código",
        "extensions": [
            ".py", ".ipynb", ".js", ".ts", ".tsx", ".jsx", ".java", ".cs",
            ".cpp", ".c", ".h", ".sql", ".html", ".css", ".sh", ".ps1",
            ".ino", ".gd", ".json", ".yml", ".yaml",
        ],
    },
    "instaladores": {
        "folder": "Instaladores",
        "extensions": [".exe", ".msi", ".msix", ".apk", ".deb", ".dmg"],
    },
}


class Ruleset:
    """An extension → category index, built only once.

    When an extension appears in several categories, the first one declared
    wins and a warning is logged: failing silently with contradictory rules is
    worse than a rule that is ignored in a predictable way.
    """

    def __init__(
        self,
        categories: Iterable[Category],
        fallback: Category | None = FALLBACK_CATEGORY,
    ) -> None:
        self.categories = tuple(categories)
        self.fallback = fallback
        self.extension_map: dict[str, Category] = {}
        for category in self.categories:
            for extension in category.extensions:
                key = extension.lower()
                existing = self.extension_map.get(key)
                if existing is not None:
                    logger.warning(
                        "Extension %s is in '%s' and in '%s'; '%s' will be used.",
                        key, existing.name, category.name, existing.name,
                    )
                    continue
                self.extension_map[key] = category

    @classmethod
    def from_mapping(
        cls,
        mapping: Mapping[str, Mapping[str, Any]],
        fallback: Category | None = FALLBACK_CATEGORY,
    ) -> Ruleset:
        """Builds a `Ruleset` from the structure of the configuration JSON."""
        categories = []
        for name, config in mapping.items():
            extensions = config.get("extensions", [])
            if isinstance(extensions, str):  # tolerates "extensions": ".pdf"
                extensions = [extensions]
            categories.append(
                Category(
                    name=name,
                    folder=str(config.get("folder", name)),
                    extensions=frozenset(str(ext).lower() for ext in extensions),
                )
            )
        return cls(categories, fallback)

    @classmethod
    def default(cls) -> Ruleset:
        return cls.from_mapping(DEFAULT_RULES)

    def category_for(self, extension: str) -> Category | None:
        """The category for an extension, or None if there is nowhere to put it.

        It returns None only when the ruleset was built without a catch-all.
        That is the difference between "what I do not recognize goes to Otros/"
        and "what I do not recognize is not touched", and it is needed to sort
        a folder where documents live next to things that must not move: the
        PNGs of an icon theme, the .dll files of a package, a project's code.
        """
        return self.extension_map.get(extension.lower(), self.fallback)

    @property
    def folders(self) -> frozenset[str]:
        """Names of the destination folders.

        The scanner excludes them so that running the organizer again on a
        folder that is already sorted does not reshuffle what is already in
        place.
        """
        nombres = [category.folder for category in self.categories]
        if self.fallback is not None:
            nombres.append(self.fallback.folder)
        return frozenset(nombres)

    def to_mapping(self) -> dict[str, dict[str, Any]]:
        return {
            category.name: {
                "folder": category.folder,
                "extensions": sorted(category.extensions),
            }
            for category in self.categories
        }
