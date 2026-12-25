"""Review a script update with its shared units, and install both as one step."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path

from .script_runtime import (
    _MAX_UNIT_BUNDLE,
    _load_program,
    _pinned_units,
    _unit_bundle,
    decode_script_source,
    validate_catalog_script,
)
from .script_versions import (
    FileChange,
    Version,
    all_versions,
    file_origin,
    read_file,
    recover,
    replace_files,
    script_versions,
)
from .scripts import script_metadata

PUBLISHER = "update.antp.be"
# What to do with a unit that several scripts can share.
UNIT_CHOICES = {
    "private": "Use the new copy only for this script",
    "shared": "Use the new copy for all scripts",
    "keep": "Keep the copy that is installed",
}
ORIGINS = {
    "bundled": "Supplied with AMC Python",
    "installed": "Installed from the publisher",
    "changed": "Changed on this computer",
    "own": "Added or changed on this computer",
    "missing": "Not installed",
}
_NONE = Path("no units here")


class ChangedFilesError(ValueError):
    """An update would replace files that a person changed. Ask first."""

    def __init__(self, names: tuple[str, ...]) -> None:
        super().__init__(f"These files were changed on this computer: {', '.join(names)}")
        self.names = names


@dataclass(frozen=True)
class UnitReview:
    """A shared unit of the new script."""

    name: str
    filename: str
    # The copy that the script uses now, and the copy of the publisher when it is different.
    current: bytes | None
    new: bytes | None
    # Where the current copy came from: a key of ORIGINS, and the time of its update.
    origin: tuple[str, str]
    # The current copy belongs to this script alone.
    private: bool
    # The other scripts of the folder that use the shared copy.
    users: tuple[str, ...]
    note: str = ""

    @property
    def choices(self) -> tuple[str, ...]:
        """Return the possible choices. The first one is the safe default."""
        if self.new is None:
            return ("keep",)
        return ("private", "shared") if self.current is None else ("private", "shared", "keep")


@dataclass(frozen=True)
class UpdateReview:
    folder: Path
    bundled: Path | None
    name: str
    # The installed copy, or None when the update adds the first copy to this folder.
    current: bytes | None
    # The copy that the differences start from, and where it is.
    compared: bytes
    compared_with: str
    new: bytes
    origin: tuple[str, str]
    units: tuple[UnitReview, ...]

    @property
    def is_new(self) -> bool:
        """Whether there is anything to install."""
        return not _same(self.compared, self.new) or any(
            unit.new is not None for unit in self.units
        )

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.new).hexdigest()

    def versions(self) -> tuple[str, str]:
        """Return the version texts of the old and the new script."""
        path = Path(self.name)
        found = [script_metadata(data, path).version for data in (self.compared, self.new)]
        return found[0], found[1]


def _plain(data: bytes) -> str:
    return decode_script_source(data).replace("\r\n", "\n").replace("\r", "\n")


def _same(first: bytes, second: bytes) -> bool:
    return _plain(first) == _plain(second)


def check_download(data: bytes, name: str) -> bytes:
    """Refuse a reply that cannot be Pascal source, with a clear message."""
    start = data[:512].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if not start:
        raise ValueError(f"The publisher sent an empty file for {name}.")
    if start.startswith((b"<!doctype", b"<html", b"<?xml", b"<head")) or b"\0" in data:
        raise ValueError(f"The publisher did not send a script file for {name}.")
    return data


def _shared_file(folder: Path | None, unit: str) -> Path | None:
    """Return the file of a shared unit in one folder. Its name can have capitals."""
    if folder is None or not folder.is_dir():
        return None
    found = [
        path
        for path in folder.iterdir()
        if path.suffix.casefold() == ".pas" and path.stem.casefold() == unit
    ]
    if len(found) > 1:
        raise ValueError(f"The scripts folder has more than one unit with the name {unit}.")
    return found[0] if found else None


def _unit_filename(unit: str, data: bytes) -> str:
    """Return the file name with the capitals that the unit itself uses."""
    match = re.search(r"(?im)^\s*unit\s+([a-z_][a-z0-9_]*)\s*;", _plain(data))
    return f"{match[1] if match and match[1].casefold() == unit else unit}.pas"


def _load(source: str, folder: Path, bundled: Path | None, units: dict[str, str]) -> set[str]:
    """Check a script with its units, and return the names of the units."""
    names: dict[str, str] = {}
    try:
        _load_program(source, folder, bundled, hashes=names, pinned_units=units)
    except RecursionError as error:
        raise ValueError("Script nesting limit reached.") from error
    return set(names)


def _other_scripts(
    folder: Path, script: str, bundled: Path | None
) -> dict[str, tuple[str, dict[str, str], set[str]]]:
    """Return the source, private units and shared units of the other scripts that work."""
    found = {}
    if not folder.is_dir():
        return {}
    for path in sorted(folder.iterdir()):
        if path.suffix.casefold() != ".ifs" or path.name.casefold() == script.casefold():
            continue
        try:
            source = decode_script_source(path.read_bytes())
            private = _pinned_units(path, source)
            names = _load(source, folder, bundled, private)
        except (OSError, ValueError):
            continue  # It does not work now, so the update cannot break it.
        found[path.name] = (source, private, names - private.keys())
    return found


def review_update(
    path: Path,
    folder: Path,
    payload: bytes,
    fetch: Callable[[str], bytes],
    *,
    bundled: Path | None = None,
) -> UpdateReview:
    """Compare a downloaded script and its units with the installed copies.

    *path* is the script that the person selected, and *folder* is where the update goes.
    *fetch* downloads a unit by name. Nothing is written or run.
    """
    folder = folder.resolve()
    bundled = bundled.resolve() if bundled is not None else None
    recover(folder)
    name = path.name
    new = check_download(payload, name)
    source = decode_script_source(new)
    current = read_file(folder, name)
    destination = folder / name
    compared, old_path = (path.read_bytes(), path) if current is None else (current, destination)
    old_units = _pinned_units(old_path, decode_script_source(compared))
    versions = all_versions(folder)

    def installed(unit: str) -> tuple[bytes | None, bool, Path | None]:
        if unit in old_units:
            return old_units[unit].encode("utf-8"), True, None
        file = _shared_file(folder, unit) or _shared_file(bundled, unit)
        return (file.read_bytes(), False, file) if file is not None else (None, False, None)

    downloaded: dict[str, bytes] = {}
    notes: dict[str, str] = {}

    def unit_source(unit: str) -> str:
        local, _private, _file = installed(unit)
        if unit not in notes and unit not in downloaded:
            try:
                downloaded[unit] = check_download(fetch(unit), f"{unit}.pas")
            except ValueError as error:
                if local is None:
                    raise
                notes[unit] = str(error)
        if unit in notes:
            assert local is not None
            return decode_script_source(local)
        return decode_script_source(downloaded[unit])

    def needed() -> set[str]:
        # The runtime has its own copy of this unit, but a file in the folder comes first.
        local = installed("stringutils1")[0]
        pinned = {"stringutils1": decode_script_source(local)} if local is not None else {}
        names: dict[str, str] = {}
        try:
            _load_program(
                source, _NONE, None, hashes=names, pinned_units=pinned, fetch_unit=unit_source
            )
        except RecursionError as error:
            raise ValueError("Script nesting limit reached.") from error
        return names.keys() & (downloaded.keys() | notes.keys())

    try:
        used = needed()
    except ValueError as error:
        # A new unit that cannot be used must not stop an update that works without it.
        doubtful = [unit for unit in downloaded if installed(unit)[0] is not None]
        if not doubtful:
            raise
        for unit in doubtful:
            notes[unit] = str(error)
            del downloaded[unit]
        used = needed()

    others = _other_scripts(folder, name, bundled)
    units = []
    for unit in sorted(used):
        local, private, file = installed(unit)
        fresh = downloaded.get(unit)
        if fresh is not None and local is not None and _same(local, fresh):
            fresh = None
        shared = _shared_file(folder, unit)
        filename = shared.name if shared else file.name if file else ""
        origin = ("missing", "")
        if private:
            origin = ("installed", "")
        elif local is not None and file is not None:
            place = folder if file.parent == folder else bundled
            origin = file_origin(place or folder, file.name, local, bundled, versions)
        units.append(
            UnitReview(
                unit,
                filename or _unit_filename(unit, fresh or local or b""),
                local,
                fresh,
                origin,
                private,
                tuple(other for other, (_, _, names) in others.items() if unit in names),
                notes.get(unit, ""),
            )
        )
    origin = file_origin(folder, name, compared, bundled, versions)
    return UpdateReview(
        folder, bundled, name, current, compared, str(old_path), new, origin, tuple(units)
    )


def differences(review: UpdateReview) -> list[tuple[str, str]]:
    """Return the file names of the update with their differences as text."""

    def compare(name: str, old: bytes | None, new: bytes, start: str) -> tuple[str, str]:
        lines = unified_diff(
            _plain(old or b"").splitlines(),
            _plain(new).splitlines(),
            fromfile=start,
            tofile=f"{PUBLISHER}/{name}",
            lineterm="",
        )
        return name, "\n".join(lines)

    found = []
    if not _same(review.compared, review.new):
        found.append(compare(review.name, review.compared, review.new, review.compared_with))
    for unit in review.units:
        if unit.new is not None:
            found.append(compare(unit.filename, unit.current, unit.new, unit.filename))
    return found


def _bundle_name(folder: Path, name: str, source: str) -> str:
    return _unit_bundle(folder / name, source).relative_to(folder).as_posix()


def plan_update(review: UpdateReview, choices: Mapping[str, str]) -> list[FileChange]:
    """Return the files that the update writes. Refuse choices that break a script."""
    folder, name = review.folder, review.name
    if unknown := choices.keys() - {unit.name for unit in review.units}:
        raise ValueError(f"This unit is not part of the update: {min(unknown)}")
    private: dict[str, str] = {}
    shared: dict[str, UnitReview] = {}
    for unit in review.units:
        choice = choices.get(unit.name, unit.choices[0])
        if choice not in unit.choices:
            raise ValueError(f"Choose what to do with the unit {unit.filename}.")
        if choice == "shared":
            shared[unit.name] = unit
        elif choice == "private" and unit.new is not None:
            private[unit.name] = decode_script_source(unit.new)
        elif unit.private and unit.current is not None:
            private[unit.name] = decode_script_source(unit.current)
    new_shared = {key: decode_script_source(unit.new or b"") for key, unit in shared.items()}
    source = decode_script_source(review.new)
    _load(source, folder, review.bundled, {**private, **new_shared})
    broken = []
    if shared:
        for other, (text, own, names) in _other_scripts(folder, name, review.bundled).items():
            if names & new_shared.keys():
                try:
                    _load(text, folder, review.bundled, {**new_shared, **own})
                except ValueError as error:
                    broken.append(f"{other} ({error})")
    if broken:
        raise ValueError(
            "The new shared units would stop these scripts: "
            + ", ".join(broken)
            + ". Use the new copies only for this script."
        )

    changes = []
    bundle = _bundle_name(folder, name, source)
    before = read_file(folder, bundle)
    after = json.dumps(private, ensure_ascii=False).encode("utf-8") if private else None
    if after is not None and len(after) > _MAX_UNIT_BUNDLE:
        raise ValueError("Script unit bundle exceeds size limit.")
    # Private units come before shared ones, so an old bundle must not hide the new copy.
    if after != before:
        changes.append(FileChange(bundle, before, after))
    versions = all_versions(folder)
    for unit in shared.values():
        old = read_file(folder, unit.filename)
        changes.append(FileChange(unit.filename, old, unit.new, _own(review, versions, unit, old)))
    if review.current != review.new:
        if review.current is not None:
            backup = str(Path(name).with_suffix(".ifs.bak"))
            changes.append(FileChange(backup, read_file(folder, backup), review.current))
        mine = review.current is not None and review.origin[0] in {"changed", "own"}
        changes.append(FileChange(name, review.current, review.new, mine))
    return changes


def _own(
    review: UpdateReview, versions: list[Version], unit: UnitReview, data: bytes | None
) -> bool:
    if data is None:
        return False
    found = file_origin(review.folder, unit.filename, data, review.bundled, versions)
    return found[0] in {"changed", "own"}


def install_update(
    review: UpdateReview, choices: Mapping[str, str], *, replace_changed: bool = False
) -> Version:
    """Install a reviewed update. All its files change, or none.

    Raise ChangedFilesError when a file with changes of a person would be replaced, unless
    *replace_changed* says that the person agreed.
    """
    changes = plan_update(review, choices)
    own = tuple(item.name for item in changes if item.before_own)
    if own and not replace_changed:
        raise ChangedFilesError(own)
    return replace_files(
        review.folder,
        review.name,
        changes,
        source=PUBLISHER,
        check=lambda: validate_catalog_script(
            review.folder / review.name, fallback_units_dir=review.bundled
        ),
    )


@dataclass(frozen=True)
class BackReview:
    """What going back to an older version changes."""

    version: Version
    changes: tuple[FileChange, ...]
    # Files that changed again after that update.
    changed_later: tuple[str, ...]


def review_back(folder: Path, name: str, version_id: str) -> BackReview:
    """Compare the files now with the ones before an update."""
    folder = folder.resolve()
    recover(folder)
    version = next((v for v in script_versions(folder, name) if v.id == version_id), None)
    if version is None:
        raise ValueError("This older version is no longer available.")
    changes, later = [], []
    current = read_file(folder, name)
    for item in version.files:
        if item.name.casefold().endswith(".bak"):
            continue
        now = read_file(folder, item.name)
        # An unused bundle does no harm, and the newer version needs it to come back.
        if now == item.before or (item.before is None and item.name.startswith(".")):
            continue
        if now != item.after:
            later.append(item.name)
        own = now != item.after or item.after_own
        changes.append(FileChange(item.name, now, item.before, own, item.before_own))
    if current is not None and any(item.name == name for item in changes):
        backup = str(Path(name).with_suffix(".ifs.bak"))
        changes.insert(0, FileChange(backup, read_file(folder, backup), current))
    if not changes:
        raise ValueError("The script already has the content of this version.")
    return BackReview(version, tuple(changes), tuple(later))


def back_differences(review: BackReview) -> list[tuple[str, str]]:
    """Return the file names with their differences as text."""
    found = []
    for item in review.changes:
        if item.name.casefold().endswith((".bak", ".json")):
            continue
        old, new = _plain(item.before or b""), _plain(item.after or b"")
        names = (item.name, item.name if item.after is not None else "(no file)")
        lines = unified_diff(old.splitlines(), new.splitlines(), *names, lineterm="")
        found.append((item.name, "\n".join(lines)))
    return found


def go_back(
    folder: Path,
    name: str,
    review: BackReview,
    *,
    bundled: Path | None = None,
    replace_changed: bool = False,
) -> Version:
    """Put the files of an older version back. This is one step and can be undone too."""
    if review.changed_later and not replace_changed:
        raise ChangedFilesError(review.changed_later)
    folder = folder.resolve()
    changes = {item.name: item for item in review.changes}

    def check() -> None:
        if (folder / name).exists():
            validate_catalog_script(folder / name, fallback_units_dir=bundled)

    units = {
        Path(item.name).stem.casefold(): item.after
        for item in changes.values()
        if item.name.casefold().endswith(".pas")
    }
    if units:
        for other, (text, own, names) in _other_scripts(folder, name, bundled).items():
            if not names & units.keys():
                continue
            pinned = {key: decode_script_source(data) for key, data in units.items() if data}
            gone = {key for key, data in units.items() if data is None}
            missing = [u for u in names & gone if _shared_file(bundled, u) is None]
            try:
                if missing:
                    raise ValueError(f"needs {missing[0]}")
                _load(text, folder, bundled, {**pinned, **own})
            except ValueError as error:
                raise ValueError(f"The older units would stop {other}: {error}") from error
    return replace_files(folder, name, review.changes, kind="back", check=check)
