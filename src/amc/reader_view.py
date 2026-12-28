"""The catalog as people without editing rights see it.

Pages, searches, sorting, groups, statistics and exports all use this copy. A value that is not
in it cannot appear anywhere, and a search cannot find it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any, TypeVar

from .application import CatalogService
from .catalog import Catalog
from .loans import BORROWERS_KEY, METADATA_KEY
from .model import Movie
from .picture_access import public_link
from .supplementary import supplementary_rows

# Places of media files on the computer. The File Path field is part of the movie page.
PRIVATE_EXTRAS = frozenset({"media_path", "media_parts"})
_PUBLIC_METADATA = frozenset({BORROWERS_KEY, METADATA_KEY, "amc_python_field_order"})
_Result = TypeVar("_Result")
_RECORDS = "native_supplementary_records"


def public_movie(movie: Movie) -> Movie:
    """Return a movie without private values. Most movies stay the same object."""
    shown = movie
    if PRIVATE_EXTRAS & movie.extras.keys():
        extras = {key: item for key, item in movie.extras.items() if key not in PRIVATE_EXTRAS}
        shown = replace(shown, extras=extras)
    if (link := public_link(movie.picture)) != movie.picture:
        shown = replace(shown, picture=link)
    for row in supplementary_rows(shown):
        if (link := public_link(row.picture)) == row.picture:
            continue
        if row.fragment is not None:
            shown = row.update(shown, row.title, row.description, link)
            continue
        records = list(shown.extras[_RECORDS])
        records[row.index] = {**records[row.index], "picture_path": link}
        shown = replace(shown, extras={**shown.extras, _RECORDS: records})
    return shown


def public_catalog(catalog: Catalog) -> Catalog:
    metadata = {
        key: value
        for key, value in catalog.metadata.items()
        if not key.startswith("amc_python_") or key in _PUBLIC_METADATA
    }
    for name in ("native", "amc_xml"):
        properties = metadata.get(name)
        if isinstance(properties, dict) and properties.get("mail"):
            metadata[name] = {**properties, "mail": ""}
    return Catalog(map(public_movie, catalog), metadata=metadata)


class ReaderView(CatalogService):
    """A catalog that can be read, but not saved."""

    def __init__(self, service: CatalogService) -> None:
        self.path = service.path
        self.catalog = public_catalog(service.catalog)
        self.full_catalog = service.catalog
        self.dirty = False
        self.history_limit = 1
        self._revision = service.file_revision
        self._undo = []
        self._redo = []
        self.backup_limit = 0
        self.picture_job = None
        self.picture_folders = service.picture_folders

    @property
    def is_writable(self) -> bool:
        return False

    def _persist(
        self, mutation: Callable[[Catalog], _Result], *, log_loans: bool = False
    ) -> _Result:
        raise ValueError("Sign in as an editor to change the catalog.")

    def _write(self, catalog: Catalog) -> Catalog:
        raise ValueError("Sign in as an editor to change the catalog.")


def stored_movie(service: CatalogService, movie: Movie) -> Movie:
    """Return the movie with its real picture links, which only the server uses."""
    return service.full_catalog.get(movie.number) if isinstance(service, ReaderView) else movie


def with_private_values(data: dict[str, Any], current: Movie) -> None:
    """Keep what a program could not see, when it sends back a movie that it read as a guest."""
    shown = public_movie(current)
    if data["picture"] == shown.picture:
        data["picture"] = current.picture
    if data["extras"] == shown.extras:
        data["extras"] = current.extras
    else:
        kept = {key: current.extras[key] for key in PRIVATE_EXTRAS & current.extras.keys()}
        data["extras"] = {**kept, **data["extras"]}
