"""Loans and loan history."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, loan_event_row, make_modal
from .gui_folders import pick
from .gui_loan_manager import group_options, remember_options
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def loan_out(self: CatalogWindow) -> None:
    movies = self.selected_movies()
    if not movies:
        return
    dialog = tk.Toplevel(self)
    dialog.title("Check out movie")
    dialog.transient(self.winfo_toplevel())
    existing = {movie.borrower for movie in movies if movie.borrower}
    borrower = tk.StringVar(value=existing.pop() if len(existing) == 1 else "")
    ttk.Label(dialog, text="Borrower").grid(row=0, column=0, padx=8, pady=8)
    entry = ttk.Combobox(
        dialog,
        textvariable=borrower,
        values=tuple(self.service.borrowers()),
        width=34,
    )
    entry.grid(row=0, column=1, padx=8, pady=8)

    summary = ttk.Label(dialog, wraplength=460)
    summary.grid(row=2, columnspan=2, sticky="w", padx=8, pady=6)

    def preview_group() -> None:
        total = len(self.service.loan_group((movie.number for movie in movies), **options()))
        summary.configure(
            text=local(self, "Selected {selected} · Loan includes {total}").format(
                selected=len(movies), total=total
            )
        )

    boxes, options = group_options(self, dialog, preview_group)
    boxes.grid(row=1, column=0, columnspan=2, sticky="w", padx=8)
    preview_group()

    def accept() -> None:
        try:
            loaned = self.service.check_out_many(
                (movie.number for movie in movies),
                borrower.get(),
                **options(),
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not check out movie"),
                local_error(dialog, error),
                parent=dialog,
            )
            return
        remember_options(self, options())
        dialog.destroy()
        self.refresh()
        if len(loaned) > 1:
            self._action_result = (
                local(self, "Selected {selected} · Loan includes {total}").format(
                    selected=len(movies), total=len(loaned)
                )
                + " · "
                + local(self, "Undo reverses the entire batch.")
                + " "
            )
            self._update_counts()

    ttk.Button(dialog, text="Cancel", command=dialog.destroy).grid(row=3, column=0, padx=8)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    ttk.Button(dialog, text="Check Out", command=accept).grid(
        row=3, column=1, sticky="e", padx=8, pady=(0, 8)
    )
    dialog.bind("<Return>", lambda _event: accept())
    make_modal(dialog, focus=entry)


def loan_in(self: CatalogWindow) -> None:
    movies = self.selected_movies()
    if not movies:
        return
    preferences = self._preferences
    try:
        returned = self.service.check_in_many(
            (movie.number for movie in movies),
            include_media_label=preferences.loan_same_label,
            include_native_number=preferences.loan_same_number,
        )
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(self, "Could not check in movie"), local_error(self, error), parent=self
        )
        return
    self.refresh()
    if len(returned) > len(movies):
        self._action_result = (
            local(self, "Selected {selected} · Returned {total}").format(
                selected=len(movies), total=len(returned)
            )
            + " · "
            + local(self, "Undo reverses the entire batch.")
            + " "
        )
        self._update_counts()


def show_loan_history(self: CatalogWindow) -> None:
    """Show retained check-out and check-in events in a scrollable table."""
    try:
        events = self.service.loan_history()
    except (TypeError, ValueError) as error:
        messagebox.showerror(
            local(self, "Could not read loan history"), local_error(self, error), parent=self
        )
        return
    dialog = tk.Toplevel(self)
    dialog.title("Loan history")
    dialog.transient(self.winfo_toplevel())
    dialog.geometry("900x420")
    frame = ttk.Frame(dialog, padding=10)
    footer = ttk.Frame(dialog, padding=(10, 0, 10, 10))
    footer.pack(side="bottom", fill="x")
    frame.pack(fill="both", expand=True)
    ttk.Button(footer, text="Export History", command=self.export_loan_history).pack(side="left")
    ttk.Button(footer, text="Close", command=dialog.destroy).pack(side="right")
    table = ttk.Treeview(
        frame,
        columns=("timestamp", "action", "number", "title", "borrower"),
        show="headings",
    )
    for name, label, width in (
        ("timestamp", "Date and time", 190),
        ("action", "Action", 100),
        ("number", "#", 55),
        ("title", "Movie", 300),
        ("borrower", "Borrower", 180),
    ):
        table.heading(name, text=local(self, label))
        table.column(name, width=width, anchor="e" if name == "number" else "w")
    for event in reversed(events):
        when, action, *details = loan_event_row(event)
        table.insert("", "end", values=(when, local(self, str(action)), *details))
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scrollbar.set)
    table.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    if not events:
        self.status.configure(text=local(self, "No loan history has been recorded."))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    table.focus_set()


def export_loan_history(self: CatalogWindow) -> None:
    """Export retained loan events using the upstream-compatible TSV shape."""
    selected = pick(
        self,
        "export",
        filedialog.asksaveasfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Export loan history"),
        defaultextension=".csv",
        initialfile=f"{self.service.path.stem} loan history.csv",
        filetypes=(("Tab-separated history", "*.csv"), ("All files", "*")),
    )
    if not selected:
        return
    try:
        self.service.export_loan_history(selected)
    except (OSError, TypeError, ValueError) as error:
        messagebox.showerror(
            local(self, "Could not export loan history"), local_error(self, error), parent=self
        )
        return
    messagebox.showinfo(
        local(self, "Loan history exported"),
        local(self, "Exported to {selected}.").format(selected=selected),
        parent=self,
    )
