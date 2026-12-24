"""Extras list and editor."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, make_modal
from .model import Movie
from .supplementary import (
    EXTRA_DETAILS,
    SupplementaryRow,
    new_supplementary_row,
    supplementary_rows,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _update_extra_actions(self: CatalogWindow, _event: tk.Event | None = None) -> None:
    movie = self.selected()
    writable = movie is not None and self.service.is_writable
    rows = supplementary_rows(movie) if movie is not None else []
    index = self.extra_picker.current()
    selected = writable and 0 <= index < len(rows)
    for button, enabled in (
        (self.add_extra_button, writable),
        (self.edit_extra_button, selected),
        (self.remove_extra_button, selected),
        (
            self.move_extra_up,
            selected and index > 0 and rows[index].can_swap_with(rows[index - 1]),
        ),
        (
            self.move_extra_down,
            selected and index + 1 < len(rows) and rows[index].can_swap_with(rows[index + 1]),
        ),
    ):
        button.configure(state="normal" if enabled else "disabled")


def _save_extra(self: CatalogWindow, replacement: Movie, index: int, *, parent: tk.Misc) -> bool:
    try:
        self.service.replace(replacement.number, replacement)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(parent, "Could not save supplementary record"), str(error), parent=parent
        )
        return False
    self.refresh(reveal=replacement.number)
    self.show_selected()
    if 0 <= index < len(supplementary_rows(replacement)):
        self.extra_picker.current(index)
        self._update_extra_actions()
    return True


def add_extra(self: CatalogWindow) -> None:
    movie = self.selected()
    if movie is None or not self.service.is_writable:
        return
    xml = (
        "amc_xml" in self.service.catalog.metadata and "native" not in self.service.catalog.metadata
    )
    row = new_supplementary_row(movie, xml=xml)
    self._extra_dialog(movie, row, len(supplementary_rows(movie)), adding=True)


def remove_extra(self: CatalogWindow) -> None:
    movie = self.selected()
    if movie is None or not self.service.is_writable:
        return
    rows = supplementary_rows(movie)
    index = self.extra_picker.current()
    if 0 <= index < len(rows) and messagebox.askyesno(
        local(self, "Remove supplementary record"),
        f"Remove {rows[index].title or 'this supplementary record'}?",
        parent=self,
    ):
        self._save_extra(rows[index].remove_or_swap(movie), index, parent=self)


def move_extra(self: CatalogWindow, delta: int) -> None:
    movie = self.selected()
    if movie is None or not self.service.is_writable:
        return
    rows = supplementary_rows(movie)
    index = self.extra_picker.current()
    target = index + delta
    if (
        0 <= index < len(rows)
        and 0 <= target < len(rows)
        and rows[index].can_swap_with(rows[target])
    ):
        self._save_extra(rows[index].remove_or_swap(movie, rows[target]), target, parent=self)


def edit_extra(self: CatalogWindow) -> None:
    movie = self.selected()
    if movie is None or not self.service.is_writable:
        return
    rows = supplementary_rows(movie)
    index = self.extra_picker.current()
    if not 0 <= index < len(rows):
        return
    self._extra_dialog(movie, rows[index], index)


def _extra_dialog(
    self: CatalogWindow, movie: Movie, row: SupplementaryRow, index: int, *, adding: bool = False
) -> None:
    dialog = tk.Toplevel(self)
    dialog.title("Add supplementary record" if adding else "Edit supplementary record")
    dialog.columnconfigure(1, weight=1)
    dialog.rowconfigure(1, weight=1)
    ttk.Label(dialog, text="Title").grid(row=0, column=0, sticky="nw", padx=8, pady=8)
    entry = ttk.Entry(dialog, width=48)
    entry.insert(0, row.title)
    entry.grid(row=0, column=1, sticky="ew", padx=8, pady=8)
    ttk.Label(dialog, text=local(self, "Description")).grid(row=1, column=0, sticky="nw", padx=8)
    description = tk.Text(dialog, width=48, height=6, wrap="word")
    description.insert("1.0", row.description)
    description.grid(row=1, column=1, sticky="nsew", padx=8)

    ttk.Label(dialog, text="Picture path").grid(row=2, column=0, sticky="nw", padx=8, pady=8)
    picture = tk.StringVar(dialog, value=row.picture)
    picture_entry = ttk.Entry(dialog, textvariable=picture)
    picture_entry.grid(row=2, column=1, sticky="ew", padx=8, pady=8)
    clear_picture = False

    def browse() -> None:
        selected = filedialog.askopenfilename(
            parent=dialog, title=local(dialog, "Choose supplementary picture")
        )
        if selected:
            picture.set(selected)

    def clear() -> None:
        nonlocal clear_picture
        clear_picture = True
        picture.set("")

    picture_buttons = ttk.Frame(dialog)
    picture_buttons.grid(row=2, column=2, sticky="w", padx=(0, 8))
    ttk.Button(picture_buttons, text="Browse…", command=browse).pack(side="left")
    ttk.Button(picture_buttons, text="Clear", command=clear).pack(side="left")

    details: dict[str, ttk.Entry | tk.Text] = {}
    for line, (key, (_, label)) in enumerate(EXTRA_DETAILS.items(), 3):
        ttk.Label(dialog, text=local(self, label)).grid(
            row=line, column=0, sticky="nw", padx=8, pady=4
        )
        field: ttk.Entry | tk.Text
        if key == "comments":
            field = tk.Text(dialog, width=48, height=3, wrap="word")
            field.insert("1.0", row.comments)
        else:
            field = ttk.Entry(dialog)
            field.insert(0, getattr(row, key))
        field.grid(row=line, column=1, sticky="ew", padx=8, pady=4)
        details[key] = field
    checked = tk.BooleanVar(dialog, value=row.checked)
    last = 3 + len(details)
    ttk.Checkbutton(dialog, text=local(self, "Checked"), variable=checked).grid(
        row=last, column=1, sticky="w", padx=8
    )

    def save_edit() -> None:
        path = picture.get()
        replacement = row.update(
            movie,
            entry.get(),
            description.get("1.0", "end-1c"),
            path if clear_picture or path != row.picture else None,
            checked=checked.get(),
            details={
                key: field.get("1.0", "end-1c") if isinstance(field, tk.Text) else field.get()
                for key, field in details.items()
            },
        )
        if self._save_extra(replacement, index, parent=dialog):
            dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=last + 1, column=1, columnspan=2, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="Save", command=save_edit).pack(side="left")
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=entry)
