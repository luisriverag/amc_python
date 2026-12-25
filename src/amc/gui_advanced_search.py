"""The Advanced Search window, and the filter that it sets."""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Iterable
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .advanced_search import Search, compile_search, expression_fields
from .expression_help import (
    EXAMPLES,
    FUNCTIONS,
    OPERATORS,
    field_label,
    insertion_point,
)
from .expression_tokens import SearchError
from .gui_common import make_modal
from .model import Movie
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _compiled(self: CatalogWindow, expression: str) -> Search | None:
    """Read an expression for the open catalog. Empty text searches nothing."""
    if not expression.strip():
        return None
    service = self.service
    return compile_search(
        expression, service.catalog.metadata, catalog_name=service.path.stem if service.path else ""
    )


def error_text(self: tk.Misc, error: ValueError) -> str:
    say = functools.partial(local, self)
    return error.text(say) if isinstance(error, SearchError) else str(error)


def _advanced_matches(self: CatalogWindow, movies: list[Movie]) -> list[Movie]:
    """Return the movies that match the active expression."""
    search = self._advanced_predicate
    if search is None:
        return movies
    if not isinstance(search, Search):  # A report shows its own choice of movies.
        return [movie for movie in movies if search(movie)]
    try:
        # Favorites, loans and custom fields are in the metadata, which changes with each edit.
        if search.metadata is not self.service.catalog.metadata:
            search = self._advanced_predicate = _compiled(self, search.expression)
            assert search is not None
        return search.filter(movies)
    except ValueError as error:
        # Do not run it again at each refresh.
        self._advanced_search = ""
        self._advanced_predicate = None
        messagebox.showerror(local(self, "Advanced Search"), error_text(self, error), parent=self)
        return movies


def open_advanced_search(self: CatalogWindow) -> None:
    AdvancedSearchDialog(self)


class AdvancedSearchDialog:
    """Write an expression with the help of lists. The window checks it while people type."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title("Advanced Search")
        dialog.transient(window.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Search expression").pack(anchor="w")
        self.expression = tk.StringVar(dialog, value=window._advanced_search)
        self.entry = ttk.Entry(body, textvariable=self.expression, width=76)
        self.entry.pack(fill="x", pady=(4, 4))
        self.message = tk.StringVar(dialog)
        ttk.Label(
            body, textvariable=self.message, wraplength=620, justify="left", anchor="nw"
        ).pack(fill="x")
        self._add_pickers(body)
        self._add_examples(body)
        self._add_actions(body)
        self.expression.trace_add("write", self._check)
        self._check()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.entry.bind("<Return>", lambda _event: self.apply())
        make_modal(dialog, focus=self.entry)
        self.entry.icursor("end")

    def _say(self, text: str) -> str:
        return local(self.window, text)

    def _add_pickers(self, body: ttk.Frame) -> None:
        frame = ttk.Frame(body)
        frame.pack(fill="x", pady=(8, 2))
        fields = [
            (field_label(item.label, item.group, self._say), item.tag, "")
            for item in expression_fields(self.window.service.catalog.metadata)
        ]
        operators = [
            (self._say(item.label), item.text, item.example) for item in (*OPERATORS, *FUNCTIONS)
        ]
        self._add_picker(frame, "Insert field", fields)
        self._add_picker(frame, "Insert operator", operators)
        self.example = tk.StringVar(body)
        ttk.Label(body, textvariable=self.example, wraplength=620).pack(anchor="w")

    def _add_picker(
        self, frame: ttk.Frame, caption: str, choices: Iterable[tuple[str, str, str]]
    ) -> None:
        """Add a list that puts text at the cursor. Its caption stays in view."""
        found = {f"{name}   {text.strip()}": (text, example) for name, text, example in choices}
        picker = ttk.Combobox(frame, values=list(found), state="readonly", width=36, height=20)

        def insert(_event: tk.Event) -> None:
            text, example = found[picker.get()]
            picker.set(self._say(caption))
            picker.selection_clear()
            self.insert(text)
            self.example.set(f"{self._say('Example:')} {example}" if example else "")

        picker.set(self._say(caption))
        picker.bind("<<ComboboxSelected>>", insert)
        picker.pack(side="left", expand=True, fill="x", padx=(0, 4))

    def _add_examples(self, body: ttk.Frame) -> None:
        ttk.Label(body, text="Examples. Double-click one to insert it.").pack(
            anchor="w", pady=(8, 2)
        )
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        table = self.table = ttk.Treeview(
            frame, columns=("text", "meaning"), show="headings", height=7
        )
        table.heading("text", text=self._say("Search expression"), anchor="w")
        table.heading("meaning", text=self._say("Meaning"), anchor="w")
        table.column("text", width=395)
        table.column("meaning", width=295)
        for index, (expression, meaning) in enumerate(EXAMPLES):
            table.insert("", "end", iid=str(index), values=(expression, self._say(meaning)))
        scroll = ttk.Scrollbar(frame, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        table.bind("<Double-1>", self._use_example)
        table.bind("<Return>", self._use_example)

    def _use_example(self, _event: tk.Event) -> str:
        if chosen := self.table.selection():
            self.insert(EXAMPLES[int(chosen[0])][0])
        return "break"

    def _add_actions(self, body: ttk.Frame) -> None:
        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Apply", command=self.apply).pack(side="right")
        ttk.Button(actions, text="Cancel", command=self.dialog.destroy).pack(side="right", padx=4)

    def insert(self, text: str) -> None:
        """Put text at the cursor, and the cursor inside its brackets or quotes."""
        entry = self.entry
        start = entry.index("insert")
        whole = any(text == expression for expression, _meaning in EXAMPLES)
        entry.insert(start, text)
        entry.focus_set()
        entry.selection_clear()
        entry.icursor(start + (len(text) if whole else insertion_point(text)))
        entry.xview_moveto(0) if entry.index("insert") < 70 else entry.xview("insert")

    def _check(self, *_args: str) -> None:
        text = self.expression.get()
        if not text.strip():
            self.message.set(self._say("An empty expression shows every movie."))
            return
        try:
            _compiled(self.window, text)
        except ValueError as error:
            self.message.set(error_text(self.window, error))
        else:
            self.message.set(self._say("The expression is correct."))

    def apply(self) -> None:
        window = self.window
        text = self.expression.get().strip()
        try:
            search = _compiled(window, text)
        except ValueError as error:
            self.message.set(error_text(window, error))
            self.entry.focus_set()
            if isinstance(error, SearchError) and error.start is not None:
                skipped = len(self.expression.get()) - len(self.expression.get().lstrip())
                self.entry.selection_range(error.start + skipped, error.end + skipped)
                self.entry.icursor(error.start + skipped)
            return
        window._advanced_search = text
        window._advanced_predicate = search
        self.dialog.destroy()
        window.refresh()
        window._focus_catalog_results()
