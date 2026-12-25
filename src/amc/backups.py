"""Find, check and keep the backup copies of a catalog."""

from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from .errors import CatalogError
from .maintenance import fingerprint, verified_backup
from .native import NATIVE_HEADER_SIZE, NATIVE_HEADERS
from .storage import (
    _atomic_binary,
    _atomic_text,
    _looks_like_json,
    _read_prefix,
    copy_catalog,
    is_working_file,
    load,
    save_working_catalog,
)
from .write_guard import writing

UNREADABLE = (CatalogError, ValueError, TypeError, OSError, RecursionError, KeyError)
KINDS = {
    "automatic": "Automatic, before a change",
    "batch": "Before the last large change",
    "previous": "Previous version of the file",
    "restore": "Kept before a restore",
    "sync": "Kept before a sync",
    "named": "Made by a person",
    "file": "Copy in another folder",
    "archive": "Portable archive",
}
_AUTOMATIC = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9]{6}")
_KEPT = re.compile(r"before-restore-([0-9]{8}-[0-9]{6}-[0-9]{6})(?:-bak)?")
_SYNC = re.compile(r"sync-([0-9]{8}-[0-9]{6})-[0-9a-f]{8}")
_ARCHIVE = re.compile(r"amc-([0-9]{8}T[0-9]{12})Z\.zip")
_ARCHIVE_FOLDER = re.compile(r"[0-9a-f]{16}")
_STAMP = "%Y%m%d-%H%M%S-%f"
_PLACES = 50
_moments = Lock()
_last_moment = datetime.min.replace(tzinfo=timezone.utc)
_FOLDER_FILES = 500


@dataclass(frozen=True)
class BackupCopy:
    path: Path
    kind: str
    made: datetime
    size: int
    state: str = "unchecked"  # Or "good" or "damaged".
    movies: int | None = None
    problem: str = ""

    @property
    def key(self) -> str:
        """A name for forms. It is only compared with listed copies, never used as a path."""
        return f"{self.kind}:{self.path.name}"


def backup_folder(catalog: Path) -> Path:
    return catalog.parent / ".amc-backups" / catalog.name


def named_folder(catalog: Path) -> Path:
    return catalog.parent / f".{catalog.name}-backups"


def previous_file(catalog: Path) -> Path:
    """Return the copy that a save in JSON keeps. AMC files use the original ``.bak`` name."""
    return catalog.with_name(catalog.name + ".bak")


def moment() -> datetime:
    """Return the time in UTC, and never the same one twice.

    Some clocks move in steps of many milliseconds. A second copy in one step must not take the
    name of the first.
    """
    global _last_moment
    with _moments:
        now = datetime.now(timezone.utc)
        if timedelta(0) <= _last_moment - now < timedelta(seconds=1):
            now = _last_moment + timedelta(microseconds=1)
        _last_moment = now
        return now


def stamp() -> str:
    return moment().astimezone().strftime(_STAMP)


# What AMC Python knows about the copies. Everything still works without this file.


def _info_file(catalog: Path) -> Path:
    return catalog.parent / ".amc-backups" / f"{catalog.name}.info"


def _read_info(catalog: Path) -> dict:
    try:
        data = json.loads(_info_file(catalog).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        data = None
    data = data if isinstance(data, dict) else {}
    copies = data.get("copies")
    places = data.get("places")
    return {
        "copies": {
            name: item
            for name, item in (copies.items() if isinstance(copies, dict) else ())
            if isinstance(item, dict)
            and all(type(item.get(key)) is int for key in ("size", "movies"))
            and isinstance(item.get("sha256"), str)
        },
        "places": [
            item for item in (places if isinstance(places, list) else ()) if isinstance(item, str)
        ][:_PLACES],
    }


def _write_info(catalog: Path, info: dict) -> None:
    info["copies"] = {name: item for name, item in info["copies"].items() if os.path.exists(name)}
    with suppress(OSError, ValueError), _atomic_text(_info_file(catalog)) as stream:
        json.dump({"version": 1, **info}, stream, ensure_ascii=False, indent=1)


def _record(copy: Path, movies: int) -> dict[str, object]:
    return {"size": copy.stat().st_size, "movies": movies, "sha256": fingerprint(copy).hex()}


def remember(catalog: Path, copy: Path, movies: int) -> None:
    """Note a verified copy, so that a later check is fast and the copy can be found again."""
    try:
        record = _record(copy, movies)
    except OSError:
        return
    info = _read_info(catalog)
    info["copies"][str(copy.absolute())] = record
    place = str(copy.absolute().parent)
    if not _beside(catalog, copy):
        info["places"] = [place, *(item for item in info["places"] if item != place)][:_PLACES]
    _write_info(catalog, info)


def _beside(catalog: Path, copy: Path) -> bool:
    folders = (backup_folder(catalog), named_folder(catalog))
    return copy.absolute().parent in {folder.absolute() for folder in folders}


def known_place(catalog: Path, folder: Path) -> bool:
    """Tell whether an earlier backup of this catalog went to this folder."""
    return str(folder.absolute()) in _read_info(catalog)["places"]


def lost_places(catalog: Path) -> list[Path]:
    """Return folders with earlier backups that cannot be reached now."""
    lost = [Path(item) for item in _read_info(catalog)["places"] if not os.path.isdir(item)]
    # Dated archives are in a folder of their own inside the one that a person chose.
    return [path.parent if _ARCHIVE_FOLDER.fullmatch(path.name) else path for path in lost]


def check_folder(folder: Path, catalog: Path) -> None:
    """Refuse to create the folder of a drive that is not connected."""
    if folder.is_dir():
        return
    home = catalog.absolute().parent
    if home.is_dir() and home in folder.absolute().parents:
        return
    raise ValueError(
        f"The folder {folder} is not there. Connect its drive or choose another folder. "
        "No backup was made."
    )


# Copies that are made before the catalog changes.


def keep_snapshot(catalog: Path, movies: int, limit: int) -> None:
    """Copy the catalog before a change. Old copies go only after the new one is verified."""
    folder = backup_folder(catalog)
    if limit <= 0:
        verified_backup(catalog, folder / ("before-batch" + catalog.suffix))
        return
    target = folder / f"{stamp()}{catalog.suffix}"
    verified_backup(catalog, target)
    info = _read_info(catalog)
    with suppress(OSError):
        info["copies"][str(target.absolute())] = _record(target, movies)
    # A clock that was wrong can give older copies a later name.
    others = [item for item in automatic_copies(catalog) if item != target]
    kept = 1
    for old in reversed(others):
        if not _whole(old, info["copies"].get(str(old.absolute()))):
            continue  # A damaged copy does not count, and nothing deletes it.
        kept += 1
        if kept > limit:
            with suppress(OSError):
                old.unlink()
    _write_info(catalog, info)


def keep_previous(catalog: Path) -> None:
    """Keep the last version of a JSON catalog, as the original program does with ``.bak``."""
    with catalog.open("rb") as source, _atomic_binary(previous_file(catalog)) as copy:
        shutil.copyfileobj(source, copy)


def keep_whole(catalog: Path) -> Path:
    """Keep the exact file before a restore replaces it, also when it is damaged."""
    target = backup_folder(catalog) / f"before-restore-{stamp()}{catalog.suffix}"
    _copy_exactly(catalog, target)
    return target


def _copy_exactly(source: Path, target: Path) -> None:
    with source.open("rb") as stream, _atomic_binary(target) as copy:
        shutil.copyfileobj(stream, copy)
    if fingerprint(source) != fingerprint(target):
        raise ValueError("The copy of the current catalog is not complete. Nothing was changed.")


def protect(target: Path) -> None:
    """Keep an existing file that a new catalog is about to replace.

    A damaged file must not take the place of a good ``.bak`` copy.
    """
    if not target.exists():
        return
    try:
        load(target)
    except UNREADABLE:
        keep_whole(target)
        older = target.with_suffix(".bak")
        if target.suffix.casefold() == ".amc" and older.is_file():
            _copy_exactly(
                older, backup_folder(target) / f"before-restore-{stamp()}-bak{target.suffix}"
            )
        return
    if is_working_file(target) and not writes_native(target):
        keep_previous(target)


def writes_native(catalog: Path) -> bool:
    """Tell whether a save uses the native writer, which keeps its own ``.bak``."""
    return catalog.suffix.casefold() == ".amc" and not (
        catalog.exists() and _looks_like_json(_read_prefix(catalog))
    )


# The list of copies.


def automatic_copies(catalog: Path) -> list[Path]:
    """Return the dated copies of a catalog, oldest first."""
    return [
        path
        for path in _files(backup_folder(catalog))
        if path.suffix == catalog.suffix and _AUTOMATIC.fullmatch(path.stem)
    ]


def _files(folder: Path) -> list[Path]:
    try:
        found = sorted(folder.iterdir())
    except OSError:
        return []
    return [path for path in found if path.is_file() and not path.is_symlink()]


def list_copies(
    catalog: Path, folders: Iterable[Path] = (), *, nearby_only: bool = False
) -> list[BackupCopy]:
    """Return the copies of a catalog, newest first. Nothing is read or checked yet.

    Includes the places of earlier backups. *folders* adds others, such as a drive that
    has another path now. *nearby_only* leaves out everything outside the catalog folder.
    """
    found: dict[Path, str] = {}
    for path in _files(backup_folder(catalog)):
        if path.suffix != catalog.suffix:
            continue
        if _AUTOMATIC.fullmatch(path.stem):
            found[path] = "automatic"
        elif path.stem == "before-batch":
            found[path] = "batch"
        elif _KEPT.fullmatch(path.stem):
            found[path] = "restore"
        elif _SYNC.fullmatch(path.stem):
            found[path] = "sync"
    previous = {previous_file(catalog)}
    if catalog.suffix.casefold() == ".amc":
        previous.add(catalog.with_suffix(".bak"))
    for path in previous:
        if path.is_file() and not path.is_symlink():
            found[path] = "previous"
    for path in _files(named_folder(catalog)):
        if path.suffix in {catalog.suffix, ".json"}:
            found[path] = "named"
    if not nearby_only:
        info = _read_info(catalog)
        places = [Path(item) for item in info["places"]]
        recorded = {Path(name) for name in info["copies"]}
        for path in recorded:
            if path.is_file():
                found.setdefault(path, _kind(path))
        for folder in (*places, *folders):
            for path in _catalog_files(folder, everything=folder in folders):
                if path.absolute() != catalog.absolute():
                    found.setdefault(path.absolute(), _kind(path))
    copies = [copy for path, kind in found.items() if (copy := _describe(path, kind))]
    return sorted(copies, key=lambda copy: (copy.made, copy.path.name), reverse=True)


def _kind(path: Path) -> str:
    return "archive" if path.suffix.casefold() == ".zip" else "file"


def _catalog_files(folder: Path, *, everything: bool) -> list[Path]:
    """Return archives in a folder and, when a person chose it, also catalog files."""
    try:
        inside = [
            path
            for path in folder.iterdir()
            if path.is_dir() and not path.is_symlink() and _ARCHIVE_FOLDER.fullmatch(path.name)
        ]
    except OSError:
        return []
    paths = _files(folder)
    for child in inside if everything else ():
        paths += _files(child)
    found = []
    for path in paths[:_FOLDER_FILES]:
        suffix = path.suffix.casefold()
        if _ARCHIVE.fullmatch(path.name) or (everything and suffix == ".zip"):
            found.append(path)
        elif everything and suffix in {".json", ".amc", ".bak"} and _starts_like_catalog(path):
            found.append(path)
    return found


def _starts_like_catalog(path: Path) -> bool:
    try:
        prefix = _read_prefix(path)
    except OSError:
        return False
    return prefix[:NATIVE_HEADER_SIZE] in NATIVE_HEADERS or b'"format": "amc-python"' in prefix


def _describe(path: Path, kind: str) -> BackupCopy | None:
    try:
        details = path.stat()
        made = datetime.fromtimestamp(details.st_mtime)
    except (OSError, OverflowError, ValueError):
        return None
    with suppress(ValueError, OSError, OverflowError):
        # The name keeps the date when a copy moves to another drive.
        if match := _ARCHIVE.fullmatch(path.name):
            utc = datetime.strptime(match[1], "%Y%m%dT%H%M%S%f").replace(tzinfo=timezone.utc)
            made = utc.astimezone().replace(tzinfo=None)
        elif kind == "automatic":
            made = datetime.strptime(path.stem, _STAMP)
        elif match := _KEPT.fullmatch(path.stem):
            made = datetime.strptime(match[1], _STAMP)
        elif match := _SYNC.fullmatch(path.stem):
            made = datetime.strptime(match[1], "%Y%m%d-%H%M%S")
    return BackupCopy(path, kind, made, details.st_size)


def find_copy(catalog: Path, key: str) -> BackupCopy:
    """Return the nearby copy with this key."""
    for copy in list_copies(catalog, nearby_only=True):
        if copy.key == key:
            return copy
    raise ValueError("This backup is not there any more. Open the list again.")


# Checks.


def check_copy(catalog: Path, copy: BackupCopy) -> BackupCopy:
    """Read a copy and say whether it is good. A known checksum makes this fast."""
    name = str(copy.path.absolute())
    record = _read_info(catalog)["copies"].get(name)
    try:
        if (
            record
            and _whole(copy.path, record)
            and fingerprint(copy.path).hex() == record["sha256"]
        ):
            return replace(copy, state="good", movies=record["movies"], problem="")
        movies = count_movies(copy.path)
    except UNREADABLE as error:
        problem = (isinstance(error, OSError) and error.strerror) or str(error)
        return replace(copy, state="damaged", movies=None, problem=problem)
    if not _is_moving(copy):
        remember_check(catalog, copy.path, movies)
    return replace(copy, state="good", movies=movies, problem="")


def _is_moving(copy: BackupCopy) -> bool:
    """Tell whether every change replaces this file, so that a checksum is of no use."""
    return copy.kind in {"previous", "batch"}


def remember_check(catalog: Path, copy: Path, movies: int) -> None:
    if not _info_file(catalog).parent.is_dir():
        return  # Looking at a list does not create folders.
    info = _read_info(catalog)
    with suppress(OSError):
        info["copies"][str(copy.absolute())] = _record(copy, movies)
        _write_info(catalog, info)


def count_movies(path: Path) -> int:
    """Read a whole catalog or archive, and return its number of movies."""
    if path.suffix.casefold() == ".zip":
        from .portable import read_archive

        return len(read_archive(path))
    return len(load(path))


def _whole(path: Path, record: dict | None) -> bool:
    """Look at the size, or the start and the end, of a copy. This does not read it all."""
    try:
        size = path.stat().st_size
        if record is not None:
            return size == record["size"]
        prefix = _read_prefix(path)
        if prefix[:NATIVE_HEADER_SIZE] in NATIVE_HEADERS:
            return size > NATIVE_HEADER_SIZE
        with path.open("rb") as stream:
            stream.seek(max(0, size - 64))
            end = stream.read().rstrip()
    except OSError:
        return False
    return _looks_like_json(prefix) and end.endswith((b"}", b"]"))


def newest_good(catalog: Path, copies: Iterable[BackupCopy] | None = None) -> BackupCopy | None:
    """Return the newest copy that can be read."""
    for copy in list_copies(catalog) if copies is None else copies:
        checked = copy if copy.state != "unchecked" else check_copy(catalog, copy)
        if checked.state == "good":
            return checked
    return None


def size_text(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    amount = size / 1024
    for unit in ("KB", "MB"):
        if amount < 1024:
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} GB"


def restored_file(source: Path, destination: Path) -> None:
    """Put a backup at *destination*. Other formats are converted to a working catalog."""
    if source.suffix.casefold() == ".zip":
        raise ValueError(
            "This is a portable archive. Restore it to a new folder with Portable Collection."
        )
    if is_working_file(source):
        copy_catalog(source, destination)
    else:
        save_working_catalog(load(source), destination)


def new_copy(source: Path, target: Path) -> None:
    """Restore a backup as a new catalog file. An existing file is never replaced."""
    if target.exists() or target.is_symlink():
        raise ValueError("Choose a new file for the restored catalog.")
    if target.suffix.casefold() not in {".json", ".amc"}:
        raise ValueError("Use the ending .json or .amc for the restored catalog.")
    if not target.absolute().parent.is_dir():
        raise ValueError(f"The folder {target.parent} is not there.")
    with writing(target, None):
        restored_file(source, target)
