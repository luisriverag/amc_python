"""Editable views of custom values retained from AMC native and XML."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from .catalog import Catalog
from .model import Movie
from .storage import _XML_FIELDS

CUSTOM_FIELD_TYPES = {
    "String": "ftString",
    "Text": "ftText",
    "Boolean": "ftBoolean",
    "Date": "ftDate",
    "Integer": "ftInteger",
    "Real": "ftReal",
    "List": "ftList",
    "URL": "ftUrl",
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


@dataclass(frozen=True)
class CustomFieldDefinition:
    namespace: str
    index: int
    tag: str
    label: str
    choices: tuple[str, ...] | None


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
                    namespace, index, tag, str(item.get("name") or tag), editable_choices
                )
            )
    return result


def add_custom_field_definition(
    catalog: Catalog, *, namespace: str, tag: str, label: str, field_type: str
) -> None:
    """Append a definition and keep existing positional native values aligned."""
    if namespace not in {"native", "amc_xml"}:
        raise ValueError("Choose a native or XML definition set.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tag):
        raise ValueError(
            "Use letters, numbers, or underscores in the tag. Start with a letter or underscore."
        )
    normalized = tag.casefold()
    if normalized in _RESERVED_TAGS or normalized.startswith(("native_", "xml_", "amc_python_")):
        raise ValueError(f"{tag!r} is reserved for catalog data.")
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
) -> None:
    """Update display properties without changing a field's tag or value slots."""
    if definition not in custom_field_definitions(metadata):
        raise ValueError(f"custom field {definition.tag!r} has changed")
    if not label.strip():
        raise ValueError("A display name is required.")
    if choices is not None and definition.choices is None:
        raise ValueError("List choices cannot be edited for this field.")
    properties = metadata[definition.namespace]
    assert isinstance(properties, dict)
    definitions = properties["custom_fields"]
    assert isinstance(definitions, list)
    entry = definitions[definition.index]
    if label != definition.label:
        entry["name"] = label
    if choices is not None and choices != definition.choices:
        entry["list_values"] = list(choices)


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
            node = ET.fromstring(fragment)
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
    namespace = _namespace(movie, metadata)
    definitions = _definitions(metadata, namespace)
    if not definitions:
        return []
    counts = Counter(item["tag"] for item in definitions)
    values = {}
    if namespace == "native":
        entries = movie.extras.get("native_custom_values", [])
        if isinstance(entries, list):
            values = {
                item["tag"]: item.get("value", "")
                for item in entries
                if isinstance(item, dict) and isinstance(item.get("tag"), str)
            }
    else:
        for _, section in _xml_sections(movie):
            for tag, value in section.attrib.items():
                if tag in values:
                    counts[tag] += 1
                values[tag] = value
    fields = []
    for item in definitions:
        tag = item["tag"]
        if counts[tag] != 1 or not re.fullmatch(r"[^\W\d][\w.-]*", tag) or tag == "xmlns":
            continue
        kind = str(item.get("field_type", item.get("type", "")))
        if kind == "ftVirtual":
            continue
        value = values.get(tag, "")
        options = item.get("list_values", [])
        choices = (
            tuple(option for option in options if isinstance(option, str))
            if isinstance(options, list)
            else ()
        )
        fields.append(CustomField(tag, str(item.get("name") or tag), kind, str(value), choices))
    return fields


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
            fragments[index] = ET.tostring(section, encoding="unicode")
        extras["xml_movie_sections"] = fragments
    return replace(movie, extras=extras)


def sort_custom_values(
    movies: list[Movie], metadata: dict[str, object], tag: str, *, reverse: bool = False
) -> list[Movie]:
    """Sort a view stably, placing malformed and empty values after valid ones."""
    valid: list[tuple[tuple[int, Decimal | str], Movie]] = []
    invalid = []
    empty = []
    for movie in movies:
        item = next((f for f in editable_custom_fields(movie, metadata) if f.tag == tag), None)
        if item is None or not item.value.strip():
            empty.append(movie)
            continue
        text = item.value.strip()
        key: tuple[int, Decimal | str]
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
            key = (2, text.casefold())
        valid.append((key, movie))
    valid.sort(key=lambda pair: pair[0], reverse=reverse)
    return [m for _, m in valid] + invalid + empty
