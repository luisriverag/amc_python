"""Edit the lists of suggested values, and use them in text fields."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from tkinter import messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Any

from .gui_common import make_modal, suggestion_box
from .suggestion_lists import (
    LIST_NAMES,
    STANDARD_LIST,
    SuggestionList,
    catalog_values,
    clean_values,
    suggested_values,
    with_used_values,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_OPTIONS = {
    "use_catalog": "Use the values from the catalog",
    "auto_add": "Add new values when a movie is saved",
    "sort": "Sort the list",
    "auto_complete": "Finish values while typing",
}


def list_box(
    window: CatalogWindow, parent: tk.Misc, name: str | Callable[[], str], **options: Any
) -> ttk.Combobox:
    """Return a text field that offers a list. *name* can change, and can be empty."""

    def values() -> list[str]:
        key = name() if callable(name) else name
        if key not in LIST_NAMES:
            return []
        return suggested_values(window._preferences.suggestion_lists, window.service.catalog, key)

    def complete() -> None:
        if not box.winfo_exists():
            return
        typed = box.get()
        if not typed or box.index("insert") != len(typed) or box.selection_present():
            return
        found = next((v for v in values() if v.casefold().startswith(typed.casefold())), None)
        if found is not None and len(found) > len(typed):
            box.insert("end", found[len(typed) :])
            box.selection_range(len(typed), "end")
            box.icursor(len(typed))

    def typed(event: tk.Event) -> None:
        key = name() if callable(name) else name
        if (
            window._preferences.suggestion_lists.get(key).auto_complete
            and len(event.char or "") == 1
            and event.char.isprintable()
        ):
            # The field gets the character after this event.
            box.after_idle(complete)

    box = suggestion_box(parent, values, **options)
    box.bind("<KeyPress>", typed, add="+")
    return box


def note_used_values(window: CatalogWindow, used: Mapping[str, Iterable[object]]) -> None:
    """Add saved values to the lists that grow by themselves."""
    before = window._preferences.suggestion_lists
    after = with_used_values(
        before,
        {
            name: [str(value) for value in values if value not in (None, "")]
            for name, values in used.items()
            if name in LIST_NAMES
        },
    )
    if after != before:
        window._preferences = replace(window._preferences, suggestion_lists=after)
        window._save_preferences()


def edit_suggestion_lists(self: CatalogWindow) -> None:
    SuggestionEditor(self)


class SuggestionEditor:
    """The window that edits the values and options of each list."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.lists = window._preferences.suggestion_lists
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(self.say("Suggestion Lists"))
        dialog.transient(window.winfo_toplevel())
        self.names = {
            (f"{self.say('Extra')}: " if name.startswith("extra:") else "") + self.say(label): name
            for name, label in LIST_NAMES.items()
        }
        top = ttk.Frame(dialog, padding=(12, 12, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text=self.say("Field")).pack(side="left")
        self.field = ttk.Combobox(top, values=tuple(self.names), state="readonly", width=28)
        self.field.current(0)
        self.field.pack(side="left", padx=8)
        self.field.bind("<<ComboboxSelected>>", lambda _event: self.show())
        # The buttons stay visible when the window gets smaller.
        self._build_actions()
        self._build_options()
        self._build_values()
        self.show()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=self.field)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _build_actions(self) -> None:
        actions = ttk.Frame(self.dialog, padding=12)
        actions.pack(side="bottom", fill="x")
        ttk.Button(actions, text=self.say("Reset This List"), command=self.reset).pack(side="left")
        ttk.Button(actions, text=self.say("Save"), command=self.save).pack(side="right")
        ttk.Button(actions, text=self.say("Cancel"), command=self.dialog.destroy).pack(
            side="right", padx=4
        )

    def _build_options(self) -> None:
        group = ttk.LabelFrame(self.dialog, text=self.say("Options"), padding=6)
        group.pack(side="bottom", fill="x", padx=12)
        self.options = {name: tk.BooleanVar(self.dialog) for name in _OPTIONS}
        self.checks = {}
        for name, label in _OPTIONS.items():
            self.checks[name] = ttk.Checkbutton(
                group,
                text=self.say(label),
                variable=self.options[name],
                command=self.change_options,
            )
            self.checks[name].pack(anchor="w")
        ttk.Button(group, text=self.say("Use These Options for All Lists"), command=self.all).pack(
            anchor="w", pady=(6, 0)
        )

    def _build_values(self) -> None:
        frame = ttk.Frame(self.dialog, padding=(12, 4))
        frame.pack(fill="both", expand=True)
        buttons = ttk.Frame(frame)
        buttons.pack(side="right", fill="y", padx=(8, 0))
        self.buttons = []
        for text, command in (
            ("Add...", self.add),
            ("Rename...", self.rename),
            ("Remove", self.remove),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
            ("Add from Catalog", self.add_from_catalog),
        ):
            button = ttk.Button(buttons, text=self.say(text), command=command)
            button.pack(fill="x", pady=(0, 4))
            self.buttons.append(button)
        self.note = ttk.Label(frame, wraplength=420, justify="left")
        self.note.pack(side="bottom", anchor="w", pady=(4, 0))
        self.values = tk.Listbox(frame, selectmode="extended", exportselection=False, height=11)
        scroll = ttk.Scrollbar(frame, command=self.values.yview)
        self.values.configure(yscrollcommand=scroll.set, width=40)
        scroll.pack(side="right", fill="y")
        self.values.pack(side="left", fill="both", expand=True)
        self.values.bind("<Delete>", lambda _event: self.remove())
        self.values.bind("<F2>", lambda _event: self.rename())
        self.values.bind("<Double-Button-1>", lambda _event: self.rename())

    def name(self) -> str:
        return self.names[self.field.get()]

    def current(self) -> SuggestionList:
        return self.lists.get(self.name())

    def shown(self) -> list[str]:
        return suggested_values(self.lists, self.window.service.catalog, self.name())

    def show(self, select: Iterable[str] = ()) -> None:
        chosen, shown, wanted = self.current(), self.shown(), set(select)
        for name, option in self.options.items():
            option.set(getattr(chosen, name))
        self.values.delete(0, "end")
        self.values.insert("end", *shown)
        for index, value in enumerate(shown):
            if value in wanted:
                self.values.selection_set(index)
                self.values.see(index)
        fixed = chosen.use_catalog
        for button in self.buttons:
            button.state(["disabled" if fixed else "!disabled"])
        for button in self.buttons[3:5]:
            button.state(["disabled" if fixed or chosen.sort else "!disabled"])
        for name in ("auto_add", "sort"):
            self.checks[name].state(["disabled" if fixed else "!disabled"])
        self.note.configure(
            text=self.say(
                "These are the values that the catalog uses. Turn the first option off to edit"
                " your own list."
                if fixed
                else "This is your own list. Changing it does not change any movie."
            )
        )

    def picked(self) -> list[str]:
        return [self.values.get(index) for index in self.values.curselection()]

    def change(self, values: Iterable[str], select: Iterable[str] = ()) -> None:
        """Store other values for this list, or report why they are wrong."""
        try:
            changed = replace(self.current(), values=tuple(values))
            self.lists = self.lists.with_list(self.name(), changed)
        except ValueError as error:
            messagebox.showerror(self.say("Suggestion Lists"), str(error), parent=self.dialog)
            return
        self.show(select)

    def change_options(self) -> None:
        options = {name: value.get() for name, value in self.options.items()}
        changed = SuggestionList(self.current().values, **options)
        self.lists = self.lists.with_list(self.name(), changed)
        self.show()

    def _ask(self, title: str, start: str = "") -> str:
        text = simpledialog.askstring(
            self.say(title), self.say("Value"), initialvalue=start, parent=self.dialog
        )
        return " ".join((text or "").split())

    def add(self) -> None:
        if self.current().use_catalog:
            return
        if value := self._ask("Add"):
            self.change((*self.current().values, value), [value])

    def rename(self) -> None:
        picked = self.picked()
        if self.current().use_catalog or len(picked) != 1:
            return
        value = self._ask("Rename", picked[0])
        if value and value != picked[0]:
            values = self.current().values
            self.change((value if item == picked[0] else item for item in values), [value])

    def remove(self) -> None:
        picked = set(self.picked())
        if picked and not self.current().use_catalog:
            self.change(item for item in self.current().values if item not in picked)

    def move(self, step: int) -> None:
        picked, values = self.picked(), list(self.current().values)
        if len(picked) != 1:
            return
        index = values.index(picked[0])
        if 0 <= index + step < len(values):
            values.insert(index + step, values.pop(index))
            self.change(values, picked)

    def add_from_catalog(self) -> None:
        old = self.current().values
        found: list[str] = []
        for value in catalog_values(self.window.service.catalog, self.name()):
            try:
                found += clean_values([value])
            except ValueError:
                continue  # Too long for a list.
        self.change((*old, *found), set(found) - set(old))

    def all(self) -> None:
        self.lists = self.lists.with_options_for_all(self.current())
        self.note.configure(text=self.say("All lists now have these options."))

    def reset(self) -> None:
        self.lists = self.lists.with_list(self.name(), STANDARD_LIST)
        self.show()

    def save(self) -> None:
        self.window._preferences = replace(self.window._preferences, suggestion_lists=self.lists)
        self.window._save_preferences()
        self.dialog.destroy()
