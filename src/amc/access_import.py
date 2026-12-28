"""Desktop Access import through a private, bounded snapshot of local tables.

Only the selected database copy goes to MDB Tools. No Access SQL, linked
tables, macros, schema statements or saved queries are executed.
"""

from __future__ import annotations

import csv
import io
import os
import secrets
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from . import web_sqlite as limits

SUFFIXES = {".mdb", ".accdb"}
_INVALID = "Cannot read this Access database. Check the format and size limits."


def _program(name: str) -> Path:
    """Never look in the catalog or process working directory implicitly."""
    filename = name + (".exe" if os.name == "nt" else "")
    for entry in os.get_exec_path():
        directory = Path(entry)
        if directory.is_absolute():
            program = directory / filename
            if program.is_file() and os.access(program, os.X_OK):
                return program
    raise ValueError("Install MDB Tools on PATH or export the Access table as CSV.")


def _output(program: Path, args: list[str], maximum: int, cancel: Event, deadline: float) -> bytes:
    limits.check_cancel(cancel)
    if time.monotonic() >= deadline:
        raise ValueError(_INVALID)
    with subprocess.Popen(
        [str(program), *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        finished = Event()

        def watch() -> None:
            while not finished.wait(0.1):
                if cancel.is_set() or time.monotonic() >= deadline:
                    process.kill()
                    break

        watcher = Thread(target=watch, daemon=True)
        watcher.start()
        try:
            assert process.stdout is not None
            raw = process.stdout.read(maximum + 1)
            if len(raw) > maximum:
                process.kill()
            status = process.wait()
        finally:
            finished.set()
            watcher.join()
    limits.check_cancel(cancel)
    if status or len(raw) > maximum:
        raise ValueError(_INVALID)
    return raw


def _identifier(name: str) -> str:
    if not name or len(name) > 200 or not name.isprintable():
        raise ValueError(_INVALID)
    return '"' + name.replace('"', '""') + '"'


def _convert(db: sqlite3.Connection, table: str, data: bytes, null: str, cancel: Event) -> None:
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    names = next(rows, [])
    if not names or len(names) > limits.MAX_COLUMNS:
        raise ValueError(_INVALID)
    columns = ", ".join(_identifier(name) + " TEXT" for name in names)
    target = _identifier(table)
    db.execute(f"CREATE TABLE {target} ({columns})")
    insert = f"INSERT INTO {target} VALUES (" + ", ".join("?" for _ in names) + ")"
    for index, row in enumerate(rows):
        limits.check_cancel(cancel)
        if (
            index >= limits.MAX_ROWS
            or len(row) != len(names)
            or any("\0" in value for value in row)
        ):
            raise ValueError(_INVALID)
        db.execute(insert, tuple(None if cell == null else cell for cell in row))


def snapshot(path: Path, cancel: Event) -> bytes:
    """Return a SQLite snapshot for the same validated queries as other imports."""
    limits.check_cancel(cancel)
    tables, export = _program("mdb-tables"), _program("mdb-export")
    lock = path.with_suffix(".laccdb" if path.suffix.casefold() == ".accdb" else ".ldb")
    try:
        if path.suffix.casefold() not in SUFFIXES or path.is_symlink() or lock.exists():
            raise ValueError
        data = limits.read_file(path.resolve(strict=True))
        if lock.exists() or data[4:19] not in (b"Standard Jet DB", b"Standard ACE DB"):
            raise ValueError
    except (ValueError, RuntimeError, OSError):
        raise ValueError("Choose a closed Access database up to 32 MB.") from None
    with TemporaryDirectory(prefix="amc-access-") as directory:
        source = Path(directory) / ("source" + path.suffix)
        source.write_bytes(data)
        target = Path(directory) / "review.sqlite"
        deadline = time.monotonic() + 30
        names = (
            _output(tables, ["-t", "table", "-1", "--", str(source)], 128 * 1024, cancel, deadline)
            .decode("utf-8")
            .splitlines()
        )
        if not names or len(names) > limits.MAX_TABLES:
            raise ValueError(_INVALID)
        remaining = limits.MAX_BYTES
        null = secrets.token_hex(16)
        try:
            with closing(sqlite3.connect(target)) as db:
                db.execute("PRAGMA page_size=4096")
                db.execute(f"PRAGMA max_page_count={limits.MAX_BYTES // 4096}")
                db.execute("PRAGMA trusted_schema=OFF")
                for name in names:
                    if name.casefold().startswith(("sqlite_", "msys")):
                        raise ValueError(_INVALID)
                    raw = _output(
                        export,
                        [
                            "-b",
                            "strip",
                            "-D",
                            "%Y-%m-%d",
                            "-T",
                            "%Y-%m-%d %H:%M:%S",
                            "-0",
                            null,
                            "--",
                            str(source),
                            name,
                        ],
                        remaining,
                        cancel,
                        deadline,
                    )
                    remaining -= len(raw)
                    _convert(db, name, raw, null, cancel)
                db.commit()
        except (sqlite3.Error, csv.Error, UnicodeError) as error:
            raise ValueError(_INVALID) from error
        return target.read_bytes()
