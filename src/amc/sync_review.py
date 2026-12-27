"""Compare two copies of a catalog with the copy that both come from."""

from __future__ import annotations

import filecmp
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from operator import attrgetter
from pathlib import Path
from typing import Any

from .application import CatalogService
from .identity import KEY
from .import_notes import ImportNote, note, short
from .loans import METADATA_KEY, history
from .model import Movie
from .presentation import FolderNames, linked_picture_path
from .sync_records import (
    ARCHIVE,
    DISMISSED,
    SET_SETTINGS,
    Definition,
    ExtraRecord,
    Picture,
    Side,
    describe,
    field_caption,
    history_key,
)
from .write_guard import revision

# The kinds of rows, with their names for the command line.
STATUSES = {
    "Conflict": "conflict",
    "Deletion conflict": "deletion-conflict",
    "Local": "local",
    "Incoming": "incoming",
    "Combine": "combine",
    "New locally": "new-local",
    "New in incoming": "new-incoming",
    "Deleted locally": "deleted-local",
    "Deleted in incoming": "deleted-incoming",
}
CHOICES = ("Local", "Incoming", "Both", "Keep", "Delete", "Copy")
_OPTIONS: dict[str, tuple[str, ...]] = {
    "Local": ("Local",),
    "Incoming": ("Incoming",),
    "Conflict": ("Local", "Incoming"),
    "Combine": ("Both",),
    "New locally": ("Copy",),
    "New in incoming": ("Copy",),
    "Deleted locally": ("Delete", "Keep"),
    "Deleted in incoming": ("Delete", "Keep"),
    "Deletion conflict": ("Keep", "Delete"),
}
# Values that are lists. Changes of both copies fit together.
_LISTS = {"views", *SET_SETTINGS}
_SUGGESTION_LIMIT = 9
_ALIASES = attrgetter(
    *(name for name in Movie.__dataclass_fields__ if name not in {"number", "extras"})
)


@dataclass(frozen=True)
class Change:
    """One value of a movie that differs from the common copy."""

    field: str
    base: Any
    value: Any


@dataclass(frozen=True)
class Difference:
    """One row of the review. *key* stays the same when the catalogs are compared again."""

    status: str
    left: int | None
    right: int | None
    field: str
    base: Any
    current: Any
    incoming: Any
    key: str = ""
    title: str = ""
    options: tuple[str, ...] = ()
    changes: tuple[Change, ...] = ()
    borrower: str = ""
    # Movies with a value, for a custom field that only one of the copies has.
    values: int = 0

    @property
    def suggested(self) -> str:
        """Return the choice that follows a change made in one copy only."""
        if self.status in {"Conflict", "Deletion conflict"} or not self.options:
            return ""
        # A deleted custom field can also come back, so the first option may be the other one.
        return self.status if self.status in self.options else self.options[0]


@dataclass(frozen=True)
class Pair:
    """Three records of one movie that have different IDs. *base* can be missing."""

    base: str | None
    left: str
    right: str

    @property
    def key(self) -> str:
        return self.base or self.left


@dataclass(frozen=True)
class Suggestion:
    base: int | None
    left: int
    right: int
    reason: str


def merged_items(base: Iterable, left: Iterable, right: Iterable) -> list:
    """Combine the additions and removals of two lists with one origin."""
    old, ours, theirs = list(base), list(left), list(right)
    result = [item for item in ours if item in theirs or item not in old]
    return result + [item for item in theirs if item not in ours and item not in old]


def merged_views(base: Iterable[str], left: Iterable[str], right: Iterable[str]) -> list[str]:
    """Combine viewing dates. The same date in both copies counts once."""
    old, ours, theirs = Counter(base), Counter(left), Counter(right)
    found = []
    for day in sorted({*old, *ours, *theirs}):
        counts = [n[day] for n in (ours, theirs) if n[day] != old[day]]
        found += [day] * (max(counts) if counts else old[day])
    return found


class Comparison:
    """The review of two copies and their common copy. It never writes a file."""

    def __init__(
        self,
        current: CatalogService,
        source: Path,
        ancestor: Path,
        *,
        allow_manual: bool = False,
        keep_links: bool = False,
    ):
        self.keep_links = keep_links
        self.left = current
        self.right = CatalogService(source)
        self.base = CatalogService(ancestor)
        self.services = (self.left, self.right, self.base)
        paths = [s.path for s in self.services]
        if any(
            not p.is_file() or p.is_symlink() or p.suffix.lower() not in {".json", ".amc"}
            for p in paths
        ) or any(p.samefile(q) for i, p in enumerate(paths) for q in paths[:i]):
            raise ValueError("Choose three distinct working files.")
        for service in (self.left, self.right):
            if not service.is_writable:
                raise ValueError(
                    f"{service.path.name} is an older AMC file and is read-only. Save a copy first."
                )
        if any(s.dirty or KEY not in s.catalog.metadata for s in self.services):
            raise ValueError(
                "Use saved copies with persistent IDs enabled before branching. "
                "Prepare the copies for sync first."
            )
        self.revisions = tuple(s.file_revision for s in self.services)
        self.sides = left, right, base = tuple(Side(s.path, s.catalog) for s in self.services)
        mixed = len({side.native for side in self.sides}) > 1
        for side in self.sides:
            side.mixed = mixed
        if left.path.name == right.path.name:
            for side in (left, right):
                folder = side.path.resolve().parent.name
                side.label = f"{folder}/{side.path.name}" if folder else str(side.path)
        self._names: dict[Path, FolderNames] = {}
        self._shared_base = bool(left.movies.keys() & right.movies.keys() & base.movies.keys())
        if not self._shared_base and not allow_manual:
            raise ValueError("No shared IDs. Check the common base or review matches manually.")
        self._pairs: list[Pair] = []
        self._found: dict[str, list[Difference]] = {}
        # Values that one of the files cannot hold, and values of a missing custom field.
        self._not_held: dict[str, Counter[str]] = {}
        self._orphans: dict[str, Counter[str]] = {}
        self.compare()

    # Rows

    def compare(self, keys: Iterable[str] | None = None) -> None:
        """Make the rows, or make only those of some movies again."""
        left, right, base = self.sides
        paired = {pair.key: pair for pair in self._pairs}
        hidden = {movie_id for pair in self._pairs for movie_id in (pair.left, pair.right)}
        hidden -= paired.keys()
        every = dict.fromkeys((*base.movies, *left.movies, *right.movies))
        for key in every if keys is None else keys:
            for counts in (self._found, self._not_held, self._orphans):
                counts.pop(key, None)
            if key in hidden or not (key in every or key in paired):
                continue
            pair = paired.get(key, Pair(key, key, key))
            if rows := self._movie_rows(key, pair):
                self._found[key] = rows
        order = [*every, *(key for key in paired if key not in every)]
        self.rows = [row for key in order for row in self._found.get(key, ())]
        self.rows += self._setting_rows()
        self._by_key = {row.key: index for index, row in enumerate(self.rows)}

    @property
    def open_rows(self) -> list[Difference]:
        """Return the rows that still need a choice. The copies agree on the other ones."""
        return [row for row in self.rows if row.status != "Identical"]

    def row(self, key: str) -> Difference:
        return self.rows[self._by_key[key]]

    def _movie_rows(self, key: str, pair: Pair) -> list[Difference]:
        left, right, base = self.sides
        a, b = left.movies.get(pair.left), right.movies.get(pair.right)
        c = base.movies.get(pair.base) if pair.base else None
        if a is None and b is None:
            return []
        if a is None or b is None:
            return [self._single_row(key, a, b, c)]
        title = a.display_title()
        rows = []
        if pair.left != pair.right:
            rows.append(
                Difference(
                    *("Combine", a.number, b.number, "movie_id", pair.base, pair.left, pair.right),
                    key=f"{key}/movie_id",
                    title=title,
                    options=("Both",),
                )
            )
        same_raw = _same_movie(a, b) and left.activity.get(pair.left) == right.activity.get(
            pair.right
        )
        if same_raw and c is not None and _same_movie(a, c):
            if left.activity.get(pair.left) == base.activity.get(key):
                return rows
        x, y = left.record(a, pair.left), right.record(b, pair.right)
        old = base.record(c, pair.base or "") if c is not None else {}
        for field in dict.fromkeys((*old, *x, *y)):
            values = old.get(field), x.get(field), y.get(field)
            if values[0] == values[1] == values[2]:
                continue
            if not (left.holds(field) and right.holds(field)):
                if values[1] != values[2]:
                    self._not_held.setdefault(key, Counter())[field] += 1
                continue
            if field.startswith("custom:"):
                tag = field.removeprefix("custom:")
                if (tag in left.definitions) != (tag in right.definitions):
                    self._orphans.setdefault(key, Counter())[tag] += 1
                    continue
            status = self._status(field, *values, known=c is not None and base.holds(field))
            if status:
                rows.append(
                    self._row(status, field, *values, key=key, title=title, left=a, right=b)
                )
        return rows

    def _status(self, field: str, old: Any, x: Any, y: Any, *, known: bool) -> str:
        left, right, base = self.sides
        if self.same(x, left, y, right):
            return "Identical" if known and not self.same(x, left, old, base) else ""
        if known and self.same(x, left, old, base):
            return "Incoming"
        if known and self.same(y, right, old, base):
            return "Local"
        return "Combine" if field in _LISTS else "Conflict"

    def _row(
        self,
        status: str,
        field: str,
        old: Any,
        x: Any,
        y: Any,
        *,
        key: str = "catalog",
        title: str = "",
        left: Movie | None = None,
        right: Movie | None = None,
        options: tuple[str, ...] = (),
        values: int = 0,
    ) -> Difference:
        options = options or _OPTIONS.get(status, ())
        if field == "extras" and status == "Conflict":
            options = (*options, "Both")
        return Difference(
            status,
            left.number if left else None,
            right.number if right else None,
            field,
            old,
            x,
            y,
            key=f"{key}/{field}",
            title=title,
            options=options,
            values=values,
        )

    def _single_row(
        self, key: str, a: Movie | None, b: Movie | None, c: Movie | None
    ) -> Difference:
        """Describe a movie that only one of the copies has."""
        side, other, movie = (
            (self.sides[0], self.sides[1], a) if a else (self.sides[1], self.sides[0], b)
        )
        assert movie is not None
        merged = other.movies.get(other.aliases.get(key, ""))
        changes: tuple[Change, ...] = ()
        if c is None and merged is None:
            status = "New locally" if a else "New in incoming"
        else:
            status = "Deletion conflict"
            if c is not None:
                changes = self._changes(key, side, movie, c)
                if not changes and not movie.borrower and self._shared_base:
                    status = "Deleted in incoming" if a else "Deleted locally"
        gone = f"→ #{merged.number} {merged.display_title()}" if merged else "—"
        title = movie.display_title()
        return Difference(
            status,
            a.number if a else None,
            b.number if b else None,
            "Movie",
            c.display_title() if c else "—",
            title if a else gone,
            title if b else gone,
            key=f"{key}/Movie",
            title=title,
            options=_OPTIONS[status],
            changes=changes,
            borrower=movie.borrower,
        )

    def _changes(self, key: str, side: Side, movie: Movie, old: Movie) -> tuple[Change, ...]:
        base = self.sides[2]
        now, before = side.record(movie, key), base.record(old, key)
        found = [
            Change(field, before.get(field), now.get(field))
            for field in dict.fromkeys((*before, *now))
            if side.holds(field)
            and base.holds(field)
            and not self.same(now.get(field), side, before.get(field), base)
        ]
        merged = [
            sum(target == key for target in catalog.aliases.values()) for catalog in (base, side)
        ]
        if merged[1] > merged[0]:
            found.append(Change("merged_ids", merged[0], merged[1]))
        return tuple(found)

    def same(self, x: Any, here: Side, y: Any, there: Side) -> bool:
        """Compare two values. Two links are the same when their files have the same content."""
        if x == y:
            return True
        if isinstance(x, Picture) and isinstance(y, Picture):
            if x.data or y.data or not x.link or not y.link:
                return False
            files = self.picture_file(x, here), self.picture_file(y, there)
            if files[0] is None or files[1] is None:
                return False
            try:
                return filecmp.cmp(files[0], files[1], shallow=False)
            except OSError:
                return False
        if (
            isinstance(x, tuple)
            and isinstance(y, tuple)
            and len(x) == len(y)
            and x
            and all(isinstance(item, ExtraRecord) for item in (*x, *y))
        ):
            return all(
                replace(p, picture=None) == replace(q, picture=None)
                and self.same(p.picture, here, q.picture, there)
                for p, q in zip(x, y)
            )
        return False

    def picture_file(self, picture: Picture, side: Side) -> Path | None:
        if self.keep_links:
            return None
        return linked_picture_path(
            picture.link, side.path, self._names.setdefault(side.path, FolderNames())
        )

    # Values of the whole catalog

    def _setting_rows(self) -> list[Difference]:
        left, right, base = self.sides
        found = [side.settings() for side in self.sides]
        rows = []
        for field in dict.fromkeys((*found[2], *found[0], *found[1])):
            x, y, old = (values.get(field) for values in found)
            if x == y == old:
                continue
            if field.startswith("field:"):
                rows.append(self._field_row(field, old, x, y))
                continue
            status = self._status(field, old, x, y, known=True)
            rows.append(self._row(status, field, old, x, y))
        rows += self._history_rows()
        kept: dict[str, tuple[int, int]] = {}
        archives: list[Any] = [side.metadata.get(ARCHIVE) or [] for side in self.sides[:2]]
        if all(isinstance(archive, list) for archive in archives):
            kept["archive"] = (
                sum(item not in archives[1] for item in archives[0]),
                sum(item not in archives[0] for item in archives[1]),
            )
        kept["merged_ids"] = len(self.new_aliases(left, right)), len(self.new_aliases(right, left))
        for field, (ours, theirs) in kept.items():
            if ours or theirs:
                status = "Combine" if ours and theirs else "Local" if ours else "Incoming"
                rows.append(self._row(status, field, None, f"+{ours}", f"+{theirs}"))
        return rows

    def _field_row(
        self, field: str, old: Definition | None, x: Definition | None, y: Definition | None
    ) -> Difference:
        """Compare the settings of a custom field. A deleted field takes its values along."""
        tag = field.removeprefix("field:")
        values = sum(counts[tag] for counts in self._orphans.values())
        status = self._status(field, old, x, y, known=True)
        options: tuple[str, ...] = ()
        if old and x and y and status == "Conflict":
            plain = {replace(item, choices=()) for item in (old, x, y)}
            if len(plain) == 1:
                status = "Combine"
        elif old and (x is None) != (y is None):
            # Either delete the field in both copies, or put it back.
            options = ("Local", "Incoming")
        return self._row(status, field, old, x, y, options=options, values=values)

    def _history_rows(self) -> list[Difference]:
        try:
            events = [[item.to_dict() for item in history(side.catalog)] for side in self.sides[:2]]
        except (TypeError, ValueError):
            if self.left.catalog.metadata.get(METADATA_KEY) != self.right.catalog.metadata.get(
                METADATA_KEY
            ):
                self._bad_history = True
            return []
        ours, theirs = (len(new_events(events[i], events[1 - i])) for i in (0, 1))
        if not (ours or theirs):
            return []
        status = "Combine" if ours and theirs else "Local" if ours else "Incoming"
        return [self._row(status, "loan_history", None, f"+{ours}", f"+{theirs}")]

    _bad_history = False

    def new_aliases(self, source: Side, target: Side) -> dict[str, str]:
        """Return the earlier IDs that *target* can take over for movies that it has."""
        return {
            old: new
            for old, new in source.aliases.items()
            if new in target.movies and old not in target.movies and old not in target.aliases
        }

    # Pairs

    def _unmatched(self) -> tuple[dict[str, Movie], dict[str, Movie]]:
        left, right, _ = self.sides
        used = {movie_id for pair in self._pairs for movie_id in (pair.left, pair.right)}
        return (
            {k: m for k, m in left.movies.items() if k not in right.movies and k not in used},
            {k: m for k, m in right.movies.items() if k not in left.movies and k not in used},
        )

    @property
    def can_pair(self) -> bool:
        return all(self._unmatched())

    def unmatched(self) -> tuple[list[Movie], list[Movie]]:
        """Return the movies that can be paired by hand, for each copy."""
        ours, theirs = self._unmatched()
        return list(ours.values()), list(theirs.values())

    def common_records(self) -> list[Movie]:
        """Return the movies of the common copy that neither copy has by its ID."""
        left, right, base = self.sides
        used = {pair.base for pair in self._pairs}
        return [
            movie
            for key, movie in base.movies.items()
            if key not in left.movies and key not in right.movies and key not in used
        ]

    def common_number(self, local: int, incoming: int) -> int | None:
        """Return the common record that one of two movies already belongs to."""
        left, right, base = self.sides
        for movie_id in (left.ids[str(local)], right.ids[str(incoming)]):
            if movie_id in base.movies:
                return base.movies[movie_id].number
        return None

    @property
    def pairs(self) -> list[tuple[int | None, int, int]]:
        """Return the pairs of this review as movie numbers."""
        left, right, base = self.sides
        return [
            (
                base.movies[pair.base].number if pair.base else None,
                left.movies[pair.left].number,
                right.movies[pair.right].number,
            )
            for pair in self._pairs
        ]

    @property
    def id_pairs(self) -> tuple[Pair, ...]:
        return tuple(self._pairs)

    def pair_movies(self, base_number: int | None, local_number: int, incoming_number: int) -> None:
        """Compare two records as one movie. Their IDs change only if the person chooses so."""
        self.pair_many([(base_number, local_number, incoming_number)])

    def pair_many(self, numbers: Iterable[tuple[int | None, int, int]]) -> None:
        """Make several pairs, or none when one of them is not possible."""
        self.check()
        before = list(self._pairs)
        try:
            for base, local, incoming in numbers:
                self._pairs.append(self._checked_pair(base, local, incoming))
        except (KeyError, ValueError):
            self._pairs = before
            raise
        self._pairs_changed(self._pairs[len(before) :])

    def _pairs_changed(self, pairs: Iterable[Pair]) -> None:
        keys = {key for pair in pairs for key in (pair.key, pair.left, pair.right)}
        self.compare(sorted(keys))

    def _checked_pair(self, base_number: int | None, local: int, incoming: int) -> Pair:
        left, right, base = self.sides
        for side, number in ((left, local), (right, incoming), (base, base_number)):
            if number is not None and str(number) not in side.ids:
                raise ValueError(f"Movie {number} is not in {side.name()}.")
        left_id, right_id = left.catalog.movie_id(local), right.catalog.movie_id(incoming)
        base_id = None if base_number is None else base.catalog.movie_id(base_number)
        for pair in self._pairs:
            if left_id == pair.left or right_id == pair.right or (base_id and base_id == pair.base):
                raise ValueError("A movie is already in a manual pair.")
        if left_id == right_id and base_id in (None, left_id):
            raise ValueError("These movies already match by persistent ID.")
        for movie_id, other_id, side, opposite in (
            (left_id, right_id, left, right),
            (right_id, left_id, right, left),
        ):
            if movie_id == base_id:
                continue
            if (
                (base_id is not None and base_id in side.movies)
                or movie_id in base.movies
                or movie_id in opposite.movies
                or opposite.aliases.get(movie_id, other_id) != other_id
                or (base_id is not None and side.aliases.get(base_id, movie_id) != movie_id)
            ):
                raise ValueError("Manual pairing cannot override a known movie identity.")
        return Pair(base_id, left_id, right_id)

    def unpair(self, local_number: int) -> None:
        """Take a pair apart again."""
        left_id = self.left.catalog.movie_id(local_number)
        removed = [pair for pair in self._pairs if pair.left == left_id]
        if not removed:
            raise ValueError("This movie is not in a manual pair.")
        self._pairs = [pair for pair in self._pairs if pair.left != left_id]
        self._pairs_changed(removed)

    def keep_pairs(self, other: Comparison) -> None:
        """Use the pairs of an earlier review, as far as the movies still need one."""
        left, right, _ = self.sides
        self._pairs = [
            pair
            for pair in other._pairs
            if pair.left in left.movies
            and pair.right in right.movies
            and pair.left not in right.movies
            and pair.right not in left.movies
        ]
        if self._pairs:
            self.compare()

    def suggestions(self) -> list[Suggestion]:
        """Find records that are probably the same movie. Nothing is paired here."""
        ours, theirs = self._unmatched()
        left, right, base = self.sides
        spare = {
            key: movie
            for key, movie in base.movies.items()
            if key not in left.movies and key not in right.movies
        }
        found: dict[tuple[str, str], Suggestion] = {}

        def add(a: str, b: str, reason: str) -> None:
            if (a, b) in found:
                return
            known = [key for key in (a, b) if key in base.movies]
            for alias, target in (*left.aliases.items(), *right.aliases.items()):
                if target in (a, b) and alias in spare:
                    known = known or [alias]
            if not known:
                for test in _LIKENESS:
                    key = test[1](ours[a])
                    alike = [k for k, m in spare.items() if key and test[1](m) == key]
                    if len(alike) == 1:
                        known = alike
                        break
            old = base.movies[known[0]].number if known else None
            try:
                self._checked_pair(old, ours[a].number, theirs[b].number)
            except ValueError:
                return
            found[a, b] = Suggestion(old, ours[a].number, theirs[b].number, reason)

        for old in left.aliases.keys() | right.aliases.keys():
            a = left.aliases.get(old, old)
            b = right.aliases.get(old, old)
            if a in ours and b in theirs:
                add(a, b, "The same earlier movie")
        for reason, name in _LIKENESS:
            groups: dict[object, tuple[list[str], list[str]]] = {}
            for index, movies in enumerate((ours, theirs)):
                for key, movie in movies.items():
                    if value := name(movie):
                        groups.setdefault(value, ([], []))[index].append(key)
            for first, second in groups.values():
                if len(first) * len(second) <= _SUGGESTION_LIMIT:
                    for a in first:
                        for b in second:
                            add(a, b, reason)
        return list(found.values())

    # Checks and texts

    def check(self) -> None:
        """Refuse to go on when a file is no longer the one that was compared."""
        for service, expected in zip(self.services, self.revisions, strict=True):
            if (
                service.dirty
                or service.file_revision != expected
                or revision(service.path) != expected
            ):
                raise ValueError(f"Catalog changed. Compare again. {service.path}")

    def counts(self) -> dict[str, int]:
        """Count the open rows of each kind."""
        found = Counter(row.status for row in self.open_rows)
        return {status: found[status] for status in STATUSES if found[status]}

    def caption(self, field: str) -> ImportNote:
        return field_caption(field, self.sides)

    def notes(self) -> list[ImportNote]:
        """Say what this review does not compare, and what one of the files cannot hold."""
        left, right, _ = self.sides
        result = []
        held = Counter[str]()
        movies = 0
        for counts in self._not_held.values():
            held.update(counts)
            movies += 1
        if held:
            names = [str(self.caption(field)) for field, _ in held.most_common(5)]
            result.append(
                note(
                    "An AMC file has no place for some values of {count} movie(s): {names}. "
                    "They stay in the other catalog.",
                    count=movies,
                    names=", ".join(names) + ("…" if len(held) > 5 else ""),
                )
            )
        for side in (left, right):
            if side.unread:
                result.append(
                    note(
                        "These custom fields of {file} cannot be read, so they are not compared: "
                        "{names}",
                        file=side.name(),
                        names=", ".join(side.unread),
                    )
                )
        if self._bad_history:
            result.append(note("The loan history cannot be read, so it is not compared."))
        numbers = sum(
            movie.number != right.movies[key].number
            for key, movie in left.movies.items()
            if key in right.movies
        )
        result.append(
            note(
                "Movie numbers and the order of the movies are not compared. "
                "{count} movie(s) have another number in the other copy.",
                count=numbers,
            )
        )
        result.append(
            note(
                "Pictures and media files on disk are not opened when both copies have the same "
                "link. A picture that you replaced under the same name does not show."
            )
        )
        layout = [_layout(side) for side in (left, right)]
        result.append(
            note(
                "The table columns and the places of custom fields differ. Each copy keeps its own."
                if layout[0] != layout[1]
                else "The table columns and the places of custom fields are the same."
            )
        )
        dismissed = [side.metadata.get(DISMISSED) or [] for side in (left, right)]
        if dismissed[0] != dismissed[1]:
            result.append(
                note("Duplicate groups that you dismissed differ. Each copy keeps its own list.")
            )
        result.append(
            note(
                "The script that filled a field is not compared. It is copied with the value of "
                "the field."
            )
        )
        return result

    def choices(
        self,
        kinds: Mapping[str, str] | None = None,
        movies: Iterable[tuple[int, int | None, str, str]] = (),
        *,
        one_sided: bool = False,
    ) -> dict[str, str]:
        """Turn rules into choices by row. Later and closer rules win.

        *kinds* has a choice for each status. *movies* has the copy (0 or 1), the movie
        number, the field or an empty text, and the choice.
        """
        result: dict[str, str] = {}
        rows = self.open_rows
        for row in rows:
            choice = (kinds or {}).get(row.status, row.suggested if one_sided else "")
            if not choice:
                continue
            if choice not in row.options:
                if kinds and row.status in kinds and choice not in _every_option(row.status):
                    raise ValueError(
                        f"{STATUSES[row.status]} rows cannot use the choice {choice.casefold()!r}."
                    )
                continue
            if choice == "Delete" and row.borrower:
                continue  # A movie on loan needs a choice of its own.
            result[row.key] = choice
        for side, number, field, choice in movies:
            matches = [
                row
                for row in rows
                if (row.left if side == 0 else row.right) == number
                and (not field or row.field.casefold() == field.casefold())
            ]
            fitting = [row for row in matches if choice in row.options]
            if not fitting:
                raise ValueError(f"Movie {number} has no difference with this choice.")
            result.update((row.key, choice) for row in fitting)
        return result


def _every_option(status: str) -> tuple[str, ...]:
    # The settings of a custom field can go either way, and Extras can be combined.
    more = ("Local", "Incoming", "Both") if status in {"Local", "Incoming", "Conflict"} else ()
    return (*_OPTIONS[status], *more)


def new_events(events: list[dict], known: list[dict]) -> list[dict]:
    """Return the loan events that the other history does not have."""
    left = Counter(map(history_key, known))
    found = []
    for event in events:
        key = history_key(event)
        if left[key]:
            left[key] -= 1
        else:
            found.append(event)
    return found


def _same_movie(a: Movie, b: Movie) -> bool:
    if _ALIASES(a) != _ALIASES(b):
        return False
    if a.extras == b.extras:
        return True
    first, second = (
        {key: value for key, value in movie.extras.items() if key != "native_movie_number"}
        for movie in (a, b)
    )
    return first == second


def _layout(side: Side) -> list[object]:
    found: list[object] = [list(side.definitions)]
    for name in ("native", "amc_xml"):
        section = side.metadata.get(name)
        if isinstance(section, dict):
            found.append(
                {
                    key: value
                    for key, value in section.items()
                    if value
                    and key
                    not in {"version", "custom_fields", "owner", "mail", "site", "description"}
                }
            )
            fields = section.get("custom_fields")
            found += [
                str(item.get("gui_properties") or "")
                for item in (fields if isinstance(fields, list) else ())
                if isinstance(item, dict)
            ]
    return found


def _plain_title(movie: Movie) -> object:
    text = unicodedata.normalize("NFKD", movie.display_title()).casefold()
    words = re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c)))
    return (" ".join(words), movie.year) if words and movie.display_title() != "(untitled)" else ""


def _plain_address(movie: Movie) -> object:
    text = re.sub(r"^https?://(www\.|m\.)?", "", movie.url.strip().casefold())
    return re.sub(r"[/#?]+$", "", text)


_LIKENESS: tuple[tuple[str, Callable[[Movie], object]], ...] = (
    ("The same web address", _plain_address),
    ("The same title and year", _plain_title),
)


def shown_changes(row: Difference, sides: tuple[Side, ...]) -> list[str]:
    """List what changed in a movie that the other copy deleted, one line for each value."""
    return [
        f"{field_caption(change.field, sides)}: "
        f"{short(describe(change.base)) or '—'} → {short(describe(change.value)) or '—'}"
        for change in row.changes
    ]
