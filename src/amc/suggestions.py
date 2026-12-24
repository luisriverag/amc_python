"""Suggested values for text fields, taken from the catalog itself."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from .model import Movie
from .supplementary import supplementary_rows

SUGGESTED_FIELDS = (
    "category",
    "certification",
    "country",
    "languages",
    "subtitles",
    "media_type",
    "source",
    "video_format",
    "audio_format",
    "framerate",
)
SUGGESTED_EXTRA_FIELDS = ("category", "tag", "created_by")
SUGGESTION_LIMIT = 200


def _ranked(values: Iterable[object]) -> list[str]:
    """Return the most common values, sorted by name. Spellings that differ in case merge."""
    counts: Counter[str] = Counter()
    spelling: dict[str, str] = {}
    for value in values:
        text = "" if value is None else str(value).strip()
        if text and "\n" not in text:
            key = text.casefold()
            counts[key] += 1
            spelling.setdefault(key, text)
    return sorted((spelling[key] for key, _ in counts.most_common(SUGGESTION_LIMIT)), key=str.lower)


def field_suggestions(movies: Iterable[Movie], field: str) -> list[str]:
    """Return values that other movies use for *field*."""
    if field not in SUGGESTED_FIELDS:
        raise ValueError(f"{field} has no suggested values.")
    return _ranked(getattr(movie, field) for movie in movies)


def extra_suggestions(movies: Iterable[Movie], field: str) -> list[str]:
    """Return values that Extras in the catalog use for *field*."""
    if field not in SUGGESTED_EXTRA_FIELDS:
        raise ValueError(f"{field} has no suggested values.")
    return _ranked(getattr(row, field) for movie in movies for row in supplementary_rows(movie))
