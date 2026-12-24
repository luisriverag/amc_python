"""Keep some changes of a script preview and leave out the others."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace

from .custom_fields import with_custom_values
from .model import Movie
from .scripts import ScriptFieldChange, ScriptMergePreview

_PICTURE = "extras.native_picture_base64"
_EXTRAS = "extras.native_supplementary_records"
_CUSTOM = "custom_fields."


@dataclass(frozen=True, slots=True)
class Choice:
    """One change that a person can keep or leave out."""

    label: str
    fields: tuple[str, ...]
    before: str
    after: str


def _label(field: str) -> str:
    if field in ("picture", _PICTURE):
        return "Picture"
    if field == _EXTRAS:
        return "Extras"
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


def _records_text(records: object, others: object) -> str:
    rows = records if isinstance(records, list) else []
    known = others if isinstance(others, list) else []
    changed = [_record_text(row) for row in rows if row not in known]
    count = f"{len(rows)} Extra{'' if len(rows) == 1 else 's'}"
    return "\n".join((count, *changed))


def _texts(change: ScriptFieldChange) -> tuple[str, str]:
    if change.field == _EXTRAS:
        return (
            _records_text(change.before, change.after),
            _records_text(change.after, change.before),
        )
    if change.field == _PICTURE:
        sizes = [
            f"Stored picture, {max(1, len(str(value)) * 3 // 4 // 1024)} KB"
            if value
            else "No stored picture"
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
    for changes in grouped.values():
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
    for change in preview.changes:
        if change.field not in kept or change.field == "number":
            continue
        if change.field.startswith(_CUSTOM):
            custom[change.field.removeprefix(_CUSTOM)] = str(change.after)
        elif change.field.startswith("extras."):
            name = change.field.removeprefix("extras.")
            if name in proposed["extras"]:
                values["extras"][name] = proposed["extras"][name]
            else:
                values["extras"].pop(name, None)
        else:
            values[change.field] = proposed[change.field]
    return replace(
        preview,
        movie=with_custom_values(Movie.from_dict(values), metadata, custom),
        changes=tuple(change for change in preview.changes if change.field in kept),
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
