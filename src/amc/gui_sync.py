"""The windows that synchronize two copies of a catalog."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Any, TypeVar

from .dialog_keys import ask_before_close
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .import_notes import ImportNote, short
from .model import Movie
from .sync import SyncError, SyncReview, prepare_copies
from .sync_records import describe
from .sync_review import Difference, Suggestion
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow
    from .sync_build import Outcome

_Result = TypeVar("_Result")
# A longer list makes the table slow. The filters reach every row.
MAX_ROWS = 2000
TITLE = "Three-Way Sync"
STATUS_LABELS = {
    "Conflict": "Changed in both",
    "Deletion conflict": "Deletion conflict",
    "Local": "Changed in this copy",
    "Incoming": "Changed in other copy",
    "Combine": "Can be combined",
    "New locally": "New in this copy",
    "New in incoming": "New in other copy",
    "Deleted locally": "Deleted in this copy",
    "Deleted in incoming": "Deleted in other copy",
}
STATUS_HELP = {
    "Conflict": "Both copies changed this value in different ways. Choose one of them.",
    "Deletion conflict": "One copy does not have this movie any more, but the movie changed in "
    "the other copy or is on loan. Keep it in both copies, or delete it in both.",
    "Local": "Only this copy changed the value.",
    "Incoming": "Only the other copy changed the value.",
    "Combine": "Both copies have changes that fit together.",
    "New locally": "This movie is new here. Copying it keeps its persistent ID.",
    "New in incoming": "This movie is new in the other copy. Copying it keeps its persistent ID.",
    "Deleted locally": "This copy deleted the movie. The other copy did not change it.",
    "Deleted in incoming": "The other copy deleted the movie. This copy did not change it.",
}
CHOICE_LABELS = {
    "Local": "This copy",
    "Incoming": "Other copy",
    "Both": "Combine",
    "Keep": "Keep",
    "Copy": "Copy",
    "Delete": "Delete",
}
# Each button and the choices that it can make. The first one that fits a row counts.
BUTTONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Use This Copy", ("Local",)),
    ("Use Other Copy", ("Incoming",)),
    ("Combine", ("Both",)),
    ("Keep or Copy Movie", ("Keep", "Copy")),
    ("Delete in Both", ("Delete",)),
    ("No Choice", ()),
)
_COLUMNS = (
    ("choice", "Choice", 90),
    ("status", "Status", 165),
    ("movie", "Movie", 150),
    ("left", "This no.", 60),
    ("right", "Other no.", 65),
    ("field", "Field", 105),
    ("base", "Common copy", 105),
    ("current", "This copy", 105),
    ("incoming", "Other copy", 105),
)


def say_note(owner: tk.Misc, item: ImportNote | str) -> str:
    """Show a note in the language of the program. Field names in it are translated too."""
    if isinstance(item, str):
        return item
    values = {
        name: local(owner, value) if name == "field" else value for name, value in item.values
    }
    return local(owner, item.text).format(**values)


def error_text(owner: tk.Misc, error: Exception) -> str:
    if isinstance(error, SyncError):
        return "\n\n".join(say_note(owner, item) for item in error.notes)
    if isinstance(error, KeyError) and error.args:
        return str(error.args[0])
    return str(error)


def run_work(parent: tk.Misc, text: str, work: Callable[[], _Result]) -> _Result:
    """Do slow work in the background, and wait for it. A sync cannot be stopped halfway."""
    dialog = tk.Toplevel(parent)
    dialog.title(local(parent, TITLE))
    dialog.transient(parent.winfo_toplevel())
    ttk.Label(dialog, text=local(parent, text), padding=(24, 16, 24, 8)).pack()
    bar = ttk.Progressbar(dialog, mode="indeterminate", length=260)
    bar.pack(padx=24, pady=(0, 18))
    bar.start(20)
    dialog.protocol("WM_DELETE_WINDOW", lambda: None)
    dialog.bind("<Escape>", lambda _event: "break")
    answers: SimpleQueue[tuple[_Result | None, BaseException | None]] = SimpleQueue()

    def run() -> None:
        try:
            answers.put((work(), None))
        except BaseException as error:
            answers.put((None, error))

    thread = Thread(target=run)
    found: list[tuple[_Result | None, BaseException | None]] = []

    def poll() -> None:
        try:
            found.append(answers.get_nowait())
        except Empty:
            dialog.after(40, poll)
        else:
            bar.stop()
            dialog.destroy()

    make_modal(dialog)
    thread.start()
    poll()
    if not found:
        dialog.wait_window()
    thread.join()
    result, error = found[0] if found else answers.get()
    if error is not None:
        raise error
    return result  # type: ignore[return-value]


class SyncStart:
    """Choose the other copy and the common copy, or make them."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.dialog = tk.Toplevel(window)
        self.dialog.title(local(window, TITLE))
        self.dialog.transient(window.winfo_toplevel())
        self.dialog.resizable(True, False)
        frame = ttk.Frame(self.dialog, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(
            frame,
            text=local(
                window,
                "A sync compares two copies of a catalog, such as on a desktop and a laptop, with "
                "the common copy. That is the catalog as it was after the last sync.",
            ),
            wraplength=620,
            justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        ttk.Label(frame, text=local(window, "This copy:")).grid(row=1, column=0, sticky="w")
        ttk.Label(frame, text=str(window.service.path), wraplength=480).grid(
            row=1, column=1, columnspan=2, sticky="w", padx=6, pady=3
        )
        self.other = self._file(frame, 2, "Other copy:", "Choose the other working catalog")
        self.common = self._file(frame, 3, "Common copy:", "Choose the unchanged common base")
        ttk.Label(
            frame,
            text=local(
                window,
                "The first time, use Prepare Copies. It gives every movie a persistent ID and "
                "makes the files. Catalogs that were copied without these IDs can only be paired "
                "by hand.",
            ),
            wraplength=620,
            justify="left",
        ).grid(row=4, column=0, columnspan=3, sticky="w", pady=(10, 0))
        footer = ttk.Frame(self.dialog, padding=(12, 0, 12, 12))
        footer.pack(fill="x")
        ttk.Button(footer, text=local(window, "Prepare Copies..."), command=self.prepare).pack(
            side="left"
        )
        ttk.Button(footer, text=local(window, "Close"), command=self.dialog.destroy).pack(
            side="right"
        )
        ttk.Button(
            footer, text=local(window, "Compare"), command=self.compare, default="active"
        ).pack(side="right", padx=6)
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())
        make_modal(self.dialog, focus=self.first_entry)

    def _file(self, frame: ttk.Frame, row: int, label: str, prompt: str) -> tk.StringVar:
        value = tk.StringVar(self.dialog)
        ttk.Label(frame, text=local(self.window, label)).grid(row=row, column=0, sticky="w")
        entry = ttk.Entry(frame, textvariable=value, width=60)
        entry.grid(row=row, column=1, sticky="ew", padx=6, pady=3)
        if row == 2:
            self.first_entry = entry

        def browse() -> None:
            path = pick(
                self.window,
                "catalogs",
                filedialog.askopenfilename,
                parent=self.dialog,
                title=local(self.window, prompt),
                filetypes=[(local(self.window, "Catalogs"), "*.amc *.json")],
            )
            if path:
                value.set(path)

        ttk.Button(frame, text=local(self.window, "Browse..."), command=browse).grid(
            row=row, column=2
        )
        return value

    def prepare(self) -> None:
        """Make the common copy and the second working copy from the open catalog."""
        paths = []
        suffix = self.window.service.path.suffix
        for prompt, name in (
            ("Save the common copy as", "common"),
            ("Save the second working copy as", "copy"),
        ):
            path = pick(
                self.window,
                "catalogs",
                filedialog.asksaveasfilename,
                parent=self.dialog,
                title=local(self.window, prompt),
                defaultextension=suffix,
                initialfile=f"{self.window.service.path.stem} ({name}){suffix}",
                filetypes=[(local(self.window, "Catalogs"), "*.amc *.json")],
                confirmoverwrite=False,
            )
            if not path:
                return
            paths.append(Path(path))
        try:
            notes = run_work(
                self.dialog,
                "Making the copies...",
                lambda: prepare_copies(self.window.service, *paths),
            )
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        finally:
            self.window.refresh()
        self.common.set(str(paths[0]))
        self.other.set(str(paths[1]))
        text = local(
            self.window,
            "The copies are ready.\n\nTake this file to the other computer and work with it there:"
            "\n{other}\n\nDo not change the common copy. Every sync needs it:\n{common}",
        ).format(other=paths[1], common=paths[0])
        text += "".join(f"\n\n{say_note(self.window, item)}" for item in notes)
        messagebox.showinfo(local(self.window, TITLE), text, parent=self.dialog)

    def _error(self, error: Exception) -> None:
        messagebox.showerror(
            local(self.window, TITLE), error_text(self.window, error), parent=self.dialog
        )

    def compare(self) -> None:
        names = self.other.get().strip(), self.common.get().strip()
        if not all(names):
            messagebox.showinfo(
                local(self.window, TITLE),
                local(self.window, "Choose the other copy and the common copy first."),
                parent=self.dialog,
            )
            return
        try:
            review = run_work(
                self.dialog,
                "Comparing the copies...",
                lambda: SyncReview(
                    self.window.service, Path(names[0]), Path(names[1]), allow_manual=True
                ),
            )
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        if show_review(self.window, review, self.dialog):
            self.dialog.destroy()


def show_review(window: CatalogWindow, review: SyncReview, parent: tk.Misc) -> bool:
    """Open the review, or say that the copies are the same. Return whether it opened."""
    if review.open_rows:
        SyncWindow(window, review)
        return True
    title = local(window, TITLE)
    text = local(window, "Both copies have the same values. There is nothing to synchronize.")
    text += "".join(f"\n\n{say_note(window, item)}" for item in review.notes())
    if not review.rows:
        messagebox.showinfo(title, text, parent=parent)
        return False
    question = local(window, "The common copy is older than both copies. Save a new common copy?")
    if messagebox.askyesno(title, f"{text}\n\n{question}", parent=parent):
        try:
            run_work(parent, "Saving the common copy...", review.save_common_copy)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(title, error_text(window, error), parent=parent)
    return False


class SyncWindow:
    """Review every difference, and choose what both copies get."""

    def __init__(self, window: CatalogWindow, review: SyncReview) -> None:
        self.window = window
        self.review = review
        self.choices: dict[str, str] = {}
        self.view: list[Difference] = []
        self.dialog = tk.Toplevel(window)
        self.dialog.title(local(window, TITLE))
        self.dialog.transient(window.winfo_toplevel())
        self.dialog.geometry("1000x690")
        self.dialog.minsize(780, 560)
        self.find = tk.StringVar(self.dialog)
        self.whole_view = tk.BooleanVar(self.dialog)
        self._build_header()
        self._build_footer()
        panes = ttk.Panedwindow(self.dialog, orient="vertical")
        panes.pack(fill="both", expand=True, padx=8)
        self._build_table(panes)
        self._build_tabs(panes)
        self.refresh()
        self.find.trace_add("write", lambda *_args: self.fill())
        ask_before_close(window, self.dialog, lambda: (dict(self.choices), self.review.pairs))
        make_modal(self.dialog, focus=self.table)

    def say(self, text: str, **values: object) -> str:
        shown = local(self.window, text)
        return shown.format(**values) if values else shown

    # Parts of the window

    def _button(self, parent: tk.Misc, text: str, command: Callable[[], None]) -> ttk.Button:
        button = ttk.Button(parent, text=local(self.window, text), command=command)
        button.pack(side="left", padx=(0, 4))
        return button

    def _build_header(self) -> None:
        frame = ttk.Frame(self.dialog, padding=(8, 8, 8, 4))
        frame.pack(side="top", fill="x")
        names = ("This copy:", "Other copy:", "Common copy:")
        for row, (name, service) in enumerate(zip(names, self.review.services)):
            ttk.Label(frame, text=self.say(name)).grid(row=row, column=0, sticky="w")
            ttk.Label(frame, text=str(service.path)).grid(row=row, column=1, sticky="w", padx=6)
        bar = ttk.Frame(self.dialog, padding=(8, 0, 8, 4))
        bar.pack(side="top", fill="x")
        ttk.Label(bar, text=self.say("Show")).pack(side="left")
        self.filter = ttk.Combobox(bar, state="readonly", width=34)
        self.filter.pack(side="left", padx=6)
        self.filter.bind("<<ComboboxSelected>>", lambda _event: self.fill())
        ttk.Label(bar, text=self.say("Find")).pack(side="left", padx=(8, 0))
        entry = ttk.Entry(bar, textvariable=self.find, width=28)
        entry.pack(side="left", padx=6)
        self.shown = ttk.Label(bar)
        self.shown.pack(side="left", padx=8)

    def _build_footer(self) -> None:
        footer = ttk.Frame(self.dialog, padding=8)
        footer.pack(side="bottom", fill="x")
        self.status = ttk.Label(footer)
        self.status.pack(side="left")

        def close() -> None:
            self.dialog.tk.call(self.dialog.protocol("WM_DELETE_WINDOW"))

        ttk.Button(footer, text=self.say("Close"), command=close).pack(side="right")
        self.apply_button = ttk.Button(
            footer, text=self.say("Synchronize..."), command=self.synchronize
        )
        self.apply_button.pack(side="right", padx=6)

    def _build_table(self, panes: ttk.Panedwindow) -> None:
        outer = ttk.Frame(panes)
        panes.add(outer, weight=3)
        bars = ttk.Frame(outer)
        bars.pack(side="bottom", fill="x", pady=4)
        scope = ttk.Frame(bars)
        scope.pack(fill="x", pady=(0, 4))
        ttk.Label(scope, text=self.say("Choose for")).pack(side="left", padx=(0, 6))
        for value, text in ((False, "the selected rows"), (True, "every row of this list")):
            ttk.Radiobutton(scope, text=self.say(text), variable=self.whole_view, value=value).pack(
                side="left", padx=(0, 8)
            )
        self.one_sided_button = ttk.Button(
            scope, text=self.say("Choose All One-Sided Changes"), command=self.choose_one_sided
        )
        self.one_sided_button.pack(side="right")
        choices = ttk.Frame(bars)
        choices.pack(fill="x")
        for text, wanted in BUTTONS:
            self._button(choices, text, lambda wanted=wanted: self.choose(wanted))  # type: ignore[misc]
        frame = ttk.Frame(outer)
        frame.pack(fill="both", expand=True)
        self.table = self._table(frame, _COLUMNS, 9)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.show_details())
        self.table.bind(
            "<Control-a>", lambda _event: self.table.selection_set(self.table.get_children())
        )

    def _table(
        self, frame: tk.Misc, columns: Iterable[tuple[str, str, int]], height: int
    ) -> ttk.Treeview:
        columns = tuple(columns)
        table = ttk.Treeview(
            frame,
            columns=[name for name, _, _ in columns],
            show="headings",
            selectmode="extended",
            height=height,
        )
        for name, label, width in columns:
            table.heading(name, text=self.say(label))
            table.column(name, width=width, minwidth=40, stretch=name not in {"left", "right"})
        scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def _text(self, parent: tk.Misc) -> tk.Text:
        scroll = ttk.Scrollbar(parent, orient="vertical")
        text = tk.Text(parent, height=8, wrap="word", state="disabled", padx=6, pady=4)
        text.configure(font="TkDefaultFont")
        text.configure(yscrollcommand=scroll.set)
        scroll.configure(command=text.yview)
        scroll.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("bold", font="TkHeadingFont")
        return text

    def _build_tabs(self, panes: ttk.Panedwindow) -> None:
        self.tabs = ttk.Notebook(panes)
        panes.add(self.tabs, weight=2)
        frames = [ttk.Frame(self.tabs, padding=4) for _ in range(3)]
        for frame, text in zip(frames, ("Details", "Pairs", "Not compared")):
            self.tabs.add(frame, text=self.say(text))
        self.details = self._text(frames[0])
        bar = ttk.Frame(frames[1])
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        self._button(bar, "Pair Selected", self.pair_selected)
        self.pair_button = self._button(bar, "Pair Movies...", self.pair_by_hand)
        self._button(bar, "Separate Pair", self.separate)
        ttk.Label(
            bar, text=self.say("These movies have different IDs. Nothing is paired by itself.")
        ).pack(side="left", padx=8)
        frame = ttk.Frame(frames[1])
        frame.pack(fill="both", expand=True)
        self.pairs = self._table(
            frame,
            (
                ("state", "Status", 90),
                ("local", "This copy", 250),
                ("incoming", "Other copy", 250),
                ("base", "Common copy", 180),
                ("reason", "Reason", 180),
            ),
            5,
        )
        self.notes = self._text(frames[2])
        self._write(
            self.notes, [("• " + say_note(self.window, n), "") for n in self.review.notes()]
        )

    @staticmethod
    def _write(text: tk.Text, lines: Iterable[tuple[str, str]]) -> None:
        text.configure(state="normal")
        text.delete("1.0", "end")
        for line, tag in lines:
            text.insert("end", line + "\n", tag)
        text.configure(state="disabled")

    # Rows

    def refresh(self) -> None:
        """Show the review again, after a pair changed. Choices stay where they still fit."""
        rows = {row.key: row for row in self.review.open_rows}
        self.choices = {
            key: choice
            for key, choice in self.choices.items()
            if key in rows and choice in rows[key].options
        }
        chosen = self._chosen_status()
        counts = self.review.counts()
        self.statuses = ["", *counts]
        self.filter.configure(
            values=[
                f"{self.say('All differences')} ({len(rows):,})",
                *(f"{self.say(STATUS_LABELS[name])} ({n:,})" for name, n in counts.items()),
            ]
        )
        self.filter.current(self.statuses.index(chosen) if chosen in self.statuses else 0)
        self.fill()
        self.fill_pairs()

    def _chosen_status(self) -> str:
        index = self.filter.current()
        return self.statuses[index] if index >= 0 else ""

    def _values(self, row: Difference) -> tuple[object, ...]:
        cells = [short(self.value(value)) for value in (row.base, row.current, row.incoming)]
        return (
            self.say(CHOICE_LABELS[self.choices[row.key]]) if row.key in self.choices else "—",
            self.say(STATUS_LABELS[row.status]),
            short(row.title) or self.say("Catalog"),
            row.left or "—",
            row.right or "—",
            self.field(row),
            *(cell or "—" for cell in cells),
        )

    def field(self, row: Difference) -> str:
        return say_note(self.window, self.review.caption(row.field))

    def value(self, value: Any) -> str:
        return describe(value, self.say)

    def fill(self) -> None:
        """List the rows of the chosen kind that have the text of the Find box."""
        status, wanted = self._chosen_status(), self.find.get().strip().casefold()
        selected = set(self.table.selection())
        self.view = [
            row
            for row in self.review.open_rows
            if (not status or row.status == status)
            and (
                not wanted
                or wanted in row.title.casefold()
                or wanted in self.field(row).casefold()
                or wanted in (str(row.left), str(row.right))
            )
        ]
        self.table.delete(*self.table.get_children())
        for row in self.view[:MAX_ROWS]:
            self.table.insert("", "end", row.key, values=self._values(row))
        self.table.selection_set([key for key in selected if self.table.exists(key)])
        message = "{shown} of {total} rows"
        if len(self.view) > MAX_ROWS:
            message = "The first {shown} of {total} rows. Use Show or Find for the others."
        shown = min(len(self.view), MAX_ROWS)
        self.shown.configure(
            text=self.say(message, shown=f"{shown:,}", total=f"{len(self.view):,}")
        )
        self._count()
        self.show_details()

    def _count(self) -> None:
        total = len(self.review.open_rows)
        self.status.configure(
            text=self.say("{count} of {total} differences have a choice").format(
                count=f"{len(self.choices):,}", total=f"{total:,}"
            )
        )
        self.apply_button.configure(state="normal" if self.choices else "disabled")

    def show_details(self) -> None:
        rows = self.table.selection()
        if len(rows) != 1:
            text = "Select one row to see its values." if not rows else "{count} rows selected."
            self._write(self.details, [(self.say(text, count=len(rows)), "")])
            return
        row = self.review.row(rows[0])
        lines = [
            (f"{row.title or self.say('Catalog')} · {self.field(row)}", "bold"),
            (self.say(STATUS_HELP[row.status]), ""),
        ]
        if row.field.startswith("field:") and row.values:
            lines.append(
                (self.say("Movies with a value in this field: {count}", count=row.values), "")
            )
        if row.field == "movie_id":
            lines.append(
                (self.say("Choose Combine to remember this pair with one persistent ID."), "")
            )
        if row.borrower:
            lines.append(
                (self.say("Warning: this movie is lent to {name}.", name=row.borrower), "bold")
            )
        if row.field == "Movie":
            lines.append((f"{self.say('This copy')}: {row.current}", ""))
            lines.append((f"{self.say('Other copy')}: {row.incoming}", ""))
            if row.changes:
                lines.append((self.say("Changed since the common copy:"), "bold"))
            for change in row.changes:
                name = say_note(self.window, self.review.caption(change.field))
                old, new = (self.value(value) or "—" for value in (change.base, change.value))
                lines.append((f"{name}: {old} → {new}", ""))
        else:
            for name, value in (
                ("Common copy", row.base),
                ("This copy", row.current),
                ("Other copy", row.incoming),
            ):
                lines.append((f"{self.say(name)}: {self.value(value) or '—'}", ""))
        self._write(self.details, lines)

    # Choices

    def choose(self, wanted: tuple[str, ...]) -> None:
        """Give the chosen rows one of these choices, where it fits. Nothing means no choice."""
        whole = self.whole_view.get()
        rows = self.view if whole else [self.review.row(key) for key in self.table.selection()]
        fitting = []
        for row in rows:
            choice = next((name for name in wanted if name in row.options), "")
            if choice or not wanted:
                fitting.append((row, choice))
        lent = [row for row, choice in fitting if choice == "Delete" and row.borrower]
        if lent and not self._delete_lent(lent, alone=len(fitting) == 1):
            fitting = [(row, choice) for row, choice in fitting if row not in lent]
        if not fitting and not lent:
            messagebox.showinfo(
                self.say(TITLE),
                self.say("This choice does not fit these rows."),
                parent=self.dialog,
            )
        self._set((row.key, choice) for row, choice in fitting)

    def _delete_lent(self, rows: list[Difference], *, alone: bool) -> bool:
        """Ask about a movie on loan. Several of them need a choice for each one."""
        if alone:
            (row,) = rows
            return messagebox.askyesno(
                self.say(TITLE),
                self.say(
                    "“{title}” is lent to {name}. Delete it in both copies? Its loan ends without "
                    "a return.",
                    title=short(row.title),
                    name=row.borrower,
                ),
                parent=self.dialog,
                icon="warning",
                default="no",
            )
        messagebox.showwarning(
            self.say(TITLE),
            self.say(
                "{count} of these movies are on loan, such as “{title}”. They have no choice yet. "
                "Select them one by one to delete them.",
                count=len(rows),
                title=short(rows[0].title),
            ),
            parent=self.dialog,
        )
        return False

    def _set(self, choices: Iterable[tuple[str, str]]) -> None:
        for key, choice in choices:
            if choice:
                self.choices[key] = choice
            else:
                self.choices.pop(key, None)
            if self.table.exists(key):
                self.table.item(key, values=self._values(self.review.row(key)))
        self._count()

    def choose_one_sided(self) -> None:
        """Choose every change that only one copy made. Conflicts keep waiting."""
        found = self.review.choices(one_sided=True)
        rows = [self.review.row(key) for key in found]
        questions = []
        if deleted := sum(found[row.key] == "Delete" for row in rows):
            questions.append(
                self.say(
                    "This also chooses {count} deletion(s) of movies that the other copy did not "
                    "change. You can look at them before you synchronize.",
                    count=deleted,
                )
            )
        if self.suggested:
            questions.append(
                self.say(
                    "{count} movie(s) of the Pairs page can be the same in both copies. Pair them "
                    "first, or each copy gets them twice.",
                    count=len(self.suggested),
                )
            )
        if questions and not messagebox.askokcancel(
            self.say(TITLE), "\n\n".join(questions), parent=self.dialog
        ):
            return
        self._set((key, choice) for key, choice in found.items() if key not in self.choices)

    # Pairs

    def _movie(self, movie: Movie) -> str:
        year = f" ({movie.year})" if movie.year else ""
        return f"#{movie.number} {short(shown_title(movie))}{year}"

    def fill_pairs(self) -> None:
        left, right, base = (service.catalog for service in self.review.services)
        self.pairs.delete(*self.pairs.get_children())
        self.suggested: dict[str, Suggestion] = {}
        rows = [("Paired", *numbers, "") for numbers in self.review.pairs]
        for index, item in enumerate(self.review.suggestions()[:MAX_ROWS]):
            self.suggested[f"suggestion-{index}"] = item
            rows.append(("Suggestion", item.base, item.left, item.right, item.reason))
        first = len(rows) - len(self.suggested)
        for index, (state, old, ours, theirs, reason) in enumerate(rows):
            name = f"pair-{ours}" if index < first else f"suggestion-{index - first}"
            self.pairs.insert(
                "",
                "end",
                name,
                values=(
                    self.say(state),
                    self._movie(left.get(ours)),
                    self._movie(right.get(theirs)),
                    self._movie(base.get(old)) if old else "—",
                    self.say(reason) if reason else "",
                ),
            )
        self.tabs.tab(1, text=f"{self.say('Pairs')} ({len(rows)})")
        self.pair_button.configure(state="normal" if self.review.can_pair else "disabled")

    def _pair(self, change: Callable[[], None]) -> bool:
        try:
            change()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                self.say("Pair Movies"), error_text(self.window, error), parent=self.dialog
            )
            return False
        self.refresh()
        return True

    def pair_selected(self) -> None:
        chosen = [self.suggested[row] for row in self.pairs.selection() if row in self.suggested]
        if chosen:
            numbers = [(item.base, item.left, item.right) for item in chosen]
            self._pair(lambda: self.review.pair_many(numbers))

    def separate(self) -> None:
        chosen = [
            int(row.removeprefix("pair-"))
            for row in self.pairs.selection()
            if row.startswith("pair-")
        ]

        def change() -> None:
            for number in chosen:
                self.review.unpair(number)

        if chosen:
            self._pair(change)

    def pair_by_hand(self) -> None:
        PairDialog(self)

    # Writing

    def synchronize(self) -> None:
        """Show what the files would get. Write them only after a clear yes."""
        try:
            outcome = run_work(
                self.dialog, "Checking the choices...", lambda: self.review.preview(self.choices)
            )
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        SyncSummary(self, outcome)

    def _error(self, error: Exception) -> None:
        messagebox.showerror(self.say(TITLE), error_text(self.window, error), parent=self.dialog)

    def leave_out(self, keys: Iterable[str]) -> None:
        self._set((key, "") for key in list(keys))

    def write(self) -> None:
        def work() -> tuple[tuple[Path, Path], int | None]:
            backups = self.review.apply(self.choices)
            try:
                return backups, len(self.review.again().open_rows)
            except _SERVICE_ERRORS:
                return backups, None  # The files are complete. Only the new count is missing.

        try:
            backups, left = run_work(self.dialog, "Writing both copies...", work)
        except _SERVICE_ERRORS as error:
            self._error(error)
            return
        finally:
            self.window.refresh()
        self.dialog.destroy()
        SyncFinished(self.window, self.review, backups, left)


class PairDialog:
    """Choose one movie of each copy that are the same movie."""

    def __init__(self, owner: SyncWindow) -> None:
        self.owner = owner
        say = owner.say
        self.dialog = tk.Toplevel(owner.dialog)
        self.dialog.title(say("Pair Movies"))
        self.dialog.transient(owner.dialog)
        self.dialog.geometry("900x480")
        ttk.Label(
            self.dialog,
            text=say(
                "Select the same movie in both copies. The record of the common copy is optional. "
                "Without it, every difference is a conflict."
            ),
            wraplength=860,
            padding=(10, 10, 10, 4),
        ).pack(anchor="w")
        footer = ttk.Frame(self.dialog, padding=10)
        footer.pack(side="bottom", fill="x")
        ttk.Button(footer, text=say("Cancel"), command=self.dialog.destroy).pack(side="right")
        ttk.Button(footer, text=say("Pair"), command=self.pair, default="active").pack(
            side="right", padx=6
        )
        lists = ttk.Frame(self.dialog, padding=(10, 0))
        lists.pack(fill="both", expand=True)
        lists.rowconfigure(0, weight=1)
        ours, theirs = owner.review.unmatched()
        self.tables = []
        for column, (name, movies) in enumerate(
            (
                ("This copy", ours),
                ("Other copy", theirs),
                ("Common copy", owner.review.common_records()),
            )
        ):
            lists.columnconfigure(column, weight=1, uniform="lists")
            self.tables.append(self._list(lists, column, name, movies))
        make_modal(self.dialog, focus=self.tables[0])

    def _list(self, parent: ttk.Frame, column: int, name: str, movies: list[Movie]) -> ttk.Treeview:
        say = self.owner.say
        frame = ttk.LabelFrame(parent, text=say(name), padding=4)
        frame.grid(row=0, column=column, sticky="nsew", padx=3)
        find = tk.StringVar(frame)
        entry = ttk.Entry(frame, textvariable=find)
        entry.label_text = say("Find")  # type: ignore[attr-defined]
        entry.pack(fill="x", pady=(0, 4))
        inner = ttk.Frame(frame)
        inner.pack(fill="both", expand=True)
        table = ttk.Treeview(inner, columns=("movie",), show="headings", selectmode="browse")
        table.heading("movie", text=say("Movie"))
        table.column("movie", width=200)
        scroll = ttk.Scrollbar(inner, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)

        def fill(*_args: str) -> None:
            wanted = find.get().strip().casefold()
            table.delete(*table.get_children())
            count = 0
            for movie in movies:
                text = self.owner._movie(movie)
                if wanted not in f"{text} {shown_title(movie)}".casefold():
                    continue
                table.insert("", "end", str(movie.number), values=(text,))
                count += 1
                if count == MAX_ROWS:
                    break

        fill()
        find.trace_add("write", fill)
        return table

    def pair(self) -> None:
        ours, theirs, old = (
            int(table.selection()[0]) if table.selection() else None for table in self.tables
        )
        if ours is None or theirs is None:
            messagebox.showinfo(
                self.owner.say("Pair Movies"),
                self.owner.say("Select a movie of this copy and one of the other copy."),
                parent=self.dialog,
            )
            return
        review = self.owner.review
        if old is None:
            old = review.common_number(ours, theirs)
        if self.owner._pair(lambda: review.pair_movies(old, ours, theirs)):
            self.dialog.destroy()


class SyncSummary:
    """The last question before both files change."""

    def __init__(self, owner: SyncWindow, outcome: Outcome) -> None:
        self.owner = owner
        self.problems = outcome.problems
        say = owner.say
        self.dialog = tk.Toplevel(owner.dialog)
        self.dialog.title(say("Synchronize Both Copies"))
        self.dialog.transient(owner.dialog)
        self.dialog.geometry("760x430")
        footer = ttk.Frame(self.dialog, padding=10)
        footer.pack(side="bottom", fill="x")
        cancel = ttk.Button(footer, text=say("Cancel"), command=self.dialog.destroy)
        cancel.pack(side="right")
        summary = outcome.summary()
        lines = [("• " + say_note(owner.window, item), "") for item in summary]
        if self.problems:
            lines = [
                (say("These choices cannot be written. Nothing was changed."), "bold"),
                *(("• " + say_note(owner.window, item.text), "") for item in self.problems[:200]),
            ]
            if len(self.problems) > 200:
                lines.append(("…", ""))
            keys = {problem.key for problem in self.problems} & owner.choices.keys()
            button = ttk.Button(
                footer,
                text=say("Leave These Choices Out"),
                command=lambda: self.leave_out(keys),
                state="normal" if keys else "disabled",
            )
        else:
            loans = [index for index, item in enumerate(summary) if item.text.startswith("Warning")]
            lines = [(lines[index][0], "bold") for index in loans] + [
                line for index, line in enumerate(lines) if index not in loans
            ]
            lines.append(
                (
                    say(
                        "Both files get a backup first. If one file cannot be written, both stay "
                        "as they are. The Undo list of this catalog starts again."
                    ),
                    "",
                )
            )
            button = ttk.Button(footer, text=say("Synchronize"), command=self.write)
        button.pack(side="right", padx=6)
        frame = ttk.Frame(self.dialog, padding=(10, 10, 10, 0))
        frame.pack(fill="both", expand=True)
        text = owner._text(frame)
        owner._write(text, lines)
        self.text = text
        make_modal(self.dialog, focus=cancel)

    def leave_out(self, keys: set[str]) -> None:
        self.dialog.destroy()
        self.owner.leave_out(keys)

    def write(self) -> None:
        self.dialog.destroy()
        self.owner.write()


class SyncFinished:
    """Say where the backups are, save the common copy, or go back."""

    def __init__(
        self,
        window: CatalogWindow,
        review: SyncReview,
        backups: tuple[Path, Path],
        left: int | None,
    ) -> None:
        self.window = window
        self.review = review
        self.dialog = tk.Toplevel(window)
        self.dialog.title(local(window, "Sync Finished"))
        self.dialog.transient(window.winfo_toplevel())
        frame = ttk.Frame(self.dialog, padding=12)
        frame.pack(fill="both", expand=True)
        text = local(window, "Both copies are synchronized. Every difference is settled.")
        if left is None:
            text = local(window, "Both copies are synchronized.")
        elif left:
            text = local(
                window, "Both copies are synchronized. {count} difference(s) still have no choice."
            ).format(count=f"{left:,}")
        self._label(frame, text)
        self._label(
            frame,
            local(window, "Backups from before the sync:\n{left}\n{right}").format(
                left=backups[0], right=backups[1]
            ),
        )
        self.status = self._label(
            frame,
            local(
                window,
                "The next sync needs a new common copy. Save it now. It replaces the old one, "
                "which gets a backup:\n{path}",
            ).format(path=review.base.path),
        )
        footer = ttk.Frame(self.dialog, padding=(12, 0, 12, 12))
        footer.pack(fill="x")
        self.save_button = self._button(footer, "Save Common Copy", self.save)
        self.save_as_button = self._button(footer, "Save Common Copy As...", self.save_as)
        self.undo_button = self._button(footer, "Undo This Sync", self.undo)
        if left:
            self._button(footer, "Compare Again", self.again)
        ttk.Button(footer, text=local(window, "Close"), command=self.close).pack(side="right")
        self.saved = False
        self.dialog.protocol("WM_DELETE_WINDOW", self.close)
        self.dialog.bind("<Escape>", lambda _event: self.close())
        make_modal(self.dialog, focus=self.save_button)

    def _label(self, frame: ttk.Frame, text: str) -> ttk.Label:
        label = ttk.Label(frame, text=text, wraplength=640, justify="left")
        label.pack(anchor="w", pady=(0, 10))
        return label

    def _button(self, parent: ttk.Frame, text: str, command: Callable[[], None]) -> ttk.Button:
        button = ttk.Button(parent, text=local(self.window, text), command=command)
        button.pack(side="left", padx=(0, 4))
        return button

    def _work(self, text: str, work: Callable[[], _Result]) -> _Result | None:
        try:
            return run_work(self.dialog, text, work)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, TITLE), error_text(self.window, error), parent=self.dialog
            )
            return None

    def save(self, path: Path | None = None) -> None:
        saved = self._work("Saving the common copy...", lambda: self.review.save_common_copy(path))
        if saved is None:
            return
        self.saved = True
        self.status.configure(
            text=local(
                self.window, "The common copy is saved. Keep it, and do not change it:\n{path}"
            ).format(path=saved[0])
        )
        for button in (self.save_button, self.save_as_button):
            button.configure(state="disabled")

    def save_as(self) -> None:
        name = pick(
            self.window,
            "catalogs",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            title=local(self.window, "Save the common copy as"),
            defaultextension=self.review.base.path.suffix,
            filetypes=[(local(self.window, "Catalogs"), "*.amc *.json")],
            confirmoverwrite=False,
        )
        if name:
            self.save(Path(name))

    def undo(self) -> None:
        if not messagebox.askokcancel(
            local(self.window, TITLE),
            local(self.window, "Put back the files from before this sync?"),
            parent=self.dialog,
            default="cancel",
        ):
            return
        if self._work("Putting the files back...", self.review.undo) is None:
            return
        self.window.refresh()
        self.dialog.destroy()
        messagebox.showinfo(
            local(self.window, TITLE),
            local(self.window, "The files are as they were before the sync."),
            parent=self.window,
        )

    def again(self) -> None:
        review = self._work("Comparing the copies...", self.review.again)
        if review is not None and show_review(self.window, review, self.dialog):
            self.dialog.destroy()

    def close(self) -> None:
        if not self.saved and not messagebox.askyesno(
            local(self.window, TITLE),
            local(
                self.window,
                "Close without a new common copy? The next sync then compares with the old one, "
                "and shows more differences.",
            ),
            parent=self.dialog,
        ):
            return
        self.dialog.destroy()


def sync_window(window: CatalogWindow) -> None:
    """Open the sync windows for the open catalog."""
    SyncStart(window)
