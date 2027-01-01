"""The Loans window: movies, borrowers, and what each borrower has."""

from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from tkinter import font as tk_font
from tkinter import messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Any

from .gui_common import _SERVICE_ERRORS, loan_event_row, make_modal, show_context_help
from .gui_movie_table import track_rows
from .model import Movie
from .texts import local_error
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_MAX_ROWS = 2000
_EVERYONE = "everyone"
_COLUMNS = (("label", "Media label", 120), ("number", "#", 60), ("title", "Movie", 300))


def group_options(
    window: CatalogWindow,
    parent: tk.Misc,
    changed: Callable[[], None] | None = None,
    *,
    dropdown: bool = False,
) -> tuple[ttk.Frame, Callable[[], dict[str, bool]]]:
    """Return the two check boxes for grouped loans, and a function that reads them."""
    preferences = window._preferences
    frame = ttk.Frame(parent)
    label = tk.BooleanVar(frame, value=preferences.loan_same_label)
    number = tk.BooleanVar(frame, value=preferences.loan_same_number)
    choices = (
        ("Include movies with the same media label", label),
        ("Include movies with the same original number", number),
    )
    if dropdown:
        button = ttk.Menubutton(frame, text=local(window, "Options"), width=-3)
        menu = tk.Menu(button, tearoff=False)
        for text, variable in reversed(choices):
            menu.add_checkbutton(label=local(window, text), variable=variable)
        button.configure(menu=menu)
        button.pack()
    else:
        for text, variable in choices:
            ttk.Checkbutton(
                frame,
                text=local(window, text),
                variable=variable,
                command=changed or (lambda: None),
            ).pack(anchor="w")

    def read() -> dict[str, bool]:
        return {"include_media_label": label.get(), "include_native_number": number.get()}

    return frame, read


def remember_options(window: CatalogWindow, options: dict[str, bool]) -> None:
    """Use the same choices for the next loan or return."""
    updated = replace(
        window._preferences,
        loan_same_label=options["include_media_label"],
        loan_same_number=options["include_native_number"],
    )
    if updated != window._preferences:
        window._preferences = updated
        window._save_preferences()


class LoanManager:
    """Lend and return movies, and edit the list of borrowers."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.service = window.service
        self.dialog = tk.Toplevel(window)
        self.dialog.title(local(window, "Loans"))
        self.dialog.transient(window.winfo_toplevel())
        self.dialog.geometry("860x620")
        self.dialog.minsize(640, 480)
        self.find = tk.StringVar(self.dialog)
        self._sorting: dict[ttk.Treeview, tuple[str, bool]] = {}
        self.toolbar = ttk.Frame(self.dialog)
        if window.classic:
            self.toolbar.pack(fill="x", padx=4, pady=2)
            self._classic_tools()
        self._build_footer()
        panes = ttk.Panedwindow(self.dialog, orient="vertical")
        panes.pack(fill="both", expand=True, padx=8, pady=8)
        self._build_movies(panes)
        lower = ttk.Panedwindow(panes, orient="horizontal")
        panes.add(lower, weight=1)
        self._build_borrowers(lower)
        self._build_lent(lower)
        self.panes = panes
        self.history: ttk.Treeview | None = None
        self.history_frame: ttk.LabelFrame
        self._context(self.movies, self.out_button, self.holder_button)
        self._context(self.names, self.add_button, self.delete_button, self.history_button)
        self._context(self.lent, self.in_button, self.history_button)
        self.refresh()
        chosen = [str(movie.number) for movie in window.selected_movies()]
        present = [row for row in chosen if self.movies.exists(row)]
        if present:
            self.movies.selection_set(present)
            self.movies.see(present[0])
        self.find.trace_add("write", lambda *_args: self.fill_movies())
        self.dialog.bind("<Control-f>", self.focus_find)
        self.dialog.bind(
            "<Command-f>"
            if self.dialog.tk.call("tk", "windowingsystem") == "aqua"
            else "<Control-F>",
            self.focus_find,
        )
        self.dialog.bind("<F3>", self.find_next)
        self.dialog.bind("<Shift-F3>", lambda e: self.find_next(e, -1))
        self.find_entry.bind("<Return>", self.find_next)
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())
        make_modal(self.dialog, focus=self.find_entry)

    def _context(self, table: ttk.Treeview, *buttons: ttk.Button) -> None:
        menu = tk.Menu(table, tearoff=False)
        for button in buttons:
            menu.add_command(label=button.cget("text"), command=button.invoke)

        def popup(event: tk.Event) -> str:
            if event.keysym == "F10":
                x, y = table.winfo_rootx(), table.winfo_rooty()
                if table.focus() and (box := table.bbox(table.focus())):
                    y += box[1] + box[3]
            else:
                row = table.identify_row(event.y)
                if not row:
                    return "break"
                if row not in table.selection():
                    table.selection_set(row)
                table.focus(row)
                table.focus_set()
                x, y = event.x_root, event.y_root
            self.update_buttons()
            for index, control in enumerate(buttons):
                menu.entryconfigure(
                    index, state="disabled" if control.instate(["disabled"]) else "normal"
                )
            try:
                menu.tk_popup(x, y)
            finally:
                menu.grab_release()
                if self.dialog.winfo_exists():
                    self.dialog.grab_set()
            return "break"

        table.bind("<Shift-F10>", popup)
        table.bind("<Button-2>" if sys.platform == "darwin" else "<Button-3>", popup)

    def toggle_history(self) -> None:
        if self.history is not None:
            self._sorting.pop(self.history, None)
            self.history_frame.destroy()
            self.history = None
            return
        self.history_frame = ttk.LabelFrame(
            self.panes, text=local(self.window, "Loan history"), padding=4
        )
        self.panes.add(self.history_frame, weight=1)
        self.history = self._table(
            self.history_frame,
            (
                ("date", "Date and time", 244),
                ("action", "Action", 105),
                ("number", "#", 55),
                ("title", "Movie", 210),
                ("borrower", "Borrower", 150),
            ),
            selectmode="browse",
            height=4,
        )
        self.fill_history()

    def fill_history(self) -> None:
        if self.history is None:
            return
        self.history.delete(*self.history.get_children())
        try:
            events = self.service.loan_history()
        except (TypeError, ValueError) as error:
            messagebox.showerror(
                local(self.window, "Could not read loan history"),
                local_error(self.window, error),
                parent=self.dialog,
            )
            return
        name = self.borrower().casefold()
        for event in reversed(events):
            if name and name != event.borrower.casefold():
                continue
            when, action, *details = loan_event_row(event)
            self.history.insert("", "end", values=(when, local(self.window, str(action)), *details))
        self._apply_sort(self.history)

    def focus_find(self, event: tk.Event) -> str:
        self.find_entry.focus_set()
        self.find_entry.selection_range(0, tk.END)
        return "break"

    def find_next(self, event: tk.Event | None = None, step: int = 1) -> str:
        rows = self.movies.get_children()
        if rows:
            selected = self.movies.selection()
            active = self.movies.focus()
            if active not in selected:
                active = selected[0] if selected else ""
            index = rows.index(active) + step if active in rows else (0 if step > 0 else -1)
            row = rows[index % len(rows)]
            self.movies.focus(row)
            self.movies.selection_set(row)
            self.movies.see(row)
        else:
            self.dialog.bell()
        return "break"

    def _classic_tools(self) -> None:
        from .gui_layout import _wrap_toolbar

        bar = self.toolbar
        self.add_button = self._button(bar, "Add...", self.add_borrower)
        self.delete_button = self._button(bar, "Delete", self.delete_borrower)
        self.in_button = self._button(bar, "Check In", self.check_in)
        self.out_button = self._button(bar, "Check Out", self.check_out)
        options, self.options = group_options(self.window, bar, dropdown=True)
        self.find_entry = ttk.Entry(bar, textvariable=self.find, width=16)
        find = self._button(bar, "Find Next", lambda: self.find_next())
        self.holder_button = self._button(bar, "Show Borrower", self.show_borrower)
        _wrap_toolbar(
            bar,
            [
                self.add_button,
                self.delete_button,
                ttk.Separator(bar, orient="vertical"),
                self.in_button,
                self.out_button,
                options,
                ttk.Separator(bar, orient="vertical"),
                self.find_entry,
                find,
                self.holder_button,
            ],
        )
        for key, command in (
            ("Alt-Insert", self.add_button),
            ("Alt-Delete", self.delete_button),
            ("Control-i", self.in_button),
            ("Control-o", self.out_button),
            ("Control-g", self.holder_button),
        ):
            self.dialog.bind(f"<{key}>", lambda event, button=command: button.invoke())  # type: ignore[misc]

    def _build_footer(self) -> None:
        footer = ttk.Frame(self.dialog, padding=(8, 0, 8, 8))
        footer.pack(side="bottom", fill="x")
        if not self.window.classic:
            options, self.options = group_options(self.window, footer)
            options.pack(side="left")
        ttk.Button(footer, text=local(self.window, "Close"), command=self.dialog.destroy).pack(
            side="right", anchor="s"
        )
        self._button(footer, "Help", lambda: show_context_help(self.dialog, "Loans"))
        self.status = ttk.Label(footer, wraplength=300)
        self.status.pack(side="right", padx=12, anchor="s")

    def _table(
        self, parent: tk.Misc, columns: tuple[tuple[str, str, int], ...], **options: Any
    ) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        table = ttk.Treeview(
            frame, columns=[name for name, _, _ in columns], show="headings", **options
        )
        track_rows(table, self.window)
        heading_font = tk_font.nametofont("TkHeadingFont", root=table)
        for name, label, width in columns:
            table.heading(
                name,
                text=local(self.window, label),
                command=lambda name=name: self.sort(table, name),  # type: ignore[misc]
            )
            anchor: Any = "e" if name in {"number", "count"} else "w"
            width = max(width, heading_font.measure(f" {local(self.window, label)} ") + 8)
            table.column(name, width=width, anchor=anchor, stretch=name in {"title", "name"})
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def _button(self, parent: tk.Misc, text: str, command: Callable[[], object]) -> ttk.Button:
        button = ttk.Button(parent, text=local(self.window, text), command=command)
        if parent is self.toolbar:
            button.configure(width=-3)
        else:
            button.pack(side="left", padx=(0, 4))
        return button

    def _build_movies(self, panes: ttk.Panedwindow) -> None:
        frame = ttk.LabelFrame(panes, text=local(self.window, "Movies"), padding=6)
        panes.add(frame, weight=1)
        bar = ttk.Frame(frame)
        bar.pack(side="bottom", fill="x", pady=(6, 0))
        if not self.window.classic:
            self.out_button = self._button(bar, "Check Out", self.check_out)
            self.holder_button = self._button(bar, "Show Borrower", self.show_borrower)
        self.shown = ttk.Label(bar)
        self.shown.pack(side="right")
        if not self.window.classic:
            search = ttk.Frame(frame)
            search.pack(side="top", fill="x", pady=(0, 6))
            ttk.Label(search, text=local(self.window, "Find")).pack(side="left", padx=(0, 6))
            self.find_entry = ttk.Entry(search, textvariable=self.find)
            self.find_entry.pack(side="left", fill="x", expand=True)
            self._button(search, "Find Next", lambda: self.find_next())
        self.movies = self._table(
            frame, (*_COLUMNS, ("borrower", "Borrower", 160)), selectmode="extended", height=8
        )
        self.movies.bind("<<TreeviewSelect>>", lambda _event: self.update_buttons())

    def _build_borrowers(self, panes: ttk.Panedwindow) -> None:
        frame = ttk.LabelFrame(panes, text=local(self.window, "Borrowers"), padding=6)
        panes.add(frame, weight=1)
        if not self.window.classic:
            bar = ttk.Frame(frame)
            bar.pack(side="bottom", fill="x", pady=(6, 0))
            self.add_button = self._button(bar, "Add...", self.add_borrower)
            self.delete_button = self._button(bar, "Delete", self.delete_borrower)
        self.names = self._table(
            frame,
            (("name", "Name", 150), ("count", "Movies", 60)),
            selectmode="browse",
            height=6,
        )
        self.names.bind("<<TreeviewSelect>>", lambda _event: self.fill_lent())

    def _build_lent(self, panes: ttk.Panedwindow) -> None:
        self.lent_frame = ttk.LabelFrame(panes, text=local(self.window, "On loan"), padding=6)
        panes.add(self.lent_frame, weight=2)
        bar = ttk.Frame(self.lent_frame)
        bar.pack(side="bottom", fill="x", pady=(6, 0))
        if not self.window.classic:
            self.in_button = self._button(bar, "Check In", self.check_in)
        self.history_button = self._button(bar, "Loan history", self.toggle_history)
        self.lent = self._table(self.lent_frame, _COLUMNS, selectmode="extended", height=6)
        self.lent.bind("<<TreeviewSelect>>", lambda _event: self.update_buttons())

    def sort(self, table: ttk.Treeview, column: str) -> None:
        """Sort by a heading. A second click reverses the order."""
        previous, reverse = self._sorting.get(table, ("", False))
        self._sorting[table] = (column, column == previous and not reverse)
        self._apply_sort(table)

    def _apply_sort(self, table: ttk.Treeview) -> None:
        if table not in self._sorting:
            return
        column, reverse = self._sorting[table]

        def key(row: str) -> tuple[int, int, str]:
            text = str(table.set(row, column))
            number = int(text) if column in {"number", "count"} and text.isdecimal() else 0
            return (row != _EVERYONE) != reverse, number, text.casefold()

        for index, row in enumerate(sorted(table.get_children(), key=key, reverse=reverse)):
            table.move(row, "", index)

    @staticmethod
    def _row(movie: Movie) -> tuple[object, ...]:
        return movie.media_label, movie.number, shown_title(movie)

    def refresh(self, borrower: str | None = None) -> None:
        """Read everything again. Keep the borrower, or choose another one."""
        current = self.borrower() if borrower is None else borrower
        self.fill_movies()
        self._names = dict(self.service.borrower_counts())
        self.names.delete(*self.names.get_children())
        total = sum(self._names.values())
        self.names.insert("", "end", _EVERYONE, values=(local(self.window, "Everyone"), total))
        self._rows: dict[str, str] = {}
        for index, (name, count) in enumerate(self._names.items()):
            self._rows[f"name-{index}"] = name
            self.names.insert("", "end", f"name-{index}", values=(name, count))
        self._apply_sort(self.names)
        row = next(
            (key for key, name in self._rows.items() if name.casefold() == current.casefold()),
            _EVERYONE,
        )
        self.names.selection_set(row)
        self.names.see(row)
        self.fill_lent()

    def fill_movies(self) -> None:
        """List the movies that match the Find box. Keep the selection where possible."""
        wanted = self.find.get().strip().casefold()
        selected = self.movies.selection()
        matching = [
            movie
            for movie in self.service.catalog
            if not wanted
            or wanted in shown_title(movie).casefold()
            or wanted in movie.media_label.casefold()
            or wanted == str(movie.number)
        ]
        self.movies.delete(*self.movies.get_children())
        for movie in matching[:_MAX_ROWS]:
            self.movies.insert(
                "", "end", str(movie.number), values=(*self._row(movie), movie.borrower)
            )
        self._apply_sort(self.movies)
        self.movies.selection_set([row for row in selected if self.movies.exists(row)])
        message = "{shown} of {total} movies"
        if len(matching) > _MAX_ROWS:
            message = "{shown} of {total} movies. Use Find to see the others."
        self.shown.configure(
            text=local(self.window, message).format(
                shown=min(len(matching), _MAX_ROWS), total=len(matching)
            )
        )
        self.update_buttons()

    def fill_lent(self) -> None:
        name = self.borrower()
        selected = self.lent.selection()
        self.lent.delete(*self.lent.get_children())
        for movie in self.service.movies_lent_to(name):
            self.lent.insert("", "end", str(movie.number), values=self._row(movie))
        self._apply_sort(self.lent)
        self.lent.selection_set([row for row in selected if self.lent.exists(row)])
        self.fill_history()
        title = local(self.window, "On loan")
        self.lent_frame.configure(text=f"{title}: {name}" if name else title)
        self.update_buttons()

    def borrower(self) -> str:
        """Return the selected borrower, or nothing for everyone."""
        rows = self.names.selection() if hasattr(self, "_rows") else ()
        return self._rows.get(rows[0], "") if rows else ""

    def update_buttons(self) -> None:
        if not hasattr(self, "_rows"):
            return
        name = self.borrower()
        writable = self.service.is_writable
        self.add_button.configure(state="normal" if writable else "disabled")
        chosen = self.movies.selection()
        lent = len(chosen) == 1 and bool(self.movies.set(chosen[0], "borrower"))
        for button, enabled in (
            (self.out_button, writable and bool(chosen) and bool(name)),
            (self.holder_button, lent),
            (self.delete_button, writable and bool(name)),
            (self.in_button, writable and bool(self.lent.selection())),
        ):
            button.configure(state="normal" if enabled else "disabled")

    def _change(self, title: str, action: Callable[[], Any], borrower: str | None = None) -> Any:
        """Run one change, show its error, and update both windows."""
        try:
            result = action()
        except _SERVICE_ERRORS as error:
            message = error.args[0] if isinstance(error, KeyError) and error.args else error
            messagebox.showerror(local(self.window, title), str(message), parent=self.dialog)
            return None
        self.refresh(borrower)
        self.window.refresh()
        return result

    def _say(self, message: str, **values: object) -> None:
        self.status.configure(text=local(self.window, message).format(**values))

    def check_out(self) -> None:
        name, options = self.borrower(), self.options()
        numbers = [int(row) for row in self.movies.selection()]
        if not name or not numbers:
            return
        remember_options(self.window, options)
        loaned = self._change(
            "Could not check out movie",
            lambda: self.service.check_out_many(numbers, name, **options),
        )
        if loaned is not None:
            self._say("{count} movies checked out to {name}.", count=len(loaned), name=name)

    def check_in(self) -> None:
        numbers, options = [int(row) for row in self.lent.selection()], self.options()
        if not numbers:
            return
        remember_options(self.window, options)
        returned = self._change(
            "Could not check in movie", lambda: self.service.check_in_many(numbers, **options)
        )
        if returned is not None:
            self._say("{count} movies checked in.", count=len(returned))
            if self.window.classic:
                remaining = self.lent.get_children()
                if remaining:
                    self.lent.selection_set(remaining[0])
                    self.lent.focus(remaining[0])
                    self.lent.focus_set()
                else:
                    self.movies.focus_set()

    def show_borrower(self) -> None:
        """Select the person who has the selected movie."""
        rows = self.movies.selection()
        if len(rows) != 1:
            return
        holder = self.service.catalog.get(int(rows[0])).borrower.strip().casefold()
        for row, name in self._rows.items():
            if holder and name.casefold() == holder:
                self.names.selection_set(row)
                self.names.see(row)
                self.fill_lent()

    def add_borrower(self) -> None:
        name = simpledialog.askstring(
            local(self.window, "New borrower"),
            local(self.window, "Enter a name"),
            parent=self.dialog,
        )
        if name is None:
            return
        self._change(
            "Could not add borrower", lambda: self.service.add_borrower(name), name.strip()
        )

    def delete_borrower(self) -> None:
        name = self.borrower()
        if not name:
            return
        count = self._names[name]
        question = "Delete {name} from the borrowers?"
        if count:
            question = "Delete {name} from the borrowers and check in the {count} movies on loan?"
        if not messagebox.askokcancel(
            local(self.window, "Delete borrower"),
            local(self.window, question).format(name=name, count=count),
            parent=self.dialog,
            default="cancel",
        ):
            return
        self._change(
            "Could not delete borrower",
            lambda: self.service.remove_borrower(name, return_movies=True),
            "",
        )


def manage_loans(self: CatalogWindow) -> None:
    """Open the Loans window."""
    try:
        self.service.borrower_counts()
    except (TypeError, ValueError) as error:
        messagebox.showerror(local(self, "Loans"), local_error(self, error), parent=self)
        return
    LoanManager(self)
