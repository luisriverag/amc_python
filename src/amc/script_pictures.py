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
) -> PictureResult:
    """Save script changes as one undoable change, with new pictures in the chosen place.

    New picture files are removed again when the catalog cannot be saved.
    """
    settings = settings or PictureSettings()
    if storage not in SCRIPT_PICTURES:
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

    places: set[tuple[int, int | None]] = set()
    if storage != "store" or settings.movies or settings.extras:
        for preview in previews:
            movie = preview.movie
            places |= new_pictures(service.catalog.get(movie.number), movie, preview.extra_origins)
    if not places:
        save([])
        return PictureResult()
    only = frozenset(places)
    metadata = without_identities(service.catalog.metadata)
    numbers = sorted({number for number, _position in places})
    copy = "pictures_folder" if storage == "link" else storage

    def link(copied: list[Movie]) -> None:
        if storage != "link":
            save(copied)
            return
        catalog = Catalog(copied, metadata=metadata)
        job = PictureJob("absolute", only=only)
        convert_pictures(catalog, service.path, [m.number for m in copied], job, save)

    catalog = Catalog(movies, metadata=metadata)
    # When no picture could be copied, link() is not called and the changes are still saved.
    saved = False

    def finish(copied: list[Movie]) -> None:
        nonlocal saved
        saved = True
        link(copied)

    result = convert_pictures(
        catalog, service.path, numbers, PictureJob(copy, only=only, settings=settings), finish
    )
    if not saved:
        save([])
    return result
