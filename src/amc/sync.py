"""Write a reviewed sync to both catalogs, or to neither of them."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping
from contextlib import ExitStack, suppress
from contextvars import Context
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .application import CatalogService
from .catalog import Catalog
from .errors import CatalogError
from .identity import KEY
from .import_notes import ImportNote, note
from .maintenance import fingerprint, verified_backup
from .native import replace_and_sync_directory
from .storage import _atomic_binary, copy_catalog, load, save_working_catalog
from .sync_build import (
    Outcome,
    PictureFile,
    Problem,
    Target,
    converted,
    settled_base,
)
from .sync_records import Side
from .sync_review import Comparison, Difference
from .write_guard import Revision, revision, writing

__all__ = ["Difference", "SyncError", "SyncReview", "prepare_copies"]


class SyncError(OSError, ValueError):
    """A sync that did not finish. *notes* say what state the files are in."""

    def __init__(self, notes: Iterable[ImportNote | str]) -> None:
        self.notes = [
            item if isinstance(item, ImportNote) else note("{message}", message=item)
            for item in notes
        ]
        super().__init__("\n".join(map(str, self.notes)))


@dataclass
class _File:
    """One catalog file to replace, together with others."""

    path: Path
    expected: Revision
    backup: Path | None = None
    # Writes the new contents. None leaves the catalog alone, and only makes the backup.
    make: Callable[[Path], None] | None = None
    staged: Path | None = None
    spare: Path | None = None
    old: bytes = b""
    new: bytes = b""


@dataclass
class _Finished:
    """What is needed to go back to the catalogs from before the sync."""

    files: list[tuple[Path, Path, bytes]] = field(default_factory=list)


def backup_path(path: Path, stamp: str) -> Path:
    return path.parent / ".amc-backups" / path.name / (stamp + path.suffix)


def restore_command(path: Path, backup: Path) -> str:
    return f'amc -c "{path}" restore "{backup}"'


def _stamp() -> str:
    return f"sync-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"


def _replace_files(
    files: list[_File],
    check: Callable[[], None] = lambda: None,
    pictures: Iterable[PictureFile] = (),
) -> None:
    """Replace all files or none. Every new file is complete before the first one changes."""
    made: list[Path] = []
    replaced: list[_File] = []
    keep = False
    try:
        with ExitStack() as stack:
            for file in files:
                stack.enter_context(writing(file.path, file.expected, explained=False))
            # The last step is only a rename, so the new files wait beside the old ones.
            folders = [
                Path(
                    stack.enter_context(
                        TemporaryDirectory(
                            prefix=".amc-sync-", dir=file.path.parent, ignore_cleanup_errors=True
                        )
                    )
                )
                for file in files
            ]
            for file in files:
                if file.expected is not None:
                    file.old = fingerprint(file.path)
                    if file.backup is not None:
                        made.append(file.backup)
                        verified_backup(file.path, file.backup)
            for file, folder in zip(files, folders):
                if file.make is None:
                    continue
                file.staged = folder / file.path.name
                if file.expected is not None:
                    # Going back needs no more disk space than a rename does.
                    file.spare = folder / f"before-{file.path.name}"
                    copy_catalog(file.path, file.spare)
                    copy_catalog(file.path, file.staged)
                file.make(file.staged)
                file.new = fingerprint(file.staged)
            for picture in pictures:
                _copy_picture(picture, made)
            check()
            try:
                for file in files:
                    if file.staged is None:
                        continue
                    if revision(file.path) != file.expected:
                        raise ValueError(f"Catalog changed. Compare again. {file.path}")
                    replaced.append(file)
                    replace_and_sync_directory(file.staged, file.path)
            except BaseException as error:
                stuck = [file for file in replaced if not _put_back(file)]
                if stuck:
                    keep = True
                    raise SyncError(_stuck_notes(error, files, stuck)) from error
                raise
    except BaseException as error:
        if not keep:
            _discard(made)
            if isinstance(error, CatalogError):
                # A file that another program is writing can be impossible to read.
                for file in files:
                    if revision(file.path) != file.expected:
                        raise ValueError(f"Catalog changed. Compare again. {file.path}") from error
            if isinstance(error, OSError):
                raise SyncError(_unchanged_notes(error)) from error
        raise


def _is_old(file: _File) -> bool:
    try:
        return fingerprint(file.path) == file.old
    except OSError:
        return False


def _discard(made: list[Path]) -> None:
    """Remove new backups and pictures. No catalog uses them."""
    for path in made:
        with suppress(OSError):
            path.unlink(missing_ok=True)


def _put_back(file: _File) -> bool:
    """Return to the old file. A file that another program wrote stays as it is."""
    try:
        if file.expected is None:
            if file.path.exists() and fingerprint(file.path) == file.new:
                file.path.unlink()
            return not file.path.exists()
        current = fingerprint(file.path)
        if current == file.old:
            return True
        if current != file.new or file.spare is None:
            return False
        # The write guard still expects the file from before. This is that file.
        Context().run(replace_and_sync_directory, file.spare, file.path)
    except (OSError, ValueError):
        pass
    return _is_old(file)


def _unchanged_notes(error: BaseException) -> list[ImportNote | str]:
    return [
        str(error) or type(error).__name__,
        note("No catalog was changed. Correct the problem, then compare again."),
    ]


def _stuck_notes(
    error: BaseException, files: list[_File], stuck: list[_File]
) -> list[ImportNote | str]:
    result: list[ImportNote | str] = [
        str(error) or type(error).__name__,
        note("The sync stopped halfway. Check these files before you go on."),
    ]
    for file in files:
        if file.make is None or file.backup is None:
            continue
        state = "{file} is as it was before. Its backup is {backup}"
        if file in stuck:
            state = "{file} could not be put back. Its contents from before are in {backup}"
            if not file.path.is_file():
                state = "{file} cannot be reached now. Its contents from before are in {backup}"
        result.append(note(state, file=file.path, backup=file.backup))
        if file in stuck:
            result.append(
                note("To restore it: {command}", command=restore_command(file.path, file.backup))
            )
    return result


def _copy_picture(picture: PictureFile, made: list[Path]) -> None:
    target = picture.target
    if os.path.lexists(target):
        raise ValueError(f"This picture file appeared during the sync: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    made.append(target)
    with picture.source.open("rb") as source, _atomic_binary(target) as stream:
        while chunk := source.read(1024 * 1024):
            stream.write(chunk)


def _writer(target: Target) -> Callable[[Path], None]:
    """Return a function that saves the catalog, reads it back, and compares it."""

    def write(path: Path) -> None:
        save_working_catalog(target.catalog, path)
        saved = load(path)
        wanted, found = (_contents(target, catalog) for catalog in (target.catalog, saved))
        if wanted != found:
            raise ValueError(
                f"{target.side.path.name} cannot keep some of these values. Use JSON copies."
            )

    return write


def _contents(target: Target, catalog: Catalog) -> object:
    """Return what must be the same in the file and in memory."""
    numbers = [movie.number for movie in catalog]
    if not target.side.native:
        return numbers, catalog.metadata, [movie.to_dict() for movie in catalog]
    side = Side(target.side.path, catalog, native=True)
    side.mixed = True
    touched = target.drafts.keys() | target.custom.keys()
    records = {
        movie.number: side.record(movie, side.ids[str(movie.number)])
        for movie in catalog
        if movie.number in touched
    }
    return numbers, catalog.metadata[KEY], side.settings(), records


class SyncReview(Comparison):
    """A comparison that can also be written."""

    _finished: _Finished | None = None

    def _keyed(self, choices: Mapping[int, str] | Mapping[str, str]) -> dict[str, str]:
        """Accept row numbers and row keys."""
        result = {}
        for name, choice in choices.items():
            if isinstance(name, str):
                if name not in self._by_key:
                    raise ValueError(f"Select an existing synchronization row. {name!r}")
                result[name] = choice
            elif type(name) is int and 0 <= name < len(self.rows):
                result[self.rows[name].key] = choice
            else:
                raise ValueError("Select an existing synchronization row.")
        return result

    def preview(self, choices: Mapping[int, str] | Mapping[str, str]) -> Outcome:
        """Work out the result of some choices without writing anything."""
        return Outcome(self, self._keyed(choices))

    def problems(self, choices: Mapping[int, str] | Mapping[str, str]) -> list[Problem]:
        return self.preview(choices).problems

    def apply(self, choices: Mapping[int, str] | Mapping[str, str]) -> tuple[Path, Path]:
        """Write the choices to both copies. Return the backups."""
        self.check()
        outcome = self.preview(choices)
        if not choices:
            raise ValueError("Choose fields to synchronize.")
        if outcome.problems:
            raise ValueError("\n".join(map(str, outcome.problems)))
        stamp = _stamp()
        files = [
            _File(
                target.side.path,
                expected,
                backup_path(target.side.path, stamp),
                _writer(target) if target.dirty else None,
            )
            for target, expected in zip(outcome.targets, self.revisions)
        ]
        pictures = [item for target in outcome.targets for item in target.files]
        try:
            _replace_files(files, self.check, pictures)
        except BaseException:
            if self.left.path.exists() and revision(self.left.path) != self.left.file_revision:
                # The file was replaced and put back. The program has to know the new file.
                with suppress(CatalogError, OSError, ValueError):
                    self.left.reload()
            raise
        done = _Finished()
        for file in files:
            assert file.backup is not None
            if file.make is not None:
                done.files.append((file.path, file.backup, file.new))
        self._finished = done
        self._reload()
        first, second = files
        assert first.backup is not None and second.backup is not None
        return first.backup, second.backup

    def _reload(self) -> None:
        """Read the open catalog again. The files are already complete at this point."""
        try:
            self.left.reload()
        except (CatalogError, OSError, ValueError) as error:
            raise SyncError(
                [
                    str(error),
                    note(
                        "The sync is finished, but {file} cannot be read now. Open it again.",
                        file=self.left.path,
                    ),
                ]
            ) from error

    def again(self) -> SyncReview:
        """Compare the same files again, with the pairs of this review."""
        review = SyncReview(
            self.left,
            self.right.path,
            self.base.path,
            allow_manual=True,
            keep_links=self.keep_links,
        )
        review.keep_pairs(self)
        return review

    def save_common_copy(self, path: Path | None = None) -> tuple[Path, Path | None]:
        """Save the common copy for the next sync. Return it, and the backup of the old one.

        It has what both copies agree on. Differences without a choice keep their old value,
        so that the next review shows them again.
        """
        review = self.again()
        target = settled_base(review)
        chosen = Path(path) if path is not None else review.base.path
        replaces = chosen.exists() and chosen.samefile(review.base.path)
        if chosen.exists() and not replaces:
            raise ValueError("Choose a new file, or the common copy of this sync.")
        if chosen.suffix.casefold() not in {".json", ".amc"}:
            raise ValueError("Save the common copy as an AMC or JSON file.")
        if chosen.suffix.casefold() == ".amc" and review.base.path.suffix.casefold() == ".json":
            raise ValueError("Save this common copy as a JSON file.")
        if chosen.suffix.casefold() == ".json" and review.base.path.suffix.casefold() == ".amc":
            target = _as_json(target, review)
        if target.problems:
            raise ValueError(
                "\n".join(map(str, target.problems))
                + "\nChoose a .json file for the common copy instead."
            )
        backup = None
        if replaces:
            if not target.dirty:
                return review.base.path, None
            backup = backup_path(review.base.path, _stamp())
            file = _File(review.base.path, review.revisions[2], backup, _writer(target))
        else:
            file = _File(chosen, None, None, _writer(target))
        _replace_files([file], review.check)
        if replaces and backup is not None and self._finished is not None:
            self._finished.files.append((file.path, backup, file.new))
        return file.path, backup

    @property
    def can_undo(self) -> bool:
        return self._finished is not None

    def undo(self) -> list[Path]:
        """Put back every file that this sync replaced, as one step."""
        if self._finished is None:
            raise ValueError("There is no finished sync to undo.")
        files = []
        stamp = _stamp()
        for path, backup, digest in self._finished.files:
            current = revision(path)
            if current is None or fingerprint(path) != digest:
                raise ValueError(
                    f"{path} was changed after the sync, so it stays as it is. "
                    f"The catalog from before the sync is {backup}"
                )

            def restore(staged: Path, backup: Path = backup) -> None:
                copy_catalog(backup, staged)

            files.append(_File(path, current, backup_path(path, stamp), restore))
        _replace_files(files)
        self._finished = None
        self._reload()
        return [file.path for file in files]


def _as_json(target: Target, review: Comparison) -> Target:
    """Build the common copy again without the limits of an AMC file."""
    review.sides[2].native = False
    review.compare()
    return settled_base(review)


def prepare_copies(
    service: CatalogService, common: Path, other: Path | None = None
) -> list[ImportNote]:
    """Give the movies persistent IDs, and make the common copy and the second working copy.

    Return notes about values and files that a copy does not have.
    """
    chosen = [Path(path) for path in (common, other) if path is not None]
    if not service.path.is_file() or service.dirty:
        raise ValueError("Save the catalog first.")
    if not service.is_writable:
        raise ValueError("Save this catalog as a new AMC or JSON file first.")
    if len({path.resolve() for path in (*chosen, service.path)}) != len(chosen) + 1:
        raise ValueError("Choose a different file for each copy.")
    for path in chosen:
        if path.suffix.casefold() not in {".json", ".amc"}:
            raise ValueError("Save the copies as AMC or JSON files.")
        if os.path.lexists(path):
            raise ValueError(f"This file already exists: {path}")
    if KEY not in service.catalog.metadata:
        service.enable_identities()
    source = Side(service.path, service.catalog)
    notes: list[ImportNote] = []
    ready: list[tuple[Path, Catalog | None]] = []
    for path in chosen:
        native = path.suffix.casefold() == ".amc"
        if native == source.native and path.suffix == service.path.suffix:
            ready.append((path, None))
            continue
        target = converted(source, path) if native else None
        if target is not None:
            if target.problems:
                raise ValueError("\n".join(map(str, target.problems)))
            notes += target.left_out
        ready.append((path, target.catalog if target else service.catalog))
    for path, catalog in ready:
        with writing(path, None):
            if catalog is None:
                copy_catalog(service.path, path)
            else:
                save_working_catalog(catalog, path)
    if other is not None and Path(other).resolve().parent != service.path.resolve().parent:
        links = {
            movie.picture
            for movie in service.catalog
            if movie.picture and not movie.extras.get("native_picture_base64")
        }
        if links:
            notes.append(
                note(
                    "{count} linked picture(s) are not copied. Copy the picture folder as well.",
                    count=len(links),
                )
            )
    return notes
