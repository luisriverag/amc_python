"""Read the numbers, dates, times and ratings that other programs write as text.

Each function returns None, or a blank date, for text that it does not understand. The caller
then keeps the text and reports it.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from datetime import date

# Text that programs write for a missing value.
BLANK = {"", "n/a", "na", "-", "–", "—", "\\n", "none", "null", "nan", "?", "unknown"}
_LARGEST = 2**31 - 1
_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "jan january janvier janv enero ene januar",
            "feb february février fevrier févr fevr febrero februar",
            "mar march mars marzo märz mär mrz",
            "apr april avril avr abril abr",
            "may mai mayo",
            "jun june juin junio juni",
            "jul july juillet juil julio juli",
            "aug august août aout agosto ago",
            "sep sept september septembre septiembre",
            "oct october octobre octubre oktober okt",
            "nov november novembre noviembre",
            "dec december décembre decembre déc diciembre dic dezember dez",
        ),
        1,
    )
    for name in names.split()
}
_HOURS = r"(?:h|hr|hrs|hour|hours|heure|heures|hora|horas|std|stunden?|uur|u)\.?"
_MINUTES = r"(?:m|mn|min|mins|minute|minutes|minuto|minutos|minuten|minuti|')\.?"
_SECONDS = r"(?:s|sec|secs|second|seconds|\")\.?"
_CLOCK_WORDS = re.compile(
    rf"(?:(\d+)\s*{_HOURS})?\s*(?:,|and|et|y|und)?\s*(?:(\d+)\s*(?:{_MINUTES})?)?\s*(?:(\d+)\s*{_SECONDS})?"
)
_ISO_DURATION = re.compile(r"pt(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?")
_STARS = re.compile(r"([★*]*)([½☆]*)")
_PLAIN_DATE = re.compile(r"(\d{1,2})([./-])(\d{1,2})\2(\d{4}|\d{2})(?:[ T,].*)?")


def is_blank(text: str) -> bool:
    return text.strip().casefold() in BLANK


def _spaces(text: str) -> str:
    """Return the text on one line. Spreadsheets use several kinds of spaces."""
    return " ".join(re.sub("[\u00a0\u2007\u2009\u202f]", " ", text).split())


def decimal(text: str) -> float | None:
    """Read a number such as 7.5, 7,5, 1,234.5 or 1.234,5."""
    text = _spaces(text)
    if re.fullmatch(r"[+-]?\d{1,3}(?:([ '’])\d{3})(?:\1\d{3})*(?:[.,]\d+)?", text):
        text = re.sub("[ '’]", "", text)
    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+\.\d+|[+-]?\d{1,3}(?:,\d{3}){2,}", text):
        text = text.replace(",", "")
    elif re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+,\d+|[+-]?\d{1,3}(?:\.\d{3}){2,}", text):
        text = text.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d{1,2})?", text):
        return None
    value = float(text.replace(",", "."))
    return value if math.isfinite(value) else None


def whole(text: str, *, largest: int = _LARGEST) -> int | None:
    """Read a whole number such as 12, 12.0, 1,234 or 1 234."""
    text = _spaces(text)
    if re.fullmatch(r"[+-]?\d{1,3}(?:([ .,'’])\d{3})(?:\1\d{3})*", text):
        text = re.sub("[ .,'’]", "", text)
    value = decimal(text)
    if value is None or value != int(value) or abs(value) > largest:
        return None
    return int(text) if re.fullmatch(r"[+-]?\d+", text) else int(value)


def minutes(text: str) -> int | None:
    """Read a running time: 102, 102 min, 1h 42min, 1:42, 1:42:30 or PT1H42M."""
    text = _spaces(text).casefold().strip("()~ ")
    if not text or not text.isascii() and re.search(r"[^\x00-\x7f]", text):
        return None
    found: float | None = None
    clock = re.fullmatch(r"(\d{1,3}):([0-5]?\d)(?::([0-5]?\d)(?:\.\d+)?)?", text)
    if clock:
        first, second = int(clock[1]), int(clock[2])
        if clock[3] is not None:
            found = first * 60 + second + int(clock[3]) / 60
        else:
            # 1:42 is one hour and 42 minutes, but 98:30 can only be minutes and seconds.
            found = first * 60 + second if first < 10 else first + second / 60
    elif match := re.fullmatch(rf"(\d+[.,]\d+)\s*{_HOURS}", text):
        found = float(match[1].replace(",", ".")) * 60
    elif match := re.fullmatch(rf"(\d+(?:[.,]\d+)?)\s*(?:{_MINUTES})?", text):
        # 1,234 is a large number, not one minute.
        found = whole(match[1]) if re.search(r"[.,]\d{3}$", match[1]) else decimal(match[1])
    elif match := _ISO_DURATION.fullmatch(text) or _CLOCK_WORDS.fullmatch(text):
        if any(match.groups()):
            hours, rest, seconds = (float(part or 0) for part in match.groups())
            found = hours * 60 + rest + seconds / 60
    if found is None or found > 100_000:
        return None
    return math.floor(found + 0.5)


def year(text: str) -> int | None:
    """Read a year, alone or inside a date. Two different years are not clear."""
    years = set(re.findall(r"(?<!\d)(?:1[89]|2[01])\d\d(?!\d)", text))
    return int(years.pop()) if len(years) == 1 else None


def rating(text: str, best: float = 10) -> float | None:
    """Read a rating as 0 to 10. *best* is the highest rating of the program."""
    text = _spaces(text)
    if text and (match := _STARS.fullmatch(text)):
        value: float | None = len(match[1]) + 0.5 * match[2].count("½")
        best = max(5, len(match[1]))
    elif match := re.fullmatch(r"([\d.,]+)\s*(?:/|of|out of)\s*(\d+)(?: stars?)?", text):
        value, best = decimal(match[1]), int(match[2])
    elif match := re.fullmatch(r"([\d.,]+)\s*%", text):
        value, best = decimal(match[1]), 100
    else:
        value = decimal(text)
    if value is None or best <= 0 or not 0 <= value <= best:
        return None
    return value if best == 10 else round(value * 10 / best, 2)


def _iso(year_number: int, month: int, day: int) -> str:
    try:
        found = date(year_number, month, day)
    except ValueError:
        return ""
    return found.isoformat()


def day_first(texts: Iterable[str]) -> bool | None:
    """Work out the order of day and month from a column. None means that it is not clear."""
    first = second = False
    for text in texts:
        if match := _PLAIN_DATE.fullmatch(text.strip()):
            first |= int(match[1]) > 12 or match[2] == "."
            second |= int(match[3]) > 12
    return None if first == second else first


def iso_date(text: str, day_comes_first: bool = True) -> str:
    """Return a date as YYYY-MM-DD, or blank text."""
    text = _spaces(text)
    if match := re.match(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?!\d)", text):
        return _iso(int(match[1]), int(match[3]), int(match[4]))
    if match := re.fullmatch(r"(\d{4})(\d\d)(\d\d)", text):
        return _iso(int(match[1]), int(match[2]), int(match[3]))
    if match := _PLAIN_DATE.fullmatch(text):
        first, second = int(match[1]), int(match[3])
        if second > 12 or (not day_comes_first and match[2] != "." and first <= 12):
            first, second = second, first
        return _iso(_full_year(match[4]), second, first)
    words = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th|er|\.)?[ -](?:de )?([^\W\d]+)\.?[ ,-]+(?:de )?(\d{4}|\d\d)(?: .*)?", text)  # fmt: skip
    if words:
        return _iso(_full_year(words[3]), _MONTHS.get(words[2].casefold(), 0), int(words[1]))
    words = re.fullmatch(r"([^\W\d]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})(?: .*)?", text)
    if words:
        return _iso(int(words[3]), _MONTHS.get(words[1].casefold(), 0), int(words[2]))
    return ""


def _full_year(text: str) -> int:
    number = int(text)
    if len(text) > 2:
        return number
    return number + (1900 if number >= 50 else 2000)


def no_date(text: str) -> bool:
    """Tell whether a program wrote its zero date, which means that there is no date."""
    return is_blank(text) or bool(re.match(r"(?:0000|0001|1899|1900-01-0[01])-?", text.strip()))


def yes(text: str) -> bool:
    return text.strip().casefold() in {"1", "true", "yes", "y", "x", "oui", "sí", "si", "ja"}


def names(texts: Iterable[str]) -> str:
    """Join names with commas. Repeated and blank ones are left out."""
    found: dict[str, str] = {}
    for text in texts:
        text = _spaces(text)
        if text:
            found.setdefault(text.casefold(), text)
    return ", ".join(found.values())


def person(name: str, role: str = "") -> str:
    """Return a name with its role, as the original program writes actors."""
    name, role = _spaces(name), _spaces(role)
    return f"{name} ({role})" if name and role else name or role
