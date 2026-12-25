"""Print preview and the HTML template editor."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, make_modal, translate_choices
from .gui_folders import pick
from .library_tools import LABELS, REPORTS, render_report
from .model import Movie
from .preferences import (
    PRINT_MARGINS,
    PRINT_PAPERS,
    PRINT_PRESET_LIMIT,
    PRINT_PRESET_NAME_LIMIT,
    PrintPreset,
    save_preferences,
)
from .sorting import sort_by_keys
from .storage import _atomic_text
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def edit_html_template(self: CatalogWindow) -> None:
    from .template_editor import TemplateEditor

    movie = next(iter(self.selected_movies()), None) or next(
        iter(self.service.catalog), Movie(title="Example")
    )
    make_modal(TemplateEditor(self, movie).dialog)


def print_preview(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title(local(dialog, "Print Preview"))
    scope, sort, row = self._build_export_scope_controls(dialog, 0)

    def picker(name: str, choices: tuple[str, ...], index: int) -> ttk.Combobox:
        ttk.Label(dialog, text=local(dialog, name)).grid(row=index, column=0, sticky="w", padx=8)
        box = ttk.Combobox(dialog, values=choices, state="readonly")
        box.current(0)
        box.grid(row=index, column=1, pady=4)
        return box

    template = translate_choices(self, picker("Template", REPORTS, row))
    language = picker("Language", tuple(LABELS), row + 1)
    language.set(self._preferences.language)
    orientation = picker(
        "Orientation",
        tuple(local(dialog, value) for value in ("Portrait", "Landscape")),
        row + 2,
    )
    paper = picker("Paper", PRINT_PAPERS, row + 3)
    margin = picker("Margin (mm)", tuple(map(str, PRINT_MARGINS)), row + 4)
    artwork = tk.BooleanVar(dialog, value=False)
    ttk.Checkbutton(
        dialog,
        text=local(dialog, "Include artwork in Details reports"),
        variable=artwork,
    ).grid(row=row + 5, column=0, columnspan=2, sticky="w", padx=8)

    presets = {item.name.casefold(): item for item in self._preferences.print_presets}
    ttk.Label(dialog, text=local(dialog, "Print preset")).grid(
        row=row + 6, column=0, sticky="w", padx=8
    )
    preset_box = ttk.Combobox(
        dialog, state="readonly", values=tuple(item.name for item in presets.values())
    )
    preset_box.grid(row=row + 6, column=1, pady=4)

    def apply_preset(_event: tk.Event) -> None:
        preset = presets.get(preset_box.get().casefold())
        if preset is not None:
            orientation.current(int(preset.landscape))
            paper.set(preset.paper)
            margin.set(str(preset.margin))

    preset_box.bind("<<ComboboxSelected>>", apply_preset)

    def write_presets(updated: dict[str, PrintPreset], selected: str) -> None:
        preferences = replace(self._preferences, print_presets=tuple(updated.values()))
        try:
            save_preferences(preferences, self.preferences_path)
        except OSError as error:
            messagebox.showerror(
                local(dialog, "Could not save print presets"),
                local_error(dialog, error),
                parent=dialog,
            )
            return
        self._preferences = preferences
        presets.clear()
        presets.update(updated)
        preset_box.configure(values=tuple(item.name for item in presets.values()))
        preset_box.set(selected)

    def save_preset() -> None:
        caption = local(dialog, "Save Print Preset")
        name = simpledialog.askstring(
            caption, local(dialog, "Name"), initialvalue=preset_box.get(), parent=dialog
        )
        if name is None or not name.strip():
            return
        name = name.strip()
        key = name.casefold()
        if len(name) > PRINT_PRESET_NAME_LIMIT or (
            key not in presets and len(presets) >= PRINT_PRESET_LIMIT
        ):
            messagebox.showerror(
                caption,
                local(
                    dialog,
                    "Use a name of at most {length} characters and keep at most {count} print presets.",
                ).format(length=PRINT_PRESET_NAME_LIMIT, count=PRINT_PRESET_LIMIT),
                parent=dialog,
            )
            return
        if key in presets and not messagebox.askyesno(
            caption, local(dialog, "Replace this print preset?"), parent=dialog
        ):
            return
        item = PrintPreset(name, paper.get(), orientation.current() == 1, int(margin.get()))
        write_presets({**presets, key: item}, name)

    def remove_preset() -> None:
        key = preset_box.get().casefold()
        caption = local(dialog, "Remove Print Preset")
        if key in presets and messagebox.askyesno(
            caption, local(dialog, "Remove this print preset?"), parent=dialog
        ):
            write_presets({name: item for name, item in presets.items() if name != key}, "")

    preset_actions = ttk.Frame(dialog)
    preset_actions.grid(row=row + 7, columnspan=2, sticky="e", padx=8)
    ttk.Button(preset_actions, text=local(dialog, "Save Print Preset"), command=save_preset).pack(
        side="left", padx=(0, 4)
    )
    ttk.Button(
        preset_actions, text=local(dialog, "Remove Print Preset"), command=remove_preset
    ).pack(side="left")

    def render() -> None:
        try:
            items = self._movies_by_scope(scope.get())
            if items is None:
                items = list(self.service.catalog)
            items = sort_by_keys(items, self.service.catalog.metadata, sort.keys())
            content = render_report(
                items,
                template.get(),
                language.get(),
                landscape=orientation.current() == 1,
                paper=paper.get(),
                margin=int(margin.get()),
                catalog_path=self.path if artwork.get() else None,
            )
            target = pick(
                self,
                "export",
                filedialog.asksaveasfilename,
                title=local(dialog, "Save printable preview"),
                defaultextension=".html",
                filetypes=(("HTML", "*.html"),),
                parent=dialog,
            )
            if not target:
                return
            dest = Path(target)
            if (
                dest.suffix.lower() not in (".htm", ".html")
                or dest.resolve() == self.path.resolve()
            ):
                raise ValueError("Choose a separate HTML file.")
            with _atomic_text(dest) as stream:
                stream.write(content)
            webbrowser.open(dest.resolve().as_uri())
            dialog.destroy()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(dialog, "Report"), local_error(dialog, error), parent=dialog)

    ttk.Button(dialog, text=local(dialog, "Save and Preview"), command=render).grid(
        row=row + 8, column=1, pady=8
    )
    make_modal(dialog)
