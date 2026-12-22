"""Explicit per-run file inputs and staged exports for AMC scripts."""

from __future__ import annotations

import ntpath
import re
from collections.abc import Iterable, Mapping
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile

from .storage import _atomic_binary
from .write_guard import writing

MAX_FILE_BYTES = 2 * 1024 * 1024
_MAX_TOTAL_BYTES = 8 * 1024 * 1024
_MAX_FILES = 32


def _key(name: str) -> str:
    if not name or len(name) > 1024 or any(ord(char) < 32 for char in name):
        raise ValueError("Invalid script file name.")
    return ntpath.normcase(ntpath.normpath(name))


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

    def exists(self, name: str) -> bool:
        return bool(name) and (_key(name) in self.inputs or _key(name) in self.staged)

    def read(self, name: str) -> bytes:
        key = _key(name)
        if key in self.staged:
            return self.staged[key]
        if key in self.inputs:
            return self.inputs[key]
        raise ValueError("Script input was not selected for this run.")

    def write(self, name: str, payload: bytes) -> None:
        key = _key(name)
        if key not in self.outputs:
            raise ValueError("Script output was not approved for this run.")
        size = self.size + len(payload) - len(self.staged.get(key, b""))
        if len(payload) > MAX_FILE_BYTES or size > _MAX_TOTAL_BYTES:
            raise ValueError("Script output exceeds the file size limit.")
        self.staged[key] = payload
        self.size = size

    def discard_staged(self, name: str) -> bool:
        payload = self.staged.pop(_key(name), None)
        if payload is None:
            return False
        self.size -= len(payload)
        return True

    def exports(self) -> tuple[tuple[str, bytes], ...]:
        return tuple((self.outputs[key], payload) for key, payload in self.staged.items())


def write_script_export(destination: Path, outputs: tuple[tuple[str, bytes], ...]) -> None:
    """Publish a new ZIP containing only safe, flat archive entries."""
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
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new ZIP file for the script export.")
    with writing(destination, None), _atomic_binary(destination) as stream:
        with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
            for name, payload in entries.values():
                archive.writestr(name, payload)
