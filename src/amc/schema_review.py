"""Plan changes to a single custom field without mutating the working catalog."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from .catalog import Catalog
from .custom_fields import (
    CUSTOM_FIELD_TYPES,
    CustomField,
    CustomFieldDefinition,
    _definitions,
    _namespace,
    _xml_sections,
    add_custom_field_definition,
    custom_field_definitions,
    editable_custom_fields,
    with_custom_values,
)
from .field_options import checked_default, convert_value, fitted_options, write_options
from .model import Movie
from .new_records import apply_movie_defaults
from .xml_text import write_fragment

DEFAULTS = "amc_python_field_defaults"


def field_defaults(metadata: dict[str, object], namespace: str) -> dict[str, str]:
    """Return the defaults that earlier versions kept outside the definitions."""
    defaults = metadata.get(DEFAULTS, {})
    if not isinstance(defaults, dict) or not isinstance(defaults.get(namespace, {}), dict):
        raise ValueError("Invalid custom field defaults.")
    entries = defaults.get(namespace, {})
    if any(not isinstance(value, str) for value in entries.values()):
        raise ValueError("Invalid custom field default value.")
    return entries


def current_default(metadata: dict[str, object], field: CustomFieldDefinition) -> str:
    stored = field_defaults(metadata, field.namespace).get(field.tag, "")
    return stored or field.options.default_value


def drop_old_default(metadata: dict[str, object], namespace: str, tag: str) -> None:
    """Forget a default that is now stored with its definition."""
    stored = metadata.get(DEFAULTS)
    if isinstance(stored, dict) and isinstance(stored.get(namespace), dict):
        stored[namespace].pop(tag, None)
        if not stored[namespace]:
            del stored[namespace]
        if not stored:
            del metadata[DEFAULTS]


def new_movie(
    metadata: dict[str, object],
    catalog: Path | None = None,
    keeps: Callable[[str], bool] | None = None,
) -> Movie:
    """Prefill the interactive Add form only. Never rewrite imports or copies."""
    movie = apply_movie_defaults(Movie(), metadata, catalog, keeps)
    defaults = field_defaults(metadata, _namespace(movie, metadata))
    changes = {}
    for item in editable_custom_fields(movie, metadata):
        text = defaults.get(item.tag) or item.options.default_value
        if item.kind == "ftDate" and text.casefold() == "today":
            text = date.today().isoformat()
        if value := convert_value(text, item.kind):
            changes[item.tag] = value
    return with_custom_values(movie, metadata, changes)


@dataclass(frozen=True)
class FieldPlan:
    catalog: Catalog
    populated: int
    filled: int
    # Counts and review rows refer to stored values, never computed output.
    lost: int = 0
    changes: tuple[tuple[int, str, str], ...] = ()


def plan_field_change(
    source: Catalog,
    field: CustomFieldDefinition,
    *,
    tag: str,
    kind: str,
    position: int,
    fill: str = "",
    default: str | None = None,
    remove: bool = False,
) -> FieldPlan:
    """Preserve raw values and unknown properties, or reject an unsafe conversion."""
    namespace = field.namespace
    if field not in custom_field_definitions(source.metadata):
        raise ValueError("Field definition changed. Reopen this dialog.")
    result = Catalog((Movie.from_dict(m.to_dict()) for m in source), metadata=source.metadata)
    props = result.metadata[namespace]
    assert isinstance(props, dict)
    definitions = _definitions(result.metadata, namespace)
    names = [entry["tag"] for entry in definitions]
    if len(set(n.casefold() for n in names)) != len(names) or definitions != props["custom_fields"]:
        raise ValueError("Resolve duplicate or incomplete definitions before editing.")
    if not 1 <= position <= len(names):
        raise ValueError("Choose a position within the field list.")
    old = field.tag
    previous_kind = field.kind
    if previous_kind not in CUSTOM_FIELD_TYPES.values():
        raise ValueError("This field type cannot be changed safely.")
    if not remove and kind not in CUSTOM_FIELD_TYPES.values():
        raise ValueError("Choose a supported type.")
    if tag != old and not remove:
        # Reuse the same reserved-name and existing-value checks as Add Field.
        validation = Catalog(
            (Movie.from_dict(m.to_dict()) for m in source), metadata=source.metadata
        )
        add_custom_field_definition(
            validation, namespace=namespace, tag=tag, label=field.label, field_type=kind
        )
    if old.startswith(("native_", "xml_", "amc_python_")) or old == "DateWatched":
        raise ValueError("Reserved field cannot be changed.")
    populated = filled = 0
    changes: list[tuple[int, str, str]] = []
    validator = CustomField(tag, field.label, kind, "", field.choices or ())
    defaults = field_defaults(result.metadata, namespace)
    previous = defaults.pop(old, "")
    options = field.options
    # Any text is fine in a list that takes its values from the movies.
    fixed = not (options.list_auto_add or options.list_use_catalog_values)
    if default is None:
        default = previous or options.default_value
    if not remove and default != options.default_value:
        default = checked_default(default, kind)
        if kind == "ftList" and default and validator.choices and fixed:
            if default not in validator.choices:
                raise ValueError("The default must be a listed value.")
    elif not remove and kind != previous_kind and default:
        default = checked_default(default, kind)
    if defaults or previous:
        stored = result.metadata.setdefault(DEFAULTS, {})
        assert isinstance(stored, dict)
        if defaults:
            stored[namespace] = defaults
        else:
            stored.pop(namespace, None)
        if not stored:
            result.metadata.pop(DEFAULTS)
    for movie in result:
        if _namespace(movie, result.metadata) != namespace:
            raise ValueError("Mixed field schemas must be separated before changing definitions.")
        records = movie.extras.get("native_custom_values", [])
        sections = _xml_sections(movie)
        matches = [(i, s) for i, s in sections if old in s.attrib]
        if namespace == "native":
            if (
                matches
                or not isinstance(records, list)
                or (
                    records
                    and [r.get("tag") if isinstance(r, dict) else None for r in records] != names
                )
            ):
                raise ValueError(f"Movie {movie.number} has misaligned values.")
            value = records[field.index].get("value", "") if records else movie.extras.get(old, "")
            if movie.extras.get(old, value) != value:
                raise ValueError(f"Movie {movie.number} has conflicting values.")
        else:
            if records or len(matches) > 1 or old in movie.extras:
                raise ValueError(f"Movie {movie.number} has ambiguous values.")
            value = matches[0][1].get(old, "") if matches else ""
        if not isinstance(value, str):
            raise ValueError(f"Movie {movie.number} has an unsupported value.")
        populated += bool(value)
        new_value = "" if remove or kind == "ftVirtual" else value or fill
        filled += bool(new_value and not value)
        if new_value and (previous_kind != kind or not value):
            try:
                new_value = validator.stored(new_value)
                if kind == "ftBoolean" and new_value not in {"True", "False"}:
                    raise ValueError("Use True or False.")
                if kind == "ftList" and validator.choices and fixed:
                    if new_value not in validator.choices:
                        raise ValueError("Choose a listed value.")
            except ValueError as exc:
                raise ValueError(f"Movie {movie.number}: {exc}") from exc
        if value != new_value:
            changes.append((movie.number, value, new_value))
        if namespace == "native":
            if not records and new_value:
                records = [{"tag": n, "value": movie.extras.get(n, "")} for n in names]
                movie.extras["native_custom_values"] = records
            if records:
                item = records.pop(field.index)
                if not remove:
                    records.insert(position - 1, {**item, "tag": tag, "value": new_value})
            if remove and len(names) == 1:
                movie.extras.pop("native_custom_values", None)
            if old in movie.extras or new_value:
                movie.extras.pop(old, None)
                if not remove:
                    movie.extras[tag] = new_value
        elif matches or new_value:
            fragments = movie.extras.setdefault("xml_movie_sections", [])
            if not isinstance(fragments, list):
                raise ValueError("Invalid XML field data.")
            if matches or sections:
                index, node = (matches or sections)[0]
            else:
                index, node = len(fragments), ET.Element("CustomFields")
                fragments.append("")
            node.attrib.pop(old, None)
            if not remove:
                node.set(tag, new_value)
            fragments[index] = write_fragment(node)
    entry = definitions.pop(field.index)
    if not remove:
        entry["tag"] = tag
        changed = replace(options, default_value=default)
        if kind != previous_kind:
            # The original also starts the list options again after any change of type.
            changed = fitted_options(fitted_options(changed, "ftString"), kind)
            if previous_kind == "ftList":
                entry.pop("list_values", None)
            if kind == "ftList":
                entry["list_values"] = []
            entry["field_type"] = kind
            if "type" in entry:
                entry["type"] = kind
        write_options(entry, options, changed, namespace)
        definitions.insert(position - 1, entry)
    props["custom_fields"] = definitions
    if "script_field_locks" in result.metadata:
        locks = result.metadata["script_field_locks"]
        if not isinstance(locks, list):
            raise ValueError("Invalid script locks.")
        result.metadata["script_field_locks"] = [
            ("custom_fields." + tag if key == "custom_fields." + old else key)
            for key in locks
            if not (remove and key == "custom_fields." + old)
        ]
    lost = sum(not after for _, _, after in changes)
    return FieldPlan(result, populated, filled, lost, tuple(changes))
