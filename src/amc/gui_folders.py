"""File windows that start in the folder chosen in Preferences."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .folders import FolderSettings, remember, start_folder


def _catalog_window(owner: Any) -> Any:
    """Find the main window from one of its dialogs."""
    while owner is not None and getattr(owner, "_preferences", None) is None:
        owner = getattr(owner, "master", None)
    return owner


def pick(owner: Any, kind: str, ask: Callable[..., Any], **options: Any) -> Any:
    """Call a function of tkinter.filedialog, and remember the folder when that is chosen."""
    window = _catalog_window(owner)
    folders = getattr(getattr(window, "_preferences", None), "folders", None)
    if not isinstance(folders, FolderSettings):
        return ask(**options)
    if folder := start_folder(folders, kind):
        options["initialdir"] = folder
    chosen = ask(**options)
    if chosen:
        first = chosen if isinstance(chosen, str) else chosen[0]
        # The program can change other preferences while the file window is open.
        new = remember(window._preferences.folders, kind, first)
        if new != window._preferences.folders:
            window._preferences = replace(window._preferences, folders=new)
            window._save_preferences()
    return chosen
