"""The Preferences page for titles, and the window that renumbers movies."""

from __future__ import annotations

import functools
import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import template_tags
from .export_settings import find_setting, make_setting, with_setting
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_preference_page import Page
from .model import Movie
from .preferences import GuiPreferences
from .sorting import format_sort, parse_sort, sort_choices
from .texts import local_error
from .title_display import (
    ARTICLE_CHOICES,
    TITLE_CHOICES,
    TitleStyle,
    article_words,
    check_style,
    shown_title,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_EXAMPLE = Movie(title="The Matrix", original_title="The Matrix", translated_title="La matriz")


class TitlesPage(Page):
    """The displayed title and leading articles, with an example."""

    title = "Displayed title"

    def build(self) -> None:
        style = self.preferences.title_style
        self.heading("Displayed title")
        self.show = self.choice("Show", TITLE_CHOICES, style.show)
        self.template, self.template_entry = self._entry("Custom title", style.template)
        self.insert_tag = ttk.Menubutton(self.template_entry.master, text=self.say("Insert field"))
        menu = tk.Menu(self.insert_tag, tearoff=False)
        for index, (tag, label) in enumerate(
            template_tags(self.window.service.catalog.metadata).items()
        ):
            menu.add_command(
                label=self.say(label),
                columnbreak=index > 0 and index % 20 == 0,
                command=functools.partial(self.insert_field, tag),
            )
        self.insert_tag.configure(menu=menu)
        self.insert_tag.pack(side="left", padx=(4, 0))
        self.note("Write fields in brackets, such as [OriginalTitle] - [Year].")
        self.heading("Articles at the start")
        self.article = self.choice("", ARTICLE_CHOICES, style.articles)
        self.words, self.words_entry = self._entry("Articles", ", ".join(style.words))
        self.natural_sort = self.check(
            "Natural sorting (Episode 2 before Episode 10)", style.natural_sort
        )
        self.heading("Example")
        self.example = self.note("")
        self.note("This changes lists, pages and reports. It never changes your movies.")
        for box in (self.show, self.article):
            box.bind("<<ComboboxSelected>>", lambda _event: self.preview())
        for variable in (self.template, self.words):
            variable.trace_add("write", lambda *_args: self.preview())
        self.preview()

    def _entry(self, label: str, value: str) -> tuple[tk.StringVar, ttk.Entry]:
        variable = tk.StringVar(self.frame, value=value)
        entry = ttk.Entry(self.row(label), textvariable=variable)
        entry.pack(side="left", fill="x", expand=True)
        return variable, entry

    def insert_field(self, tag: str) -> None:
        self.template_entry.insert(tk.INSERT, f"[{tag}]")

    def read(self) -> TitleStyle:
        return check_style(
            TitleStyle(
                self.show.value(),
                self.article.value(),
                article_words(self.words.get()),
                self.template.get(),
                self.natural_sort.get(),
            )
        )

    def preview(self) -> None:
        custom = self.show.value() == "template"
        for control in (self.template_entry, self.insert_tag):
            control.state(["!disabled" if custom else "disabled"])
        self.words_entry.state(["!disabled" if self.article.value() else "disabled"])
        movie = self.window.selected() or _EXAMPLE
        try:
            text = shown_title(movie, self.read())
        except ValueError as error:
            text = local_error(self.window, error)
        self.example.configure(text=text if len(text) <= 200 else text[:199] + "…")

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        return replace(preferences, title_style=self.read())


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
                self.say("Could not renumber movies"),
                local_error(self.dialog, error),
                parent=self.dialog,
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
