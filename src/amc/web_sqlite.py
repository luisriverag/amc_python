"""Read a bounded SQLite snapshot as a table for the ordinary CSV import review."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import stat
import tempfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path
from threading import Event

SUFFIXES = {".sqlite", ".sqlite3", ".db", ".db3"}
MAX_BYTES = 32 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 200
POSTGRES_CELL_LIMIT = 16384
MAX_TABLES = 100
MAX_STEPS = 20_000_000


def _identifier(name: str) -> str:
    """Quote an identifier read from the database, never a user expression."""
    return '"' + name.replace('"', '""') + '"'


def check_cancel(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise InterruptedError from None


@contextmanager
def _snapshot(data: bytes, *, cancel: Event | None = None) -> Iterator[sqlite3.Connection]:
    """There are no paths from the client, sidecar files or writable connections."""
    check_cancel(cancel)
    if sqlite3.sqlite_version_info < (3, 37, 0):
        raise ValueError("SQLite imports require SQLite 3.37 or later.")
    if len(data) > MAX_BYTES or not data.startswith(b"SQLite format 3\0"):
        raise ValueError("Choose a valid SQLite database up to 32 MB.")
    with tempfile.TemporaryDirectory(prefix="amc-sqlite-") as directory:
        path = Path(directory) / "snapshot.sqlite"
        path.write_bytes(data)
        uri = path.as_uri() + "?mode=ro&immutable=1"
        try:
            with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA query_only=ON")
                # Connection.setlimit is available starting with Python 3.11.
                limit = getattr(db, "setlimit", None)
                if limit:
                    for key, maximum in (
                        ("SQLITE_LIMIT_LENGTH", 4 * 1024 * 1024),
                        ("SQLITE_LIMIT_ATTACHED", 0),
                        ("SQLITE_LIMIT_SQL_LENGTH", 256 * 1024),
                    ):
                        limit(getattr(sqlite3, key), maximum)
                remaining = MAX_STEPS

                def budget() -> bool:
                    nonlocal remaining
                    remaining -= 1000
                    return remaining <= 0 or (cancel is not None and cancel.is_set())

                db.set_progress_handler(budget, 1000)
                yield db
        except (sqlite3.Error, UnicodeError) as error:
            check_cancel(cancel)
            raise ValueError("Cannot read this SQLite database.") from error


def _tables(db: sqlite3.Connection) -> dict[str, list[str]]:
    # table_list distinguishes ordinary tables from views, shadow and virtual tables.
    tables: dict[str, list[str]] = {}
    for schema, name, kind, count, *_ in db.execute("PRAGMA main.table_list"):
        if schema != "main" or kind != "table" or name.lower().startswith("sqlite_"):
            continue
        if len(tables) >= MAX_TABLES or count > MAX_COLUMNS or len(name) > 200:
            raise ValueError("Too many SQLite tables or columns.")
        columns = []
        for _, column, declared, *_, hidden in db.execute(
            f"PRAGMA main.table_xinfo({_identifier(name)})"
        ):
            if hidden or "BLOB" in declared.upper():
                continue
            if len(column) > 200 or "\n" in column or "\r" in column:
                raise ValueError("Cannot read this SQLite database.")
            columns.append(column)
        if columns:
            tables[name] = columns
    if not tables:
        raise ValueError("No readable SQLite tables.")
    return dict(sorted(tables.items()))


def inspect_tables(data: bytes) -> dict[str, list[str]]:
    with _snapshot(data) as db:
        return _tables(db)


FILTERS = range(1, 4)
OPERATORS = {"eq": "=", "ne": "<>", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}
QUERY_FIELDS = (
    "sqlite_source",
    "sqlite_table",
    "sqlite_columns",
    "sqlite_match",
    "sqlite_sort",
    "sqlite_direction",
    "sqlite_limit",
    *(f"sqlite_{key}_{index}" for index in FILTERS for key in ("filter", "compare", "value")),
)


def sources() -> dict[str, Path]:
    """Only operator-configured aliases are accepted. Paths never enter a form."""
    try:
        config = json.loads(os.getenv("AMC_WEB_SQLITE_SOURCES") or "{}")
    except (ValueError, RecursionError):
        return {}
    if not isinstance(config, dict) or len(config) > 100:
        return {}
    return {
        label: Path(filename)
        for label, filename in config.items()
        if re.fullmatch(r"[\w .-]{1,80}", label)
        and label.strip(". ")
        and isinstance(filename, str)
        and "\x00" not in filename
        and Path(filename).is_absolute()
        and Path(filename).suffix.casefold() in SUFFIXES
    }


def read_source(alias: str) -> bytes:
    """Copy a stable closed regular file, never opening the original through SQLite."""
    path = sources().get(alias)
    if path is None:
        raise ValueError("Choose a listed SQLite source.")
    return read_file(path)


def read_file(path: Path) -> bytes:
    """Read a desktop-selected file or approved alias with the same snapshot limits."""
    try:

        def closed() -> bool:
            return not any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal"))

        if path.resolve(strict=True) != path or not path.is_file() or not closed():
            raise OSError
        flags = (
            os.O_RDONLY
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        with os.fdopen(os.open(path, flags), "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_BYTES:
                raise OSError
            data = stream.read(MAX_BYTES + 1)
            after = os.fstat(stream.fileno())
        if (
            len(data) != before.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or not closed()
            or not os.path.samestat(before, path.lstat())
        ):
            raise OSError
        return data
    except (OSError, ValueError, RuntimeError):
        raise ValueError("Use a closed, readable SQLite source up to 32 MB.") from None


def _decimal(value: str) -> Decimal:
    if (
        not isinstance(value, str)
        or len(value) > 128
        or not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", value)
    ):
        raise ValueError("Choose a numeric column with only decimal numbers or nulls.")
    return Decimal(value)


def _compare_decimal(a: str, b: str) -> int:
    left, right = Decimal(a), Decimal(b)
    return (left > right) - (left < right)


def select_query(
    table: str,
    available: list[str],
    options: Mapping[str, str],
    *,
    postgres_schema: str = "",
    clauses: dict[str, str] | None = None,
    numeric_column: str = "",
) -> tuple[str, list[str | int], list[str], bool]:
    """Build the query from validated column names and fixed SQL fragments only."""

    def column(name: str) -> str:
        if name not in available:
            raise ValueError("Choose listed SQLite columns.")
        return _identifier(name)

    # Desktop Access exports are text. Compare one explicitly selected field
    # numerically without rewriting the projection or losing leading zeros.
    if numeric_column and (postgres_schema or numeric_column not in available):
        raise ValueError("Choose listed SQLite columns.")

    def comparable(name: str) -> str:
        return column(name) + (
            " COLLATE AMC_DECIMAL" if numeric_column and name == numeric_column else ""
        )

    selected = options.get("sqlite_columns", "").splitlines() or available
    if len(selected) > MAX_COLUMNS or len(set(selected)) != len(selected):
        raise ValueError("Choose listed SQLite columns.")
    bind = "%s" if postgres_schema else "?"
    if postgres_schema:
        # PostgreSQL identifiers come from the server's restricted source definition.
        projection = ", ".join(
            f"left({column(name)}::text, {POSTGRES_CELL_LIMIT + 1})" for name in selected
        )
        target = f"ONLY {_identifier(postgres_schema)}.{_identifier(table)}"
    else:
        projection = ", ".join(column(name) for name in selected)
        target = f"main.{_identifier(table)}"
    query = f"SELECT {projection} FROM {target}"
    match = options.get("sqlite_match", "all")
    direction = options.get("sqlite_direction", "asc")
    if match not in {"all", "any"} or direction not in {"asc", "desc"}:
        raise ValueError("Choose a listed SQLite comparison or order.")
    parameters: list[str | int] = []
    conditions = []
    for i in FILTERS:
        field = options.get(f"sqlite_filter_{i}", "")
        operation = options.get(f"sqlite_compare_{i}", "eq")
        value = options.get(f"sqlite_value_{i}", "")
        if not field and not value:
            continue
        key = column(field)
        if len(value) > 1024:
            raise ValueError("Use up to 1024 characters per SQLite filter.")
        if operation in OPERATORS:
            if numeric_column and field == numeric_column:
                _decimal(value)
            conditions.append(f"{comparable(field)} {OPERATORS[operation]} {bind}")
            parameters.append(value)
        elif operation == "contains":
            conditions.append(
                f"strpos({key}::text, %s) > 0" if postgres_schema else f"instr({key}, ?) > 0"
            )
            parameters.append(value)
        elif operation in {"null", "not_null"} and not value:
            conditions.append(key + (" IS NULL" if operation == "null" else " IS NOT NULL"))
        else:
            raise ValueError("Choose a listed SQLite comparison or order.")
    where = (" AND " if match == "all" else " OR ").join(conditions)
    if clauses is not None:
        clauses.update({"FROM": target, "WHERE": where})
    if conditions:
        query += " WHERE " + where
    if order := options.get("sqlite_sort"):
        query += " ORDER BY " + comparable(order) + (" DESC" if direction == "desc" else " ASC")
    limit = options.get("sqlite_limit", "")
    if limit and (not re.fullmatch("[0-9]{1,5}", limit) or not 1 <= int(limit) <= MAX_ROWS):
        raise ValueError("Enter a SQLite row limit between 1 and 50000.")
    parameters.append(int(limit) if limit else MAX_ROWS + 1)
    return query + " LIMIT " + bind, parameters, selected, bool(conditions)


def table_csv(
    data: bytes,
    requested: str,
    options: Mapping[str, str] | None = None,
    *,
    cancel: Event | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    numeric_column: str = "",
) -> bytes:
    """Use a fixed SELECT over known ordinary columns, with a second size cap on CSV."""
    with _snapshot(data, cancel=cancel) as db:
        tables = _tables(db)
        check_cancel(cancel)
        if not requested:
            requested = (
                next(iter(tables))
                if len(tables) == 1
                else next((name for name in tables if name.casefold() == "movies"), "")
            )
        if requested not in tables:
            raise ValueError("Choose a listed SQLite table.")
        columns = tables[requested]
        query, parameters, selected, filtered = select_query(
            requested, columns, options or {}, numeric_column=numeric_column
        )

        def authorize(
            action: int,
            table: str | None,
            column: str | None,
            schema: str | None,
            source: str | None,
        ) -> int:
            if action == sqlite3.SQLITE_FUNCTION and column == "instr" and source is None:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK
            if (
                action == sqlite3.SQLITE_READ
                and table == requested
                and column in columns
                and schema == "main"
                and source is None
            ):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        db.set_authorizer(authorize)
        if numeric_column:
            # Validate the whole column before collation, including rows a
            # limit might hide. Never treat non-numeric text as zero.
            source = f"SELECT {_identifier(numeric_column)} FROM main.{_identifier(requested)}"
            for (cell,) in db.execute(source):
                check_cancel(cancel)
                if cell is not None:
                    _decimal(cell)
            db.create_collation("AMC_DECIMAL", _compare_decimal)
        stream = io.BytesIO()
        with io.TextIOWrapper(stream, encoding="utf-8", newline="", write_through=True) as text:
            writer = csv.writer(text)
            writer.writerow(selected)
            found = False
            for index, row in enumerate(db.execute(query, parameters)):
                found = True
                if index >= MAX_ROWS:
                    raise ValueError("The SQLite table exceeds 50,000 rows or 32 MB.")
                writer.writerow("" if isinstance(value, bytes) else value for value in row)
                if stream.tell() > MAX_BYTES:
                    raise ValueError("The SQLite table exceeds 50,000 rows or 32 MB.")
                if progress is not None:
                    progress(index + 1, 0, "")
                check_cancel(cancel)
            check_cancel(cancel)
            if not found and filtered:
                raise ValueError("No rows match the SQLite filters.")
            return stream.getvalue()
