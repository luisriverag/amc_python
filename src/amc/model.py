"""Domain objects used by the catalog."""

from __future__ import annotations

import json
import math
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

_STRING_FIELDS = {
    "title",
    "original_title",
    "translated_title",
    "director",
    "producer",
    "writer",
    "composer",
    "country",
    "category",
    "date",
    "date_watched",
    "borrower",
    "media_label",
    "media_type",
    "source",
    "languages",
    "subtitles",
    "video_format",
    "audio_format",
    "resolution",
    "url",
    "description",
    "comments",
    "actors",
    "picture",
    "certification",
    "file_path",
}
_OPTIONAL_INTEGER_FIELDS = {
    "year",
    "length",
    "media_count",
    "video_bitrate",
    "audio_bitrate",
    "file_size",
    "color_tag",
}
_OPTIONAL_NUMBER_FIELDS = {"rating", "user_rating", "framerate"}

# The names of the fields in AMC XML and CSV files.
_XML_FIELDS = {
    "OriginalTitle": "original_title",
    "TranslatedTitle": "translated_title",
    "FormattedTitle": "title",
    "Director": "director",
    "Producer": "producer",
    "Writer": "writer",
    "Composer": "composer",
    "Country": "country",
    "Category": "category",
    "Certification": "certification",
    "Year": "year",
    "Length": "length",
    "FilePath": "file_path",
    "Rating": "rating",
    "UserRating": "user_rating",
    "ColorTag": "color_tag",
    "Date": "date",
    "DateWatched": "date_watched",
    "Borrower": "borrower",
    # "Disks" and "Size" match Ant Movie Catalog's own field-tag table
    # (Movie Catalog/fields.pas: strTagFields), confirmed against a genuine
    # AMC 4.2.2 XML export: every movie in that file used these
    # two exact attribute names. AMC Python previously used the invented
    # names "MediaCount" and "FileSize" here, which do not appear anywhere
    # in the upstream Delphi source and silently routed every real AMC XML
    # catalog's disk-count and file-size data into `extras` instead of the
    # typed `media_count`/`file_size` fields.
    "MediaLabel": "media_label",
    "MediaType": "media_type",
    "Disks": "media_count",
    "Source": "source",
    "URL": "url",
    "Description": "description",
    "Comments": "comments",
    "Actors": "actors",
    "Languages": "languages",
    "Subtitles": "subtitles",
    "VideoFormat": "video_format",
    "VideoBitrate": "video_bitrate",
    "AudioFormat": "audio_format",
    "AudioBitrate": "audio_bitrate",
    "Resolution": "resolution",
    "Framerate": "framerate",
    "Size": "file_size",
    "Picture": "picture",
}


@dataclass(slots=True)
class Movie:
    """A movie and the most commonly used Ant Movie Catalog fields."""

    number: int = 0
    title: str = ""
    original_title: str = ""
    translated_title: str = ""
    director: str = ""
    producer: str = ""
    writer: str = ""
    composer: str = ""
    country: str = ""
    category: str = ""
    certification: str = ""
    year: int | None = None
    length: int | None = None
    rating: float | None = None
    user_rating: float | None = None
    color_tag: int | None = None
    date: str = ""
    date_watched: str = ""
    borrower: str = ""
    media_label: str = ""
    media_type: str = ""
    media_count: int | None = None
    source: str = ""
    file_path: str = ""
    languages: str = ""
    subtitles: str = ""
    video_format: str = ""
    video_bitrate: int | None = None
    audio_format: str = ""
    audio_bitrate: int | None = None
    resolution: str = ""
    framerate: float | None = None
    file_size: int | None = None
    url: str = ""
    description: str = ""
    comments: str = ""
    actors: str = ""
    checked: bool = False
    picture: str = ""
    extras: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Reject ambiguous values regardless of how the movie was constructed."""
        if isinstance(self.number, bool) or not isinstance(self.number, int):
            raise TypeError("movie number must be an integer")
        if self.number < 0:
            raise ValueError("movie number cannot be negative")
        for name in _STRING_FIELDS:
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"{name} must be a string")
        for name in _OPTIONAL_INTEGER_FIELDS:
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                raise TypeError(f"{name} must be an integer or null")
        for name in _OPTIONAL_NUMBER_FIELDS:
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise TypeError(f"{name} must be a finite number or null")
        if not isinstance(self.checked, bool):
            raise TypeError("checked must be a boolean")
        if not isinstance(self.extras, dict):
            raise TypeError("movie extras must be an object")
        if any(not isinstance(key, str) for key in self.extras):
            raise TypeError("movie extras keys must be strings")
        try:
            encoded_extras = json.dumps(self.extras, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise TypeError(f"movie extras must be JSON-compatible: {error}") from error
        self.extras = json.loads(encoded_extras)
        if not self.date_watched and isinstance(self.extras.get("DateWatched"), str):
            self.date_watched = self.extras.pop("DateWatched")
        if self.rating is not None and not 0 <= self.rating <= 10:
            raise ValueError("rating must be between 0 and 10")
        if self.user_rating is not None and not 0 <= self.user_rating <= 10:
            raise ValueError("user_rating must be between 0 and 10")

    def display_title(self) -> str:
        return self.title or self.translated_title or self.original_title or "(untitled)"

    def to_dict(self) -> dict[str, Any]:
        values = {name: getattr(self, name) for name in self.__dataclass_fields__}
        values["extras"] = deepcopy(self.extras)
        return values

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Movie":
        if not isinstance(value, dict):
            raise TypeError("movie data must be an object")
        known = cls.__dataclass_fields__
        data = {key: val for key, val in value.items() if key in known}
        raw_extras = data.get("extras")
        if raw_extras is not None and not isinstance(raw_extras, dict):
            raise TypeError("movie extras must be an object")
        extras = dict(raw_extras or {})
        extras.update({key: val for key, val in value.items() if key not in known})
        data["extras"] = extras
        return cls(**data)
