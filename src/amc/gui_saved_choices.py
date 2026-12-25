"""Rows that save, load, rename and delete named choices in a dialog."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from dataclasses import replace
from tkinter import messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Generic, TypeVar

from .export_settings import (
    ColumnMap,
    ExportSetting,
    clean_name,
    find_setting,
    make_map,
    make_setting,
    renamed,
    with_map,
    with_setting,
)
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_Item = TypeVar("_Item", ExportSetting, ColumnMap)


class _NamedChoices(Generic[_Item]):
    """A list of saved names with Save, Rename and Delete buttons."""

    label = ""
    # Shown first in the list. It is not a saved name.
    first = ""

    def __init__(self, window: CatalogWindow, dialog: tk.Toplevel, parent: tk.Misc) -> None:
        self.window = window
        self.dialog = dialog
        self.frame = ttk.Frame(parent)
        ttk.Label(self.frame, text=local(window, self.label)).grid(row=0, column=0, sticky="w")
        self.box = ttk.Combobox(self.frame, state="readonly", width=24)
        self.box.grid(row=0, column=1, padx=6)
        self.box.bind("<<ComboboxSelected>>", self.chosen)
        self.buttons = []
        for column, (label, command) in enumerate(
            (("Save...", self.save), ("Rename...", self.rename), ("Delete", self.delete)), 2
        ):
            button = ttk.Button(self.frame, text=local(window, label), command=command)
            button.grid(row=0, column=column, padx=(0, 4))
            self.buttons.append(button)
        self.note = ttk.Label(self.frame, wraplength=520, justify="left")
        self.note.grid(row=1, column=0, columnspan=5, sticky="w")

    def items(self) -> list[_Item]:
        raise NotImplementedError

    def make(self, name: str) -> _Item:
        """Return the current choices under a name. Raise ValueError when they are wrong."""
        raise NotImplementedError

    def store(self, item: _Item, old: _Item | None) -> None:
        """Save *item*. It takes the place of *old*, if given."""
        raise NotImplementedError

    def drop(self, item: _Item) -> None:
        raise NotImplementedError

    def use(self, item: _Item | None) -> None:
        raise NotImplementedError

    def show(self, name: str = "") -> None:
        first = local(self.window, self.first)
        self.box.configure(values=(first, *(item.name for item in self.items())))
        self.box.set(name or first)
        for button in self.buttons[1:]:
            button.state(["!disabled" if name else "disabled"])

    def current(self) -> _Item | None:
        index = self.box.current()
        return self.items()[index - 1] if index > 0 else None

    def chosen(self, _event: tk.Event | None = None) -> None:
        item = self.current()
        self.show(item.name if item else "")
        self.use(item)

    def _error(self, error: ValueError) -> None:
        messagebox.showerror(
            local(self.window, self.label), local_error(self.dialog, error), parent=self.dialog
        )

    def _ask_name(self, title: str, start: str) -> str | None:
        name = simpledialog.askstring(
            local(self.window, title),
            local(self.window, "Name"),
            initialvalue=start,
            parent=self.dialog,
        )
        return None if name is None or not name.strip() else clean_name(name)

    def _find(self, name: str) -> _Item | None:
        return next((i for i in self.items() if i.name.casefold() == name.casefold()), None)

    def save(self) -> None:
        item = self.current()
        try:
            self.make("check")
            name = self._ask_name("Save", item.name if item else "")
            if name is None:
                return
            old = self._find(name)
            if old is not None and not messagebox.askyesno(
                local(self.window, self.label),
                local(self.window, "Replace “{name}”?").format(name=old.name),
                parent=self.dialog,
            ):
                return
            self.store(self.make(name), old)
        except ValueError as error:
            self._error(error)
            return
        self.window._save_preferences()
        self.show(name)

    def rename(self) -> None:
        item = self.current()
        if item is None:
            return
        try:
            name = self._ask_name("Rename", item.name)
            if name is None or name == item.name:
                return
            if self._find(name) not in (None, item):
                raise ValueError(local(self.window, "Another one has this name."))
            self.store(renamed(item, name), item)
        except ValueError as error:
            self._error(error)
            return
        self.window._save_preferences()
        self.show(name)

    def delete(self) -> None:
        item = self.current()
        if item is not None and messagebox.askyesno(
            local(self.window, self.label),
            local(self.window, "Delete “{name}”?").format(name=item.name),
            parent=self.dialog,
        ):
            self.drop(item)
            self.window._save_preferences()
            self.show()


class SettingsBar(_NamedChoices[ExportSetting]):
    """Saved settings of one kind of export. It starts with the last ones used.

    *read* returns the choices in the dialog. *apply* sets them, and returns the names of
    fields that this catalog does not have. *check* raises ValueError for wrong choices.
    """

    label = "Saved settings"
    first = "Standard settings"

    def __init__(
        self,
        window: CatalogWindow,
        dialog: tk.Toplevel,
        parent: tk.Misc,
        kind: str,
        *,
        read: Callable[[], dict[str, str]],
        apply: Callable[[Mapping[str, str]], list[str]],
        check: Callable[[], object] = lambda: None,
    ) -> None:
        super().__init__(window, dialog, parent)
        self.kind = kind
        self.read = read
        self.apply = apply
        self.check = check
        self.standard = read()
        self.show()
        last = find_setting(window._preferences.export_settings, kind, "")
        if last is not None:
            self.use(last)
            self.box.set(local(window, "Last used settings"))

    def items(self) -> list[ExportSetting]:
        settings = self.window._preferences.export_settings
        return [item for item in settings if item.kind == self.kind and item.name]

    def make(self, name: str) -> ExportSetting:
        self.check()
        return make_setting(self.kind, name, self.read())

    def _set(self, settings: tuple[ExportSetting, ...]) -> None:
        self.window._preferences = replace(self.window._preferences, export_settings=settings)

    def store(self, item: ExportSetting, old: ExportSetting | None) -> None:
        settings = self.window._preferences.export_settings
        if old is not None:
            self._set(tuple(item if entry is old else entry for entry in settings))
        else:
            self._set(with_setting(settings, item))

    def drop(self, item: ExportSetting) -> None:
        settings = self.window._preferences.export_settings
        self._set(tuple(entry for entry in settings if entry is not item))

    def use(self, item: ExportSetting | None) -> None:
        missing = self.apply({**self.standard, **dict(item.values if item else ())})
        text = ""
        if missing:
            text = local(self.window, "Left out because they are missing here:")
            text += " " + ", ".join(missing[:10])
        self.note.configure(text=text)

    def remember(self) -> None:
        """Keep the current choices for the next export of this kind."""
        before = self.window._preferences.export_settings
        self._set(with_setting(before, make_setting(self.kind, "", self.read())))
        if self.window._preferences.export_settings != before:
            self.window._save_preferences()


class ColumnMapBar(_NamedChoices[ColumnMap]):
    """Saved maps from CSV headings to movie fields."""

    label = "Saved column maps"
    first = "Columns now in use"

    def __init__(
        self,
        window: CatalogWindow,
        dialog: tk.Toplevel,
        parent: tk.Misc,
        *,
        read: Callable[[], dict[str, str]],
        apply: Callable[[Mapping[str, str]], None],
    ) -> None:
        super().__init__(window, dialog, parent)
        self.read = read
        self.apply = apply
        self.start = read()
        self.show()

    def items(self) -> list[ColumnMap]:
        return [item for item in self.window._preferences.column_maps if item.name]

    def make(self, name: str) -> ColumnMap:
        return make_map(name, self.read())

    def _set(self, maps: tuple[ColumnMap, ...]) -> None:
        self.window._preferences = replace(self.window._preferences, column_maps=maps)

    def store(self, item: ColumnMap, old: ColumnMap | None) -> None:
        maps = self.window._preferences.column_maps
        if old is not None:
            self._set(tuple(item if entry is old else entry for entry in maps))
        else:
            self._set(with_map(maps, item))

    def drop(self, item: ColumnMap) -> None:
        self._set(tuple(m for m in self.window._preferences.column_maps if m is not item))

    def use(self, item: ColumnMap | None) -> None:
        columns = dict(item.columns) if item else self.start
        known = {heading.casefold() for heading in self.start}
        fitting = sum(heading.casefold() in known for heading in columns)
        self.note.configure(
            text=""
            if item is None or fitting == len(known)
            else local(self.window, "Fits {count} of {total} columns.").format(
                count=fitting, total=len(known)
            )
        )
        self.apply(columns)


def saved_map_name(window: CatalogWindow, column_map: ColumnMap) -> str:
    """Return the name of a map, also when an unnamed copy of it was found."""
    if column_map.name:
        return column_map.name
    maps = window._preferences.column_maps
    return next(
        (m.name for m in maps if m.name and dict(m.columns) == dict(column_map.columns)), ""
    )


def remember_map(window: CatalogWindow, columns: Mapping[str, str]) -> None:
    """Keep the columns of a finished import for the next file with the same headings."""
    before = window._preferences.column_maps
    try:
        after = with_map(before, make_map("", columns))
    except ValueError:
        return
    if after != before:
        window._preferences = replace(window._preferences, column_maps=after)
        window._save_preferences()
