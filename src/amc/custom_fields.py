"""Editable views of custom values retained from AMC native and XML."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from .catalog import Catalog
from .field_options import (
    NUMBER_KINDS,
    FieldOptions,
    checked_options,
    convert_value,
    field_kind,
    read_options,
    split_parts,
    write_options,
)
from .model import Movie
from .storage import _XML_FIELDS
from .text_order import TextKey, text_key
from .xml_text import read_fragment, write_fragment

CUSTOM_FIELD_TYPES = {
    "String": "ftString",
    "Text": "ftText",
    "Boolean": "ftBoolean",
    "Date": "ftDate",
    "Integer": "ftInteger",
    "Real (1 decimal)": "ftReal1",
    "Real (2 decimals)": "ftReal2",
    "Real (3 decimals)": "ftReal",
    "List": "ftList",
    "URL": "ftUrl",
    "Virtual": "ftVirtual",
}

# IsValidTag in movieclass.pas reserves the built-in movie and extra tags.
_RESERVED_TAGS = {
    tag.casefold()
    for tag in (
        *_XML_FIELDS,
        "Number",
        "Checked",
        "PictureStatus",
        "NbExtras",
        "ENumber",
        "EChecked",
        "ETag",
        "ETitle",
        "ECategory",
        "EURL",
        "EDescription",
        "EComments",
        "ECreatedBy",
        "EPictureStatus",
        "EPicture",
        "xmlns",
    )
}


@dataclass(frozen=True)
class CustomField:
    tag: str
    label: str
    kind: str
    value: str
    choices: tuple[str, ...] = ()
    options: FieldOptions = FieldOptions()

    def validate(self, value: str) -> str:
        if not value or value == self.value:
            return value
        try:
            if self.kind == "ftInteger" and not re.fullmatch(r"[+-]?[0-9]+", value):
                raise ValueError
            if (
                self.kind in {"ftReal", "ftReal1", "ftReal2"}
                and not Decimal(value.replace(",", ".")).is_finite()
            ):
                raise ValueError
            if self.kind == "ftDate" and date.fromisoformat(value).isoformat() != value:
                raise ValueError
            if self.kind == "ftUrl":
                url = urlsplit(value)
                if not url.scheme or not (url.netloc or url.path):
                    raise ValueError
        except (InvalidOperation, ValueError) as error:
            label = self.kind.removeprefix("ft").lower()
            raise ValueError(f"{self.label} requires a valid {label} value.") from error
        return value

    def stored(self, value: str) -> str:
        """Validate a value and write numbers as the original does. Keep an unchanged value."""
        value = self.validate(value)
        if not value or value == self.value or self.kind not in NUMBER_KINDS:
            return value
        return convert_value(value, self.kind) or value


@dataclass(frozen=True)
class CustomFieldDefinition:
    namespace: str
    index: int
    tag: str
    label: str
    choices: tuple[str, ...] | None
    kind: str = ""
    options: FieldOptions = FieldOptions()


def custom_field_definitions(metadata: dict[str, object]) -> list[CustomFieldDefinition]:
    """List stored definitions with their original positions and namespaces."""
    result = []
    for namespace in ("native", "amc_xml"):
        properties = metadata.get(namespace)
        definitions = properties.get("custom_fields") if isinstance(properties, dict) else None
        if not isinstance(definitions, list):
            continue
        for index, item in enumerate(definitions):
            if not isinstance(item, dict):
                continue
            tag = item.get("tag")
            if not isinstance(tag, str) or not tag:
                continue
            kind = item.get("field_type", item.get("type"))
            choices = item.get("list_values", [])
            editable_choices = None
            if str(kind).casefold() == "ftlist" and isinstance(choices, list):
                if all(
                    isinstance(choice, str) and "\n" not in choice and "\r" not in choice
                    for choice in choices
                ):
                    editable_choices = tuple(choices)
            result.append(
                CustomFieldDefinition(
                    namespace,
                    index,
                    tag,
                    str(item.get("name") or tag),
                    editable_choices,
                    field_kind(item),
                    read_options(item),
                )
            )
    return result


def check_tag(tag: str) -> None:
    """Refuse a tag that AMC cannot use, or that has another meaning in a catalog."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tag):
        raise ValueError(
            "Use letters, numbers, or underscores in the tag. Start with a letter or underscore."
        )
    normalized = tag.casefold()
    if normalized in _RESERVED_TAGS or normalized.startswith(("native_", "xml_", "amc_python_")):
        raise ValueError(f"{tag!r} is reserved for catalog data.")


def add_custom_field_definition(
    catalog: Catalog, *, namespace: str, tag: str, label: str, field_type: str
) -> None:
    """Append a definition and keep existing positional native values aligned."""
    if namespace not in {"native", "amc_xml"}:
        raise ValueError("Choose a native or XML definition set.")
    check_tag(tag)
    normalized = tag.casefold()
    if not label.strip():
        raise ValueError("A display name is required.")
    if field_type not in CUSTOM_FIELD_TYPES.values():
        raise ValueError("Choose a supported custom field type.")
    properties = catalog.metadata.get(namespace, {})
    if not isinstance(properties, dict):
        raise TypeError("Custom field metadata must be an object.")
    definitions = properties.get("custom_fields", [])
    if not isinstance(definitions, list):
        raise TypeError("Custom field definitions must be a list.")
    existing = _definitions(catalog.metadata, namespace)
    if len(existing) != len(definitions):
        raise ValueError("Existing custom field definitions are incomplete.")
    if any(item["tag"].casefold() == normalized for item in existing):
        raise ValueError(f"A field with tag {tag!r} already exists.")

    tags = [item["tag"] for item in existing]
    aligned: list[Movie] = []
    for movie in catalog:
        if any(key.casefold() == normalized for key in movie.extras) or any(
            key.casefold() == normalized
            for _, section in _xml_sections(movie)
            for key in section.attrib
        ):
            raise ValueError(f"Movie {movie.number} already stores data under {tag!r}.")
        if namespace == "native":
            entries = movie.extras.get("native_custom_values")
            if entries is None or entries == []:
                continue
            if (
                not isinstance(entries, list)
                or [entry.get("tag") if isinstance(entry, dict) else None for entry in entries]
                != tags
            ):
                raise ValueError(f"Movie {movie.number} has misaligned native custom values.")
            aligned.append(movie)

    # Extend positional records only after every row has passed validation.
    for movie in aligned:
        entries = movie.extras["native_custom_values"]
        movie.extras["native_custom_values"] = [*entries, {"tag": tag, "value": ""}]

    catalog.metadata[namespace] = {
        **properties,
        "custom_fields": [*definitions, {"tag": tag, "name": label, "field_type": field_type}],
    }


def update_custom_field_definition(
    metadata: dict[str, object],
    definition: CustomFieldDefinition,
    *,
    label: str,
    choices: tuple[str, ...] | None,
    options: FieldOptions | None = None,
) -> None:
    """Update display properties without changing a field's tag or value slots."""
    if definition not in custom_field_definitions(metadata):
        raise ValueError(f"custom field {definition.tag!r} has changed")
    if not label.strip():
        raise ValueError("A display name is required.")
    if choices is not None and definition.choices is None:
        raise ValueError("List choices cannot be edited for this field.")
    if options is not None:
        options = checked_options(options, definition.options, definition.kind)
    properties = metadata[definition.namespace]
    assert isinstance(properties, dict)
    definitions = properties["custom_fields"]
    assert isinstance(definitions, list)
    entry = definitions[definition.index]
    if label != definition.label:
        entry["name"] = label
    if choices is not None and choices != definition.choices:
        entry["list_values"] = list(choices)
    if options is not None:
        write_options(entry, definition.options, options, definition.namespace)


_TEMPLATE_TAGS = {
    tag.casefold(): name
    for tag, name in {
        **_XML_FIELDS,
        "Number": "number",
        "Checked": "checked",
        "NbExtras": "number_of_extras",
    }.items()
    if tag not in {"FormattedTitle", "Picture"}
}


def _namespace(movie: Movie, metadata: dict[str, object]) -> str:
    if "native" in metadata and (
        "native_movie_number" in movie.extras or "amc_xml" not in metadata
    ):
        return "native"
    return "amc_xml"


def _definitions(metadata: dict[str, object], namespace: str) -> list[dict]:
    properties = metadata.get(namespace)
    if not isinstance(properties, dict):
        return []
    definitions = properties.get("custom_fields")
    if not isinstance(definitions, list):
        return []
    return [
        item
        for item in definitions
        if isinstance(item, dict) and isinstance(item.get("tag"), str) and item["tag"]
    ]


def _xml_sections(movie: Movie) -> list[tuple[int, ET.Element]]:
    fragments = movie.extras.get("xml_movie_sections", [])
    if not isinstance(fragments, list):
        return []
    sections = []
    for index, fragment in enumerate(fragments):
        try:
            node = read_fragment(fragment)
        except (ET.ParseError, TypeError):
            continue
        if node.tag == "CustomFields":
            sections.append((index, node))
    return sections


def populated_custom_fields(movie: Movie, metadata: dict[str, object]) -> set[tuple[str, str]]:
    """Identify editable populated fields without conflating native and XML tags."""
    namespace = _namespace(movie, metadata)
    return {
        (namespace, field.tag) for field in editable_custom_fields(movie, metadata) if field.value
    }


def editable_custom_fields(movie: Movie, metadata: dict[str, object]) -> list[CustomField]:
    return [item for item in shown_custom_fields(movie, metadata) if item.kind != "ftVirtual"]


def shown_custom_fields(movie: Movie, metadata: dict[str, object]) -> list[CustomField]:
    """Return every field with its value. Virtual fields get theirs from other fields."""
    return CustomFieldReader(metadata).fields(movie)


class CustomFieldReader:
    """Read the custom fields of many movies. It reads the definitions only once.

    Make a new reader after a change of the definitions.
    """

    def __init__(self, metadata: dict[str, object]) -> None:
        self._metadata = metadata
        self._blanks: dict[str, dict[str, CustomField]] = {}

    def _blank(self, namespace: str) -> dict[str, CustomField]:
        """Return the usable fields by tag, without values."""
        if (found := self._blanks.get(namespace)) is None:
            definitions = _definitions(self._metadata, namespace)
            counts = Counter(item["tag"] for item in definitions)
            found = self._blanks[namespace] = {
                tag: _empty_field(item)
                for item in definitions
                if counts[tag := item["tag"]] == 1
                and tag != "xmlns"
                and re.fullmatch(r"[^\W\d][\w.-]*", tag)
            }
        return found

    def _stored(self, movie: Movie) -> tuple[dict[str, CustomField], dict[str, str]]:
        """Return the fields that a movie can show, and the values that it stores for them."""
        namespace = _namespace(movie, self._metadata)
        blank = self._blank(namespace)
        values: dict[str, str] = {}
        if not blank:
            return blank, values
        if namespace == "native":
            entries = movie.extras.get("native_custom_values", [])
            for item in entries if isinstance(entries, list) else ():
                if isinstance(item, dict) and isinstance(tag := item.get("tag"), str):
                    if tag in blank:
                        values[tag] = str(item.get("value", ""))
            return blank, values
        repeated = set()
        for _, section in _xml_sections(movie):
            for tag, value in section.attrib.items():
                if tag in values:
                    repeated.add(tag)
                values[tag] = value
        if repeated:
            blank = {tag: item for tag, item in blank.items() if tag not in repeated}
        return blank, values

    def fields(self, movie: Movie) -> list[CustomField]:
        blank, values = self._stored(movie)
        return [
            _with_value(item, _virtual_value(movie, item, blank, values))
            if item.kind == "ftVirtual"
            else _with_value(item, value)
            if (value := values.get(tag))
            else item
            for tag, item in blank.items()
        ]

    def value(self, movie: Movie, tag: str) -> str | None:
        """Return the value of one field, or None when the movie does not have the field."""
        item = self.field(movie, tag)
        return None if item is None else item.value

    def field(self, movie: Movie, tag: str) -> CustomField | None:
        blank, values = self._stored(movie)
        if (item := blank.get(tag)) is None:
            return None
        if item.kind == "ftVirtual":
            return _with_value(item, _virtual_value(movie, item, blank, values))
        return _with_value(item, value) if (value := values.get(tag)) else item


def _empty_field(item: dict) -> CustomField:
    options = item.get("list_values", [])
    choices = (
        tuple(option for option in options if isinstance(option, str))
        if isinstance(options, list)
        else ()
    )
    label = str(item.get("name") or item["tag"])
    return CustomField(item["tag"], label, field_kind(item), "", choices, read_options(item))


def _virtual_value(
    movie: Movie, item: CustomField, fields: dict[str, CustomField], values: dict[str, str]
) -> str:
    others = {
        tag.casefold(): values.get(tag, "")
        for tag, other in fields.items()
        if other.kind != "ftVirtual"
    }
    return _template_value(movie, item.options.default_value, others)


def _with_value(item: CustomField, value: str) -> CustomField:
    return CustomField(item.tag, item.label, item.kind, value, item.choices, item.options)


def _template_value(movie: Movie, template: str, custom: dict[str, str]) -> str:
    """Fill ``[Tag]`` parts, as GetValueFromTemplate in movieclass.pas does."""

    def fill(match: re.Match[str]) -> str:
        tag = match[1].casefold()
        name = _TEMPLATE_TAGS.get(tag)
        if name is None:
            return custom.get(tag, match[0])
        if name == "number_of_extras":
            from .supplementary import supplementary_rows

            return str(len(supplementary_rows(movie)))
        if name == "framerate":
            retained = movie.extras.get("native_framerate_text")
            retained = retained or movie.extras.get("xml_framerate_text")
            return str(retained or "") if movie.framerate is None else f"{movie.framerate:g}"
        value = getattr(movie, name)
        if name in {"rating", "user_rating"} and value is not None:
            return f"{value:.1f}"
        return "" if value is None else str(value)

    return re.sub(r"\[([^\[\]]*)\]", fill, template)


def template_tags(metadata: dict[str, object]) -> dict[str, str]:
    """Return the tags that a virtual field can use, with their labels."""
    names = {"Number": "Number", "Checked": "Checked", "NbExtras": "Number of Extras"}
    names.update(
        (tag, name.replace("_", " ").capitalize())
        for tag, name in _XML_FIELDS.items()
        if tag not in {"FormattedTitle", "Picture"}
    )
    for item in custom_field_definitions(metadata):
        if item.kind != "ftVirtual":
            names[item.tag] = item.label
    return names


def catalog_values(
    movies: Iterable[Movie], metadata: dict[str, object], tags: Iterable[str]
) -> dict[str, list[str]]:
    """Return the different values of some fields, in catalog order."""
    found: dict[str, dict[str, str]] = {tag: {} for tag in tags}
    if not found:
        return {}
    reader = CustomFieldReader(metadata)
    for movie in movies:
        for item in reader.fields(movie):
            if item.kind != "ftVirtual" and item.tag in found and item.value:
                for part in field_parts(item, item.value):
                    if "\n" not in part:
                        found[item.tag].setdefault(part.casefold(), part)
    return {tag: list(values.values()) for tag, values in found.items()}


def field_parts(field: CustomField, value: str) -> list[str]:
    if field.options.multi_values:
        options = field.options
        return split_parts(value, options.multi_value_separator, options.patch_values)
    return [value.strip()] if value.strip() else []


def list_choices(
    fields: Iterable[CustomField], movies: Iterable[Movie], metadata: dict[str, object]
) -> dict[str, list[str]]:
    """Return the values that a form suggests for each list and multi-value field."""
    wanted = [
        field
        for field in fields
        if field.kind == "ftList" or (field.options.multi_values and field.kind != "ftVirtual")
    ]
    stored = {
        field.tag: [choice for choice in field.choices if choice]
        for field in wanted
        if field.kind == "ftList" and not field.options.list_use_catalog_values
    }
    tags = [field.tag for field in wanted if field.tag not in stored]
    result = {**stored, **catalog_values(movies, metadata, tags)}
    for field in wanted:
        if field.kind != "ftList" or field.options.list_sort:
            result[field.tag].sort(key=str.casefold)
    return result


def learn_choices(metadata: dict[str, object], movie: Movie) -> None:
    """Add the movie's new values to the lists that collect them."""
    entries = {item["tag"]: item for item in _definitions(metadata, _namespace(movie, metadata))}
    for field in editable_custom_fields(movie, metadata):
        options = field.options
        if field.kind != "ftList" or not options.list_auto_add or options.list_use_catalog_values:
            continue
        known = {choice.casefold() for choice in field.choices}
        new = [part for part in field_parts(field, field.value) if part.casefold() not in known]
        if new:
            values = [*field.choices, *dict.fromkeys(new)]
            if options.list_sort:
                values.sort(key=str.casefold)
            entries[field.tag]["list_values"] = values


def with_custom_values(movie: Movie, metadata: dict[str, object], changes: dict[str, str]) -> Movie:
    if not changes:
        return movie
    extras = dict(movie.extras)
    namespace = _namespace(movie, metadata)
    if namespace == "native":
        entries = extras.get("native_custom_values")
        if not isinstance(entries, list) or not entries:
            entries = [
                {"tag": item["tag"], "value": extras.get(item["tag"], "")}
                for item in _definitions(metadata, namespace)
            ]
        extras["native_custom_values"] = [
            {**item, "value": changes[item["tag"]]}
            if isinstance(item, dict) and item.get("tag") in changes
            else item
            for item in entries
        ]
        extras.update(
            (tag, value)
            for tag, value in changes.items()
            if not tag.startswith(("native_", "xml_")) and tag != "DateWatched"
        )
    else:
        retained = extras.get("xml_movie_sections", [])
        if not isinstance(retained, list):
            raise ValueError("retained XML movie sections must be a list")
        fragments = list(retained)
        sections = _xml_sections(movie)
        if not sections:
            sections = [(len(fragments), ET.Element("CustomFields"))]
            fragments.append("")
        for tag, value in changes.items():
            index, section = next(
                ((i, node) for i, node in sections if tag in node.attrib), sections[0]
            )
            if value:
                section.set(tag, value)
            else:
                section.attrib.pop(tag, None)
            fragments[index] = write_fragment(section)
        extras["xml_movie_sections"] = fragments
    return replace(movie, extras=extras)


def sort_custom_values(
    movies: list[Movie], metadata: dict[str, object], tag: str, *, reverse: bool = False
) -> list[Movie]:
    """Sort a view stably, placing malformed and empty values after valid ones."""
    valid: list[tuple[tuple[int, Decimal | TextKey], Movie]] = []
    invalid = []
    empty = []
    reader = CustomFieldReader(metadata)
    for movie in movies:
        item = reader.field(movie, tag)
        if item is None or not item.value.strip():
            empty.append(movie)
            continue
        text = item.value.strip()
        key: tuple[int, Decimal | TextKey]
        if item.kind in {"ftInteger", "ftReal", "ftReal1", "ftReal2"}:
            try:
                number = Decimal(text.replace(",", "."))
                if not number.is_finite() or (
                    item.kind == "ftInteger" and not re.fullmatch(r"[+-]?[0-9]+", text)
                ):
                    raise ValueError
            except (InvalidOperation, ValueError):
                invalid.append(movie)
                continue
            key = (0, number)
        elif item.kind == "ftDate":
            try:
                key = (1, date.fromisoformat(text).isoformat())
            except ValueError:
                invalid.append(movie)
                continue
        else:
            key = (2, text_key(text))
        valid.append((key, movie))
    valid.sort(key=lambda pair: pair[0], reverse=reverse)
    return [m for _, m in valid] + invalid + empty
