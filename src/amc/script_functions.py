"""Side-effect-free text, comparison, and path functions of the AMC script host."""

from __future__ import annotations

import locale
import math
import ntpath
import re
from collections.abc import Callable
from typing import Any
from unicodedata import combining, normalize

from .script_text import ANSI_CHARACTERS, integer, lower, real, real_text, upper

NOT_HANDLED = object()
MAX_TEXT = 256 * 1024

# Scripts see one fixed Windows layout. It never reveals the collector's folders,
# and files under it exist only when they were approved for the run.
APP_DIR = "C:\\AMC\\"
CATALOG_DIR = APP_DIR + "Catalogs\\"
DIRECTORIES = {
    "dirapp": APP_DIR,
    "dirdata": APP_DIR,
    "dirdocs": APP_DIR,
    "dirtemplates": APP_DIR + "Templates\\",
    "dirscripts": APP_DIR + "Scripts\\",
    "dircatalogs": CATALOG_DIR,
}

# A recorded page may use a different alphabet from the script. Keep the
# one-based offsets valid even for case folds like ß -> ss and combining marks.
_ANSI_LOWER = str.maketrans(
    {char: char.casefold() for char in ANSI_CHARACTERS if len(char.casefold()) == 1}
)
_ANSI_UNACCENTED = str.maketrans(
    {
        char: plain
        for char in ANSI_CHARACTERS
        if len(plain := "".join(c for c in normalize("NFD", char) if not combining(c))) == 1
    }
)


def expand(name: str) -> str:
    """Resolve a script path against the catalog folder, as AMC does."""
    return ntpath.normpath(ntpath.join(CATALOG_DIR, name))


def _fold(text: str, ignore_case: bool, ignore_accents: bool) -> str:
    if ignore_accents:
        text = text.translate(_ANSI_UNACCENTED)
    return text.translate(_ANSI_LOWER) if ignore_case else text


def _compare(left: str, right: str, ignore_case: bool, ignore_accents: bool) -> int:
    order = locale.strcoll(
        _fold(left, ignore_case, ignore_accents), _fold(right, ignore_case, ignore_accents)
    )
    return (order > 0) - (order < 0)


def _natural(left: str, right: str, ignore_case: bool, ignore_accents: bool) -> int:
    first, second = (re.findall(r"[0-9]+|[^0-9]+", text) for text in (left, right))
    for a, b in zip(first, second):
        if a[0] in "0123456789" and b[0] in "0123456789":
            # Compare digits as text: scripts control the length of the number.
            x, y = a.lstrip("0"), b.lstrip("0")
            order = (len(x), x) > (len(y), y), (len(x), x) < (len(y), y)
            result = order[0] - order[1]
        else:
            result = _compare(a, b, ignore_case, ignore_accents)
        if result:
            return result
    return (len(first) > len(second)) - (len(first) < len(second))


def _search(
    needle: str, text: str, ignore_case: bool, ignore_accents: bool, position: int, last: bool
) -> int:
    if not needle or (last and position < 1):
        return 0
    needle, text = (_fold(value, ignore_case, ignore_accents) for value in (needle, text))
    if last:
        return text.rfind(needle, 0, position) + 1
    return text.find(needle, max(position, 1) - 1) + 1


def _repeat(char: str, count: int) -> str:
    if not char:
        raise ValueError("StringOfChar requires a character")
    if count > MAX_TEXT:
        raise ValueError("script string size limit reached")
    return char[0] * max(count, 0)


def _whole(value: float) -> int:
    if not -(2**63) <= value < 2**63:
        raise ValueError("script Round expects a number within the integer range")
    return int(value)


def _root(value: float) -> float:
    if value < 0:
        raise ValueError("script square root of a negative number")
    return math.sqrt(value)


_REAL = (int, float)
_BOOLS = (int, int)
_FUNCTIONS: dict[tuple[str, int], tuple[tuple[Any, ...], Callable[..., Any]]] = {
    # The first group is the standard library of the Pascal engine itself.
    ("trim", 1): ((str,), lambda text: text.strip(" ")),
    ("fulltrim", 1): ((str,), lambda text: text.strip(" \t\n\r")),
    ("uppercase", 1): ((str,), lambda text: upper(text, accents=False)),
    ("lowercase", 1): ((str,), lambda text: lower(text, accents=False)),
    ("ansiuppercase", 1): ((str,), lambda text: upper(text, accents=True)),
    ("ansilowercase", 1): ((str,), lambda text: lower(text, accents=True)),
    ("ansiupfirstletter", 1): ((str,), lambda text: upper(text[:1], accents=True) + text[1:]),
    ("pos", 2): ((str, str), lambda part, text: text.find(part) + 1 if part else 0),
    ("copy", 3): (
        (str, int, int),
        lambda text, start, count: text[max(start - 1, 0) :][: max(count, 0)],
    ),
    ("left", 2): ((str, int), lambda text, count: text[: max(count, 0)]),
    ("strget", 2): ((str, int), lambda text, at: text[at - 1 : at] if at > 0 else ""),
    ("stringofchar", 2): ((str, int), _repeat),
    ("replicate", 2): ((str, int), _repeat),
    ("strtoint", 2): (((str, int), int), integer),
    ("strtofloat", 1): ((str,), lambda text: real(text) or 0.0),
    ("floattostr", 1): ((_REAL,), real_text),
    ("round", 1): ((_REAL,), lambda value: _whole(round(value))),
    ("trunc", 1): ((_REAL,), _whole),
    ("int", 1): ((_REAL,), lambda value: _whole(value + 0.5)),
    ("abs", 1): ((_REAL,), lambda value: abs(float(value))),
    ("sin", 1): ((_REAL,), math.sin),
    ("cos", 1): ((_REAL,), math.cos),
    ("tan", 1): ((_REAL,), math.tan),
    ("sqrt", 1): ((_REAL,), _root),
    ("pi", 0): ((), lambda: math.pi),
    ("ansiposex", 4): ((str, str, *_BOOLS), lambda n, t, c, a: _search(n, t, c, a, 1, False)),
    ("ansiposex2", 5): (
        (str, str, *_BOOLS, int),
        lambda n, t, c, a, start: _search(n, t, c, a, start, False),
    ),
    ("ansilastposex", 4): (
        (str, str, *_BOOLS),
        lambda n, t, c, a: _search(n, t, c, a, len(t), True),
    ),
    ("ansilastposex2", 5): (
        (str, str, *_BOOLS, int),
        lambda n, t, c, a, end: _search(n, t, c, a, end, True),
    ),
    ("ansicompare", 4): ((str, str, *_BOOLS), _compare),
    ("ansicomparestr", 2): ((str, str), lambda a, b: _compare(a, b, False, False)),
    ("ansicomparetext", 2): ((str, str), lambda a, b: _compare(a, b, True, False)),
    ("ansinatcompare", 4): ((str, str, *_BOOLS), _natural),
    ("ansinatcomparestr", 2): ((str, str), lambda a, b: _natural(a, b, False, False)),
    ("ansinatcomparetext", 2): ((str, str), lambda a, b: _natural(a, b, True, False)),
    ("ansibestfitus", 1): ((str,), lambda text: _fold(text, False, True)),
    ("includetrailingpathdelimiter", 1): (
        (str,),
        lambda path: path if path.endswith(("/", "\\")) else path + "\\",
    ),
    ("excludetrailingpathdelimiter", 1): (
        (str,),
        lambda path: path[:-1] if path.endswith(("/", "\\")) else path,
    ),
    ("expandfilename", 1): ((str,), expand),
    ("extractrelativepath", 2): ((str, str), lambda base, path: _relative(base, path)),
    ("getcurrentdir", 0): ((), lambda: CATALOG_DIR[:-1]),
}


def _relative(base: str, path: str) -> str:
    """Express a path from the folder part of *base*, keeping other drives absolute."""
    folder = base[: len(base) - len(ntpath.basename(base))]
    if not folder or ntpath.splitdrive(folder)[0].lower() != ntpath.splitdrive(path)[0].lower():
        return path
    return ntpath.relpath(path, folder)


def pure_function(name: str, values: list[Any]) -> Any:
    entry = _FUNCTIONS.get((name, len(values)))
    if entry is None:
        return NOT_HANDLED
    kinds, function = entry
    if any(not isinstance(value, kind) for value, kind in zip(values, kinds, strict=True)):
        raise ValueError(f"script {name} received a value of the wrong type")
    return function(*values)
