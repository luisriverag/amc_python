"""Import, export, backup and recovery of catalogs."""

from __future__ import annotations

import functools
import os
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .application import CatalogService
from .catalog import Catalog
from .csv_export import MOVIE_FIELDS, SEPARATORS, CsvLayout, csv_columns
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_picture_files import result_text
from .media import (
    DEFAULT_MEDIA_EXTENSIONS,
    attach_media_pictures,
    discover_media,
    merge_media_parts,
    movie_from_media,
)
from .model import Movie
from .omdb import DEFAULT_TIMEOUT as DEFAULT_OMDB_TIMEOUT
from .omdb import fetch_omdb_record, imdb_id_from_url, preview_omdb_update
from .picture_tools import (
    ACTIONS,
    EXPORT_ACTIONS,
    INCLUDE,
    SOURCES,
    PictureJob,
    PictureResult,
)
from .scripts import ScriptMergePreview
from .sql_export import SqlLayout
from .storage import csv_headers
from .template_files import recent_templates, remember_templates
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_EXPORT_SORT_FIELDS = (
    "title",
    "original_title",
    "year",
    "director",
    "category",
    "rating",
    "length",
)


def parse_extensions(text: str) -> set[str] | None:
    """Parse a comma-separated extension list the same way the CLI's
    ``import-media --extensions`` does: blank input means no filter."""
    if text.strip().casefold() == "default":
        return set(DEFAULT_MEDIA_EXTENSIONS)
    extensions = {item.strip() for item in text.split(",") if item.strip()}
    return extensions or None


def import_external(self: CatalogWindow) -> None:
    from .connectors import import_external

    path = filedialog.askopenfilename(parent=self, filetypes=[("Movie data", "*.xml *.gcs *.nfo")])
    if path:
        try:
            self._show_import_preview(import_external(Path(path)))
        except _SERVICE_ERRORS as exc:
            messagebox.showerror(local(self, "Import"), str(exc), parent=self)


def import_jellyfin(self: CatalogWindow) -> None:
    from .connectors import jellyfin_movies
    from .review import run_scan

    server = simpledialog.askstring(
        "Jellyfin", local(self, "HTTPS address of your trusted server"), parent=self
    )
    if not server:
        return
    token = simpledialog.askstring("Jellyfin", f"API key for {server}", show="*", parent=self)
    if token:
        run_scan(
            self,
            "Jellyfin",
            lambda cancel, progress: jellyfin_movies(server, token, cancel),
            self._show_import_preview,
        )


def import_catalog(self: CatalogWindow) -> None:
    headers: dict[str, str] = {}
    reload: Callable[[dict[str, str]], Catalog] | None = None
    selected = filedialog.askopenfilename(
        parent=self.winfo_toplevel(),
        title=local(self, "Import catalog"),
        filetypes=(("Catalogs", "*.json *.xml *.csv *.amc"), ("All files", "*")),
    )
    if not selected:
        return
    try:
        if Path(selected).suffix.casefold() == ".csv":
            delimiter = simpledialog.askstring(
                local(self, "CSV import"),
                local(self, "Column separator (comma, semicolon or tab)"),
                initialvalue=self._preferences.csv_delimiter,
                parent=self,
            )
            if delimiter is None:
                return
            separator = {"comma": ",", "semicolon": ";", "tab": "\t"}.get(
                delimiter.casefold(), delimiter
            )
            if separator not in (",", ";", "\t"):
                raise ValueError("Choose comma, semicolon or tab.")
            encoding = simpledialog.askstring(
                local(self, "CSV import"),
                "Text encoding (utf-8-sig or cp1252)",
                initialvalue=self._preferences.csv_encoding,
                parent=self,
            )
            if encoding is None:
                return
            if encoding not in ("cp1252", "utf-8-sig", "utf-8"):
                raise ValueError("Choose UTF-8 or Windows-1252.")
            incoming = self.service.prepare_import(
                selected, csv_delimiter=separator, csv_encoding=encoding
            )
            self._preferences = replace(
                self._preferences, csv_delimiter=delimiter, csv_encoding=encoding
            )
            self._save_preferences()
            headers = csv_headers(selected, encoding=encoding, delimiter=separator)
            reload = functools.partial(
                _reload_csv, self.service, selected, separator=separator, encoding=encoding
            )
        else:
            incoming = self.service.prepare_import(selected)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Could not import catalog"), str(error), parent=self)
        return
    if reload is None:
        self._show_import_preview(incoming)
    else:
        self._show_import_preview(incoming, headers, reload)


def _reload_csv(
    service: CatalogService,
    path: str,
    columns: dict[str, str],
    *,
    separator: str,
    encoding: str,
) -> Catalog:
    return service.prepare_import(
        path, csv_delimiter=separator, csv_encoding=encoding, csv_columns=columns
    )


def import_media(self: CatalogWindow) -> None:
    """Batch-add movies from chosen media files or a folder.

    Mirrors the CLI's ``import-media``/``--recursive``, including its
    folder-expansion bound (see `amc.media.discover_media`).
    """
    from_folder = messagebox.askyesnocancel(
        local(self, "Import media"),
        local(self, "Import from a folder (Yes) or choose individual files (No)?"),
        parent=self.winfo_toplevel(),
    )
    if from_folder is None:
        return
    if from_folder:
        selected_folder = filedialog.askdirectory(
            parent=self.winfo_toplevel(),
            title=local(self, "Choose a media folder"),
        )
        if not selected_folder:
            return
        recursive = messagebox.askyesno(
            local(self, "Import media"),
            local(self, "Include files in subfolders?"),
            parent=self.winfo_toplevel(),
        )
        max_depth = None
        if recursive:
            depth_text = simpledialog.askstring(
                local(self, "Import media"),
                "Maximum subfolder depth (0 = this folder only)?\nLeave blank for unlimited.",
                parent=self.winfo_toplevel(),
            )
            if depth_text and depth_text.strip():
                try:
                    max_depth = int(depth_text)
                except ValueError:
                    messagebox.showerror(
                        local(self, "Could not import media"),
                        local(self, "Maximum depth must be a non-negative integer."),
                        parent=self,
                    )
                    return
        extensions_text = simpledialog.askstring(
            local(self, "Import media"),
            "Limit to these extensions (comma-separated, e.g. mkv,mp4,wav)?\n"
            "Enter 'default' for common video types; leave blank for every file.",
            parent=self.winfo_toplevel(),
        )
        extensions = parse_extensions(extensions_text) if extensions_text else None
        title_filter_pattern = simpledialog.askstring(
            local(self, "Import media"),
            "Filename cleanup regex (matching text is removed)?\n"
            "Leave blank to keep the original filename-derived title.",
            parent=self.winfo_toplevel(),
        )
        title_filter_pattern = title_filter_pattern or None
        merge_parts = messagebox.askyesno(
            local(self, "Import media"),
            local(self, "Merge adjacent CD1/CD2-style files into one movie?"),
            parent=self.winfo_toplevel(),
        )
        import_pictures = messagebox.askyesno(
            local(self, "Import media"),
            local(self, "Attach same-name or folder poster images?"),
            parent=self.winfo_toplevel(),
        )
        embed_pictures = import_pictures and messagebox.askyesno(
            local(self, "Import media"),
            local(
                self,
                "Embed found poster images in the catalog?\nChoose No to keep links to the image files.",
            ),
            parent=self.winfo_toplevel(),
        )
        extraction = simpledialog.askstring(
            local(self, "Import media"),
            "Metadata extraction mode: full, defer, or skip?",
            initialvalue="full",
            parent=self.winfo_toplevel(),
        )
        if extraction is None:
            return
        extraction = extraction.strip().casefold()
        if extraction not in {"full", "defer", "skip"}:
            messagebox.showerror(
                local(self, "Could not import media"),
                local(self, "Extraction mode must be full, defer, or skip."),
                parent=self,
            )
            return
        try:
            paths = discover_media(
                [Path(selected_folder)],
                recursive=recursive,
                max_depth=max_depth,
                extensions=extensions,
            )
        except ValueError as error:
            messagebox.showerror(local(self, "Could not import media"), str(error), parent=self)
            return
        if not paths:
            messagebox.showinfo(
                local(self, "Import media"),
                local(self, "No media files were found."),
                parent=self,
            )
            return
    else:
        selected = filedialog.askopenfilenames(
            parent=self.winfo_toplevel(),
            title=local(self, "Choose media files"),
        )
        if not selected:
            return
        paths = [Path(item) for item in selected]
        merge_parts = False
        import_pictures = False
        embed_pictures = False
        extraction = "full"
        title_filter_pattern = None
    self._import_media_paths(
        paths,
        merge_parts=merge_parts,
        import_pictures=import_pictures,
        embed_pictures=embed_pictures,
        extraction=extraction,
        title_filter_pattern=title_filter_pattern,
    )


def _import_media_paths(
    self: CatalogWindow,
    paths: list[Path],
    *,
    merge_parts: bool = False,
    import_pictures: bool = False,
    embed_pictures: bool = False,
    extraction: str = "full",
    title_filter_pattern: str | None = None,
) -> None:
    """Inspect resolved media paths with progress/cancel, then add atomically."""
    total = len(paths)
    dialog = tk.Toplevel(self)
    dialog.title("Import media")
    dialog.transient(self.winfo_toplevel())
    status = ttk.Label(
        dialog,
        text=f"Ready to inspect {total} file(s).",
        width=48,
        anchor="w",
    )
    status.grid(row=0, column=0, padx=8, pady=8)
    cancelled = {"value": False}
    cancel_button = ttk.Button(
        dialog, text="Cancel", command=lambda: cancelled.__setitem__("value", True)
    )
    cancel_button.grid(row=1, column=0, sticky="e", padx=8, pady=(0, 8))
    make_modal(dialog, focus=cancel_button)

    movies: list[Movie] = []
    for index, path in enumerate(paths, start=1):
        if cancelled["value"]:
            break
        status.configure(text=f"Inspecting {index}/{total}: {path.name}")
        dialog.update()
        try:
            movies.append(
                movie_from_media(
                    path,
                    extraction=extraction,
                    title_filter_pattern=title_filter_pattern,
                )
            )
        except ValueError as error:
            messagebox.showerror(local(dialog, "Could not import media"), str(error), parent=dialog)
            dialog.destroy()
            return
    if cancelled["value"]:
        dialog.destroy()
        return
    source_count = len(movies)
    if import_pictures:
        try:
            movies = attach_media_pictures(list(zip(paths, movies)), embed=embed_pictures)
        except (OSError, ValueError) as error:
            messagebox.showerror(local(dialog, "Could not import media"), str(error), parent=dialog)
            dialog.destroy()
            return
    if merge_parts:
        movies = merge_media_parts(list(zip(paths, movies)))
    try:
        self.service.add_many(movies)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(dialog, "Could not import media"), str(error), parent=dialog)
        dialog.destroy()
        return
    dialog.destroy()
    self.refresh()
    summary = (
        f"Imported {len(movies)} movie(s) from {source_count} media file(s)."
        if merge_parts
        else f"Imported {len(movies)} media file(s)."
    )
    messagebox.showinfo(local(self, "Import complete"), summary, parent=self)


def export_catalog(self: CatalogWindow) -> None:
    selected = filedialog.asksaveasfilename(
        parent=self.winfo_toplevel(),
        title=local(self, "Export catalog"),
        defaultextension=".xml",
        filetypes=(
            ("AMC Python JSON", "*.json"),
            ("AMC XML", "*.xml"),
            ("CSV", "*.csv"),
            ("HTML", "*.html"),
            ("SQL commands", "*.sql"),
            ("AMC native", "*.amc"),
        ),
    )
    if not selected:
        return
    suffix = Path(selected).suffix.casefold()
    formats = {
        ".json": "json",
        ".xml": "xml",
        ".csv": "csv",
        ".html": "html",
        ".htm": "html",
        ".sql": "sql",
        ".amc": "amc",
    }
    try:
        format_name = formats[suffix]
    except KeyError:
        messagebox.showerror(
            local(self, "Could not export catalog"),
            local(self, "Choose a .json, .xml, .csv, .html, .sql, or .amc destination."),
            parent=self,
        )
        return
    if Path(selected).resolve() == self.service.path.resolve():
        messagebox.showerror(
            local(self, "Export"),
            local(self, "Choose a separate file for the export."),
            parent=self,
        )
        return
    destination_exists = Path(selected).exists()
    if format_name == "html" and messagebox.askyesno(
        local(self, "Export HTML"),
        local(
            self,
            "Use an Ant Movie Catalog template — a real .html file with $$TAG_NAME placeholders from AMC's own HTML export? Choose No for AMC Python's own default table export.",
        ),
        parent=self,
    ):
        self._export_html_template(selected)
        return
    if format_name == "amc":
        backup_note = (
            f"\n\nThe existing file will be preserved as {Path(selected).with_suffix('.bak')}."
            if destination_exists
            else ""
        )
        if not messagebox.askyesno(
            local(self, "Export AMC 4.2 catalog?"),
            "Windows-1252 export was verified with AMC 4.2.3.2 beta. "
            "Keep your AMC Python JSON catalog and test the exported file "
            f"in your AMC version before relying on it.{backup_note}\n\n"
            "Continue?",
            parent=self,
        ):
            return
    self._export_with_scope(selected, format_name, destination_exists=destination_exists)


def export_html_template_dialog(self: CatalogWindow) -> None:
    """Open the two-template HTML exporter through a discoverable direct action."""
    destination = filedialog.asksaveasfilename(
        parent=self.winfo_toplevel(),
        title=local(self, "Export HTML template — choose full catalog page"),
        defaultextension=".html",
        filetypes=(("HTML", "*.html *.htm"),),
    )
    if destination:
        self._export_html_template(destination)


def _movies_by_scope(self: CatalogWindow, scope: str) -> list[Movie] | None:
    """Resolve a "Movies to include" choice to an explicit list, or
    None for the whole catalog, matching upstream's Export dialog."""
    if scope == "all":
        return None
    if scope == "selected":
        return self.selected_movies()
    if scope == "checked":
        return [movie for movie in self.service.catalog if movie.checked]
    if scope == "visible":
        return [self.service.catalog.get(int(iid)) for iid in self.table.get_children()]
    raise ValueError(f"unknown export scope: {scope!r}")


def _build_export_scope_controls(
    self: CatalogWindow, dialog: tk.Toplevel, start_row: int
) -> tuple[tk.StringVar, tk.StringVar, tk.BooleanVar, int]:
    """Build the "Movies to include"/"Sort by" controls shared by both
    export dialogs, matching upstream's own Export screen (All/Selected/
    Checked/Visible, each with a live count, plus an export-time sort
    order independent of the catalog's current order). Returns the
    scope/sort-by/reverse variables and the next unused grid row."""
    counts = {
        "all": len(self.service.catalog),
        "selected": len(self.selected_movies()),
        "checked": sum(1 for movie in self.service.catalog if movie.checked),
        "visible": len(self.table.get_children()),
    }
    scope = tk.StringVar(value="all")
    row = start_row
    ttk.Label(dialog, text="Movies to include:").grid(
        row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0)
    )
    row += 1
    for key in ("all", "selected", "checked", "visible"):
        ttk.Radiobutton(
            dialog, text=f"{key.capitalize()} ({counts[key]})", variable=scope, value=key
        ).grid(row=row, column=0, columnspan=3, sticky="w", padx=24)
        row += 1
    sort_by = tk.StringVar(value="")
    ttk.Label(dialog, text="Sort by:").grid(row=row, column=0, sticky="w", padx=8, pady=(8, 0))
    sort_combo = ttk.Combobox(
        dialog,
        textvariable=sort_by,
        values=("", *_EXPORT_SORT_FIELDS),
        state="readonly",
        width=14,
    )
    sort_combo.grid(row=row, column=1, sticky="w", pady=(8, 0))
    reverse = tk.BooleanVar(value=False)
    ttk.Checkbutton(dialog, text="Reverse", variable=reverse).grid(
        row=row, column=2, sticky="w", pady=(8, 0)
    )
    return scope, sort_by, reverse, row + 1


def _choose_csv_layout(
    self: CatalogWindow, parent: tk.Toplevel, chosen: list[CsvLayout], *, csv: bool = True
) -> None:
    """Choose and order the columns. *chosen* receives the layout."""
    labels = csv_columns(self.service.catalog)
    current = chosen[0] if chosen else CsvLayout(tuple(labels))
    dialog = tk.Toplevel(parent)
    title = "CSV Columns" if csv else "SQL Columns"
    dialog.title(local(self, title))
    dialog.transient(parent)
    order = [*current.columns, *(name for name in labels if name not in current.columns)]
    ticked = set(current.columns)
    table = ttk.Treeview(
        dialog,
        columns=("use", "field"),
        show="headings",
        height=14,
        selectmode="browse",
        style="Catalog.Treeview",
    )
    table.heading("use", text="☑")
    table.column("use", width=36, stretch=False)
    table.heading("field", text=local(self, "Field"))
    table.column("field", width=260)
    table.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
    dialog.rowconfigure(0, weight=1)
    dialog.columnconfigure(0, weight=1)
    scroll = ttk.Scrollbar(dialog, command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.grid(row=0, column=1, sticky="ns", pady=8)

    def show(focus: str) -> None:
        table.delete(*table.get_children())
        for name in order:
            values = ("☑" if name in ticked else "☐", labels[name])
            table.insert("", "end", iid=name, values=values)
        table.selection_set(focus)
        table.focus(focus)
        table.see(focus)

    def toggle(_event: tk.Event | None = None) -> str:
        if name := table.focus():
            ticked.symmetric_difference_update({name})
            show(name)
        return "break"

    def move(delta: int) -> None:
        if name := table.focus():
            index = order.index(name)
            if 0 <= index + delta < len(order):
                order.insert(index + delta, order.pop(index))
                show(name)

    def tick_all(value: bool) -> None:
        ticked.clear()
        if value:
            ticked.update(order)
        show(table.focus() or order[0])

    def clicked(event: tk.Event) -> None:
        if table.identify_column(event.x) == "#1" and table.identify_row(event.y):
            toggle()

    table.bind("<space>", toggle)
    table.bind("<ButtonRelease-1>", clicked)
    side = ttk.Frame(dialog)
    side.grid(row=0, column=2, sticky="n", padx=8, pady=8)
    for label, command in (
        ("Check", toggle),
        ("Move up", lambda: move(-1)),
        ("Move down", lambda: move(1)),
        ("Check all", lambda: tick_all(True)),
        ("Check none", lambda: tick_all(False)),
    ):
        ttk.Button(side, text=local(self, label), command=command).pack(fill="x", pady=2)
    options = ttk.Frame(dialog)
    if csv:
        options.grid(row=1, column=0, columnspan=3, sticky="ew", padx=8)
    ttk.Label(options, text=local(self, "Separator")).grid(row=0, column=0, sticky="w")
    separator = ttk.Combobox(options, values=tuple(SEPARATORS), state="readonly", width=12)
    separator.set(next(key for key, value in SEPARATORS.items() if value == current.separator))
    separator.grid(row=0, column=1, sticky="w", padx=6, pady=3)
    ttk.Label(options, text=local(self, "Replace line breaks with")).grid(
        row=1, column=0, sticky="w"
    )
    line_break = ttk.Entry(options, width=14)
    line_break.insert(0, current.line_break or "")
    line_break.grid(row=1, column=1, sticky="w", padx=6, pady=3)
    titles = tk.BooleanVar(dialog, value=current.titles)
    quote_all = tk.BooleanVar(dialog, value=current.quote_all)
    for row, (label, variable) in enumerate(
        (("Write a title row", titles), ("Quote every value", quote_all))
    ):
        ttk.Checkbutton(options, text=local(self, label), variable=variable).grid(
            row=row, column=2, sticky="w", padx=6
        )

    def accept() -> None:
        columns = tuple(name for name in order if name in ticked)
        if not columns:
            messagebox.showerror(
                local(self, title),
                local(self, "Choose at least one column."),
                parent=dialog,
            )
            return
        chosen[:] = [
            CsvLayout(
                columns,
                SEPARATORS[separator.get()],
                titles.get(),
                quote_all.get(),
                line_break.get() or None,
            )
        ]
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=2, column=0, columnspan=3, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text=local(self, "Cancel"), command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text=local(self, "Apply"), command=accept).pack(side="left", padx=(4, 0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    show(order[0])
    make_modal(dialog, focus=table)
    parent.wait_window(dialog)
    if parent.winfo_exists():
        parent.grab_set()


def _build_sql_controls(
    self: CatalogWindow, dialog: tk.Toplevel, row: int, layout: list[CsvLayout]
) -> Callable[[], SqlLayout]:
    """Add the SQL choices to the export dialog. Returns a reader for them."""
    frame = ttk.LabelFrame(dialog, text="SQL")
    frame.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=8)
    entries = {}
    for line, (key, label, value) in enumerate(
        (
            ("movies_table", "Movies table", "movies"),
            ("extras_table", "Extras table", "extras"),
            ("line_break", "Replace line breaks with", ""),
        )
    ):
        ttk.Label(frame, text=local(self, label)).grid(row=line, column=0, sticky="w", padx=6)
        entries[key] = ttk.Entry(frame, width=20)
        entries[key].insert(0, value)
        entries[key].grid(row=line, column=1, sticky="w", padx=6, pady=2)
    ttk.Label(frame, text=local(self, "Database")).grid(row=3, column=0, sticky="w", padx=6)
    database = ttk.Combobox(
        frame, values=("MySQL or MariaDB", "SQLite or PostgreSQL"), state="readonly", width=20
    )
    database.current(0)
    database.grid(row=3, column=1, sticky="w", padx=6, pady=2)
    flags = {}
    for line, (key, label, checked) in enumerate(
        (
            ("extras", "Include Extras", True),
            ("drop", "Delete existing tables first", False),
            ("create", "Create the tables", True),
            ("update", "Update existing rows", False),
        ),
        4,
    ):
        flags[key] = tk.BooleanVar(dialog, value=checked)
        ttk.Checkbutton(frame, text=local(self, label), variable=flags[key]).grid(
            row=line, column=0, columnspan=2, sticky="w", padx=6
        )

    def update_changed(*_event: object) -> None:
        # Updating rows needs the tables that are already in the database.
        if flags["update"].get():
            flags["drop"].set(False)
            flags["create"].set(False)

    flags["update"].trace_add("write", update_changed)
    ttk.Button(
        frame,
        text=local(self, "Columns..."),
        command=lambda: _choose_csv_layout(self, dialog, layout, csv=False),
    ).grid(row=8, column=0, columnspan=2, pady=4)

    def read() -> SqlLayout:
        return SqlLayout(
            layout[0].columns if layout else MOVIE_FIELDS,
            entries["movies_table"].get().strip(),
            entries["extras_table"].get().strip(),
            line_break=entries["line_break"].get() or None,
            escape_backslashes=database.current() == 0,
            **{key: flag.get() for key, flag in flags.items()},
        )

    return read


def _build_picture_controls(
    self: CatalogWindow, dialog: tk.Toplevel, row: int, format_name: str
) -> Callable[[], PictureJob | None]:
    """Add the picture choices to the export dialog. Returns a reader for them."""
    frame = ttk.LabelFrame(dialog, text=local(self, "Pictures"))
    frame.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=8)
    actions = {local(self, "Keep pictures as they are"): ""}
    for key in EXPORT_ACTIONS:
        if key != "store" or format_name in {"json", "amc"}:
            label = "Leave pictures out" if key == "remove" else ACTIONS[key]
            actions[local(self, label)] = key
    includes = {local(self, label): key for key, label in INCLUDE.items()}
    boxes = []
    for choices in (actions, includes):
        box = ttk.Combobox(frame, values=tuple(choices), state="readonly", width=38)
        box.current(0)
        box.pack(anchor="w", padx=6, pady=2)
        boxes.append(box)
    sources = {}
    checks = []
    for key, label in SOURCES.items():
        sources[key] = tk.BooleanVar(dialog, value=True)
        check = ttk.Checkbutton(frame, text=local(self, label), variable=sources[key])
        check.pack(anchor="w", padx=6)
        checks.append(check)

    def changed(_event: tk.Event | None = None) -> None:
        state = "!disabled" if actions[boxes[0].get()] else "disabled"
        for control in (boxes[1], *checks):
            control.state([state])

    boxes[0].bind("<<ComboboxSelected>>", changed)
    changed()

    def read() -> PictureJob | None:
        action = actions[boxes[0].get()]
        if not action:
            return None
        chosen = frozenset(key for key, value in sources.items() if value.get())
        return PictureJob(action, chosen, includes[boxes[1].get()])

    return read


def _export_with_scope(
    self: CatalogWindow, destination: str, format_name: str, *, destination_exists: bool
) -> None:
    """Ask "Movies to include" and an export sort order, then export."""
    dialog = tk.Toplevel(self)
    dialog.title("Export options")
    dialog.transient(self.winfo_toplevel())
    scope, sort_by, reverse, next_row = self._build_export_scope_controls(dialog, 0)

    compatible = None
    layout: list[CsvLayout] = []
    if format_name == "csv":
        compatible = tk.BooleanVar(dialog, value=False)
        ttk.Checkbutton(dialog, text="Use original AMC field tags", variable=compatible).grid(
            row=next_row, columnspan=3
        )
        next_row += 1
        ttk.Button(
            dialog,
            text=local(dialog, "Columns..."),
            command=lambda: _choose_csv_layout(self, dialog, layout),
        ).grid(row=next_row, columnspan=3, pady=4)
        next_row += 1

    read_sql = None
    if format_name == "sql":
        read_sql = _build_sql_controls(self, dialog, next_row, layout)
        next_row += 1

    read_pictures = None
    if format_name != "html":
        read_pictures = _build_picture_controls(self, dialog, next_row, format_name)
        next_row += 1

    def preview() -> None:
        try:
            report = self.service.preview_export(
                format=format_name,
                movies=self._movies_by_scope(scope.get()),
                sort_by=sort_by.get() or None,
                sort_reverse=reverse.get(),
                csv_amc_compatible=bool(compatible and compatible.get()),
                csv_layout=layout[0] if layout else None,
                pictures=read_pictures() if read_pictures else None,
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(dialog, "Export options"), str(error), parent=dialog)
            return
        messagebox.showinfo(local(dialog, "Preview Export"), report, parent=dialog)

    def accept() -> None:
        movies = self._movies_by_scope(scope.get())
        if movies is not None and not movies:
            messagebox.showerror(
                local(dialog, "Export options"),
                local(dialog, "No movies match that scope."),
                parent=dialog,
            )
            return
        try:
            export = self.service.export
            if compatible is not None and compatible.get():
                export = functools.partial(export, csv_amc_compatible=True)
            if read_sql is not None:
                export = functools.partial(export, sql_layout=read_sql())
            elif layout:
                export = functools.partial(export, csv_layout=layout[0])
            if read_pictures is not None and (job := read_pictures()) is not None:
                export = functools.partial(export, pictures=job)
            pictures = export(
                destination,
                format=format_name,
                movies=movies,
                sort_by=sort_by.get() or None,
                sort_reverse=reverse.get(),
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not export catalog"), str(error), parent=dialog
            )
            return
        dialog.destroy()
        completion = f"Exported to {destination}."
        if format_name == "amc" and destination_exists:
            completion += f"\nPrevious file: {Path(destination).with_suffix('.bak')}"
        if isinstance(pictures, PictureResult):
            completion += "\n\n" + result_text(pictures, done=True)
        messagebox.showinfo(local(self, "Export complete"), completion, parent=self)

    buttons = ttk.Frame(dialog)
    buttons.grid(row=next_row, column=0, columnspan=3, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
    if format_name not in {"html", "sql"}:
        ttk.Button(buttons, text=local(dialog, "Preview Export"), command=preview).pack(
            side="left", padx=4
        )
    ttk.Button(buttons, text="Export...", command=accept).pack(side="left")
    make_modal(dialog)


def _pixels(text: str) -> int | None:
    """Read a picture size. A blank field means no limit."""
    text = text.strip()
    if not text:
        return None
    if not text.isdecimal() or len(text) > 8:
        raise ValueError("Enter picture sizes as whole numbers.")
    return int(text)


def _export_html_template(self: CatalogWindow, destination: str) -> None:
    """Render Ant Movie Catalog's own $$TAG_NAME HTML templates.

    Distinct from AMC Python's own {{MOVIES}}-template export: this asks
    for a real AMC template file, so a template the user already has
    keeps working. Mirrors upstream's own Export dialog, which treats
    the full-catalog page and the individual-movie page as two
    independently selected templates (its "Full" and "Individual" tabs);
    this dialog offers the same two-template choice without upstream's
    in-place template editor, since selecting a template file is all
    this port's renderer needs. See amc.html_template for exact tag
    coverage and scope.
    """
    dialog = tk.Toplevel(self)
    dialog.title("Export HTML template")
    dialog.transient(self.winfo_toplevel())

    full_enabled = tk.BooleanVar(value=True)
    full_template = tk.StringVar()
    individual_enabled = tk.BooleanVar(value=False)
    individual_template = tk.StringVar()
    individual_dir = tk.StringVar()
    individual_filename = tk.StringVar(value="{number}.html")
    copy_pictures = tk.BooleanVar(value=False)
    picture_directory = tk.StringVar(value="pictures")
    pictures_only_if_missing = tk.BooleanVar(value=False)
    extra_pictures = tk.BooleanVar(value=False)
    max_width = tk.StringVar()
    max_height = tk.StringVar()
    recent = recent_templates(self)

    def browse_template(target: tk.StringVar, title: str) -> None:
        chosen = filedialog.askopenfilename(
            parent=dialog,
            title=title,
            filetypes=(("HTML template", "*.html *.htm"), ("All files", "*")),
        )
        if chosen:
            target.set(chosen)

    def browse_dir(target: tk.StringVar) -> None:
        chosen = filedialog.askdirectory(
            parent=dialog, title=local(dialog, "Choose a folder for individual movie pages")
        )
        if chosen:
            target.set(chosen)

    def set_row_state(widgets: list[ttk.Widget], enabled: bool) -> None:
        flag = "!disabled" if enabled else "disabled"
        for widget in widgets:
            widget.state([flag])

    full_check = ttk.Checkbutton(dialog, text="Full catalog page", variable=full_enabled)
    full_check.grid(row=0, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
    ttk.Label(dialog, text="Template:").grid(row=1, column=0, sticky="w", padx=(24, 8))
    full_entry = ttk.Combobox(dialog, textvariable=full_template, values=recent, width=40)
    full_entry.grid(row=1, column=1, sticky="we", pady=(0, 8))
    full_browse = ttk.Button(
        dialog,
        text="Browse...",
        command=lambda: browse_template(full_template, "Choose a full-catalog template"),
    )
    full_browse.grid(row=1, column=2, padx=8, pady=(0, 8))

    individual_check = ttk.Checkbutton(
        dialog, text="Individual movie pages", variable=individual_enabled
    )
    individual_check.grid(row=2, column=0, columnspan=3, sticky="w", padx=8)
    ttk.Label(dialog, text="Template:").grid(row=3, column=0, sticky="w", padx=(24, 8))
    individual_entry = ttk.Combobox(
        dialog, textvariable=individual_template, values=recent, width=40
    )
    individual_entry.grid(row=3, column=1, sticky="we")
    individual_browse = ttk.Button(
        dialog,
        text="Browse...",
        command=lambda: browse_template(individual_template, "Choose an individual-movie template"),
    )
    individual_browse.grid(row=3, column=2, padx=8)
    ttk.Label(dialog, text="Folder:").grid(row=4, column=0, sticky="w", padx=(24, 8), pady=(4, 0))
    dir_entry = ttk.Entry(dialog, textvariable=individual_dir, width=40)
    dir_entry.grid(row=4, column=1, sticky="we", pady=(4, 0))
    dir_browse = ttk.Button(dialog, text="Browse...", command=lambda: browse_dir(individual_dir))
    dir_browse.grid(row=4, column=2, padx=8, pady=(4, 0))
    ttk.Label(dialog, text="Filename pattern:").grid(
        row=5, column=0, sticky="w", padx=(24, 8), pady=(4, 8)
    )
    filename_entry = ttk.Entry(dialog, textvariable=individual_filename, width=40)
    filename_entry.grid(row=5, column=1, sticky="we", pady=(4, 8))

    individual_widgets = [
        individual_entry,
        individual_browse,
        dir_entry,
        dir_browse,
        filename_entry,
    ]
    set_row_state(individual_widgets, individual_enabled.get())
    individual_enabled.trace_add(
        "write", lambda *_args: set_row_state(individual_widgets, individual_enabled.get())
    )
    full_widgets = [full_entry, full_browse]
    set_row_state(full_widgets, full_enabled.get())
    full_enabled.trace_add("write", lambda *_args: set_row_state(full_widgets, full_enabled.get()))

    copy_check = ttk.Checkbutton(dialog, text="Copy pictures", variable=copy_pictures)
    copy_check.grid(row=6, column=0, columnspan=3, sticky="w", padx=8)
    ttk.Label(dialog, text="Picture folder:").grid(
        row=7, column=0, sticky="w", padx=(24, 8), pady=(4, 8)
    )
    picture_dir_entry = ttk.Entry(dialog, textvariable=picture_directory, width=40)
    picture_dir_entry.grid(row=7, column=1, sticky="we", pady=(4, 8))
    missing_check = ttk.Checkbutton(
        dialog,
        text="Only if missing",
        variable=pictures_only_if_missing,
    )
    missing_check.grid(row=7, column=2, sticky="w", padx=8, pady=(4, 8))
    extra_check = ttk.Checkbutton(
        dialog, text=local(self, "Include Extra pictures"), variable=extra_pictures
    )
    extra_check.grid(row=8, column=0, columnspan=3, sticky="w", padx=(24, 8))
    picture_widgets: list[ttk.Widget] = [picture_dir_entry, missing_check, extra_check]
    size_row = ttk.Frame(dialog)
    size_row.grid(row=9, column=0, columnspan=3, sticky="w", padx=(24, 8), pady=(4, 0))
    for label, size in (("Maximum width", max_width), ("Maximum height", max_height)):
        ttk.Label(size_row, text=local(self, label)).pack(side="left", padx=(0, 4))
        size_entry = ttk.Entry(size_row, textvariable=size, width=7)
        size_entry.pack(side="left", padx=(0, 12))
        picture_widgets.append(size_entry)
    ttk.Label(size_row, text=local(self, "Pixels. Blank keeps the size.")).pack(side="left")
    set_row_state(picture_widgets, copy_pictures.get())
    copy_pictures.trace_add(
        "write", lambda *_args: set_row_state(picture_widgets, copy_pictures.get())
    )

    scope, sort_by, reverse, next_row = self._build_export_scope_controls(dialog, 10)

    def accept() -> None:
        if not full_enabled.get() and not individual_enabled.get():
            messagebox.showerror(
                local(dialog, "Export HTML template"),
                local(self, "Choose at least one of Full catalog page or Individual movie pages."),
                parent=dialog,
            )
            return
        if full_enabled.get() and not full_template.get():
            messagebox.showerror(
                local(dialog, "Export HTML template"),
                local(self, "Choose a template file for the full catalog page."),
                parent=dialog,
            )
            return
        if individual_enabled.get() and not individual_template.get():
            messagebox.showerror(
                local(dialog, "Export HTML template"),
                local(self, "Choose a template file for individual movie pages."),
                parent=dialog,
            )
            return
        movies = self._movies_by_scope(scope.get())
        if movies is not None and not movies:
            messagebox.showerror(
                local(dialog, "Export HTML template"),
                local(dialog, "No movies match that scope."),
                parent=dialog,
            )
            return
        unresized: list[str] = []
        copying = copy_pictures.get()
        try:
            written = self.service.export_html_template(
                destination,
                full_template=full_template.get() if full_enabled.get() else None,
                individual_template=(
                    individual_template.get() if individual_enabled.get() else None
                ),
                individual_dir=individual_dir.get() or None,
                individual_filename=individual_filename.get() or "{number}.html",
                movies=movies,
                sort_by=sort_by.get() or None,
                sort_reverse=reverse.get(),
                copy_pictures=copying,
                picture_directory=picture_directory.get() or "pictures",
                pictures_only_if_missing=pictures_only_if_missing.get(),
                extra_pictures=copying and extra_pictures.get(),
                max_width=_pixels(max_width.get()) if copying else None,
                max_height=_pixels(max_height.get()) if copying else None,
                unresized=unresized,
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not export catalog"), str(error), parent=dialog
            )
            return
        dialog.destroy()
        used = ((full_enabled, full_template), (individual_enabled, individual_template))
        remember_templates(self, *(path.get() for enabled, path in used if enabled.get()))
        message = "\n".join([f"Wrote {len(written)} file(s).", *unresized[:10]])
        if len(unresized) > 10:
            message += f"\n(+{len(unresized) - 10})"
        messagebox.showinfo(local(self, "Export complete"), message, parent=self)

    buttons = ttk.Frame(dialog)
    buttons.grid(row=next_row, column=0, columnspan=3, sticky="e", padx=8, pady=(0, 8))
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="Export...", command=accept).pack(side="left")
    dialog.columnconfigure(1, weight=1)
    make_modal(dialog, focus=full_entry)


def backup_catalog(self: CatalogWindow) -> None:
    selected = filedialog.asksaveasfilename(
        parent=self.winfo_toplevel(),
        title=local(self, "Back up catalog"),
        defaultextension=self.path.suffix or ".json",
        initialfile=f"{self.path.stem}.backup{self.path.suffix or '.json'}",
        filetypes=((local(self, "Catalog backup"), "*.*"),),
    )
    if not selected:
        return

    try:
        self.service.backup(selected)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Could not back up catalog"), str(error), parent=self)
        return
    self._report_catalog_action("Backed up to {path}.", path=selected)
    messagebox.showinfo(
        local(self, "Backup complete"),
        local(self, "Backed up to {path}.").format(path=selected),
        parent=self,
    )


def restore_catalog(self: CatalogWindow) -> None:
    selected = filedialog.askopenfilename(
        parent=self.winfo_toplevel(),
        title=local(self, "Restore catalog"),
        filetypes=(
            (local(self, "Catalogs"), "*.json *.xml *.csv *.amc"),
            (local(self, "All files"), "*"),
        ),
    )
    if not selected:
        return
    if not messagebox.askyesno(
        local(self, "Restore catalog"),
        local(self, "Replace the current catalog with this validated backup?"),
        parent=self,
    ):
        return
    try:
        self.service.restore(selected)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Could not restore catalog"), str(error), parent=self)
        return
    self._discard_untracked_selection()
    self.refresh()
    self._report_catalog_action("Restored from {path}.", path=selected)
    messagebox.showinfo(
        local(self, "Restore complete"),
        local(self, "Restored from {path}.").format(path=selected),
        parent=self,
    )


def export_nfo(self: CatalogWindow) -> None:
    from .rescan import write_nfo

    target = filedialog.asksaveasfilename(
        parent=self, defaultextension=".nfo", filetypes=[("Kodi NFO", "*.nfo")]
    )
    if not target:
        return
    try:
        if Path(target).resolve() == self.path.resolve():
            raise ValueError("Choose a separate file.")
        write_nfo(self._single_movie(), Path(target))
    except _SERVICE_ERRORS as exc:
        messagebox.showerror(local(self, "Export NFO"), str(exc), parent=self)


def recover_snapshot(self: CatalogWindow) -> None:
    folder = self.path.parent / ".amc-backups" / self.path.name
    source = filedialog.askopenfilename(
        title=local(self, "Recover from Snapshot"), initialdir=str(folder), parent=self
    )
    if not source:
        return
    try:
        if not Path(source).is_file():
            raise ValueError("Snapshot no longer exists.")
        snapshot = CatalogService(source)
        target = filedialog.asksaveasfilename(
            title=local(self, "Save recovered catalog as a new file"),
            initialdir=str(self.path.parent),
            defaultextension=self.path.suffix,
            parent=self,
        )
        if not target:
            return
        if Path(target).exists() or Path(target).is_symlink():
            raise ValueError("Choose a new file for the recovered catalog.")
        snapshot.save_as(target)
        self._open_catalog_path(target)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Recovery"), str(error), parent=self)


def update_from_imdb(self: CatalogWindow) -> None:
    """Preview, then optionally apply, an OMDb-sourced IMDb metadata
    update for the selected movie.

    Reuses `amc.omdb.preview_omdb_update`'s isolated candidate-preview
    contract exactly as `amc cli imdb-lookup` does: nothing is written
    to the catalog until the user reviews the field changes and clicks
    Apply. The API key defaults to the `OMDB_API_KEY` environment
    variable (matching the CLI's `--api-key` default) and is never
    persisted by this dialog or written to GUI preferences.
    """
    movie = self.selected()
    if movie is None:
        return
    dialog = tk.Toplevel(self)
    dialog.title("Update from IMDb")
    dialog.transient(self.winfo_toplevel())
    api_key = tk.StringVar(value=os.environ.get("OMDB_API_KEY", ""))
    imdb_id = tk.StringVar(value=imdb_id_from_url(movie.url))
    ttk.Label(dialog, text="OMDb API key").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
    ttk.Entry(dialog, textvariable=api_key, width=42, show="*").grid(
        row=0, column=1, padx=8, pady=(8, 4)
    )
    ttk.Label(dialog, text="IMDb ID (optional)").grid(row=1, column=0, sticky="w", padx=8, pady=4)
    id_entry = ttk.Entry(dialog, textvariable=imdb_id, width=42)
    id_entry.grid(row=1, column=1, padx=8, pady=4)
    ttk.Label(
        dialog,
        text=f'Falls back to a title/year search for "{movie.display_title()}" '
        "when no IMDb ID is given.",
        wraplength=420,
        justify="left",
        foreground="gray",
    ).grid(row=2, column=0, columnspan=2, sticky="w", padx=8)
    results = tk.Text(dialog, height=8, width=56, state="disabled", wrap="word")
    results.grid(row=3, column=0, columnspan=2, padx=8, pady=8)

    current_preview: ScriptMergePreview | None = None

    def show_lines(lines: list[str]) -> None:
        results.configure(state="normal")
        results.delete("1.0", "end")
        results.insert("1.0", "\n".join(lines) if lines else "No changes.")
        results.configure(state="disabled")

    def fetch() -> None:
        nonlocal current_preview
        current_preview = None
        apply_button.configure(state="disabled")
        candidate_id = imdb_id.get().strip()
        try:
            record = fetch_omdb_record(
                api_key=api_key.get().strip(),
                imdb_id=candidate_id,
                title="" if candidate_id else movie.display_title(),
                year=None if candidate_id else movie.year,
                timeout=DEFAULT_OMDB_TIMEOUT,
            )
            preview = preview_omdb_update(movie, record)
        except (OSError, ValueError) as error:
            messagebox.showerror(
                local(dialog, "Could not fetch IMDb metadata"), str(error), parent=dialog
            )
            show_lines([])
            return
        current_preview = preview
        show_lines(
            [f"{change.field}: {change.before!r} -> {change.after!r}" for change in preview.changes]
        )
        apply_button.configure(state="normal" if preview.changes else "disabled")

    def accept() -> None:
        preview = current_preview
        if preview is None:
            return
        try:
            self.service.replace(movie.number, preview.movie)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not apply IMDb update"), str(error), parent=dialog
            )
            return
        dialog.destroy()
        self.refresh()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=(0, 8))
    ttk.Button(buttons, text="Fetch Preview", command=fetch).pack(side="left", padx=(0, 4))
    apply_button = ttk.Button(buttons, text="Apply", command=accept, state="disabled")
    apply_button.pack(side="left")
    make_modal(dialog, focus=id_entry)
