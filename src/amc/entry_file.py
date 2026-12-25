"""The file that keeps suggestion lists and file name replacements for the web server."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from pathlib import Path

from .filename_rules import FilenameRule, check_rules, rules_from
from .suggestion_lists import SuggestionLists, lists_from_record, lists_record, with_used_values

TEMPLATES = "web_templates"
_FILE_LIMIT = 8 * 1024 * 1024


def web_values(path: Path) -> dict[str, object]:
    """Return what only the web server keeps in a desktop preferences file."""
    stored = EntryFile(path).templates()
    return {TEMPLATES: stored} if isinstance(stored, dict) else {}


class EntryFile:
    """A JSON file of its own, or a desktop preferences file. Without a path, nothing is saved.

    Other values in the file stay as they are.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path

    def _read(self) -> dict[str, object]:
        if self.path is None or not self.path.exists():
            return {}
        if self.path.stat().st_size > _FILE_LIMIT:
            raise ValueError("The file with suggestion lists is too large.")
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except RecursionError as error:
            raise ValueError("The file with suggestion lists is not valid.") from error
        if not isinstance(document, dict):
            raise ValueError("The file with suggestion lists is not valid.")
        return document

    def _write(self, key: str, value: object) -> None:
        from .storage import _atomic_text

        if self.path is None:
            raise ValueError("This server has no file for suggestion lists.")
        document = {**self._read(), key: value}
        with _atomic_text(self.path) as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")

    def check(self) -> None:
        """Raise an error for a file that cannot be used."""
        self._read()

    def lists(self) -> SuggestionLists:
        """Return the lists. A file that became damaged gives the standard ones."""
        return lists_from_record(self._safe().get("suggestion_lists"))

    def rules(self) -> tuple[FilenameRule, ...]:
        return rules_from(self._safe().get("filename_rules"))

    def _safe(self) -> dict[str, object]:
        try:
            return self._read()
        except (OSError, ValueError):
            return {}

    def save_lists(self, lists: SuggestionLists) -> None:
        self._write("suggestion_lists", lists_record(lists))

    def save_rules(self, rules: Iterable[FilenameRule]) -> None:
        self._write("filename_rules", [asdict(rule) for rule in check_rules(rules)])

    def templates(self) -> object:
        """Return the saved HTML templates of the web server, as they are in the file."""
        return self._safe().get(TEMPLATES)

    def save_templates(self, templates: Mapping[str, str]) -> None:
        self._write(TEMPLATES, dict(templates))

    def note_used(self, used: Mapping[str, Iterable[str]]) -> None:
        """Add saved values to the lists that grow by themselves."""
        if self.path is None:
            return
        before = self.lists()
        after = with_used_values(before, used)
        if after != before:
            try:
                self.save_lists(after)
            except (OSError, ValueError):
                # The movie is already saved. A list can learn the value next time.
                return
