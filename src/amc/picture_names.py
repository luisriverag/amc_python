"""Build file names for copied and exported pictures, like AMC's file naming options."""

from __future__ import annotations

from dataclasses import dataclass

from .custom_fields import custom_field_definitions, shown_custom_fields
from .model import Movie
from .supplementary import SupplementaryRow

PREFIXES = {"": "Nothing", "catalog": "Catalog name", "export": "Folder name"}
MOVIE_PARTS = {
    "": "Nothing",
    "original": "Current file name",
    "number": "Movie number",
    "media_label": "Media label",
    "title": "Title",
    "original_title": "Original title",
    "translated_title": "Translated title",
}
EXTRA_PARTS = {"": "Nothing", "number": "Extra number", "tag": "Extra tag", "title": "Extra title"}


@dataclass(frozen=True)
class PictureNaming:
    prefix: str = ""
    movie: str = "number"
    extra: str = "number"
    prefix_separator: str = "_"
    extra_separator: str = "_"
    leading_zeros: bool = False
    extra_zeros: bool | None = None

    def __post_init__(self) -> None:
        custom = self.movie.startswith("custom:") and len(self.movie) > len("custom:")
        if (
            self.prefix not in PREFIXES
            or self.extra not in EXTRA_PARTS
            or not (custom or self.movie in MOVIE_PARTS)
        ):
            raise ValueError("Choose listed parts for the picture names.")
        if len(self.prefix_separator) > 20 or len(self.extra_separator) > 20:
            raise ValueError("Separators can have up to 20 characters.")

    def stem(
        self,
        movie: Movie,
        row: SupplementaryRow | None,
        position: int,
        *,
        original: str,
        catalog: str,
        export: str,
        last_movie: int,
        last_extra: int,
        metadata: dict[str, object],
    ) -> str:
        """Return a name without its suffix. Forbidden characters are still in it."""

        def number(value: int, last: int, pad: bool | None = None) -> str:
            if pad is None:
                pad = self.leading_zeros
            return str(value).zfill(len(str(last))) if pad else str(value)

        first = ""
        if self.movie == "original":
            first = original
        elif self.movie == "number":
            first = number(movie.number, last_movie)
        elif self.movie == "title":
            first = movie.display_title()
        elif self.movie.startswith("custom:"):
            tag = self.movie.removeprefix("custom:").casefold()
            fields = shown_custom_fields(movie, metadata)
            first = next((field.value for field in fields if field.tag.casefold() == tag), "")
        elif self.movie:
            first = getattr(movie, self.movie)
        second = ""
        if row is not None and self.movie != "original":
            if self.extra == "number":
                second = number(position, last_extra, self.extra_zeros)
            elif self.extra:
                second = getattr(row, self.extra)
        separator = self.extra_separator if first and second else ""
        name = f"{first}{separator}{second}" or "untitled"
        prefix = {"catalog": catalog, "export": export}.get(self.prefix, "")
        start = f"{prefix}{self.prefix_separator}" if prefix else ""
        return name if name.startswith(start) else start + name


def movie_parts(metadata: dict[str, object]) -> dict[str, str]:
    """Return the movie part choices, with the catalog's custom fields."""
    custom = {f"custom:{item.tag}": item.label for item in custom_field_definitions(metadata)}
    return {**MOVIE_PARTS, **custom}
