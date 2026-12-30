"""The export dialogs: movies to include, order, columns, SQL, pictures and HTML templates."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Mapping
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Any

from .csv_export import MOVIE_FIELDS, CsvLayout, csv_columns
from .csv_format import (
    EXTRA_COLUMNS,
    EXTRA_SEPARATOR,
    SEPARATORS,
    check_characters,
    parse_extra_separator,
    parse_quote,
    parse_separator,
    separator_name,
)
from .export_settings import XML_COPY_ENCODINGS, catalog_xml_encoding
from .gui_common import _SERVICE_ERRORS, make_modal, open_with_default, translate_choices
from .gui_picture_files import TransferRoute, movie_scopes, result_text
from .gui_saved_choices import SettingsBar
from .picture_tools import ACTIONS, EXPORT_ACTIONS, INCLUDE, SOURCES, PictureJob, PictureResult
from .sorting import SortKey, check_sort, format_sort, parse_sort, sort_choices
from .sql_export import SqlLayout, date_writer
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_NO_QUOTE = "None"
_OPENABLE = {".json", ".xml", ".csv", ".html", ".htm", ".sql", ".amc"}


def flag_text(value: bool) -> str:
    return "1" if value else "0"


class SortChooser:
    """Up to three sort fields, each with its own direction."""

    def __init__(self, window: CatalogWindow, parent: tk.Misc, row: int) -> None:
        self.names: dict[str, str] = {}
        for name, label in sort_choices(getattr(window.service.catalog, "metadata", {})).items():
            text = local(window, label)
            self.names[text if text not in self.names else f"{text} ({name})"] = name
        self.none = local(window, "None")
        self.first = tk.StringVar(value="")
        self.rows: list[tuple[ttk.Combobox, tk.BooleanVar]] = []
        for index, caption in enumerate(("Sort by", "Then by", "Then by")):
            ttk.Label(parent, text=local(window, caption)).grid(
                row=row + index, column=0, sticky="w", padx=8, pady=(8 if index == 0 else 2, 0)
            )
            options: dict[str, Any] = {"textvariable": self.first} if index == 0 else {}
            box = ttk.Combobox(
                parent, values=(self.none, *self.names), state="readonly", width=20, **options
            )
            box.grid(row=row + index, column=1, sticky="w", pady=(8 if index == 0 else 2, 0))
            descending = tk.BooleanVar(value=False)
            ttk.Checkbutton(parent, text=local(window, "Descending"), variable=descending).grid(
                row=row + index, column=2, sticky="w", padx=4, pady=(8 if index == 0 else 2, 0)
            )
            self.rows.append((box, descending))
        self.next_row = row + len(self.rows)

    def keys(self) -> tuple[SortKey, ...]:
        """Return the chosen fields. Raise ValueError when one is chosen twice."""
        texts = [self.first.get(), *(box.get() for box, _ in self.rows[1:])]
        keys = []
        for text, (_, descending) in zip(texts, self.rows, strict=True):
            name = self.names.get(text) or (text if text in self.names.values() else "")
            if name:
                keys.append((name, descending.get()))
        return check_sort(keys)

    def arguments(self) -> dict[str, Any]:
        """Return the sort arguments of an export."""
        keys = self.keys()
        if len(keys) > 1:
            return {"sort_by": keys, "sort_reverse": False}
        name, descending = keys[0] if keys else (None, False)
        return {"sort_by": name, "sort_reverse": descending}

    def text(self) -> str:
        try:
            return format_sort(self.keys())
        except ValueError:
            return ""

    def set_text(self, text: str) -> list[str]:
        labels = {name: label for label, name in self.names.items()}
        keys = parse_sort(text)
        known = [(labels[name], descending) for name, descending in keys if name in labels]
        for index, (box, variable) in enumerate(self.rows):
            label, descending = known[index] if index < len(known) else (self.none, False)
            if index == 0:
                self.first.set(label)
            else:
                box.set(label)
            variable.set(descending)
        return [name for name, _ in keys if name not in labels]


def _build_export_scope_controls(
    self: CatalogWindow, dialog: tk.Misc, start_row: int
) -> tuple[tk.StringVar, SortChooser, int]:
    """Build the "Movies to include" and sort controls that exports and printing share.

    Returns the scope variable, the sort fields and the next unused grid row.
    """
    scope = tk.StringVar(value="all")
    row = start_row
    ttk.Label(dialog, text=local(self, "Movies to include:")).grid(
        row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0)
    )
    row += 1
    for text, key in movie_scopes(self).items():
        ttk.Radiobutton(dialog, text=text, variable=scope, value=key).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=24
        )
        row += 1
    sort = SortChooser(self, dialog, row)
    return scope, sort, sort.next_row


def remember_export(window: CatalogWindow, destination: str) -> None:
    if window._preferences.options.remember_export_name:
        window._set_options(last_export_name=Path(destination).name)


def open_exported(window: CatalogWindow, path: str | Path) -> None:
    """Open a file that was just exported, and only if it is one of the export formats."""
    target = Path(path)
    if target.suffix.casefold() not in _OPENABLE or not target.is_file():
        return
    try:
        open_with_default(target.resolve())
    except OSError as error:
        messagebox.showerror(
            local(window, "Open the exported file"), local_error(window, error), parent=window
        )


class ColumnsDialog:
    """Choose and order the columns of a CSV or SQL export."""

    def __init__(
        self,
        window: CatalogWindow,
        parent: tk.Toplevel,
        current: CsvLayout | None,
        *,
        csv: bool = True,
    ) -> None:
        self.window = window
        self.csv = csv
        self.result = current
        self.labels = csv_columns(window.service.catalog, extras=csv)
        self.current = current or CsvLayout(tuple(csv_columns(window.service.catalog)))
        self.title = "CSV Columns" if csv else "SQL Columns"
        self.dialog = dialog = tk.Toplevel(parent)
        dialog.title(local(window, self.title))
        dialog.transient(parent)
        columns = self.current.columns
        self.order = [*columns, *(name for name in self.labels if name not in columns)]
        self.ticked = set(columns)
        self._build_table()
        if csv:
            self._build_options()
        buttons = ttk.Frame(dialog)
        buttons.grid(row=2, column=0, columnspan=3, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text=local(window, "Apply"), command=self.accept).pack(
            side="left", padx=(4, 0)
        )
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.show(self.order[0])
        make_modal(dialog, focus=self.table)
        parent.wait_window(dialog)
        if parent.winfo_exists():
            parent.grab_set()

    def _build_table(self) -> None:
        dialog, window = self.dialog, self.window
        self.table = table = ttk.Treeview(
            dialog,
            columns=("use", "field"),
            show="headings",
            height=14,
            selectmode="browse",
            style="Catalog.Treeview",
        )
        table.heading("use", text="☑")
        table.column("use", width=36, stretch=False)
        table.heading("field", text=local(window, "Field"))
        table.column("field", width=260)
        table.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        dialog.rowconfigure(0, weight=1)
        dialog.columnconfigure(0, weight=1)
        scroll = ttk.Scrollbar(dialog, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.grid(row=0, column=1, sticky="ns", pady=8)
        table.bind("<space>", self.toggle)
        table.bind("<ButtonRelease-1>", self.clicked)
        side = ttk.Frame(dialog)
        side.grid(row=0, column=2, sticky="n", padx=8, pady=8)
        commands: list[tuple[str, Any]] = [
            ("Check", self.toggle),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
            ("Check all", lambda: self.tick(self.order)),
            ("Check none", lambda: self.tick(())),
        ]
        if self.csv:
            commands.append(("Check Extras", lambda: self.tick({*self.ticked, *EXTRA_COLUMNS})))
        for label, command in commands:
            ttk.Button(side, text=local(window, label), command=command).pack(fill="x", pady=2)

    def _build_options(self) -> None:
        window, current = self.window, self.current
        options = ttk.Frame(self.dialog)
        options.grid(row=1, column=0, columnspan=3, sticky="ew", padx=8)

        def choice(row: int, label: str, values: tuple[str, ...], start: str) -> ttk.Combobox:
            ttk.Label(options, text=local(window, label)).grid(row=row, column=0, sticky="w")
            box = ttk.Combobox(options, values=values, width=12)
            box.set(start)
            box.grid(row=row, column=1, sticky="w", padx=6, pady=3)
            return translate_choices(window, box)

        self.separator = choice(
            0, "Separator", tuple(SEPARATORS), separator_name(current.separator)
        )
        self.quote = choice(
            1, "Quote character", ('"', "'", "`", _NO_QUOTE), current.quote or _NO_QUOTE
        )
        self.extra_separator = choice(
            2, "Between Extras", (EXTRA_SEPARATOR, "<&>"), current.extra_separator
        )
        ttk.Label(options, text=local(window, "Replace line breaks with")).grid(
            row=3, column=0, sticky="w"
        )
        self.line_break = ttk.Entry(options, width=14)
        self.line_break.insert(0, current.line_break or "")
        self.line_break.grid(row=3, column=1, sticky="w", padx=6, pady=3)
        self.titles = tk.BooleanVar(self.dialog, value=current.titles)
        self.quote_all = tk.BooleanVar(self.dialog, value=current.quote_all)
        self.protect_formulas = tk.BooleanVar(self.dialog, value=current.protect_formulas)
        for row, (label, variable) in enumerate(
            (
                ("Write a title row", self.titles),
                ("Quote every value", self.quote_all),
                ("Stop spreadsheet formulas", self.protect_formulas),
            )
        ):
            ttk.Checkbutton(options, text=local(window, label), variable=variable).grid(
                row=row, column=2, sticky="w", padx=6
            )

    def show(self, focus: str) -> None:
        self.table.delete(*self.table.get_children())
        for name in self.order:
            values = ("☑" if name in self.ticked else "☐", local(self.window, self.labels[name]))
            self.table.insert("", "end", iid=name, values=values)
        self.table.selection_set(focus)
        self.table.focus(focus)
        self.table.see(focus)

    def toggle(self, _event: tk.Event | None = None) -> str:
        if name := self.table.focus():
            self.ticked.symmetric_difference_update({name})
            self.show(name)
        return "break"

    def move(self, delta: int) -> None:
        if name := self.table.focus():
            index = self.order.index(name)
            if 0 <= index + delta < len(self.order):
                self.order.insert(index + delta, self.order.pop(index))
                self.show(name)

    def tick(self, names: Any) -> None:
        self.ticked = set(names)
        self.show(self.table.focus() or self.order[0])

    def clicked(self, event: tk.Event) -> None:
        if self.table.identify_column(event.x) == "#1" and self.table.identify_row(event.y):
            self.toggle()

    def read(self) -> CsvLayout:
        columns = tuple(name for name in self.order if name in self.ticked)
        if not columns:
            raise ValueError(local(self.window, "Choose at least one column."))
        if not self.csv:
            return CsvLayout(columns)
        separator = parse_separator(self.separator.get())
        quote = parse_quote(self.quote.get())
        check_characters(separator, quote)
        if self.quote_all.get() and not quote:
            raise ValueError("Choose a quote character to quote every value.")
        return CsvLayout(
            columns,
            separator,
            self.titles.get(),
            self.quote_all.get(),
            self.line_break.get() or None,
            quote,
            parse_extra_separator(self.extra_separator.get()),
            self.protect_formulas.get(),
        )

    def accept(self) -> None:
        try:
            self.result = self.read()
        except ValueError as error:
            messagebox.showerror(
                local(self.window, self.title), local_error(self.dialog, error), parent=self.dialog
            )
            return
        self.dialog.destroy()


def _known_columns(
    window: CatalogWindow, text: str, *, extras: bool
) -> tuple[tuple[str, ...], list[str]]:
    """Split a remembered column list into columns of this catalog and missing ones."""
    known = csv_columns(window.service.catalog, extras=extras)
    names = list(dict.fromkeys(name for name in text.split(",") if name))
    return (
        tuple(name for name in names if name in known) or MOVIE_FIELDS,
        [name for name in names if name not in known],
    )


class CsvControls:
    """The CSV choices of the export dialog."""

    def __init__(
        self, window: CatalogWindow, dialog: tk.Toplevel, parent: tk.Misc, row: int
    ) -> None:
        self.window = window
        self.dialog = dialog
        # None writes the standard layout.
        self.layout: CsvLayout | None = None
        self.amc_tags = tk.BooleanVar(dialog, value=False)
        ttk.Checkbutton(
            parent,
            text=local(window, "Use original AMC field tags"),
            variable=self.amc_tags,
            command=self.changed,
        ).grid(row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
        self.button = ttk.Button(
            parent, text=local(window, "Columns..."), command=self.choose_columns
        )
        self.button.grid(row=row + 1, column=0, columnspan=3, sticky="w", padx=8, pady=4)

    def changed(self) -> None:
        self.button.state(["disabled" if self.amc_tags.get() else "!disabled"])

    def choose_columns(self) -> None:
        self.layout = ColumnsDialog(self.window, self.dialog, self.layout).result

    def arguments(self) -> dict[str, Any]:
        if self.amc_tags.get():
            return {"csv_amc_compatible": True}
        return {"csv_layout": self.layout} if self.layout else {}

    def values(self) -> dict[str, str]:
        values = {"amc_tags": flag_text(self.amc_tags.get())}
        if (layout := self.layout) is not None:
            values |= {
                "columns": ",".join(layout.columns),
                "separator": layout.separator,
                "titles": flag_text(layout.titles),
                "quote_all": flag_text(layout.quote_all),
                "line_break": layout.line_break or "",
                "quote": layout.quote,
                "extra_separator": layout.extra_separator,
                "protect_formulas": flag_text(layout.protect_formulas),
            }
        return values

    def apply(self, values: Mapping[str, str]) -> list[str]:
        self.amc_tags.set(values.get("amc_tags") == "1")
        self.changed()
        self.layout = None
        if "columns" not in values:
            return []
        columns, missing = _known_columns(self.window, values["columns"], extras=True)
        self.layout = CsvLayout(
            columns,
            parse_separator(values.get("separator", ",")),
            values.get("titles") != "0",
            values.get("quote_all") == "1",
            values.get("line_break") or None,
            parse_quote(values.get("quote", '"')),
            parse_extra_separator(values.get("extra_separator", "")),
            values.get("protect_formulas") == "1",
        )
        return missing


class SqlControls:
    """The SQL choices of the export dialog."""

    _DATABASES = {"MySQL or MariaDB": "mysql", "SQLite or PostgreSQL": "standard"}

    def __init__(
        self, window: CatalogWindow, dialog: tk.Toplevel, parent: tk.Misc, row: int
    ) -> None:
        self.window = window
        self.dialog = dialog
        self.columns: CsvLayout | None = None
        frame = ttk.LabelFrame(parent, text="SQL")
        frame.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=8)
        frame.columnconfigure(1, weight=1)
        self.entries: dict[str, ttk.Entry] = {}
        for line, (key, label, value) in enumerate(
            (
                ("movies_table", "Movies table", "movies"),
                ("extras_table", "Extras table", "extras"),
                ("line_break", "Replace line breaks with", ""),
            )
        ):
            ttk.Label(frame, text=local(window, label)).grid(row=line, column=0, sticky="w", padx=6)
            self.entries[key] = ttk.Entry(frame, width=20)
            self.entries[key].insert(0, value)
            self.entries[key].grid(row=line, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(frame, text=local(window, "Date format")).grid(
            row=3, column=0, sticky="w", padx=6
        )
        self.date_format = ttk.Combobox(
            frame, values=("yyyy-mm-dd", "yyyymmdd", "dd/mm/yyyy", "mm/dd/yyyy"), width=20
        )
        self.date_format.set("yyyy-mm-dd")
        self.date_format.grid(row=3, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(frame, text=local(window, "Database")).grid(row=4, column=0, sticky="w", padx=6)
        self.database = ttk.Combobox(
            frame, values=tuple(self._DATABASES), state="readonly", width=20
        )
        self.database.current(0)
        self.database.grid(row=4, column=1, sticky="ew", padx=6, pady=2)
        self.flags: dict[str, tk.BooleanVar] = {}
        for line, (key, label, checked) in enumerate(
            (
                ("extras", "Include Extras", True),
                ("drop", "Delete existing tables first", False),
                ("create", "Create the tables", True),
                ("update", "Update existing rows", False),
            ),
            5,
        ):
            self.flags[key] = tk.BooleanVar(dialog, value=checked)
            ttk.Checkbutton(frame, text=local(window, label), variable=self.flags[key]).grid(
                row=line, column=0, columnspan=2, sticky="w", padx=6
            )
        self.flags["update"].trace_add("write", self.update_changed)
        ttk.Button(frame, text=local(window, "Columns..."), command=self.choose_columns).grid(
            row=9, column=0, columnspan=2, pady=4
        )

    def update_changed(self, *_event: object) -> None:
        # Updating rows needs the tables that are already in the database.
        if self.flags["update"].get():
            self.flags["drop"].set(False)
            self.flags["create"].set(False)

    def choose_columns(self) -> None:
        self.columns = ColumnsDialog(self.window, self.dialog, self.columns, csv=False).result

    def arguments(self) -> dict[str, Any]:
        date_writer(self.date_format.get())
        layout = SqlLayout(
            self.columns.columns if self.columns else MOVIE_FIELDS,
            self.entries["movies_table"].get().strip(),
            self.entries["extras_table"].get().strip(),
            line_break=self.entries["line_break"].get() or None,
            escape_backslashes=self.database.current() == 0,
            date_format=self.date_format.get(),
            **{key: flag.get() for key, flag in self.flags.items()},
        )
        return {"sql_layout": layout}

    def values(self) -> dict[str, str]:
        return {
            **{key: entry.get() for key, entry in self.entries.items()},
            **{key: flag_text(flag.get()) for key, flag in self.flags.items()},
            "date_format": self.date_format.get(),
            "database": self._DATABASES[self.database.get()],
            **({"columns": ",".join(self.columns.columns)} if self.columns else {}),
        }

    def apply(self, values: Mapping[str, str]) -> list[str]:
        for key, entry in self.entries.items():
            entry.delete(0, "end")
            entry.insert(0, values.get(key, ""))
        self.date_format.set(values.get("date_format", ""))
        self.database.current(int(values.get("database") == "standard"))
        for key in ("update", "extras", "drop", "create"):
            self.flags[key].set(values.get(key) == "1")
        self.update_changed()
        self.columns = None
        if "columns" not in values:
            return []
        columns, missing = _known_columns(self.window, values["columns"], extras=False)
        self.columns = CsvLayout(columns)
        return missing


class PictureControls:
    """What an export does with pictures."""

    def __init__(
        self,
        window: CatalogWindow,
        dialog: tk.Toplevel,
        parent: tk.Misc,
        row: int,
        format_name: str,
    ) -> None:
        frame = ttk.LabelFrame(parent, text=local(window, "Pictures"))
        frame.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=8)
        self.actions = {local(window, "Keep pictures as they are"): ""}
        for key in EXPORT_ACTIONS:
            if key != "store" or format_name in {"json", "amc"}:
                label = "Leave pictures out" if key == "remove" else ACTIONS[key]
                self.actions[local(window, label)] = key
        self.includes = {local(window, label): key for key, label in INCLUDE.items()}
        self.action = ttk.Combobox(frame, values=tuple(self.actions), state="readonly", width=38)
        self.include = ttk.Combobox(frame, values=tuple(self.includes), state="readonly", width=38)
        for box in (self.action, self.include):
            box.current(0)
            box.pack(anchor="w", fill="x", padx=6, pady=2)
        self.sources: dict[str, tk.BooleanVar] = {}
        self.checks = []
        for key, label in SOURCES.items():
            self.sources[key] = tk.BooleanVar(dialog, value=True)
            check = ttk.Checkbutton(frame, text=local(window, label), variable=self.sources[key])
            check.pack(anchor="w", padx=6)
            self.checks.append(check)
        self.action.bind("<<ComboboxSelected>>", self.changed)
        self.changed()

    def changed(self, _event: tk.Event | None = None) -> None:
        state = "!disabled" if self.actions[self.action.get()] else "disabled"
        for control in (self.include, *self.checks):
            control.state([state])

    def job(self) -> PictureJob | None:
        action = self.actions[self.action.get()]
        if not action:
            return None
        chosen = frozenset(key for key, value in self.sources.items() if value.get())
        return PictureJob(action, chosen, self.includes[self.include.get()])

    def values(self) -> dict[str, str]:
        return {
            "pictures": self.actions[self.action.get()],
            "picture_include": self.includes[self.include.get()],
            "picture_sources": ",".join(k for k, value in self.sources.items() if value.get()),
        }

    def apply(self, values: Mapping[str, str]) -> None:
        for box, choices, key in (
            (self.action, self.actions, "pictures"),
            (self.include, self.includes, "picture_include"),
        ):
            keys = list(choices.values())
            value = values.get(key, "")
            box.current(keys.index(value) if value in keys else 0)
        chosen = values.get("picture_sources", "").split(",")
        for key, variable in self.sources.items():
            variable.set(key in chosen)
        self.changed()


def _export_with_scope(
    self: CatalogWindow, destination: str, format_name: str, *, destination_exists: bool
) -> None:
    """Ask "Movies to include" and an export sort order, then export."""
    ExportDialog(self, destination, format_name, destination_exists=destination_exists)


class ExportDialog:
    """The options of one catalog export to a file that is already chosen."""

    def __init__(
        self,
        window: CatalogWindow,
        destination: str,
        format_name: str,
        *,
        destination_exists: bool,
        embedded: tuple[tk.Toplevel, ttk.Frame] | None = None,
    ) -> None:
        self.window = window
        self.destination = destination
        self.format_name = format_name
        self.destination_exists = destination_exists
        self.embedded = embedded is not None
        parent: tk.Misc
        if embedded is None:
            dialog = tk.Toplevel(window)
            dialog.title("Export options")
            dialog.transient(window.winfo_toplevel())
            parent = dialog
        else:
            dialog, parent = embedded
        self.dialog = dialog
        left, right = ttk.Frame(parent), ttk.Frame(parent)
        left.grid(row=0, column=0, sticky="nw")
        right.grid(row=0, column=1, sticky="new")
        right.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=1)  # Only the fields here can get smaller.
        self.scope, self.sort, row = window._build_export_scope_controls(left, 0)
        self.details: CsvControls | SqlControls | None = None
        if format_name == "csv":
            self.details = CsvControls(window, dialog, left, row)
        elif format_name == "sql":
            self.details = SqlControls(window, dialog, right, 0)
        else:
            ttk.Label(
                left,
                text=local(
                    window,
                    "This format always has every field it can hold. "
                    "Choose fields with CSV or SQL.",
                ),
                wraplength=360,
                justify="left",
            ).grid(row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
        self.xml_encoding: ttk.Combobox | None = None
        if format_name == "xml":
            ttk.Label(left, text=local(window, "XML encoding")).grid(
                row=row + 1, column=0, padx=8, pady=4, sticky="w"
            )
            self.xml_encoding = ttk.Combobox(
                left, state="readonly", values=XML_COPY_ENCODINGS, width=15
            )
            self.xml_encoding.set(catalog_xml_encoding(window.service.catalog.metadata))
            self.xml_encoding.grid(row=row + 1, column=1, columnspan=2, padx=8, pady=4, sticky="ew")
        self.pictures = (
            PictureControls(window, dialog, right, 1, format_name)
            if format_name != "html"
            else None
        )
        self.open_after = tk.BooleanVar(dialog, value=False)
        ttk.Checkbutton(
            left, text=local(window, "Open the exported file"), variable=self.open_after
        ).grid(row=row + 2, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
        self.saved = SettingsBar(
            window,
            dialog,
            parent,
            format_name,
            read=self.values,
            apply=self.apply,
            check=self.arguments,
        )
        self.saved.frame.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(12, 0))
        target = destination or "*." + format_name
        if destination_exists:
            target = local(window, "This file already exists: {name}").format(name=destination)
        self.route = TransferRoute(parent, window.service.path.name, target)
        self.route.frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 0))
        if self.embedded:
            return
        buttons = ttk.Frame(dialog)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(
            side="left", padx=(0, 4)
        )
        if format_name not in {"html", "sql"}:
            ttk.Button(buttons, text=local(window, "Preview Export"), command=self.preview).pack(
                side="left", padx=4
            )
        ttk.Button(buttons, text=local(window, "Export..."), command=self.accept).pack(side="left")
        make_modal(dialog)

    def values(self) -> dict[str, str]:
        return {
            "scope": self.scope.get(),
            "sort": self.sort.text(),
            "open": flag_text(self.open_after.get()),
            **(self.details.values() if self.details else {}),
            **(self.pictures.values() if self.pictures else {}),
        }

    def apply(self, values: Mapping[str, str]) -> list[str]:
        self.scope.set(values.get("scope", "all"))
        missing = self.sort.set_text(values.get("sort", ""))
        self.open_after.set(values.get("open") == "1")
        if self.details:
            missing += self.details.apply(values)
        if self.pictures:
            self.pictures.apply(values)
        return missing

    def arguments(self) -> dict[str, Any]:
        """Return the arguments of the export. Raise ValueError when a choice is wrong."""
        arguments = self.sort.arguments()
        if self.xml_encoding is not None:
            arguments["xml_encoding"] = self.xml_encoding.get()
        if self.details:
            arguments |= self.details.arguments()
        if self.pictures and (job := self.pictures.job()) is not None:
            arguments["pictures"] = job
        return arguments

    def preview(self) -> None:
        try:
            report = self.window.service.preview_export(
                format=self.format_name,
                movies=self.window._movies_by_scope(self.scope.get()),
                **self.arguments(),
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Export options"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        messagebox.showinfo(
            local(self.dialog, "Preview Export"),
            local_error(self.dialog, report),
            parent=self.dialog,
        )

    def accept(self) -> None:
        movies = self.window._movies_by_scope(self.scope.get())
        if movies is not None and not movies:
            messagebox.showerror(
                local(self.dialog, "Export options"),
                local(self.dialog, "No movies match that scope."),
                parent=self.dialog,
            )
            return
        try:
            pictures = self.window.service.export(
                self.destination, format=self.format_name, movies=movies, **self.arguments()
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Could not export catalog"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.saved.remember()
        remember_export(self.window, self.destination)
        open_after = self.open_after.get()
        if not self.embedded:
            self.dialog.destroy()
        completion = f"Exported to {self.destination}."
        if self.format_name == "amc" and self.destination_exists:
            completion += f"\nPrevious file: {Path(self.destination).with_suffix('.bak')}"
        if isinstance(pictures, PictureResult):
            completion += "\n\n" + result_text(pictures, done=True)
        messagebox.showinfo(
            local(self.window, "Export complete"),
            local_error(self.window, completion),
            parent=self.window,
        )
        if open_after:
            open_exported(self.window, self.destination)
