"""Values of search expressions, and what the operators and functions do with them."""

from __future__ import annotations

import math
import operator
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

TEXT_LIMIT = 1_000_000
_NUMBER_LIMIT = 10**300


class _Error:
    def __repr__(self) -> str:
        return "ERROR"


ERROR = _Error()


class Blank(str):
    """The missing value of a number field. It compares as empty text, but cannot be added."""


BLANK = Blank("")


class Day(str):
    """A date. Its text stays as written, and dates compare by day."""

    iso: str

    @classmethod
    def of(cls, day: date) -> Day:
        return cls.written(day.isoformat(), day)

    @classmethod
    def written(cls, text: str, day: date) -> Day:
        found = cls(text)
        found.iso = day.isoformat()
        return found

    @property
    def day(self) -> date:
        return date.fromisoformat(self.iso)


class Real(float):
    """A number that remembers how it looks as text, such as 9 or 9.50 instead of 9.0."""

    shown: str

    @classmethod
    def written(cls, text: str, number: float) -> Real:
        found = cls(number)
        found.shown = text
        return found

    def __str__(self) -> str:
        return self.shown


Value = Any  # str, int, float, bool, None or ERROR.

_YEAR_FIRST = re.compile(r"([0-9]{4})([-/.])([0-9]{1,2})\2([0-9]{1,2})")
_YEAR_LAST = re.compile(r"([0-9]{1,2})([-/.])([0-9]{1,2})\2([0-9]{4})")


@lru_cache(maxsize=4096)
def read_day(text: str) -> Day | None:
    """Read 2014-09-20, 2014/9/20, 20/09/2014 or 20.09.2014.

    The day comes before the month, unless that is impossible: 09/20/2014 is also September 20.
    """
    text = text.strip()
    try:
        if match := _YEAR_FIRST.fullmatch(text):
            return Day.written(text, date(int(match[1]), int(match[3]), int(match[4])))
        if match := _YEAR_LAST.fullmatch(text):
            day, month, year = int(match[1]), int(match[3]), int(match[4])
            if month > 12:
                day, month = month, day
            return Day.written(text, date(year, month, day))
    except ValueError:
        pass
    return None


_INTEGER = re.compile(r"[+-]?[0-9]{1,300}")
NUMBER = re.compile(r"[+-]?(?:[0-9]{1,300}(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?")


def read_number(text: str) -> int | float | None:
    """Read a number with a decimal point or a decimal comma."""
    text = text.strip()
    if _INTEGER.fullmatch(text):
        return int(text)
    if NUMBER.fullmatch(text):
        number = float(text.replace(",", "."))
        return number if math.isfinite(number) else None
    return None


def as_text(value: Value) -> str:
    return "" if value is None else str(value)


# Letters that do not come apart into a letter and an accent.
_LETTERS = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "æ": "ae", "œ": "oe", "ð": "d", "þ": "th"})


def plain_text(text: str) -> str:
    """Return small letters without accents."""
    parts = unicodedata.normalize("NFKD", text.casefold())
    return "".join(part for part in parts if not unicodedata.combining(part)).translate(_LETTERS)


# --- Operations on values -------------------------------------------------------------------

COMPARISONS: dict[str, Callable[[Any, Any], bool]] = {
    "=": operator.eq,
    "<>": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}
ORDERED = {"<", ">", "<=", ">="}


def compare(left: Value, right: Value, sign: str) -> Value:
    if left is ERROR or right is ERROR:
        return ERROR
    days = isinstance(left, Day) and isinstance(right, Day)
    if sign == "<--":
        if days and right.iso == left.iso:
            return True
        return as_text(right).casefold() in as_text(left).casefold()
    if days:
        return COMPARISONS[sign](left.iso, right.iso)
    if sign in ORDERED and (left is None or right is None):
        return False
    if left is None or right is None or isinstance(left, str) or isinstance(right, str):
        return COMPARISONS[sign](as_text(left).casefold(), as_text(right).casefold())
    return COMPARISONS[sign](left, right)


def _is_number(value: Value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _whole_division(left: int, right: int) -> int:
    """Divide and drop the rest, towards zero as Pascal does."""
    result = abs(left) // abs(right)
    return -result if (left < 0) != (right < 0) else result


def calculate(left: Value, right: Value, sign: str) -> Value:
    if left is ERROR or right is ERROR:
        return ERROR
    try:
        return _calculate(left, right, sign)
    except (ArithmeticError, ValueError):  # Such as a division by zero or a date after 9999.
        return ERROR


def _calculate(left: Value, right: Value, sign: str) -> Value:
    if type(right) is int and isinstance(left, Day) and sign in "+-":
        return Day.of(left.day + timedelta(days=right if sign == "+" else -right))
    if type(left) is int and isinstance(right, Day) and sign == "+":
        return Day.of(right.day + timedelta(days=left))
    if isinstance(left, Day) and isinstance(right, Day) and sign == "-":
        return (left.day - right.day).days
    if sign == "+" and any(
        isinstance(value, str) and not isinstance(value, (Blank, Day)) for value in (left, right)
    ):
        text = as_text(left) + as_text(right)
        return text if len(text) <= TEXT_LIMIT else ERROR
    if not _is_number(left) or not _is_number(right):
        return ERROR
    result: int | float
    if isinstance(left, int) and isinstance(right, int) or sign == "%":
        if left != int(left) or right != int(right):
            return ERROR
        left, right = int(left), int(right)
        quotient = _whole_division(left, right) if sign in "/%" else 0
        result = {
            "+": left + right,
            "-": left - right,
            "*": left * right,
            "/": quotient,
            "%": left - right * quotient,
        }[sign]
        return result if abs(result) < _NUMBER_LIMIT else ERROR
    result = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}[sign](
        float(left), float(right)
    )
    # 15 digits, as the original keeps. So 0.1 + 0.2 is 0.3.
    if not math.isfinite(result):
        return ERROR
    text = f"{result:.15g}"
    return Real.written(text, float(text))


def cast(value: Value, kind: str) -> Value:
    """Change the type of a value. One that does not fit gives ERROR."""
    if value is ERROR:
        return ERROR
    text = as_text(value)
    if kind == "string":
        return text
    if kind == "bool":
        return text.casefold() == "true" if text.casefold() in {"true", "false"} else ERROR
    if kind == "date":
        return value if isinstance(value, Day) else read_day(text) or ERROR
    number = None if isinstance(value, bool) else read_number(text)
    if number is None:
        return ERROR
    if kind == "int":
        return int(number)
    return Real.written(text, float(number)) if abs(number) < 1e300 else ERROR


def _to_number(value: Value) -> Value:
    text = as_text(value).strip()
    if not re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]+)?", text):
        return None
    number = float(text.replace(",", "."))
    return number if math.isfinite(number) else None


def _to_day(value: Value) -> Value:
    text = as_text(value)
    return read_day(text) if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) else None


def _day_part(name: str) -> Callable[[Value], Value]:
    def part(value: Value) -> Value:
        day = value if isinstance(value, Day) else read_day(as_text(value))
        return None if day is None else getattr(day.day, name)

    return part


def _joined(*values: Value) -> Value:
    text = "".join(map(as_text, values))
    return text if len(text) <= TEXT_LIMIT else ERROR


def _today() -> Value:
    return Day.of(date.today())


@dataclass(frozen=True)
class _Function:
    call: Callable[..., Value]
    kinds: str
    least: int = 1
    most: int = 1


FUNCTIONS = {
    "number": _Function(_to_number, "n"),
    "date": _Function(_to_day, "d"),
    "lower": _Function(lambda value: as_text(value).lower(), "s"),
    "upper": _Function(lambda value: as_text(value).upper(), "s"),
    "plain": _Function(lambda value: plain_text(as_text(value)), "s"),
    "length": _Function(lambda value: len(as_text(value)), "n"),
    "concat": _Function(_joined, "s", 2, 50),
    "year": _Function(_day_part("year"), "n"),
    "month": _Function(_day_part("month"), "n"),
    "today": _Function(_today, "d", 0, 0),
}
