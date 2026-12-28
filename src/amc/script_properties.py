"""Read, change and check the header of an AMC script without touching its program."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .script_runtime import decode_script_source
from .scripts import (
    MAX_SCRIPT_HEADER_BYTES,
    ScriptInfo,
    ScriptOption,
    ScriptParameter,
    _option,
    _parameter,
    inspect_script,
    script_metadata,
)

# The text entries of [Infos], in the order the original program writes them.
TEXT_PROPERTIES = {
    "authors": ("Authors", "Authors"),
    "title": ("Title", "Title"),
    "description": ("Description", "Description"),
    "site": ("Site", "Site address"),
    "language": ("Language", "Site language"),
    "version": ("Version", "Version"),
    "requires": ("Requires", "Requires AMC version"),
    "comments": ("Comments", "Comments"),
    "license": ("License", "License"),
}
# The original program stores a line break in these two as "|".
MULTILINE_PROPERTIES = ("comments", "license")
FLAG_PROPERTIES = {
    "get_info": ("GetInfo", "Gets information about a movie"),
    "requires_movies": ("RequiresMovies", "Needs movies in the catalog"),
}
ENTRY_LIMIT = 200
NO_LANGUAGE = "?"
_BOM = b"\xef\xbb\xbf"
_LEGACY_BYTES = "surrogateescape"


def read_script(path: Path) -> bytes:
    """Return the bytes of a script. A file that is too large raises ValueError."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_SCRIPT_HEADER_BYTES + 1)
    decode_script_source(raw)
    return raw


def script_languages(info: ScriptInfo) -> tuple[str, ...]:
    """Return the site languages of a script. ``EN,FR`` names two of them."""
    names = [item.strip() for item in re.split(r"[,;|]", info.language) if item.strip()]
    return tuple(dict.fromkeys(names)) or (NO_LANGUAGE,)


def languages_of(paths: Iterable[Path], *, lookup: bool = False) -> dict[Path, tuple[str, ...]]:
    """Read the languages of several scripts. Unreadable scripts count as not stated."""
    result = {}
    for path in paths:
        try:
            info = inspect_script(path)
            if not lookup or info.get_info:
                result[path] = script_languages(info)
        except (OSError, ValueError):
            if not lookup:
                result[path] = (NO_LANGUAGE,)
    return result


def language_names(languages: Iterable[tuple[str, ...]]) -> tuple[str, ...]:
    """Return each language once, in alphabetical order, with scripts that name none last."""
    names: dict[str, str] = {}
    for group in languages:
        for name in group:
            names.setdefault(name.casefold(), name)
    return tuple(sorted(names.values(), key=lambda name: (name == NO_LANGUAGE, name.casefold())))


def speaks(languages: tuple[str, ...], wanted: str) -> bool:
    return not wanted or wanted.casefold() in {name.casefold() for name in languages}


def with_default_values(info: ScriptInfo) -> ScriptInfo:
    """Give every option and parameter the default that the script declares."""
    return replace(
        info,
        options=tuple(
            replace(item, value=item.default)
            if not item.values or item.default in {value for value, _ in item.values}
            else item
            for item in info.options
        ),
        parameters=tuple(replace(item, value=item.default) for item in info.parameters),
    )


def show_text(info: ScriptInfo, name: str) -> str:
    """Return a property as a form shows it."""
    value = str(getattr(info, name))
    return value.replace("|", "\n") if name in MULTILINE_PROPERTIES else value


def _clean(label: str, value: str) -> str:
    if "*)" in value:
        raise ValueError(f"{label} cannot contain *), because that ends the script header.")
    if len(value.splitlines()) > 1 or any(ord(c) < 32 and c != "\t" for c in value):
        raise ValueError(f"{label} must be one line of text.")
    return value


def _entry_name(kind: str, value: str) -> str:
    name = _clean(f"The {kind} name", value.strip())
    if not name:
        raise ValueError(f"Give each {kind} a name.")
    if "=" in name or "|" in name or name.startswith("["):
        raise ValueError(f"The {kind} name {name!r} cannot contain = or |, or start with [.")
    return name


def choices_text(option: ScriptOption) -> str:
    """Return the allowed values of an option, one ``number=description`` per line."""
    return "\n".join(f"{value}={description}" for value, description in option.values)


def _number(label: str, text: str) -> int:
    text = text.strip()
    if not re.fullmatch(r"-?[0-9]{1,10}", text) or not -(2**31) <= int(text) < 2**31:
        raise ValueError(f"{label} must be a whole number.")
    return int(text)


def make_option(
    name: str, default: str, choices: str, previous: ScriptOption | None = None
) -> ScriptOption:
    """Build an option from form text. *previous* is the option the form started with."""
    if (
        previous is not None
        and (name.strip(), default.strip()) == (previous.name.strip(), str(previous.default))
        and choices.splitlines() == choices_text(previous).splitlines()
    ):
        return previous
    name = _entry_name("option", name)
    values = []
    for line in choices.splitlines():
        if not line.strip():
            continue
        number, separator, description = line.partition("=")
        if not separator:
            raise ValueError(f"Write each value of {name} as number=description.")
        if "|" in description:
            raise ValueError(f"The descriptions of {name} cannot contain |.")
        values.append(
            (_number(f"Each value of {name}", number), _clean(f"A value of {name}", description))
        )
    allowed = [value for value, _ in values]
    if len(allowed) > ENTRY_LIMIT or len(set(allowed)) != len(allowed):
        raise ValueError(f"Use up to {ENTRY_LIMIT} different values for {name}.")
    chosen = _number(f"The default of {name}", default)
    if allowed and chosen not in allowed:
        raise ValueError(f"The default of {name} must be one of its values.")
    keep = (
        previous is not None
        and previous.default == chosen
        and (not allowed or previous.value in allowed)
    )
    value = previous.value if keep and previous is not None else chosen
    return ScriptOption(name, value, chosen, tuple(values))


def make_parameter(
    name: str, default: str, description: str, previous: ScriptParameter | None = None
) -> ScriptParameter:
    """Build a parameter from form text. *previous* is the one the form started with."""
    if previous is not None and (name.strip(), default, description) == (
        previous.name.strip(),
        previous.default,
        previous.description,
    ):
        return previous
    name = _entry_name("parameter", name)
    if "|" in default:
        raise ValueError(f"The default of {name} cannot contain |.")
    default = _clean(f"The default of {name}", default)
    description = _clean(f"The description of {name}", description).rstrip()
    keep = previous is not None and previous.default == default
    value = previous.value if keep and previous is not None else default
    return ScriptParameter(name, value, default, description)


def edit_properties(
    info: ScriptInfo,
    texts: dict[str, str],
    flags: dict[str, bool],
    options: Sequence[ScriptOption],
    parameters: Sequence[ScriptParameter],
) -> ScriptInfo:
    """Check form values and return the wanted properties. Nothing is written."""
    checked = {}
    for name, value in texts.items():
        label = TEXT_PROPERTIES[name][1]
        if name in MULTILINE_PROPERTIES:
            value = "|".join(value.replace("\r\n", "\n").split("\n"))
        value = value.rstrip()
        checked[name] = value if value == getattr(info, name) else _clean(label, value)
    for kind, names, before in (
        ("option", [o.name for o in options], [o.name for o in info.options]),
        ("parameter", [p.name for p in parameters], [p.name for p in info.parameters]),
    ):
        folded = [name.casefold() for name in names]
        if names != before and (len(names) > ENTRY_LIMIT or len(set(folded)) != len(folded)):
            raise ValueError(f"Use up to {ENTRY_LIMIT} {kind}s with different names.")
    values: dict[str, Any] = {**checked, **flags}
    return replace(info, **values, options=tuple(options), parameters=tuple(parameters))


@dataclass(slots=True)
class _Entry:
    section: str
    line: int
    key: str
    text: str


def _entry_line(item: ScriptOption | ScriptParameter) -> str:
    if isinstance(item, ScriptParameter):
        return f"{item.name}={item.value}|{item.default}|{item.description}"
    choices = "".join(f"|{value}={description}" for value, description in item.values)
    return f"{item.name}={item.value}|{item.default}{choices}"


class _Header:
    """The lines of a header comment. Lines that are not replaced keep their exact text."""

    def __init__(self, comment: str, newline: str) -> None:
        self.newline = newline
        self.lines = comment.splitlines(keepends=True) or [""]
        self.entries: list[_Entry] = []
        self.sections: dict[str, int] = {}
        self.added: dict[int, list[str]] = {}
        section = ""
        # This follows script_metadata, so that both agree on what an entry is.
        for index, raw in enumerate(self.lines):
            line = raw.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                self.sections[section] = index
            elif section and "=" in line:
                self.entries.append(_Entry(section, index, line.split("=", 1)[0], line))
                self.sections[section] = index

    def replace(self, entry: _Entry, text: str) -> None:
        raw = self.lines[entry.line]
        body = raw.rstrip("\r\n")
        indent = body[: len(body) - len(body.lstrip())]
        self.lines[entry.line] = indent + text + raw[len(body) :]

    def add(self, section: str, texts: Iterable[str]) -> None:
        """Add lines after the last entry of a section."""
        self.added.setdefault(self.sections[section], []).extend(texts)

    def set_property(self, key: str, value: str) -> None:
        # The last of several equal keys counts.
        found = [e for e in self.entries if e.section == "Infos" and e.key == key]
        if found:
            self.replace(found[-1], f"{key}={value}")
        else:
            self.add("Infos", [f"{key}={value}"])

    def set_list(self, section: str, texts: list[str], usable: set[int]) -> None:
        """Put the texts in the places that the section's readable entries had."""
        places = [e for e in self.entries if e.section == section and e.line in usable]
        for place, text in zip(places, texts):
            self.replace(place, text)
        for place in places[len(texts) :]:
            self.lines[place.line] = ""
        if len(texts) > len(places):
            self.add(section, texts[len(places) :])

    def text(self) -> str:
        output = []
        for index, line in enumerate(self.lines):
            extra = self.added.get(index, [])
            if extra and line and not line.endswith(("\r", "\n")):
                line += self.newline
            output.append(line)
            output.extend(item + self.newline for item in extra)
        return "".join(output)

    def ensure_sections(self, names: Iterable[str]) -> _Header:
        """Return a header with the named sections, placed before the closing line."""
        missing = [name for name in names if name not in self.sections]
        if not missing:
            return self
        lines = list(self.lines)
        closing = lines.pop() if not lines[-1].strip(" *\t\r\n") and len(lines) > 1 else ""
        if lines[-1] and not lines[-1].endswith(("\r", "\n")):
            lines[-1] += self.newline
        block = "".join(f"[{name}]{self.newline}{self.newline}" for name in missing)
        return _Header("".join(lines) + block + closing, self.newline)


def _usable_entries(header: _Header, section: str) -> tuple[set[int], dict[object, str]]:
    """Find the entries that parse, with their exact text by meaning."""
    usable = set()
    texts: dict[object, str] = {}
    for entry in header.entries:
        if entry.section != section:
            continue
        try:
            item = _option(entry.text) if section == "Options" else _parameter(entry.text)
        except ValueError:
            continue
        usable.add(entry.line)
        texts.setdefault(item, entry.text)
    return usable, texts


def rewrite_script_header(raw: bytes, wanted: ScriptInfo) -> bytes:
    """Return the script with the properties in *wanted*.

    The program after the header, the encoding, the line endings, other header lines and
    entries that did not change all stay as they are.
    """
    current = script_metadata(raw, wanted.path)
    mark = _BOM if raw.startswith(_BOM) else b""
    try:
        encoding = "utf-8"
        text = raw[len(mark) :].decode(encoding)
    except UnicodeDecodeError:
        encoding, mark = "cp1252", b""
        text = raw.decode(encoding, _LEGACY_BYTES)
    newline = "\n" if "\n" in text and "\r\n" not in text else "\r\n"
    if current.legacy_format:
        if text.startswith("(*"):
            raise ValueError("The comment at the start of this script does not end.")
        stars = "*" * 50
        comment = newline.join((stars, "", "Ant Movie Catalog importation script", "", stars))
        body = f"*){newline}{newline}{text}"
        fields = [*TEXT_PROPERTIES, *FLAG_PROPERTIES]
    else:
        end = text.index("*)")
        comment, body = text[2:end], text[end:]
        fields = [
            name
            for name in (*TEXT_PROPERTIES, *FLAG_PROPERTIES)
            if getattr(wanted, name) != getattr(current, name)
        ]
    lists: dict[str, tuple[bool, list[ScriptOption | ScriptParameter]]] = {
        "Options": (wanted.options != current.options, [*wanted.options]),
        "Parameters": (wanted.parameters != current.parameters, [*wanted.parameters]),
    }
    needed = ["Infos"] if fields else []
    needed += [name for name, (changed, _items) in lists.items() if changed]
    header = _Header(comment, newline).ensure_sections(needed)
    for name in fields:
        value = getattr(wanted, name)
        if name in FLAG_PROPERTIES:
            header.set_property(FLAG_PROPERTIES[name][0], "1" if value else "0")
        else:
            header.set_property(TEXT_PROPERTIES[name][0], value)
    for section, (changed, items) in lists.items():
        if changed:
            usable, texts = _usable_entries(header, section)
            header.set_list(
                section, [texts.get(item) or _entry_line(item) for item in items], usable
            )
    updated = "(*" + header.text() + body
    try:
        payload = mark + updated.encode(
            encoding, "strict" if encoding == "utf-8" else _LEGACY_BYTES
        )
    except UnicodeEncodeError as error:
        character = updated[error.start]
        raise ValueError(
            f"This script uses the Windows-1252 encoding, which has no {character!r}."
        ) from error
    _check_result(raw, payload, wanted, text)
    return payload


def _check_result(raw: bytes, payload: bytes, wanted: ScriptInfo, text: str) -> None:
    """Refuse a header that would read differently from what the person asked for."""
    result = script_metadata(payload, wanted.path)
    expected = replace(
        wanted,
        title=wanted.title or Path(wanted.path).name,
        legacy_format=False,
        metadata_warnings=result.metadata_warnings,
    )
    start = 0 if not text.startswith("(*") else text.index("*)")
    program = decode_script_source(raw)[start:]
    if result != expected or not decode_script_source(payload).endswith(program):
        raise ValueError("These properties cannot be written to the script header.")
