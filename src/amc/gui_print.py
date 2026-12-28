"""Print preview and the HTML template editor."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from dataclasses import replace
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .custom_fields import custom_field_definitions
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
from .report_design import FIELDS, SLOTS, TYPEFACES, ReportStyle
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

    design = ttk.LabelFrame(dialog, text=local(dialog, "Report design"), padding=9)
    design.grid(row=0, column=3, rowspan=row + 8, sticky="nsew", padx=8, pady=8)
    design.columnconfigure(1, weight=1)
    dialog.columnconfigure(3, weight=1)
    labels = {key: local(dialog, label) for key, label in FIELDS.items()}
    labels.update(
        {
            "custom:" + f.tag: f.label + " [" + f.tag + "]"
            for f in custom_field_definitions(self.service.catalog.metadata)
        }
    )
    keys = list(labels)
    columns: list[str] = []
    inputs: dict[str, tk.StringVar] = {}
    for i, (name, caption) in enumerate(
        (("heading", "Heading"), ("header", "Page header"), ("footer", "Page footer"))
    ):
        ttk.Label(design, text=local(dialog, caption)).grid(row=i, column=0, sticky="w")
        inputs[name] = tk.StringVar(dialog)
        ttk.Entry(design, textvariable=inputs[name], width=22).grid(
            row=i, column=1, sticky="ew", pady=2
        )
    font = ttk.Combobox(design, values=tuple(TYPEFACES.values()), state="readonly", width=14)
    font.current(0)
    ttk.Label(design, text=local(dialog, "Typeface")).grid(row=3, column=0, sticky="w")
    font.grid(row=3, column=1, sticky="ew", pady=2)
    size = ttk.Combobox(design, values=tuple(map(str, range(8, 19))), state="readonly", width=6)
    size.set("11")
    ttk.Label(design, text=local(dialog, "Font size")).grid(row=4, column=0, sticky="w")
    size.grid(row=4, column=1, sticky="w")
    group = ttk.Combobox(design, values=("", *labels.values()), state="readonly")
    group.current(0)
    ttk.Label(design, text=local(dialog, "Group by")).grid(row=5, column=0, sticky="w")
    group.grid(row=5, column=1, sticky="ew", pady=3)
    flags = {}
    for i, (name, caption) in enumerate(
        (
            ("numbered", "Page numbers"),
            ("grid", "Grid lines"),
            ("stripe", "Shade alternate rows"),
            ("breaks", "New page per group"),
        )
    ):
        flags[name] = tk.BooleanVar(dialog)
        ttk.Checkbutton(design, text=local(dialog, caption), variable=flags[name]).grid(
            row=6 + i, column=0, columnspan=2, sticky="w"
        )
    ttk.Label(design, text=local(dialog, "Columns (empty uses template defaults)")).grid(
        row=10, columnspan=2, sticky="w", pady=(8, 2)
    )
    field = ttk.Combobox(design, values=tuple(labels.values()), state="readonly")
    field.current(0)
    field.grid(row=11, column=0, columnspan=2, sticky="ew")
    selected = tk.Listbox(design, height=5, exportselection=False)
    selected.grid(row=12, column=0, columnspan=2, sticky="nsew", pady=3)
    design.rowconfigure(12, weight=1)

    def refresh(index: int = 0) -> None:
        selected.delete(0, "end")
        for key in columns:
            selected.insert("end", labels[key])
        if columns:
            index = min(index, len(columns) - 1)
            selected.selection_set(index)
            selected.see(index)

    def change(action: str) -> None:
        index = next(iter(selected.curselection()), 0)
        if action == "Add":
            key = keys[field.current()]
            if key not in columns:
                if len(columns) >= len(SLOTS):
                    dialog.bell()
                    return
                columns.append(key)
            index = columns.index(key)
        elif columns:
            if action == "Remove":
                columns.pop(index)
            else:
                target = min(len(columns) - 1, max(0, index + (1 if action == "Down" else -1)))
                columns.insert(target, columns.pop(index))
                index = target
        refresh(index)

    buttons = ttk.Frame(design)
    buttons.grid(row=13, columnspan=2)
    for action in ("Add", "Remove", "Up", "Down"):
        ttk.Button(
            buttons, text=local(dialog, action), width=-5, command=partial(change, action)
        ).pack(side="left")

    def group_key() -> str:
        return ([""] + keys)[group.current()]

    def settings() -> tuple[tuple[str, str], ...]:
        options = {k: v.get()[:256] for k, v in inputs.items()}
        options.update({k: "1" for k, v in flags.items() if v.get()})
        options.update(zip(SLOTS, columns))
        options.update(
            group=group_key(),
            font=font.get() if font.current() else "",
            size=size.get() if size.get() != "11" else "",
        )
        return tuple((k, v) for k, v in options.items() if v)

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
            values = dict(preset.design)
            for k, entry in inputs.items():
                entry.set(values.get(k, ""))
            for k, flag in flags.items():
                flag.set(values.get(k) == "1")
            font.set(values.get("font") if values.get("font") in TYPEFACES.values() else "Arial")
            size.set(
                values.get("size", "11")
                if values.get("size") in tuple(map(str, range(8, 19)))
                else "11"
            )
            group.current(keys.index(values["group"]) + 1 if values.get("group") in keys else 0)
            columns[:] = list(dict.fromkeys(values[k] for k in SLOTS if values.get(k) in labels))
            refresh()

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
        item = PrintPreset(
            name, paper.get(), orientation.current() == 1, int(margin.get()), settings()
        )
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

    def render(rtf: bool = False) -> None:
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
                heading_text=inputs["heading"].get(),
                output="rtf" if rtf else "html",
                columns=tuple(columns),
                metadata=self.service.catalog.metadata,
                group=group_key(),
                group_pages=flags["breaks"].get(),
                font_size=int(size.get()),
                style=ReportStyle(
                    header=inputs["header"].get()[:256],
                    footer=inputs["footer"].get()[:256],
                    numbered=flags["numbered"].get(),
                    typeface=tuple(TYPEFACES)[font.current()],
                    grid_lines=flags["grid"].get(),
                    striped=flags["stripe"].get(),
                ),
            )
            target = pick(
                self,
                "export",
                filedialog.asksaveasfilename,
                title=local(dialog, "Export to RTF" if rtf else "Save printable preview"),
                defaultextension=".rtf" if rtf else ".html",
                filetypes=(("RTF", "*.rtf"),) if rtf else (("HTML", "*.html"),),
                parent=dialog,
            )
            if not target:
                return
            dest = Path(target)
            if (
                dest.suffix.lower() not in ((".rtf",) if rtf else (".htm", ".html"))
                or dest.resolve() == self.path.resolve()
            ):
                raise ValueError(
                    "Choose a separate RTF file." if rtf else "Choose a separate HTML file."
                )
            with _atomic_text(dest) as stream:
                stream.write(content)
            if not rtf:
                webbrowser.open(dest.resolve().as_uri())
            dialog.destroy()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(dialog, "Report"), local_error(dialog, error), parent=dialog)

    ttk.Button(dialog, text=local(dialog, "Save and Preview"), command=render).grid(
        row=row + 8, column=1, pady=8
    )
    ttk.Button(dialog, text=local(dialog, "Export to RTF"), command=lambda: render(True)).grid(
        row=row + 8, column=3, pady=8
    )
    make_modal(dialog)
