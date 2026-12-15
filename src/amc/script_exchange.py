"""Working-copy exchange for running legacy scripts in Ant Movie Catalog."""

from __future__ import annotations

import json
import shutil
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .application import CatalogService
from .catalog import Catalog
from .model import Movie
from .storage import load, save

_JOB = "job.json"
_BASELINE = "baseline.amc"
_WORKING = "working.amc"
_SNAPSHOT = "source.json"
_PICTURE_DATA = "native_picture_base64"
_RECORDS = "native_supplementary_records"
_CUSTOM = "native_custom_values"


@dataclass(frozen=True)
class ScriptResult:
    movie: Movie
    fields: tuple[str, ...]


def prepare_script_workspace(
    service: CatalogService, workspace: Path, numbers: list[int], *, encoding: str = "cp1252"
) -> Path:
    """Export a working AMC copy and retain both native and original baselines."""
    if not numbers or len(set(numbers)) != len(numbers):
        raise ValueError("choose one or more distinct movie numbers")
    movies = [service.catalog.get(number) for number in numbers]
    workspace.mkdir()
    try:
        save(Catalog(movies, metadata=service.catalog.metadata), workspace / _SNAPSHOT)
        service.export(workspace / _BASELINE, format="amc", native_encoding=encoding, movies=movies)
        shutil.copyfile(workspace / _BASELINE, workspace / _WORKING)
        (workspace / _JOB).write_text(
            json.dumps({"catalog": str(service.path.resolve()), "encoding": encoding}),
            encoding="utf-8",
        )
    except BaseException:
        for name in (_JOB, _WORKING, _BASELINE, _SNAPSHOT):
            with suppress(FileNotFoundError):
                (workspace / name).unlink()
        workspace.rmdir()
        raise
    return workspace / _WORKING


def _check_pictures(before: Movie, after: Movie) -> None:
    if after.picture != before.picture and after.picture and not after.extras.get(_PICTURE_DATA):
        raise ValueError(f"movie {after.number}: store the new picture in the AMC catalog")
    before_records = before.extras.get(_RECORDS, [])
    after_records = after.extras.get(_RECORDS, [])
    old_paths = {record.get("picture_path") for record in before_records}
    after_has_new_link = any(
        record.get("picture_path")
        and record["picture_path"] not in old_paths
        and not record.get("picture_base64")
        for record in after_records
    )
    if after_has_new_link:
        raise ValueError(f"movie {after.number}: store new extra pictures in the AMC catalog")


def _merge_changes(
    number: int,
    before: dict[str, Any],
    after: dict[str, Any],
    original: dict[str, Any],
    current: dict[str, Any],
    *,
    prefix: str = "",
) -> list[str]:
    changed = []
    for field in sorted(before.keys() | after.keys()):
        if before.get(field) == after.get(field) or current.get(field) == after.get(field):
            continue
        if current.get(field) != original.get(field):
            raise ValueError(f"movie {number}: {prefix}{field} changed since workspace creation")
        if field in after:
            current[field] = after[field]
        else:
            current.pop(field, None)
        changed.append(f"{prefix}{field}")
    return changed


def _custom_definitions(catalog: Catalog) -> object:
    native = catalog.metadata.get("native", {})
    return native.get("custom_fields") if isinstance(native, dict) else None


def preview_script_results(service: CatalogService, workspace: Path) -> list[ScriptResult]:
    """Merge changes from AMC into current movies without copying native projections."""
    job = json.loads((workspace / _JOB).read_text(encoding="utf-8"))
    if job["catalog"] != str(service.path.resolve()):
        raise ValueError("this script workspace was created for a different catalog")
    snapshot = load(workspace / _SNAPSHOT)
    before = load(workspace / _BASELINE, native_encoding=job["encoding"])
    after = load(workspace / _WORKING, native_encoding=job["encoding"])
    expected = {movie.number for movie in snapshot}
    if {movie.number for movie in before} != expected or {
        movie.number for movie in after
    } != expected:
        raise ValueError("script results must preserve movie numbers and selection membership")
    if before.metadata != after.metadata:
        raise ValueError(
            "script results changed catalog-level settings or custom-field definitions"
        )

    results = []
    for previous in before:
        number = previous.number
        updated = after.get(number)
        starting = snapshot.get(number).to_dict()
        candidate = service.catalog.get(number).to_dict()
        old_values, new_values = previous.to_dict(), updated.to_dict()
        old_extras, new_extras = old_values.pop("extras"), new_values.pop("extras")
        changed = _merge_changes(number, old_values, new_values, starting, candidate)
        _check_pictures(previous, updated)
        protected = {"native_movie_number"}
        if any(old_extras.get(key) != new_extras.get(key) for key in protected):
            raise ValueError(f"movie {number}: the original AMC record identifier changed")
        if old_extras.get(_CUSTOM) != new_extras.get(_CUSTOM):
            if _custom_definitions(service.catalog) != _custom_definitions(snapshot):
                raise ValueError("custom-field definitions changed since workspace creation")
        if old_extras.get(_RECORDS) != new_extras.get(_RECORDS):
            original_records = starting["extras"].get(_RECORDS, [])
            known = {
                "checked",
                "tag",
                "title",
                "category",
                "url",
                "description",
                "comments",
                "created_by",
                "picture_path",
                "picture_base64",
            }
            if starting["extras"].get("xml_movie_sections") or any(
                set(record) - known for record in original_records
            ):
                raise ValueError(f"movie {number}: supplementary records contain Python-only data")
        changed.extend(
            _merge_changes(
                number,
                old_extras,
                new_extras,
                starting["extras"],
                candidate["extras"],
                prefix="extras.",
            )
        )
        if changed:
            results.append(ScriptResult(Movie.from_dict(candidate), tuple(changed)))
    return results
