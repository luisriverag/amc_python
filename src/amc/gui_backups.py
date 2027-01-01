"""The Backups window, and help after a failed save or a damaged catalog."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .application import CatalogService
from .archive_report import archive_report
from .backups import (
    KINDS,
    BackupCopy,
    check_copy,
    list_copies,
    lost_places,
    new_copy,
    newest_good,
    size_text,
)
from .gui_common import _SERVICE_ERRORS, make_modal, open_with_default
from .gui_folders import pick
from .restore_preview import RestorePreview, preview_restore
from .sftp_backup import SftpBackup
from .storage import _atomic_text
from .texts import local_error
from .translations import local
from .write_guard import CatalogChanged, SaveProblem

if TYPE_CHECKING:
    from .gui import CatalogWindow

_COLUMNS = (
    ("made", "Date", 140),
    ("kind", "Kind", 210),
    ("movies", "Movies", 70),
    ("size", "Size", 80),
    ("state", "Result of check", 130),
)
_STATES = {"unchecked": "Checking…", "good": "Good", "damaged": "Cannot be read"}


def open_backups(self: CatalogWindow, catalog: Path | None = None) -> None:
    """List the backups of this catalog, or of one that cannot be opened."""
    BackupsWindow(self, catalog or self.service.path)


def offer_backups(window: CatalogWindow, path: Path, title: str, error: Exception) -> None:
    """Say why a catalog cannot be opened, and offer its backups when there are any."""
    if not isinstance(path, Path) or not list_copies(path):
        messagebox.showerror(title, local_error(window, error), parent=window)
    elif messagebox.askyesno(
        title,
        f"{local_error(window, error)}\n\n"
        + local(window, "There are backups of this catalog. Show them?"),
        parent=window,
    ):
        BackupsWindow(window, path)


def saved_elsewhere(window: CatalogWindow, parent: tk.Misc, title: str, error: Exception) -> bool:
    """Show why a save failed, with the choice of another file for the catalog.

    Returns True when the catalog has a new place, so that the caller can save again.
    """
    kept = (
        local(window, "Your edits are still in the editor.") + "\n\n" + local_error(window, error)
    )
    if not isinstance(error, (SaveProblem, CatalogChanged)):
        messagebox.showerror(title, kept, parent=parent)
        return False
    if not messagebox.askyesno(
        title,
        kept
        + "\n\n"
        + local(window, "Save the catalog under another name now, together with these edits?"),
        parent=parent,
        icon=messagebox.WARNING,
    ):
        return False
    before = window.service.path
    window.save_as()
    return window.service.path != before


def ask_restore(window: CatalogWindow, parent: tk.Misc, preview: RestorePreview) -> bool:
    question = local(window, "Replace the current catalog with this validated backup?")
    changes = preview.text(lambda text: local(window, text))
    return messagebox.askyesno(
        local(window, "Restore catalog"), f"{question}\n\n{changes}", parent=parent
    )


class BackupsWindow:
    def __init__(self, window: CatalogWindow, catalog: Path) -> None:
        self.window = window
        self.catalog = catalog
        self.folders: list[Path] = []
        self.copies: dict[str, BackupCopy] = {}
        self.stop = Event()
        self.results: Queue[tuple[str, BackupCopy] | None] = Queue()
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Backups"))
        dialog.transient(window.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=str(catalog), wraplength=640).pack(anchor="w")
        self.summary = ttk.Label(body, wraplength=640, font=("TkDefaultFont", 10, "bold"))
        self.summary.pack(anchor="w", pady=(4, 8))
        self._build_table(body)
        self.details = ttk.Label(body, wraplength=640, justify="left")
        self.details.pack(anchor="w", fill="x", pady=(8, 0))
        self._build_buttons(body)
        self.buttons: dict[str, ttk.Button]
        dialog.bind("<Destroy>", self._closed, add="+")
        self.refresh()
        make_modal(dialog, focus=self.table)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _build_table(self, body: ttk.Frame) -> None:
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(
            frame,
            columns=[name for name, _label, _width in _COLUMNS],
            show="headings",
            height=9,
            selectmode="browse",
        )
        for name, label, width in _COLUMNS:
            self.table.heading(name, text=self.say(label), anchor="w")
            self.table.column(name, width=width, anchor="w", stretch=name == "kind")
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self._selected)
        self.table.label_text = self.say("Backups")  # type: ignore[attr-defined]

    def _build_buttons(self, body: ttk.Frame) -> None:
        self.upload = tk.BooleanVar(body, False)
        if os.environ.get("AMC_BACKUP_SFTP"):
            ttk.Checkbutton(body, text=self.say("Also upload via SFTP"), variable=self.upload).pack(
                anchor="w"
            )
        self.buttons = {}
        rows: tuple[tuple[tuple[str, Callable[[], object]], ...], ...] = (
            (
                ("Back Up Now", self.back_up),
                ("Look in Folder...", self.add_folder),
                ("Show Folder", self.show_folder),
                ("Archive Report...", self.report),
            ),
            (
                ("Preview and Restore...", self.restore),
                ("Restore as New File...", self.restore_as),
                ("Close", self.dialog.destroy),
            ),
        )
        for row in rows:
            line = ttk.Frame(body)
            line.pack(anchor="e", pady=(8, 0))
            for text, command in row:
                button = ttk.Button(line, text=self.say(text), command=command)
                button.pack(side="left", padx=(8, 0))
                self.buttons[text] = button

    # Reading the copies takes a while for large catalogs, so a thread does it.

    def refresh(self) -> None:
        self.stop.set()
        self.stop, self.results = Event(), Queue()
        chosen = self.table.selection()
        self.table.delete(*self.table.get_children())
        self.copies = {
            str(number): copy
            for number, copy in enumerate(list_copies(self.catalog, self.folders), 1)
        }
        for key, copy in self.copies.items():
            self.table.insert("", "end", iid=key, values=self._row(copy))
        self.summary.configure(
            text=self.say("Checking the backups…" if self.copies else "There are no backups yet.")
        )
        if self.copies:
            self.table.selection_set(chosen if chosen and chosen[0] in self.copies else "1")
            self.table.focus(self.table.selection()[0])
        self._selected()
        Thread(
            target=_check, args=(self.catalog, self.copies, self.stop, self.results), daemon=True
        ).start()
        self._poll(self.results)

    def _row(self, copy: BackupCopy) -> tuple[object, ...]:
        return (
            f"{copy.made:%Y-%m-%d %H:%M}",
            self.say(KINDS[copy.kind]),
            "" if copy.movies is None else copy.movies,
            size_text(copy.size),
            self.say(_STATES[copy.state]),
        )

    def _poll(self, results: Queue[tuple[str, BackupCopy] | None]) -> None:
        if not self.dialog.winfo_exists() or results is not self.results:
            return
        while True:
            try:
                found = results.get_nowait()
            except Empty:
                # A timer on this window could outlive it.
                self.window.winfo_toplevel().after(60, self._poll, results)
                return
            if found is None:
                break
            key, copy = found
            self.copies[key] = copy
            self.table.item(key, values=self._row(copy))
            if key in self.table.selection():
                self._selected()
        self._show_summary()

    def _show_summary(self) -> None:
        good = newest_good(self.catalog, self.copies.values())
        if good is not None:
            text = self.say("Last good backup: {date}, {count} movies.").format(
                date=f"{good.made:%Y-%m-%d %H:%M}", count=good.movies
            )
        elif self.copies:
            text = self.say("None of these backups can be read.")
        else:
            text = self.say("There are no backups yet.")
        lost = [str(path) for path in lost_places(self.catalog)]
        if lost:
            text += "\n" + self.say("Not reachable now: {folders}").format(
                folders=", ".join(lost[:3])
            )
        self.summary.configure(text=text)

    def _closed(self, event: tk.Event) -> None:
        if event.widget is self.dialog:
            self.stop.set()

    def chosen(self) -> BackupCopy | None:
        selection = self.table.selection()
        return self.copies.get(selection[0]) if selection else None

    def _selected(self, _event: tk.Event | None = None) -> None:
        copy = self.chosen()
        text = "" if copy is None else str(copy.path)
        if copy is not None and copy.problem:
            text += "\n" + copy.problem
        self.details.configure(text=text)
        usable = copy is not None and copy.state != "damaged"
        for name in ("Preview and Restore...", "Restore as New File..."):
            self.buttons[name].state(["!disabled" if usable else "disabled"])
        self.buttons["Show Folder"].state(["disabled" if copy is None else "!disabled"])

    def _error(self, error: Exception) -> None:
        messagebox.showerror(
            self.say("Backups"), local_error(self.dialog, error), parent=self.dialog
        )

    def back_up(self) -> None:
        try:
            remote = SftpBackup.configured() if self.upload.get() else None
            target = CatalogService(self.catalog).back_up_now()
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        self.refresh()
        if remote:
            button = self.buttons["Back Up Now"]
            button.state(["disabled"])
            result: Queue[ValueError | None] = Queue()

            def upload() -> None:
                try:
                    remote.send(target)
                except ValueError as exc:
                    result.put(exc)
                else:
                    result.put(None)

            def poll() -> None:
                try:
                    problem = result.get_nowait()
                except Empty:
                    self.dialog.after(150, poll)
                    return
                button.state(["!disabled"])
                if problem:
                    self._error(problem)
                else:
                    self.details.configure(text=self.say("SFTP upload complete."))

            Thread(target=upload, daemon=True).start()
            poll()

    def add_folder(self) -> None:
        folder = filedialog.askdirectory(
            title=self.say("Look for backups in a folder"), mustexist=True, parent=self.dialog
        )
        if folder:
            self.folders.append(Path(folder))
            self.refresh()

    def show_folder(self) -> None:
        copy = self.chosen()
        if copy is not None:
            try:
                open_with_default(copy.path.parent)
            except OSError as error:
                self._error(error)

    def report(self) -> None:
        try:
            text = archive_report(self.catalog).text(self.say)
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        ReportWindow(self.window, self.dialog, text)

    def restore(self) -> None:
        """Show the changes, and then restore in place."""
        copy = self.chosen()
        if copy is None:
            return
        if copy.kind == "archive":
            self._restore_archive(copy)
            return
        service = self.window.service
        own = service.path == self.catalog
        try:
            preview = (
                service.preview_restore(copy.path)
                if own
                else preview_restore(self.catalog, copy.path)
            )
            if not ask_restore(self.window, self.dialog, preview):
                return
            if own:
                service.restore(copy.path, seen=preview)
            else:
                CatalogService.restore_to(copy.path, self.catalog)
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        self.dialog.destroy()
        if own:
            self.window._discard_untracked_selection()
            self.window.refresh()
        else:
            self.window._open_catalog_path(str(self.catalog))
        self.window._report_catalog_action("Restored from {path}.", path=str(copy.path))
        messagebox.showinfo(
            self.say("Restore complete"),
            self.say("Restored from {path}.").format(path=copy.path)
            + "\n\n"
            + self.say("Undo goes back. The earlier file is also in the list of backups."),
            parent=self.window,
        )

    def restore_as(self) -> None:
        """Restore as a new file and open it. The current catalog stays as it is."""
        copy = self.chosen()
        if copy is None:
            return
        if copy.kind == "archive":
            self._restore_archive(copy)
            return
        target = filedialog.asksaveasfilename(
            title=self.say("Save recovered catalog as a new file"),
            initialdir=str(self.catalog.parent),
            defaultextension=self.catalog.suffix,
            parent=self.dialog,
        )
        if not target:
            return
        try:
            new_copy(copy.path, Path(target))
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        self.dialog.destroy()
        self.window._open_catalog_path(target)

    def _restore_archive(self, copy: BackupCopy) -> None:
        from .portable import restore_with_prompt

        folder = filedialog.askdirectory(
            title=self.say("Choose parent folder"), mustexist=True, parent=self.dialog
        )
        name = folder and simpledialog.askstring(
            self.say("New folder"), self.say("New collection folder name"), parent=self.dialog
        )
        if not folder or not name:
            return
        try:
            if Path(name).name != name or name in (".", ".."):
                raise ValueError("Enter a folder name")
            path = restore_with_prompt(self.window, copy.path, Path(folder) / name)
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        if path is not None:
            self.dialog.destroy()
            self.window._open_catalog_path(str(path))


def _check(
    catalog: Path,
    copies: dict[str, BackupCopy],
    stop: Event,
    results: Queue[tuple[str, BackupCopy] | None],
) -> None:
    for key, copy in list(copies.items()):
        if stop.is_set():
            return
        results.put((key, check_copy(catalog, copy)))
    results.put(None)


class ReportWindow:
    """Show the files that a portable archive does not hold."""

    def __init__(self, window: CatalogWindow, parent: tk.Toplevel, text: str) -> None:
        self.window = window
        self.text = text
        self.dialog = dialog = tk.Toplevel(parent)
        dialog.title(local(window, "Archive Report"))
        dialog.transient(parent)
        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill="both", expand=True)
        lines = ttk.Frame(frame)
        lines.pack(fill="both", expand=True)
        self.box = box = tk.Text(lines, width=80, height=20, wrap="word")
        scroll = ttk.Scrollbar(lines, command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        box.pack(side="left", fill="both", expand=True)
        box.insert("1.0", text)
        box.configure(state="disabled")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(8, 0))
        ttk.Button(buttons, text=local(window, "Save as Text..."), command=self.save).pack(
            side="left", padx=(0, 8)
        )
        close = ttk.Button(buttons, text=local(window, "Close"), command=dialog.destroy)
        close.pack(side="left")
        make_modal(dialog, focus=close)

    def save(self) -> None:
        target = pick(
            self.window,
            "export",
            filedialog.asksaveasfilename,
            title=local(self.window, "Save as Text..."),
            defaultextension=".txt",
            parent=self.dialog,
        )
        if not target:
            return
        try:
            with _atomic_text(Path(target)) as stream:
                stream.write(self.text + "\n")
        except OSError as error:
            messagebox.showerror(
                local(self.window, "Archive Report"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
