"""Catalog operations independent from the user interface and file format."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass

from . import identity
from .import_notes import ImportNote
from .model import Movie
from .text_order import natural_key
from .title_display import current_style, shown_title, sort_title

SEARCH_FIELDS: tuple[tuple[str, str | None], ...] = (
    ("All fields", None),
    ("Title", "title"),
    ("Original title", "original_title"),
    ("Translated title", "translated_title"),
    ("Director", "director"),
    ("Producer", "producer"),
    ("Actors", "actors"),
    ("Category", "category"),
    ("Country", "country"),
    ("Year", "year"),
    ("Description", "description"),
    ("Comments", "comments"),
    ("Borrower", "borrower"),
    ("URL", "url"),
    ("File Path", "file_path"),
)

DEFAULT_SEARCH_FIELDS = (
    "title",
    "original_title",
    "translated_title",
    "director",
    "producer",
    "actors",
    "country",
    "category",
    "description",
    "comments",
    "languages",
)


@dataclass(frozen=True)
class CatalogProperties:
    """Editable owner information shared by native and XML catalogs."""

    owner: str = ""
    mail: str = ""
    site: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if not isinstance(value, str):
                raise TypeError(f"catalog {name} must be a string")


class Catalog:
    def __init__(
        self, movies: Iterable[Movie] = (), *, metadata: dict[str, object] | None = None
    ) -> None:
        # Each movie has a fixed key, so that two movies can never replace each other here,
        # even when code outside gives them the same number.
        self._movies: dict[int, Movie] = {}
        self._keys: dict[int, int] = {}  # Keys by movie number. It can be out of date.
        loaded: list[Movie] = []
        self.metadata = _copy_metadata(metadata)
        # What a reader could not place. Only the review of an import shows it.
        self.notes: list[ImportNote] = []
        # Preserve add(..., renumber=False) semantics without rescanning all
        # previous rows on each load or history snapshot.
        used: set[int] = set()
        highest = 0
        for movie in movies:
            if movie.number <= 0 or movie.number in used:
                movie.number = highest + 1
            highest = max(highest, movie.number)
            used.add(movie.number)
            loaded.append(movie)
        self._hold(loaded)

        identity.validate_identities(self.metadata, used)

    def enable_identities(self) -> None:
        """Assign identifiers once. Existing catalogs remain unchanged by default."""
        if identity.KEY not in self.metadata:
            self.metadata[identity.KEY] = {
                "version": 1,
                "ids": {str(movie.number): identity.new_id() for movie in self},
                "merged": {},
            }

    def movie_id(self, number: int) -> str:
        ids, _ = identity.identity_maps(self.metadata)
        return ids[str(number)]

    def subset(self, movies: Iterable[Movie]) -> Catalog:
        selected = list(movies)
        keep = {m.number for m in selected}
        # Historical numbers can be reused. Filtering old events by today's
        # numbers could disclose another movie's borrower or archived data.
        omit = set()
        if any(movie.number not in keep for movie in self):
            from .loans import BORROWERS_KEY, METADATA_KEY

            omit = {
                BORROWERS_KEY,
                METADATA_KEY,
                "amc_python_duplicate_archive",
                "amc_python_merge_namespaces",
            }
        metadata = _copy_metadata({k: v for k, v in self.metadata.items() if k not in omit})
        if identity.KEY in metadata:
            for movie in self:
                if movie.number not in keep:
                    identity.forget(metadata, movie.number)
        return Catalog(selected, metadata=metadata)

    def __iter__(self) -> Iterator[Movie]:
        return iter(list(self._movies.values()))

    def __len__(self) -> int:
        return len(self._movies)

    @property
    def properties(self) -> CatalogProperties:
        """Read the owner fields from the same namespace as XML export."""
        for namespace in ("amc_xml", "native"):
            values = self.metadata.get(namespace)
            if isinstance(values, dict):
                return CatalogProperties(
                    owner=str(values.get("owner") or ""),
                    mail=str(values.get("mail") or ""),
                    site=str(values.get("site") or ""),
                    description=str(values.get("description") or ""),
                )
        return CatalogProperties()

    def set_properties(self, properties: CatalogProperties) -> None:
        """Update imported property namespaces while preserving other metadata."""
        values = asdict(properties)
        namespaces = [name for name in ("amc_xml", "native") if name in self.metadata]
        for name in namespaces or ["amc_xml"]:
            existing = self.metadata.get(name, {})
            if not isinstance(existing, dict):
                raise TypeError(f"catalog {name} metadata must be an object")
            self.metadata[name] = {**existing, **values}

    def _hold(self, movies: Iterable[Movie]) -> None:
        """Keep exactly these movies, in this order."""
        self._movies = dict(enumerate(movies))
        self._keys = {}

    def _key(self, number: int) -> int:
        """Return the key of the movie that has this number now."""
        key = self._keys.get(number, -1)
        if key not in self._movies or self._movies[key].number != number:
            keys: dict[int, int] = {}
            for position, movie in self._movies.items():
                keys.setdefault(movie.number, position)
            self._keys = keys
            if number not in keys:
                raise KeyError(f"movie {number} does not exist")
            key = keys[number]
        return key

    def add(self, movie: Movie, *, renumber: bool = True) -> Movie:
        return self.add_many([movie], renumber=renumber)[0]

    def add_many(self, movies: Iterable[Movie], *, renumber: bool = True) -> list[Movie]:
        """Add movies at the end. A movie without a free number gets the next one."""
        used = {movie.number for movie in self._movies.values()}
        highest = max(used, default=0)
        position = max(self._movies, default=-1)
        added = []
        for movie in movies:
            if renumber or movie.number <= 0 or movie.number in used:
                movie.number = highest + 1
            if identity.KEY in self.metadata:
                ids, _ = identity.identity_maps(self.metadata)
                ids[str(movie.number)] = identity.new_id()
            used.add(movie.number)
            highest = max(highest, movie.number)
            position += 1
            self._movies[position] = movie
            self._keys[movie.number] = position
            added.append(movie)
        return added

    def remove(self, number: int, *, merged_into: int | None = None) -> Movie:
        movie = self.get(number)
        if merged_into is not None:
            if merged_into == number:
                raise ValueError("Cannot merge a record into itself")
            self.get(merged_into)
        identity.forget(self.metadata, number, survivor=merged_into)
        del self._movies[self._key(number)]
        del self._keys[number]
        return movie

    def get(self, number: int) -> Movie:
        return self._movies[self._key(number)]

    def replace(self, number: int, movie: Movie) -> Movie:
        """Replace one movie while preserving its catalog number."""
        current = self.get(number)
        replacement = self._replacement(current, movie)
        self._movies[self._key(number)] = replacement
        return replacement

    def replace_each(self, movies: Mapping[int, Movie]) -> None:
        """Replace several movies in one pass, keeping their numbers and order."""
        if unknown := movies.keys() - {movie.number for movie in self}:
            raise KeyError(min(unknown))
        self._movies = {
            key: self._replacement(current, movies[current.number])
            if current.number in movies
            else current
            for key, current in self._movies.items()
        }

    def _replacement(self, current: Movie, movie: Movie) -> Movie:
        number = current.number
        replacement = Movie.from_dict(movie.to_dict())
        replacement.number = number
        if current.borrower != replacement.borrower:
            identity.activity(self.metadata, number).pop("due", None)
        sources = identity.activity(self.metadata, number).get("script_sources", {})
        for field, source in sources.items():
            if getattr(current, field, None) != getattr(replacement, field, None):
                source["edited"] = True
        return replacement

    def search(
        self,
        query: str,
        *,
        field: str | None = None,
        whole_field: bool = False,
        reverse: bool = False,
    ) -> list[Movie]:
        """Filter movies by *query*, matching upstream's own field-scoped
        search (`main.pas`'s `ActionFindFindnextExecute`) more closely than
        a single free-text box.

        *field*, when given, restricts matching to that one `Movie` field
        instead of `DEFAULT_SEARCH_FIELDS`; *whole_field* requires an exact
        (casefolded) match instead of a substring, matching upstream's
        "Whole field only" toggle; *reverse* returns movies that do *not*
        match instead of ones that do, matching its "Reverse results"
        toggle. An empty *query* matches every movie (or none, if
        *reverse*) regardless of the other options, matching how a blank
        search box is treated everywhere else in this port.
        """
        if field is not None and (field not in Movie.__dataclass_fields__ or field == "extras"):
            raise ValueError(f"unknown movie field: {field}")
        needle = query.strip().casefold()
        if not needle:
            return [] if reverse else list(self)
        fields = (field,) if field is not None else DEFAULT_SEARCH_FIELDS

        # People can also search for the title as it is shown, such as "Matrix, The".
        shown = "title" in fields and not current_style().standard

        def matches(movie: Movie) -> bool:
            # A title hit should not require folding a long description or comments.
            for key in fields:
                value = str(getattr(movie, key)).casefold()
                if needle == value if whole_field else needle in value:
                    return True
            if not shown:
                return False
            title = shown_title(movie).casefold()
            return needle == title if whole_field else needle in title

        return [movie for movie in self if matches(movie) != reverse]

    def sort(self, field: str = "title", *, reverse: bool = False) -> None:
        self._hold(sort_movies(self, field, reverse=reverse))

    def reorder(self, movies: Iterable[Movie]) -> None:
        """Put the movies in another order. The same movies must come back."""
        ordered = list(movies)
        if sorted(map(id, ordered)) != sorted(map(id, self)):
            raise ValueError("The new order must hold every movie once.")
        self._hold(ordered)

    def change_numbers(self, numbers: Mapping[int, int]) -> None:
        """Give movies new numbers in one step, so that two of them can swap."""
        final = {movie.number: numbers.get(movie.number, movie.number) for movie in self}
        unknown = numbers.keys() - final.keys()
        if unknown:
            raise KeyError(min(unknown))
        if any(type(number) is not int or number < 1 for number in numbers.values()):
            raise ValueError("movie numbers must be positive")
        if len(set(final.values())) != len(final):
            raise ValueError("Two movies would have the same number. Nothing was changed.")
        if identity.KEY in self.metadata:
            ids, _ = identity.identity_maps(self.metadata)
            renamed = {str(final[int(old)]): key for old, key in ids.items()}
            ids.clear()
            ids.update(renamed)
        for movie in self:
            movie.number = final[movie.number]
        self._keys = {}

    def renumber(self, start: int = 1) -> None:
        """Assign consecutive numbers while preserving the current order."""
        if start < 1:
            raise ValueError("starting number must be positive")
        if identity.KEY in self.metadata:
            ids, _ = identity.identity_maps(self.metadata)
            ordered = [ids[str(m.number)] for m in self]
            ids.clear()
            ids.update({str(i): key for i, key in enumerate(ordered, start=start)})
        for number, movie in enumerate(self, start=start):
            movie.number = number
        self._keys = {}

    def statistics(self) -> dict[str, int | float | None]:
        """Return useful aggregate values for the catalog."""
        ratings = [movie.rating for movie in self if movie.rating is not None]
        years = [movie.year for movie in self if movie.year is not None]
        return {
            "movies": len(self),
            "checked": sum(movie.checked for movie in self),
            "total_length": sum(movie.length or 0 for movie in self),
            "average_rating": sum(ratings) / len(ratings) if ratings else None,
            "earliest_year": min(years) if years else None,
            "latest_year": max(years) if years else None,
        }

    def duplicates(self) -> list[list[Movie]]:
        """Group movies with the same normalized title and year."""
        groups: dict[tuple[str, int | None], list[Movie]] = {}
        for movie in self:
            title = movie.display_title().strip().casefold()
            if title == "(untitled)":
                continue
            groups.setdefault((title, movie.year), []).append(movie)
        return [group for group in groups.values() if len(group) > 1]

    def replace_contents(self, incoming: Catalog) -> None:
        """Replace movies and metadata with isolated copies of another catalog."""
        candidate = Catalog(
            (Movie.from_dict(movie.to_dict()) for movie in incoming), metadata=incoming.metadata
        )
        self._hold(candidate)
        self.metadata = candidate.metadata

    def merge(
        self,
        movies: Iterable[Movie],
        *,
        collision: str = "renumber",
        metadata: str = "error",
    ) -> int:
        """Merge movies using explicit number-collision and metadata policies."""
        if collision not in {"error", "skip", "replace", "renumber"}:
            raise ValueError(f"unknown movie collision policy: {collision}")
        if metadata not in {"error", "keep", "replace", "namespace"}:
            raise ValueError(f"unknown metadata merge policy: {metadata}")
        merged_metadata = _copy_metadata(self.metadata)
        if isinstance(movies, Catalog):
            incoming = _copy_metadata(movies.metadata)
            # Imported records are copies. Never transplant an incoming number
            # index over existing identities, regardless of metadata policy.
            if incoming.pop(identity.KEY, None) is not None and identity.KEY not in merged_metadata:
                raise ValueError("Enable movie identities on the destination before importing IDs")
            conflicts = [
                key
                for key, value in incoming.items()
                if key in self.metadata and self.metadata[key] != value
            ]
            if conflicts and metadata == "error":
                raise ValueError(f"conflicting catalog metadata: {conflicts[0]}")
            if metadata == "namespace":
                namespaces = merged_metadata.get("amc_python_merge_namespaces", {})
                if not isinstance(namespaces, dict):
                    raise ValueError(
                        "catalog metadata amc_python_merge_namespaces must be an object"
                    )
                namespaces = _copy_metadata(namespaces)
                suffix = 1
                while f"import_{suffix}" in namespaces:
                    suffix += 1
                namespaces[f"import_{suffix}"] = incoming
                merged_metadata["amc_python_merge_namespaces"] = namespaces
            elif metadata == "replace":
                merged_metadata.update(incoming)
            else:
                merged_metadata = {**incoming, **merged_metadata}

        incoming_movies = [Movie.from_dict(movie.to_dict()) for movie in movies]
        result: list[Movie | None] = list(self)
        places: dict[int, list[int]] = {}
        for place, movie in enumerate(self):
            places.setdefault(movie.number, []).append(place)
        highest = max(places, default=0)
        count = 0
        for movie in incoming_movies:
            duplicate = movie.number > 0 and movie.number in places
            if duplicate and collision == "error":
                raise ValueError(f"duplicate movie number: {movie.number}")
            if duplicate and collision == "skip":
                continue
            if duplicate and collision == "replace":
                for place in places.pop(movie.number):
                    result[place] = None
            elif movie.number <= 0 or duplicate:
                movie.number = highest + 1
            if identity.KEY in merged_metadata and not (duplicate and collision == "replace"):
                ids, _ = identity.identity_maps(merged_metadata)
                ids[str(movie.number)] = identity.new_id()
            places.setdefault(movie.number, []).append(len(result))
            result.append(movie)
            highest = max(highest, movie.number)
            count += 1
        self._hold(movie for movie in result if movie is not None)
        self.metadata = merged_metadata
        return count


def sort_movies(
    movies: Iterable[Movie], field: str = "title", *, reverse: bool = False
) -> list[Movie]:
    """Return *movies* ordered by *field*, movies with no value for it last.

    Shared by `Catalog.sort` (in place) and export-time sorting (a fresh
    list, the source catalog untouched) so both use one validated ordering.
    """
    if field not in Movie.__dataclass_fields__ or field == "extras":
        raise ValueError(f"unknown movie field: {field}")

    style = current_style()

    present = []
    missing = []
    for item in movies:
        value = sort_title(item, style) if field == "title" else getattr(item, field)
        if value is None or (style.natural_sort and isinstance(value, str) and not value.strip()):
            missing.append(item)
            continue
        if isinstance(value, str):
            value = natural_key(value) if style.natural_sort else value.casefold()
        present.append((value, item))
    present.sort(key=lambda pair: pair[0], reverse=reverse)
    return [item for _, item in present] + missing


def _copy_metadata(metadata: dict[str, object] | None) -> dict[str, object]:
    """Validate JSON-compatible catalog metadata and return an isolated deep copy."""
    if metadata is None:
        return {}
    if not isinstance(metadata, dict):
        raise TypeError("catalog metadata must be an object")
    if any(not isinstance(key, str) for key in metadata):
        raise TypeError("catalog metadata keys must be strings")
    try:
        encoded = json.dumps(metadata, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise TypeError(f"catalog metadata must be JSON-compatible: {error}") from error
    return json.loads(encoded)
