"""Folders that file windows start in, like the Folders page of the original program."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

KINDS = {
    "catalogs": "Open and save catalogs",
    "import": "Import",
    "media": "Import media files",
    "export": "Export and save files",
    "templates": "HTML templates",
    "pictures": "Pictures",
    "scripts": "Scripts",
}
MODES = {
    "standard": "Let the system choose",
    "last": "Last used folder",
    "fixed": "Always this folder",
}
_LIMIT = 4096


@dataclass(frozen=True, slots=True)
class FolderRule:
    mode: str = "standard"
    fixed: str = ""
    last: str = ""


@dataclass(frozen=True, slots=True)
class FolderSettings:
    rules: tuple[tuple[str, FolderRule], ...] = ()
    # One rule for every kind of window. It is stored under the empty name.
    same_for_all: bool = False

    def rule(self, kind: str) -> FolderRule:
        return dict(self.rules).get("" if self.same_for_all else kind, FolderRule())

    def with_rule(self, kind: str, rule: FolderRule) -> FolderSettings:
        return replace(self, rules=tuple({**dict(self.rules), kind: rule}.items()))


def _folder(value: object) -> str:
    return value if isinstance(value, str) and len(value) <= _LIMIT and "\0" not in value else ""


def stored_folders(record: object) -> FolderSettings:
    """Read settings from the preferences file. Anything invalid is left out."""
    if not isinstance(record, Mapping):
        return FolderSettings()
    entries = record.get("rules")
    rules = []
    for kind, item in entries.items() if isinstance(entries, Mapping) else ():
        if (kind and kind not in KINDS) or not isinstance(item, Mapping):
            continue
        mode, fixed, last = item.get("mode"), _folder(item.get("fixed")), _folder(item.get("last"))
        if not isinstance(mode, str) or mode not in MODES or (mode == "fixed" and not fixed):
            mode = "standard"
        rules.append((kind, FolderRule(mode, fixed, last)))
    return FolderSettings(tuple(rules), record.get("same_for_all") is True)


def folder_records(settings: FolderSettings) -> dict[str, object]:
    return {
        "same_for_all": settings.same_for_all,
        "rules": {
            kind: {"mode": rule.mode, "fixed": rule.fixed, "last": rule.last}
            for kind, rule in settings.rules
        },
    }


def start_folder(settings: FolderSettings, kind: str) -> str:
    """Return the folder to start in, or "" to let the system choose.

    A folder that is gone also gives "", so the window still opens.
    """
    rule = settings.rule(kind)
    folder = {"last": rule.last, "fixed": rule.fixed}.get(rule.mode, "")
    try:
        return folder if folder and Path(folder).is_dir() else ""
    except (OSError, ValueError):
        return ""


def remember(settings: FolderSettings, kind: str, chosen: str | Path) -> FolderSettings:
    """Keep the folder of a chosen file, or the chosen folder itself."""
    rule = settings.rule(kind)
    if rule.mode != "last" or not str(chosen):
        return settings
    path = Path(chosen)
    folder = str(path if path.is_dir() else path.parent)
    if folder == rule.last:
        return settings
    return settings.with_rule("" if settings.same_for_all else kind, replace(rule, last=folder))
