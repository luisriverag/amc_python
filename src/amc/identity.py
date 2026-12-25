"""Opt-in prototype for persistent IDs in AMC Python working metadata."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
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
    entry = metadata[KEY]
    assert isinstance(entry, dict)
    records = entry.get("activity", {})
    if not isinstance(records, dict) or not current.issuperset(records):
        raise ValueError("Invalid collection activity")
    for record in records.values():
        if not isinstance(record, dict) or not isinstance(record.get("views", []), list):
            raise ValueError("Invalid movie activity")
        sources = record.get("script_sources", {})
        if not isinstance(sources, dict) or any(
            not isinstance(source, dict)
            or not all(isinstance(source.get(key), str) for key in ("script", "sha256", "applied"))
            for source in sources.values()
        ):
            raise ValueError("Invalid script sources")
        if "profile" in record:
            from .insights import validate_profile

            validate_profile(record["profile"])
        for day in [*record.get("views", []), record.get("due", "2000-01-01")]:
            if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                raise ValueError("Invalid activity date")
    if current.intersection(aliases) or not current.issuperset(aliases.values()):
        raise ValueError("Invalid merged movie identity")


def without_identities(metadata: dict[str, object]) -> dict[str, object]:
    """Return the metadata for a copy that has other movies, or other numbers."""
    return {key: value for key, value in metadata.items() if key != KEY}


def forget(metadata: dict[str, object], number: int, *, survivor: int | None = None) -> None:
    if KEY not in metadata:
        return
    ids, aliases = identity_maps(metadata)
    removed = ids.pop(str(number))
    entry = metadata[KEY]
    assert isinstance(entry, dict)
    old = entry.get("activity", {}).pop(removed, {})
    if survivor is not None and old:
        target = activity(metadata, survivor, create=True)
        if old.get("profile"):
            target["profile"] = {**old["profile"], **target.get("profile", {})}
        for flag in ("favorite", "watchlist", "wishlist"):
            if old.get(flag):
                target[flag] = True
        if old.get("views"):
            target.setdefault("views", []).extend(old["views"])
    for key in [removed, *(key for key, target in aliases.items() if target == removed)]:
        if survivor is None:
            aliases.pop(key, None)
        else:
            aliases[key] = ids[str(survivor)]


def activity(metadata: dict[str, object], number: int, *, create: bool = False) -> dict:
    if KEY not in metadata:
        return {}
    ids, _ = identity_maps(metadata)
    entry = metadata[KEY]
    assert isinstance(entry, dict)
    key = ids[str(number)]
    if create:
        return entry.setdefault("activity", {}).setdefault(key, {})
    return entry.get("activity", {}).get(key, {})


def matches(metadata: dict[str, object], number: int, rule: str) -> bool:
    data = activity(metadata, number)
    if rule == "overdue":
        return bool(data.get("due") and data["due"] < date.today().isoformat())
    if rule == "unwatched":
        return not data.get("views")
    if rule == "rewatched":
        return len(data.get("views", [])) > 1
    return bool(data.get(rule))
