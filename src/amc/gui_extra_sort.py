"""Sort the Extras of one or many movies by several fields."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .extras_view import EXTRA_ORDER_FIELDS, SORT_KEY_LIMIT, checked_keys
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_picture_files import movie_scopes, scope_numbers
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
        self.fields = {local(window, label): key for key, label in EXTRA_ORDER_FIELDS.items()}
        labels = {key: label for label, key in self.fields.items()}
        self.none = local(window, "None")
        saved = window._preferences.extras_view.sort_keys
        self.controls: list[tuple[ttk.Combobox, tk.BooleanVar]] = []
        for line in range(SORT_KEY_LIMIT):
            caption = local(window, "Then by" if line else "Sort by")
            ttk.Label(dialog, text=caption).grid(row=line, column=0, sticky="w", padx=8, pady=4)
            choices = (self.none, *self.fields) if line else tuple(self.fields)
            box = ttk.Combobox(dialog, values=choices, state="readonly", width=24)
            field, reverse = saved[line] if line < len(saved) else ("", False)
            box.set(labels.get(field, self.none))
            box.grid(row=line, column=1, sticky="ew", padx=8, pady=4)
            descending = tk.BooleanVar(dialog, value=reverse)
            ttk.Checkbutton(dialog, text=local(window, "Descending"), variable=descending).grid(
                row=line, column=2, sticky="w", padx=8
            )
            self.controls.append((box, descending))
        self.scopes = movie_scopes(window)
        movie = window.selected()
        if movie is not None:
            self.scopes = {local(window, "This movie"): "one", **self.scopes}
        ttk.Label(dialog, text=local(window, "Movies")).grid(
            row=SORT_KEY_LIMIT, column=0, sticky="w", padx=8, pady=4
        )
        self.scope = ttk.Combobox(dialog, values=tuple(self.scopes), state="readonly", width=24)
        self.scope.current(0)
        self.scope.grid(row=SORT_KEY_LIMIT, column=1, sticky="ew", padx=8, pady=4)
        ttk.Label(
            dialog,
            text=local(window, "Saves the new order inside each movie. You can undo it."),
            wraplength=420,
        ).grid(row=SORT_KEY_LIMIT + 1, column=0, columnspan=3, sticky="w", padx=8, pady=4)
        buttons = ttk.Frame(dialog)
        buttons.grid(row=SORT_KEY_LIMIT + 2, column=0, columnspan=3, sticky="e", padx=8, pady=8)
        for text, command in (("Cancel", dialog.destroy), ("Sort", self.run)):
            ttk.Button(buttons, text=local(window, text), command=command).pack(
                side="left", padx=(4, 0)
            )
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: self.run())
        make_modal(dialog, focus=self.controls[0][0])

    def run(self) -> None:
        window, movie = self.window, self.window.selected()
        try:
            keys = checked_keys(
                (self.fields[box.get()], reverse.get())
                for box, reverse in self.controls
                if box.get() != self.none
            )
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
            extras_view=replace(window._preferences.extras_view, sort_keys=keys),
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
