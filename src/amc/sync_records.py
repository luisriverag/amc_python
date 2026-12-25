"""What a movie and a catalog hold, in one form for every file format.

An AMC file and a JSON file store the same movie in different ways. A comparison of two
copies uses these records, so that only real differences show.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from .custom_fields import CustomFieldReader, custom_field_definitions
from .field_options import FieldOptions, convert_value, field_kind, fitted_options
from .identity import KEY, identity_maps
from .import_fit import is_native
from .import_notes import ImportNote, note
from .loans import BORROWERS_KEY, METADATA_KEY
from .model import Movie
from .native import _native_date_text
from .new_records import KEY as NEW_RECORDS
from .schema_review import DEFAULTS, current_default
from .xml_text import read_fragment

if TYPE_CHECKING:
    from pathlib import Path

    from .catalog import Catalog
    from .custom_fields import CustomFieldDefinition

# Fields with a value of their own. Loans, pictures and Extras follow other rules.
PLAIN_FIELDS = tuple(
    name
    for name in Movie.__dataclass_fields__
    if name not in {"number", "extras", "borrower", "picture"}
)
_TITLES = ("title", "original_title", "translated_title")
# Extra values that belong to a movie field. AMC keeps text here that is not a number or a date.
COMPANIONS = {
    "framerate": ("native_framerate_text", "xml_framerate_text"),
    "file_size": ("native_file_size_text", "xml_file_size_text"),
    "date": ("native_date", "native_legacy_date"),
    "date_watched": ("native_date_watched",),
    "user_rating": ("native_user_rating",),
    "color_tag": ("native_color_tag",),
    "writer": ("native_writer",),
    "composer": ("native_composer",),
    "certification": ("native_certification",),
    "file_path": ("native_file_path",),
}
TEXT_COMPANIONS = ("framerate", "file_size", "writer", "composer", "certification", "file_path")
_KNOWN_EXTRAS = {
    *(name for names in COMPANIONS.values() for name in names),
    "native_custom_values",
    "native_movie_number",
    "native_picture_base64",
    "native_supplementary_records",
    "xml_movie_sections",
}
RECORD_KEYS = ("title", "description", "category", "url", "comments", "tag", "created_by")
_XML_KEYS = {
    **{key: f"E{key.title()}" for key in RECORD_KEYS},
    "url": "EURL",
    "created_by": "ECreatedBy",
}
FLAGS = ("favorite", "watchlist", "wishlist")
# Values that only make sense together, such as an amount and its currency.
DETAIL_GROUPS = {
    "Franchise": ("Franchise", "Installment"),
    "Price": ("Price", "Value", "Currency"),
}
_DETAIL_GROUP = {name: group for group, names in DETAIL_GROUPS.items() for name in names}
PROPERTIES = ("owner", "mail", "site", "description")
SET_SETTINGS = {"borrowers": BORROWERS_KEY, "script_locks": "script_field_locks"}
ARCHIVE = "amc_python_duplicate_archive"
DISMISSED = "amc_python_dismissed_duplicates"
_OWN_SETTINGS = {
    *("native", "amc_xml", KEY, DEFAULTS, NEW_RECORDS, METADATA_KEY, ARCHIVE, DISMISSED),
    *SET_SETTINGS.values(),
}


@dataclass(frozen=True)
class Picture:
    """A link to a file, or a picture inside the catalog. *link* is then only its type."""

    link: str
    data: str = ""

    @property
    def place(self) -> str:
        return self.link.replace("\\", "/")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Picture):
            return NotImplemented
        return self.place == other.place and self.data == other.data

    def __hash__(self) -> int:
        return hash((self.place, self.data))


@dataclass(frozen=True)
class ExtraRecord:
    title: str = ""
    description: str = ""
    category: str = ""
    url: str = ""
    comments: str = ""
    tag: str = ""
    created_by: str = ""
    checked: bool = False
    picture: Picture | None = None
    other: tuple[tuple[str, str], ...] = ()

    def stored(self) -> dict[str, object]:
        """Return the record as AMC files keep it."""
        picture = self.picture or Picture("")
        return {
            "checked": self.checked,
            **{key: getattr(self, key) for key in RECORD_KEYS},
            "picture_path": picture.link,
            "picture_base64": picture.data,
            **{key: json.loads(value) for key, value in self.other},
        }


@dataclass(frozen=True)
class Definition:
    """The settings of one custom field, without its place in the movie window."""

    label: str
    kind: str
    options: FieldOptions
    choices: tuple[str, ...] = ()


class Side:
    """One of the compared catalogs."""

    def __init__(self, path: Path, catalog: Catalog, *, native: bool | None = None) -> None:
        self.path = path
        # A longer name, for two copies whose files have the same name.
        self.label = ""
        self.catalog = catalog
        self.metadata = catalog.metadata
        self.native = is_native(path) if native is None else native
        # Set for a comparison of an AMC file with a JSON file.
        self.mixed = False
        self.ids, self.aliases = identity_maps(self.metadata)
        self.movies = {self.ids[str(movie.number)]: movie for movie in self.catalog}
        entry = self.metadata[KEY]
        assert isinstance(entry, dict)
        self.activity: dict[str, dict] = entry.get("activity", {})
        self.reader = CustomFieldReader(self.metadata)
        # A catalog can have the definitions of an AMC file and of an XML file.
        blanks = (Movie(extras={"native_movie_number": 0}), Movie())
        self.fields = {
            item.tag.casefold(): item
            for blank in blanks
            for item in self.reader.fields(blank)
            if item.kind != "ftVirtual"
        }
        self.unread = sorted(
            {
                item.label
                for item in custom_field_definitions(self.metadata)
                if item.kind != "ftVirtual" and item.tag.casefold() not in self.fields
            }
        )
        self.definitions: dict[str, CustomFieldDefinition] = {}
        for item in custom_field_definitions(self.metadata):
            self.definitions.setdefault(item.tag.casefold(), item)

    def holds(self, field: str) -> bool:
        """Tell whether the file can store this value at all."""
        return not (self.native and (field == "title" or field.startswith("extra:")))

    def record(self, movie: Movie, movie_id: str) -> dict[str, Any]:
        """Return every value of a movie that is not blank."""
        found = plain_values(movie, canonical=self.mixed)
        stored = movie.extras.get("native_picture_base64")
        if movie.picture or stored:
            found["picture"] = Picture(movie.picture, stored or "")
        if extras := extra_records(movie):
            if self.mixed:
                extras = tuple(replace(item, other=()) if item.other else item for item in extras)
            found["extras"] = extras
        activity = self.activity.get(movie_id, {})
        due = activity.get("due", "")
        if movie.borrower or due:
            found["borrower"] = (movie.borrower, due)
        tags = set()
        if self.fields:
            for item in self.reader.fields(movie):
                tags.add(item.tag)
                if item.value and item.kind != "ftVirtual":
                    found[f"custom:{item.tag.casefold()}"] = item.value
        for name, value in _loose_values(movie, tags).items():
            found[f"extra:{name}"] = value
        found.update(_activity_values(activity))
        return found

    def settings(self) -> dict[str, Any]:
        """Return the values that belong to the catalog and not to a movie."""
        found: dict[str, Any] = {}
        properties = self.catalog.properties
        for name in PROPERTIES:
            if value := getattr(properties, name):
                found[f"catalog:{name}"] = value
        for tag, item in self.definitions.items():
            found[f"field:{tag}"] = definition_value(self.metadata, item)
        stored = self.metadata.get(NEW_RECORDS)
        for name, value in (stored if isinstance(stored, dict) else {}).items():
            found[f"new:{name}"] = value
        for name, key in SET_SETTINGS.items():
            if items := self.metadata.get(key):
                found[name] = tuple(items) if isinstance(items, list) else items
        for key, value in self.metadata.items():
            if key not in _OWN_SETTINGS:
                found[f"setting:{key}"] = value
        return found

    def name(self) -> str:
        return self.label or self.path.name


def title_values(movie: Movie) -> dict[str, str]:
    """Return the titles as an AMC file stores them, which has no field for the shown title."""
    original = movie.original_title or ("" if movie.translated_title else movie.title)
    title = "" if movie.title == (movie.translated_title or original) else movie.title
    return {
        "title": title,
        "original_title": original,
        "translated_title": movie.translated_title,
    }


def plain_values(movie: Movie, *, canonical: bool) -> dict[str, Any]:
    found = {name: getattr(movie, name) for name in PLAIN_FIELDS}
    if canonical:
        found.update(title_values(movie))
    extras = movie.extras
    for name in TEXT_COMPANIONS:
        if found[name] in (None, ""):
            found[name] = next((extras[key] for key in COMPANIONS[name] if extras.get(key)), None)
    for name in ("date", "date_watched"):
        if not found[name] and (days := unreadable_date(movie, name)):
            found[name] = str(days)
    if found["user_rating"] is None:
        rating = extras.get("native_user_rating")
        if isinstance(rating, (int, float)) and rating >= 0:
            found["user_rating"] = rating
    if found["color_tag"] is None:
        found["color_tag"] = extras.get("native_color_tag")
    for name in ("checked", "color_tag"):
        found[name] = found[name] or None
    return {name: value for name, value in found.items() if value not in (None, "")}


def unreadable_date(movie: Movie, name: str) -> int:
    """Return the number that AMC keeps for a date outside the calendar."""
    days = movie.extras.get(COMPANIONS[name][0])
    return days if isinstance(days, int) and days and not _native_date_text(days) else 0


def extra_records(movie: Movie) -> tuple[ExtraRecord, ...]:
    found = []
    records = movie.extras.get("native_supplementary_records", [])
    known = {*RECORD_KEYS, "checked", "picture_path", "picture_base64"}
    for record in records if isinstance(records, list) else ():
        if not isinstance(record, dict):
            continue
        link, data = (str(record.get(key) or "") for key in ("picture_path", "picture_base64"))
        other = tuple(
            (key, json.dumps(record[key], sort_keys=True)) for key in sorted(record.keys() - known)
        )
        found.append(
            ExtraRecord(
                **{key: str(record.get(key) or "") for key in RECORD_KEYS},
                checked=bool(record.get("checked")),
                picture=Picture(link, data) if link or data else None,
                other=other,
            )
        )
    named = {*_XML_KEYS.values(), "EChecked", "EPicture", "ENumber"}
    for section in xml_sections(movie, "Extras"):
        for node in section.findall("Extra"):
            link = node.get("EPicture", "")
            found.append(
                ExtraRecord(
                    **{key: node.get(name, "") for key, name in _XML_KEYS.items()},
                    checked=node.get("EChecked", "").casefold() in {"true", "yes", "1"},
                    picture=Picture(link) if link else None,
                    other=tuple(
                        (key, json.dumps(value))
                        for key, value in sorted(node.attrib.items())
                        if key not in named
                    ),
                )
            )
    return tuple(found)


def xml_sections(movie: Movie, tag: str) -> list[ET.Element]:
    fragments = movie.extras.get("xml_movie_sections", [])
    found = []
    for text in fragments if isinstance(fragments, list) else ():
        try:
            section = read_fragment(text)
        except (ET.ParseError, TypeError):
            continue
        if section.tag == tag:
            found.append(section)
    return found


def other_sections(movie: Movie) -> tuple[str, ...]:
    """Return the retained XML that is neither custom fields nor Extras."""
    fragments = movie.extras.get("xml_movie_sections", [])
    found = []
    for text in fragments if isinstance(fragments, list) else ():
        try:
            if read_fragment(text).tag in {"CustomFields", "Extras"}:
                continue
        except (ET.ParseError, TypeError):
            pass
        found.append(text)
    return tuple(found)


def _loose_values(movie: Movie, tags: set[str]) -> dict[str, Any]:
    """Return the extra values, which no field of the program shows."""
    found = {
        name: value
        for name, value in movie.extras.items()
        if name not in _KNOWN_EXTRAS and name not in tags and value not in (None, "")
    }
    if "xml_movie_sections" in movie.extras:
        for section in xml_sections(movie, "CustomFields"):
            for name, value in section.attrib.items():
                if name not in tags and value:
                    found.setdefault(name, value)
        if sections := other_sections(movie):
            found["xml_movie_sections"] = sections
    return found


def _activity_values(activity: dict) -> dict[str, Any]:
    found: dict[str, Any] = {name: True for name in FLAGS if activity.get(name)}
    if views := activity.get("views"):
        found["views"] = tuple(sorted(views))
    profile = activity.get("profile") or {}
    for name in profile:
        group = _DETAIL_GROUP.get(name, name)
        names = DETAIL_GROUPS.get(group, (group,))
        found[f"details:{group}"] = tuple((key, profile[key]) for key in names if profile.get(key))
    known = {*FLAGS, "views", "profile", "due", "script_sources"}
    for name, value in activity.items():
        if name not in known and value not in (None, "", False):
            found[f"activity:{name}"] = value
    return found


def definition_value(metadata: dict[str, object], item: CustomFieldDefinition) -> Definition:
    kind = field_kind({"field_type": item.kind or "ftString"})
    default = current_default(metadata, item)
    if kind != "ftVirtual" and default.casefold() != "today":
        default = convert_value(default, kind) or default
    options = fitted_options(replace(item.options, default_value=default), kind)
    return Definition(item.label, kind, options, item.choices or () if kind == "ftList" else ())


def history_key(event: dict) -> tuple:
    """Name a loan event without its movie number, which can differ in each copy."""
    return tuple(event.get(key) for key in ("timestamp", "action", "borrower", "title"))


def field_caption(field: str, sides: tuple[Side, ...] = ()) -> ImportNote:
    """Name a field for people. The text can be translated, and names of the user cannot."""
    kind, separator, name = field.partition(":")
    if not separator:
        special = {
            "Movie": "Movie",
            "movie_id": "Same movie",
            "borrower": "Loan",
            "views": "Viewings",
            "loan_history": "Loan history",
            "borrowers": "Borrower names",
            "script_locks": "Fields locked for scripts",
            "archive": "Archive of merged movies",
            "merged_ids": "Earlier IDs of merged movies",
        }
        return note(special.get(field) or field.replace("_", " ").capitalize())
    if kind in {"custom", "field"}:
        for side in sides:
            if name in side.definitions:
                name = side.definitions[name].label
                break
        return note(
            "Custom field {name}" if kind == "custom" else "Settings of custom field {name}",
            name=name,
        )
    if kind == "catalog":
        return note({"mail": "Catalog e-mail address"}.get(name) or f"Catalog {name}")
    texts = {
        "extra": "Extra value {name}",
        "details": "Collection details: {name}",
        "activity": "Other data: {name}",
        "new": "Default for new movies: {name}",
        "setting": "Other data: {name}",
    }
    if kind == "new":
        name = name.replace("_", " ")
    return note(texts[kind], name=name)


def describe(value: Any, say: Callable[[str], str] = str) -> str:
    """Show a value on one line, or as text with lines when it has them."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return say("Yes") if value else say("No")
    if isinstance(value, Picture):
        if not value.data:
            return value.link
        size = max(1, len(value.data) * 3 // 4 // 1024)
        return say("Stored picture, {size} KB").format(size=f"{size:,}")
    if isinstance(value, ExtraRecord):
        parts = [value.title or value.description or value.url or say("(untitled)")]
        parts += [getattr(value, key) for key in RECORD_KEYS[1:] if getattr(value, key)]
        if value.picture:
            parts.append(describe(value.picture, say))
        if value.checked:
            parts.append(say("Checked"))
        return " · ".join(dict.fromkeys(parts))
    if isinstance(value, Definition):
        from .field_definitions import KIND_LABELS

        parts = [value.label, say(KIND_LABELS.get(value.kind, value.kind))]
        parts += [
            f"{name.replace('_', ' ')}: {describe(getattr(value.options, name), say)}"
            for name in FieldOptions.__dataclass_fields__
            if getattr(value.options, name) != getattr(FieldOptions(), name)
        ]
        if value.choices:
            parts.append(", ".join(value.choices))
        return " · ".join(parts)
    if isinstance(value, tuple) and value and isinstance(value[0], ExtraRecord):
        return "\n".join(describe(item, say) for item in value)
    if isinstance(value, tuple) and value and all(isinstance(item, tuple) for item in value):
        return ", ".join(f"{key}: {text}" for key, text in value)
    if isinstance(value, tuple):
        return ", ".join(str(item) for item in value if item)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)
