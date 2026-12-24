"""Launcher embedded in native desktop packages."""

import hashlib
import json
import ssl
import sys
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import ttk

import certifi
from tkinterweb import HtmlFrame

from amc.gui import CatalogWindow, main, set_app_icon, startup_catalog
from amc.gui_common import BUNDLED_SCRIPTS
from amc.model import Movie
from amc.preferences import default_preferences_path
from amc.script_runtime import preview_catalog_script, validate_catalog_script
from amc.storage import default_catalog_path


def smoke_test(directory: Path) -> None:
    from tkinterdnd2 import TkinterDnD

    root = TkinterDnD.Tk()
    root.withdraw()
    try:
        if not ssl.create_default_context(cafile=certifi.where()).get_ca_certs():
            raise RuntimeError("update checker CA bundle is empty")
        set_app_icon(root)
        scripts = {path.name for path in BUNDLED_SCRIPTS.glob("*.ifs")}
        expected = json.loads(
            (BUNDLED_SCRIPTS / "bundled-scripts.json").read_text(encoding="utf-8")
        )
        if scripts != set(expected) or not {"SwapFields.ifs", "Add Actor Extra.ifs"} <= scripts:
            raise RuntimeError(f"unexpected bundled scripts: {sorted(scripts)}")
        inventory = json.loads((BUNDLED_SCRIPTS / "inventory.json").read_text(encoding="utf-8"))
        if set(inventory) != scripts | {p.name for p in BUNDLED_SCRIPTS.glob("*.pas")}:
            raise RuntimeError("Bundled script inventory mismatch")
        for name, entry in inventory.items():
            if hashlib.sha256((BUNDLED_SCRIPTS / name).read_bytes()).hexdigest() != entry["sha256"]:
                raise RuntimeError(f"Bundled script checksum mismatch: {name}")
        for name in scripts:
            validate_catalog_script(BUNDLED_SCRIPTS / name)
        tape = directory / "omdb-replay.json"
        tape.write_text(
            json.dumps(
                [
                    {
                        "method": "GET",
                        "url": "https://www.omdbapi.com/?apikey=fixture&i=tt1234567&r=xml&plot=full",
                        "response": '<root response="True"><movie title="Example" year="2004" poster="N/A" imdbID="tt1234567" /></root>',
                    }
                ]
            ),
            encoding="utf-8",
        )
        replay = preview_catalog_script(
            BUNDLED_SCRIPTS / "omdb.ifs",
            Movie(),
            inputs=("tt1234567",),
            parameters={"ApiKey": "fixture"},
            options={"FullPlot": 1},
            responses=tape,
        )
        if replay.movie.original_title != "Example" or replay.movie.year != 2004:
            raise RuntimeError("Bundled OMDb recording failed")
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
        window = CatalogWindow(
            root, default_catalog_path(directory), preferences_path=directory / "prefs.json"
        )
        movie = window.service.add(Movie(title="Example"))
        window.refresh(reveal=movie.number)
        window.table.selection_set(str(movie.number))
        root.deiconify()
        root.update()
        modifier = "Command" if sys.platform == "darwin" else "Control"
        shortcut = f"<{modifier}-a>"
        list_keys = window.table.bindtags()[0]
        if not root.bind_class(list_keys, shortcut) or window.search_entry.bind(shortcut):
            raise RuntimeError("Select All binding is missing or overrides Search")
        if sys.platform == "win32":
            initial = float(root.tk.call("tk", "scaling"))
            for scale in (1, 1.25, 1.5):
                root.tk.call("tk", "scaling", scale * 96 / 72)
                root.geometry("900x600")
                root.update()
                if window.table.winfo_width() < 100 or not window.search_entry.winfo_ismapped():
                    raise RuntimeError(f"Catalog controls unavailable at scale {scale}")
            root.tk.call("tk", "scaling", initial)
        window.run_catalog_script()
        manager = next(
            child
            for child in root.winfo_children()
            if isinstance(child, tk.Toplevel) and child.title() == "AMC Script Manager"
        )
        lists = []
        # Tk on Windows can list a widget below itself, so visit each path once.
        seen = {str(manager)}
        pending: list[tk.Misc] = list(manager.winfo_children())
        while pending:
            child = pending.pop()
            if str(child) in seen:
                continue
            seen.add(str(child))
            pending.extend(child.winfo_children())
            if isinstance(child, ttk.Combobox):
                lists.append(set(child.cget("values")))
        if {f"{name} — Bundled" for name in scripts} not in lists:
            raise RuntimeError("AMC Script Manager did not discover the bundled scripts")
        manager.destroy()
        root.withdraw()
        preview = HtmlFrame(root, messages_enabled=False)
        preview.load_html("<p>AMC Python</p>")
        root.update()
        (directory / "desktop-smoke.ok").touch()
    finally:
        root.destroy()


if __name__ == "__main__":
    arguments = sys.argv[1:]
    if len(arguments) == 2 and arguments[0] == "--package-smoke-test":
        workspace = Path(arguments[1])
        try:
            smoke_test(workspace)
        except Exception:
            (workspace / "desktop-smoke.log").write_text(traceback.format_exc(), encoding="utf-8")
            raise SystemExit(1) from None
    else:
        main(
            arguments
            or [str(startup_catalog(default_catalog_path(default_preferences_path().parent)))]
        )
