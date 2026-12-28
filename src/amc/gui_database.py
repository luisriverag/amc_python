"""Read-only desktop database import through the ordinary column and merge review."""

from __future__ import annotations

import tkinter as tk
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from . import web_postgres, web_sqlite
from .catalog import Catalog
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .gui_import import ImportReview
from .storage import csv_headers, load_csv
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_OPERATORS = {
    **web_sqlite.OPERATORS,
    "contains": "Contains",
    "null": "Is null",
    "not_null": "Is not null",
}


class DatabaseImport:
    """Build a bounded query from listed columns and parameters, never SQL text."""

    def __init__(self, window: CatalogWindow, path: Path | None = None) -> None:
        self.window = window
        self.dialog = d = tk.Toplevel(window)
        d.transient(window.winfo_toplevel())
        say = self.say
        d.title(say("Import Database"))
        body = ttk.Frame(d, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(2, weight=1)
        self.path = path
        self.data = b""
        self.alias = ""
        self.tables: dict[str, list[str]] = {}
        self.filters: list[tuple[ttk.Combobox, ttk.Combobox, ttk.Entry]] = []
        self.sources = ["", *web_sqlite.sources(), *web_postgres.sources()]
        ttk.Label(body, text=say("Source")).grid(row=0, column=0, sticky="w")
        self.source = ttk.Combobox(body, state="readonly", width=36)
        self.source.grid(row=0, column=1, sticky="ew", padx=6)
        self.source.bind("<<ComboboxSelected>>", lambda _: self.reload())
        ttk.Button(body, text=say("Browse..."), command=self.choose).grid(
            row=0, column=2, sticky="ew"
        )
        ttk.Label(body, text=say("Table")).grid(row=1, column=0, sticky="w")
        self.table = ttk.Combobox(body, state="readonly")
        self.table.grid(row=1, column=1, sticky="ew", padx=6, pady=6)
        self.table.bind("<<ComboboxSelected>>", lambda _: self.set_table())
        ttk.Button(body, text=say("Reload"), command=self.reload).grid(row=1, column=2, sticky="ew")
        options = ttk.Frame(body)
        options.grid(row=2, column=0, columnspan=3, sticky="nsew", pady=6)
        options.rowconfigure(0, weight=1)
        options.columnconfigure(1, weight=1)
        project = ttk.LabelFrame(options, text=say("SQL Columns"), padding=6)
        project.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.columns = tk.Listbox(
            project, selectmode="multiple", exportselection=False, width=23, height=9
        )
        actions = ttk.Frame(project)
        actions.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(
            actions, text=say("All"), width=8, command=lambda: self.columns.selection_set(0, "end")
        ).pack(side="left")
        ttk.Button(
            actions,
            text=say("None"),
            width=8,
            command=lambda: self.columns.selection_clear(0, "end"),
        ).pack(side="right")
        scroll = ttk.Scrollbar(project, command=self.columns.yview)
        scroll.pack(side="right", fill="y")
        horizontal = ttk.Scrollbar(project, orient="horizontal", command=self.columns.xview)
        horizontal.pack(side="bottom", fill="x")
        self.columns.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.columns.pack(fill="both", expand=True)
        group = ttk.LabelFrame(options, text=say("Filter rows"), padding=8)
        group.grid(row=0, column=1, sticky="nsew")
        group.columnconfigure(2, weight=1)
        for col, name in enumerate(("Filter column", "Comparison", "Value")):
            ttk.Label(group, text=say(name)).grid(row=0, column=col, sticky="w")
        for i in web_sqlite.FILTERS:
            field = ttk.Combobox(group, state="readonly", width=16)
            op = ttk.Combobox(
                group, state="readonly", width=12, values=[say(s) for s in _OPERATORS.values()]
            )
            op.current(0)
            value = ttk.Entry(group, width=17)
            for col, control in enumerate((field, op, value)):
                control.grid(row=i, column=col, sticky="ew", pady=3, padx=(0, 4))
            self.filters.append((field, op, value))
        self.match = ttk.Combobox(
            group, values=(say("All"), say("Any condition")), state="readonly", width=12
        )
        self.match.current(0)
        self.sort = ttk.Combobox(group, state="readonly", width=12)
        self.order = ttk.Combobox(
            group, values=(say("Ascending"), say("Descending")), state="readonly", width=16
        )
        self.order.current(0)
        self.limit = ttk.Entry(group, width=12)
        for i, (name, widget) in enumerate(
            (
                ("Match conditions", self.match),
                ("Sort order", self.sort),
                ("Row limit", self.limit),
            ),
            start=4,
        ):
            ttk.Label(group, text=say(name)).grid(row=i, column=0, sticky="w")
            widget.grid(row=i, column=1, sticky="ew", padx=(0, 4), pady=3)
        self.order.grid(row=5, column=2, sticky="ew", padx=(0, 4))
        ttk.Label(group, text="1 – 50,000").grid(row=6, column=2, sticky="w")
        actions = ttk.Frame(group)
        actions.grid(row=7, column=0, columnspan=3, sticky="e", pady=(6, 0))
        ttk.Button(actions, text=say("Clear filters"), command=self.clear_filters).pack(side="left")
        self.sql = ttk.Button(
            actions, text=say("Preview SQL"), command=self.preview, state="disabled"
        )
        self.sql.pack(side="left", padx=4)
        self.run = ttk.Button(body, text=say("Run query"), command=self.execute, state="disabled")
        self.run.grid(row=3, column=2, sticky="ew")
        ttk.Button(body, text=say("Cancel"), command=d.destroy).grid(
            row=3, column=1, sticky="e", padx=6
        )
        self.status = ttk.Label(body, text=say("SQLite or PostgreSQL"))
        self.status.grid(row=3, column=0, sticky="w")
        d.bind("<Escape>", lambda _: d.destroy())
        d.bind("<F5>", lambda _: self.reload())
        d.bind("<Control-Return>", lambda _: self.run.invoke())
        self._clause_inputs: list[tk.StringVar] = []
        self.clauses: dict[str, tk.StringVar] = {}
        for i, name in enumerate(("FROM", "WHERE"), 4):
            self.clauses[name] = tk.StringVar(d)
            ttk.Label(body, text=name).grid(row=i, column=0, sticky="w")
            ttk.Entry(
                body, state="readonly", textvariable=self.clauses[name], font="TkFixedFont"
            ).grid(row=i, column=1, columnspan=2, sticky="ew", pady=1)
        for widget in (self.match, *(w for row in self.filters for w in row)):
            var = tk.StringVar(d, value=widget.get())
            widget.configure(textvariable=var)
            var.trace_add("write", self.refresh_clauses)
            self._clause_inputs.append(var)
        self.set_source()
        make_modal(d, focus=self.source)
        if path:
            self.reload()

    def say(self, label: str) -> str:
        return local(self.window, label)

    def set_source(self) -> None:
        self.source.configure(
            values=(str(self.path) if self.path else self.say("SQLite database"), *self.sources[1:])
        )
        self.source.current(0)

    def choose(self) -> None:
        chosen = pick(
            self.window,
            "import",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=self.say("SQLite database"),
            filetypes=((self.say("SQLite database"), "*.db *.db3 *.sqlite *.sqlite3"),),
        )
        if chosen:
            self.path = Path(chosen)
            self.set_source()
            self.reload()

    def reload(self) -> None:
        self.alias = self.sources[self.source.current()]
        self.run.state(["disabled"])
        self.sql.state(["disabled"])
        for var in self.clauses.values():
            var.set("")
        self.tables = {}
        self.data = b""
        old = self.table.get()
        self.table.set("")
        self.table.configure(values=())
        self.columns.delete(0, "end")
        try:
            if self.alias.startswith(web_postgres.PREFIX):
                self.tables = web_postgres.inspect_tables(self.alias)
            else:
                if self.alias:
                    self.data = web_sqlite.read_source(self.alias)
                elif self.path:
                    self.data = web_sqlite.read_file(self.path)
                else:
                    self.choose()
                    return
                self.tables = web_sqlite.inspect_tables(self.data)
        except _SERVICE_ERRORS as error:
            self.error(error)
            return
        self.table.configure(values=tuple(self.tables))
        self.table.set(
            old
            if old in self.tables
            else next(
                (name for name in self.tables if name.lower() == "movies"), next(iter(self.tables))
            )
        )
        self.set_table()

    def set_table(self) -> None:
        names = self.tables[self.table.get()]
        self.columns.delete(0, "end")
        self.columns.insert("end", *names)
        self.columns.selection_set(0, "end")
        for field, op, value in self.filters:
            field.configure(values=("", *names))
            field.current(0)
            op.current(0)
            value.delete(0, "end")
        self.sort.configure(values=("", *names))
        self.sort.current(0)
        self.run.state(["!disabled"])
        self.sql.state(["!disabled"])
        self.refresh_clauses()

    def clear_filters(self) -> None:
        for field, op, value in self.filters:
            if field.cget("values"):
                field.current(0)
            op.current(0)
            value.delete(0, "end")
        self.match.current(0)
        self.order.current(0)
        self.sort.set("")
        self.limit.delete(0, "end")

    def refresh_clauses(self, *_args: str) -> None:
        table = self.table.get()
        parts: dict[str, str] = {}
        if table in self.tables:
            try:
                options = self.options()
                web_sqlite.select_query(
                    table,
                    self.tables[table],
                    options,
                    postgres_schema="…" if self.alias.startswith(web_postgres.PREFIX) else "",
                    clauses=parts,
                )
            except _SERVICE_ERRORS:
                parts.clear()
        for key, var in self.clauses.items():
            var.set(parts.get(key, ""))

    def preview(self) -> None:
        """Show placeholders only. Resolve provider names on the server at execution."""
        table = self.table.get()
        try:
            statement, *_ = web_sqlite.select_query(
                table,
                self.tables[table],
                self.options(),
                postgres_schema="…" if self.alias.startswith(web_postgres.PREFIX) else "",
            )
        except _SERVICE_ERRORS as error:
            self.error(error)
            return
        panel = tk.Toplevel(self.dialog)
        panel.title(self.say("Preview SQL"))
        panel.transient(self.dialog)

        def close() -> None:
            panel.destroy()
            self.dialog.grab_set()

        ttk.Button(panel, text=self.say("Close"), command=close).pack(side="bottom", pady=6)
        scroll = ttk.Scrollbar(panel)
        scroll.pack(side="right", fill="y")
        text = tk.Text(
            panel, width=65, height=10, wrap="word", font="TkFixedFont", yscrollcommand=scroll.set
        )
        scroll.configure(command=text.yview)
        text.pack(fill="both", expand=True, padx=6, pady=6)
        text.insert("1.0", statement)
        text.configure(state="disabled")
        panel.bind("<Escape>", lambda _: close())
        panel.protocol("WM_DELETE_WINDOW", close)
        make_modal(panel, focus=text)

    def options(self) -> dict[str, str]:
        columns = [self.columns.get(i) for i in self.columns.curselection()]
        if not columns:
            raise ValueError("Choose at least one column.")
        values = {
            "sqlite_table": self.table.get(),
            "sqlite_columns": "\n".join(columns),
            "sqlite_sort": self.sort.get(),
            "sqlite_direction": "desc" if self.order.current() else "asc",
            "sqlite_limit": self.limit.get().strip(),
            "sqlite_match": "any" if self.match.current() else "all",
        }
        for i, (field, op, value) in enumerate(self.filters, 1):
            values[f"sqlite_filter_{i}"] = field.get()
            values[f"sqlite_compare_{i}"] = tuple(_OPERATORS)[op.current()]
            values[f"sqlite_value_{i}"] = value.get()
        return values

    def error(self, error: Exception) -> None:
        messagebox.showerror(
            self.say("Could not import catalog"),
            local_error(self.dialog, error),
            parent=self.dialog,
        )

    def execute(self) -> None:
        try:
            options = self.options()
        except ValueError as error:
            self.error(error)
            return
        alias, data = self.alias, self.data
        cancelled = Event()
        result: Future[bytes] = Future()

        def worker() -> None:
            try:
                if alias.startswith(web_postgres.PREFIX):
                    result.set_result(web_postgres.table_csv(alias, options, cancel=cancelled))
                else:
                    result.set_result(
                        web_sqlite.table_csv(
                            data, options["sqlite_table"], options, cancel=cancelled
                        )
                    )
            except Exception as error:
                result.set_exception(error)

        progress = tk.Toplevel(self.dialog)
        progress.title(self.say("Run query"))
        progress.transient(self.dialog)
        bar = ttk.Progressbar(progress, mode="indeterminate", length=240)
        bar.pack(padx=12, pady=12)
        bar.start()
        button = ttk.Button(progress, text=self.say("Cancel"), command=cancelled.set)
        button.pack(pady=(0, 10))
        progress.protocol("WM_DELETE_WINDOW", cancelled.set)
        progress.bind("<Escape>", lambda _: cancelled.set())
        make_modal(progress, focus=button)

        def done() -> None:
            if not result.done():
                progress.after(50, done)
                return
            progress.destroy()
            self.dialog.grab_set()
            if cancelled.is_set():
                return
            try:
                self.review(result.result())
            except _SERVICE_ERRORS as error:
                self.error(error)

        Thread(target=worker, daemon=True).start()
        progress.after(50, done)

    def review(self, data: bytes) -> None:
        service = self.window.service

        # Remapping always works against these exact bytes, without querying a live provider again.
        def read(columns: dict[str, str]) -> Catalog:
            with TemporaryDirectory(prefix="amc-query-") as directory:
                path = Path(directory) / "movies.csv"
                path.write_bytes(data)
                return service.for_review(
                    load_csv(path, columns=columns, metadata=service.catalog.metadata)
                )

        with TemporaryDirectory(prefix="amc-query-") as directory:
            path = Path(directory) / "movies.csv"
            path.write_bytes(data)
            headers = csv_headers(
                path, encoding="utf-8-sig", delimiter=",", metadata=service.catalog.metadata
            )
        incoming = read({})
        self.dialog.withdraw()
        review = ImportReview(self.window, incoming, headers, read, query=True)

        def back(event: tk.Event) -> None:
            if event.widget is review.dialog:
                if review.applied:
                    self.dialog.destroy()
                else:
                    self.dialog.deiconify()
                    self.dialog.grab_set()
                    self.run.focus_set()

        review.dialog.bind("<Destroy>", back, add="+")
