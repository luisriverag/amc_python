"""Optional, editor-only PostgreSQL reads from explicitly configured tables."""

from __future__ import annotations

import csv
import importlib
import io
import json
import os
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass
from threading import BoundedSemaphore, Event, Thread
from typing import Any

from .web_sqlite import (
    MAX_BYTES,
    MAX_COLUMNS,
    MAX_ROWS,
    POSTGRES_CELL_LIMIT,
    check_cancel,
    select_query,
)

PREFIX = "postgres:"
_BUSY = BoundedSemaphore(2)
_FAILED = "Could not read the configured PostgreSQL source."
_TOO_LARGE = "PostgreSQL import exceeds 50000 rows, 32 MB or 16384 characters per cell."
_NAME = re.compile(r"[\w .-]{1,63}")
# Accept scalar built-in fields only. Exclude views, foreign tables and computed fields.
_METADATA = """
SELECT a.attname
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON c.relnamespace = n.oid
JOIN pg_catalog.pg_attribute a ON c.oid = a.attrelid
JOIN pg_catalog.pg_type t ON t.oid = a.atttypid
WHERE n.nspname = %s AND c.relname = %s AND c.relkind = 'r'
AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = ''
AND t.typnamespace = 'pg_catalog'::regnamespace
AND t.typname IN ('text','varchar','bpchar','int2','int4','int8','float4','float8',
                  'numeric','bool','date','timestamp','timestamptz','uuid')
"""


@dataclass(frozen=True)
class Source:
    host: str
    database: str
    user: str
    table: str
    columns: list[str]
    port: int = 5432
    schema: str = "public"

    def valid(self) -> bool:
        return bool(
            isinstance(self.host, str)
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", self.host)
            and type(self.port) is int
            and 1 <= self.port <= 65535
            and isinstance(self.columns, list)
            and 1 <= len(self.columns) <= MAX_COLUMNS
            and all(
                isinstance(s, str)
                and _NAME.fullmatch(s)
                and s.strip(". ")
                and len(s.encode()) <= 63
                for s in (self.database, self.user, self.schema, self.table, *self.columns)
            )
            and len(set(self.columns)) == len(self.columns)
        )


def sources() -> dict[str, Source]:
    """Never use a browser-supplied host, DSN, role, table, column definition or password."""
    try:
        config = json.loads(os.getenv("AMC_WEB_POSTGRES_SOURCES") or "{}")
        if not isinstance(config, dict) or len(config) > 100:
            return {}
        sources = {}
        for name, options in config.items():
            source = Source(**options)
            if _NAME.fullmatch(name) and name.strip(". ") and source.valid():
                sources[PREFIX + name] = source
        return sources
    except (TypeError, ValueError, RecursionError):
        return {}


def inspect_tables(alias: str) -> dict[str, list[str]]:
    """Expose the permitted projection without disclosing connection details."""
    source = sources().get(alias)
    if not source:
        raise ValueError("Choose a listed PostgreSQL source.")
    return {alias.removeprefix(PREFIX): source.columns}


def _connect(source: Source) -> Any:
    driver = importlib.import_module("psycopg")
    password = os.getenv("AMC_WEB_POSTGRES_PASSWORD")
    if not password:
        raise ValueError(_FAILED)
    return driver.connect(
        host=source.host,
        port=source.port,
        dbname=source.database,
        user=source.user,
        password=password,
        sslmode="verify-full",
        sslrootcert="system",
        gssencmode="disable",
        connect_timeout=5,
        options="-c default_transaction_read_only=on -c search_path=pg_catalog "
        "-c statement_timeout=15000 -c lock_timeout=2000 "
        "-c idle_in_transaction_session_timeout=15000",
    )


@contextmanager
def _interrupt_on_cancel(db: Any, cancel: Event | None) -> Iterator[None]:
    """Interrupt a blocked metadata read or sort even before the first row arrives."""
    if cancel is None:
        yield
        return
    check_cancel(cancel)
    finished = Event()

    def watch() -> None:
        while not finished.wait(0.05):
            if cancel.is_set():
                # psycopg 3.2+ uses a separate connection for cancellation. If it
                # fails, the server's statement timeout still bounds the read.
                with suppress(Exception):
                    db.cancel_safe(timeout=1.0)
                return

    watcher = Thread(target=watch, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        finished.set()
        watcher.join()


def table_csv(
    alias: str,
    options: Mapping[str, str],
    *,
    cancel: Event | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> bytes:
    check_cancel(cancel)
    source = sources().get(alias)
    if not source or options.get("sqlite_table") not in (None, "", alias.removeprefix(PREFIX)):
        raise ValueError("Choose a listed PostgreSQL source.")
    try:
        query, params, columns, _ = select_query(
            source.table, source.columns, options, postgres_schema=source.schema
        )
    except ValueError:
        raise ValueError("Check the PostgreSQL columns, filters and row limit.") from None
    if not _BUSY.acquire(blocking=False):
        raise ValueError("PostgreSQL imports are busy. Try again shortly.")
    try:
        with _connect(source) as db, _interrupt_on_cancel(db, cancel):
            db.read_only = True
            with db.cursor() as cursor:
                cursor.execute(_METADATA, (source.schema, source.table))
                if not set(source.columns).issubset({name for (name,) in cursor}):
                    raise ValueError(_FAILED)
                check_cancel(cancel)
                stream = io.BytesIO()
                with io.TextIOWrapper(
                    stream, encoding="utf-8", newline="", write_through=True
                ) as text:
                    writer = csv.writer(text)
                    writer.writerow(columns)
                    count = 0
                    with closing(cursor.stream(query, params)) as rows:
                        for count, row in enumerate(rows, 1):
                            if count > MAX_ROWS or any(
                                v is not None and len(v) > POSTGRES_CELL_LIMIT for v in row
                            ):
                                raise OverflowError
                            writer.writerow(row)
                            if stream.tell() > MAX_BYTES:
                                raise OverflowError
                            if progress is not None:
                                progress(count, 0, "")
                            check_cancel(cancel)
                    check_cancel(cancel)
                    if not count:
                        raise LookupError
                    return stream.getvalue()
    except InterruptedError:
        raise InterruptedError from None
    except ModuleNotFoundError:
        raise ValueError("Install the PostgreSQL import option on the server.") from None
    except OverflowError:
        raise ValueError(_TOO_LARGE) from None
    except LookupError:
        raise ValueError("No matching rows in this PostgreSQL source.") from None
    except Exception:
        check_cancel(cancel)
        # Driver errors can contain credentials, hostnames, SQL and row contents.
        raise ValueError(_FAILED) from None
    finally:
        _BUSY.release()
