"""Explicit per-run file inputs and staged exports for AMC scripts."""

from __future__ import annotations

import ntpath
import re
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from fnmatch import fnmatchcase
from io import BytesIO
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile

from .script_functions import CATALOG_DIR, DIRECTORIES, expand
from .storage import _atomic_binary
from .write_guard import writing

MAX_FILE_BYTES = 2 * 1024 * 1024
_MAX_TOTAL_BYTES = 8 * 1024 * 1024
_MAX_FILES = 32
_MAX_FOLDERS = 256
# Selected files carry no timestamp, so listings report one fixed date.
_LISTED_DATE = "1980-01-01 00:00:00"


def _key(name: str, folder: str = CATALOG_DIR) -> str:
    if not name or len(name) > 1024 or any(ord(char) < 32 for char in name):
        raise ValueError("Invalid script file name.")
    return ntpath.normcase(expand(name, folder))


def load_script_inputs(paths: Iterable[tuple[str, str]]) -> dict[str, bytes]:
    inputs: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    for name, path in paths:
        key = _key(name)
        if key in seen or len(inputs) >= _MAX_FILES:
            raise ValueError("Duplicate script input or too many input files.")
        with Path(path).open("rb") as stream:
            payload = stream.read(MAX_FILE_BYTES + 1)
        total += len(payload)
        if len(payload) > MAX_FILE_BYTES or total > _MAX_TOTAL_BYTES:
            raise ValueError("Script input exceeds the file size limit.")
        seen.add(key)
        inputs[name] = payload
    return inputs


class ScriptFiles:
    def __init__(self, inputs: Mapping[str, bytes], outputs: tuple[str, ...]) -> None:
        if (
            len(inputs) + len(outputs) > _MAX_FILES
            or any(len(payload) > MAX_FILE_BYTES for payload in inputs.values())
            or sum(map(len, inputs.values())) > _MAX_TOTAL_BYTES
        ):
            raise ValueError("Script file allowance exceeds size or file count limits.")
        self.current_dir = ntpath.normpath(CATALOG_DIR)
        self.names = (*inputs, *outputs)
        self.inputs = {_key(name): payload for name, payload in inputs.items()}
        self.outputs = {_key(name): name for name in outputs}
        if (
            len(self.inputs) != len(inputs)
            or len(self.outputs) != len(outputs)
            or self.inputs.keys() & self.outputs.keys()
        ):
            raise ValueError("Script file aliases must be distinct.")
        self.staged: dict[str, bytes] = {}
        self.size = 0
        self.folders: dict[str, str] = {}
        for folder in DIRECTORIES.values():
            self._add_folder(ntpath.normpath(folder))
        for name in (*inputs, *outputs):
            self._add_folder(ntpath.dirname(expand(name)))

    @contextmanager
    def preview_movie(self) -> Iterator[None]:
        """Retain earlier batch outputs if this movie fails, is skipped or is cancelled."""
        # Payloads are immutable bytes, so rollback needs only shallow copies.
        current = self.current_dir
        staged, size, folders = self.staged.copy(), self.size, self.folders.copy()
        try:
            yield
        except BaseException:
            self.current_dir = current
            self.staged, self.size, self.folders = staged, size, folders
            raise

    def change_folder(self, name: str) -> bool:
        """Switch only within this run's virtual directory tree."""
        if not self.folder_exists(name):
            return False
        self.current_dir = self.folders[_key(name, self.current_dir)]
        return True

    def exists(self, name: str) -> bool:
        if not name:
            return False
        key = _key(name, self.current_dir)
        return key in self.inputs or key in self.staged

    def read(self, name: str) -> bytes:
        key = _key(name, self.current_dir)
        if key in self.staged:
            return self.staged[key]
        if key in self.inputs:
            return self.inputs[key]
        raise ValueError("Script input was not selected for this run.")

    def write(self, name: str, payload: bytes) -> None:
        key = _key(name, self.current_dir)
        if key not in self.outputs:
            raise ValueError("Script output was not approved for this run.")
        if ntpath.dirname(key) not in self.folders:
            raise ValueError("Script output folder does not exist.")
        size = self.size + len(payload) - len(self.staged.get(key, b""))
        if len(payload) > MAX_FILE_BYTES or size > _MAX_TOTAL_BYTES:
            raise ValueError("Script output exceeds the file size limit.")
        self.staged[key] = payload
        self.size = size

    def discard_staged(self, name: str) -> bool:
        payload = self.staged.pop(_key(name, self.current_dir), None)
        if payload is None:
            return False
        self.size -= len(payload)
        return True

    def _add_folder(self, path: str) -> None:
        while (key := ntpath.normcase(path)) not in self.folders:
            self.folders[key] = path
            path = ntpath.dirname(path)

    def folder_exists(self, name: str) -> bool:
        return bool(name) and _key(name, self.current_dir) in self.folders

    def create_folder(self, name: str) -> bool:
        """Create a folder for this run only. Nothing changes on disk."""
        folder = expand(name, self.current_dir)
        if self.folder_exists(name) or _key(ntpath.dirname(folder)) not in self.folders:
            return False
        if len(self.folders) >= _MAX_FOLDERS:
            raise ValueError("Script folder limit reached.")
        self._add_folder(folder)
        return True

    def delete_folder(self, name: str, only_if_empty: bool) -> bool:
        """Remove virtual folders and staged exports, never an approved input."""
        if not self.folder_exists(name) or (only_if_empty and not self.folder_is_empty(name)):
            return False
        root = _key(name, self.current_dir)
        prefix = root + "\\"
        protected = {_key(path) for path in (*DIRECTORIES.values(), self.current_dir)}
        if ntpath.dirname(root) == root or any(
            key == root or key.startswith(prefix) for key in (*protected, *self.inputs)
        ):
            return False
        for key in list(self.staged):
            if key.startswith(prefix):
                self.discard_staged(key)
        for key in list(self.folders):
            if key == root or key.startswith(prefix):
                del self.folders[key]
        return True

    def copy_folder(self, source: str, target: str) -> bool:
        """Copy the virtual tree as one operation, subject to all output allowances."""
        if not self.folder_exists(source) or not target or self.exists(target):
            return False
        root = _key(source, self.current_dir)
        if ntpath.dirname(root) == root:
            return False
        dest = expand(target, self.current_dir)
        if self.folder_exists(target):
            dest = ntpath.join(dest, ntpath.basename(self.folders[root]))
        key = _key(dest)
        prefix = root + "\\"
        if key == root or key.startswith(prefix) or ntpath.dirname(key) not in self.folders:
            return False
        with self.preview_movie():
            for path, spelling in sorted(self.folders.items()):
                if path == root or path.startswith(prefix):
                    folder = dest + spelling[len(self.folders[root]) :]
                    if self.exists(folder):
                        raise ValueError("Script folder conflicts with a file.")
                    if not self.folder_exists(folder) and not self.create_folder(folder):
                        raise ValueError("Cannot create script folder.")
            for path, data in {**self.inputs, **self.staged}.items():
                if path.startswith(prefix):
                    self.write(dest + path[len(root) :], data)
        return True

    def _children(self, name: str) -> list[tuple[str, int, bool]]:
        folder = _key(name, self.current_dir)
        names = {_key(alias): alias for alias in self.names}
        files = [
            (ntpath.basename(expand(names[key])), len(self.read(key)), False)
            for key in {**self.inputs, **self.staged}
            if ntpath.dirname(key) == folder
        ]
        folders = [
            (ntpath.basename(path), 0, True)
            for key, path in self.folders.items()
            if ntpath.dirname(key) == folder != key
        ]
        return sorted(files + folders, key=lambda item: item[0].casefold())

    def folder_is_empty(self, name: str) -> bool:
        return self.folder_exists(name) and not self._children(name)

    def list_folder(self, name: str, mask: str) -> str:
        """Return the tab-separated listing of approved files that AMC scripts parse."""
        if not self.folder_exists(name):
            return ""
        # Windows treats *.* as every name, with or without an extension.
        mask = "*" if mask in {"", "*.*"} else mask.casefold().replace("[", "[[]")
        rows = [(".", 0, True), ("..", 0, True), *self._children(name)]
        return "".join(
            f"{child}\t{size}\t{_LISTED_DATE}\t{'D' if folder else ''}\r\n"
            for child, size, folder in rows
            if fnmatchcase(child.casefold(), mask)
        )

    def media_info(self, name: str) -> dict[str, str]:
        """GetInfoFromMedia file properties for one virtual file, without probing the host."""
        size = self.file_size(name)
        if size < 0:
            return {}
        filename = ntpath.basename(name)
        path = name[: len(name) - len(filename)]
        folder = ntpath.basename(ntpath.dirname(name))
        stem, extension = ntpath.splitext(filename)
        extension = extension.lower()
        # AMC's default SizeUnit is fsuMB. No filename filters run in the script host.
        megabytes = str(size // (1024 * 1024))
        return {
            "Path": path,
            "PathName": path + stem,
            "PathNameExt": path + stem + extension,
            "Name": stem,
            "NameFiltered": stem,
            "NameExt": stem + extension,
            "Folder": folder,
            "FolderFiltered": folder,
            "Ext": extension,
            "ExtWithoutDot": extension.removeprefix("."),
            "SizeStr": megabytes,
            "Size": megabytes,
            "Disks": "1",
        }

    def file_size(self, name: str) -> int:
        return len(self.read(name)) if self.exists(name) else -1

    def copy(self, source: str, target: str, skip_existing: bool) -> bool:
        if not self.exists(source) or (skip_existing and self.exists(target)):
            return False
        self.write(target, self.read(source))
        return True

    def move(self, source: str, target: str) -> bool:
        """Move a staged file. Files the user selected stay where they are."""
        if not self.exists(source) or self.exists(target):
            return False
        if _key(source, self.current_dir) not in self.staged:
            raise ValueError("Scripts cannot move or rename your original files.")
        self.write(target, self.read(source))
        return self.discard_staged(source)

    def exports(self) -> tuple[tuple[str, bytes], ...]:
        return tuple((self.outputs[key], payload) for key, payload in self.staged.items())


def pack_script_export(outputs: tuple[tuple[str, bytes], ...]) -> bytes:
    """Build a ZIP containing only safe, flat archive entries."""
    entries: dict[str, tuple[str, bytes]] = {}
    for alias, payload in outputs:
        name = ntpath.basename(alias)
        if (
            not name
            or name in {".", ".."}
            or name.endswith((".", " "))
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or PureWindowsPath(name).is_reserved()
            or name.casefold() in entries
        ):
            raise ValueError("Script export filenames must be portable and distinct.")
        entries[name.casefold()] = (name, payload)
    if not entries:
        raise ValueError("The script did not stage any files.")
    packed = BytesIO()
    with ZipFile(packed, "w", compression=ZIP_DEFLATED) as archive:
        for name, payload in entries.values():
            archive.writestr(name, payload)
    return packed.getvalue()


def write_script_export(destination: Path, outputs: tuple[tuple[str, bytes], ...]) -> None:
    """Publish the staged files as a new ZIP."""
    packed = pack_script_export(outputs)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new ZIP file for the script export.")
    with writing(destination, None), _atomic_binary(destination) as stream:
        stream.write(packed)
