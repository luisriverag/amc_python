"""The window with the extra values of a movie, and the one that makes a field of one."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import CUSTOM_FIELD_TYPES
from .dialog_keys import ask_before_close
from .extra_values import (
    ExtraValue,
    extra_values,
    suggested_tag,
    suggested_type,
    value_counts,
)
from .gui_common import _SERVICE_ERRORS, make_modal, translate_choices
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


class ExtraValuesDialog:
    """Read and copy the values that have no field."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        movie = window.selected()
        if movie is None:
            messagebox.showinfo(
                local(window, "Extra Values"), local(window, "Select a movie first."), parent=window
            )
            return
        self.number = movie.number
        self.values: list[ExtraValue] = []
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Extra Values"))
        dialog.transient(window.winfo_toplevel())
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=3)
        dialog.rowconfigure(2, weight=1)
        note = (
            "An import can bring values that this program has no field for. They stay in the "
            "catalog file."
        )
        ttk.Label(dialog, text=local(window, note), wraplength=520).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4)
        )
        columns = {"name": ("Name", 150), "value": ("Value", 260), "movies": ("Movies", 80)}
        self.table = ttk.Treeview(
            dialog, columns=tuple(columns), show="headings", height=8, selectmode="browse"
        )
        for key, (label, width) in columns.items():
            self.table.heading(key, text=local(window, label))
            self.table.column(key, width=width, minwidth=40, stretch=key == "value")
        scroll = ttk.Scrollbar(dialog, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.grid(row=1, column=0, sticky="nsew", padx=(8, 0))
        scroll.grid(row=1, column=1, sticky="ns", padx=(0, 8))
        self.text = tk.Text(dialog, height=4, width=40, wrap="word", state="disabled")
        self.text.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=8, pady=4)
        buttons = ttk.Frame(dialog)
        buttons.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        self.copy_button = ttk.Button(buttons, text=local(window, "Copy Value"), command=self.copy)
        self.copy_button.pack(side="left")
        self.field_button = ttk.Button(
            buttons, text=local(window, "Make a Custom Field…"), command=self.make_field
        )
        self.field_button.pack(side="left", padx=4)
        ttk.Button(buttons, text=local(window, "Close"), command=dialog.destroy).pack(side="right")
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.show_value())
        self.table.bind("<Control-c>", lambda _event: self.copy())
        self.fill()
        make_modal(dialog, focus=self.table)

    def fill(self) -> None:
        catalog = self.window.service.catalog
        self.values = extra_values(catalog.get(self.number), catalog.metadata)
        counts = value_counts(catalog, catalog.metadata) if self.values else {}
        self.table.delete(*self.table.get_children())
        for index, item in enumerate(self.values):
            shown = " ".join(item.value.split())[:200]
            self.table.insert(
                "", tk.END, iid=str(index), values=(item.name, shown, counts[item.name])
            )
        if self.values:
            self.table.selection_set("0")
            self.table.focus("0")
        self.show_value()

    def chosen(self) -> ExtraValue | None:
        rows = self.table.selection()
        return self.values[int(rows[0])] if rows else None

    def show_value(self) -> None:
        item = self.chosen()
        text = item.value if item else ""
        if not self.values:
            text = local(self.window, "This movie has no extra values.")
        self.text.configure(state="normal")
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")
        self.copy_button.state(["!disabled" if item else "disabled"])
        movable = item is not None and item.movable and self.window.service.is_writable
        self.field_button.state(["!disabled" if movable else "disabled"])

    def copy(self) -> None:
        if (item := self.chosen()) is not None:
            self.dialog.clipboard_clear()
            self.dialog.clipboard_append(item.value)

    def make_field(self) -> None:
        if (item := self.chosen()) is not None and item.movable:
            FieldFromValue(self, item.name)


class FieldFromValue:
    """Ask for the tag, name and type of the new custom field."""

    def __init__(self, owner: ExtraValuesDialog, name: str) -> None:
        self.owner, self.name = owner, name
        self.window = window = owner.window
        catalog = window.service.catalog
        self.dialog = dialog = tk.Toplevel(owner.dialog)
        dialog.title(local(window, "Make a Custom Field"))
        dialog.transient(owner.dialog)
        dialog.columnconfigure(1, weight=1)
        count = value_counts(catalog, catalog.metadata)[name]
        ttk.Label(
            dialog,
            text=local(window, "Moves “{name}” of {count} movie(s) to a new field.").format(
                name=name, count=count
            ),
            wraplength=420,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 4))
        self.tag = ttk.Entry(dialog, width=32)
        self.tag.insert(0, suggested_tag(name, catalog.metadata))
        self.label = ttk.Entry(dialog, width=32)
        self.label.insert(0, name)
        kinds = [label for label in CUSTOM_FIELD_TYPES if label != "Virtual"]
        self.kind = ttk.Combobox(dialog, state="readonly", values=kinds)
        self.kind.set(suggested_type(name, catalog, catalog.metadata))
        translate_choices(window, self.kind)
        rows = (("Tag", self.tag), ("Display name", self.label), ("Type", self.kind))
        for row, (caption, widget) in enumerate(rows, 1):
            ttk.Label(dialog, text=local(window, caption)).grid(
                row=row, column=0, sticky="w", padx=8, pady=4
            )
            widget.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text=local(window, "Cancel"), command=self.close).pack(side="left")
        ttk.Button(buttons, text=local(window, "Add"), command=self.accept, default="active").pack(
            side="left", padx=(4, 0)
        )
        ask_before_close(window, dialog, None, self.close)
        make_modal(dialog, focus=self.tag)

    def close(self) -> None:
        self.dialog.destroy()
        if self.owner.dialog.winfo_exists():
            self.owner.dialog.grab_set()
            self.owner.table.focus_set()

    def accept(self) -> None:
        window = self.window
        try:
            window.service.extra_value_to_field(
                self.name,
                tag=self.tag.get().strip(),
                label=self.label.get().strip(),
                field_type=CUSTOM_FIELD_TYPES[self.kind.get()],
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(window, "Could not add custom field"),
                local(window, str(error)),
                parent=self.dialog,
            )
            return
        window.refresh()
        window.update_action_states()
        window.show_selected()
        self.close()
        self.owner.fill()
