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
