"""Work out what a sync would write to each copy, before anything is written."""

from __future__ import annotations

import filecmp
import json
from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .catalog import Catalog
from .custom_fields import custom_field_definitions, with_custom_values
from .field_definitions import plan_definitions
from .identity import KEY, forget, identity_maps
from .import_notes import ImportNote, note, short
from .loans import METADATA_KEY, history
from .model import _OPTIONAL_INTEGER_FIELDS, _STRING_FIELDS, Movie
from .native import _encode_native_string
from .new_records import KEY as NEW_RECORDS
from .picture_tools import relative_link
from .presentation import FolderNames, linked_picture_path
from .schema_review import DEFAULTS, current_default, plan_field_change
from .sync_records import (
    ARCHIVE,
    COMPANIONS,
    DETAIL_GROUPS,
    FLAGS,
    SET_SETTINGS,
    ExtraRecord,
    Picture,
    Side,
    extra_records,
    field_caption,
    history_key,
    other_sections,
    plain_values,
    title_values,
    unreadable_date,
    xml_sections,
)
from .sync_review import Comparison, Difference, merged_items, merged_views, new_events
from .xml_text import read_fragment, write_fragment

_LARGEST = 2**31 - 1
_TITLES = ("title", "original_title", "translated_title")


@dataclass(frozen=True)
class Problem:
    """A choice that cannot be written, with the row that it belongs to."""

    key: str
    text: ImportNote

    def __str__(self) -> str:
        return str(self.text)


@dataclass(frozen=True)
class PictureFile:
    source: Path
    target: Path


class Target:
    """The next contents of one catalog."""

    def __init__(self, side: Side) -> None:
        self.side = side
        self.metadata: dict[str, Any] = json.loads(json.dumps(side.metadata))
        self.movies = {movie.number: movie for movie in side.catalog}
        self.drafts: dict[int, dict[str, Any]] = {}
        self.custom: dict[int, dict[str, str]] = {}
        self.fields = {tag: item.tag for tag, item in side.fields.items()}
        self.origins: dict[tuple[int, str], str] = {}
        self.plain_titles: set[int] = set()
        # The IDs here of movies that were paired by hand, by the ID in the other copy.
        self.partners: dict[str, str] = {}
        self.problems: list[Problem] = []
        # What the summary tells: numbers of new movies, removed movies and so on.
        self.changed: set[tuple[int, str]] = set()
        self.settings: list[str] = []
        self.added: list[tuple[str, int, int]] = []
        self.removed: list[tuple[str, int, str]] = []
        self.new_fields: list[str] = []
        self.left_out: list[ImportNote] = []
        self.files: list[PictureFile] = []
        self.missing_files: set[str] = set()
        self.outside_files: set[str] = set()
        # The common copy only remembers the links. It has no pictures of its own.
        self.keeps_links = False
        self._names = FolderNames()
        self.dirty = False
        self.catalog = side.catalog

    @property
    def ids(self) -> dict[str, str]:
        return identity_maps(self.metadata)[0]

    @property
    def aliases(self) -> dict[str, str]:
        return identity_maps(self.metadata)[1]

    def activity(self, movie_id: str) -> dict[str, Any]:
        return self.metadata[KEY].setdefault("activity", {}).setdefault(movie_id, {})

    # Custom field settings come first, because they can change every movie.

    def use_fields(self, tags: Iterable[str], source: Side, key: str = "", *, lists=None) -> None:
        """Add custom fields, or give the ones with the same tag these settings."""
        by_space: dict[str, list[dict]] = {}
        defaults: dict[str, dict[str, str]] = {}
        for tag in tags:
            item = source.definitions[tag]
            section = source.metadata[item.namespace]
            assert isinstance(section, dict)
            entry = deepcopy(section["custom_fields"][item.index])
            if lists and tag in lists:
                entry["list_values"] = list(lists[tag])
            by_space.setdefault(item.namespace, []).append(entry)
            defaults.setdefault(item.namespace, {})[item.tag] = current_default(
                source.metadata, item
            )
        for space, entries in by_space.items():
            incoming = Catalog(
                metadata={
                    space: {"custom_fields": entries},
                    DEFAULTS: {space: defaults[space]},
                }
            )
            try:
                plan = plan_definitions(self._current(), incoming, self.side.path)
            except ValueError as error:
                self.problems.append(Problem(key, _reason(self.side, str(error))))
                continue
            for change in plan.changes:
                if change.action == "Add":
                    self.new_fields.append(change.label)
                if change.lost:
                    self.left_out.append(
                        note(
                            "{count} value(s) of the custom field {name} do not fit its new type. "
                            "They are deleted in {file}, such as: {example}",
                            count=change.lost,
                            name=change.label,
                            file=self.side.name(),
                            example="; ".join(change.examples),
                        )
                    )
            self._adopt(plan.catalog)
            for entry in entries:
                if entry.get("field_type", entry.get("type")) != "ftVirtual":
                    self.fields[entry["tag"].casefold()] = self._tag(entry["tag"])
                texts = [text for text in entry.values() if isinstance(text, str)]
                if self.side.native and not all(
                    map(_fits, [*texts, *entry.get("list_values", [])])
                ):
                    self.problems.append(Problem(key, _letters(self.side, entry["tag"])))

    def _tag(self, tag: str) -> str:
        sections = (self.metadata.get(name) for name in ("native", "amc_xml"))
        for section in sections:
            for entry in (section or {}).get("custom_fields") or []:
                if str(entry.get("tag", "")).casefold() == tag.casefold():
                    return entry["tag"]
        return ""

    def drop_field(self, tag: str, key: str) -> None:
        item = self.side.definitions[tag]
        catalog = self._current()
        found = next(
            (
                f
                for f in custom_field_definitions(catalog.metadata)
                if (f.namespace, f.tag) == (item.namespace, item.tag)
            ),
            item,
        )
        try:
            plan = plan_field_change(
                catalog, found, tag=found.tag, kind=found.kind, position=1, remove=True
            )
        except ValueError as error:
            self.problems.append(Problem(key, _reason(self.side, str(error))))
            return
        self._adopt(plan.catalog)
        self.fields.pop(tag, None)
        self.settings.append(key)

    def _current(self) -> Catalog:
        return Catalog(self.movies.values(), metadata=self.metadata)

    def _adopt(self, catalog: Catalog) -> None:
        self.metadata = catalog.metadata
        self.movies = {movie.number: movie for movie in catalog}
        self.dirty = True

    # Movies

    def _draft(self, number: int) -> dict[str, Any]:
        if number not in self.drafts:
            self.drafts[number] = self.movies[number].to_dict()
        return self.drafts[number]

    def put(
        self, number: int, field: str, value: Any, source: Side, movie: Movie | None, key: str
    ) -> None:
        """Give one value of a movie. *movie* is the record that the value comes from."""
        kind, _, name = field.partition(":")
        movie_id = self.ids[str(number)]
        self.origins[number, field] = key
        self.changed.add((number, field))
        self.dirty = True
        if kind == "custom":
            self.custom.setdefault(number, {})[self.fields[name]] = value or ""
        elif kind == "details":
            profile = self.activity(movie_id).setdefault("profile", {})
            for item in DETAIL_GROUPS.get(name, (name,)):
                profile.pop(item, None)
            profile.update(value or ())
        elif kind in {"activity", *FLAGS, "views"}:
            activity = self.activity(movie_id)
            name = name or kind
            if value is None:
                activity.pop(name, None)
            else:
                activity[name] = list(value) if kind == "views" else deepcopy(value)
        elif field == "borrower":
            borrower, due = value or ("", "")
            self._draft(number)["borrower"] = borrower
            activity = self.activity(movie_id)
            activity.pop("due", None)
            if due:
                activity["due"] = due
        elif field == "extras":
            self._put_extras(self._draft(number), value or (), source)
        elif field == "picture":
            self._put_picture(self._draft(number), value, source)
            self._script_source(movie_id, field, source, movie)
        elif kind == "extra":
            self._put_loose(self._draft(number), name, value)
        else:
            self._put_plain(number, field, value, movie)
            self._script_source(movie_id, field, source, movie)

    def _script_source(self, movie_id: str, field: str, source: Side, movie: Movie | None) -> None:
        """Tell which script filled the field, as the other copy does."""
        origin = source.activity.get(source.ids[str(movie.number)], {}) if movie else {}
        stored = origin.get("script_sources", {}).get(field)
        entry = self.metadata[KEY].get("activity", {}).get(movie_id, {})
        if stored:
            self.activity(movie_id).setdefault("script_sources", {})[field] = dict(stored)
        elif field in entry.get("script_sources", {}):
            del entry["script_sources"][field]

    def _put_plain(self, number: int, field: str, value: Any, movie: Movie | None) -> None:
        draft = self._draft(number)
        if field in _TITLES and self.side.mixed and number not in self.plain_titles:
            before = Movie.from_dict(draft)
            draft.update(title_values(before))
            if before.title and not draft["title"]:
                self.plain_titles.add(number)
        if field in COMPANIONS:
            _set_companion(draft, field, value, movie)
            return
        if value is None:
            value = False if field == "checked" else "" if field in _STRING_FIELDS else None
        draft[field] = value

    def _put_picture(self, draft: dict[str, Any], value: Picture | None, source: Side) -> None:
        extras = draft["extras"]
        extras.pop("native_picture_base64", None)
        draft["picture"] = ""
        if value is not None:
            draft["picture"] = value.link if value.data else self.link(value.link, source)
            if value.data:
                extras["native_picture_base64"] = value.data

    def _put_extras(
        self, draft: dict[str, Any], records: tuple[ExtraRecord, ...], source: Side
    ) -> None:
        extras = draft["extras"]
        extras.pop("native_supplementary_records", None)
        sections = [
            text for text in extras.get("xml_movie_sections", []) if not _holds_extras(text)
        ]
        if "xml_movie_sections" in extras:
            extras["xml_movie_sections"] = sections
            if not sections:
                del extras["xml_movie_sections"]
        stored = []
        for record in records:
            entry = record.stored()
            if record.picture and not record.picture.data:
                entry["picture_path"] = self.link(record.picture.link, source)
            stored.append(entry)
        if stored:
            extras["native_supplementary_records"] = stored

    def _put_loose(self, draft: dict[str, Any], name: str, value: Any) -> None:
        extras = draft["extras"]
        if name == "xml_movie_sections":
            movie = Movie.from_dict(draft)
            own = [
                text
                for text in extras.get("xml_movie_sections", [])
                if text not in other_sections(movie)
            ]
            if merged := [*own, *(value or ())]:
                extras["xml_movie_sections"] = merged
            else:
                extras.pop("xml_movie_sections", None)
            return
        extras.pop(name, None)
        if "xml_movie_sections" in extras:
            texts = []
            for text in extras["xml_movie_sections"]:
                section = read_fragment(text)
                if section.tag == "CustomFields" and name in section.attrib:
                    del section.attrib[name]
                    text = write_fragment(section)
                texts.append(text)
            extras["xml_movie_sections"] = texts
        if value is not None:
            extras[name] = deepcopy(value)

    def remove(self, number: int, key: str, merged_into: str = "") -> None:
        movie = self.movies.pop(number)
        self.removed.append((movie.display_title(), number, movie.borrower))
        movie_id = self.ids[str(number)]
        old = [alias for alias, target in self.aliases.items() if target == movie_id]
        forget(self.metadata, number)
        self.dirty = True
        if merged_into and merged_into in self.ids.values():
            self.aliases.update(dict.fromkeys([movie_id, *old], merged_into))

    def add_all(self, items: list[tuple[str, Side, Movie, str]]) -> None:
        """Add movies of the other copy with their IDs. A used number is never replaced."""
        used = set(self.movies)
        wanted = {}
        for movie_id, _, movie, _ in items:
            if movie.number not in used:
                used.add(movie.number)
                wanted[movie_id] = movie.number
        highest = max((*used, *(movie.number for _, _, movie, _ in items)), default=0)
        for movie_id, source, movie, key in items:
            number = wanted.get(movie_id)
            if number is None:
                highest += 1
                number = highest
            self._add(movie_id, source, movie, number, key)

    def _add(self, movie_id: str, source: Side, movie: Movie, number: int, key: str) -> None:
        draft = movie.to_dict()
        draft["number"] = number
        extras = draft["extras"]
        values = {
            name.removeprefix("custom:"): value
            for name, value in source.record(movie, movie_id).items()
            if name.startswith("custom:")
        }
        records, others = extra_records(movie), other_sections(movie)
        loose = {
            name: value
            for section in xml_sections(movie, "CustomFields")
            for name, value in section.attrib.items()
            if value and name.casefold() not in source.fields
        }
        for name in ("native_custom_values", "native_supplementary_records", "xml_movie_sections"):
            extras.pop(name, None)
        for item in source.fields.values():
            extras.pop(item.tag, None)
        extras.update(loose)
        if others:
            extras["xml_movie_sections"] = list(others)
        picture = Picture(movie.picture, extras.get("native_picture_base64", ""))
        self._put_picture(draft, picture if picture.link or picture.data else None, source)
        self._put_extras(draft, records, source)
        self.movies[number] = movie
        self.ids[str(number)] = movie_id
        self.drafts[number] = draft
        self.custom[number] = {self.fields[tag]: value for tag, value in values.items()}
        self.origins[number, ""] = key
        self.added.append((movie.display_title(), movie.number, number))
        self.aliases.pop(movie_id, None)
        for alias, target in source.aliases.items():
            if target == movie_id and alias not in self.ids.values():
                self.aliases[alias] = movie_id
        if stored := source.activity.get(movie_id):
            self.metadata[KEY].setdefault("activity", {})[movie_id] = deepcopy(stored)
        self.dirty = True

    def adopt_id(self, number: int, movie_id: str, other_id: str) -> None:
        """Use the shared ID of a pair, and remember the former IDs of both records."""
        ids, aliases = self.ids, self.aliases
        old = ids[str(number)]
        for alias in [alias for alias, target in aliases.items() if target == old]:
            aliases[alias] = movie_id
        ids[str(number)] = movie_id
        records = self.metadata[KEY].get("activity", {})
        if old in records and old != movie_id:
            records[movie_id] = records.pop(old)
        for former in (old, other_id):
            if former not in ids.values():
                aliases[former] = movie_id
        aliases.pop(movie_id, None)
        self.dirty = True

    # Values of the catalog

    def put_setting(self, field: str, value: Any, key: str) -> None:
        kind, _, name = field.partition(":")
        self.settings.append(field)
        self.dirty = True
        if kind == "catalog":
            catalog = Catalog(metadata={k: v for k, v in self.metadata.items() if k != KEY})
            catalog.set_properties(replace(catalog.properties, **{name: value or ""}))
            self.metadata = {**catalog.metadata, KEY: self.metadata[KEY]}
            if self.side.native and not _fits(value or ""):
                self.problems.append(Problem(key, _letters(self.side, name)))
        elif kind == "new":
            stored = self.metadata.setdefault(NEW_RECORDS, {})
            stored.pop(name, None)
            if value is not None:
                stored[name] = value
            if not stored:
                del self.metadata[NEW_RECORDS]
        elif value is None:
            self.metadata.pop(SET_SETTINGS.get(field, name), None)
        elif field in SET_SETTINGS:
            self.metadata[SET_SETTINGS[field]] = list(value)
        else:
            self.metadata[name] = deepcopy(value)

    def add_events(self, source: Side, number: int | None = None) -> None:
        """Take over loan events, and give them the numbers that the movies have here."""
        try:
            events = [event.to_dict() for event in history(source.catalog)]
            own = [event.to_dict() for event in history(self.side.catalog)]
        except (TypeError, ValueError):
            return  # The review says that it does not compare such a history.
        own = self.metadata.get(METADATA_KEY, own)
        here = {
            movie_id: int(text)
            for text, movie_id in (*self.side.ids.items(), *self.ids.items())
            if int(text) in self.movies
        }
        if number is not None:
            events = [event for event in events if event["movie_number"] == number]
            movie_id = source.ids.get(str(number), "")
            current = here.get(self.partners.get(movie_id, movie_id))
            known = {history_key(event) for event in events}
            for event in own:
                # A movie that comes back can have another number than before.
                if current and event["movie_number"] != current and history_key(event) in known:
                    event["movie_number"] = current
                    self.dirty = True
        if not (new := new_events(events, own)):
            return
        for event in new:
            movie_id = source.ids.get(str(event["movie_number"]), "")
            movie_id = self.partners.get(movie_id, movie_id)
            own.append({**event, "movie_number": here.get(movie_id, event["movie_number"])})
        own.sort(key=lambda event: datetime.fromisoformat(event["timestamp"]))
        self.metadata[METADATA_KEY] = own
        self.dirty = True

    def add_archive(self, source: Side) -> None:
        own = self.metadata.setdefault(ARCHIVE, [])
        stored = source.metadata.get(ARCHIVE)
        assert isinstance(stored, list)
        own += [deepcopy(item) for item in stored if item not in own]
        self.dirty = True

    def add_aliases(self, aliases: Mapping[str, str]) -> None:
        current = set(self.ids.values())
        for old, new in aliases.items():
            if new in current and old not in current:
                self.aliases.setdefault(old, new)
        self.dirty = True

    # Pictures

    def link(self, link: str, source: Side) -> str:
        """Return a link that finds the same picture file from this catalog.

        A file inside the folder of the other catalog is copied to the same place here.
        Existing files are never replaced.
        """
        if self.keeps_links:
            return link
        path = linked_picture_path(link, source.path, self._names)
        if path is None:
            self.missing_files.add(link)
            return link
        path = path.resolve()
        root, here = source.path.resolve().parent, self.side.path.resolve().parent
        if not path.is_relative_to(root):
            self.outside_files.add(link)
            try:
                return link if Path(link).is_absolute() else relative_link(path, self.side.path)
            except ValueError:
                return str(path)
        if root == here:
            return link
        place = path.relative_to(root)
        target, count = here / place, 2
        planned = {item.target: item.source for item in self.files}
        while not _same_picture(path, target, planned):
            target = here / place.with_name(f"{place.stem}_{count}{place.suffix}")
            count += 1
        if not target.exists() and target not in planned:
            self.files.append(PictureFile(path, target))
        new = target.relative_to(here).as_posix()
        if new.casefold() == link.replace("\\", "/").removeprefix("./").casefold():
            return link
        return new.replace("/", "\\") if self.side.native else new

    # The result

    def finish(self) -> None:
        """Make the catalog, and collect what its file cannot hold."""
        if not self.dirty:
            return
        for number in {*self.drafts, *self.custom}:
            draft = self._draft(number)
            if number in self.plain_titles:
                shown = draft["translated_title"] or draft["original_title"]
                if not draft["title"]:
                    draft["title"] = shown
                    before = self.side.catalog.get(number)
                    if not before.original_title and not draft["translated_title"]:
                        draft["original_title"] = ""
            if self.side.native:
                self._fit(number, draft)
            movie = with_custom_values(
                Movie.from_dict(draft), self.metadata, self.custom.get(number, {})
            )
            self.movies[number] = movie
            if self.side.native:
                self._check(number, movie)
        self.catalog = self._current()

    def _fit(self, number: int, draft: dict[str, Any]) -> None:
        """Store the values as an AMC file does. Say which ones have no place there."""
        movie = Movie.from_dict(draft)
        values = plain_values(movie, canonical=True)
        for field in COMPANIONS:
            _set_companion(draft, field, values.get(field), movie)
        titles = title_values(movie)
        lost = [titles["title"]] if titles["title"] else []
        draft.update(titles, title="", color_tag=draft["color_tag"] or 0)
        extras = draft["extras"]
        extras["native_movie_number"] = number
        for name in [name for name in extras if name not in _NATIVE_EXTRAS]:
            if name not in self.fields.values():
                value = extras.pop(name)
                if value not in (None, "", []):
                    lost.append(name)
        for record in extras.get("native_supplementary_records", []):
            for name in record.keys() - _NATIVE_RECORD:
                del record[name]
                lost.append(name)
        if lost and (number, "") in self.origins:
            self.left_out.append(
                note(
                    "{file} has no place for some values of “{title}”: {names}. "
                    "They stay in the other catalog.",
                    file=self.side.name(),
                    title=short(movie.display_title()),
                    names=", ".join(map(short, lost)),
                )
            )

    def _check(self, number: int, movie: Movie) -> None:
        for field, text in _misfits(movie):
            key = self.origins.get((number, field)) or self.origins.get((number, ""))
            if key is None:
                key = next((k for (n, _), k in self.origins.items() if n == number), "")
            self.problems.append(
                Problem(
                    key,
                    note(
                        text,
                        title=short(movie.display_title()),
                        field=field_caption(field, (self.side,)),
                        file=self.side.name(),
                    ),
                )
            )


_NATIVE_EXTRAS = {
    "native_movie_number",
    "native_custom_values",
    "native_picture_base64",
    "native_supplementary_records",
    "native_framerate_text",
    "native_file_size_text",
    "native_date",
    "native_date_watched",
}
_NATIVE_RECORD = {
    *("checked", "tag", "title", "category", "url", "description", "comments", "created_by"),
    *("picture_path", "picture_base64"),
}


def _holds_extras(text: object) -> bool:
    try:
        return read_fragment(text).tag == "Extras"  # type: ignore[arg-type]
    except Exception:
        return False


def _set_companion(draft: dict[str, Any], field: str, value: Any, movie: Movie | None) -> None:
    """Set a field together with the text or number that AMC keeps for an unusual value."""
    extras = draft["extras"]
    for name in COMPANIONS[field]:
        extras.pop(name, None)
    blank = "" if field in _STRING_FIELDS else None
    if field in {"framerate", "file_size"}:
        draft[field] = value if not isinstance(value, str) else None
        text = value if isinstance(value, str) else None
        if movie is not None and text is None:
            text = next(
                (movie.extras[name] for name in COMPANIONS[field] if movie.extras.get(name)), None
            )
        if text:
            extras[COMPANIONS[field][0]] = text
        return
    if field in {"date", "date_watched"} and movie is not None and not getattr(movie, field):
        days = unreadable_date(movie, field)
        if days and str(days) == value:
            draft[field] = blank
            extras[COMPANIONS[field][0]] = days
            return
    draft[field] = blank if value is None else value


def _same_picture(source: Path, target: Path, planned: Mapping[Path, Path]) -> bool:
    """Tell whether the place is free, or already has the same file."""
    other = planned.get(target, target)
    if other == source or not other.exists():
        return not target.is_symlink() or other == source
    try:
        return filecmp.cmp(source, other, shallow=False)
    except OSError:
        return False


def _fits(text: str) -> bool:
    try:
        _encode_native_string(text, "cp1252")
    except UnicodeEncodeError:
        return False
    return True


def _letters(side: Side, name: str) -> ImportNote:
    return note(
        "{name}: {file} is an AMC file and cannot hold these letters. Save it as JSON first.",
        name=name,
        file=side.name(),
    )


def _reason(side: Side, text: str) -> ImportNote:
    return note("{file}: {reason}", file=side.name(), reason=text)


_RATINGS = "“{title}” · {field}: {file} is an AMC file and holds ratings with one decimal only."
_DATES = "“{title}” · {field}: {file} is an AMC file and holds dates such as 2024-12-31 only."


def _misfits(movie: Movie) -> list[tuple[str, str]]:
    """Find the values that an AMC file would change or refuse."""
    letters = (
        "“{title}” · {field}: {file} is an AMC file and holds Western European letters only. "
        "Save it as JSON first."
    )
    size = "“{title}” · {field}: {file} is an AMC file and cannot hold this number."
    found: list[tuple[str, str]] = []
    for field in _STRING_FIELDS:
        value = getattr(movie, field)
        if value.isascii():
            continue
        if not _fits(value):
            found.append((field, letters))
    for field in _OPTIONAL_INTEGER_FIELDS - {"file_size"}:
        value = getattr(movie, field)
        if value is not None and not 0 <= value <= _LARGEST:
            found.append((field, size))
    if movie.number > _LARGEST:
        found.append(("number", size))
    for field in ("rating", "user_rating"):
        value = getattr(movie, field)
        if value is not None and round(value * 10) / 10 != value:
            found.append((field, _RATINGS))
    for field in ("date", "date_watched"):
        value = getattr(movie, field)
        try:
            wrong = value and (
                date.fromisoformat(value).isoformat() != value or value == "1899-12-30"
            )
        except ValueError:
            wrong = True
        if wrong:
            found.append((field, _DATES))
    for record in movie.extras.get("native_supplementary_records", []):
        if not all(_fits(value) for value in record.values() if isinstance(value, str)):
            found.append(("extras", letters))
            break
    for item in movie.extras.get("native_custom_values", []):
        if not _fits(str(item.get("value", ""))):
            found.append((f"custom:{str(item.get('tag', '')).casefold()}", letters))
    return found


class Outcome:
    """Both catalogs as the choices would leave them."""

    def __init__(self, review: Comparison, choices: Mapping[str, str]) -> None:
        self.review = review
        self.targets = tuple(Target(side) for side in review.sides[:2])
        for target in self.targets:
            target.keeps_links = review.keep_links
        for pair in review.id_pairs:
            self.targets[0].partners[pair.right] = pair.left
            self.targets[1].partners[pair.left] = pair.right
        rows = [(review.row(key), choice) for key, choice in choices.items()]
        for row, choice in rows:
            _check_choice(row, choice)
        self._fields(rows)
        self._movies(rows)
        self._settings(rows)
        for target in self.targets:
            target.finish()

    @property
    def problems(self) -> list[Problem]:
        found = dict.fromkeys(problem for target in self.targets for problem in target.problems)
        return list(found)

    def _fields(self, rows: list[tuple[Difference, str]]) -> None:
        """Bring the custom fields in line, including those that chosen movies need."""
        left, right, base = self.review.sides
        for row, choice in rows:
            if not row.field.startswith("field:"):
                continue
            tag = row.field.removeprefix("field:")
            if choice == "Both":
                assert row.base and row.current and row.incoming
                merged = merged_items(row.base.choices, row.current.choices, row.incoming.choices)
                for target in self.targets:
                    target.use_fields([tag], target.side, row.key, lists={tag: merged})
                    target.settings.append(row.field)
                continue
            source, target = self._direction(choice)
            if tag not in source.definitions:
                target.drop_field(tag, row.key)
                continue
            target.use_fields([tag], source, row.key)
            target.settings.append(row.field)
            if tag in target.side.definitions:
                continue
            ours, theirs = self._matched(source, target.side)
            for number, movie_id, movie in zip(theirs, ours, ours.values()):
                value = source.record(movie, movie_id).get(f"custom:{tag}")
                if value:
                    target.put(number, f"custom:{tag}", value, source, movie, row.key)
        for index, target in enumerate(self.targets):
            source = self.review.sides[1 - index]
            needed: dict[str, str] = {}
            for row, choice in rows:
                adds = (row.left, row.right)[index] is None and choice in {"Keep", "Copy"}
                if row.field == "Movie" and adds:
                    holder = row.right if index == 0 else row.left
                    assert holder is not None
                    movie = source.catalog.get(holder)
                    record = source.record(movie, source.ids[str(holder)])
                    for name in record:
                        tag = name.removeprefix("custom:")
                        if tag != name and tag not in target.fields:
                            needed.setdefault(tag, row.key)
            for tag, key in needed.items():
                target.use_fields([tag], source, key)

    def _direction(self, choice: str) -> tuple[Side, Target]:
        left, right, _ = self.review.sides
        return (left, self.targets[1]) if choice == "Local" else (right, self.targets[0])

    def _matched(self, source: Side, target: Side) -> tuple[dict[str, Movie], list[int]]:
        """Return the movies that both copies have, with their numbers in *target*."""
        pairs = self.targets[self.review.sides.index(target)].partners
        movies = {
            movie_id: movie
            for movie_id, movie in source.movies.items()
            if pairs.get(movie_id, movie_id) in target.movies
        }
        return movies, [target.movies[pairs.get(key, key)].number for key in movies]

    def _movies(self, rows: list[tuple[Difference, str]]) -> None:
        left, right, base = self.review.sides
        new: tuple[list, list] = ([], [])
        for row, choice in rows:
            if row.field == "Movie":
                index = 0 if row.left is None else 1  # The copy without the movie.
                source, target = self.review.sides[1 - index], self.targets[index]
                holder = row.left if row.right is None else row.right
                assert holder is not None
                movie_id = source.ids[str(holder)]
                if choice in {"Keep", "Copy"}:
                    new[index].append((movie_id, source, source.catalog.get(holder), row.key))
                else:
                    merged = target.side.aliases.get(movie_id, "")
                    self.targets[1 - index].remove(holder, row.key, merged)
                continue
            if row.left is None or row.right is None:
                continue
            if row.field == "movie_id":
                shared = row.base or row.current
                self.targets[0].adopt_id(row.left, shared, row.incoming)
                self.targets[1].adopt_id(row.right, shared, row.current)
                continue
            movies = left.catalog.get(row.left), right.catalog.get(row.right)
            if choice == "Both":
                self._combine(row, movies)
                continue
            source, target = self._direction(choice)
            value = row.current if choice == "Local" else row.incoming
            first = choice == "Local"
            target.put(
                row.right if first else row.left,
                row.field,
                value,
                source,
                movies[0 if first else 1],
                row.key,
            )
            if row.field == "borrower":
                target.add_events(source, row.left if first else row.right)
        for index, target in enumerate(self.targets):
            target.add_all(new[index])
            for _, source, movie, _ in new[index]:
                target.add_events(source, movie.number)

    def _combine(self, row: Difference, movies: tuple[Movie, Movie]) -> None:
        assert row.left is not None and row.right is not None
        numbers = row.left, row.right
        if row.field == "views":
            days = merged_views(row.base or (), row.current or (), row.incoming or ())
            for target, number, movie in zip(self.targets, numbers, movies):
                target.put(number, row.field, tuple(days) or None, target.side, movie, row.key)
            return
        # Extras: the records of the other copy bring their pictures along.
        sides = self.review.sides
        old, ours, theirs = row.base or (), row.current or (), row.incoming or ()

        def known(record: ExtraRecord, here: Side, others: tuple, there: Side) -> bool:
            return any(self.review.same((record,), here, (item,), there) for item in others)

        kept = [
            r
            for r in ours
            if known(r, sides[0], theirs, sides[1]) or not known(r, sides[0], old, sides[2])
        ]
        added = [
            r
            for r in theirs
            if not known(r, sides[1], ours, sides[0]) and not known(r, sides[1], old, sides[2])
        ]
        for target, number, movie in zip(self.targets, numbers, movies):
            records = tuple(
                _relinked(record, target, side)
                for side, group in ((sides[0], kept), (sides[1], added))
                for record in group
            )
            target.put(number, row.field, records or None, target.side, movie, row.key)

    def _settings(self, rows: list[tuple[Difference, str]]) -> None:
        sides = self.review.sides
        for row, choice in rows:
            if row.left is not None or row.right is not None or row.field.startswith("field:"):
                continue
            wanted = [index for index in (0, 1) if choice in ("Both", ("Incoming", "Local")[index])]
            for index in wanted:
                target, source = self.targets[index], sides[1 - index]
                target_side = sides[index]
                if row.field == "loan_history":
                    target.add_events(source)
                    target.settings.append(row.field)
                elif row.field == "archive":
                    target.add_archive(source)
                    target.settings.append(row.field)
                elif row.field == "merged_ids":
                    target.add_aliases(self.review.new_aliases(source, target_side))
                    target.settings.append(row.field)
                elif choice == "Both":
                    merged = merged_items(row.base or (), row.current or (), row.incoming or ())
                    target.put_setting(row.field, tuple(merged) or None, row.key)
                else:
                    value = row.current if choice == "Local" else row.incoming
                    target.put_setting(row.field, value, row.key)

    def summary(self) -> list[ImportNote]:
        """Say what would change, for each file."""
        found = []
        for target in self.targets:
            file = target.side.name()
            if not target.dirty:
                found.append(note("{file} does not change.", file=str(target.side.path)))
                continue
            movies = len({number for number, _ in target.changed})
            found.append(
                note(
                    "{file}: {fields} changed value(s) in {movies} movie(s), {added} movie(s) "
                    "added, {removed} movie(s) deleted, {settings} catalog setting(s) changed.",
                    file=str(target.side.path),
                    fields=len(target.changed),
                    movies=movies,
                    added=len(target.added),
                    removed=len(target.removed),
                    settings=len(target.settings),
                )
            )
            for title, old, new in target.added:
                if old != new:
                    found.append(
                        note(
                            "“{title}” gets number {new} in {file}, because number {old} is used.",
                            title=short(title),
                            new=new,
                            old=old,
                            file=file,
                        )
                    )
            for title, number, borrower in target.removed:
                if borrower:
                    found.append(
                        note(
                            "Warning: “{title}” (#{number}) is lent to {borrower} and is deleted "
                            "in {file}.",
                            title=short(title),
                            number=number,
                            borrower=borrower,
                            file=file,
                        )
                    )
            if target.new_fields:
                found.append(
                    note(
                        "Custom fields added to {file}: {names}",
                        file=file,
                        names=", ".join(dict.fromkeys(target.new_fields)),
                    )
                )
            if target.files:
                found.append(
                    note(
                        "Picture files copied to the folder of {file}: {count}",
                        file=file,
                        count=len(target.files),
                    )
                )
            for text, links in (
                (
                    "Linked pictures that were not found: {count}, such as {name}. The links are "
                    "copied, the files are not.",
                    target.missing_files,
                ),
                (
                    "Pictures outside the catalog folder: {count}, such as {name}. The links are "
                    "copied, the files are not.",
                    target.outside_files,
                ),
            ):
                if links:
                    found.append(note(text, count=len(links), name=short(min(links))))
            found += target.left_out
        return found


def _relinked(record: ExtraRecord, target: Target, side: Side) -> ExtraRecord:
    if side is target.side or not record.picture or record.picture.data:
        return record
    return replace(record, picture=Picture(target.link(record.picture.link, side)))


def _check_choice(row: Difference, choice: str) -> None:
    if choice not in row.options:
        raise ValueError(
            "Select a changed side for each eligible field. "
            f"{row.title or field_caption(row.field)}: {choice!r} is not one of "
            f"{', '.join(row.options) or 'its choices'}."
        )


def settled_base(review: Comparison) -> Target:
    """Return the next common copy: what both copies agree on, and the old value for the rest."""
    left, right, base = review.sides
    target = Target(base)
    target.keeps_links = True
    tags = [
        row.field.removeprefix("field:")
        for row in review.rows
        if row.field.startswith("field:") and row.status == "Identical"
    ]
    target.use_fields([tag for tag in tags if tag in left.definitions], left)
    for tag in tags:
        if tag not in left.definitions and tag in base.definitions:
            target.drop_field(tag, "")
    paired = {pair.left: pair for pair in review.id_pairs}
    hidden = {pair.right for pair in review.id_pairs}
    apart = {
        key for key, rows in review._found.items() if any(row.status != "Identical" for row in rows)
    }
    for key, movie in list(base.movies.items()):
        used = any(pair.base == key for pair in review.id_pairs)
        if key not in left.movies and key not in right.movies and not used:
            target.remove(movie.number, "")
    new = []
    for key, movie in left.movies.items():
        pair = paired.get(key)
        if (key not in right.movies and pair is None) or key in hidden:
            continue
        if (pair.key if pair else key) in base.movies:
            continue
        if key not in apart and pair is None:
            new.append((key, left, movie, ""))
    needed = {
        name.removeprefix("custom:")
        for key, _, movie, _ in new
        for name in left.record(movie, key)
        if name.startswith("custom:")
    }
    target.use_fields(sorted(needed - target.fields.keys()), left)
    for row in review.rows:
        if row.status != "Identical" or row.field.startswith("field:"):
            continue
        if row.left is None:
            target.put_setting(row.field, row.current, "")
            continue
        old = base.movies[row.key.partition("/")[0]]
        if row.field.startswith("custom:") and row.field[7:] not in target.fields:
            continue
        source = left.catalog.get(row.left)
        target.put(old.number, row.field, row.current, left, source, "")
    target.add_all(new)
    if not new_history(left, right):
        target.add_events(left)
    if (left.metadata.get(ARCHIVE) or []) == (right.metadata.get(ARCHIVE) or []) != []:
        target.add_archive(left)
    target.add_aliases({k: v for k, v in left.aliases.items() if right.aliases.get(k) == v})
    target.finish()
    return target


def converted(source: Side, path: Path) -> Target:
    """Return a whole catalog as an AMC file at *path* holds it, with the same IDs."""
    blank = Catalog(metadata={KEY: {"version": 1, "ids": {}, "merged": {}}, "native": {}})
    side = Side(path, blank, native=True)
    side.mixed = source.mixed = True
    target = Target(side)
    target.keeps_links = True
    target.use_fields(source.definitions, source)
    target.add_all([(key, source, movie, key) for key, movie in source.movies.items()])
    for field, value in source.settings().items():
        if not field.startswith("field:"):
            target.put_setting(field, value, field)
    target.add_events(source)
    if source.metadata.get(ARCHIVE):
        target.add_archive(source)
    target.add_aliases(source.aliases)
    target.finish()
    return target


def new_history(left: Side, right: Side) -> bool:
    ours, theirs = (side.metadata.get(METADATA_KEY) or [] for side in (left, right))
    if not (isinstance(ours, list) and isinstance(theirs, list)):
        return True
    return bool(new_events(ours, theirs) or new_events(theirs, ours))
