"""Escape texts for web pages, and show finished pages in the language of the visitor.

The web modules import this module under the name ``html``. ``escape`` marks a value as data, and
the pages are translated at one place, in ``finish``. That is why it can never change a value of
the catalog: everything that is not written in the program itself has to pass ``escape`` anyway,
and marked text is left alone. The marks are characters that Unicode reserves for use inside a
program. They are removed from every value and from every finished page. An English page has none.

- ``escape(value)``: any value, such as a title, a file name or a text that somebody typed.
- ``shown(text)``: a text of this program that is in a variable, such as a label or an error.
- ``translated(text)``: the same without escaping, for functions that take a ``say``.
- ``Value(text)``: a name from the catalog for a function that shows a label.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar

from .texts import LANGUAGES, error_text, translate, translate_parts

_START, _END, _RAW, _RAW_END = "\ufdd0", "\ufdd1", "\ufdd2", "\ufdd3"
_MARKS = (_START, _END, _RAW, _RAW_END)
_language: ContextVar[str] = ContextVar("amc_web_language", default="en")
_mark_always: ContextVar[bool] = ContextVar("amc_web_mark", default=False)

unescape = html.unescape

_TOKEN = re.compile(
    rf"{_RAW}.*?{_RAW_END}"
    r"|<!--.*?-->"
    r"|<(?P<skip>script|style|pre|textarea|code)\b[^<>]*>.*?</(?P=skip)>"
    r"""|<(?:"[^"]*"|'[^']*'|[^<>'"])*>"""
    r"|[^<" + _RAW + r"]+|.",
    re.DOTALL,
)
_ATTRIBUTE = re.compile(
    r"""(?P<name>\s(?:aria-label|placeholder|title|alt|label|data-confirm)=)"""
    r"""(?P<quote>["'])(?P<text>.*?)(?P=quote)""",
    re.DOTALL,
)
_DATA = re.compile(f"{_START}(.*?){_END}", re.DOTALL)


def use_language(language: str) -> None:
    """Choose the language of the pages that the current request makes."""
    _language.set(language if language in LANGUAGES else "en")


def language() -> str:
    return _language.get()


@contextmanager
def marked() -> Iterator[None]:
    """Mark values also in English, for parts of a page that are kept for later requests."""
    before = _mark_always.set(True)
    try:
        yield
    finally:
        _mark_always.reset(before)


def escape(value: str, quote: bool = True) -> str:
    """Escape a value. It is never translated."""
    text = html.escape(value, quote=quote)
    if _language.get() == "en" and not _mark_always.get():
        return text
    return f"{_START}{plain(text)}{_END}"


def translated(text: str, /, **values: object) -> str:
    """Return a text of this program in the language of the page, not escaped yet."""
    if isinstance(text, Value):
        return str(text)
    return translate(_language.get(), text, **values)


def literal(text: str) -> str:
    """Escape a text of this program that ``finish`` translates, such as an option without value."""
    return html.escape(text)


def labels(names: Mapping[str, str]) -> dict[str, str]:
    """Keep the names of custom fields as they are. The other names belong to this program."""
    return {
        key: Value(name) if key.startswith(("custom:", "custom_fields.")) else name
        for key, name in names.items()
    }


def shown(text: object, /, **values: object) -> str:
    """Escape a text of this program in the language of the page.

    *text* can be an error, or have fields such as ``{name}`` for *values*. Use a data text from
    ``escape`` where the text can come from the catalog.
    """
    if isinstance(text, Value):
        return escape(text)
    chosen = _language.get()
    if values:
        return escape(translate(chosen, str(text), **values))
    return escape(error_text(chosen, text))


class Value(str):
    """A text of the catalog that is given to a function that shows labels."""


def raw(markup: str) -> str:
    """Keep finished markup, such as a movie in a template of the owner, as it is."""
    if _language.get() == "en" and not _mark_always.get():
        return markup
    return f"{_RAW}{plain(markup)}{_RAW_END}"


def plain(markup: str) -> str:
    """Return markup without marks, for anything that does not pass ``finish``."""
    # Most pages have no markers. Native substring scans avoid a translation
    # table lookup for every character of a long Unicode document.
    for marker in _MARKS:
        markup = markup.replace(marker, "")
    return markup


def _text(chosen: str, text: str) -> str:
    pieces = _DATA.split(text)
    parts, values = pieces[::2], pieces[1::2]
    if not any(any(map(str.isalpha, part)) for part in parts):
        return "".join(pieces)
    first, last = parts[0], parts[-1]
    before = first[: len(first) - len(first.lstrip())]
    after = last[len(last.rstrip()) :] if len(parts) > 1 or last.strip() else ""
    parts[0] = parts[0].lstrip()
    parts[-1] = parts[-1].rstrip()
    parts = [re.sub(r"\s+", " ", html.unescape(part)) for part in parts]
    # The values are escaped already, so escape the words around them only.
    slots = [f"{_START}{index}{_END}" for index in range(len(values))]
    found = translate_parts(chosen, parts, slots)
    if found is None:
        return "".join(pieces)
    found = _DATA.sub(lambda match: values[int(match[1])], html.escape(found))
    return before + found + after


def finish(page: str) -> str:
    """Return a finished page in the language of the visitor, without marks."""
    chosen = _language.get()
    if chosen == "en":
        return plain(page)
    output: list[str] = []
    option = -1  # Position of an option that sends its own text.
    for match in _TOKEN.finditer(page):
        token = match[0]
        if token[0] == _RAW or match["skip"] or token.startswith("<!--"):
            output.append(token)
        elif token[0] == "<":
            output.append(
                _ATTRIBUTE.sub(
                    lambda item: (
                        f"{item['name']}{item['quote']}{_text(chosen, item['text'])}{item['quote']}"
                    ),
                    token,
                )
            )
            plain_option = re.match(r"<option(?![^>]*\svalue=)", token)
            option = len(output) - 1 if plain_option else -1
        else:
            text = _text(chosen, token)
            if option >= 0 and text != token and _START not in token:
                value = plain(token).strip()
                output[option] = (
                    f"{output[option][:-1]} value='{html.escape(html.unescape(value))}'>"
                )
            option = -1
            output.append(text)
    return plain("".join(output))
