"""The base of every Preferences page, with helpers for common controls."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING, Any

from .desktop_options import DesktopOptions
from .preferences import GuiPreferences
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_CATALOG_TYPES = (("Catalogs", "*.amc *.json *.xml"), ("All files", "*"))


class Page:
    """One page of the window, with helpers for common controls."""

    title = ""

    def __init__(self, window: CatalogWindow, frame: ttk.Frame) -> None:
        self.window = window
        self.frame = frame
        self.preferences = window._preferences
        self.options: DesktopOptions = window._preferences.options
        self.build()

    def build(self) -> None:
        """Create the controls in self.frame."""
        raise NotImplementedError

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        """Return the preferences with the choices of this page, or raise ValueError."""
        raise NotImplementedError

    def say(self, text: str) -> str:
        return local(self.window, text)

    def heading(self, text: str) -> None:
        above = 14 if self.frame.winfo_children() else 0
        ttk.Label(self.frame, text=self.say(text), font="TkHeadingFont").pack(
            anchor="w", pady=(above, 4)
        )

    def note(self, text: str) -> ttk.Label:
        label = ttk.Label(self.frame, text=self.say(text), wraplength=540, justify="left")
        label.pack(anchor="w", pady=(4, 0))
        return label

    def row(self, label: str = "") -> ttk.Frame:
        """Return a line for controls, with a label before them."""
        line = ttk.Frame(self.frame)
        line.pack(fill="x", pady=2)
        if label:
            ttk.Label(line, text=self.say(label)).pack(side="left", padx=(0, 8))
        return line

    def check(self, label: str, value: bool) -> tk.BooleanVar:
        variable = tk.BooleanVar(self.frame, value=value)
        ttk.Checkbutton(self.frame, text=self.say(label), variable=variable).pack(
            anchor="w", pady=2
        )
        return variable

    def number(self, label: str, value: int, low: int, high: int) -> tk.StringVar:
        variable = tk.StringVar(self.frame, value=str(value))
        ttk.Spinbox(self.row(label), from_=low, to=high, textvariable=variable, width=8).pack(
            side="left"
        )
        return variable

    def choice(self, label: str, values: Mapping[str, str], value: str) -> Choice:
        box = Choice(self, self.row(label), values, value)
        box.pack(side="left")
        return box

    def file(self, line: ttk.Frame, value: str, ask: Callable[[], Any]) -> tk.StringVar:
        """Add a path field and a Browse button."""
        variable = tk.StringVar(self.frame, value=value)

        def browse() -> None:
            if chosen := ask():
                variable.set(str(chosen))

        entry = ttk.Entry(line, textvariable=variable)
        entry.pack(side="left", fill="x", expand=True)
        ttk.Button(line, text=self.say("Browse..."), command=browse).pack(side="left", padx=4)
        return variable

    def ask_catalog(self) -> str:
        return filedialog.askopenfilename(parent=self.frame, filetypes=_CATALOG_TYPES) or ""


class Choice(ttk.Combobox):
    """A list that shows translated labels and returns the stored value."""

    def __init__(self, page: Page, parent: ttk.Frame, values: Mapping[str, str], value: str):
        self.keys_shown = list(values)
        labels = [page.say(label) for label in values.values()]
        super().__init__(
            parent, values=labels, state="readonly", width=max(12, *(len(text) for text in labels))
        )
        self.choose(value)
        # Scrolling a page must not change the value under the pointer.
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(event, lambda _event: "break")

    def choose(self, value: str) -> None:
        self.current(self.keys_shown.index(value) if value in self.keys_shown else 0)

    def value(self) -> str:
        return self.keys_shown[self.current()]


def whole_number(text: str, low: int, high: int, message: str) -> int:
    """Read a whole number, or raise ValueError with the message."""
    try:
        number = int(text)
    except ValueError:
        raise ValueError(message) from None
    if not low <= number <= high:
        raise ValueError(message)
    return number
