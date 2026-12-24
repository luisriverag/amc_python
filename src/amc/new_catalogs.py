"""Choose the catalog to start with, and prepare new catalogs."""

from __future__ import annotations

from pathlib import Path

from .catalog import Catalog
from .custom_fields import custom_field_definitions
from .field_definitions import plan_definitions, working_namespace
from .preferences import GuiPreferences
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
    """Return an empty catalog with the custom fields of another one, or of a definition file."""
    incoming = load(source)
    if not custom_field_definitions(incoming.metadata):
        return Catalog()
    result = Catalog()
    # An AMC file keeps its fields in the native section only.
    if target.suffix.casefold() != ".amc":
        result.metadata[working_namespace(incoming, source)] = {}
    return plan_definitions(result, incoming, target).catalog
