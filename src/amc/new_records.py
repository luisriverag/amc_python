"""Default values for movies and Extras that people add by hand."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from .model import Movie
from .presentation import COLOR_TAGS, linked_picture_path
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
PICTURES = ("picture", "extra_picture")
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
    for name in (*MOVIE_TEXT_FIELDS, *(f"extra_{field}" for field in EXTRA_FIELDS), *PICTURES):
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
    tag = form.get("color_tag", "").strip() or "0"
    if not (tag.isascii() and tag.isdecimal()) or int(tag[:4]) >= len(COLOR_TAGS):
        raise ValueError("Choose one of the listed color tags.")
    if int(tag):
        values["color_tag"] = int(tag)
    for name in ("checked", "date_today", "extra_checked"):
        if form.get(name) == "1":
            values[name] = True
    return values


def store_defaults(metadata: dict[str, object], values: Mapping[str, Any]) -> None:
    if values:
        metadata[KEY] = dict(values)
    else:
        metadata.pop(KEY, None)


def default_picture(
    metadata: Mapping[str, object],
    catalog: Path | None,
    name: str = "picture",
    keeps: Callable[[str], bool] | None = None,
) -> str:
    """Return the link of a default picture. A file that is gone is left out.

    *keeps* decides this in place of a look at the disk.
    """
    link = str(default_values(metadata).get(name, ""))
    if catalog is None or not link:
        return ""
    return link if (keeps(link) if keeps else linked_picture_path(link, catalog)) else ""


def apply_movie_defaults(
    movie: Movie,
    metadata: Mapping[str, object],
    catalog: Path | None = None,
    keeps: Callable[[str], bool] | None = None,
) -> Movie:
    """Fill a new, empty movie. *catalog* is the file that a picture link starts from."""
    values = default_values(metadata)
    names = (*MOVIE_TEXT_FIELDS, "media_count", "framerate", "checked", "color_tag")
    data = {name: values[name] for name in names if name in values}
    if values.get("date_today"):
        data["date"] = date.today().isoformat()
    if picture := default_picture(metadata, catalog, keeps=keeps):
        data["picture"] = picture
    return Movie.from_dict({**movie.to_dict(), **data}) if data else movie


def apply_extra_defaults(
    row: SupplementaryRow,
    metadata: Mapping[str, object],
    catalog: Path | None = None,
    keeps: Callable[[str], bool] | None = None,
) -> SupplementaryRow:
    """Fill a new, empty Extra."""
    values = default_values(metadata)
    return replace(
        row,
        picture=default_picture(metadata, catalog, "extra_picture", keeps),
        category=str(values.get("extra_category", "")),
        tag=str(values.get("extra_tag", "")),
        created_by=str(values.get("extra_created_by", "")),
        comments=str(values.get("extra_comments", "")),
        checked=bool(values.get("extra_checked")),
    )
