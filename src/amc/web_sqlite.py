"""Read a bounded SQLite snapshot as a table for the ordinary CSV import review."""

from __future__ import annotations

import csv
import io
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

SUFFIXES = {".sqlite", ".sqlite3", ".db", ".db3"}
MAX_BYTES = 32 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 200
MAX_TABLES = 100
MAX_STEPS = 20_000_000


def _identifier(name: str) -> str:
    """Quote an identifier read from the database, never a user expression."""
    return '"' + name.replace('"', '""') + '"'


@contextmanager
def _snapshot(data: bytes) -> Iterator[sqlite3.Connection]:
    """There are no paths from the client, sidecar files or writable connections."""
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
                    return remaining <= 0

                db.set_progress_handler(budget, 1000)
                yield db
        except (sqlite3.Error, UnicodeError) as error:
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


def table_csv(data: bytes, requested: str) -> bytes:
    """Use a fixed SELECT over known ordinary columns, with a second size cap on CSV."""
    with _snapshot(data) as db:
        tables = _tables(db)
        if not requested:
            requested = (
                next(iter(tables))
                if len(tables) == 1
                else next((name for name in tables if name.casefold() == "movies"), "")
            )
        if requested not in tables:
            raise ValueError("Choose a listed SQLite table.")
        columns = tables[requested]

        def authorize(
            action: int,
            table: str | None,
            column: str | None,
            schema: str | None,
            source: str | None,
        ) -> int:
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
        fields = ", ".join(_identifier(column) for column in columns)
        query = f"SELECT {fields} FROM main.{_identifier(requested)} LIMIT ?"
        stream = io.BytesIO()
        with io.TextIOWrapper(stream, encoding="utf-8", newline="", write_through=True) as text:
            writer = csv.writer(text)
            writer.writerow(columns)
            for index, row in enumerate(db.execute(query, (MAX_ROWS + 1,))):
                if index >= MAX_ROWS:
                    raise ValueError("The SQLite table exceeds 50,000 rows or 32 MB.")
                writer.writerow("" if isinstance(value, bytes) else value for value in row)
                if stream.tell() > MAX_BYTES:
                    raise ValueError("The SQLite table exceeds 50,000 rows or 32 MB.")
            return stream.getvalue()
