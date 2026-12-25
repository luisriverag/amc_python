"""Sort the Extras of one or many movies by several fields."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .extras_view import EXTRA_ORDER_FIELDS, SORT_KEY_LIMIT, checked_keys
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_extra_view import change_extras_view
from .gui_picture_files import movie_scopes, scope_numbers
from .gui_sort import SortRows
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def sort_extras_dialog(self: CatalogWindow) -> None:
    ExtrasSorter(self)


class ExtrasSorter:
    """The window that chooses the fields, their directions and the movies."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Sort Extras"))
        dialog.transient(window.winfo_toplevel())
        dialog.columnconfigure(1, weight=1)
        view = window._preferences.extras_view
        self.rows = SortRows(
            window, dialog, EXTRA_ORDER_FIELDS, view.shown_order or view.sort_keys, SORT_KEY_LIMIT
        )
        self.rows.frame.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=8, pady=(8, 4))
        self.rows.buttons.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        self.scopes = movie_scopes(window)
        movie = window.selected()
        if movie is not None:
            self.scopes = {local(window, "This movie"): "one", **self.scopes}
        ttk.Label(dialog, text=local(window, "Movies")).grid(
            row=2, column=0, sticky="w", padx=8, pady=4
        )
        self.scope = ttk.Combobox(dialog, values=tuple(self.scopes), state="readonly", width=24)
        self.scope.current(0)
        self.scope.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        writable = window.service.is_writable
        self.only_shown = tk.BooleanVar(dialog, value=bool(view.shown_order) or not writable)
        ttk.Checkbutton(
            dialog,
            text=local(window, "Only change the order on the screen"),
            variable=self.only_shown,
            command=self._update,
            state="normal" if writable else "disabled",
        ).grid(row=3, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        self.note = ttk.Label(dialog, wraplength=420)
        self.note.grid(row=4, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        self._update()
        buttons = ttk.Frame(dialog)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        for text, command in (("Cancel", dialog.destroy), ("Sort", self.run)):
            ttk.Button(buttons, text=local(window, text), command=command).pack(
                side="left", padx=(4, 0)
            )
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: self.run())
        make_modal(dialog, focus=self.rows.first)

    def _update(self) -> None:
        shown = self.only_shown.get()
        self.scope.configure(state="disabled" if shown else "readonly")
        self.note.configure(
            text=local(self.window, "The catalog keeps its order. This applies to every movie.")
            if shown
            else local(self.window, "Saves the new order inside each movie. You can undo it.")
        )

    def run(self) -> None:
        window, movie = self.window, self.window.selected()
        try:
            keys = checked_keys(self.rows.keys())
            if self.only_shown.get():
                self.dialog.destroy()
                change_extras_view(window, shown_order=keys)
                return
            scope = self.scopes[self.scope.get()]
            if scope == "one":
                if movie is None:
                    raise ValueError("Select one movie.")
                numbers = [movie.number]
            else:
                numbers = scope_numbers(window, scope)
            result = window.service.sort_extras(numbers, keys)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(window, "Sort Extras"), local_error(self.dialog, error), parent=self.dialog
            )
            return
        window._preferences = replace(
            window._preferences,
            extras_view=replace(window._preferences.extras_view, sort_keys=keys, shown_order=()),
        )
        window._save_preferences()
        self.dialog.destroy()
        if result.movies:
            window.refresh(reveal=movie.number if movie is not None else None)
            window.show_selected()
            window._report_catalog_action(
                "Sorted the Extras of {count} movie(s).", count=str(len(result.movies))
            )
        elif not result.problems:
            window._report_catalog_action("The Extras are already in this order.")
        if result.problems:
            shown = "\n".join(result.problems[:10])
            messagebox.showwarning(
                local(window, "Sort Extras"),
                local_error(window, f"{result.summary()}\n\n{shown}"),
                parent=window,
            )
