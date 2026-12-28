"""Smaller windows of the Script Manager: locked fields, new scripts and recent scripts."""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, make_modal
from .preferences import RECENT_SCRIPT_LIMIT
from .script_locks import lockable_fields, locked_fields
from .script_new import script_filename
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow
    from .gui_scripts import ScriptManager


def bind_original_help(dialog: tk.Toplevel, *, technical: Callable[[], bool]) -> None:
    """Offer the original AMC help contexts on Windows without replacing local F1."""
    if sys.platform == "win32":
        dialog.bind("<Control-F1>", lambda _: original_help(dialog, technical=technical()))


def original_help(dialog: tk.Toplevel, *, technical: bool) -> str:
    """Open a user-selected, explicitly trusted local AMC help file."""
    title = local(dialog, "Original AMC Help…")
    chosen = filedialog.askopenfilename(
        parent=dialog, title=title, filetypes=(("AMC Help", "*.chm"),)
    )
    if not chosen:
        return "break"
    try:
        # Never search the current directory or PATH for hh.exe.
        viewer = Path(os.environ.get("SystemRoot", "")) / "hh.exe"
        document = Path(chosen).resolve(strict=True)
        if not viewer.is_absolute() or not viewer.is_file():
            raise ValueError("Windows HTML Help is unavailable.")
        if (
            document.suffix.casefold() != ".chm"
            or not document.is_file()
            or document.drive.startswith("\\")
        ):
            raise ValueError("Choose a local AMC .chm help file.")
        warning = local(
            dialog, "Help files can run code. Open this file only if you trust its source."
        )
        if messagebox.askyesno(title, f"{warning}\n\n{document}", parent=dialog, default="no"):
            subprocess.Popen(
                [str(viewer), "-mapid", "1073" if technical else "1080", str(document)],
                cwd=viewer.parent,
            )
    except (*_SERVICE_ERRORS, RuntimeError, subprocess.SubprocessError) as error:
        messagebox.showerror(title, local_error(dialog, error), parent=dialog)
    return "break"


class LockFields:
    """Choose in a list which fields scripts must not change."""

    def __init__(self, manager: ScriptManager) -> None:
        self.manager, self.window = manager, manager.window
        metadata = self.window.service.catalog.metadata
        locked = set(locked_fields(metadata))
        self.locked: dict[str, bool] = {}
        self.dialog = tk.Toplevel(manager.dialog)
        self.dialog.title(local(self.window, "Catalog script locks"))
        self.dialog.transient(manager.dialog)
        self.dialog.columnconfigure(0, weight=1)
        self.dialog.rowconfigure(1, weight=1)
        ttk.Label(
            self.dialog,
            text=local(
                self.window,
                "Scripts cannot change the fields with a check mark. "
                "This choice is saved in the catalog.",
            ),
            wraplength=420,
            justify="left",
            padding=(10, 10, 10, 4),
        ).grid(row=0, column=0, sticky="ew")
        self.table = self._build_table()
        for key, name, custom in lockable_fields(metadata):
            self.locked[key] = key in locked
            text = name if custom else local(self.window, name)
            if custom:
                text = f"{text} ({local(self.window, 'Custom field')})"
            self.table.insert("", "end", iid=key, text=text)
        self.show_marks()
        self._build_actions()
        rows = self.table.get_children()
        self.table.focus(rows[0])
        self.table.selection_set(rows[0])
        make_modal(self.dialog, focus=self.table)

    def _build_table(self) -> ttk.Treeview:
        frame = ttk.Frame(self.dialog, padding=(10, 0))
        frame.grid(row=1, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        table = ttk.Treeview(
            frame, columns=("use",), height=14, selectmode="extended", style="Catalog.Treeview"
        )
        table.heading("#0", text=local(self.window, "Field"), anchor="w")
        table.heading("use", text=local(self.window, "Locked"))
        table.column("#0", width=320)
        table.column("use", width=90, stretch=False, anchor="center")
        table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, command=table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        table.configure(yscrollcommand=scroll.set)
        table.bind("<space>", self.toggle)
        table.bind("<ButtonRelease-1>", self.click)
        return table

    def _build_actions(self) -> None:
        actions = ttk.Frame(self.dialog, padding=10)
        actions.grid(row=2, column=0, sticky="ew")

        def button(text: str, command: Callable[[], object], side: str) -> None:
            ttk.Button(actions, text=local(self.window, text), command=command).pack(
                side=side,  # type: ignore[arg-type]
                padx=2,
            )

        button("Check all", lambda: self.set_all(True), "left")
        button("Check none", lambda: self.set_all(False), "left")
        button("Cancel", self.close, "right")
        button("Save Locks", self.save, "right")
        self.dialog.protocol("WM_DELETE_WINDOW", self.close)
        self.dialog.bind("<Escape>", lambda _event: self.close())

    def show_marks(self) -> None:
        for key, locked in self.locked.items():
            self.table.set(key, "use", "☑" if locked else "☐")

    def set_all(self, locked: bool) -> None:
        self.locked = dict.fromkeys(self.locked, locked)
        self.show_marks()

    def toggle(self, _event: tk.Event | None = None) -> str:
        rows = self.table.selection()
        wanted = not all(self.locked[row] for row in rows)
        self.locked.update(dict.fromkeys(rows, wanted))
        self.show_marks()
        return "break"

    def click(self, event: tk.Event) -> None:
        row = self.table.identify_row(event.y)
        if row and self.table.identify_column(event.x) == "#1":
            self.locked[row] = not self.locked[row]
            self.show_marks()

    def close(self) -> None:
        self.dialog.destroy()
        self.manager.take_grab()

    def save(self) -> None:
        try:
            self.window.service.set_script_locks(key for key, on in self.locked.items() if on)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Catalog script locks"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.close()
        self.manager.clear_preview()
        self.manager.show(local(self.window, "Locks saved. Preview the script again."))


class _NameWindow:
    """Ask for the name of a script file until the name can be used."""

    def __init__(self, window: CatalogWindow, parent: tk.Toplevel, title: str, start: str) -> None:
        self.window, self.parent = window, parent
        self.answer: str | None = None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(local(window, title))
        self.dialog.transient(parent)
        self.dialog.resizable(False, False)
        body = ttk.Frame(self.dialog, padding=12)
        body.grid(sticky="nsew")
        ttk.Label(body, text=local(window, "File name of the script")).grid(sticky="w")
        self.value = tk.StringVar(self.dialog, value=start)
        self.entry = ttk.Entry(body, textvariable=self.value, width=44)
        self.entry.grid(sticky="ew", pady=4)
        self.entry.selection_range(0, "end")
        self.problem = tk.StringVar(self.dialog)
        ttk.Label(body, textvariable=self.problem, wraplength=360, justify="left").grid(sticky="w")
        buttons = ttk.Frame(body)
        buttons.grid(sticky="e", pady=(8, 0))
        ttk.Button(buttons, text=local(window, "OK"), command=self.accept, default="active").pack(
            side="left"
        )
        ttk.Button(buttons, text=local(window, "Cancel"), command=self.dialog.destroy).pack(
            side="left", padx=(6, 0)
        )
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())

    def accept(self) -> None:
        try:
            self.answer = script_filename(self.value.get())
        except ValueError as error:
            self.problem.set(local_error(self.window, error))
            self.entry.focus_set()
            return
        self.dialog.destroy()

    def ask(self) -> str | None:
        make_modal(self.dialog, focus=self.entry)
        self.dialog.wait_window()
        if self.parent.winfo_exists():
            self.parent.grab_set()
        return self.answer


def ask_script_name(
    window: CatalogWindow, parent: tk.Toplevel, title: str, start: str = ""
) -> str | None:
    """Return a safe file name that ends with .ifs, or None for Cancel."""
    return _NameWindow(window, parent, title, start).ask()


def recent_scripts(window: CatalogWindow) -> tuple[str, ...]:
    """Return the recent scripts that still exist, newest first."""
    return tuple(path for path in window._preferences.recent_scripts if os.path.isfile(path))


def remember_script(window: CatalogWindow, path: Path) -> None:
    """Put a script at the top of the list. Files that are gone leave the list."""
    known = dict.fromkeys((os.path.abspath(path), *recent_scripts(window)))
    _store(window, tuple(known)[:RECENT_SCRIPT_LIMIT])


def _store(window: CatalogWindow, scripts: tuple[str, ...]) -> None:
    if scripts != window._preferences.recent_scripts:
        window._preferences = replace(window._preferences, recent_scripts=scripts)
        window._save_preferences()


def fill_recent(manager: ScriptManager, menu: tk.Menu) -> None:
    """Fill the menu when it opens."""
    window = manager.window
    menu.delete(0, "end")
    for path in recent_scripts(window):
        menu.add_command(label=path, command=partial(manager.open_recent, Path(path)))
    if menu.index("end") is None:
        menu.add_command(label=local(window, "No recent scripts"), state="disabled")
        return
    menu.add_separator()
    menu.add_command(
        label=local(window, "Clear Recent Scripts"), command=partial(_store, window, ())
    )
