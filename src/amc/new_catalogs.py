"""Choose the catalog to start with, and prepare new catalogs."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from .catalog import Catalog
from .preferences import GuiPreferences
from .schema_review import DEFAULTS
from .storage import load


def startup_path(preferences: GuiPreferences, default: Path) -> Path:
    """Return the catalog that the desktop opens. A missing file gives the standard one."""
    options = preferences.options
    wanted = ""
    if preferences.reopen_last or options.start_with == "last":
        wanted = preferences.last_catalog
    elif options.start_with == "chosen":
        wanted = options.start_catalog
    elif options.start_with == "empty":
        return unused_path(default)
    return Path(wanted) if wanted and Path(wanted).is_file() else default


def unused_path(default: Path) -> Path:
    """Return a new name beside the standard catalog. The first change creates the file."""
    number = 1
    while True:
        path = default.with_name(f"New catalog {number}{default.suffix}")
        if not path.exists() and not path.is_symlink():
            return path
        number += 1


def with_fields_of(source: Path, target: Path) -> Catalog:
    """Return an empty catalog with the custom fields and their defaults of another one."""
    metadata = load(source).metadata
    result = Catalog()
    for namespace in ("native", "amc_xml"):
        section = metadata.get(namespace)
        fields = section.get("custom_fields") if isinstance(section, dict) else None
        if not isinstance(fields, list) or not fields:
            continue
        # An AMC file keeps its fields in the native section only.
        place = "native" if target.suffix.casefold() == ".amc" else namespace
        if place in result.metadata:
            continue
        result.metadata[place] = {"custom_fields": deepcopy(fields)}
        defaults = metadata.get(DEFAULTS)
        if isinstance(defaults, dict) and isinstance(defaults.get(namespace), dict):
            stored = result.metadata.setdefault(DEFAULTS, {})
            assert isinstance(stored, dict)
            stored[place] = dict(defaults[namespace])
    return result
