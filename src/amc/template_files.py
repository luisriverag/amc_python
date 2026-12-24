"""The list of recently used HTML templates, kept in the desktop preferences."""

from __future__ import annotations

import os
from dataclasses import replace
from typing import TYPE_CHECKING

from .preferences import RECENT_TEMPLATE_LIMIT

if TYPE_CHECKING:
    from .gui import CatalogWindow


def recent_templates(window: CatalogWindow) -> tuple[str, ...]:
    """Return the recent templates that still exist, newest first."""
    return tuple(path for path in window._preferences.recent_templates if os.path.isfile(path))


def remember_templates(window: CatalogWindow, *paths: str | os.PathLike[str]) -> None:
    """Put templates at the top of the list. Files that are gone leave the list."""
    used = [os.path.abspath(path) for path in paths]
    known = [path for path in (*used, *recent_templates(window)) if os.path.isfile(path)]
    _store(window, tuple(dict.fromkeys(known))[:RECENT_TEMPLATE_LIMIT])


def clear_templates(window: CatalogWindow) -> None:
    _store(window, ())


def _store(window: CatalogWindow, templates: tuple[str, ...]) -> None:
    if templates != window._preferences.recent_templates:
        window._preferences = replace(window._preferences, recent_templates=templates)
        window._save_preferences()
