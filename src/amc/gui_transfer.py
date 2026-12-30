"""Import, export, backup and recovery of catalogs."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .application import CatalogService
from .catalog import Catalog
from .csv_sources import inspect_csv
from .gui_backups import ask_restore
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .gui_import import (
    AMC_ENCODINGS,
    XML_ENCODINGS,
    CsvSource,
    Reread,
    ask_csv_reading,
    picture_report,
)
from .gui_media_import import ask_media_import
from .gui_picture_files import TransferRoute
from .gui_preferences import proxy_ready
from .import_xml import XML_SUFFIXES
from .media import movie_from_media
from .media_import import STANDARD_MEDIA, MediaChoices, finished_movies
from .model import Movie
from .omdb import DEFAULT_TIMEOUT as DEFAULT_OMDB_TIMEOUT
from .omdb import fetch_omdb_record, imdb_id_from_url, preview_omdb_update
from .scripts import ScriptMergePreview
from .storage import csv_headers, reads_as_csv
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


_PROGRAM_FILES = "*.xml *.gcs *.nfo"
_CATALOG_FILES = (
    f"*.json *.csv *.tsv *.txt *.amc *.db *.sqlite *.sqlite3 *.db3 *.mdb *.accdb {_PROGRAM_FILES}"
)


def import_wizard(window: CatalogWindow) -> None:
    """Choose the source before opening its existing read-only import workflow."""
    from .gui_database import DatabaseImport

    dialog = tk.Toplevel(window)
    dialog.title(local(window, "Import wizard"))
    dialog.transient(window.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    body.columnconfigure(1, weight=1)
    body.rowconfigure(0, weight=1)
    formats = {
        "csv": ("CSV files", "*.csv *.tsv *.txt"),
        "amc": ("Ant Movie Catalog", "*.amc *.xml *.json"),
        "database": ("Database", ""),
        "dvd": ("DVD Profiler", "*.xml"),
        "gcstar": ("GCstar", "*.gcs *.xml"),
        "media": ("Media files", ""),
        "nfo": ("Kodi NFO", "*.nfo"),
    }
    sources = ttk.Treeview(body, show="tree headings", selectmode="browse", height=len(formats))
    sources.heading("#0", text=local(dialog, "Format"))
    sources.column("#0", width=175)
    sources.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    for key, (caption, _) in formats.items():
        sources.insert("", "end", iid=key, text=local(dialog, caption))
    panel = ttk.LabelFrame(body, text=local(dialog, "Source"), padding=12)
    panel.grid(row=0, column=1, sticky="nsew")
    panel.columnconfigure(0, weight=1)
    summary = ttk.Label(panel, wraplength=310)
    summary.grid(row=0, columnspan=2, sticky="w", pady=(0, 10))
    paths = {key: tk.StringVar(dialog) for key in formats}
    filename = ttk.Entry(panel, width=32, state="readonly")
    filename.grid(row=1, column=0, sticky="ew", padx=(0, 6))

    route = TransferRoute(body, "", window.path.name)
    route.frame.grid(row=1, columnspan=2, sticky="ew", pady=(6, 0))

    def selection() -> str:
        return next(iter(sources.selection()), "csv")

    def browse() -> None:
        key = selection()
        caption, suffixes = formats[key]
        if suffixes:
            selected = pick(
                window,
                "import",
                filedialog.askopenfilename,
                parent=dialog,
                title=local(dialog, caption),
                filetypes=((local(dialog, caption), suffixes),),
            )
            if selected:
                paths[key].set(selected)
                route.source.configure(text=Path(selected).name)
                filename.xview_moveto(1)

    choose = ttk.Button(panel, text=local(dialog, "Browse..."), command=browse)
    choose.grid(row=1, column=1)

    def changed(event: tk.Event | None = None) -> None:
        key = selection()
        caption, suffixes = formats[key]
        route.source.configure(text=Path(paths[key].get()).name or local(dialog, caption))
        if suffixes:
            summary.configure(text=f"{local(dialog, caption)}\n{suffixes}")
            filename.configure(textvariable=paths[key])
            filename.grid()
            choose.grid()
        else:
            filename.grid_remove()
            choose.grid_remove()
            summary.configure(
                text=local(
                    dialog,
                    "SQLite, Access or PostgreSQL"
                    if key == "database"
                    else "Select media files or scan a folder.",
                )
            )

    def proceed(event: tk.Event | None = None) -> str:
        key = selection()
        if key == "database":
            dialog.destroy()
            DatabaseImport(window)
        elif key == "media":
            dialog.destroy()
            window.import_media()
        else:
            if not paths[key].get():
                browse()
            if selected := paths[key].get():
                dialog.destroy()
                _review_file(window, selected)
        return "break"

    actions = ttk.Frame(body)
    actions.grid(row=2, columnspan=2, sticky="e", pady=(6, 0))
    ttk.Button(actions, text=local(dialog, "Cancel"), command=dialog.destroy).pack(
        side="left", padx=6
    )
    ttk.Button(actions, text=local(dialog, "Next"), command=proceed).pack(side="left")
    sources.selection_set("csv")
    sources.focus("csv")
    changed()
    sources.bind("<<TreeviewSelect>>", changed)
    sources.bind("<Double-1>", proceed)
    sources.bind("<Return>", proceed)
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    make_modal(dialog, focus=sources)


def import_external(self: CatalogWindow) -> None:
    path = pick(
        self,
        "import",
        filedialog.askopenfilename,
        parent=self,
        filetypes=[("Movie data", _PROGRAM_FILES), (local(self, "All files"), "*")],
    )
    if path:
        _review_file(self, path)


def import_catalog(self: CatalogWindow) -> None:
    selected = pick(
        self,
        "import",
        filedialog.askopenfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Import catalog"),
        filetypes=(("Catalogs", _CATALOG_FILES), ("All files", "*")),
    )
    if selected:
        _review_file(self, selected)


def _review_file(self: CatalogWindow, selected: str) -> None:
    """Read a file and show the review. Nothing changes before the user accepts it."""
    from . import access_import, web_sqlite
    from .gui_database import DatabaseImport

    if Path(selected).suffix.casefold() in web_sqlite.SUFFIXES | access_import.SUFFIXES:
        DatabaseImport(self, Path(selected))
        return
    headers: dict[str, str] = {}
    reload: Callable[[dict[str, str]], Catalog] | None = None
    automatic = None
    try:
        if reads_as_csv(selected):
            chosen = ask_csv_reading(self, Path(selected).name, inspect_csv(Path(selected)))
            if chosen is None:
                return
            headers = csv_headers(
                selected,
                encoding=chosen.encoding,
                delimiter=chosen.separator,
                quote=chosen.format.quote,
                metadata=self.service.catalog.metadata,
                headings=chosen.format.headings,
            )
            reload = CsvSource(self, selected, chosen)
            if chosen.format.headings and not chosen.auto_assign:
                automatic = headers
                headers = dict.fromkeys(headers, "")
                incoming = reload(headers)
            else:
                incoming = self.service.prepare_import(
                    selected,
                    csv_delimiter=chosen.separator,
                    csv_encoding=chosen.encoding,
                    csv_format=chosen.format,
                )
            chosen.remember(self)
        else:
            incoming = self.service.prepare_import(selected)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(self, "Could not import catalog"), local_error(self, error), parent=self
        )
        return
    if reload is None:
        self._show_import_preview(incoming, reread=_reread(self.service, selected))
    elif automatic is not None:
        self._show_import_preview(incoming, headers, reload, automatic=automatic)
    else:
        self._show_import_preview(incoming, headers, reload)


def _reread(service: CatalogService, path: str) -> Reread:
    """Read the file again, with another encoding where its format allows one."""
    suffix = Path(path).suffix.casefold()
    if suffix in XML_SUFFIXES:
        return Reread(
            lambda encoding: service.prepare_import(path, xml_encoding=encoding), XML_ENCODINGS
        )
    if suffix == ".amc":
        return Reread(
            lambda encoding: service.prepare_import(path, native_encoding=encoding or "cp1252"),
            AMC_ENCODINGS,
        )
    return Reread(lambda _encoding: service.prepare_import(path), {})


def import_media(self: CatalogWindow) -> None:
    """Add movies from chosen media files, or from a folder."""
    request = ask_media_import(self)
    if request is not None:
        self._import_media_paths(request.paths, request.choices)


def _import_media_paths(
    self: CatalogWindow, paths: list[Path], choices: MediaChoices = STANDARD_MEDIA
) -> None:
    """Inspect resolved media paths with progress/cancel, then add atomically."""
    total = len(paths)
    dialog = tk.Toplevel(self)
    dialog.title("Import media")
    dialog.transient(self.winfo_toplevel())
    status = ttk.Label(
        dialog,
        text=local(self, "Ready to inspect {total} file(s).").format(total=total),
        width=48,
        anchor="w",
    )
    status.grid(row=0, column=0, padx=8, pady=8)
    bar = ttk.Progressbar(dialog, maximum=max(total, 1), mode="determinate")
    bar.grid(row=1, column=0, padx=8, pady=4, sticky="ew")
    position = ttk.Label(dialog, text="0%")
    position.grid(row=2, column=0, padx=8, pady=(0, 8), sticky="w")
    cancelled = {"value": False}

    def cancel() -> None:
        cancelled["value"] = True
        cancel_button.state(["disabled"])

    dialog.protocol("WM_DELETE_WINDOW", cancel)
    dialog.bind("<Escape>", lambda event: cancel())
    cancel_button = ttk.Button(dialog, text="Cancel", command=cancel)
    cancel_button.grid(row=2, column=0, sticky="e", padx=8, pady=(0, 8))
    make_modal(dialog, focus=cancel_button)

    movies: list[Movie] = []
    try:
        for index, path in enumerate(paths, start=1):
            if cancelled["value"]:
                break
            status.configure(
                text=local(self, "Inspecting {index}/{total}: {name}").format(
                    index=index, total=total, name=path.name
                )
            )
            dialog.update()
            if cancelled["value"]:
                break
            movies.append(movie_from_media(path, extraction=choices.extraction))
            bar.configure(value=index)
            position.configure(text=f"{index}/{total}   {round(100 * index / total)}%")
            dialog.update()
        if cancelled["value"]:
            dialog.destroy()
            return
        ready = finished_movies(
            paths,
            movies,
            choices,
            self._preferences.filename_rules,
            self.service.catalog.metadata,
        )
        dialog.update()
        if cancelled["value"]:
            dialog.destroy()
            return
        cancel_button.state(["disabled"])
        status.configure(text=local(self, "Saving changes"))
        dialog.update_idletasks()
        count, left_out, result = self.service.import_media(ready, choices)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(dialog, "Could not import media"), local_error(dialog, error), parent=dialog
        )
        dialog.destroy()
        return
    dialog.destroy()
    if count:
        self.refresh()
    summary = (
        "Imported {count} movie(s) from {total} media file(s)."
        if choices.merge_parts
        else "Imported {count} media file(s)."
    )
    summary = local(self, summary).format(count=count, total=len(movies))
    if left_out:
        summary += " " + local(self, "Left out as duplicates: {count}.").format(count=left_out)
    summary += picture_report(self, result)
    messagebox.showinfo(local(self, "Import complete"), summary, parent=self)


def _export_name(window: CatalogWindow, *, html: bool = False) -> dict[str, str]:
    options = window._preferences.options
    name = options.last_export_name
    if (
        not options.remember_export_name
        or not name
        or any(c in name for c in "/\\:")
        or name in (".", "..")
    ):
        return {}
    if html and Path(name).suffix.lower() not in {".htm", ".html"}:
        return {}
    return {"initialfile": name}


def export_catalog(self: CatalogWindow) -> None:
    selected = pick(
        self,
        "export",
        filedialog.asksaveasfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Export catalog"),
        **_export_name(self),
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
            "\n\n"
            + local(self, "The existing file will be preserved as {name}.").format(
                name=Path(selected).with_suffix(".bak")
            )
            if destination_exists
            else ""
        )
        if not messagebox.askyesno(
            local(self, "Export AMC 4.2 catalog?"),
            local(
                self,
                "Windows-1252 export was verified with AMC 4.2.3.2 beta. Keep your AMC Python JSON catalog and test the exported file in your AMC version before relying on it.{backup_note}\n\nContinue?",
            ).format(backup_note=backup_note),
            parent=self,
        ):
            return
    self._export_with_scope(selected, format_name, destination_exists=destination_exists)


def export_html_template_dialog(self: CatalogWindow) -> None:
    """Open the two-template HTML exporter through a discoverable direct action."""
    destination = pick(
        self,
        "export",
        filedialog.asksaveasfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Export HTML template — choose full catalog page"),
        **_export_name(self, html=True),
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


def backup_catalog(self: CatalogWindow) -> None:
    selected = pick(
        self,
        "catalogs",
        filedialog.asksaveasfilename,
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
        messagebox.showerror(
            local(self, "Could not back up catalog"), local_error(self, error), parent=self
        )
        return
    self._report_catalog_action("Backed up to {path}.", path=selected)
    messagebox.showinfo(
        local(self, "Backup complete"),
        local(self, "Backed up to {path}.").format(path=selected),
        parent=self,
    )


def restore_catalog(self: CatalogWindow) -> None:
    selected = pick(
        self,
        "catalogs",
        filedialog.askopenfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Restore catalog"),
        filetypes=(
            (local(self, "Catalogs"), "*.json *.xml *.csv *.amc"),
            (local(self, "All files"), "*"),
        ),
    )
    if not selected:
        return
    try:
        preview = self.service.preview_restore(selected)
        if not ask_restore(self, self, preview):
            return
        if preview.disk_changed is True:
            self.service.restore(selected, seen=preview)
        else:
            self.service.restore(selected)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(self, "Could not restore catalog"), local_error(self, error), parent=self
        )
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

    target = pick(
        self,
        "export",
        filedialog.asksaveasfilename,
        parent=self,
        defaultextension=".nfo",
        filetypes=[("Kodi NFO", "*.nfo")],
    )
    if not target:
        return
    try:
        if Path(target).resolve() == self.path.resolve():
            raise ValueError("Choose a separate file.")
        write_nfo(self._single_movie(), Path(target))
    except _SERVICE_ERRORS as exc:
        messagebox.showerror(local(self, "Export NFO"), local_error(self, exc), parent=self)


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
        messagebox.showerror(local(self, "Recovery"), local_error(self, error), parent=self)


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
        text=local(
            dialog, 'Falls back to a title/year search for "{title}" when no IMDb ID is given.'
        ).format(title=movie.display_title()),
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
        if not proxy_ready(self, dialog):
            return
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
                local(dialog, "Could not fetch IMDb metadata"),
                local_error(dialog, error),
                parent=dialog,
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
                local(dialog, "Could not apply IMDb update"),
                local_error(dialog, error),
                parent=dialog,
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
