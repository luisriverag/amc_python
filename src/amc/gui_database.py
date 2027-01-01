"""Read-only desktop database import through the ordinary column and merge review."""

from __future__ import annotations

import hashlib
import re
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace
from datetime import date
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from . import access_import, web_postgres, web_sqlite
from .catalog import Catalog
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .gui_import import ImportReview
from .preferences import save_preferences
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


# Only this small grammar is accepted. The provider receives the same validated
# column names and bound parameters as it does from the filter controls.
_IDENTIFIER = r'(?:"(?:[^"]|"")+"|\[(?:[^\]]|\]\])+\]|\w+)'
_LITERAL = r"""(?:'(?:[^']|'')*'|"(?:[^"]|"")*"|#(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})#|[+-]?\d+(?:\.\d+)?)"""
_ITEM = re.compile(_LITERAL)
_FROM = re.compile(rf"({_IDENTIFIER})(?:\s+AS\s+({_IDENTIFIER}))?", re.I)
_TERM = re.compile(
    rf"(?:(?P<table>{_IDENTIFIER})\s*\.\s*)?(?P<field>{_IDENTIFIER})\s*"
    r"(?:(?P<null>IS\s+(?:NOT\s+)?NULL)\b|"
    rf"(?P<not_in>NOT\s+)?IN\s*\(\s*(?P<items>{_LITERAL}(?:\s*,\s*{_LITERAL}){{0,2}})\s*\)|"
    rf"(?P<not_between>NOT\s+)?BETWEEN\s+(?P<lower>{_LITERAL})\s+AND\s+(?P<upper>{_LITERAL})|"
    rf"(?P<op><>|<=|>=|=|<|>|LIKE\b|CONTAINS\b)\s*(?P<value>{_LITERAL}))",
    re.I,
)


def _identifier(name: str) -> str:
    if name.startswith('"'):
        return name[1:-1].replace('""', '"')
    if name.startswith("["):
        return name[1:-1].replace("]]", "]")
    return name


def _listed(name: str, choices: list[str]) -> str:
    if name in choices:
        return name
    matches = [item for item in choices if item.casefold() == name.casefold()]
    return matches[0] if len(matches) == 1 else ""


def _value(text: str) -> str:
    value = text
    if text.startswith(("'", '"')):
        quote = text[0]
        value = text[1:-1].replace(quote * 2, quote)
    elif text.startswith("#"):
        try:
            if "/" in text:
                month, day, year = map(int, text[1:-1].split("/"))
                return date(year, month, day).isoformat()
            return date.fromisoformat(text[1:-1]).isoformat()
        except ValueError:
            raise ValueError("Choose a listed SQLite comparison or order.") from None
    if len(value) > 1024:
        raise ValueError("Use up to 1024 characters per SQLite filter.")
    return value


def parse_conditions(
    text: str, columns: list[str], qualifier: str = ""
) -> tuple[bool, list[tuple[str, str, str]]]:
    """Parse a flat WHERE expression without executing any of its text."""
    text = text.strip()
    join = ""
    terms: list[tuple[str, str, str]] = []
    ops = {v: k for k, v in web_sqlite.OPERATORS.items()}
    ops.update(CONTAINS="contains", LIKE="like")
    # Access query designer adds redundant grouping to exported WHERE text.
    # A single connector across all terms makes flattening it lossless.
    depth = 0
    while text:
        while text.startswith("("):
            depth += 1
            if depth > 16:
                raise ValueError("Choose a listed SQLite comparison or order.")
            text = text[1:].lstrip()
        match = _TERM.match(text)
        if not match or len(terms) >= len(web_sqlite.FILTERS):
            raise ValueError("Choose a listed SQLite comparison or order.")
        if match["table"] and _identifier(match["table"]).casefold() != qualifier.casefold():
            raise ValueError("Choose a listed SQLite table.")
        name = _listed(_identifier(match["field"]), columns)
        if not name:
            raise ValueError("Choose listed SQLite columns.")
        if match["null"]:
            op = "not_null" if len(match["null"].split()) == 3 else "null"
            value = ""
        elif match["items"]:
            items = [_value(item[0]) for item in _ITEM.finditer(match["items"])]
            if len(terms) + len(items) > len(web_sqlite.FILTERS):
                raise ValueError("Choose a listed SQLite comparison or order.")
            # NOT IN is a conjunction of inequalities. Keep each literal bound.
            if len(items) > 1:
                connector = "AND" if match["not_in"] else "OR"
                if join and join != connector:
                    raise ValueError("Choose a listed SQLite comparison or order.")
                join = connector
            op = "ne" if match["not_in"] else "eq"
            terms.extend((name, op, item) for item in items[:-1])
            value = items[-1]
        elif match["lower"]:
            negated = bool(match["not_between"])
            connector = "OR" if negated else "AND"
            if (join and join != connector) or len(terms) + 2 > len(web_sqlite.FILTERS):
                raise ValueError("Choose a listed SQLite comparison or order.")
            join = connector
            terms.append((name, "lt" if negated else "ge", _value(match["lower"])))
            op, value = ("gt" if negated else "le"), _value(match["upper"])
        else:
            op = ops[match["op"].upper()]
            value = _value(match["value"])
            if op == "like":
                # Only a literal substring fits the bound CONTAINS operator.
                if not re.fullmatch(r"\*[^*?#\[\]]+\*", value):
                    raise ValueError("Choose a listed SQLite comparison or order.")
                op, value = "contains", value[1:-1]
        terms.append((name, op, value))
        text = text[match.end() :]
        while depth and text.lstrip().startswith(")"):
            depth -= 1
            text = text.lstrip()[1:]
        if text:
            separator = re.match(r"\s+(AND|OR)\s+(?=\S)", text, re.I)
            if not separator or join and join != separator[1].upper():
                raise ValueError("Choose a listed SQLite comparison or order.")
            join = separator[1].upper()
            text = text[separator.end() :]
    if depth:
        raise ValueError("Choose a listed SQLite comparison or order.")
    return join == "OR", terms


class DatabaseImport:
    """Build a bounded query from listed columns and parameters, never SQL text."""

    def __init__(self, window: CatalogWindow, path: Path | None = None) -> None:
        self.window = window
        self.dialog = d = tk.Toplevel(window)
        d.transient(window.winfo_toplevel())
        say = self.say
        d.title(say("Import Database"))
        self.body = body = ttk.Frame(d, padding=12)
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
        actions.grid(row=8, column=0, columnspan=3, sticky="e", pady=(6, 0))
        self.numeric_label = ttk.Label(group, text=say("Numeric column"))
        self.numeric = ttk.Combobox(group, state="readonly", width=16)
        self.numeric.bind("<<ComboboxSelected>>", lambda _: self.refresh_clauses())
        ttk.Button(actions, text=say("Clear filters"), command=self.clear_filters).pack(side="left")
        self.sql = ttk.Button(
            actions, text=say("Preview SQL"), command=self.preview, state="disabled"
        )
        self.sql.pack(side="left", padx=4)
        self.edit = ttk.Button(
            actions, text=say("Edit query"), command=self.edit_query, state="disabled"
        )
        self.edit.pack(side="left")
        self.run = ttk.Button(body, text=say("Run query"), command=self.execute, state="disabled")
        self.run.grid(row=3, column=2, sticky="ew")
        ttk.Button(body, text=say("Cancel"), command=d.destroy).grid(
            row=3, column=1, sticky="e", padx=6
        )
        self.status = ttk.Label(body, text=say("SQLite, Access or PostgreSQL"))
        self.status.grid(row=3, column=0, sticky="w")
        saved = ttk.Frame(body)
        saved.grid(row=6, column=0, columnspan=3, sticky="w", pady=(5, 0))
        self.save = ttk.Button(
            saved, text=say("Remember query"), command=self.remember, state="disabled"
        )
        self.save.pack(side="left")
        self.forget = ttk.Button(
            saved,
            text=say("Forget query"),
            command=self.clear_saved,
            state="normal" if window._preferences.database_query else "disabled",
        )
        self.forget.pack(side="left", padx=5)
        self.notice = ttk.Label(saved, wraplength=340)
        self.notice.pack(side="left")
        self._query_keys()
        self.inline = ttk.Button(
            body,
            text=say("Edit inline"),
            command=lambda: self.edit_query(inline=True),
            state="disabled",
        )
        self.inline.grid(row=4, column=2, rowspan=2, sticky="ew")
        self._clause_inputs: list[tk.StringVar] = []
        self.clauses: dict[str, tk.StringVar] = {}
        for i, name in enumerate(("FROM", "WHERE"), 4):
            self.clauses[name] = tk.StringVar(d)
            ttk.Label(body, text=name).grid(row=i, column=0, sticky="w")
            clause = ttk.Entry(
                body, state="readonly", textvariable=self.clauses[name], font="TkFixedFont"
            )
            clause.grid(row=i, column=1, sticky="ew", pady=1)
            clause.bind("<Double-1>", partial(self._edit_clause, name))
        for widget in (self.match, *(w for row in self.filters for w in row)):
            var = tk.StringVar(d, value=widget.get())
            widget.configure(textvariable=var)
            var.trace_add("write", self.refresh_clauses)
            self._clause_inputs.append(var)
        self.set_source()
        make_modal(d, focus=self.source)
        if path:
            self.reload()

    def _edit_clause(self, name: str, event: tk.Event) -> str:
        self.edit_query(inline=True, focus=name)
        return "break"

    def _query_keys(self) -> None:
        self.dialog.bind("<Escape>", lambda _: self.dialog.destroy())
        self.dialog.bind("<F5>", lambda _: self.reload())
        self.dialog.bind("<Control-Return>", lambda _: self.run.invoke())

    def say(self, label: str) -> str:
        return local(self.window, label)

    def set_source(self) -> None:
        self.source.configure(
            values=(str(self.path) if self.path else self.say("Database source"), *self.sources[1:])
        )
        self.source.current(0)

    def choose(self) -> None:
        chosen = pick(
            self.window,
            "import",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=self.say("Database source"),
            filetypes=(
                (self.say("Database source"), "*.db *.db3 *.sqlite *.sqlite3 *.mdb *.accdb"),
                (self.say("SQLite database"), "*.db *.db3 *.sqlite *.sqlite3"),
                (self.say("Access database"), "*.mdb *.accdb"),
            ),
        )
        if chosen:
            self.path = Path(chosen)
            self.set_source()
            self.reload()

    def reload(self) -> None:
        self.alias = self.sources[self.source.current()]
        self.numeric.grid_remove()
        self.numeric_label.grid_remove()
        self.run.state(["disabled"])
        self.save.state(["disabled"])
        self.notice.configure(text="")
        self.clear_filters()
        self.sql.state(["disabled"])
        self.edit.state(["disabled"])
        self.inline.state(["disabled"])
        for var in self.clauses.values():
            var.set("")
        self.tables = {}
        self.data = b""
        old = self.table.get()
        self.status.configure(text=self.say("SQLite, Access or PostgreSQL"))
        self.table.set("")
        self.table.configure(values=())
        self.columns.delete(0, "end")
        if self.path and self._access:

            def loaded(data: bytes) -> None:
                self.tables = web_sqlite.inspect_tables(data)
                self.data = data
                self.status.configure(text=self.say("Access snapshot · text columns"))
                self.numeric_label.grid(row=7, column=0, sticky="w")
                self.numeric.grid(row=7, column=1, columnspan=2, sticky="ew")
                self._list_tables(old)

            self._background(
                "Read Access tables", partial(access_import.snapshot, self.path), loaded
            )
            return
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
        self._list_tables(old)

    def _list_tables(self, old: str) -> None:
        self.table.configure(values=tuple(self.tables))
        saved = dict(self.window._preferences.database_query)
        if saved and saved.get("source") == self._source_key():
            try:
                self._validate(saved)
            except ValueError:
                self.notice.configure(text=self.say("Saved query no longer matches this database."))
            else:
                self._apply_options(saved)
                self.notice.configure(text=self.say("Saved query restored. Review before running."))
                return
        self.table.set(
            old
            if old in self.tables
            else next(
                (name for name in self.tables if name.lower() == "movies"), next(iter(self.tables))
            )
        )
        self.set_table()

    def _source_key(self) -> str:
        # Remember one query without retaining the file path or a server URL.
        identity = self.alias or str(self.path.absolute() if self.path else "")
        return hashlib.sha256(identity.encode("utf-8", "surrogatepass")).hexdigest()

    @property
    def _access(self) -> bool:
        return bool(
            not self.alias and self.path and self.path.suffix.casefold() in access_import.SUFFIXES
        )

    def _validate(self, options: dict[str, str]) -> str:
        table = options.get("sqlite_table", "")
        if table not in self.tables:
            raise ValueError("Choose a listed SQLite table.")
        if not options.get("sqlite_columns"):
            raise ValueError("Choose at least one column.")
        if options.get("numeric_column") and not self._access:
            raise ValueError("Choose listed SQLite columns.")
        statement, *_ = web_sqlite.select_query(
            table,
            self.tables[table],
            options,
            numeric_column=options.get("numeric_column", ""),
            postgres_schema="…" if self.alias.startswith(web_postgres.PREFIX) else "",
        )
        return statement

    def remember(self) -> None:
        try:
            options = self.options()
            self._validate(options)
        except ValueError as exc:
            self.error(exc)
            return
        if not messagebox.askyesno(
            self.say("Remember query"),
            self.say(
                "Replace the last query? Filter values will be saved in plain text in your preferences."
            ),
            parent=self.dialog,
            default="no",
        ):
            return
        options["source"] = self._source_key()
        self._write_saved(options)

    def clear_saved(self) -> None:
        self._write_saved({})

    def _write_saved(self, options: dict[str, str]) -> None:
        preferences = replace(
            self.window._preferences, database_query=tuple(sorted(options.items()))
        )
        try:
            save_preferences(preferences, self.window.preferences_path)
        except OSError as exc:
            messagebox.showerror(
                self.say("Preferences"), local_error(self.dialog, exc), parent=self.dialog
            )
            return
        self.window._preferences = preferences
        self.notice.configure(text=self.say("Query remembered.") if options else "")
        self.forget.state(["!disabled" if options else "disabled"])

    def _apply_options(self, options: dict[str, str]) -> None:
        """Only restore names and values which passed the provider's query builder."""
        self.table.set(options["sqlite_table"])
        self.set_table()
        chosen = set(options["sqlite_columns"].splitlines())
        self.columns.selection_clear(0, "end")
        for index, name in enumerate(self.tables[self.table.get()]):
            if name in chosen:
                self.columns.selection_set(index)
        self.numeric.set(options.get("numeric_column", ""))
        self.sort.set(options.get("sqlite_sort", ""))
        self.order.current(int(options.get("sqlite_direction") == "desc"))
        self.limit.delete(0, "end")
        self.limit.insert(0, options.get("sqlite_limit", ""))
        self.match.current(int(options.get("sqlite_match") == "any"))
        for i, (field, op, value) in enumerate(self.filters, 1):
            name = options.get(f"sqlite_filter_{i}", "")
            if name:
                field.set(name)
                op.current(tuple(_OPERATORS).index(options.get(f"sqlite_compare_{i}", "eq")))
                value.insert(0, options.get(f"sqlite_value_{i}", ""))
        self.refresh_clauses()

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
        self.numeric.configure(values=("", *names))
        self.numeric.set("")
        self.sort.configure(values=("", *names))
        self.sort.current(0)
        self.run.state(["!disabled"])
        self.save.state(["!disabled"])
        self.sql.state(["!disabled"])
        self.edit.state(["!disabled"])
        self.inline.state(["!disabled"])
        self.refresh_clauses()

    def clear_filters(self) -> None:
        for field, op, value in self.filters:
            if field.cget("values"):
                field.current(0)
            op.current(0)
            value.delete(0, "end")
        self.match.current(0)
        self.order.current(0)
        self.numeric.set("")
        self.sort.set("")
        self.limit.delete(0, "end")
        self.refresh_clauses()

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
                    numeric_column=self.numeric.get(),
                )
            except _SERVICE_ERRORS:
                parts.clear()
        for key, var in self.clauses.items():
            var.set(parts.get(key, ""))

    def edit_query(self, *, inline: bool = False, focus: str = "WHERE") -> None:
        if self.table.get() not in self.tables:
            return
        host = self.dialog if inline else tk.Toplevel(self.dialog)
        if inline:
            self.body.pack_forget()
        else:
            host.transient(self.dialog)
            host.title(self.say("Edit query"))
        panel = ttk.Frame(host, padding=6)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(1, weight=1)
        source = ttk.Combobox(panel, values=tuple(self.tables), width=54)
        source.set(self.table.get())
        where = ttk.Entry(panel, width=54, font="TkFixedFont")
        for index, (name, box) in enumerate((("FROM", source), ("WHERE", where))):
            ttk.Label(panel, text=name).grid(row=index, column=0, padx=8)
            box.grid(row=index, column=1, sticky="ew", padx=8, pady=5)
        terms = []
        for field, op, value in self.filters:
            if not field.get():
                continue
            key = tuple(_OPERATORS)[op.current()]
            column = '"' + field.get().replace('"', '""') + '"'
            token = _OPERATORS[key].upper()
            operand = (
                "" if key in ("null", "not_null") else " '" + value.get().replace("'", "''") + "'"
            )
            terms.append(f"{column} {token}{operand}")
        where.insert(0, (" OR " if self.match.current() else " AND ").join(terms))
        ttk.Label(
            panel,
            text=self.say(
                "Up to three conditions joined by AND or OR. Quote text with single quotes."
            ),
            wraplength=460,
        ).grid(row=2, columnspan=2, padx=8, sticky="w")

        ttk.Label(panel, text="SELECT").grid(row=3, column=0, padx=8, sticky="nw")
        holder = ttk.Frame(panel)
        holder.grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        columns = tk.Listbox(holder, height=5, selectmode="extended", exportselection=False)
        scroll = ttk.Scrollbar(holder, command=columns.yview)
        scroll.pack(side="right", fill="y")
        columns.configure(yscrollcommand=scroll.set)
        columns.pack(fill="both", expand=True)

        ordering = ttk.Frame(panel)
        ordering.grid(row=5, columnspan=2, sticky="ew", padx=8, pady=4)
        ttk.Label(ordering, text=self.say("Sort order")).pack(side="left")
        sort = ttk.Combobox(ordering, state="readonly", width=18)
        sort.pack(side="left", padx=4)
        direction = ttk.Combobox(ordering, values=self.order["values"], state="readonly", width=14)
        direction.current(self.order.current())
        direction.pack(side="left")
        ttk.Label(ordering, text=self.say("Row limit")).pack(side="left", padx=6)
        limit = ttk.Entry(ordering, width=8)
        limit.insert(0, self.limit.get())
        limit.pack(side="left")
        numeric = ttk.Combobox(panel, state="readonly", width=16) if self._access else None
        if numeric is not None:
            ttk.Label(panel, text=self.say("Numeric column")).grid(
                row=6, column=0, sticky="w", padx=8
            )
            numeric.grid(row=6, column=1, sticky="w", padx=8)
        preview = ttk.Label(panel, wraplength=500, font="TkFixedFont")
        preview.grid(row=7, columnspan=2, sticky="w", padx=8)

        def source_fields() -> tuple[str, str]:
            name = source.get()
            if name in self.tables:
                return name, name
            name = name.strip()
            if not self.alias.startswith(web_postgres.PREFIX) and name[:5].lower() == "main.":
                name = name[5:]
            match = _FROM.fullmatch(name)
            if not match:
                table = _listed(name, list(self.tables))
                return table, table
            table = _listed(_identifier(match[1]), list(self.tables))
            return table, _identifier(match[2]) if match[2] else table

        shown_table = ""

        def list_fields(*_args: object) -> None:
            nonlocal shown_table
            table, _ = source_fields()
            if table == shown_table:
                return
            shown_table = table
            columns.delete(0, "end")
            names = self.tables.get(table, [])
            if numeric is not None:
                numeric.configure(values=("", *names))
                numeric.set(self.numeric.get() if table == self.table.get() else "")
            sort.configure(values=("", *names))
            sort.set(self.sort.get() if table == self.table.get() else "")
            if names:
                columns.insert("end", *names)
                if table == self.table.get():
                    for index in self.columns.curselection():
                        columns.selection_set(index)
                else:
                    columns.selection_set(0, "end")

        source.bind("<<ComboboxSelected>>", list_fields)
        source.bind("<KeyRelease>", list_fields)
        list_fields()

        def insert_field() -> None:
            if columns.size():
                field = columns.get("active")
                where.insert("insert", '"' + field.replace('"', '""') + '" ')
                where.focus_set()

        ttk.Button(panel, text=self.say("Insert field"), command=insert_field).grid(
            row=4, column=1, sticky="w", padx=8
        )

        def close() -> None:
            if inline:
                panel.destroy()
                host.unbind("<Return>")
                self._query_keys()
                self.body.pack(fill="both", expand=True)
                self.inline.focus_set()
            else:
                host.destroy()
                self.dialog.grab_set()

        def apply(*, preview_only: bool = False, run: bool = False) -> None:
            table, qualifier = source_fields()
            try:
                if table not in self.tables:
                    raise ValueError("Choose a listed SQLite table.")
                if shown_table != table:
                    list_fields()
                selected = columns.curselection()
                if not selected:
                    raise ValueError("Choose at least one column.")
                any_match, rows = parse_conditions(where.get(), self.tables[table], qualifier)
                options = self._query_options(
                    table,
                    [columns.get(i) for i in selected],
                    sort.get(),
                    direction.current(),
                    limit.get(),
                    any_match,
                    rows,
                    numeric.get() if numeric is not None else "",
                )
                statement = self._validate(options)
                if preview_only:
                    preview.configure(text=statement)
                    return
            except ValueError as exc:
                messagebox.showerror(self.say("Edit query"), local_error(host, exc), parent=host)
                return
            self._apply_options(options)
            close()
            if run:
                self.execute()

        actions = ttk.Frame(panel)
        actions.grid(row=8, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(
            actions, text=self.say("Preview SQL"), command=lambda: apply(preview_only=True)
        ).pack(side="left")
        ttk.Button(actions, text=self.say("Cancel"), command=close).pack(side="left", padx=6)
        ttk.Button(actions, text=self.say("Apply"), command=apply).pack(side="left")
        host.bind("<Escape>", lambda _event: close())
        host.bind("<Return>", lambda _event: apply())
        if inline:
            ttk.Button(actions, text=self.say("Run query"), command=lambda: apply(run=True)).pack(
                side="left", padx=6
            )
            # Validate the visible draft before running it. F5 only previews.
            host.bind("<F5>", lambda _event: apply(preview_only=True))
            host.bind("<Control-Return>", lambda _event: apply(run=True))
            (source if focus == "FROM" else where).focus_set()
        else:
            host.protocol("WM_DELETE_WINDOW", close)
            make_modal(host, focus=where)

    def preview(self) -> None:
        """Show placeholders only. Resolve provider names on the server at execution."""
        try:
            statement = self._validate(self.options())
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
        return self._query_options(
            self.table.get(),
            columns,
            self.sort.get(),
            self.order.current(),
            self.limit.get(),
            bool(self.match.current()),
            [
                (field.get(), tuple(_OPERATORS)[op.current()], value.get())
                for field, op, value in self.filters
            ],
            self.numeric.get(),
        )

    @staticmethod
    def _query_options(
        table: str,
        columns: list[str],
        sort: str,
        descending: int,
        limit: str,
        any_match: bool,
        rows: list[tuple[str, str, str]],
        numeric_column: str = "",
    ) -> dict[str, str]:
        if not columns:
            raise ValueError("Choose at least one column.")
        values = {
            "sqlite_table": table,
            "sqlite_columns": "\n".join(columns),
            "sqlite_sort": sort,
            "sqlite_direction": "desc" if descending else "asc",
            "sqlite_limit": limit.strip(),
            "sqlite_match": "any" if any_match else "all",
        }
        if numeric_column:
            values["numeric_column"] = numeric_column
        for i, (field, op, value) in enumerate(rows, 1):
            values[f"sqlite_filter_{i}"] = field
            values[f"sqlite_compare_{i}"] = op
            values[f"sqlite_value_{i}"] = value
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

        def read(cancel: Event) -> bytes:
            if alias.startswith(web_postgres.PREFIX):
                return web_postgres.table_csv(alias, options, cancel=cancel)
            return web_sqlite.table_csv(
                data,
                options["sqlite_table"],
                options,
                cancel=cancel,
                numeric_column=options.get("numeric_column", ""),
            )

        self._background("Run query", read, self.review)

    def _background(
        self, title: str, read: Callable[[Event], bytes], on_success: Callable[[bytes], None]
    ) -> None:
        cancelled = Event()
        result: Future[bytes] = Future()

        def worker() -> None:
            try:
                result.set_result(read(cancelled))
            except Exception as error:
                result.set_exception(error)

        progress = tk.Toplevel(self.dialog)
        progress.title(self.say(title))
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
                on_success(result.result())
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
