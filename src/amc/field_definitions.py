"""Import, export and clear custom field definitions, with a review of what changes."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

from .catalog import Catalog
from .custom_fields import (
    CUSTOM_FIELD_TYPES,
    CustomFieldDefinition,
    _namespace,
    _xml_sections,
    check_tag,
    custom_field_definitions,
    with_custom_values,
)
from .field_options import (
    OPTION_LABELS,
    FieldOptions,
    checked_default,
    convert_value,
    fitted_options,
    write_options,
)
from .identity import KEY, without_identities
from .model import Movie
from .schema_review import DEFAULTS, current_default, drop_old_default
from .storage import check_export_target, load, save_xml

KIND_LABELS = {kind: label for label, kind in CUSTOM_FIELD_TYPES.items()}
_LAYOUT = ("column_settings", "gui_properties", "other_properties")
_EXAMPLES = 5
# A media import keeps these names next to the custom values.
_MEDIA_KEYS = {"media_path", "media_parts", "media_analysis"}
_MEDIA_KEYS |= {"media_audio_codec", "media_audio_channels"}


@dataclass(frozen=True)
class FieldChange:
    """What happens to one field. *lost* and *converted* count movies."""

    action: str
    tag: str
    label: str
    details: tuple[str, ...] = ()
    values: int = 0
    converted: int = 0
    lost: int = 0
    # Some of the lost values, such as "Movie 3: abc".
    examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class DefinitionsPlan:
    catalog: Catalog
    changes: tuple[FieldChange, ...]

    @property
    def lost(self) -> int:
        return sum(change.lost for change in self.changes)

    @property
    def changed(self) -> bool:
        return any(change.action != "Keep" for change in self.changes)


def export_definitions(catalog: Catalog, path: str | Path, source: Path | None = None) -> int:
    """Write the definitions as the original field manager does: a catalog without movies.

    *source* is the catalog's own file, which the export must not replace.
    """
    if source is not None:
        check_export_target(path, source)
    if not custom_field_definitions(catalog.metadata):
        raise ValueError("This catalog has no custom fields.")
    target = Path(path)
    if target.suffix.casefold() != ".xml":
        raise ValueError("Save the field definitions as an .xml file.")
    namespace = working_namespace(catalog, target)
    section = catalog.metadata[namespace]
    assert isinstance(section, dict)
    # The original also writes the owner's name and address. A shared file is better without.
    kept = {key: section[key] for key in (*_LAYOUT, "custom_fields") if key in section}
    result = Catalog(metadata={namespace: kept})
    for item in custom_field_definitions(result.metadata):
        default = current_default(catalog.metadata, item)
        options = replace(item.options, default_value=default)
        entry = _entries(result.metadata, namespace)[item.index]
        write_options(entry, item.options, options, namespace)
    try:
        save_xml(result, target, encoding="windows-1252", movies=False)
    except UnicodeEncodeError:
        save_xml(result, target, movies=False)
    return len(_entries(catalog.metadata, namespace))


def read_definitions(path: str | Path, *, max_bytes: int | None = None) -> Catalog:
    """Read only the definitions of an XML, AMC or JSON catalog."""
    path = Path(path)
    if path.suffix.casefold() not in {".xml", ".amc", ".json"}:
        raise ValueError("Choose an XML, AMC or JSON file with field definitions.")
    metadata = load(path, max_bytes=max_bytes).metadata
    if not custom_field_definitions(metadata):
        raise ValueError("This file has no custom field definitions.")
    kept = ("native", "amc_xml", DEFAULTS)
    return Catalog(metadata={key: metadata[key] for key in kept if key in metadata})


def working_namespace(catalog: Catalog, path: Path) -> str:
    """Return the definition set that new movies use."""
    found = [name for name in ("native", "amc_xml") if _entries(catalog.metadata, name)]
    if len(found) == 1:
        return found[0]
    if not {"native", "amc_xml"} & catalog.metadata.keys():
        return "native" if path.suffix.casefold() == ".amc" else "amc_xml"
    return _namespace(Movie(), catalog.metadata)


def _entries(metadata: Mapping[str, object], namespace: str) -> list[dict[str, Any]]:
    section = metadata.get(namespace)
    entries = section.get("custom_fields") if isinstance(section, dict) else None
    return entries if isinstance(entries, list) else []


def _new_entry(
    tag: str,
    label: str,
    kind: str,
    options: FieldOptions,
    choices: Iterable[str],
    namespace: str,
) -> dict[str, Any]:
    entry: dict[str, Any] = {"tag": tag, "name": label, "field_type": kind}
    if namespace == "native":
        entry.update({item.name: getattr(options, item.name) for item in fields(FieldOptions)})
        entry.update(gui_properties="", list_values=list(choices))
        return entry
    write_options(entry, FieldOptions(), options, namespace)
    if values := list(choices):
        entry["list_values"] = values
    return entry


def _incoming_tag(tag: str, taken: set[str]) -> str:
    """Give a reserved tag two underscores, as the original does."""
    for name in (tag, f"__{tag}"):
        try:
            check_tag(name)
        except ValueError:
            continue
        if name == tag or name.casefold() not in taken:
            return name
    raise ValueError(f"The file has a field with a tag that cannot be used: {tag[:80]!r}.")


def _text(value: object) -> str:
    return ("Yes" if value else "No") if isinstance(value, bool) else str(value) or "—"


def _differences(
    old: CustomFieldDefinition, label: str, kind: str, options: FieldOptions, choices: list[str]
) -> list[str]:
    lines = []
    if label != old.label:
        lines.append(f"Name: {old.label} → {label}")
    if kind != old.kind:
        kinds = [KIND_LABELS.get(item, item) for item in (old.kind, kind)]
        lines.append(f"Type: {kinds[0]} → {kinds[1]}")
    for name, text in OPTION_LABELS.items():
        before, after = getattr(old.options, name), getattr(options, name)
        if before != after:
            lines.append(f"{text}: {_text(before)} → {_text(after)}")
    before_list = list(old.choices or ())
    if before_list != choices:
        lines.append(f"List choices: {len(before_list)} → {len(choices)}")
    return lines


def plan_definitions(catalog: Catalog, incoming: Catalog, path: Path) -> DefinitionsPlan:
    """Work out an import. A field with the same tag is replaced, and other fields stay."""
    namespace = working_namespace(catalog, path)
    current = [
        item for item in custom_field_definitions(catalog.metadata) if item.namespace == namespace
    ]
    stored = _entries(catalog.metadata, namespace)
    known = {item.tag.casefold(): item for item in current}
    if len(current) != len(stored) or len(known) != len(current):
        raise ValueError("Resolve duplicate or incomplete definitions before editing.")
    source_space = working_namespace(incoming, Path("fields.xml"))
    # A catalog copies its metadata, so the source stays as it is.
    result = Catalog(metadata=without_identities(catalog.metadata))
    section = result.metadata.setdefault(namespace, {})
    assert isinstance(section, dict)
    entries: list[dict[str, Any]] = section.setdefault("custom_fields", [])
    source_section = incoming.metadata.get(source_space)
    keep_layout = not entries
    if isinstance(source_section, dict) and keep_layout:
        section.update({key: source_section[key] for key in _LAYOUT if key in source_section})
    changes: dict[str, FieldChange] = {}
    kinds: dict[str, str] = {}
    seen: set[str] = set()
    for item in custom_field_definitions(incoming.metadata):
        if item.namespace != source_space:
            continue
        tag = _incoming_tag(item.tag, {*known, *seen})
        key = tag.casefold()
        if key in seen:
            raise ValueError(f"The file defines the field {tag!r} twice.")
        seen.add(key)
        # The original reads an unknown type as text.
        kind = item.kind if item.kind in KIND_LABELS else "ftString"
        choices = list(item.choices or ()) if kind == "ftList" else []
        default = checked_default(current_default(incoming.metadata, item), kind)
        options = fitted_options(replace(item.options, default_value=default), kind)
        old = known.get(key)
        if old is None:
            entry = _new_entry(tag, item.label, kind, options, choices, namespace)
            raw = _entries(incoming.metadata, source_space)[item.index]
            if keep_layout and raw.get("gui_properties"):
                entry["gui_properties"] = str(raw["gui_properties"])
            entries.append(entry)
            details = (f"Type: {KIND_LABELS[kind]}",)
            changes[key] = FieldChange("Add", tag, item.label, details)
            continue
        old = replace(
            old,
            options=replace(old.options, default_value=current_default(catalog.metadata, old)),
        )
        lines = _differences(old, item.label, kind, options, choices)
        if not lines:
            continue
        changes[key] = FieldChange("Change", old.tag, item.label, tuple(lines))
        entry = entries[old.index]
        entry.pop("type", None)
        entry.update(name=item.label, field_type=kind)
        if choices or "list_values" in entry:
            entry["list_values"] = choices
        write_options(entry, known[key].options, options, namespace)
        drop_old_default(result.metadata, namespace, old.tag)
        if kind != old.kind:
            kinds[old.tag] = kind
    added = [entry["tag"] for entry in entries[len(current) :]]
    movies, counts = _convert_values(catalog, namespace, current, added, kinds)
    identities = {KEY: catalog.metadata[KEY]} if KEY in catalog.metadata else {}
    result = Catalog(movies, metadata={**result.metadata, **identities})
    rows = []
    for definition in custom_field_definitions(result.metadata):
        if definition.namespace == namespace:
            key = definition.tag.casefold()
            row = changes.get(key, FieldChange("Keep", definition.tag, definition.label))
            rows.append(replace(row, **counts.get(definition.tag, {})))
    return DefinitionsPlan(result, tuple(rows))


def _convert_values(
    catalog: Catalog,
    namespace: str,
    old: list[CustomFieldDefinition],
    added: list[str],
    kinds: dict[str, str],
) -> tuple[list[Movie], dict[str, dict[str, Any]]]:
    """Return the movies with values that fit the new types, and what happened to each field."""
    tags = [item.tag for item in old]
    counts: dict[str, dict[str, Any]] = {
        tag: {"values": 0, "converted": 0, "lost": 0, "examples": ()} for tag in tags
    }
    movies = []
    for movie in catalog:
        if tags and _namespace(movie, catalog.metadata) != namespace:
            raise ValueError("Mixed field schemas must be separated before changing definitions.")
        changes: dict[str, str] = {}
        for tag, text in _stored_values(movie, namespace, tags, added).items():
            count = counts[tag]
            count["values"] += 1
            if tag not in kinds:
                continue
            new = None if kinds[tag] == "ftVirtual" else convert_value(text, kinds[tag])
            if new is None:
                count["lost"] += 1
                if len(count["examples"]) < _EXAMPLES:
                    shown = " ".join(text.split())[:60]
                    count["examples"] += (f"Movie {movie.number}: {shown}",)
            elif new != text:
                count["converted"] += 1
            if new != text:
                changes[tag] = new or ""
        movie = with_custom_values(Movie.from_dict(movie.to_dict()), catalog.metadata, changes)
        records = movie.extras.get("native_custom_values")
        if namespace == "native" and isinstance(records, list) and records:
            blank = [{"tag": tag, "value": ""} for tag in added]
            movie.extras["native_custom_values"] = [*records, *blank]
        movies.append(movie)
    return movies, counts


def _stored_values(
    movie: Movie, namespace: str, tags: list[str], added: list[str]
) -> dict[str, str]:
    """Return the values of a movie. Refuse a movie whose values are not clear."""
    records = movie.extras.get("native_custom_values", [])
    sections = [node for _, node in _xml_sections(movie)]
    taken = {name.casefold() for name in movie.extras}
    taken |= {name.casefold() for node in sections for name in node.attrib}
    if hidden := [tag for tag in added if tag.casefold() in taken]:
        raise ValueError(f"Movie {movie.number} already stores data under {hidden[0]!r}.")
    found: dict[str, object] = {}
    if namespace == "native":
        if not isinstance(records, list) or (
            records and [r.get("tag") if isinstance(r, dict) else None for r in records] != tags
        ):
            raise ValueError(f"Movie {movie.number} has misaligned values.")
        if records:
            found = {record["tag"]: record.get("value", "") for record in records}
            if any(movie.extras.get(tag, value) != value for tag, value in found.items()):
                raise ValueError(f"Movie {movie.number} has conflicting values.")
        else:
            found = {tag: movie.extras.get(tag, "") for tag in tags}
    else:
        for tag in tags:
            matches = [node.get(tag, "") for node in sections if tag in node.attrib]
            if records or len(matches) > 1 or tag in movie.extras:
                raise ValueError(f"Movie {movie.number} has ambiguous values.")
            found[tag] = matches[0] if matches else ""
    if any(not isinstance(value, str) for value in found.values()):
        raise ValueError(f"Movie {movie.number} has an unsupported value.")
    return {tag: str(value) for tag, value in found.items() if value}


def plan_clear(catalog: Catalog) -> DefinitionsPlan:
    """Work out the removal of every definition with all its values."""
    definitions = custom_field_definitions(catalog.metadata)
    if not definitions:
        raise ValueError("This catalog has no custom fields.")
    counts = dict.fromkeys(((item.namespace, item.tag) for item in definitions), 0)
    tags = {item.tag for item in definitions}
    result = Catalog(
        (Movie.from_dict(movie.to_dict()) for movie in catalog), metadata=catalog.metadata
    )
    for movie in result:
        records = movie.extras.pop("native_custom_values", None)
        found: set[tuple[str, str]] = set()
        for record in records if isinstance(records, list) else ():
            if isinstance(record, dict) and record.get("value"):
                found.add(("native", str(record.get("tag"))))
        fragments = movie.extras.get("xml_movie_sections")
        if isinstance(fragments, list):
            sections = _xml_sections(movie)
            removed = {index for index, _ in sections}
            found |= {("amc_xml", tag) for _, node in sections for tag, v in node.items() if v}
            kept = [text for index, text in enumerate(fragments) if index not in removed]
            if kept:
                movie.extras["xml_movie_sections"] = kept
            else:
                del movie.extras["xml_movie_sections"]
        for tag in tags:
            if tag.startswith(("native_", "xml_", "amc_python_")) or tag in _MEDIA_KEYS:
                continue
            value = movie.extras.pop(tag, None)
            if value and not {space for space, name in found if name == tag}:
                found.add((_namespace(movie, catalog.metadata), tag))
        for key in found & counts.keys():
            counts[key] += 1
    for namespace in ("native", "amc_xml"):
        section = result.metadata.get(namespace)
        if isinstance(section, dict) and "custom_fields" in section:
            section["custom_fields"] = []
    result.metadata.pop(DEFAULTS, None)
    locks = result.metadata.get("script_field_locks")
    if isinstance(locks, list):
        result.metadata["script_field_locks"] = [
            name for name in locks if not str(name).startswith("custom_fields.")
        ]
    return DefinitionsPlan(
        result,
        tuple(
            FieldChange("Remove", item.tag, item.label, values=count, lost=count)
            for item in definitions
            for count in [counts[item.namespace, item.tag]]
        ),
    )
