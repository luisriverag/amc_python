"""Remember what an import could not place, so that the review can say so."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

_EXAMPLE = 40
_NAMES = 40


@dataclass(frozen=True)
class ImportNote:
    """One line of the review. *text* has the fields of *values*, so it can be translated."""

    text: str
    values: tuple[tuple[str, str], ...] = ()

    def __str__(self) -> str:
        return self.text.format(**dict(self.values))


def note(text: str, **values: object) -> ImportNote:
    return ImportNote(text, tuple((name, str(value)) for name, value in values.items()))


def short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _EXAMPLE else text[: _EXAMPLE - 1] + "…"


def counted(counts: Mapping[str, int]) -> str:
    shown = [f"{name} ({count})" for name, count in list(counts.items())[:_NAMES]]
    if len(counts) > _NAMES:
        shown.append("…")
    return ", ".join(shown)


class Keeper:
    """Collect the values of one file that have no movie field."""

    def __init__(self) -> None:
        self.kept: Counter[str] = Counter()
        self.unread: dict[str, tuple[int, str]] = {}
        self.left_out: Counter[str] = Counter()
        self.more: list[ImportNote] = []

    def keep(self, extras: dict[str, object], name: str, text: str) -> None:
        """Store a value under its name. A second value gets a line of its own."""
        if not text.strip():
            return
        old = extras.get(name)
        extras[name] = f"{old}\n{text}" if isinstance(old, str) and old != text else text
        # Names such as native_date come from an export of this program.
        self.kept[name] += not name.startswith(("native_", "xml_", "media_", "amc_"))

    def not_read(self, extras: dict[str, object], name: str, text: str) -> None:
        """Store a value that is not a usable number or date."""
        count, example = self.unread.get(name, (0, short(text)))
        self.unread[name] = (count + 1, example)
        self.keep(extras, name, text)
        self.kept[name] -= 1

    def notes(self) -> list[ImportNote]:
        result = list(self.more)
        for name, (count, example) in self.unread.items():
            result.append(
                note(
                    "{name}: {count} value(s) could not be read, such as “{example}”. "
                    "They are kept as extra values.",
                    name=name,
                    count=count,
                    example=example,
                )
            )
        if kept := +self.kept:
            result.append(note("Kept as extra values: {names}", names=counted(kept)))
        if self.left_out:
            result.append(note("Not imported: {names}", names=counted(self.left_out)))
        return result
