"""The fields that scripts must not change, with names for a list."""

from __future__ import annotations

from .custom_fields import editable_custom_fields
from .model import Movie

_NAMES = {"url": "URL", "extras": "Extras", "picture": "Picture"}


def lockable_fields(metadata: dict[str, object]) -> list[tuple[str, str, bool]]:
    """Return the key and the name of each field. The last value marks a custom field."""
    fields = [
        (key, _NAMES.get(key, key.replace("_", " ").capitalize()), False)
        for key in Movie().to_dict()
    ]
    fields += [
        (f"custom_fields.{field.tag}", field.label or field.tag, True)
        for field in editable_custom_fields(Movie(), metadata)
    ]
    return fields


def locked_fields(metadata: dict[str, object]) -> list[str]:
    locks = metadata.get("script_field_locks", [])
    return [item for item in locks if isinstance(item, str)] if isinstance(locks, list) else []
