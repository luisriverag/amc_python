"""Default values for movies and Extras that people add by hand."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from typing import Any

from .model import Movie
from .supplementary import SupplementaryRow

KEY = "amc_python_new_records"
MOVIE_TEXT_FIELDS = (
    "category",
    "certification",
    "country",
    "languages",
    "subtitles",
    "media_label",
    "media_type",
    "source",
    "video_format",
    "audio_format",
    "resolution",
    "comments",
)
EXTRA_FIELDS = ("category", "tag", "created_by", "comments")
_LIMIT = 4000


def default_values(metadata: Mapping[str, object]) -> dict[str, Any]:
    """Return the stored defaults by form name. Unset names are missing."""
    stored = metadata.get(KEY, {})
    if not isinstance(stored, dict):
        raise ValueError("Invalid default values for new movies.")
    return stored


def defaults_from_form(form: Mapping[str, str]) -> dict[str, Any]:
    """Validate form text. Extra fields start with ``extra_``."""
    values: dict[str, Any] = {}
    for name in (*MOVIE_TEXT_FIELDS, *(f"extra_{field}" for field in EXTRA_FIELDS)):
        text = form.get(name, "").strip()
        if len(text) > _LIMIT:
            raise ValueError(f"Default values can hold up to {_LIMIT} characters.")
        if text:
            values[name] = text
    for name, convert, label in (
        ("media_count", int, "Media count"),
        ("framerate", float, "Framerate"),
    ):
        text = form.get(name, "").strip()
        if not text:
            continue
        try:
            number = convert(text)
        except ValueError as error:
            raise ValueError(f"{label} must be a number.") from error
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{label} must be zero or more.")
        values[name] = number
    for name in ("checked", "date_today", "extra_checked"):
        if form.get(name) == "1":
            values[name] = True
    return values


def store_defaults(metadata: dict[str, object], values: Mapping[str, Any]) -> None:
    if values:
        metadata[KEY] = dict(values)
    else:
        metadata.pop(KEY, None)


def apply_movie_defaults(movie: Movie, metadata: Mapping[str, object]) -> Movie:
    """Fill a new, empty movie."""
    values = default_values(metadata)
    names = (*MOVIE_TEXT_FIELDS, "media_count", "framerate", "checked")
    data = {name: values[name] for name in names if name in values}
    if values.get("date_today"):
        data["date"] = date.today().isoformat()
    return Movie.from_dict({**movie.to_dict(), **data}) if data else movie


def apply_extra_defaults(row: SupplementaryRow, metadata: Mapping[str, object]) -> SupplementaryRow:
    """Fill a new, empty Extra."""
    values = default_values(metadata)
    return replace(
        row,
        category=str(values.get("extra_category", "")),
        tag=str(values.get("extra_tag", "")),
        created_by=str(values.get("extra_created_by", "")),
        comments=str(values.get("extra_comments", "")),
        checked=bool(values.get("extra_checked")),
    )
