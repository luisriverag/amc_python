"""Review three copies with persistent movie IDs and synchronize selected fields."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .application import CatalogService
from .identity import KEY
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
    def __init__(self, current: CatalogService, source: Path, ancestor: Path):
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
        self.rows: list[Difference] = []
        left, right, base = (
            {s.catalog.movie_id(m.number): m for m in s.catalog} for s in self.services
        )
        if not (left.keys() & right.keys() & base.keys()):
            raise ValueError("No shared IDs. Check the common base or review matches manually.")
        for key in dict.fromkeys((*base, *left, *right)):
            a, b, c = left.get(key), right.get(key), base.get(key)
            if not a or not b or not c:
                self.rows.append(
                    Difference(
                        "Deleted" if c else "Unmatched",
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
                self.rows.append(Difference(status, a.number, b.number, field, old, x, y))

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
        for index, winner in choices.items():
            row = self.rows[index]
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
            for service, path, backup, edits in zip(
                (self.left, self.right), staged, backups, changes, strict=True
            ):
                verified_backup(service.path, backup)
                if edits:
                    copy_catalog(backup, path)
                    catalog = CatalogService(path).catalog
                    for movie in apply_differences(catalog, edits):
                        catalog.replace(movie.number, movie)
                    saved = save_working_catalog(catalog, path)
                    if any(
                        getattr(saved.get(number), field) != value
                        for number, field, _, value in edits
                    ):
                        raise ValueError("Conversion would alter selected values. Use JSON copies.")
            self.check()
            digest = fingerprint(staged[0]) if changes[0] else None
            if changes[0]:
                if revision(left) != self.revisions[0]:
                    raise ValueError("Catalog changed. Compare again.")
                replace_and_sync_directory(staged[0], left)
            try:
                if changes[1]:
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
