"""Choose report columns and keep every group in the selected movie order."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .custom_fields import CustomFieldReader, custom_field_definitions
from .model import Movie
from .texts import translate
from .title_display import shown_title

SLOTS = tuple(f"report_field{n}" for n in range(1, 9))
FIELDS = {
    name: name.replace("_", " ").capitalize()
    for name in (
        "title",
        "original_title",
        "translated_title",
        "year",
        "director",
        "actors",
        "producer",
        "writer",
        "composer",
        "category",
        "country",
        "length",
        "rating",
        "user_rating",
        "certification",
        "borrower",
        "media_type",
        "media_label",
        "date",
        "date_watched",
        "languages",
        "subtitles",
        "video_format",
        "audio_format",
        "resolution",
        "description",
        "comments",
    )
}


@dataclass
class ReportRow:
    movie: Movie
    values: list[str]
    group: str = ""


class ReportDesign:
    def __init__(
        self,
        template: str,
        language: str,
        metadata: dict[str, object],
        columns: tuple[str, ...],
        omit: tuple[str, ...],
        group: str,
        titles: dict[str, str],
    ) -> None:
        labels = {key: translate(language, value) for key, value in FIELDS.items()}
        labels.update(titles)
        labels.update(
            {"custom:" + item.tag: item.label for item in custom_field_definitions(metadata)}
        )
        if (
            len(columns) > len(SLOTS)
            or len(columns) != len(set(columns))
            or any(key not in labels for key in columns)
            or (group and group not in labels)
        ):
            raise ValueError("Choose distinct report fields and a valid group.")
        defaults = ("title", "year", "borrower") if template == "Loans" else tuple(titles)
        keys = columns or tuple(key for key in defaults if key == "title" or key not in omit)
        self.columns = {key: labels[key] for key in keys}
        self.group = group
        self.group_title = labels.get(group, "")
        self.reader = CustomFieldReader(metadata)
        self.template = template

    def _value(self, movie: Movie, key: str) -> str:
        if key == "title":
            return shown_title(movie)
        if key.startswith("custom:"):
            return self.reader.value(movie, key[7:]) or ""
        value = getattr(movie, key)
        return "" if value is None else str(value)

    def rows(self, movies: Iterable[Movie]) -> Iterator[ReportRow]:
        """Keep first-seen group order and the sort order of movies within each group."""
        groups: dict[str, list[Movie]] = {}
        for movie in movies:
            if self.template == "Loans" and not movie.borrower:
                continue
            label = self._value(movie, self.group).strip() if self.group else ""
            groups.setdefault(label, []).append(movie)
        for label, members in groups.items():
            caption = f"{self.group_title} · {label or '—'} ({len(members)})" if self.group else ""
            for movie in members:
                yield ReportRow(movie, [self._value(movie, key) for key in self.columns], caption)
                caption = ""
