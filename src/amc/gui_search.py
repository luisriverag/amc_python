"""Search, saved filters, grouping and movement between results."""

from __future__ import annotations

import functools
import json
import random
import tkinter as tk
from dataclasses import asdict, replace
from tkinter import messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .advanced_search import (
    SEARCH_EXAMPLE,
    SEARCH_OPERATORS,
    compile_search,
    insertion_point,
    search_fields,
)
from .catalog import SEARCH_FIELDS
from .grouping import stored_group_options
from .gui_common import _SEARCH_FIELD_BY_LABEL, make_modal
from .gui_grouping import is_group_name
from .preferences import VALID_VIEW_FILTERS
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _remember_search(self: CatalogWindow) -> None:
    text = self.search_text.get().strip()
    if text and text not in self._preferences.search_history[:1]:
        self._preferences = replace(
            self._preferences,
            search_history=tuple(dict.fromkeys((text, *self._preferences.search_history)))[:20],
        )


def _filter_record(self: CatalogWindow, name: str) -> str:
    return json.dumps(
        [
            name,
            self.search_text.get(),
            self.search_field.get(),
            self.view_filter.get(),
            self.search_whole_field.get(),
            self.search_reverse.get(),
            self._advanced_search,
            self._group_name(),
            self._active_movie_group,
            self._collection_rule,
            asdict(self._preferences.group_options),
        ]
    )


def _parse_filter(record: str) -> list | None:
    try:
        data = json.loads(record)
    except (ValueError, RecursionError):
        return None
    if (
        isinstance(data, list)
        and 9 <= len(data) <= 11
        and (len(data) == 9 or isinstance(data[9], str))
        and (len(data) < 11 or isinstance(data[10], dict))
        and all(isinstance(data[i], str) for i in (0, 1, 2, 3, 6, 7))
        and data[2] in _SEARCH_FIELD_BY_LABEL
        and data[3] in VALID_VIEW_FILTERS
        and is_group_name(data[7])
        and (data[8] is None or isinstance(data[8], str))
        and all(isinstance(data[i], bool) for i in (4, 5))
    ):
        return data
    return None


def _save_filter(self: CatalogWindow) -> None:
    name = simpledialog.askstring(local(self, "Save Filter"), local(self, "Name"), parent=self)
    if not name or not name.strip():
        return
    record = self._filter_record(name.strip())
    saved = [record]
    for old in self._preferences.saved_filters:
        if not old.startswith("[" + json.dumps(name.strip()) + ","):
            saved.append(old)
    self._preferences = replace(self._preferences, saved_filters=tuple(saved[:20]))
    self._save_preferences()


def _list_filters(self: CatalogWindow) -> None:
    menu = self._search_menu
    menu.delete(0, "end")
    menu.add_command(label="Save Current Filter...", command=self._save_filter)
    for record in self._preferences.saved_filters:
        data = self._parse_filter(record)
        if data:
            menu.add_command(label=data[0], command=functools.partial(self._load_filter, *data[1:]))
    menu.add_separator()
    for text in self._preferences.search_history:
        menu.add_command(label=text, command=functools.partial(self.search_text.set, text))
    menu.add_command(label="Clear Saved Filters and History", command=self._clear_history)


def _clear_history(self: CatalogWindow) -> None:
    if messagebox.askyesno(
        local(self, "Clear History"),
        local(self, "Remove all saved filters and search history?"),
        parent=self,
    ):
        self._preferences = replace(
            self._preferences, saved_filters=(), search_history=(), catalog_views=()
        )
        if self._preferences.remember_views:
            self.clear_filters()
        else:
            self._save_preferences()


def _load_filter(
    self: CatalogWindow,
    text: str,
    field: str,
    view: str,
    whole: bool,
    reverse: bool,
    expression: str,
    group: str,
    active: str | None,
    rule: str = "",
    options: dict[str, object] | None = None,
    *,
    restoring: bool = False,
) -> None:
    try:
        predicate = (
            compile_search(expression, self.service.catalog.metadata) if expression else None
        )
    except (ValueError, RecursionError) as error:
        if restoring:
            self._load_filter("", SEARCH_FIELDS[0][0], "All", False, False, "", "None", None)
            return
        messagebox.showerror(local(self, "Saved Filter"), local_error(self, error), parent=self)
        return
    self._setting_filters = True
    try:
        self._collection_rule = rule
        self._advanced_search = expression
        self._advanced_predicate = predicate
        if group != "None":
            # Older filters have no options, and their groups are whole values.
            self._set_group_options(
                stored_group_options(options)
                if options is not None
                else replace(self._preferences.group_options, format="")
            )
        self._set_group_name(group)
        self._active_movie_group = active
        self.view_filter.set(view)
        self.search_field.set(field)
        self.search_whole_field.set(whole)
        self.search_reverse.set(reverse)
        self.search_text.set(text)
    finally:
        self._setting_filters = False
    self.refresh()


def _find_result(self: CatalogWindow, delta: int) -> None:
    rows = self.table.get_children()
    if rows:
        active = self.table.focus()
        index = (
            rows.index(active) + delta
            if active in rows and self.table.selection()
            else (0 if delta > 0 else -1)
        )
        self._reveal_movie_row(rows[index % len(rows)])


def focus_search(self: CatalogWindow) -> None:
    """Focus and select the search text for keyboard-driven filtering."""
    self.search_entry.focus_set()
    self.search_entry.selection_range(0, tk.END)


def clear_search(self: CatalogWindow) -> None:
    """Clear filtering and return keyboard focus to the movie table."""
    self.search_text.set("")
    self._focus_catalog_results()


def _focus_catalog_results(self: CatalogWindow) -> None:
    if self.layout.get() == "Thumbnails":
        focused = self._thumbnail_buttons.get(self.table.focus())
        (focused if focused is not None else self.thumbnail_canvas).focus_set()
    else:
        self.table.focus_set()


def clear_filters(self: CatalogWindow) -> None:
    self._load_filter("", SEARCH_FIELDS[0][0], "All", False, False, "", "None", None)
    self._save_preferences()
    self._focus_catalog_results()


def open_advanced_search(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title("Advanced Search")
    dialog.transient(self.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Search expression").pack(anchor="w")
    expression = tk.StringVar(dialog, value=self._advanced_search)
    entry = ttk.Entry(body, textvariable=expression, width=48)
    entry.pack(fill="x", pady=(4, 6))
    insertions = ttk.Frame(body)
    insertions.pack(fill="x", pady=4)

    def add_picker(caption: str, choices: list[tuple[str, str]]) -> None:
        """Add a list that puts text at the cursor. Its caption stays in view."""
        texts = {f"{local(self, name)}   {text.strip()}": text for name, text in choices}
        picker = ttk.Combobox(insertions, values=list(texts), state="readonly", width=34)

        def insert(_event: tk.Event) -> None:
            text = texts[picker.get()]
            picker.set(local(self, caption))
            picker.selection_clear()
            start = entry.index("insert")
            entry.insert(start, text)
            entry.focus_set()
            entry.selection_clear()
            entry.icursor(start + insertion_point(text))

        picker.set(local(self, caption))
        picker.bind("<<ComboboxSelected>>", insert)
        picker.pack(side="left", expand=True, fill="x", padx=(0, 4))

    add_picker("Insert field", search_fields(self.service.catalog.metadata))
    add_picker("Insert operator", list(SEARCH_OPERATORS))
    ttk.Label(body, text=f"{local(self, 'Example:')} {SEARCH_EXAMPLE}").pack(anchor="w")
    error_text = tk.StringVar(dialog)
    ttk.Label(body, textvariable=error_text, wraplength=320).pack(anchor="w")

    def apply() -> None:
        text = expression.get().strip()
        try:
            predicate = compile_search(text, self.service.catalog.metadata) if text else None
        except ValueError as error:
            error_text.set(local_error(self, error))
            entry.focus_set()
            return
        self._advanced_search = text
        self._advanced_predicate = predicate
        dialog.destroy()
        self.refresh()
        self._focus_catalog_results()

    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=(8, 0))
    ttk.Button(actions, text="Apply", command=apply).pack(side="right")
    ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    dialog.bind("<Return>", lambda _event: apply())
    make_modal(dialog, focus=entry)


def go_to_movie_number(self: CatalogWindow) -> None:
    number = simpledialog.askinteger(
        local(self, "Go to Movie Number"),
        local(self, "Movie number in the current results:"),
        minvalue=1,
        parent=self,
    )
    if number is None:
        return
    target = str(number)
    if not self.table.exists(target):
        messagebox.showinfo(
            local(self, "Go to Movie Number"),
            local(self, "Movie {number} is outside the current results.").format(number=number),
            parent=self,
        )
        return
    self._reveal_movie_row(target)


def select_random_movie(self: CatalogWindow) -> None:
    rows = self.table.get_children()
    if rows:
        self._reveal_movie_row(random.choice(rows))


def select_current_results(self: CatalogWindow) -> None:
    self.select_results("all")


def select_results(self: CatalogWindow, mode: str) -> None:
    rows = self.table.get_children()
    group = self.table.group_rows() if mode == "group" else set()
    if mode == "group" and not group:
        return
    old = set(self.table.selection())
    checked = {str(m.number) for m in self.service.catalog if m.checked}
    match = {
        "all": lambda row: True,
        "none": lambda row: False,
        "group": lambda row: row in group,
        "invert": lambda row: row not in old,
        "checked": lambda row: row in checked,
        "unchecked": lambda row: row not in checked,
    }
    selected = [row for row in rows if match[mode](row)]
    self.table.selection_set(selected)
    if selected and self.table.focus() not in selected:
        self.table.focus(
            next((r for r in selected if r in self._thumbnail_buttons), selected[0])
            if self.layout.get() == "Thumbnails"
            else selected[0]
        )
    self.selection_changed()
    self._focus_catalog_results()
