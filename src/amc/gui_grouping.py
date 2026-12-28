"""Group the movie list, and choose how groups are made and shown."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .collection_stats import StatField
from .grouping import (
    GROUP_FORMATS,
    GROUP_ROUNDINGS,
    GROUP_SEPARATORS,
    GroupOptions,
    MovieGroup,
    find_group,
    group_fields,
    group_movies,
    group_options,
)
from .gui_common import make_modal
from .gui_movie_table import Heading
from .model import Movie
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

NO_GROUP = "None"
# Label, option, and whether the box shows the opposite of the option.
_CHECKS = (
    ("Show the number of movies", "hide_counts", True),
    ("Open all groups at first", "collapsed", True),
    ("Sort groups by number of movies", "by_count", False),
    ("Keep groups of one movie", "gather_singles", True),
    ("Remove text in parentheses from lists", "drop_notes", False),
    ("Remove all parentheses, including Roman numerals", "drop_numerals", False),
    ("Split lists after unclosed Roman numerals", "patch_values", False),
)


def is_group_name(name: str) -> bool:
    """Accept fields of any catalog. A custom field may be missing in this one."""
    return name == NO_GROUP or name in group_fields({}) or name.startswith("custom:")


def _group_choices(self: CatalogWindow) -> dict[str, str]:
    """Return the text of each choice in Group by, with the field it stands for."""
    choices = {local(self, NO_GROUP): NO_GROUP}
    for name, field in group_fields(self.service.catalog.metadata).items():
        text = field.name(lambda label: local(self, label))
        if text in choices:
            text = f"{text} [{field.key.partition(':')[2]}]"
        choices[text] = name
    return choices


def _group_name(self: CatalogWindow) -> str:
    """Return the field that groups the list, or None."""
    return self._group_choices().get(self.group_field.get(), NO_GROUP)


def _set_group_name(self: CatalogWindow, name: str) -> None:
    texts = {name: text for text, name in self._group_choices().items()}
    self.group_field.set(texts.get(name, texts[NO_GROUP]))


def _change_movie_group_field(self: CatalogWindow, _event: tk.Event) -> None:
    self._active_movie_group = None
    self.refresh()


def _change_movie_group(self: CatalogWindow, _event: tk.Event) -> None:
    index = self.group_picker.current()
    self._active_movie_group = self._movie_group_keys[index - 1] if index > 0 else None
    self.refresh()


def _filter_movie_group(self: CatalogWindow, movies: list[Movie]) -> list[Movie]:
    """Fill the list of groups. Return the movies to show and set their headings."""
    self._group_headings = None
    name = self._group_name()
    if name == NO_GROUP:
        self.group_picker.configure(values=(), state="disabled")
        self.group_picker.set("")
        self._movie_group_keys.clear()
        return movies

    def say(text: str) -> str:
        return local(self, text)

    field: StatField = group_fields(self.service.catalog.metadata)[name]
    options = self._preferences.group_options
    groups = group_movies(
        movies,
        self.service.catalog.metadata,
        field,
        options,
        catalog_name=self.service.path.stem,
    )
    active: MovieGroup | None = None
    if self._active_movie_group is not None:
        active = find_group(groups, self._active_movie_group)
        if active not in groups:
            groups.append(active)
    self._movie_group_keys = [group.key for group in groups]
    everything = say("All groups") + ("" if options.hide_counts else f" ({len(movies)})")
    self.group_picker.configure(
        values=(everything, *(group.text(options, say) for group in groups)), state="readonly"
    )
    self.group_picker.current(0 if active is None else groups.index(active) + 1)
    if active is not None:
        return list(active.movies)
    self._group_headings = [
        Heading(group.key, group.text(options, say), [str(movie.number) for movie in group.movies])
        for group in groups
    ]
    return movies


def _set_group_options(self: CatalogWindow, options: GroupOptions) -> None:
    self._preferences = replace(self._preferences, group_options=options)


class GroupOptionsDialog:
    """Choose the field, how to group its values, and how to show the groups."""

    def __init__(self, window: CatalogWindow, *, parent: ttk.Frame | None = None) -> None:
        self.window = window
        self.dialog: tk.Toplevel | ttk.Frame = parent if parent is not None else tk.Toplevel(window)
        if isinstance(self.dialog, tk.Toplevel):
            self.dialog.title(self.say("Group Options"))
            self.dialog.transient(window.winfo_toplevel())
        options = window._preferences.group_options
        body = ttk.Frame(self.dialog, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        self.choices = window._group_choices()
        self.field = self._list(body, 0, "Group by", list(self.choices), window.group_field.get())
        self.formats = {self.say(text): key for key, text in GROUP_FORMATS.items()}
        self.format = self._list(body, 1, "Group values by", list(self.formats))
        self.format.current(list(GROUP_FORMATS).index(options.format))
        self.format.bind("<<ComboboxSelected>>", lambda _event: self._update())
        self.rounding = tk.StringVar(self.dialog, value=options.rounding)
        rounding = ttk.Frame(body)
        rounding.grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.rounding_buttons = [
            ttk.Radiobutton(rounding, text=self.say(text), value=key, variable=self.rounding)
            for key, text in GROUP_ROUNDINGS.items()
        ]
        for button in self.rounding_buttons:
            button.pack(side="left", padx=(0, 10))
        self.separators = {self.say(text): key for key, text in GROUP_SEPARATORS.items()}
        self.separator = self._list(body, 3, "Split lists at", list(self.separators))
        self.separator.configure(state="normal")
        texts = {key: text for text, key in self.separators.items()}
        self.separator.set(texts.get(options.separator, options.separator))
        ttk.Label(
            body,
            text=self.say("For lists such as Actors. Custom fields use their own separator."),
            wraplength=360,
        ).grid(row=4, column=1, sticky="w", pady=(0, 8))
        self.checks: dict[str, tk.BooleanVar] = {}
        for row, (text, name, opposite) in enumerate(_CHECKS, 5):
            value = getattr(options, name) != opposite
            self.checks[name] = tk.BooleanVar(self.dialog, value=value)
            ttk.Checkbutton(body, text=self.say(text), variable=self.checks[name]).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=1
            )
        self.empty_first = tk.BooleanVar(self.dialog, value=options.empty_first)
        place = ttk.Frame(body)
        place.grid(row=5 + len(_CHECKS), column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(place, text=self.say("Movies without a value")).pack(side="left", padx=(0, 10))
        for text, first in (("Above the groups", True), ("Below the groups", False)):
            ttk.Radiobutton(
                place, text=self.say(text), value=first, variable=self.empty_first
            ).pack(side="left", padx=(0, 10))
        self._update()
        if not isinstance(self.dialog, tk.Toplevel):
            return
        actions = ttk.Frame(body)
        actions.grid(row=6 + len(_CHECKS), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(actions, text=self.say("Cancel"), command=self.dialog.destroy).pack(side="left")
        ttk.Button(actions, text=self.say("Apply"), command=self.apply).pack(side="left", padx=4)
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())
        self.dialog.bind("<Return>", lambda _event: self.apply())
        make_modal(self.dialog, focus=self.field)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _list(
        self, body: ttk.Frame, row: int, label: str, values: list[str], chosen: str = ""
    ) -> ttk.Combobox:
        ttk.Label(body, text=self.say(label)).grid(row=row, column=0, sticky="w", padx=(0, 10))
        box = ttk.Combobox(body, values=values, state="readonly", width=34)
        box.set(chosen)
        box.grid(row=row, column=1, sticky="ew", pady=4)
        return box

    def _update(self) -> None:
        kind = self.formats[self.format.get()]
        numbers = kind[:1].isdigit()
        for button in self.rounding_buttons:
            button.state(["!disabled" if numbers else "disabled"])

    def options(self) -> GroupOptions:
        separator = self.separator.get()
        checks = {name: self.checks[name].get() != opposite for _text, name, opposite in _CHECKS}
        return group_options(
            {
                "format": self.formats[self.format.get()],
                "rounding": self.rounding.get(),
                "separator": self.separators.get(separator, separator.strip()),
                "empty_first": self.empty_first.get(),
                **checks,
            }
        )

    def apply(self) -> None:
        window = self.window
        try:
            options = self.options()
        except ValueError as error:
            messagebox.showerror(
                self.say("Group Options"), local_error(self.dialog, error), parent=self.dialog
            )
            self.separator.focus_set()
            return
        name = self.choices[self.field.get()]
        old = window._preferences.group_options
        # Another way of making groups gives other names, so show all of them.
        if name != window._group_name() or any(
            getattr(options, key) != getattr(old, key)
            for key in (
                "format",
                "rounding",
                "separator",
                "drop_notes",
                "drop_numerals",
                "patch_values",
                "gather_singles",
            )
        ):
            window._active_movie_group = None
        window._set_group_options(options)
        window._set_group_name(name)
        self.dialog.destroy()
        window.refresh()
        window._save_preferences()


def open_group_options(self: CatalogWindow) -> None:
    GroupOptionsDialog(self)


def open_movie_groups(self: CatalogWindow, opened: bool) -> None:
    self.table.open_headings(opened)
    if self.layout.get() == "Thumbnails":
        self._render_thumbnails()
