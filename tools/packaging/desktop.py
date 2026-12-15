"""Launcher embedded in native desktop packages."""

import sys
import tkinter as tk
from pathlib import Path

from tkinterweb import HtmlFrame

from amc.gui import BUNDLED_SCRIPTS, CatalogWindow, main, set_app_icon
from amc.model import Movie
from amc.preferences import default_preferences_path
from amc.script_runtime import preview_catalog_script


def smoke_test(directory: Path) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        set_app_icon(root)
        scripts = {path.name for path in BUNDLED_SCRIPTS.glob("*.ifs")}
        if scripts != {"SwapFields.ifs", "Add Actor Extra.ifs"}:
            raise RuntimeError(f"unexpected bundled scripts: {sorted(scripts)}")
        swapped = preview_catalog_script(
            BUNDLED_SCRIPTS / "SwapFields.ifs",
            Movie(director="Director", producer="Producer"),
            selected_fields=("director", "producer"),
        )
        actor = preview_catalog_script(
            BUNDLED_SCRIPTS / "Add Actor Extra.ifs",
            Movie(title="Example"),
            parameters={"Actor": "Example Actor"},
        )
        if swapped.movie.director != "Producer" or swapped.movie.producer != "Director":
            raise RuntimeError("bundled field-swap script failed")
        if actor.movie.extras["native_supplementary_records"][0]["title"] != "Example Actor":
            raise RuntimeError("bundled actor-extra script failed")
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
