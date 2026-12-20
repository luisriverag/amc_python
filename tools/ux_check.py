"""Measure a repeatable keyboard edit on an isolated local collection."""

from __future__ import annotations

import json
import platform
import tempfile
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from tkinter import ttk

from amc import __version__
from amc.getting_started import create_sample
from amc.gui import CatalogWindow
from amc.portable import restore_archive
from amc.storage import load


def measure() -> dict[str, object]:
    """Exercise the actual bindings and check both persisted states."""
    with tempfile.TemporaryDirectory() as directory:
        path = create_sample(Path(directory) / "Playground")
        start = perf_counter()
        root = tk.Tk()
        try:
            window = CatalogWindow(root, path, preferences_path=path.parent / "prefs.json")
            root.update()
            window.table.focus_force()
            root.update()
            opened = perf_counter()
            timings: list[float] = []

            def press(key: str) -> None:
                widget = root.focus_get()
                if widget is None:
                    raise RuntimeError(f"No keyboard focus before {key}")
                before = perf_counter()
                widget.event_generate(f"<{key}>")
                root.update()
                timings.append(round(1000 * (perf_counter() - before), 2))

            press("Command-f" if root.tk.call("tk", "windowingsystem") == "aqua" else "Control-f")
            for letter in "glass":
                press(letter)
            press("Return")
            if window.table.selection() != ("5",):
                raise RuntimeError("Search did not select the expected movie")
            press("Return")
            editor = root.focus_get()
            if not isinstance(editor, ttk.Entry) or editor.get() != "Glass Archipelago":
                raise RuntimeError("The title field did not receive focus")
            press("End")
            press("x")
            press("Return")
            if load(path).get(5).title != "Glass Archipelagox":
                raise RuntimeError("Save did not persist the draft")
            press("Escape")
            press("Control-z")
            if load(path).get(5).title != "Glass Archipelago":
                raise RuntimeError("Undo did not restore the title")
            elapsed = perf_counter() - start
            # Keep the original timing comparable and exercise recovery separately.
            window._preferences = replace(window._preferences, remember_views=True)
            window.search_text.set("glass")
            window.table.selection_set("5")
            window.details_tabs.select(1)
            restored = restore_archive(path.parent / "Reset.zip", Path(directory) / "Restored")
            window._open_catalog_path(str(restored))
            root.update()
            if window.search_text.get() or len(window.table.get_children()) != 5:
                raise RuntimeError("The restored catalog inherited a search")
            for before in load(path):
                after = window.service.catalog.get(before.number)
                if replace(after, picture=before.picture) != before:
                    raise RuntimeError("Restored sample metadata or embedded artwork differs")
                if before.picture and not before.extras.get("native_picture_base64"):
                    if (path.parent / before.picture).read_bytes() != (
                        restored.parent / after.picture
                    ).read_bytes():
                        raise RuntimeError("Restored linked artwork differs")
            window._open_catalog_path(str(path))
            root.update()
            if (
                window.search_text.get(),
                window.table.selection(),
                window.details_tabs.index("current"),
            ) != ("glass", ("5",), 1):
                raise RuntimeError("Failed to return to the previous catalog view")
            return {
                "recovery_and_view_restore": True,
                "version": __version__,
                "platform": platform.system(),
                "tk": str(root.tk.call("info", "patchlevel")),
                "task": "search-edit-save-undo",
                "movies": len(window.service.catalog),
                "keyboard_actions": len(timings),
                "pointer_actions": 0,
                "open_ms": round(1000 * (opened - start), 2),
                "action_ms": timings,
                "total_ms": round(1000 * elapsed, 2),
            }
        finally:
            root.destroy()


if __name__ == "__main__":
    print(json.dumps(measure()))
