"""Review three copies with persistent movie IDs and synchronize selected fields."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .application import CatalogService
from .identity import KEY, activity, identity_maps
from .maintenance import PROTECTED, apply_differences, fingerprint, verified_backup
from .native import replace_and_sync_directory
from .storage import copy_catalog, save_working_catalog
from .write_guard import revision, writing


@dataclass(frozen=True)
class Difference:
    status: str
    left: int | None
    right: int | None
    field: str
    base: object
    current: object
    incoming: object


class SyncReview:
    def __init__(
        self, current: CatalogService, source: Path, ancestor: Path, *, allow_manual: bool = False
    ):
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
        if any(s.dirty or KEY not in s.catalog.metadata for s in self.services):
            raise ValueError("Use saved copies with persistent IDs enabled before branching.")
        self.revisions = tuple(s.file_revision for s in self.services)
        self._catalogs = tuple(
            {s.catalog.movie_id(m.number): m for m in s.catalog} for s in self.services
        )
        left, right, base = self._catalogs
        self._shared_base = bool(left.keys() & right.keys() & base.keys())
        if not self._shared_base and not allow_manual:
            raise ValueError("No shared IDs. Check the common base or review matches manually.")
        self._pairs: dict[str, tuple[str, str]] = {}
        self.rows = self._compare()

    @property
    def can_pair(self) -> bool:
        left, right, base = self._catalogs
        return bool(
            base.keys() - (left.keys() & right.keys()) - self._pairs.keys()
            and ((left.keys() | right.keys()) - base.keys())
        )

    def pair_movies(self, base_number: int, local_number: int, incoming_number: int) -> None:
        """Associate three known copies for this review without changing their IDs."""
        self.check()
        left_id = self.left.catalog.movie_id(local_number)
        right_id = self.right.catalog.movie_id(incoming_number)
        base_id = self.base.catalog.movie_id(base_number)
        left, right, base = self._catalogs
        if base_id in self._pairs or any(
            movie_id == used
            for ids in self._pairs.values()
            for movie_id, used in zip((left_id, right_id), ids, strict=True)
        ):
            raise ValueError("A movie is already in a manual pair.")
        for movie_id, other_id, side, opposite, service in (
            (left_id, right_id, left, right, self.left),
            (right_id, left_id, right, left, self.right),
        ):
            if movie_id != base_id and (
                base_id in side
                or movie_id in base
                or (movie_id in opposite and movie_id != other_id)
                or base_id in identity_maps(service.catalog.metadata)[1]
            ):
                raise ValueError("Manual pairing cannot override a known movie identity.")
        if left_id == right_id == base_id:
            raise ValueError("These movies already match by persistent ID.")
        self._pairs[base_id] = (left_id, right_id)
        self.rows = self._compare()

    def _compare(self) -> list[Difference]:
        left, right, base = self._catalogs
        left, right = left.copy(), right.copy()
        for base_id, (left_id, right_id) in self._pairs.items():
            left[base_id] = left.pop(left_id)
            right[base_id] = right.pop(right_id)
        rows: list[Difference] = []
        local_aliases, incoming_aliases, base_aliases = (
            identity_maps(service.catalog.metadata)[1] for service in self.services
        )
        for key in dict.fromkeys((*base, *left, *right)):
            a, b, c = left.get(key), right.get(key), base.get(key)
            if a is None and b is None:
                continue
            if a is None or b is None or c is None:
                status = "Unmatched"
                if c is not None:
                    side = self.left if a is not None else self.right
                    aliases = local_aliases if a is not None else incoming_aliases
                    survivor = a if a is not None else b
                    assert survivor is not None
                    status = "Deletion conflict"
                    if (
                        not survivor.borrower
                        and self._shared_base
                        and survivor == c
                        and activity(side.catalog.metadata, survivor.number)
                        == activity(self.base.catalog.metadata, c.number)
                        and {alias for alias, target in aliases.items() if target == key}
                        == {alias for alias, target in base_aliases.items() if target == key}
                    ):
                        status = "Deleted locally" if a is None else "Deleted in incoming"
                rows.append(
                    Difference(
                        status,
                        a.number if a else None,
                        b.number if b else None,
                        "Movie",
                        *(m.display_title() if m else "—" for m in (c, a, b)),
                    )
                )
                continue
            for field, old in c.to_dict().items():
                if field in PROTECTED:
                    continue
                x, y = getattr(a, field), getattr(b, field)
                if old == x == y:
                    continue
                status = (
                    "Identical"
                    if x == y
                    else "Incoming"
                    if x == old
                    else "Local"
                    if y == old
                    else "Conflict"
                )
                rows.append(Difference(status, a.number, b.number, field, old, x, y))
        return rows

    def check(self) -> None:
        for service, expected in zip(self.services, self.revisions, strict=True):
            if (
                service.dirty
                or service.file_revision != expected
                or revision(service.path) != expected
            ):
                raise ValueError("Catalog changed. Compare again.")

    def apply(self, choices: dict[int, str]) -> tuple[Path, Path]:
        self.check()
        changes: list[list[tuple[int, str, object, object]]] = [[], []]
        removals: list[list[int]] = [[], []]
        for index, winner in choices.items():
            if type(index) is not int or not 0 <= index < len(self.rows):
                raise ValueError("Select an existing synchronization row.")
            row = self.rows[index]
            if row.status == "Deleted locally" and winner == "Local":
                assert row.right is not None
                removals[1].append(row.right)
                continue
            if row.status == "Deleted in incoming" and winner == "Incoming":
                assert row.left is not None
                removals[0].append(row.left)
                continue
            if (
                winner not in {"Local", "Incoming"}
                or row.status not in {winner, "Conflict"}
                or row.left is None
                or row.right is None
            ):
                raise ValueError("Select a changed side for each eligible field.")
            if winner == "Incoming":
                changes[0].append((row.left, row.field, row.current, row.incoming))
            else:
                changes[1].append((row.right, row.field, row.incoming, row.current))
        if not choices:
            raise ValueError("Choose fields to synchronize.")
        left, right = self.left.path, self.right.path
        stamp = "sync-" + uuid4().hex
        backups = tuple(
            p.parent / ".amc-backups" / p.name / (stamp + p.suffix) for p in (left, right)
        )
        with (
            writing(left, self.revisions[0]),
            writing(right, self.revisions[1]),
            TemporaryDirectory(dir=left.parent) as first,
            TemporaryDirectory(dir=right.parent) as second,
        ):
            staged = (Path(first) / left.name, Path(second) / right.name)
            dirty = tuple(
                bool(edits or deleted) for edits, deleted in zip(changes, removals, strict=True)
            )
            for service, path, backup, edits, deleted in zip(
                (self.left, self.right), staged, backups, changes, removals, strict=True
            ):
                verified_backup(service.path, backup)
                if edits or deleted:
                    copy_catalog(backup, path)
                    catalog = CatalogService(path).catalog
                    for movie in apply_differences(catalog, edits):
                        catalog.replace(movie.number, movie)
                    for number in deleted:
                        catalog.remove(number)
                    saved = save_working_catalog(catalog, path)
                    if deleted and {movie.number for movie in saved}.intersection(deleted):
                        raise ValueError("A selected deletion could not be verified.")
                    if any(
                        getattr(saved.get(number), field) != value
                        for number, field, _, value in edits
                    ):
                        raise ValueError("Conversion would alter selected values. Use JSON copies.")
            self.check()
            digest = fingerprint(staged[0]) if dirty[0] else None
            if dirty[0]:
                if revision(left) != self.revisions[0]:
                    raise ValueError("Catalog changed. Compare again.")
                replace_and_sync_directory(staged[0], left)
            try:
                if dirty[1]:
                    replace_and_sync_directory(staged[1], right)
            except Exception as exc:
                if digest is not None:
                    if fingerprint(left) != digest or fingerprint(right) != fingerprint(backups[1]):
                        raise ValueError(
                            f"Check both files before recovery. Backups: {backups}"
                        ) from exc
                    copy_catalog(backups[0], left)
                    self.left.reload()
                raise
        self.left.reload()
        return backups[0], backups[1]
