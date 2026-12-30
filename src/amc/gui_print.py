"""Print preview and the HTML template editor."""

from __future__ import annotations

import html
import json
import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from . import gui_report_layout as layouts
from .custom_fields import custom_field_definitions
from .folders import start_folder
from .gui_common import (
    _SERVICE_ERRORS,
    make_modal,
    scrollable_settings,
    show_context_help,
    translate_choices,
)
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
from .report_design import ACCENTS, FIELDS, SLOTS, TYPEFACES, ColumnStyle, ReportStyle
from .report_recovery import recover_report
from .sorting import sort_by_keys
from .storage import _atomic_text
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from tkinterweb import HtmlFrame

    from .gui import CatalogWindow


def edit_html_template(self: CatalogWindow, *, current: bool = False) -> None:
    from .template_editor import TemplateEditor

    movie = next(iter(self.selected_movies()), None) or next(
        iter(self.service.catalog), Movie(title="Example")
    )
    editor = TemplateEditor(self, movie)
    make_modal(editor.dialog)
    if current and self.html_preview_template:
        editor.open_recent(self.html_preview_template)

    def refresh_preview(event: tk.Event) -> None:
        if event.widget is editor.dialog and self.layout.get() == "HTML":
            self.after_idle(self.selection_changed)

    editor.dialog.bind("<Destroy>", refresh_preview, add="+")


def print_preview(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title(local(dialog, "Print Preview"))
    body = scrollable_settings(dialog)
    scope, sort, row = self._build_export_scope_controls(body, 0)
    scope.set(self._preferences.print_scope)
    if self._preferences.print_order:
        try:
            sort.set_text(self._preferences.print_order)
        except ValueError:
            sort.set_text("")

    def remember_order() -> None:
        options = replace(self._preferences, print_order=sort.text(), print_scope=scope.get())
        if options != self._preferences:
            self._preferences = options
            self._save_preferences()

    def picker(name: str, choices: tuple[str, ...], index: int) -> ttk.Combobox:
        ttk.Label(body, text=local(dialog, name)).grid(row=index, column=0, sticky="w", padx=8)
        box = ttk.Combobox(body, values=choices, state="readonly")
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
        body,
        text=local(dialog, "Include artwork in Details reports"),
        variable=artwork,
    ).grid(row=row + 5, column=0, columnspan=2, sticky="w", padx=8)

    design = ttk.LabelFrame(body, text=local(dialog, "Report design"), padding=9)
    design.grid(row=0, column=3, rowspan=row + 8, sticky="nsew", padx=8, pady=8)
    design.columnconfigure(1, weight=1)
    body.columnconfigure(3, weight=1)
    labels = {key: local(dialog, label) for key, label in FIELDS.items()}
    labels.update(
        {
            "custom:" + f.tag: f.label + " [" + f.tag + "]"
            for f in custom_field_definitions(self.service.catalog.metadata)
        }
    )
    keys = list(labels)
    columns: list[str] = []
    styles: dict[str, ColumnStyle] = {}
    layout = {"layout": "table", "accent": "teal"}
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
        queue_proof()
        selected.delete(0, "end")
        for key in columns:
            selected.insert("end", styles.get(key, ColumnStyle()).caption or labels[key])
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
                styles.pop(columns.pop(index), None)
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

    def format_column(event: tk.Event | None = None) -> None:
        if not columns:
            field.focus_set()
            return
        index = next(iter(selected.curselection()), 0)
        key = columns[index]

        def update(style: ColumnStyle) -> None:
            styles[key] = style
            refresh(index)

        layouts.column_settings(dialog, labels[key], styles.get(key, ColumnStyle()), update)

    selected.bind("<Double-1>", format_column)
    selected.bind("<Return>", format_column)
    ttk.Button(buttons, text=local(dialog, "Format…"), command=format_column, width=-5).pack(
        side="left"
    )

    def group_key() -> str:
        return ([""] + keys)[group.current()]

    def settings() -> tuple[tuple[str, str], ...]:
        options = {k: v.get()[:256] for k, v in inputs.items()}
        options.update({k: "1" for k, v in flags.items() if v.get()})
        options.update(zip(SLOTS, columns))
        if layout["layout"] != "table":
            options["layout"] = layout["layout"]
        if layout["accent"] != "teal":
            options["accent"] = layout["accent"]
        for slot, key in zip(SLOTS, columns):
            if key in styles:
                style = styles[key]
                options[slot + "_label"] = style.caption
                options[slot + "_width"] = str(style.weight or "")
                options[slot + "_align"] = style.alignment
        options.update(
            group=group_key(),
            font=font.get() if font.current() else "",
            size=size.get() if size.get() != "11" else "",
        )
        return tuple((k, v) for k, v in options.items() if v)

    presets = {item.name.casefold(): item for item in self._preferences.print_presets}
    ttk.Label(body, text=local(dialog, "Print preset")).grid(
        row=row + 6, column=0, sticky="w", padx=8
    )
    preset_box = ttk.Combobox(
        body, state="readonly", values=tuple(item.name for item in presets.values())
    )
    preset_box.grid(row=row + 6, column=1, pady=4)

    def apply_preset(_event: tk.Event) -> None:
        load_design(presets.get(preset_box.get().casefold()))
        available.select(None)

    def load_design(preset: PrintPreset | None) -> None:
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
            layout.update(
                layout=values["layout"] if values.get("layout") in layouts.LAYOUTS else "table",
                accent=values["accent"] if values.get("accent") in ACCENTS else "teal",
            )
            columns[:] = list(dict.fromkeys(values[k] for k in SLOTS if values.get(k) in labels))
            styles.clear()
            for slot in SLOTS:
                if values.get(slot) in columns:
                    try:
                        styles.update(
                            ReportStyle.from_form(
                                {
                                    slot: values[slot],
                                    **{
                                        slot + suffix: values[slot + suffix]
                                        for suffix in ("_label", "_align", "_width")
                                        if slot + suffix in values
                                    },
                                }
                            ).styles
                        )
                    except ValueError:
                        continue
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

    preset_actions = ttk.Frame(body)
    preset_actions.grid(row=row + 7, columnspan=2, sticky="e", padx=8)
    ttk.Button(preset_actions, text=local(dialog, "Save Print Preset"), command=save_preset).pack(
        side="left", padx=(0, 4)
    )
    ttk.Button(
        preset_actions, text=local(dialog, "Remove Print Preset"), command=remove_preset
    ).pack(side="left")

    def content(
        mode: str,
        accent: str,
        *,
        sample: bool = False,
        rtf: bool = False,
        draft_columns: list[str] | None = None,
        draft_styles: dict[str, ColumnStyle] | None = None,
        draft_bands: dict[str, tk.StringVar] | None = None,
        draft: layouts.DesignerSettings | None = None,
    ) -> str:
        items = self._movies_by_scope(scope.get())
        if items is None:
            items = list(self.service.catalog)
        items = sort_by_keys(items, self.service.catalog.metadata, sort.keys())
        bands = draft_bands or inputs
        switches = draft.flags if draft else flags
        return render_report(
            items[:4] if sample else items,
            template.get(),
            language.get(),
            layout=mode,
            landscape=draft.landscape if draft else orientation.current() == 1,
            paper=draft.paper if draft else paper.get(),
            margin=draft.margin if draft else int(margin.get()),
            catalog_path=self.path if artwork.get() else None,
            heading_text=bands["heading"].get(),
            output="rtf" if rtf else "html",
            columns=tuple(columns if draft_columns is None else draft_columns),
            metadata=self.service.catalog.metadata,
            group=draft.group if draft else group_key(),
            group_pages=switches["breaks"].get(),
            font_size=draft.size if draft else int(size.get()),
            style=ReportStyle(
                accent=accent,
                styles=styles if draft_styles is None else draft_styles,
                header=bands["header"].get()[:256],
                footer=bands["footer"].get()[:256],
                numbered=switches["numbered"].get(),
                typeface=draft.typeface if draft else tuple(TYPEFACES)[font.current()],
                grid_lines=switches["grid"].get(),
                striped=switches["stripe"].get(),
            ),
        )

    original = tk.BooleanVar(dialog, False)
    program: Path | None = None

    def native(panel: tk.Toplevel) -> None:
        nonlocal program
        program = layouts.native_designer(
            panel,
            available,
            self.path,
            self.preferences_path,
            [key[7:] for key in keys if key.startswith("custom:")],
            program if original.get() else None,
        )

    def preview(
        parent: tk.Toplevel = dialog, refresh_pages: Callable[[], None] | None = None
    ) -> None:
        if original.get() and sys.platform == "win32":
            native(parent)
            return
        draft_columns = columns.copy()
        draft_styles = styles.copy()
        draft_bands = {
            key: tk.StringVar(dialog, value=variable.get()) for key, variable in inputs.items()
        }
        draft = layouts.DesignerSettings(
            group_key(),
            int(size.get()),
            tuple(TYPEFACES)[font.current()],
            {key: tk.BooleanVar(dialog, value=variable.get()) for key, variable in flags.items()},
            paper.get(),
            int(margin.get()),
            orientation.current() == 1,
        )

        def commit(mode: str, accent: str) -> None:
            layout.update(layout=mode, accent=accent)
            columns[:] = draft_columns
            for key, variable in draft_bands.items():
                inputs[key].set(variable.get())
            group.current(["", *keys].index(draft.group))
            paper.set(draft.paper)
            margin.set(str(draft.margin))
            orientation.current(int(draft.landscape))
            size.set(str(draft.size))
            font.current(tuple(TYPEFACES).index(draft.typeface))
            for key, switch in draft.flags.items():
                flags[key].set(switch.get())
            styles.clear()
            styles.update(draft_styles)
            refresh()
            if refresh_pages:
                refresh_pages()

        layouts.designer(
            parent,
            layout,
            lambda mode, accent: content(
                mode,
                accent,
                sample=True,
                draft_columns=draft_columns,
                draft_styles=draft_styles,
                draft_bands=draft_bands,
                draft=draft,
            ),
            commit,
            draft_columns,
            draft_styles,
            labels,
            draft_bands,
            draft,
            native if sys.platform == "win32" else None,
        )

    def transfer(save: bool, source: Path | None = None, parent: tk.Toplevel = dialog) -> None:
        title = local(dialog, "Save layout" if save else "Load layout")
        target = source or pick(
            self,
            "export" if save else "templates",
            filedialog.asksaveasfilename if save else filedialog.askopenfilename,
            title=title,
            defaultextension=".json",
            filetypes=(("JSON", "*.json"),)
            if save
            else (("JSON", "*.json"), (local(dialog, "FreeReport file"), "*.frf *.txt")),
            parent=parent,
        )
        if not target:
            return
        try:
            path = Path(target)
            if (
                not save
                and path.suffix.casefold() in {".frf", ".txt"}
                and path.resolve() != self.path.resolve()
            ):
                recovered = recover_report(path, keys)
                info = [recovered.paper]
                if recovered.margin:
                    info.append(f"{recovered.margin} mm")
                if recovered.landscape is not None:
                    info.append(local(dialog, "Landscape" if recovered.landscape else "Portrait"))
                if recovered.font:
                    info.append(TYPEFACES[recovered.font])
                if recovered.size:
                    info.append(str(recovered.size))
                lines = [" · ".join(filter(None, info))] if any(info) else []
                for key, label in (
                    ("heading", "Heading"),
                    ("header", "Page header"),
                    ("footer", "Page footer"),
                ):
                    if key in recovered.bands:
                        lines.append(local(dialog, label) + " · " + recovered.bands[key][:70])
                for enabled, label in (
                    (recovered.numbered, "Page numbers"),
                    (recovered.grid, "Grid lines"),
                    (
                        recovered.pictures,
                        "Use Details and include movie and Extra pictures in HTML.",
                    ),
                    (recovered.group_pages, "New page per group"),
                ):
                    if enabled:
                        lines.append(local(dialog, label))
                if recovered.group:
                    lines.append(local(dialog, "Group by") + " · " + labels[recovered.group])
                for key in recovered.columns:
                    line = labels[key]
                    if key in recovered.styles:
                        style = recovered.styles[key]
                        if style.caption:
                            line += " · " + style.caption
                        line += (
                            " · "
                            + local(dialog, layouts.WIDTHS[str(style.weight)])
                            + " · "
                            + local(dialog, layouts.ALIGNMENTS[style.alignment])
                        )
                    lines.append(line)
                if messagebox.askyesno(
                    local(dialog, "Recover AMC report fields"),
                    "\n".join(lines) + "\n\n" + local(dialog, "Replace report columns?"),
                    parent=parent,
                ):
                    if available.current and available.current != path:
                        # Keep a previous report's private header or artwork out
                        # of a newly selected template.
                        for variable in inputs.values():
                            variable.set("")
                        for switch in flags.values():
                            switch.set(False)
                        group.current(0)
                        artwork.set(False)
                    columns[:] = recovered.columns
                    styles.clear()
                    styles.update(recovered.styles)
                    for key, text in recovered.bands.items():
                        inputs[key].set(text)
                    if recovered.numbered:
                        flags["numbered"].set(True)
                    if recovered.grid:
                        flags["grid"].set(True)
                    if recovered.group:
                        group.current(keys.index(recovered.group) + 1)
                        flags["breaks"].set(recovered.group_pages)
                    if recovered.margin:
                        margin.set(str(recovered.margin))
                    if recovered.pictures:
                        template.set("Details")
                        artwork.set(True)
                    if recovered.paper:
                        paper.set(recovered.paper)
                    if recovered.landscape is not None:
                        orientation.current(int(recovered.landscape))
                    if recovered.font:
                        font.current(tuple(TYPEFACES).index(recovered.font))
                    if recovered.size:
                        size.set(str(recovered.size))
                    refresh()
                    preset_box.set("")
                    available.select(path)
                return
            if path.suffix.casefold() != ".json" or path.resolve() == self.path.resolve():
                raise ValueError("Invalid report layout or format")
            aliases = {
                "page_header": "header",
                "page_footer": "footer",
                "report_group": "group",
                "point_size": "size",
                "page_numbers": "numbered",
                "grid_lines": "grid",
                "striped": "stripe",
                "group_pages": "breaks",
            }
            if save:
                options = dict(settings())
                values: dict[str, str | bool] = dict(layout)
                values.update(
                    template=template.get(),
                    lang=language.get(),
                    paper=paper.get(),
                    margin=margin.get(),
                    landscape=orientation.current() == 1,
                    covers=artwork.get(),
                    typeface=tuple(TYPEFACES)[font.current()],
                    heading=inputs["heading"].get()[:160],
                )
                for name, alias in aliases.items():
                    values[name] = (
                        bool(options.get(alias))
                        if name in layouts.FLAG_KEYS
                        else options.get(alias, "")
                    )
                for slot in SLOTS:
                    for suffix, default in (
                        ("", ""),
                        ("_label", ""),
                        ("_width", ""),
                        ("_align", "left"),
                    ):
                        values[slot + suffix] = options.get(slot + suffix, default)
                for key in ("year", "director", "category", "borrower"):
                    values["omit_" + key] = False
                with _atomic_text(path) as output:
                    json.dump(
                        {"kind": "report", "headings": [], "values": values},
                        output,
                        ensure_ascii=False,
                        indent=2,
                    )
                available.select(path)
                return
            data = layouts.read_layout(path, keys)
            imported = {aliases.get(k, k): v for k, v in data.items()}
            imported["font"] = TYPEFACES[data.get("typeface", "sans")]
            report = data.get("template", "Catalog")
            if not any(data.get(k) for k in SLOTS) and any(
                k.startswith("omit_") and v for k, v in data.items()
            ):
                names = (
                    ("title", "year", "borrower")
                    if report == "Loans"
                    else ("title", "year", "director", "borrower", "category")
                )
                imported.update(zip(SLOTS, (k for k in names if not data.get("omit_" + k))))
            loaded = PrintPreset(
                "",
                data.get("paper", "A4"),
                bool(data.get("landscape")),
                int(data.get("margin", "14")),
                tuple(imported.items()),
            )
            load_design(loaded)
            template.set(report)
            language.set(data.get("lang", self._preferences.language))
            artwork.set(bool(data.get("covers")))
            preset_box.set("")
            available.select(path)
        except (*_SERVICE_ERRORS, RuntimeError) as error:
            messagebox.showerror(title, local_error(dialog, error), parent=parent)

    configured = start_folder(self._preferences.folders, "templates")
    folder = Path(configured) if configured else self.path.parent / "Templates"
    if not configured and not folder.is_dir() and (self.path.parent / "Template").is_dir():
        folder = self.path.parent / "Template"
    available = layouts.ReportTemplates(body, dialog, folder, partial(transfer, False))
    available.grid(row=row + 9, column=0, columnspan=3, sticky="nsew")
    design.grid_configure(rowspan=row + 10)

    def render(
        rtf: bool = False, viewer: tk.Toplevel | None = None, sheets: list[str] | None = None
    ) -> None:
        try:
            document = (
                layouts.printable_pages(sheets)
                if sheets
                else content(layout["layout"], layout["accent"], rtf=rtf)
            )
            target = pick(
                self,
                "export",
                filedialog.asksaveasfilename,
                title=local(dialog, "Export to RTF" if rtf else "Save printable preview"),
                defaultextension=".rtf" if rtf else ".html",
                filetypes=(("RTF", "*.rtf"),) if rtf else (("HTML", "*.html"),),
                parent=viewer or dialog,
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
                stream.write(document)
            remember_order()
            if not rtf:
                webbrowser.open(dest.resolve().as_uri())
            if viewer is None:
                dialog.destroy()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Report"), local_error(dialog, error), parent=viewer or dialog
            )

    def pages(*, remember: bool = True) -> tuple[str, int, int, int]:
        width, height = {"A5": (148, 210), "Letter": (216, 279)}.get(paper.get(), (210, 297))
        if orientation.current() == 1:
            width, height = height, width
        usable = height - 2 * int(margin.get()) - 32
        capacity = max(
            1,
            int(
                usable
                * 72
                / 25.4
                / (int(size.get()) * (1.8 if layout["layout"] == "compact" else 2.4))
            ),
        )
        document = content(layout["layout"], layout["accent"])
        if remember:
            remember_order()
        return document, width, height, capacity

    # Keep the template list and sorting controls available during proofing.
    # Defer the HTML widget and the potentially costly full report until requested.
    live = tk.BooleanVar(dialog)
    proof = ttk.LabelFrame(body, text=local(dialog, "Live preview"), padding=4)
    proof.columnconfigure(0, weight=1)
    proof.rowconfigure(1, weight=1)
    bar = ttk.Frame(proof)
    bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
    sheets: list[str] = []
    position = 0
    pending: str | None = None

    viewer: HtmlFrame | None = None

    def turn(delta: int) -> None:
        nonlocal position
        position = max(0, min(position + delta, len(sheets) - 1))
        previous.state(["disabled" if position == 0 else "!disabled"])
        following.state(["disabled" if position + 1 >= len(sheets) else "!disabled"])
        if sheets and viewer is not None:
            counter.configure(text=f"{position + 1} / {len(sheets)}")
            viewer.load_html(sheets[position])

    def redraw() -> None:
        nonlocal pending
        pending = None
        if not live.get() or viewer is None:
            return
        sheets.clear()
        try:
            document, _, _, capacity = pages(remember=False)
            sheets.extend(layouts.preview_pages(document, capacity))
        except _SERVICE_ERRORS as error:
            counter.configure(text="—")
            viewer.load_html("<p>" + html.escape(local_error(dialog, error)) + "</p>")
        turn(0)

    def queue_proof(*args: object) -> None:
        nonlocal pending
        if live.get() and pending is None:
            pending = dialog.after_idle(redraw)

    def toggle_proof() -> None:
        nonlocal viewer
        if live.get():
            design.grid_remove()
            proof.grid(row=0, column=3, rowspan=row + 10, sticky="nsew", padx=8, pady=8)
            if viewer is None:
                from tkinterweb import HtmlFrame

                viewer = HtmlFrame(proof, messages_enabled=False, zoom=0.65)
                viewer.grid(row=1, column=0, sticky="nsew")
            queue_proof()
        else:
            proof.grid_remove()
            design.grid()

    previous = ttk.Button(bar, text=local(dialog, "Previous"), width=-3, command=lambda: turn(-1))
    previous.pack(side="left")
    counter = ttk.Label(bar, width=12, anchor="center")
    counter.pack(side="left", expand=True)
    following = ttk.Button(bar, text=local(dialog, "Next"), width=-3, command=lambda: turn(1))
    following.pack(side="right")
    ttk.Checkbutton(
        body, text=local(dialog, "Live preview"), variable=live, command=toggle_proof
    ).grid(row=row + 7, column=2, sticky="w")
    for option in (scope, artwork, *(direction for _, direction in sort.rows)):
        option.trace_add("write", queue_proof)
    for combo in (template, language, paper, margin, orientation, *(box for box, _ in sort.rows)):
        combo.bind("<<ComboboxSelected>>", queue_proof, add="+")

    def cancel_redraw(event: tk.Event) -> None:
        if event.widget is dialog and pending is not None:
            dialog.after_cancel(pending)

    dialog.bind("<Destroy>", cancel_redraw, add="+")

    actions = ttk.Frame(dialog)
    actions.grid(row=2, column=0, columnspan=2, sticky="e", padx=8)
    ttk.Button(actions, text=local(dialog, "Save and Preview"), command=render).grid(
        row=0, column=0, padx=6, pady=8
    )
    ttk.Button(actions, text=local(dialog, "Export to RTF"), command=lambda: render(True)).grid(
        row=0, column=1, pady=8
    )
    toolbar = ttk.Frame(body)
    toolbar.grid(row=row + 8, column=0, columnspan=3, padx=6, pady=4, sticky="w")
    for caption, callback in (
        ("Load layout", partial(transfer, False)),
        ("Save layout", partial(transfer, True)),
        ("Report designer", preview),
        ("Reload", available.reload),
    ):
        ttk.Button(toolbar, text=local(dialog, caption), command=callback, width=-5).pack(
            side="left", padx=2
        )

    if sys.platform == "win32":
        ttk.Checkbutton(
            body, text=local(dialog, "Use AMCReport for F4 in this window"), variable=original
        ).grid(row=row + 10, column=0, columnspan=3, sticky="w", padx=8)

    def browse() -> None:
        layouts.page_viewer(
            dialog,
            pages,
            lambda panel: render(True, panel),
            lambda panel, sheets: render(False, panel, sheets),
            classic=layouts.PreviewTools(available, partial(transfer, False), preview)
            if self.classic
            else None,
        )

    ttk.Button(
        actions,
        text=local(dialog, "Preview"),
        command=browse,
    ).grid(row=0, column=2, padx=5)
    ttk.Button(
        actions,
        text=local(dialog, "Help"),
        width=-4,
        command=lambda: show_context_help(dialog, "Print Preview"),
    ).grid(row=0, column=3)
    dialog.bind("<Control-o>", lambda event: transfer(False))
    dialog.bind("<F4>", lambda event: preview())
    dialog.bind("<F5>", lambda event: browse())
    dialog.bind("<Control-p>", lambda event: browse())
    make_modal(dialog)
