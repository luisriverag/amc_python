"""Make incoming movies fit the catalog that takes them, without losing a value."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .import_notes import note, short
from .model import Movie
from .xml_text import read_fragment

if TYPE_CHECKING:
    from .catalog import Catalog
    from .import_notes import ImportNote

_SECTIONS = ("native", "amc_xml")
_WORDS = re.compile(r"\w+")
_INTERNAL = ("native_", "xml_", "amc_python_")


def is_native(path: Path) -> bool:
    """Tell whether a working catalog is an AMC file. Some old ones hold JSON."""
    from .storage import _looks_like_json, _read_prefix

    if path.suffix.casefold() != ".amc":
        return False
    return not (path.exists() and _looks_like_json(_read_prefix(path)))


def adopt_definitions(
    current: Catalog, incoming: Catalog, path: Path, *, add: bool = True
) -> Catalog:
    """Add the custom fields of the file that *current* does not have, and return the movies.

    Existing fields keep their settings. The owner and other settings of the file stay behind.
    Without *add*, the values of other fields become extra values.
    """
    from .catalog import Catalog
    from .custom_fields import CustomFieldReader, custom_field_definitions, with_custom_values
    from .field_definitions import plan_definitions, working_namespace
    from .field_options import convert_value

    space = working_namespace(incoming, Path("file.xml"))
    section = incoming.metadata.get(space)
    entries = section.get("custom_fields") if isinstance(section, dict) else None
    entries = entries if isinstance(entries, list) else []
    known = {item.tag.casefold() for item in custom_field_definitions(current.metadata)}
    new = [
        entry
        for entry in entries
        if isinstance(entry, dict) and str(entry.get("tag", "")).casefold() not in known
    ]
    if new and add:
        source = Catalog(metadata={space: {"custom_fields": new}})
        current.replace_contents(plan_definitions(current, source, path).catalog)
    fields = {
        item.tag.casefold(): item
        for item in CustomFieldReader(current.metadata).fields(Movie())
        if item.kind != "ftVirtual"
    }
    reader = CustomFieldReader(incoming.metadata)
    tags = {item.tag for item in custom_field_definitions(incoming.metadata)}
    movies = []
    for movie in incoming:
        values = {f.tag: f.value for f in reader.fields(movie) if f.value and f.kind != "ftVirtual"}
        movie = _without_definitions(movie, tags)
        changes, extras = {}, dict(movie.extras)
        for tag, value in values.items():
            field = fields.get(tag.casefold())
            fitted = None if field is None else convert_value(value, field.kind)
            if field is None or fitted is None:
                extras[f"{tag} (custom field)"] = value
            else:
                changes[field.tag] = fitted
        movies.append(with_custom_values(replace(movie, extras=extras), current.metadata, changes))
    kept = {key: value for key, value in incoming.metadata.items() if key not in _SECTIONS}
    result = Catalog(movies, metadata=kept)
    result.notes = incoming.notes
    return result


def _without_definitions(movie: Movie, tags: set[str]) -> Movie:
    extras = {
        key: value
        for key, value in movie.extras.items()
        if key != "native_custom_values" and key not in tags
    }
    sections = extras.get("xml_movie_sections")
    if isinstance(sections, list):
        kept = []
        for text in sections:
            node = read_fragment(text)
            if node.tag != "CustomFields":
                kept.append(text)
                continue
            for tag, value in node.attrib.items():
                if tag not in tags and value:
                    extras.setdefault(tag, value)
        if kept:
            extras["xml_movie_sections"] = kept
        else:
            del extras["xml_movie_sections"]
    return replace(movie, extras=extras)


def needs_definitions(current: Catalog, incoming: Catalog, path: Path) -> bool:
    """Tell whether the file and the catalog have different settings for custom fields."""
    if is_native(path) and (
        "amc_xml" in incoming.metadata
        or any("xml_movie_sections" in movie.extras for movie in incoming)
    ):
        return True
    return any(
        name in incoming.metadata
        and any(section in current.metadata for section in _SECTIONS)
        and current.metadata.get(name) != incoming.metadata[name]
        for name in _SECTIONS
    )


def fit_values(movie: Movie) -> Movie:
    """Change values to what an AMC file can hold. Nothing is dropped here."""
    from .storage import _XML_SUPPLEMENT_FIELDS, _xml_true

    extras = dict(movie.extras)
    changes: dict[str, Any] = {}
    title, original, translated = movie.title, movie.original_title, movie.translated_title
    if title and (original or translated):
        # AMC builds the shown title from these two.
        if title in {original, f"{original} ({translated})"}:
            changes["title"] = ""
        elif not translated:
            changes.update(title="", translated_title=title)
        elif not original:
            changes.update(title="")
            if title != translated:
                changes["original_title"] = title
        elif title != translated:
            changes["title"] = ""
            if not set(_WORDS.findall(title)) <= set(_WORDS.findall(f"{original} {translated}")):
                extras.setdefault("Title", title)
        else:
            changes["title"] = ""
    for name in ("rating", "user_rating"):
        value = getattr(movie, name)
        if value is not None:
            changes[name] = round(value, 1)
    for name in ("date", "date_watched"):
        value = getattr(movie, name)
        if value and not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
            changes[name] = ""
            extras[name.replace("_", " ").capitalize()] = value
    for old, new in (
        ("xml_file_size_text", "native_file_size_text"),
        ("xml_framerate_text", "native_framerate_text"),
    ):
        if old in extras:
            extras.setdefault(new, extras.pop(old))
    sections = extras.pop("xml_movie_sections", None)
    if isinstance(sections, list):
        records = extras.get("native_supplementary_records")
        records = list(records) if isinstance(records, list) else []
        others = []
        for text in sections:
            section = read_fragment(text)
            if section.tag != "Extras":
                others.append(text)  # adopt_definitions reads the custom fields.
                continue
            for node in section.findall("Extra"):
                record: dict[str, object] = {
                    key: node.get(tag, "") for key, tag in _XML_SUPPLEMENT_FIELDS.items()
                }
                record["checked"] = _xml_true(node.get("EChecked", ""))
                records.append(record)
        if records:
            extras["native_supplementary_records"] = records
        if others:
            extras["xml_movie_sections"] = others
    path = extras.pop("media_path", "")
    if isinstance(path, str) and path and not movie.file_path:
        changes["file_path"] = path
    for name in ("media_analysis", "media_audio_codec", "media_audio_channels"):
        extras.pop(name, None)
    parts = extras.pop("media_parts", None)
    if isinstance(parts, list):
        extras["Files"] = "\n".join(map(str, parts))
    return replace(movie, **changes, extras=extras)


def loose_values(movie: Movie, tags: frozenset[str] = frozenset()) -> dict[str, str]:
    """Return the extra values that an AMC file has no place for."""
    return {
        name: value if isinstance(value, str) else str(value)
        for name, value in movie.extras.items()
        if name not in tags and not name.startswith(_INTERNAL) and value not in (None, "")
    }


def into_comments(movie: Movie, tags: frozenset[str] = frozenset()) -> Movie:
    """Write the extra values below the comments, one on each line."""
    loose = loose_values(movie, tags)
    names = [name for name in movie.extras if name not in tags and not name.startswith(_INTERNAL)]
    if not names:
        return movie
    lines = [f"{name}: {value}" for name, value in loose.items()]
    comments = "\n".join(filter(None, (movie.comments, *lines)))
    extras = {key: value for key, value in movie.extras.items() if key not in names}
    return replace(movie, comments=comments, extras=extras)


def field_tags(metadata: Mapping[str, object]) -> frozenset[str]:
    """Return the tags of the custom fields. Their values can also be among the extra values."""
    from .custom_fields import custom_field_definitions

    return frozenset(item.tag for item in custom_field_definitions(dict(metadata)))


def fitted_catalog(incoming: Catalog, path: Path) -> Catalog:
    """Return the movies with values that the catalog at *path* can hold."""
    from .catalog import Catalog

    if not is_native(path):
        return incoming
    result = Catalog(map(fit_values, incoming), metadata=incoming.metadata)
    result.notes = incoming.notes
    return result


def replacement(incoming: Catalog, path: Path) -> Catalog:
    """Return the catalog to write when a file replaces the whole catalog."""
    from .catalog import Catalog

    if not is_native(path):
        return incoming
    ready = fitted_catalog(incoming, path)
    if needs_definitions(Catalog(), ready, path):
        base = Catalog()
        settings = ready.metadata.get("amc_xml")
        ready = adopt_definitions(base, ready, path)
        if isinstance(settings, dict):
            # The owner and the other settings of the file replace the ones of the catalog.
            other = {key: value for key, value in settings.items() if key != "custom_fields"}
            other.setdefault("gui_properties", settings.get("g_u_i_properties", ""))
            own = base.metadata.get("native")
            base.metadata["native"] = {**other, **(own if isinstance(own, dict) else {})}
        ready.metadata.update(base.metadata)
    tags = field_tags(ready.metadata)
    return Catalog((into_comments(movie, tags) for movie in ready), metadata=ready.metadata)


def _filled_settings(catalog: Catalog) -> list[str]:
    names = []
    for section in (catalog.metadata.get(name) for name in _SECTIONS):
        if isinstance(section, dict):
            names += [n for n in ("owner", "mail", "site", "description") if section.get(n)]
    return names


def import_notes(
    current: Catalog, before: Catalog, incoming: Catalog, path: Path
) -> list[ImportNote]:
    """Tell what the catalog at *path* does to these movies. *before* has the values of the file."""
    result = []
    if needs_definitions(current, incoming, path) and (names := _filled_settings(incoming)):
        result.append(
            note(
                "These settings of the file do not replace the ones of the catalog: {names}",
                names=", ".join(names),
            )
        )
    if not len(incoming):
        result.append(note("The file has no movies."))
    tags = field_tags(incoming.metadata)
    if is_native(path):
        ratings = ("rating", "user_rating")
        if count := sum(
            any(getattr(old, name) != getattr(new, name) for name in ratings)
            for old, new in zip(before, incoming)
        ):
            result.append(
                note("Ratings that were rounded to one decimal: {count} movie(s).", count=count)
            )
        if any(loose_values(movie, tags) for movie in incoming):
            result.append(
                note(
                    "This AMC catalog has no place for extra values. "
                    "They are added to the comments of new movies."
                )
            )
        if wrong := [movie for movie in incoming if not _fits_windows(movie)]:
            result.append(
                note(
                    "An AMC catalog holds Western European letters only. It cannot take {count} "
                    "movie(s), such as “{title}”. Leave them out, or save the catalog as JSON "
                    "first.",
                    count=len(wrong),
                    title=short(wrong[0].display_title()),
                )
            )
    elif any(loose_values(movie, tags) for movie in incoming):
        result.append(
            note(
                "The catalog file keeps extra values, but the movie windows do not show them. To "
                "see one, add a custom field with the same name before the import."
            )
        )
    if any(loose_values(movie, field_tags(incoming.metadata)) for movie in before):
        result.append(note("Updates of existing movies do not take extra values."))
    if any(movie.borrower for movie in incoming):
        result.append(note("New movies keep their borrower. Updates never change loans."))
    return result


def _fits_windows(movie: Movie) -> bool:
    from .native import _encode_native_string

    def texts(value: object) -> Any:
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for key, item in value.items():
                if key not in {"native_picture_base64", "picture_base64"}:
                    yield from texts(item)
        elif isinstance(value, list):
            for item in value:
                yield from texts(item)

    try:
        for text in texts(movie.to_dict()):
            _encode_native_string(text, "cp1252")
    except UnicodeEncodeError:
        return False
    return True


def check_letters(movies: Iterable[Movie]) -> None:
    """Name a movie that an AMC file cannot hold, before the file is written."""
    for movie in movies:
        if not _fits_windows(movie):
            raise ValueError(
                f"The movie “{short(movie.display_title())}” has letters that an AMC catalog "
                "cannot hold. Leave it out, or save the catalog as JSON first."
            )
