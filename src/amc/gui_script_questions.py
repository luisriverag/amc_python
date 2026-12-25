"""The windows in which a running script asks something."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from collections.abc import Callable
from tkinter import ttk
from typing import TYPE_CHECKING

from .gui_common import make_modal
from .script_questions import Offer, ScriptMovieSkipped, page_address
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_ROW = 128
_TYPING_PAUSE = 1000  # Milliseconds after which typed letters start a new search.


class _Question:
    """A window over the Script Manager. It can leave out one movie or stop the run."""

    def __init__(self, window: CatalogWindow, parent: tk.Toplevel, title: str) -> None:
        self.window = window
        self.parent = parent
        self.skipped = False
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(local(window, title))
        self.dialog.transient(parent)
        self.dialog.columnconfigure(0, weight=1)
        self.actions = ttk.Frame(self.dialog, padding=(10, 6, 10, 10))
        self.actions.columnconfigure(1, weight=1)
        self.actions.grid(row=9, column=0, sticky="ew")
        self.right = ttk.Frame(self.actions)
        self.right.grid(row=0, column=2, sticky="e")

    def button(self, text: str, command: Callable[[], object], **options: str) -> ttk.Button:
        button = ttk.Button(self.right, text=local(self.window, text), command=command, **options)  # type: ignore[arg-type]
        button.pack(side="left", padx=(6, 0))
        return button

    def stop_buttons(self, several: bool, *, running: bool = True) -> None:
        """Add the ways out. With one movie, both would mean the same."""
        leave: Callable[[], object] = self.dialog.destroy
        if several:
            self.button("Skip This Movie", self.skip)
            leave = self.skip
        self.button("Stop the Run" if running else "Cancel", self.dialog.destroy)
        self.dialog.protocol("WM_DELETE_WINDOW", leave)
        self.dialog.bind("<Escape>", lambda _event: leave())

    def skip(self) -> None:
        self.skipped = True
        self.dialog.destroy()

    def text(self, row: int, content: str, height: int) -> tk.Text:
        """Add a text that can be read and copied, but not changed."""
        frame = ttk.Frame(self.dialog, padding=(10, 4))
        frame.grid(row=row, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        box = tk.Text(frame, width=64, height=height, wrap="word")
        box.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, command=box.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        box.configure(yscrollcommand=scroll.set)
        box.insert("1.0", content)
        box.configure(state="disabled")
        return box

    def wait(self, focus: tk.Widget) -> None:
        self.dialog.minsize(420, 160)
        make_modal(self.dialog, focus=focus)
        self.dialog.wait_window()
        if self.parent.winfo_exists():
            self.parent.grab_set()
        if self.skipped:
            raise ScriptMovieSkipped


class ScriptPicker(_Question):
    """Choose one entry of a list, as the PickTree and PickList windows do."""

    def __init__(
        self,
        window: CatalogWindow,
        parent: tk.Toplevel,
        title: str,
        message: str,
        labels: tuple[str, ...],
        *,
        default: int = 0,
        several: bool = False,
        running: bool = True,
    ) -> None:
        super().__init__(window, parent, title)
        self.offer = offer = labels if isinstance(labels, Offer) else Offer(labels)
        self.chosen: int | None = None
        self.typed, self.typed_at = "", 0
        if message:
            ttk.Label(self.dialog, text=message, wraplength=560, justify="left").grid(
                row=0, column=0, sticky="ew", padx=10, pady=(10, 2)
            )
        frame = ttk.Frame(self.dialog, padding=(10, 6, 10, 4))
        frame.grid(row=1, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.dialog.rowconfigure(1, weight=2)
        self.table = ttk.Treeview(
            frame,
            show="tree",
            selectmode="browse",
            height=min(12, max(4, len(offer) + len(offer.headings))),
            style="Catalog.Treeview",
        )
        self.table.column("#0", width=560)
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.fill()
        # The whole entry. Long texts do not fit in one row.
        self.details = self.text(2, "", 8 if offer.kind == "list" else 4)
        self.dialog.rowconfigure(2, weight=1)
        self.page: ttk.Button | None = None
        if offer.kind == "tree":
            self.page = ttk.Button(
                self.actions, text=local(window, "View Page"), command=self.view_page
            )
            self.page.grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.accept_button = self.button("OK", self.accept, default="active")
        if offer.more:
            self.button("Find More", lambda: self.finish(len(offer) - 1))
        self.stop_buttons(several, running=running)
        self.table.bind("<<TreeviewSelect>>", self.show)
        self.table.bind("<Double-1>", self.open_row)
        self.table.bind("<Return>", lambda _event: self.accept())
        self.table.bind("<Key>", self.type_ahead)
        start = str(default if 0 <= default < len(offer) - offer.more else 0)
        if self.table.exists(start):
            self.table.selection_set(start)
            self.table.focus(start)
            self.table.see(start)
        self.show()

    def fill(self) -> None:
        for number, (heading, members) in enumerate(self.offer.groups()):
            parent = ""
            if heading:
                parent = self.table.insert("", "end", iid=f"h{number}", text=heading, open=True)
            for index in members:
                label = self.offer[index]
                text = " ".join(label.split())
                short = text if len(text) <= _ROW else text[:_ROW] + " (…)"
                self.table.insert(parent, "end", iid=str(index), text=short)

    def index(self) -> int | None:
        rows = self.table.selection()
        return int(rows[0]) if rows and not rows[0].startswith("h") else None

    def show(self, _event: tk.Event | None = None) -> None:
        """Show the whole entry before it is accepted."""
        index, lines = self.index(), []
        address = ""
        if index is not None:
            address = self.offer.address(index)
            lines = [self.offer[index]]
            if heading := self.offer.heading(index):
                lines.append(f"{local(self.window, 'Group')}: {heading}")
            if address:
                lines.append(f"{local(self.window, 'Address')}: {address}")
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", "\n".join(lines))
        self.details.configure(state="disabled")
        self.accept_button.state(["disabled" if index is None else "!disabled"])
        if self.page is not None:
            self.page.state(["!disabled" if page_address(address) else "disabled"])

    def view_page(self) -> None:
        """Open the page of the entry in the browser. Only a web address is opened."""
        index = self.index()
        if index is not None and (address := page_address(self.offer.address(index))):
            webbrowser.open(address)

    def open_row(self, event: tk.Event) -> None:
        if not self.table.identify_row(event.y).startswith("h"):
            self.accept()

    def accept(self) -> None:
        index = self.index()
        if index is not None:
            self.finish(index)

    def finish(self, index: int) -> None:
        self.chosen = index
        self.dialog.destroy()

    def type_ahead(self, event: tk.Event) -> str | None:
        """Move to the next entry that starts with the typed letters."""
        if not event.char or not event.char.isprintable() or int(event.state) & 0x4:
            return None
        if event.time - self.typed_at > _TYPING_PAUSE:
            self.typed = ""
        if event.char == " " and not self.typed:
            return None
        self.typed, self.typed_at = self.typed + event.char.casefold(), event.time
        rows = [str(index) for _heading, members in self.offer.groups() for index in members]
        current = self.index()
        start = rows.index(str(current)) if current is not None else 0
        # The first letter goes to the next match. More letters can stay on this one.
        start += len(self.typed) == 1
        for row in (*rows[start:], *rows[:start]):
            if self.table.item(row, "text").casefold().startswith(self.typed):
                self.table.selection_set(row)
                self.table.focus(row)
                self.table.see(row)
                break
        return "break"

    def ask(self) -> int | None:
        """Return the position of the entry, or None to stop the run."""
        self.wait(self.table)
        return self.chosen


def _lines(text: str) -> int:
    """Estimate the rows that a text needs in the window."""
    return sum(len(line) // 60 + 1 for line in text.splitlines()) or 1


class ScriptInput(_Question):
    """Ask for one line of text."""

    def __init__(
        self,
        window: CatalogWindow,
        parent: tk.Toplevel,
        title: str,
        message: str,
        default: str,
        *,
        several: bool = False,
    ) -> None:
        super().__init__(window, parent, title)
        self.answer: str | None = None
        self.value = tk.StringVar(self.dialog, value=default)
        if _lines(message) > 6:
            self.text(0, message, min(14, _lines(message)))
            self.dialog.rowconfigure(0, weight=1)
        elif message:
            ttk.Label(self.dialog, text=message, wraplength=520, justify="left").grid(
                row=0, column=0, sticky="ew", padx=10, pady=(10, 2)
            )
        self.entry = ttk.Entry(self.dialog, textvariable=self.value, width=60)
        self.entry.grid(row=1, column=0, sticky="ew", padx=10, pady=6)
        self.entry.selection_range(0, "end")
        self.button("OK", self.accept, default="active")
        self.stop_buttons(several)

    def accept(self) -> None:
        self.answer = self.value.get()
        self.dialog.destroy()

    def ask(self) -> str | None:
        """Return the text, or None to stop the run."""
        self.wait(self.entry)
        return self.answer


class ScriptMessage(_Question):
    """Show a message of a script, or ask it as a question with Yes and No."""

    def __init__(
        self,
        window: CatalogWindow,
        parent: tk.Toplevel,
        title: str,
        message: str,
        *,
        question: bool = False,
        several: bool = False,
    ) -> None:
        super().__init__(window, parent, title)
        self.answer: bool | None = None
        self.text(0, message, min(16, max(2, _lines(message))))
        self.dialog.rowconfigure(0, weight=1)
        first = self.button("Yes" if question else "OK", self.yes, default="active")
        if question:
            self.button("No", self.no)
        self.first = first
        self.stop_buttons(several)

    def yes(self) -> None:
        self.answer = True
        self.dialog.destroy()

    def no(self) -> None:
        self.answer = False
        self.dialog.destroy()

    def ask(self) -> bool | None:
        """Return the answer, or None to stop the run."""
        self.wait(self.first)
        return self.answer
