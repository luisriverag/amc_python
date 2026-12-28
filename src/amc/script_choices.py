"""Keep some changes of a script preview and leave out the others."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from .custom_fields import with_custom_values
from .model import Movie
from .scripts import ScriptFieldChange, ScriptMergePreview

_PICTURE = "extras.native_picture_base64"
_EXTRAS = "extras.native_supplementary_records"
_CUSTOM = "custom_fields."
_EXTRA_PICTURE = ("picture_base64", "picture_path")


@dataclass(frozen=True, slots=True)
class Choice:
    """One change that a person can keep or leave out."""

    label: str
    fields: tuple[str, ...]
    before: str
    after: str
    # The part of an Extras change: ("add" or "remove", position), ("order", 0) or
    # ("change", position, names of the changed values).
    extra: tuple[str, int, tuple[str, ...]] | None = None


def _label(field: str) -> str:
    if field in ("picture", _PICTURE):
        return "Picture"
    if field.startswith(_CUSTOM):
        return field.removeprefix(_CUSTOM)
    return field.replace("_", " ").title()


def _record_text(record: object) -> str:
    if not isinstance(record, dict):
        return str(record)
    values = {
        str(key): "stored picture" if len(str(value)) > 200 and "picture" in str(key) else value
        for key, value in record.items()
        if value not in ("", None, False, 0)
    }
    title = str(values.pop("title", "")) or "Untitled"
    details = ", ".join(f"{key}: {str(value)[:200]}" for key, value in values.items())
    return f"{title} ({details})" if details else title


def _records(value: object) -> list[dict[str, Any]]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _value_text(record: Mapping[str, Any], names: tuple[str, ...]) -> str:
    if names == _EXTRA_PICTURE:
        if data := record.get("picture_base64"):
            return _stored_text(data)
        return str(record.get("picture_path") or "")
    value = record.get(names[0], "")
    return ("Yes" if value else "No") if isinstance(value, bool) else str(value or "")


def _extra_choices(preview: ScriptMergePreview, change: ScriptFieldChange) -> list[Choice]:
    """List every added, removed and changed Extra on its own."""
    before, after = _records(change.before), _records(change.after)
    origins = preview.extra_origins
    choices = []

    def add(label: str, old: str, new: str, extra: tuple[str, int, tuple[str, ...]]) -> None:
        choices.append(Choice(label, (_EXTRAS,), old, new, extra))

    def name(position: int, record: Mapping[str, Any]) -> str:
        title = str(record.get("title") or "")
        return f"Extra {position + 1}" + (f" “{title[:60]}”" if title else "")

    for position in range(len(before)):
        if position not in origins:
            text = _record_text(before[position])
            add(f"Remove {name(position, before[position])}", text, "", ("remove", position, ()))
    kept = [origin for origin in origins if origin is not None]
    if kept != sorted(kept):
        add("Order of Extras", "", "", ("order", 0, ()))
    for position, origin in enumerate(origins):
        new = after[position]
        if origin is None:
            text = _record_text(new)
            add(f"Add {name(position, new)}", "", text, ("add", position, ()))
            continue
        old = before[origin]
        changed = [key for key in dict.fromkeys((*old, *new)) if old.get(key) != new.get(key)]
        groups: list[tuple[str, ...]] = [(key,) for key in changed if key not in _EXTRA_PICTURE]
        if len(groups) != len(changed):
            groups.append(_EXTRA_PICTURE)
        for names in groups:
            label = "Picture" if names == _EXTRA_PICTURE else _label(names[0])
            add(
                f"{name(origin, old)}: {label}",
                _value_text(old, names),
                _value_text(new, names),
                ("change", position, names),
            )
    return choices


def _keep_extras(
    preview: ScriptMergePreview, change: ScriptFieldChange, chosen: Iterable[Choice]
) -> tuple[list[dict[str, Any]], tuple[int | None, ...]]:
    """Retain origins so a filtered preview can still be reviewed and filtered again."""
    before, after = _records(change.before), _records(change.after)
    origins = preview.extra_origins
    parts = [choice.extra for choice in chosen if choice.extra is not None]
    removed = {position for kind, position, _ in parts if kind == "remove"}
    added = {position for kind, position, _ in parts if kind == "add"}
    records = {origin: dict(record) for origin, record in enumerate(before)}
    for kind, position, names in parts:
        origin = origins[position] if kind == "change" else None
        if origin is None:
            continue
        for name in names:
            if name in after[position]:
                records[origin][name] = after[position][name]
            else:
                records[origin].pop(name, None)
    keep = [origin for origin in records if origin not in removed]
    if any(kind == "order" for kind, _, _ in parts):
        moved = [origin for origin in origins if origin is not None]
        # Extras that the script removed, but the person keeps, stay behind the others.
        keep = moved + [origin for origin in keep if origin not in moved]
    result = [records[origin] for origin in keep]
    positions: list[int | None] = list(keep)
    for position in sorted(added):
        previous = [origin for origin in origins[:position] if origin is not None]
        place = len(result)
        if len(previous) < sum(origin is not None for origin in origins):
            # The script moved this new Extra before one that was there already.
            place = min(position, len(result))
        result.insert(place, dict(after[position]))
        positions.insert(place, None)
    return result, tuple(positions)


def _stored_text(data: object) -> str:
    return f"Stored picture, {max(1, len(str(data)) * 3 // 4 // 1024)} KB"


def _texts(change: ScriptFieldChange) -> tuple[str, str]:
    if change.field == _PICTURE:
        sizes = [
            _stored_text(value) if value else "No stored picture"
            for value in (change.before, change.after)
        ]
        return sizes[0], sizes[1]
    return (
        "" if change.before is None else str(change.before),
        "" if change.after is None else str(change.after),
    )


def script_choices(preview: ScriptMergePreview) -> tuple[Choice, ...]:
    """List the changes of a preview. A picture and its file name belong together."""
    grouped: dict[str, list[ScriptFieldChange]] = {}
    for change in preview.changes:
        key = "picture" if change.field in ("picture", _PICTURE) else change.field
        grouped.setdefault(key, []).append(change)
    result = []
    for key, changes in grouped.items():
        if key == _EXTRAS:
            result += _extra_choices(preview, changes[0])
            continue
        texts = [_texts(change) for change in changes]
        result.append(
            Choice(
                _label(changes[0].field),
                tuple(change.field for change in changes),
                "\n".join(before for before, _ in texts if before)
                if len(texts) > 1
                else texts[0][0],
                "\n".join(after for _, after in texts if after) if len(texts) > 1 else texts[0][1],
            )
        )
    return tuple(result)


def keep_choices(
    movie: Movie,
    preview: ScriptMergePreview,
    chosen: Collection[int],
    metadata: dict[str, object],
) -> ScriptMergePreview | None:
    """Return the preview with only the chosen changes, or None when none is chosen.

    *movie* is the movie as it is in the catalog. Everything not chosen comes from it.
    """
    choices = script_choices(preview)
    if any(not 0 <= index < len(choices) for index in chosen):
        raise ValueError("This change is not in the preview. Preview the script again.")
    if not chosen:
        return None
    if len(set(chosen)) == len(choices):
        return preview
    kept = {field for index in chosen for field in choices[index].fields}
    values = movie.to_dict()
    proposed = preview.movie.to_dict()
    custom: dict[str, str] = {}
    extras_change: ScriptFieldChange | None = None
    origins: tuple[int | None, ...] = ()
    for change in preview.changes:
        if change.field not in kept or change.field == "number":
            continue
        if change.field.startswith(_CUSTOM):
            custom[change.field.removeprefix(_CUSTOM)] = str(change.after)
        elif change.field.startswith("extras."):
            name = change.field.removeprefix("extras.")
            if change.field == _EXTRAS:
                records, origins = _keep_extras(
                    preview, change, (choices[index] for index in chosen)
                )
                values["extras"][name] = records
                extras_change = replace(change, after=records)
            elif name in proposed["extras"]:
                values["extras"][name] = proposed["extras"][name]
            else:
                values["extras"].pop(name, None)
        else:
            values[change.field] = proposed[change.field]
    return replace(
        preview,
        movie=with_custom_values(Movie.from_dict(values), metadata, custom),
        changes=tuple(
            extras_change if extras_change is not None and change.field == _EXTRAS else change
            for change in preview.changes
            if change.field in kept
        ),
        extra_origins=origins,
        number=preview.number if "number" in kept else None,
    )


def keep_previews(
    current: Callable[[int], Movie],
    previews: Iterable[ScriptMergePreview],
    chosen: Mapping[int, Collection[int]],
    metadata: dict[str, object],
) -> list[ScriptMergePreview]:
    """Apply the choices for each movie number. Movies without a choice are left out."""
    kept = []
    for preview in previews:
        number = preview.movie.number
        result = keep_choices(current(number), preview, chosen.get(number, ()), metadata)
        if result is not None:
            kept.append(result)
    if not kept:
        raise ValueError("Choose at least one change to apply.")
    return kept


def protect_fields(
    movie: Movie, preview: ScriptMergePreview, metadata: dict[str, object]
) -> ScriptMergePreview | None:
    """Drop proposed empty values before staging so Apply cannot reintroduce them."""
    chosen = [
        i
        for i, choice in enumerate(script_choices(preview))
        if not choice.before.strip() or choice.after.strip()
    ]
    return keep_choices(movie, preview, chosen, metadata)
