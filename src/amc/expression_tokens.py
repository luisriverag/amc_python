"""Split a search expression into its parts, and say where it is wrong."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .expression_values import FUNCTIONS, NUMBER, Real, Value, read_day, read_number

LENGTH_LIMIT = 2_000
TOKEN_LIMIT = 500
# These test every Extra of a movie. The letters are the type of the result.
QUANTIFIERS = {"any": "b", "all": "b", "none": "b", "count": "n"}
_NAMES = {*FUNCTIONS, *QUANTIFIERS, "if"}


class SearchError(ValueError):
    """Says what is wrong with an expression, and where. The text can be translated."""

    def __init__(
        self, message: str, start: int | None = None, end: int = 0, /, **values: object
    ) -> None:
        super().__init__(message)
        self.template = message
        self.start = start
        self.end = max(end, (start or 0) + 1)
        # A long name or number would hide the message.
        self.values = {
            name: f"{value[:80]}…" if isinstance(value, str) and len(value) > 80 else value
            for name, value in values.items()
        }

    def text(self, say: Callable[[str], str] = str) -> str:
        message = say(self.template).format(**self.values)
        if self.start is None:
            return message
        return f"{message} {say('(Character {position})').format(position=self.start + 1)}"

    def __str__(self) -> str:
        return self.text()

    def pointer(self, expression: str) -> str:
        """Return the expression with a mark below the wrong part."""
        if self.start is None:
            return expression
        line = re.sub(r"\s", " ", expression)
        return f"{line}\n{' ' * self.start}{'^' * max(1, min(self.end, len(line)) - self.start)}"


@dataclass(slots=True)
class Token:
    kind: str  # field, text, value, word, sign, cast, name, end
    value: Any
    start: int
    end: int


_CAST = re.compile(r"\(\s*(bool|date|int|float|string|eval)\s*\)", re.IGNORECASE)
_FIELD = re.compile(r"\[([^\[\]\r\n]+)\]")
_SIGN = re.compile(r"<--|<==|<>|>=|<=|[=<>+\-*/%?:(),]")
_WORD = re.compile(r'[^\s\[\]()"<>=+\-*/%?:,]+')
_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?![\w-])")
_POWER_OF_TEN = re.compile(r"[0-9]+(?:\.[0-9]+)?[eE][+-]?[0-9]+(?!\w)")
_COMMA_NUMBER = re.compile(r"[0-9]+,[0-9]+(?![\w,.])")
_ESCAPED = re.compile(r'"((?:[^"\\\r\n]|[\r\n]|\\.|"")*)"')
_PLAIN = re.compile(r'"((?:[^"]|"")*)"')
# C:\Movies and \\server\films, as people paste them. Their backslashes are no escapes.
_PATH = re.compile(r'"(?:[A-Za-z]:\\(?!\\)|\\\\[^\\"]+\\(?![\\"]))')
_FOREIGN = {"!=": "<>", "==": "=", "&&": "and", "||": "or"}


def _read_text(source: str, start: int, *, plain: bool) -> tuple[str, int]:
    """Return a quoted text and its end. A doubled quote stands for one quote.

    Backslash escapes such as ``\\"`` work too, but not in patterns and Windows paths.
    """
    if not plain and not _PATH.match(source, start):
        if match := _ESCAPED.match(source, start):
            body = re.sub(r'\\.|""', lambda m: '\\"' if m[0] == '""' else m[0], match[1])
            try:
                return json.loads(f'"{body}"', strict=False), match.end()
            except ValueError:
                pass  # The backslashes are part of the text.
    match = _PLAIN.match(source, start)
    if match is None:
        raise SearchError("This text has no closing quote.", start, len(source))
    return match[1].replace('""', '"'), match.end()


def read_tokens(source: str) -> list[Token]:
    found: list[Token] = []
    calls: list[bool] = []  # Whether each open bracket belongs to a function.
    pattern = False  # Whether the text of a regular expression comes next.
    at = 0
    while True:
        while at < len(source) and source[at].isspace():
            at += 1
        if len(found) > TOKEN_LIMIT:
            raise SearchError("This expression has too many parts.", at)
        if at == len(source):
            return [*found, Token("end", "", at, at)]
        start = at
        letter = source[at]
        if letter == '"':
            value, at = _read_text(source, at, plain=pattern)
            day = read_day(value)
            found.append(Token("text", value if day is None else day, start, at))
            continue
        if letter == "[":
            match = _FIELD.match(source, at)
            if match is None:
                raise SearchError("Write a field between square brackets, such as [Year].", at)
            at = match.end()
            found.append(Token("field", match[1].strip(), start, at))
            pattern = False
            continue
        if source[at : at + 2] in _FOREIGN:
            wrong = source[at : at + 2]
            raise SearchError(
                "Write {right} instead of {wrong}.",
                at,
                at + 2,
                right=_FOREIGN[wrong],
                wrong=wrong,
            )
        if match := _CAST.match(source, at):
            at = match.end()
            found.append(Token("cast", match[1].casefold(), start, at))
            continue
        if match := _SIGN.match(source, at):
            at = match.end()
            sign = match[0]
            if sign == "(":
                calls.append(bool(found) and found[-1].kind == "name")
            elif sign == ")" and calls:
                calls.pop()
            pattern = sign == "<==" or (pattern and sign in {"(", "+"})
            found.append(Token("sign", sign, start, at))
            continue
        pattern = False
        if match := _ISO_DAY.match(source, at):
            at = match.end()
            day = read_day(match[0])
            if day is None:
                raise SearchError("This date does not exist: {text}", start, at, text=match[0])
            found.append(Token("value", day, start, at))
            continue
        match = _POWER_OF_TEN.match(source, at)
        if match is None and not (calls and calls[-1]):
            match = _COMMA_NUMBER.match(source, at)
        match = match or _WORD.match(source, at)
        assert match is not None  # Every other character has been read above.
        at = match.end()
        found.append(_word(source, match[0], start, at))


def _word(source: str, text: str, start: int, end: int) -> Token:
    if text[0] in "'‘’“”«":
        raise SearchError('Put text between plain double quotes, such as "Metropolis".', start, end)
    if text[0] in "^&|!~":
        raise SearchError("There is no operator {text}.", start, end, text=text[0])
    if text[0] in "0123456789.":
        number = read_number(text)
        if isinstance(number, float) and str(number) != text:
            number = Real.written(text, number)
        if number is not None:
            return Token("value", number, start, end)
        if NUMBER.fullmatch(text) or text.isdigit():
            raise SearchError("This number is too large.", start, end)
    name = text.casefold()
    if name in {"and", "or", "not"}:
        return Token("sign", name, start, end)
    if name in {"true", "false"}:
        return Token("value", name == "true", start, end)
    if name in _NAMES and re.compile(r"\s*\(").match(source, end) and not _CAST.match(source, end):
        return Token("name", name, start, end)
    return Token("word", text, start, end)


_SPECIAL = re.compile(r'[=<>+\-*/%?:"()]|(?:^|\s)(?:and|or|not)(?:\s|$)', re.IGNORECASE)


def literal(text: str) -> Value:
    """Return the value of text without operators, or None for a real expression.

    Catalogs have many such values below ``(eval)``, so this saves most of the work.
    """
    if text[0] == '"' == text[-1] or text[0] == "[" and text[-1] == "]":
        return None
    if (number := read_number(text)) is not None:
        return number
    if (day := read_day(text)) is not None:
        return day
    if text.casefold() in {"true", "false"}:
        return text.casefold() == "true"
    return None if _SPECIAL.search(re.sub(r'"[^"]*"', "", text)) else text
