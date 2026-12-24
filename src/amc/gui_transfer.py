"""Import, export, backup and recovery of catalogs."""

from __future__ import annotations

import functools
import os
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .application import CatalogService
from .catalog import Catalog
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .gui_import import CsvReading, ask_csv_reading
from .gui_preferences import proxy_ready
from .media import (
    DEFAULT_MEDIA_EXTENSIONS,
    attach_media_pictures,
    discover_media,
    merge_media_parts,
    movie_from_media,
)
from .media_fields import fill_media_fields
from .model import Movie
from .omdb import DEFAULT_TIMEOUT as DEFAULT_OMDB_TIMEOUT
from .omdb import fetch_omdb_record, imdb_id_from_url, preview_omdb_update
from .scripts import ScriptMergePreview
from .storage import csv_headers
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def parse_extensions(text: str) -> set[str] | None:
    """Parse a comma-separated extension list the same way the CLI's
    ``import-media --extensions`` does: blank input means no filter."""
    if text.strip().casefold() == "default":
        return set(DEFAULT_MEDIA_EXTENSIONS)
    extensions = {item.strip() for item in text.split(",") if item.strip()}
    return extensions or None


def import_external(self: CatalogWindow) -> None:
    from .connectors import import_external

    path = pick(
        self,
        "import",
        filedialog.askopenfilename,
        parent=self,
        filetypes=[("Movie data", "*.xml *.gcs *.nfo")],
    )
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
    selected = pick(
        self,
        "import",
        filedialog.askopenfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Import catalog"),
        filetypes=(("Catalogs", "*.json *.xml *.csv *.amc"), ("All files", "*")),
    )
    if not selected:
        return
    try:
        if Path(selected).suffix.casefold() == ".csv":
            chosen = ask_csv_reading(self, Path(selected).name)
            if chosen is None:
                return
            incoming = self.service.prepare_import(
                selected,
                csv_delimiter=chosen.separator,
                csv_encoding=chosen.encoding,
                csv_format=chosen.format,
            )
            chosen.remember(self)
            headers = csv_headers(
                selected,
                encoding=chosen.encoding,
                delimiter=chosen.separator,
                quote=chosen.format.quote,
                metadata=self.service.catalog.metadata,
            )
            reload = functools.partial(_reload_csv, self.service, selected, chosen)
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
    service: CatalogService, path: str, chosen: CsvReading, columns: dict[str, str]
) -> Catalog:
    return service.prepare_import(
        path,
        csv_delimiter=chosen.separator,
        csv_encoding=chosen.encoding,
        csv_format=chosen.format,
        csv_columns=columns,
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
        selected_folder = pick(
            self,
            "media",
            filedialog.askdirectory,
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
        selected = pick(
            self,
            "media",
            filedialog.askopenfilenames,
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
        self.service.add_many(
            fill_media_fields(movies, self.service.catalog.metadata, title_filter_pattern)
        )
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
    selected = pick(
        self,
        "export",
        filedialog.asksaveasfilename,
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
    destination = pick(
        self,
        "export",
        filedialog.asksaveasfilename,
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
        messagebox.showerror(local(self, "Could not back up catalog"), str(error), parent=self)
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
