"""Regular expressions that a person enters, with limits on time and memory.

A short expression such as ``(a|aa)+$`` can run for years on a normal file name. On the
web server that would stop every visitor.
"""

from __future__ import annotations

import math
import re
from typing import Any

import regex

TIME_LIMIT = 2.0
_REPEAT_LIMIT = 100_000
_COUNT = re.compile(r"\{(\d*),?(\d*)\}")


def compile_timed(pattern: str, *, ignore_case: bool = False) -> regex.Pattern[str]:
    """Compile an expression. Raise ValueError when it is not usable."""
    # Nested counts multiply while compiling, before a time limit can apply.
    counts = [max(int(n or 1) for n in match.groups()) for match in _COUNT.finditer(pattern)]
    if math.prod(max(count, 1) for count in counts) > _REPEAT_LIMIT:
        raise ValueError("the repeat counts are too high")
    try:
        return regex.compile(pattern, regex.V0 | (regex.IGNORECASE if ignore_case else 0))
    except (regex.error, OverflowError, RecursionError) as error:
        raise ValueError(str(error)) from error


def replace_timed(found: regex.Pattern[str], replacement: str, text: str) -> tuple[str, int]:
    """Return the new text and the number of replacements."""
    try:
        result: Any = found.subn(replacement, text, timeout=TIME_LIMIT)
    except TimeoutError as error:
        raise ValueError(f"This expression takes too long: {found.pattern[:80]}") from error
    return result
