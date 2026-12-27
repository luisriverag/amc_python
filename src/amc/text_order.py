"""Case-insensitive ordering shared by movie fields, groups and Extras."""

from __future__ import annotations

import re
from unicodedata import decimal

from .title_display import current_style

NaturalKey = tuple[tuple[int, int, str], ...]
TextKey = str | NaturalKey
_RUNS = re.compile(r"\d+|\D+")


def natural_key(text: str) -> NaturalKey:
    """Compare decimal runs by magnitude, keeping equal runs stable.

    Comparing lengths and then digits avoids integer conversion limits and
    preserves the complete value even for very long catalog identifiers.
    """
    parts = []
    for match in _RUNS.finditer(text.casefold()):
        part = match[0]
        if part[0].isdecimal():
            if not part.isascii():
                part = "".join(str(decimal(char)) for char in part)
            digits = part.lstrip("0")
            parts.append((0, len(digits), digits))
        else:
            parts.append((1, 0, part))
    return tuple(parts)


def text_key(text: str) -> TextKey:
    return natural_key(text) if current_style().natural_sort else text.casefold()
