"""Cooperative cross-process exclusion for AMC Python catalog writers."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

Revision = tuple[int, int, int, int, int] | None


def revision(path: Path) -> Revision:
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


_active: ContextVar[tuple[Path, Revision] | None] = ContextVar("catalog_write", default=None)


def check_destination(path: Path) -> None:
    """Catch external edits made while preparing the replacement file."""
    guarded = _active.get()
    if guarded is not None and path == guarded[0] and revision(path) != guarded[1]:
        raise ValueError(
            "This catalog changed on disk. Reload it or use Save As to keep a separate copy."
        )


@contextmanager
def writing(path: Path, expected: Revision) -> Iterator[None]:
    """Lock a stable sibling because replacing the catalog changes its inode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(f".{path.name}.amc-lock")
    # Keep the empty file. Removing it could split waiters across two inodes.
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(lock, flags, 0o600), "r+b") as stream:
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(
                "Cannot lock this catalog for writing. Retry after the other save."
            ) from error
        token = _active.set((path, expected))
        try:
            check_destination(path)
            yield
        finally:
            _active.reset(token)
