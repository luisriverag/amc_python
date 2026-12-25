"""Replace several script files as one step, and keep the versions they had before.

Every update first writes a small note that it has started, and a record with the old and
new content of each file. Only then do the files change. When the program stops in the
middle, the next use of the folder finds the note and puts all old files back.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import secrets
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .storage import _atomic_binary
from .write_guard import writing

VERSIONS = ".amc-script-versions"
KEPT = 10
_STARTED = "started.json"
_FORMAT = "amc-python-script-version"
_MAX_RECORD = 64 * 1024 * 1024
_ID = re.compile(r"[0-9]{8}T[0-9]{12}-[0-9a-f]{8}")
# Names that a record may write: a file of the folder, or a bundle of private units.
_NAME = re.compile(
    r"(?:\.amc-script-units/[0-9a-f]{24}\.json|[^/\\:<>\"|?*\x00-\x1f.][^/\\:\x00-\x1f]*)"
)
_SUFFIXES = (".ifs", ".ifs.bak", ".pas", ".json")


@dataclass(frozen=True)
class FileChange:
    """The content of one file before and after an update. None is no file."""

    name: str
    before: bytes | None
    after: bytes | None
    # Whether a person made this content, so that it must not be replaced without asking.
    before_own: bool = False
    after_own: bool = False


@dataclass(frozen=True)
class Version:
    id: str
    script: str
    # "update", "back" or "edit".
    kind: str
    source: str
    time: str
    files: tuple[FileChange, ...]

    def change(self, name: str) -> FileChange | None:
        return next((item for item in self.files if item.name == name), None)


def _path(folder: Path, name: str) -> Path:
    if not _NAME.fullmatch(name) or not name.casefold().endswith(_SUFFIXES):
        raise ValueError(f"This file name cannot be part of a script update: {name}")
    path = folder / name
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError(f"A script update does not follow links: {name}")
    return path


def read_file(folder: Path, name: str) -> bytes | None:
    """Return the content of a script file, or None when there is no such file."""
    try:
        return _path(folder, name).read_bytes()
    except FileNotFoundError:
        return None


def _put(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
        return
    with _atomic_binary(path) as stream:
        stream.write(data)


@contextmanager
def _locked(folder: Path) -> Iterator[None]:
    root = folder / VERSIONS
    if root.is_symlink():
        raise ValueError("The folder with older script versions must not be a link.")
    with ExitStack() as stack:
        try:
            stack.enter_context(writing(root / "update", None))
        except ValueError as error:
            raise ValueError("Another script update is running. Try again later.") from error
        yield


def _packed(data: bytes | None) -> str | None:
    return None if data is None else base64.b64encode(data).decode("ascii")


def _unpacked(value: object) -> bytes | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("invalid file content")
    return base64.b64decode(value, validate=True)


def _write_record(folder: Path, version: Version) -> None:
    document = {
        "format": _FORMAT,
        "version": 1,
        "script": version.script,
        "kind": version.kind,
        "source": version.source,
        "time": version.time,
        "files": [
            {
                "name": item.name,
                "before": _packed(item.before),
                "after": _packed(item.after),
                "before_own": item.before_own,
                "after_own": item.after_own,
            }
            for item in version.files
        ],
    }
    _put(folder / VERSIONS / f"{version.id}.json", json.dumps(document).encode("utf-8"))


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        raw = stream.read(_MAX_RECORD + 1)
    if len(raw) > _MAX_RECORD:
        raise ValueError("the record is too large")
    document = json.loads(raw)
    if not isinstance(document, dict):
        raise ValueError("the record has the wrong form")
    return document


def _read_record(folder: Path, version_id: str) -> Version:
    try:
        if not _ID.fullmatch(version_id):
            raise ValueError("the name is not valid")
        document = _read_json(folder / VERSIONS / f"{version_id}.json")
        texts = [document.get(key) for key in ("script", "kind", "source", "time")]
        files = document.get("files")
        if (
            document.get("format") != _FORMAT
            or document.get("version") != 1
            or not all(isinstance(text, str) for text in texts)
            or not isinstance(files, list)
        ):
            raise ValueError("the record has the wrong form")
        script, kind, source, time = map(str, texts)
        changes = []
        for item in files:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                raise ValueError("the record has the wrong form")
            _path(folder, item["name"])
            before, after = _unpacked(item.get("before")), _unpacked(item.get("after"))
            own = item.get("before_own") is True, item.get("after_own") is True
            changes.append(FileChange(item["name"], before, after, *own))
    except (OSError, ValueError, binascii.Error, RecursionError) as error:
        raise ValueError(f"An older script version cannot be read: {error}") from error
    return Version(version_id, script, kind, source, time, tuple(changes))


def _put_back(folder: Path, version: Version) -> list[str]:
    """Write the old files again. Return the names that someone else changed meanwhile."""
    left = []
    for item in version.files:
        path = _path(folder, item.name)
        current = read_file(folder, item.name)
        if current == item.before:
            continue
        if current != item.after:
            left.append(item.name)
            continue
        _put(path, item.before)
    return left


def _forget(folder: Path, version_id: str) -> None:
    root = folder / VERSIONS
    _put(root / _STARTED, None)
    with suppress(OSError):
        _put(root / f"{version_id}.json", None)


def recover(folder: Path) -> str:
    """Undo an update that was interrupted. Return the name of its script, or an empty text."""
    started = folder / VERSIONS / _STARTED
    if not started.exists():
        return ""
    with _locked(folder):
        try:
            version_id = _read_json(started).get("record")
        except FileNotFoundError:
            return ""  # Another program finished or undid the update.
        except ValueError as error:
            raise ValueError(f"The interrupted script update cannot be read: {error}") from error
        if (
            _ID.fullmatch(str(version_id))
            and not (folder / VERSIONS / f"{version_id}.json").exists()
        ):
            _put(started, None)  # It stopped before any file changed.
            return ""
        version = _read_record(folder, str(version_id))
        _put_back(folder, version)
        _forget(folder, version.id)
    return version.script


def replace_files(
    folder: Path,
    script: str,
    changes: Sequence[FileChange],
    *,
    kind: str = "update",
    source: str = "",
    check: Callable[[], object] | None = None,
) -> Version:
    """Write every change, or leave all files as they were.

    *check* runs after the files are written. When it raises, the old files come back.
    """
    recover(folder)
    now = datetime.now(timezone.utc)
    version = Version(
        f"{now:%Y%m%dT%H%M%S%f}-{secrets.token_hex(4)}",
        script,
        kind,
        source,
        now.isoformat(timespec="seconds"),
        tuple(item for item in changes if item.before != item.after),
    )
    with _locked(folder):
        for item in version.files:
            _path(folder, item.name)
            if read_file(folder, item.name) != item.before:
                raise ValueError(f"{item.name} changed on disk. Review the update again.")
        try:
            note = json.dumps({"record": version.id}).encode("ascii")
            _put(folder / VERSIONS / _STARTED, note)
            _write_record(folder, version)
            for item in version.files:
                _put(_path(folder, item.name), item.after)
            if check is not None:
                check()
            # Without this note the update is complete.
            _put(folder / VERSIONS / _STARTED, None)
        except BaseException:
            # When this fails too, the note stays and recover() tries again later.
            _put_back(folder, version)
            _forget(folder, version.id)
            raise
        _remove_old(folder, script)
    return version


def _ids(folder: Path) -> list[str]:
    try:
        names = [path.stem for path in (folder / VERSIONS).glob("*.json")]
    except OSError:
        return []
    return sorted((name for name in names if _ID.fullmatch(name)), reverse=True)


def all_versions(folder: Path) -> list[Version]:
    """Return the readable records, newest first."""
    found = []
    for version_id in _ids(folder):
        with suppress(ValueError):
            found.append(_read_record(folder, version_id))
    return found


def _remove_old(folder: Path, script: str) -> None:
    same = [item for item in all_versions(folder) if item.script.casefold() == script.casefold()]
    for version in same[KEPT:]:
        with suppress(OSError):
            _put(folder / VERSIONS / f"{version.id}.json", None)


def script_versions(folder: Path, name: str) -> list[Version]:
    """Return the older versions of a script, newest first.

    The copy that the editor keeps as ``.ifs.bak`` is one of them, when no record has it.
    """
    found = [item for item in all_versions(folder) if item.script.casefold() == name.casefold()]
    backup_name = str(Path(name).with_suffix(".ifs.bak"))
    backup, current = read_file(folder, backup_name), read_file(folder, name)
    known = {change.before for item in found if (change := item.change(name)) is not None}
    if backup is not None and backup != current and backup not in known:
        changed = datetime.fromtimestamp((folder / backup_name).stat().st_mtime, timezone.utc)
        change = FileChange(name, backup, current, True, True)
        time = changed.isoformat(timespec="seconds")
        found.insert(0, Version("backup", name, "edit", "", time, (change,)))
    return found


def file_origin(
    folder: Path, name: str, data: bytes, bundled: Path | None, versions: Sequence[Version]
) -> tuple[str, str]:
    """Return where the content of a file came from, and when.

    The first text is "bundled", "installed", "changed" (after an update) or "own".
    """
    if bundled is not None:
        with suppress(OSError):
            if (bundled / name).read_bytes() == data:
                return "bundled", ""
    for version in versions:
        change = version.change(name)
        if change is not None:
            if change.after != data:
                return "changed", version.time
            return ("own" if change.after_own else "installed"), version.time
    return "own", ""
