"""Measure a repeatable keyboard edit on an isolated local collection."""

from __future__ import annotations

import json
import platform
import tempfile
import tkinter as tk
from pathlib import Path
from time import perf_counter
from tkinter import ttk

from amc import __version__
from amc.getting_started import create_sample
from amc.gui import CatalogWindow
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
            return {
                "version": __version__,
                "platform": platform.system(),
                "tk": str(root.tk.call("info", "patchlevel")),
                "task": "search-edit-save-undo",
                "movies": len(window.service.catalog),
                "keyboard_actions": len(timings),
                "pointer_actions": 0,
                "open_ms": round(1000 * (opened - start), 2),
                "action_ms": timings,
                "total_ms": round(1000 * (perf_counter() - start), 2),
            }
        finally:
            root.destroy()


if __name__ == "__main__":
    print(json.dumps(measure()))
