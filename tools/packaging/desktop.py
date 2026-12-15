"""Launcher embedded in native desktop packages."""

import sys
import tkinter as tk
from pathlib import Path

from tkinterweb import HtmlFrame

from amc.gui import CatalogWindow, main, set_app_icon
from amc.preferences import default_preferences_path


def smoke_test(directory: Path) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        set_app_icon(root)
        CatalogWindow(root, directory / "catalog.json", preferences_path=directory / "prefs.json")
        preview = HtmlFrame(root, messages_enabled=False)
        preview.load_html("<p>AMC Python</p>")
        root.update()
        (directory / "desktop-smoke.ok").touch()
    finally:
        root.destroy()


if __name__ == "__main__":
    arguments = sys.argv[1:]
    if len(arguments) == 2 and arguments[0] == "--package-smoke-test":
        smoke_test(Path(arguments[1]))
    else:
        main(arguments or [str(default_preferences_path().with_name("catalog.json"))])
