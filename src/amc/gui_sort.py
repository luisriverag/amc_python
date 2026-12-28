"""Rows that choose the fields to sort by, and the window that sorts the movie list."""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Mapping, Sequence
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import custom_field_definitions
from .gui_common import make_modal
from .preferences import MOVIE_SORT_LIMIT, MOVIE_TABLE_COLUMNS
from .sorting import sort_choices
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_ROWS = 3
_VISIBLE_ROWS = 8


class SortRows:
    """One row for each field, with its direction. More rows are added when needed."""

    def __init__(
        self,
        window: CatalogWindow,
        parent: tk.Misc,
        fields: Mapping[str, str],
        keys: Sequence[tuple[str, bool]],
        limit: int,
    ) -> None:
        self.window = window
        self.names = tuple(fields)
        self.labels = [local(window, label) for label in fields.values()]
        self.limit = min(limit, len(fields))
        self.frame = ttk.Frame(parent)
        self.canvas = tk.Canvas(self.frame, highlightthickness=0, borderwidth=0)
        self.scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.rows = ttk.Frame(self.canvas)
        self.canvas.create_window(0, 0, window=self.rows, anchor="nw")
        self.rows.bind("<Configure>", lambda _event: self._resize())
        self.controls: list[tuple[ttk.Combobox, tk.BooleanVar]] = []
        self.buttons = ttk.Frame(parent)
        self.more = ttk.Button(
            self.buttons, text=local(window, "Add a field"), command=self.add_row
        )
        for button in (
            self.more,
            ttk.Button(self.buttons, text=local(window, "Add all fields"), command=self.add_all),
            ttk.Button(self.buttons, text=local(window, "Remove all"), command=self.clear),
        ):
            button.pack(side="left", padx=(0, 4))
        self.fill([(name, reverse) for name, reverse in keys if name in self.names])

    @property
    def first(self) -> ttk.Combobox:
        return self.controls[0][0]

    def fill(self, keys: Sequence[tuple[str, bool]]) -> None:
        for child in self.rows.winfo_children():
            child.destroy()
        self.controls = []
        for place in range(min(self.limit, max(_ROWS, len(keys)))):
            self._row(*(keys[place] if place < len(keys) else ("", False)))
        self._update()

    def _row(self, name: str, reverse: bool) -> None:
        place = len(self.controls)
        caption = local(self.window, "Then by" if place else "Sort by")
        ttk.Label(self.rows, text=caption).grid(row=place, column=0, sticky="w", pady=3)
        none = [local(self.window, "None")] if place else []
        width = min(30, max(map(len, self.labels)))
        box = ttk.Combobox(
            self.rows, values=[*none, *self.labels], state="readonly", width=max(16, width)
        )
        box.current(self.names.index(name) + len(none) if name else 0)
        box.grid(row=place, column=1, padx=8, pady=3)
        descending = tk.BooleanVar(self.rows, value=reverse)
        check = ttk.Checkbutton(
            self.rows, text=local(self.window, "Descending"), variable=descending
        )
        check.grid(row=place, column=2, sticky="w", padx=(0, 8))
        widgets: list[tk.Widget] = [box, check]
        if place:
            move = functools.partial(self.move_up, place)
            up = ttk.Button(self.rows, text=local(self.window, "Move up"), command=move)
            up.grid(row=place, column=3, sticky="w")
            widgets.append(up)
        for widget in widgets:
            widget.bind("<FocusIn>", lambda event: self._reveal(event.widget))
        self.controls.append((box, descending))

    def _resize(self) -> None:
        width, height = self.rows.winfo_reqwidth(), self.rows.winfo_reqheight()
        lines = max(1, len(self.controls))
        shown = height if lines <= _VISIBLE_ROWS else height * _VISIBLE_ROWS // lines
        self.canvas.configure(width=width, height=shown, scrollregion=(0, 0, width, height))
        if shown < height:
            self.scroll.pack(side="right", fill="y")
        else:
            self.scroll.pack_forget()

    def _reveal(self, widget: tk.Misc) -> None:
        top, height = self.canvas.canvasy(0), self.canvas.winfo_height()
        y, bottom = widget.winfo_y(), widget.winfo_y() + widget.winfo_height()
        total = max(1, self.rows.winfo_reqheight())
        if y < top:
            self.canvas.yview_moveto(max(0, y - 4) / total)
        elif bottom > top + height:
            self.canvas.yview_moveto((bottom + 4 - height) / total)

    def _update(self) -> None:
        self.more.state(["disabled" if len(self.controls) >= self.limit else "!disabled"])

    def add_row(self) -> None:
        if len(self.controls) < self.limit:
            self._row("", False)
            self._update()
            self.rows.update_idletasks()
            self.controls[-1][0].focus_set()

    def add_all(self) -> None:
        """Add every field that is not chosen yet, below the chosen ones."""
        chosen = dict(self.chosen())
        rest = [(name, False) for name in self.names if name not in chosen]
        self.fill([*chosen.items(), *rest][: self.limit])

    def clear(self) -> None:
        self.fill([])
        self.first.focus_set()

    def move_up(self, place: int) -> None:
        # The first row cannot be empty, so work with all rows as they are.
        rows = [(self._name(row), self.controls[row][1].get()) for row in range(len(self.controls))]
        rows[place - 1], rows[place] = rows[place], rows[place - 1]
        self.fill([row for row in rows if row[0]])
        self.controls[max(0, min(place - 1, len(self.controls) - 1))][0].focus_set()

    def _name(self, place: int) -> str:
        index = self.controls[place][0].current() - bool(place)
        return self.names[index] if index >= 0 else ""

    def chosen(self) -> list[tuple[str, bool]]:
        """Return the fields in order, also when one is chosen twice."""
        return [
            (name, reverse.get())
            for place, (_box, reverse) in enumerate(self.controls)
            if (name := self._name(place))
        ]

    def keys(self) -> tuple[tuple[str, bool], ...]:
        keys = tuple(self.chosen())
        if len(dict(keys)) != len(keys):
            raise ValueError("Choose each sort field once.")
        return keys


def sort_fields(window: CatalogWindow) -> dict[str, str]:
    """Return the fields of the movie list with their labels. The columns come first."""
    metadata = window.service.catalog.metadata
    fields = {name: label for name, label, _ in MOVIE_TABLE_COLUMNS}
    for name, label in sort_choices({}).items():
        fields.setdefault(name, label)
    for item in custom_field_definitions(metadata):
        fields["custom_" + item.tag] = f"{item.label} [{item.tag}]"
    return fields


def _sort_movies_dialog(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title(local(self, "Sort Movies"))
    dialog.transient(self.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    configured = [
        (self.sort_field or "title", self.sort_reverse),
        *self._preferences.movie_secondary_sort,
    ]
    rows = SortRows(self, body, sort_fields(self), configured, MOVIE_SORT_LIMIT)
    rows.frame.pack(fill="both", expand=True)
    rows.buttons.pack(anchor="w", pady=(8, 0))

    ttk.Button(
        rows.buttons,
        text=local(self, "Choose fields…"),
        command=lambda: choose_fields(dialog, rows),
        width=-5,
    ).pack(side="left")

    def apply() -> None:
        try:
            (self.sort_field, self.sort_reverse), *secondary = rows.keys()
        except ValueError as error:
            messagebox.showerror(
                local(dialog, "Sort Movies"), local(self, str(error)), parent=dialog
            )
            return
        self._preferences = replace(
            self._preferences,
            movie_sort_field=self.sort_field,
            movie_sort_reverse=self.sort_reverse,
            movie_secondary_sort=tuple(secondary),
        )
        dialog.destroy()
        self._update_movie_sort_headings()
        self.refresh()
        self._save_preferences()

    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=(8, 0))
    ttk.Button(actions, text=local(self, "Apply"), command=apply, default="active").pack(
        side="right"
    )
    ttk.Button(actions, text=local(self, "Cancel"), command=dialog.destroy).pack(
        side="right", padx=4
    )
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=rows.first)


def choose_fields(dialog: tk.Toplevel, rows: SortRows) -> None:
    """Stage both lists locally until the user applies the selection."""
    panel = tk.Toplevel(dialog)
    panel.transient(dialog)
    panel.title(local(dialog, "Sort Movies"))
    chosen = list(dict(rows.chosen()).items())
    available: list[str] = []

    def field_list(column: int, title: str) -> tk.Listbox:
        panel.columnconfigure(column, weight=1)
        ttk.Label(panel, text=local(dialog, title)).grid(
            row=0, column=column, sticky="w", padx=6, pady=4
        )
        frame = ttk.Frame(panel)
        frame.grid(row=1, column=column, sticky="nsew", padx=6)
        box = tk.Listbox(frame, height=12, width=23, exportselection=False)
        bar = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        box.pack(fill="both", expand=True)
        return box

    panel.rowconfigure(1, weight=1)
    left = field_list(0, "Available fields")
    right = field_list(2, "Selected fields")
    controls = ttk.Frame(panel)
    controls.grid(row=1, column=1)

    def focus(box: tk.Listbox, index: int) -> None:
        if box.size():
            target = max(0, min(index, box.size() - 1))
            box.selection_set(target)
            box.activate(target)
            box.see(target)

    def refresh(index: int = 0) -> None:
        previous = left.curselection()
        left.delete(0, "end")
        right.delete(0, "end")
        available[:] = [key for key in rows.names if key not in dict(chosen)]
        for key in available:
            left.insert("end", rows.labels[rows.names.index(key)])
        for key, down in chosen:
            right.insert("end", ("↓ " if down else "↑ ") + rows.labels[rows.names.index(key)])
        focus(left, previous[0] if previous else 0)
        focus(right, index)
        save.state(["!disabled" if chosen else "disabled"])

    def change(action: str) -> None:
        if action == "Add":
            if left.curselection() and len(chosen) < rows.limit:
                chosen.append((available[left.curselection()[0]], False))
                refresh(len(chosen) - 1)
        elif right.curselection():
            index = right.curselection()[0]
            if action == "Remove":
                chosen.pop(index)
            elif action == "Descending":
                key, down = chosen[index]
                chosen[index] = (key, not down)
            else:
                target = min(len(chosen) - 1, max(0, index + (1 if action == "Move down" else -1)))
                chosen[index], chosen[target] = chosen[target], chosen[index]
                index = target
            refresh(index)

    def close() -> None:
        panel.destroy()
        dialog.grab_set()

    def apply() -> None:
        rows.fill(chosen)
        close()

    for label in ("Add", "Remove", "Move up", "Move down", "Descending"):
        ttk.Button(
            controls, text=local(dialog, label), command=functools.partial(change, label), width=-5
        ).pack(fill="x", pady=2)
    save = ttk.Button(panel, text=local(dialog, "Apply"), command=apply)
    save.grid(row=2, column=2, pady=6, sticky="e", padx=6)
    ttk.Button(panel, text=local(dialog, "Cancel"), command=close).grid(
        row=2, column=0, pady=6, sticky="w", padx=6
    )
    left.bind("<Double-1>", lambda event: change("Add"))
    right.bind("<Double-1>", lambda event: change("Remove"))
    right.bind("<Delete>", lambda event: change("Remove"))
    left.bind("<Return>", lambda event: change("Add"))
    panel.bind("<Escape>", lambda event: close())
    panel.protocol("WM_DELETE_WINDOW", close)
    refresh()
    make_modal(panel, focus=left)
