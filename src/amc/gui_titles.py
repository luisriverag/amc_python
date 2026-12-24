"""Choose the displayed title, and renumber movies in a chosen order."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .export_settings import find_setting, make_setting, with_setting
from .gui_common import _SERVICE_ERRORS, make_modal
from .model import Movie
from .sorting import format_sort, parse_sort, sort_choices
from .title_display import (
    ARTICLE_CHOICES,
    TITLE_CHOICES,
    TitleStyle,
    article_words,
    check_style,
    shown_title,
    use_title_style,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_EXAMPLE = Movie(title="The Matrix", original_title="The Matrix", translated_title="La matriz")


def edit_title_style(self: CatalogWindow) -> None:
    TitleStyleDialog(self)


class TitleStyleDialog:
    """The window with the title setting and an example."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        style = window._preferences.title_style
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(self.say("Displayed Title"))
        dialog.transient(window.winfo_toplevel())
        dialog.columnconfigure(1, weight=1)
        self.titles = {self.say(label): key for key, label in TITLE_CHOICES.items()}
        self.articles = {self.say(label): key for key, label in ARTICLE_CHOICES.items()}
        self.show = self._choice(0, "Show", self.titles, style.show)
        self.template = tk.StringVar(dialog, value=style.template)
        self.template_entry = self._entry(1, "Custom title", self.template)
        self._note(2, "Write fields in brackets, such as [OriginalTitle] - [Year].")
        self.article = self._choice(3, "Articles at the start", self.articles, style.articles)
        self.words = tk.StringVar(dialog, value=", ".join(style.words))
        self.words_entry = self._entry(4, "Articles", self.words)
        self.example = self._note(5, "")
        self._note(6, "This changes lists, pages and reports. It never changes your movies.")
        buttons = ttk.Frame(dialog)
        buttons.grid(row=7, column=0, columnspan=2, sticky="e", padx=12, pady=12)
        for text, command in (("Cancel", dialog.destroy), ("Save", self.save)):
            ttk.Button(buttons, text=self.say(text), command=command).pack(side="left", padx=(4, 0))
        for variable in (self.template, self.words):
            variable.trace_add("write", lambda *_args: self.preview())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: self.save())
        self.preview()
        make_modal(dialog, focus=self.show)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _choice(self, row: int, label: str, choices: dict[str, str], start: str) -> ttk.Combobox:
        ttk.Label(self.dialog, text=self.say(label)).grid(row=row, column=0, sticky="w", padx=12)
        box = ttk.Combobox(self.dialog, values=tuple(choices), state="readonly", width=42)
        box.set(next(text for text, key in choices.items() if key == start))
        box.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=(10, 4))
        box.bind("<<ComboboxSelected>>", lambda _event: self.preview())
        return box

    def _entry(self, row: int, label: str, variable: tk.StringVar) -> ttk.Entry:
        ttk.Label(self.dialog, text=self.say(label)).grid(row=row, column=0, sticky="w", padx=12)
        entry = ttk.Entry(self.dialog, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=4)
        return entry

    def _note(self, row: int, text: str) -> ttk.Label:
        label = ttk.Label(self.dialog, text=self.say(text) if text else "", wraplength=460)
        label.grid(row=row, column=0, columnspan=2, sticky="w", padx=12, pady=(2, 6))
        return label

    def read(self) -> TitleStyle:
        return check_style(
            TitleStyle(
                self.titles[self.show.get()],
                self.articles[self.article.get()],
                article_words(self.words.get()),
                self.template.get(),
            )
        )

    def preview(self) -> None:
        custom = self.titles[self.show.get()] == "template"
        self.template_entry.state(["!disabled" if custom else "disabled"])
        moving = bool(self.articles[self.article.get()])
        self.words_entry.state(["!disabled" if moving else "disabled"])
        movie = self.window.selected() or _EXAMPLE
        try:
            text = f"{self.say('Example')}: {shown_title(movie, self.read())}"
        except ValueError as error:
            text = str(error)
        self.example.configure(text=text if len(text) <= 200 else text[:199] + "…")

    def save(self) -> None:
        try:
            style = self.read()
        except ValueError as error:
            messagebox.showerror(self.say("Displayed Title"), str(error), parent=self.dialog)
            return
        window = self.window
        movie = window.selected()
        window._preferences = replace(window._preferences, title_style=style)
        use_title_style(style)
        window._save_preferences()
        self.dialog.destroy()
        window.refresh(reveal=movie.number if movie is not None else None)


def renumber(self: CatalogWindow) -> None:
    if len(self.service.catalog):
        RenumberDialog(self)


class RenumberDialog:
    """Choose the first number and the order. It starts with the last order used."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(self.say("Renumber movies"))
        dialog.transient(window.winfo_toplevel())
        self.none = self.say("Catalog order")
        self.fields = {
            self.say(label): key
            for key, label in sort_choices(window.service.catalog.metadata).items()
        }
        labels = {key: label for label, key in self.fields.items()}
        saved = find_setting(window._preferences.export_settings, "renumber", "")
        keys = parse_sort(dict(saved.values).get("sort", "")) if saved else ()
        # A custom field can be gone, or belong to another catalog.
        keys = tuple(key for key in keys if key[0] in labels)
        self.controls: list[tuple[ttk.Combobox, tk.BooleanVar]] = []
        for line in range(3):
            caption = self.say("Then by" if line else "Sort by")
            ttk.Label(dialog, text=caption).grid(row=line, column=0, sticky="w", padx=12, pady=4)
            field, descending = keys[line] if line < len(keys) else ("", False)
            first = self.say("None") if line else self.none
            box = ttk.Combobox(dialog, values=(first, *self.fields), state="readonly", width=26)
            box.set(labels.get(field, first))
            box.grid(row=line, column=1, sticky="ew", padx=8, pady=4)
            reverse = tk.BooleanVar(dialog, value=descending)
            ttk.Checkbutton(dialog, text=self.say("Descending"), variable=reverse).grid(
                row=line, column=2, sticky="w", padx=(0, 12)
            )
            self.controls.append((box, reverse))
        ttk.Label(dialog, text=self.say("First number")).grid(row=3, column=0, sticky="w", padx=12)
        self.start = ttk.Entry(dialog, width=10)
        self.start.insert(0, "1")
        self.start.grid(row=3, column=1, sticky="w", padx=8, pady=4)
        ttk.Label(
            dialog,
            text=self.say(
                "Every movie gets a new number, and the catalog keeps the chosen order."
                " You can undo it."
            ),
            wraplength=420,
        ).grid(row=4, column=0, columnspan=3, sticky="w", padx=12, pady=6)
        buttons = ttk.Frame(dialog)
        buttons.grid(row=5, column=0, columnspan=3, sticky="e", padx=12, pady=12)
        for text, command in (("Cancel", dialog.destroy), ("Renumber", self.run)):
            ttk.Button(buttons, text=self.say(text), command=command).pack(side="left", padx=(4, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: self.run())
        make_modal(dialog, focus=self.controls[0][0])

    def say(self, text: str) -> str:
        return local(self.window, text)

    def order(self) -> str:
        keys = [
            (self.fields[box.get()], reverse.get())
            for box, reverse in self.controls
            if box.get() in self.fields
        ]
        if len({name for name, _ in keys}) != len(keys):
            raise ValueError(self.say("Choose each sort field once."))
        return format_sort(keys)

    def run(self) -> None:
        window = self.window
        try:
            start = self.start.get().strip()
            if not (start.isascii() and start.isdecimal()) or len(start) > 9:
                raise ValueError(self.say("The first number must be a whole number."))
            order = self.order()
            window.service.renumber(int(start), order=order)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                self.say("Could not renumber movies"), str(error), parent=self.dialog
            )
            return
        window._preferences = replace(
            window._preferences,
            export_settings=with_setting(
                window._preferences.export_settings, make_setting("renumber", "", {"sort": order})
            ),
        )
        window._save_preferences()
        self.dialog.destroy()
        window._discard_untracked_selection()
        window.refresh()
