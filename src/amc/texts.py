"""Find the Spanish or French version of a text, also when it has values inside.

The tables of ``translations.py`` have keys such as ``Loaned to {name}``. Pages know which parts
of a text are values. An error message is a finished English sentence, so here its key is found
from the sentence itself. Command line, logs and tests keep the English text.
"""

from __future__ import annotations

import errno
import re
from functools import lru_cache

from .expression_tokens import SearchError
from .translations import _COMMANDS, _LOOKUP, owner_language
from .write_guard import SaveProblem

LANGUAGES = ("es", "fr")
FIELD = re.compile(r"\{(\w*)\}")
_NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")
_EDGE = ' \t▲▼←→↑↓·•—–-|,;:.()[]“”"+×✓✗☐☑*#…'
# Values that are texts of this program themselves.
_MESSAGES = {"error", "reason", "problem", "message", "detail", "label"}
_SYSTEM = {
    errno.ENOENT: "The file or folder does not exist.",
    errno.EACCES: "This program may not read or change the file.",
    errno.EPERM: "This program may not read or change the file.",
    errno.ENOSPC: "The disk is full.",
    errno.EROFS: "The disk is read-only.",
    errno.EISDIR: "This is a folder, not a file.",
    errno.ENOTDIR: "This is not a folder.",
    errno.EEXIST: "The file exists already.",
    errno.ENAMETOOLONG: "The file name is too long.",
}


def shape(text: str) -> str:
    """Return a text without the names of its values."""
    return FIELD.sub("{}", text)


# Two keys can differ in the names of their values only. The first one counts.
_SHAPES: dict[str, str] = {}
for _key in _COMMANDS:
    if "{" in _key:
        _SHAPES.setdefault(shape(_key).casefold(), _key)


def _version(language: str, key: str) -> str | None:
    pair = _COMMANDS.get(key) or _LOOKUP.get(key.casefold())
    if pair is None:
        return None
    text = pair[language == "fr"]
    if key[:1].islower() and text[:1].isupper() and not text[1:2].isupper():
        text = text[:1].lower() + text[1:]
    return text


def _whole(language: str, text: str) -> str | None:
    """Translate a text whose values are all written as ``{}``."""
    if "{}" not in text:
        return _version(language, text)
    key = _SHAPES.get(text.casefold())
    if key is None:
        return None
    version = _COMMANDS[key][language == "fr"]
    names = FIELD.findall(key)
    return FIELD.sub(lambda match: f"{{{names.index(match[1])}}}", version)


@lru_cache(maxsize=8192)
def find(language: str, text: str) -> str | None:
    """Return a translation with ``{0}``, ``{1}``… for the ``{}`` of *text*, or None.

    Spaces and signs around the words stay as they are.
    """
    if language not in LANGUAGES:
        return None
    if (found := _whole(language, text)) is not None:
        return found
    for end in ("...", "…", ":"):
        if text.endswith(end) and (found := _whole(language, text.removesuffix(end))) is not None:
            return found + (" :" if end == ":" and language == "fr" else end)
    if text.endswith(": {}") and (found := _whole(language, text[:-4])) is not None:
        return found + (" : {0}" if language == "fr" else ": {0}")
    core = text.strip(_EDGE)
    if not core or core == text:
        return None
    start = text.index(core)
    if (found := _whole(language, core)) is None or "{}" in text[:start]:
        return None
    return text[:start] + found + text[start + len(core) :]


def translate_parts(language: str, parts: list[str], values: list[str]) -> str | None:
    """Translate a text that is cut at its values: ``["Loaned to ", ""]`` with ``["Ann"]``."""
    text = "{}".join(parts)
    if (found := find(language, text)) is None:
        # Numbers in the text are values too.
        values = values[:]
        position = 0

        def number(match: re.Match[str]) -> str:
            nonlocal position
            if match[0] != "{}":
                values.insert(position, match[0])
            position += 1
            return "{}"

        text = re.sub(rf"\{{\}}|{_NUMBER.pattern}", number, text)
        if (found := find(language, text)) is None:
            return None
    return re.sub(r"\{(\d+)\}", lambda match: values[int(match[1])], found)


def translate(language: str, text: str, /, **values: object) -> str:
    """Return a text of this program in *language*. An unknown text stays English."""
    if language in LANGUAGES and (found := _whole(language, text if not values else shape(text))):
        names = FIELD.findall(text)
        return re.sub(r"\{(\d+)\}", lambda match: str(values.get(names[int(match[1])], "")), found)
    if language in LANGUAGES and not values:
        return translate_parts(language, [text], []) or text
    return FIELD.sub(lambda match: str(values.get(match[1], match[0])), text)


@lru_cache(maxsize=1)
def _patterns() -> list[tuple[re.Pattern[str], str]]:
    """Return the keys with values, the most exact ones first."""
    found = []
    for key in _SHAPES.values():
        fixed = FIELD.sub("", key)
        if sum(map(str.isalpha, fixed)) < 5:
            continue
        names: set[str] = set()
        pattern = ""
        for index, part in enumerate(FIELD.split(key)):
            if not index % 2:
                pattern += re.escape(part)
            elif part in names:
                pattern += f"(?P={part})"
            else:
                names.add(part)
                pattern += f"(?P<{part}>.+?)" if part else "(?:.+?)"
        found.append((len(fixed), re.compile(pattern, re.DOTALL), key))
    found.sort(key=lambda item: -item[0])
    return [(pattern, key) for _length, pattern, key in found]


def _filled(text: str, values: dict[str, str]) -> str:
    return FIELD.sub(lambda field: values[field[1]], text)


def _part(language: str, text: str) -> str:
    """Translate a value that is a text of this program. A field name can have underscores."""
    found = message(language, text)
    return message(language, text.replace("_", " ")) if found == text else found


def message(language: str, text: str) -> str:
    """Translate a finished English message, with the values that are in it."""
    if language not in LANGUAGES or not text.strip():
        return text
    if (found := translate_parts(language, [text], [])) is not None:
        return found
    for pattern, key in _patterns():
        if match := pattern.fullmatch(text):
            values = {
                name: _part(language, value) if name in _MESSAGES else value
                for name, value in match.groupdict().items()
            }
            return _filled(_COMMANDS[key][language == "fr"], values)
    if "\n" in text:
        return "\n".join(message(language, line) for line in text.split("\n"))
    if text.startswith("#"):
        # A line about one movie, such as ``#3 Alien: The picture is too large.``
        for match in re.finditer(": ", text):
            rest = text[match.end() :]
            if (found := message(language, rest)) != rest:
                return text[: match.end()] + found
    return text


def error_text(language: str, error: object) -> str:
    """Return what a window or a page says about an error."""
    text = str(error)
    if language not in LANGUAGES:
        return text
    if isinstance(error, KeyError) and error.args and isinstance(error.args[0], str):
        return message(language, error.args[0])
    if isinstance(error, SearchError):
        # Its parts can hold what somebody typed, so only the sentences are translated.
        return error.text(lambda sentence: translate(language, sentence))
    if isinstance(error, SaveProblem):
        return message(language, text)  # It already says what happened to the file.
    if isinstance(error, OSError) and error.errno in _SYSTEM and error.strerror:
        # Our own OSErrors with a readable text have no number.
        found = translate(language, _SYSTEM[error.errno])
        return f"{found}\n{error.filename}" if error.filename else found
    return message(language, text)


def local_error(owner: object, error: object) -> str:
    """Return an error, or a finished English report, in the language of its catalog window."""
    return error_text(owner_language(owner), error)
