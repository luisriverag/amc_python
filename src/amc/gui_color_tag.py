"""The button that chooses a color tag by its name and color."""

from __future__ import annotations

import functools
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from .presentation import COLOR_TAGS
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_SIZE = 14


class ColorTagButton(ttk.Menubutton):
    """Show the tag of *value*, which stays a number as text. An unknown number is kept."""

    def __init__(self, window: CatalogWindow, parent: tk.Misc, value: tk.StringVar) -> None:
        super().__init__(parent, compound="left", takefocus=True)
        self.window, self.value = window, value
        self.squares = [self._square(color) for _name, color in COLOR_TAGS]
        self.menu = tk.Menu(self, tearoff=False)
        for number, (name, _color) in enumerate(COLOR_TAGS):
            self.menu.add_command(
                label=local(window, name),
                image=self.squares[number],
                compound="left",
                command=functools.partial(self.choose, number),
            )
        self["menu"] = self.menu
        self._trace = value.trace_add("write", lambda *_event: self.show())
        self.bind("<Destroy>", self._stop)
        self.show()

    def _square(self, color: str) -> tk.PhotoImage:
        image = tk.PhotoImage(master=self, width=_SIZE, height=_SIZE)
        image.put("#687c8d", to=(0, 0, _SIZE, _SIZE))
        image.put(color or "#ffffff", to=(1, 1, _SIZE - 1, _SIZE - 1))
        return image

    def _stop(self, _event: tk.Event) -> None:
        if self._trace:
            self.value.trace_remove("write", self._trace)
            self._trace = ""

    def choose(self, number: int) -> None:
        # An empty tag and the number 0 mean the same, so keep what was there.
        if number or self.value.get().strip() not in {"", "0"}:
            self.value.set(str(number))

    def show(self) -> None:
        text = self.value.get().strip()
        number = int(text) if text.isascii() and text.isdecimal() else 0 if not text else -1
        if 0 <= number < len(COLOR_TAGS):
            self["text"] = f" {local(self.window, COLOR_TAGS[number][0])}"
            self["image"] = self.squares[number]
        else:
            self["text"], self["image"] = text, ""
