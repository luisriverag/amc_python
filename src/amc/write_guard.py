"""Cooperative cross-process exclusion for AMC Python catalog writers."""

from __future__ import annotations

import errno
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

Revision = tuple[int, int, int, int, int] | None

_FULL = {errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)}
_REFUSED = {errno.EACCES, errno.EPERM, errno.EROFS}
_GONE = {errno.ENOENT, errno.ENOTDIR, errno.ENODEV, errno.ENXIO, errno.EIO}
# Some network drives have no file locks. The check of the file revision still works there.
_NO_LOCKS = {
    getattr(errno, name, errno.ENOSYS)
    for name in ("ENOLCK", "ENOTSUP", "EOPNOTSUPP", "ENOSYS", "EINVAL")
}


class CatalogChanged(ValueError):
    """Another program changed, moved or deleted the catalog since it was read."""


class SaveProblem(OSError):
    """A failed save, told in plain words."""

    text = ""

    def __str__(self) -> str:
        return self.text


_problem_classes: dict[type[OSError], type[SaveProblem]] = {OSError: SaveProblem}


def _problem_class(kind: type[OSError]) -> type[SaveProblem]:
    """Return a class that code for the original error still catches."""
    if kind not in _problem_classes:
        _problem_classes[kind] = type("SaveProblem", (SaveProblem, kind), {})
    return _problem_classes[kind]


def explain(error: OSError, path: Path, *, state: str = "") -> SaveProblem | None:
    """Describe a system error during a save. None means that there is nothing to add.

    *state* is a sentence about the file that is there now.
    """
    if isinstance(error, SaveProblem) or error.errno is None:
        return None
    if error.errno in _FULL or getattr(error, "winerror", None) == 112:
        reason = "The disk is full."
    elif error.errno in _REFUSED:
        reason = "The file or its folder is read-only, or another program uses it."
    elif error.errno in _GONE:
        reason = "The folder is not there. A drive may be disconnected."
    else:
        reason = "The system reported a problem."
    problem = _problem_class(type(error))(error.errno, error.strerror, error.filename)
    detail = error.strerror or type(error).__name__
    problem.text = f"Could not save {path.name}. {reason} ({detail}) {state}".strip()
    return problem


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
    if guarded is None or path != guarded[0]:
        return
    found = revision(path)
    if found == guarded[1]:
        return
    if found is None:
        raise CatalogChanged(
            "This catalog is not in its folder any more. It was moved or deleted, or its drive "
            "is disconnected. Use Save As to keep a copy."
        )
    raise CatalogChanged(
        "This catalog changed on disk. Reload it or use Save As to keep a separate copy."
    )


def _lock(stream) -> None:
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        if sys.platform != "win32" and error.errno in _NO_LOCKS:
            return
        raise ValueError(
            "Cannot lock this catalog for writing. Retry after the other save."
        ) from error


@contextmanager
def writing(path: Path, expected: Revision, *, explained: bool = True) -> Iterator[None]:
    """Lock a stable sibling because replacing the catalog changes its inode.

    A system error during the save is raised again with a readable message about this file.
    Work on several files turns that off, because the error can be about another one.
    """
    token = _active.set((path, expected))
    try:
        if expected is None:
            path.parent.mkdir(parents=True, exist_ok=True)
        elif not path.parent.is_dir():
            # Never create the folder of a drive that is gone.
            check_destination(path)
        lock = path.with_name(f".{path.name}.amc-lock")
        # Keep the empty file. Removing it could split waiters across two inodes.
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(lock, flags, 0o600), "r+b") as stream:
            _lock(stream)
            check_destination(path)
            yield
    except OSError as error:
        if not explained:
            raise
        problem = explain(error, path, state=_state(path, expected))
        if problem is None:
            raise
        raise problem from error
    finally:
        _active.reset(token)


def _state(path: Path, expected: Revision) -> str:
    try:
        found = revision(path)
    except OSError:
        return ""
    if found is None:
        return ""
    if found == expected:
        return "The last saved file is unchanged."
    return "The file may already have the new version. Reload it to see."
