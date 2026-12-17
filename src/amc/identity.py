"""Opt-in prototype for persistent IDs in AMC Python working metadata."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID, uuid4

KEY = "amc_python_identity"


def new_id() -> str:
    return str(uuid4())


def identity_maps(metadata: dict[str, object]) -> tuple[dict[str, str], dict[str, str]]:
    entry = metadata[KEY]
    if (
        not isinstance(entry, dict)
        or type(entry.get("version")) is not int
        or entry["version"] != 1
    ):
        raise ValueError("Unsupported movie identity version")
    ids, aliases = entry.get("ids"), entry.get("merged")
    if not isinstance(ids, dict) or not isinstance(aliases, dict):
        raise ValueError("Invalid movie identity maps")
    return ids, aliases


def validate_identities(metadata: dict[str, object], numbers: Iterable[int]) -> None:
    if KEY not in metadata:
        return
    ids, aliases = identity_maps(metadata)
    for value in (*ids.values(), *aliases, *aliases.values()):
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError("Invalid movie identity")
    current = set(ids.values())
    if set(ids) != {str(n) for n in numbers} or len(current) != len(ids):
        raise ValueError("Movie identities must match the catalog one to one")
    if current.intersection(aliases) or not current.issuperset(aliases.values()):
        raise ValueError("Invalid merged movie identity")


def forget(metadata: dict[str, object], number: int, *, survivor: int | None = None) -> None:
    if KEY not in metadata:
        return
    ids, aliases = identity_maps(metadata)
    removed = ids.pop(str(number))
    for key in [removed, *(key for key, target in aliases.items() if target == removed)]:
        if survivor is None:
            aliases.pop(key, None)
        else:
            aliases[key] = ids[str(survivor)]
