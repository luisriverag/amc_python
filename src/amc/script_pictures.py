"""Store, copy or link the pictures that a script adds."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import TYPE_CHECKING

from .catalog import Catalog
from .identity import without_identities
from .model import Movie
from .picture_tools import STORAGE, PictureJob, PictureResult, PictureSettings, convert_pictures
from .script_runtime import ScriptSession
from .scripts import ScriptMergePreview
from .supplementary import supplementary_rows

if TYPE_CHECKING:
    from .application import CatalogService

# A script gives the picture itself, not a file. A link therefore needs a copy first.
SCRIPT_PICTURES = {
    "store": STORAGE["store"],
    "catalog_folder": STORAGE["catalog_folder"],
    "pictures_folder": STORAGE["pictures_folder"],
    "link": "Copy to the pictures folder and link with a full path",
}
_PICTURE = "native_picture_base64"
_RECORDS = "native_supplementary_records"


def new_pictures(
    before: Movie, after: Movie, origins: tuple[int | None, ...] = ()
) -> set[tuple[int, int | None]]:
    """Return the places of the stored pictures that *before* does not have."""
    found: set[tuple[int, int | None]] = set()
    data = after.extras.get(_PICTURE)
    if data and data != before.extras.get(_PICTURE):
        found.add((after.number, None))
    previous = before.extras.get(_RECORDS, [])
    records = after.extras.get(_RECORDS, [])
    # Each old image can account for only one Extra. Prefer exact origins when
    # available, especially if a replacement is identical to another actor's photo.
    known = Counter(record.get("picture_base64") for record in previous if isinstance(record, dict))
    for position, row in enumerate(supplementary_rows(after)):
        if row.fragment is not None:
            continue
        data = records[row.index].get("picture_base64")
        if not data:
            continue
        if origins:
            origin = origins[row.index]
            if origin is not None and data == previous[origin].get("picture_base64"):
                continue
        elif known[data]:
            known[data] -= 1
            continue
        found.add((after.number, position))
    return found


def apply_previews(
    service: CatalogService,
    previews: Sequence[ScriptMergePreview],
    storage: str = "store",
    *,
    settings: PictureSettings | None = None,
    extra_storage: str = "",
) -> PictureResult:
    """Save script changes as one undoable change, with new pictures in the chosen place.

    New picture files are removed again when the catalog cannot be saved.
    """
    settings = settings or PictureSettings()
    extra_storage = extra_storage or storage
    if storage not in SCRIPT_PICTURES or extra_storage not in SCRIPT_PICTURES:
        raise ValueError("Choose how to keep the pictures of the script.")
    movies = [preview.movie for preview in previews]

    def save(ready: Sequence[Movie]) -> None:
        changed = {movie.number: movie for movie in ready}
        service.apply_script_movies(
            [changed.get(movie.number, movie) for movie in movies],
            script_name=previews[0].script_name,
            source_hash=previews[0].source_hash,
            numbers=ScriptSession.new_numbers(previews),
        )

    # Stage each storage policy inside the preceding conversion callback. This
    # keeps every new file under rollback protection until the single catalog save.
    groups: dict[str, set[tuple[int, int | None]]] = {}
    for preview in previews:
        movie = preview.movie
        for number, position in new_pictures(
            service.catalog.get(movie.number), movie, preview.extra_origins
        ):
            destination = storage if position is None else extra_storage
            fit = settings.movies if position is None else settings.extras
            if destination != "store" or fit:
                groups.setdefault(destination, set()).add((number, position))
    metadata = without_identities(service.catalog.metadata)
    stages = list(groups.items())
    result = PictureResult()

    def stage(index: int, current: list[Movie]) -> None:
        if index == len(stages):
            save(current)
            return
        destination, places = stages[index]
        numbers = sorted({n for n, _ in places})
        only = frozenset(places)
        action = "pictures_folder" if destination == "link" else destination
        progressed = False

        def next_stage(changed: list[Movie]) -> None:
            nonlocal progressed
            progressed = True
            by_number = {m.number: m for m in changed}
            stage(index + 1, [by_number.get(m.number, m) for m in current])

        def copied(changed: list[Movie]) -> None:
            if destination == "link":
                convert_pictures(
                    Catalog(changed, metadata=metadata),
                    service.path,
                    [m.number for m in changed],
                    PictureJob("absolute", only=only),
                    next_stage,
                )
            if not progressed:
                next_stage(changed)

        batch = convert_pictures(
            Catalog(current, metadata=metadata),
            service.path,
            numbers,
            PictureJob(action, only=only, settings=settings),
            copied,
        )
        result.changed += batch.changed
        result.unchanged += batch.unchanged
        result.problems.extend(batch.problems)
        if not progressed:
            stage(index + 1, current)

    stage(0, movies)
    return result
