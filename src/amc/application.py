"""Shared catalog application services for user-interface adapters."""

from __future__ import annotations

import base64
import hashlib
import io
import itertools
import json
import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from PIL import Image, UnidentifiedImageError

from .backups import (
    automatic_copies,
    check_copy,
    check_folder,
    keep_previous,
    keep_snapshot,
    keep_whole,
    list_copies,
    named_folder,
    protect,
    remember,
    restored_file,
    stamp,
    writes_native,
)
from .catalog import Catalog, CatalogProperties
from .csv_export import CsvLayout, write_csv
from .csv_format import STANDARD_CSV, CsvFormat
from .csv_sources import CSV_SUFFIXES
from .custom_fields import (
    CustomFieldDefinition,
    add_custom_field_definition,
    custom_field_definitions,
    learn_choices,
    update_custom_field_definition,
)
from .extras_view import SortKeys, SortResult
from .extras_view import sort_movies as sort_movie_extras
from .field_options import FieldOptions
from .html_template import TemplateDraft, export_html_template
from .import_fit import (
    field_tags,
    fit_values,
    fitted_catalog,
    import_notes,
    into_comments,
    is_native,
    replacement,
)
from .import_notes import note, short
from .import_pictures import ImportPictures, move_links, place_pictures
from .import_plan import ImportPlan, apply_plan, merge_catalog, picture_rows, without_known_extras
from .import_xml import XML_SUFFIXES
from .loans import (
    LoanEvent,
    add_borrower,
    append_events,
    borrower_counts,
    borrowers,
    export_legacy_history,
    history,
    legacy_history_tsv,
    movies_lent_to,
    remove_borrower,
)
from .media_import import MediaChoices, new_movies
from .model import Movie
from .native import NativeReadLimits, NativeWriteLimits
from .new_records import defaults_from_form, store_defaults
from .picture_access import PictureAccess
from .picture_names import PictureNaming
from .picture_tools import (
    STORAGE,
    ManagedPictures,
    PictureCopies,
    PictureJob,
    PictureResult,
    PictureSettings,
    convert_pictures,
    export_pictures,
    export_with_pictures,
    fit_picture,
    picture_suffix,
    preview_pictures,
    relative_link,
)
from .presentation import FolderNames, linked_picture_path
from .rescan import Link, apply_links
from .restore_preview import RestorePreview, preview_restore
from .sorting import SortKey, check_sort, parse_sort, sort_by_keys, sort_choices
from .sql_export import SqlLayout, write_sql
from .storage import (
    _atomic_binary,
    check_export_target,
    copy_catalog,
    load,
    save,
    save_csv,
    save_html,
    save_native,
    save_working_catalog,
    save_xml,
)
from .supplementary import (
    new_supplementary_row,
    paste_extras,
    store_extra_picture,
    supplementary_rows,
    update_extras,
)
from .write_guard import CatalogChanged, Revision, explain, revision, writing

_Result = TypeVar("_Result")
_HISTORY_LIMIT = 100
_MAX_PICTURE_BYTES = 64 * 1024 * 1024
_MAX_PICTURE_PIXELS = 40_000_000
_READ_ONLY_INTERCHANGE_SUFFIXES = XML_SUFFIXES | CSV_SUFFIXES


class CatalogService:
    """Own a catalog and persist mutations without exposing partial changes."""

    def __init__(self, path: str | Path, *, history_limit: int = _HISTORY_LIMIT) -> None:
        if (
            isinstance(history_limit, bool)
            or not isinstance(history_limit, int)
            or history_limit < 1
        ):
            raise ValueError("history_limit must be a positive integer")
        self.path = Path(path)
        self.catalog, self._revision = self._read(self.path, missing_ok=True)
        self.dirty = False
        self.history_limit = history_limit
        self._undo: list[Catalog] = []
        self._redo: list[Catalog] = []
        self.backup_limit = 0
        # The file that the last restore replaced.
        self.kept_file: Path | None = None
        # New pictures that are stored or copied follow this job. None keeps them as they are.
        self.picture_job: PictureJob | None = None
        self.extra_picture_job: PictureJob | None = None
        self.loan_listener: Callable[[Catalog, Catalog], None] | None = None
        # Folders outside the catalog folder that the web server may read pictures from.
        self.picture_folders: tuple[Path, ...] = ()

    @property
    def file_revision(self) -> Revision:
        return self._revision

    @staticmethod
    def _read(path: Path, *, missing_ok: bool = False) -> tuple[Catalog, Revision]:
        before = revision(path)
        catalog = Catalog() if missing_ok and before is None else load(path)
        if before != revision(path):
            raise ValueError("This catalog changed on disk while opening. Reload it.")
        return catalog, before

    @staticmethod
    def snapshots(path: Path) -> list[Path]:
        return automatic_copies(path)

    @classmethod
    def recover_latest(cls, path: Path, destination: Path) -> Path:
        """Restore the newest readable nearby copy to a new file, even if the original is corrupt."""
        if (
            destination.exists()
            or destination.is_symlink()
            or destination.resolve() == path.resolve()
        ):
            raise ValueError("Choose a new file for the recovered catalog.")
        if path.suffix.casefold() != destination.suffix.casefold():
            raise ValueError("Use the original catalog extension for recovery.")
        copies = list_copies(path, nearby_only=True)
        if not copies:
            raise ValueError("No readable automatic snapshot found.")
        with writing(destination, None):
            for copy in copies:
                if check_copy(path, copy).state == "good":
                    copy_catalog(copy.path, destination)
                    return copy.path
        raise ValueError("No readable automatic snapshot found.")

    def _before_write(self, *, bulk: bool = False) -> None:
        """Keep the version on disk, which is the one that this service read."""
        if self._revision is None:
            return
        if bulk or self.backup_limit > 0:
            keep_snapshot(self.path, len(self.catalog), self.backup_limit)
        elif not writes_native(self.path):
            keep_previous(self.path)

    def _write(self, catalog: Catalog) -> Catalog:
        with writing(self.path, self._revision):
            changes = abs(len(catalog) - len(self.catalog))
            if changes < 2:
                for a, b in zip(catalog, self.catalog):
                    if a != b:
                        changes += 1
                        if changes >= 2:
                            break

            def schema(data: Catalog, namespace: str) -> object:
                section = data.metadata.get(namespace)
                return section.get("custom_fields") if isinstance(section, dict) else None

            self._before_write(
                bulk=changes >= 2
                or catalog.metadata.get("amc_python_field_defaults")
                != self.catalog.metadata.get("amc_python_field_defaults")
                or any(schema(catalog, n) != schema(self.catalog, n) for n in ("native", "amc_xml"))
                or (
                    len(catalog) < len(self.catalog)
                    and "amc_python_duplicate_archive" in catalog.metadata
                )
            )
            saved = save_working_catalog(catalog, self.path)
            self._revision = revision(self.path)
            return saved

    def reload(self, *, expected: Revision = None) -> None:
        """Discard in-memory changes and reopen the configured catalog."""
        if self._revision is not None and revision(self.path) is None:
            # An empty catalog here would hide that a file or its drive is gone.
            raise CatalogChanged(
                "This catalog is not in its folder any more. It was moved or deleted, or its "
                "drive is disconnected. The movies are still here: use Save As to keep them."
            )
        candidate, current = self._read(self.path, missing_ok=True)
        if expected is not None and current != expected:
            # Leave both the old catalog and its write guard intact on a stale review.
            raise CatalogChanged("This catalog changed on disk while opening. Reload it.")
        self.catalog, self._revision = candidate, current
        self.dirty = False
        self._clear_history()

    def open(self, path: str | Path) -> None:
        """Open another catalog only after it has loaded successfully."""
        candidate_path = Path(path)
        candidate, current = self._read(candidate_path)
        self.path = candidate_path
        self.catalog = candidate
        self._revision = current
        self.dirty = False
        self._clear_history()

    def save_as(self, path: str | Path) -> None:
        """Save to a new path and adopt it only after persistence succeeds."""
        candidate_path = Path(path)
        self._require_working_format(candidate_path)
        if candidate_path.resolve() == self.path.resolve():
            if revision(self.path) is None and self.path.parent.is_dir():
                self._revision = None  # The file was deleted, so nothing can be lost.
            self.save()
            return
        check_folder(candidate_path.parent, self.path)
        with writing(candidate_path, revision(candidate_path)):
            protect(candidate_path)
            self.catalog = save_working_catalog(self.catalog, candidate_path)
            self._revision = revision(candidate_path)
        if candidate_path.suffix.casefold() == ".amc":
            self._clear_history()
        self.path = candidate_path
        self.dirty = False

    def save(self) -> None:
        self._require_working_format(self.path)
        self._require_editable_version()
        self.catalog = self._write(self.catalog)
        self.dirty = False

    def set_profile(self, number: int, profile: dict[str, str]) -> None:
        from .identity import activity
        from .insights import validate_profile

        checked = validate_profile(profile)

        def update(catalog: Catalog) -> None:
            catalog.get(number)
            catalog.enable_identities()
            activity(catalog.metadata, number, create=True)["profile"] = checked

        self._persist(update)

    def record_activity(self, numbers: Iterable[int], action: str, value: str = "") -> None:
        from datetime import date

        from .identity import activity

        requested = self._movie_numbers(numbers)
        if not requested:
            raise ValueError("Select movies first.")

        def update(catalog: Catalog) -> None:
            catalog.enable_identities()
            for number in requested:
                movie = catalog.get(number)
                data = activity(catalog.metadata, number, create=True)
                if action in ("favorite", "watchlist", "wishlist"):
                    data[action] = not data.get(action, False)
                elif action == "view":
                    day = date.fromisoformat(value)
                    if day > date.today():
                        raise ValueError("Choose today or an earlier date.")
                    data.setdefault("views", []).append(day.isoformat())
                    data["watchlist"] = False
                elif action == "due":
                    if not movie.borrower:
                        raise ValueError("Only checked out movies can have a due date.")
                    if value:
                        data["due"] = date.fromisoformat(value).isoformat()
                    else:
                        data.pop("due", None)
                else:
                    raise ValueError("Unknown activity")

        self._persist(update)

    def enable_identities(self) -> None:
        """Opt into the versioned identity prototype on a working copy."""
        self._persist(lambda catalog: catalog.enable_identities())

    def apply_media_scan(self, baseline: Catalog, links: list[Link]) -> None:
        if baseline is not self.catalog:
            raise ValueError("Catalog changed. Scan again.")
        if links:
            self._persist(lambda catalog: apply_links(catalog, links))

    def set_catalog_properties(
        self, properties: CatalogProperties, *, xml_encoding: str | None = None
    ) -> None:
        """Save contacts and an optional catalog XML preference in one undo step."""
        from .export_settings import XML_COPY_ENCODINGS, XML_ENCODING_KEY

        def update(catalog: Catalog) -> None:
            if xml_encoding is not None:
                if xml_encoding not in XML_COPY_ENCODINGS:
                    raise ValueError("Choose an XML encoding from the list.")
                catalog.metadata[XML_ENCODING_KEY] = xml_encoding
            if properties != catalog.properties:
                catalog.set_properties(properties)

        self._persist(update)

    def set_new_record_defaults(self, form: Mapping[str, str]) -> None:
        """Save the values that hand-added movies and Extras start with."""
        values = defaults_from_form(form)
        self._persist(lambda catalog: store_defaults(catalog.metadata, values))

    def add_custom_field_definition(
        self, *, namespace: str, tag: str, label: str, field_type: str
    ) -> None:
        """Append a custom field definition as one undoable catalog change."""
        self._persist(
            lambda catalog: add_custom_field_definition(
                catalog, namespace=namespace, tag=tag, label=label, field_type=field_type
            )
        )

    def extra_value_to_field(self, name: str, *, tag: str, label: str, field_type: str) -> int:
        """Make a custom field of an extra value in every movie, as one undoable change."""
        from .extra_values import value_to_field

        return self._persist(
            lambda catalog: value_to_field(
                catalog, name, tag=tag, label=label, field_type=field_type
            )
        )

    def edit_custom_field_definition(
        self,
        definition: CustomFieldDefinition,
        *,
        label: str,
        choices: tuple[str, ...] | None,
        options: FieldOptions | None = None,
    ) -> None:
        """Save definition settings as one undoable change."""
        from .schema_review import drop_old_default

        def change(catalog: Catalog) -> None:
            update_custom_field_definition(
                catalog.metadata, definition, label=label, choices=choices, options=options
            )
            if options is not None:
                drop_old_default(catalog.metadata, definition.namespace, definition.tag)

        self._persist(change)

    def add(
        self,
        movie: Movie,
        *,
        number: int | None = None,
        learn: bool = False,
        track_loan: bool = False,
        shift: bool = False,
        displace_to: int | None = None,
    ) -> Movie:
        """Add a movie, optionally making room for a requested number in the same edit.

        With *learn*, lists that collect new values get them in the same save.
        """
        isolated = Movie.from_dict(movie.to_dict())
        moves: dict[int, int] = {}
        if number is not None:
            if type(number) is not int or number < 1:
                raise ValueError("Choose a movie number of 1 or more.")
            isolated = Movie.from_dict({**isolated.to_dict(), "number": number})
        if shift or displace_to is not None:
            if number is None or (shift and displace_to is not None):
                raise ValueError("Choose a movie number and one way to make room for it.")
            self.catalog.get(number)
            if displace_to is not None:
                if displace_to == number or displace_to > 2147483647:
                    raise ValueError("Another movie has this number.")
                moves[number] = displace_to
            else:
                moves = self._shift_numbers(number, {movie.number for movie in self.catalog})
        elif number is not None and any(item.number == number for item in self.catalog):
            raise ValueError("Another movie has this number.")

        def change(catalog: Catalog) -> Movie:
            if moves:
                catalog.change_numbers(moves)
            if learn:
                learn_choices(catalog.metadata, isolated)
            added = catalog.add(isolated, renumber=number is None)
            if track_loan and added.borrower:
                append_events(catalog, [(added, added.borrower)], action="out")
            return added

        return self._persist(change, log_loans=track_loan)

    def replace(
        self, number: int, movie: Movie, *, learn: bool = False, track_loan: bool = False
    ) -> Movie:
        def change(catalog: Catalog) -> Movie:
            if learn:
                learn_choices(catalog.metadata, movie)
            before = catalog.get(number)
            saved = catalog.replace(number, movie)
            if track_loan and before.borrower != saved.borrower:
                if before.borrower:
                    append_events(catalog, [(before, before.borrower)], action="in")
                if saved.borrower:
                    append_events(catalog, [(saved, saved.borrower)], action="out")
            return saved

        return self._persist(change, log_loans=track_loan)

    def remove(self, number: int) -> Movie:
        return self._persist(lambda catalog: catalog.remove(number))

    def remove_many(self, numbers: Iterable[int]) -> list[Movie]:
        """Remove distinct movie numbers in one failure-atomic operation."""
        requested = list(numbers)
        if any(isinstance(number, bool) or not isinstance(number, int) for number in requested):
            raise TypeError("movie numbers must be integers")
        if len(set(requested)) != len(requested):
            raise ValueError("movie numbers must be unique")
        if not requested:
            return []

        def remove_all(catalog: Catalog) -> list[Movie]:
            return [catalog.remove(number) for number in requested]

        return self._persist(remove_all)

    def add_many(self, movies: Iterable[Movie], *, fill_gaps: bool = False) -> list[Movie]:
        """Add a batch in one failure-atomic persistence operation.

        With *fill_gaps*, new movies get the lowest free numbers.
        """
        isolated = [Movie.from_dict(movie.to_dict()) for movie in movies]

        def add_all(catalog: Catalog) -> list[Movie]:
            if not fill_gaps:
                return catalog.add_many(isolated)
            used = {movie.number for movie in catalog}
            free = (number for number in itertools.count(1) if number not in used)
            for movie, number in zip(isolated, free):
                movie.number = number
            return catalog.add_many(isolated, renumber=False)

        return self._persist(add_all)

    def set_script_locks(self, fields: Iterable[str]) -> None:
        from .custom_fields import editable_custom_fields

        names = sorted(set(field.strip() for field in fields if field.strip()))
        known = set(Movie().to_dict()) | {
            "custom_fields." + item.tag
            for item in editable_custom_fields(Movie(), self.catalog.metadata)
        }
        if not set(names) <= known:
            raise ValueError("Unknown script fields: " + ", ".join(sorted(set(names) - known)))

        def update(catalog: Catalog) -> None:
            if names:
                catalog.metadata["script_field_locks"] = names
            else:
                catalog.metadata.pop("script_field_locks", None)

        self._persist(update)

    def apply_script_movies(
        self,
        movies: Iterable[Movie],
        *,
        script_name: str = "",
        source_hash: str = "",
        numbers: Mapping[int, int] | None = None,
    ) -> list[Movie]:
        """Save reviewed script proposals, then any new movie numbers, as one change."""
        from .custom_fields import editable_custom_fields

        locks = self.catalog.metadata.get("script_field_locks", [])
        if not isinstance(locks, list) or not all(isinstance(k, str) for k in locks):
            raise ValueError("Invalid script locks")
        locks = [
            *locks,
            *(
                f"custom_fields.{field.tag}"
                for field in custom_field_definitions(self.catalog.metadata)
                if field.options.excluded_in_scripts
            ),
        ]

        def protected(movie: Movie) -> dict:
            values = movie.to_dict()
            values["picture"] = (movie.picture, movie.extras.get("native_picture_base64"))
            values["extras"] = movie.extras.get("native_supplementary_records", [])
            if any(k.startswith("custom_fields.") for k in locks):
                values.update(
                    {
                        "custom_fields." + item.tag: item.value
                        for item in editable_custom_fields(movie, self.catalog.metadata)
                    }
                )
            return {key: values.get(key) for key in locks}

        candidates = list(movies)
        renumbered = dict(numbers or {})
        if renumbered and "number" in locks:
            raise ValueError("Script changes a locked field. Preview again.")
        for movie in candidates:
            if locks and protected(movie) != protected(self.catalog.get(movie.number)):
                raise ValueError("Script changes a locked field. Preview again.")
        from .identity import KEY, activity

        track_sources = bool(script_name) and KEY in self.catalog.metadata
        if not track_sources and not renumbered:
            return self.replace_many(candidates)
        self._movie_numbers(movie.number for movie in candidates)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

        def apply(catalog: Catalog) -> list[Movie]:
            saved = []
            for movie in candidates:
                previous = catalog.get(movie.number)
                result = catalog.replace(movie.number, movie)
                saved.append(result)
                if not track_sources:
                    continue
                sources = activity(catalog.metadata, movie.number, create=True).setdefault(
                    "script_sources", {}
                )
                for field, value in result.to_dict().items():
                    if value != getattr(previous, field):
                        sources[field] = {
                            "script": script_name,
                            "sha256": source_hash,
                            "applied": stamp,
                        }
            if renumbered:
                catalog.change_numbers(renumbered)
            return saved

        return self._persist(apply)

    def replace_many(self, movies: Iterable[Movie]) -> list[Movie]:
        """Replace distinct existing movies in a single persisted operation."""
        replacements = list(movies)
        self._movie_numbers(movie.number for movie in replacements)
        return self._persist(
            lambda catalog: [catalog.replace(movie.number, movie) for movie in replacements]
        )

    def merge(
        self,
        incoming: Catalog,
        *,
        collision: str = "renumber",
        metadata: str = "error",
    ) -> int:
        """Merge a catalog and persist only the complete successful result.

        The *metadata* policy ``add`` also gives every value a place that this file can hold.
        """
        isolated = Catalog(
            (Movie.from_dict(movie.to_dict()) for movie in incoming),
            metadata=incoming.metadata,
        )
        return self._persist(
            lambda catalog: merge_catalog(
                catalog, isolated, collision=collision, metadata=metadata, path=self.path
            )
        )

    def apply_import(self, incoming: Catalog, plan: ImportPlan, *, metadata: str = "error") -> int:
        """Import the chosen movies and fields as one undoable change."""
        return self._persist(
            lambda catalog: apply_plan(catalog, incoming, plan, metadata=metadata, path=self.path)
        )

    def import_with_pictures(
        self,
        incoming: Catalog,
        plan: ImportPlan,
        pictures: ImportPictures,
        *,
        metadata: str = "error",
    ) -> tuple[int, PictureResult]:
        """Import, and store, copy or link the pictures of the movies that are used."""
        self._require_working_format(self.path)
        self._require_editable_version()
        count = 0

        def save(ready: Catalog) -> None:
            nonlocal count
            count = self.apply_import(ready, plan, metadata=metadata)

        incoming = without_known_extras(self.catalog, incoming, plan)
        rows = picture_rows(self.catalog, incoming, plan)
        result = place_pictures(self.path, incoming, pictures, *rows, save)
        return count, result

    def import_media(
        self,
        movies: Iterable[Movie],
        choices: MediaChoices,
        *,
        settings: PictureSettings | None = None,
    ) -> tuple[int, int, PictureResult]:
        """Add movies from media files. Return how many were added and left out."""
        self._require_working_format(self.path)
        self._require_editable_version()
        kept, left_out = new_movies(self.catalog, self.path, movies, choices.duplicates)
        if not kept:
            return 0, left_out, PictureResult()

        def save(ready: Iterable[Movie]) -> None:
            if is_native(self.path):
                tags = field_tags(self.catalog.metadata)
                ready = [into_comments(fit_values(movie), tags) for movie in ready]
            self.add_many(ready, fill_gaps=choices.numbering == "gaps")

        cover_mode = "" if choices.pictures_as_extras else choices.pictures
        extra_mode = choices.pictures if choices.pictures_as_extras else choices.extra_pictures
        if not cover_mode and not extra_mode:
            save(kept)
            return len(kept), left_out, PictureResult()
        rows = range(len(kept))
        settings = settings or PictureSettings()
        pictures = ImportPictures(cover_mode, extras=extra_mode, settings=settings)
        if extra_mode:
            metadata = self.catalog.metadata
            xml = "amc_xml" in metadata and "native" not in metadata
            if xml and extra_mode == "store":
                raise ValueError("XML Extras require a linked or copied picture.")
            for index, movie in enumerate(kept):
                if movie.picture:
                    row = new_supplementary_row(movie, xml=xml)
                    updated = row.update(movie, Path(movie.picture).stem, "", movie.picture)
                    kept[index] = updated if cover_mode else replace(updated, picture="")
        result = place_pictures(self.path, Catalog(kept), pictures, rows, rows, save)
        return len(kept), left_out, result

    def replace_catalog(
        self, incoming: Catalog, pictures: ImportPictures | None = None
    ) -> PictureResult:
        """Replace a catalog in one persisted, undoable operation."""

        def save(ready: Catalog) -> None:
            self._persist(lambda catalog: catalog.replace_contents(ready))

        if not pictures:
            save(incoming)
            return PictureResult()
        self._require_working_format(self.path)
        rows = range(len(incoming))
        return place_pictures(self.path, incoming, pictures, rows, rows, save)

    def replace_with_import(
        self, incoming: Catalog, pictures: ImportPictures | None = None
    ) -> PictureResult:
        """Replace the catalog with an imported file. Every value gets a place."""
        return self.replace_catalog(replacement(incoming, self.path), pictures)

    def import_from(
        self,
        source: str | Path,
        *,
        collision: str = "renumber",
        metadata: str = "error",
        native_encoding: str = "cp1252",
        native_limits: NativeReadLimits | None = None,
        csv_encoding: str = "utf-8-sig",
        csv_delimiter: str = ",",
        max_bytes: int | None = None,
    ) -> int:
        """Load and atomically merge an interchange catalog."""
        incoming = self.prepare_import(
            source,
            native_encoding=native_encoding,
            native_limits=native_limits,
            csv_encoding=csv_encoding,
            csv_delimiter=csv_delimiter,
            max_bytes=max_bytes,
        )
        return self.merge(incoming, collision=collision, metadata=metadata)

    def prepare_import(
        self,
        source: str | Path,
        *,
        native_encoding: str = "cp1252",
        native_limits: NativeReadLimits | None = None,
        csv_encoding: str = "utf-8-sig",
        csv_delimiter: str = ",",
        csv_columns: Mapping[str, str] | None = None,
        csv_format: CsvFormat = STANDARD_CSV,
        max_bytes: int | None = None,
        xml_encoding: str = "",
    ) -> Catalog:
        """Load an incoming catalog and resolve pictures for this destination.

        The ``notes`` of the result say what has no place, for the review.
        """
        source_path = Path(source)
        incoming = load(
            source_path,
            native_encoding=native_encoding,
            native_limits=native_limits,
            csv_encoding=csv_encoding,
            csv_delimiter=csv_delimiter,
            csv_columns=csv_columns,
            csv_format=csv_format,
            csv_metadata=self.catalog.metadata,
            max_bytes=max_bytes,
            xml_encoding=xml_encoding,
        )
        return self.for_review(self._relinked(incoming, source_path))

    def for_review(self, incoming: Catalog) -> Catalog:
        """Fit the values to this catalog, and note what the import does to them."""
        ready = fitted_catalog(incoming, self.path)
        ready.notes = [*incoming.notes, *import_notes(self.catalog, incoming, ready, self.path)]
        return ready

    def _relinked(self, incoming: Catalog, source_path: Path) -> Catalog:
        """Point the picture links to the same files from the folder of this catalog."""
        destination = self.path.resolve().parent
        picture_links: dict[str, str] = {}
        lost: set[str] = set()
        names = FolderNames()

        def relink(picture: str) -> str:
            if picture not in picture_links:
                # Relative links from AMC are based on the source catalog.
                # Resolve them before merging into a catalog in another folder.
                resolved = linked_picture_path(picture, source_path, names)
                normalized = picture.replace("\\", "/")
                if resolved is not None:
                    try:
                        normalized = Path(
                            os.path.relpath(resolved.resolve(), destination)
                        ).as_posix()
                    except ValueError:
                        normalized = resolved.resolve().as_posix()
                else:
                    lost.add(picture)
                picture_links[picture] = normalized
            return picture_links[picture]

        movies = []
        for movie in incoming:
            if movie.picture and not movie.extras.get("native_picture_base64"):
                movie.picture = relink(movie.picture)
            movies.append(move_links(movie, relink))
        # Movies of a file can share a number, so all of them are put back in their order.
        result = Catalog(movies, metadata=incoming.metadata)
        result.notes = incoming.notes
        if lost:
            result.notes.append(
                note(
                    "Pictures that were not found: {count}, such as {name}. The links stay.",
                    count=len(lost),
                    name=short(min(lost)),
                )
            )
        return result

    def renumber(self, start: int = 1, *, order: str = "", reverse: bool = False) -> None:
        """Renumber all movies as one change, after sorting them by *order* if it is given.

        *order* names up to 64 fields, such as ``year:desc,title``.
        """

        keys = parse_sort(order)
        known = sort_choices(self.catalog.metadata)
        if gone := [name for name, _ in keys if name.startswith("custom") and name not in known]:
            raise ValueError(f"This catalog has no such field: {gone[0]}")

        def update(catalog: Catalog) -> None:
            if keys:
                catalog.reorder(sort_by_keys(catalog, catalog.metadata, keys, reverse=reverse))
            elif reverse:
                raise ValueError("Choose a field for descending order.")
            catalog.renumber(start)

        self._persist(update)

    @staticmethod
    def _shift_numbers(start: int, occupied: set[int]) -> dict[int, int]:
        moves = {}
        while start in occupied:
            if start >= 2147483647:
                raise ValueError("Another movie has this number.")
            moves[start] = start + 1
            start += 1
        return moves

    def change_number(
        self,
        number: int,
        new_number: int,
        *,
        swap: bool = False,
        shift: bool = False,
        displace_to: int | None = None,
    ) -> None:
        """Resolve a number collision and persist all affected movies as one edit."""
        if sum((shift, swap, displace_to is not None)) > 1:
            raise ValueError("Choose either swap or shift.")
        self.catalog.get(number)
        numbers = {number: new_number}
        occupied = {movie.number for movie in self.catalog if movie.number != number}
        if displace_to is not None:
            self.catalog.get(new_number)
            if new_number == number or displace_to in occupied:
                raise ValueError("Two movies would have the same number. Nothing was changed.")
            numbers[new_number] = displace_to
        elif shift:
            numbers.update(self._shift_numbers(new_number, occupied))
        elif new_number in occupied:
            if not swap:
                raise ValueError(f"Movie {new_number} already uses that number.")
            numbers[new_number] = number
        self._persist(lambda catalog: catalog.change_numbers(numbers))

    def sort(self, field: str = "title", *, reverse: bool = False) -> None:
        """Sort movies and persist the new order as one operation."""
        self._persist(lambda catalog: catalog.sort(field, reverse=reverse))

    def statistics(self) -> dict[str, int | float | None]:
        """Return catalog aggregates without exposing mutation to an adapter."""
        return self.catalog.statistics()

    def duplicates(self) -> list[list[Movie]]:
        """Return normalized title/year duplicate groups."""
        return self.catalog.duplicates()

    @staticmethod
    def duplicate_group_key(group: list[Movie]) -> str:
        data = json.dumps([movie.to_dict() for movie in group], sort_keys=True).encode()
        return hashlib.sha256(data).hexdigest()

    def duplicate_review_groups(self) -> list[list[Movie]]:
        dismissed = self.catalog.metadata.get("amc_python_dismissed_duplicates", [])
        if not isinstance(dismissed, list):
            dismissed = []
        return [
            group
            for group in self.catalog.duplicates()
            if self.duplicate_group_key(group) not in dismissed
        ]

    def review_duplicate_group(
        self, key: str, *, keep: int, dismiss: bool = False, choices: dict[str, int] | None = None
    ) -> None:
        """Dismiss a stable group or merge it while archiving removed records."""

        def update(catalog: Catalog) -> None:
            group = next(
                (group for group in catalog.duplicates() if self.duplicate_group_key(group) == key),
                None,
            )
            if group is None:
                raise ValueError("This duplicate group has changed. Review it again.")
            if dismiss:
                dismissed = catalog.metadata.get("amc_python_dismissed_duplicates", [])
                if not isinstance(dismissed, list):
                    raise ValueError("Invalid duplicate review metadata.")
                catalog.metadata["amc_python_dismissed_duplicates"] = [*dismissed, key]
                return
            primary = next((movie for movie in group if movie.number == keep), None)
            if primary is None:
                raise ValueError("Choose a movie from the duplicate group.")
            removed = [movie for movie in group if movie.number != keep]
            if any(movie.borrower for movie in removed):
                raise ValueError("Check in the other copies before merging them.")
            donors: dict[str, int] = {}
            merged = primary.to_dict()
            for movie in removed:
                for name, value in movie.to_dict().items():
                    if name not in {
                        "number",
                        "borrower",
                        "checked",
                        "picture",
                        "extras",
                    } and merged[name] in ("", None):
                        merged[name] = value
                        donors[name] = movie.number
            if choices is not None:
                from .maintenance import merge_preview

                merged = merge_preview(group, keep, choices).to_dict()
                donors = choices
            archive = catalog.metadata.get("amc_python_duplicate_archive", [])
            if not isinstance(archive, list):
                raise ValueError("Invalid duplicate archive metadata.")
            catalog.metadata["amc_python_duplicate_archive"] = [
                *archive,
                *(movie.to_dict() for movie in removed),
            ]
            catalog.replace(keep, Movie.from_dict(merged))
            from .identity import activity

            for field, number in donors.items():
                if number == keep:
                    continue
                source = activity(catalog.metadata, number).get("script_sources", {}).get(field)
                if source:
                    activity(catalog.metadata, keep, create=True).setdefault("script_sources", {})[
                        field
                    ] = dict(source)
            for movie in removed:
                catalog.remove(movie.number, merged_into=keep)

        self._persist(update)

    def check_out(
        self,
        number: int,
        borrower: str,
        *,
        include_media_label: bool = False,
        include_native_number: bool = False,
    ) -> Movie:
        """Assign a borrower unless the movie is already loaned elsewhere."""
        updated = self.check_out_many(
            [number],
            borrower,
            include_media_label=include_media_label,
            include_native_number=include_native_number,
        )
        return next(movie for movie in updated if movie.number == number)

    def check_out_many(
        self,
        numbers: Iterable[int],
        borrower: str,
        *,
        include_media_label: bool = False,
        include_native_number: bool = False,
    ) -> list[Movie]:
        """Assign one borrower to distinct movies in one atomic write."""
        borrower = borrower.strip()
        if not borrower:
            raise ValueError("borrower must not be empty")
        requested = self._movie_numbers(numbers)
        if not requested:
            return []

        def assign_all(catalog: Catalog) -> list[Movie]:
            expanded = self._expand_loan_groups(
                catalog,
                requested,
                include_media_label=include_media_label,
                include_native_number=include_native_number,
            )
            events = []
            updated = []
            for number in expanded:
                movie = catalog.get(number)
                if movie.borrower and movie.borrower != borrower:
                    raise ValueError(f"movie {number} is already checked out to {movie.borrower}")
                values = movie.to_dict()
                values["borrower"] = borrower
                replacement = catalog.replace(number, Movie.from_dict(values))
                if not movie.borrower:
                    events.append((replacement, borrower))
                updated.append(replacement)
            append_events(catalog, events, action="out")
            return updated

        return self._persist(assign_all, log_loans=True)

    def check_in(
        self,
        number: int,
        *,
        include_media_label: bool = False,
        include_native_number: bool = False,
    ) -> Movie:
        """Clear the current borrower for a loaned movie."""
        updated = self.check_in_many(
            [number],
            include_media_label=include_media_label,
            include_native_number=include_native_number,
        )
        return next(movie for movie in updated if movie.number == number)

    def check_in_many(
        self,
        numbers: Iterable[int],
        *,
        include_media_label: bool = False,
        include_native_number: bool = False,
    ) -> list[Movie]:
        """Clear borrowers from distinct loaned movies in one atomic write."""
        requested = self._movie_numbers(numbers)
        if not requested:
            return []

        def clear_all(catalog: Catalog) -> list[Movie]:
            expanded = self._expand_loan_groups(
                catalog,
                requested,
                include_media_label=include_media_label,
                include_native_number=include_native_number,
            )
            # Return the rest of a group only from the same borrowers. Some may be home already.
            requested_set = set(requested)
            holders = {catalog.get(number).borrower for number in requested}
            events = []
            updated = []
            for number in expanded:
                movie = catalog.get(number)
                if number not in requested_set and (
                    not movie.borrower or movie.borrower not in holders
                ):
                    continue
                if not movie.borrower:
                    raise ValueError(f"movie {number} is not checked out")
                values = movie.to_dict()
                values["borrower"] = ""
                replacement = catalog.replace(number, Movie.from_dict(values))
                events.append((replacement, movie.borrower))
                updated.append(replacement)
            append_events(catalog, events, action="in")
            return updated

        return self._persist(clear_all, log_loans=True)

    def loan_group(
        self,
        numbers: Iterable[int],
        *,
        include_media_label: bool = False,
        include_native_number: bool = False,
    ) -> list[int]:
        """Return the movies that a loan of *numbers* covers, without changing them."""
        return self._expand_loan_groups(
            self.catalog,
            self._movie_numbers(numbers),
            include_media_label=include_media_label,
            include_native_number=include_native_number,
        )

    def loan_history(self) -> list[LoanEvent]:
        """Return validated loan events in chronological insertion order."""
        return history(self.catalog)

    def borrowers(self) -> list[str]:
        """Return managed borrowers plus names referenced by active loans."""
        return borrowers(self.catalog)

    def add_borrower(self, name: str) -> str:
        """Persist a managed borrower name."""
        return self._persist(lambda catalog: add_borrower(catalog, name))

    def borrower_counts(self) -> list[tuple[str, int]]:
        """Return every borrower with the number of movies on loan."""
        return borrower_counts(self.catalog)

    def movies_lent_to(self, name: str = "") -> list[Movie]:
        """Return the movies on loan to one borrower, or to anyone."""
        return movies_lent_to(self.catalog, name)

    def remove_borrower(self, name: str, *, return_movies: bool = False) -> str:
        """Remove a borrower name. With *return_movies*, check in their movies first."""

        def update(catalog: Catalog) -> str:
            lent = movies_lent_to(catalog, name) if return_movies and name.strip() else []
            events = []
            for movie in lent:
                returned = catalog.replace(
                    movie.number, Movie.from_dict({**movie.to_dict(), "borrower": ""})
                )
                events.append((returned, movie.borrower))
            append_events(catalog, events, action="in")
            known = {item.casefold() for item in borrowers(catalog)}
            if lent and name.strip().casefold() not in known:
                return lent[0].borrower  # The name came only from these loans.
            return remove_borrower(catalog, name)

        return self._persist(update, log_loans=return_movies)

    def loan_history_tsv(self) -> str:
        """Return the catalog's upstream-style TSV without creating a file."""
        return legacy_history_tsv(self.catalog, catalog_name=self.path.name)

    def export_loan_history(
        self, destination: str | Path, *, catalog_name: str | None = None
    ) -> None:
        """Export retained events using the upstream tab-separated column layout."""
        export_legacy_history(
            self.catalog,
            destination,
            catalog_name=self.path.name if catalog_name is None else catalog_name,
        )

    def set_checked(self, number: int, checked: bool) -> Movie:
        """Set the catalog-review flag for one movie atomically."""
        if not isinstance(checked, bool):
            raise TypeError("checked must be a boolean")

        def update(catalog: Catalog) -> Movie:
            movie = catalog.get(number)
            values = movie.to_dict()
            values["checked"] = checked
            return catalog.replace(number, Movie.from_dict(values))

        return self._persist(update)

    def set_checked_many(self, numbers: Iterable[int], checked: bool) -> list[Movie]:
        """Set the review flag for distinct movie numbers in one atomic write."""
        if not isinstance(checked, bool):
            raise TypeError("checked must be a boolean")
        requested = list(numbers)
        if any(isinstance(number, bool) or not isinstance(number, int) for number in requested):
            raise TypeError("movie numbers must be integers")
        if len(set(requested)) != len(requested):
            raise ValueError("movie numbers must be unique")
        if not requested:
            return []

        def update_all(catalog: Catalog) -> list[Movie]:
            updated = []
            for number in requested:
                movie = catalog.get(number)
                values = movie.to_dict()
                values["checked"] = checked
                updated.append(catalog.replace(number, Movie.from_dict(values)))
            return updated

        return self._persist(update_all)

    def fitted_picture(self, data: bytes, *, extra: bool = False) -> bytes:
        """Return a new picture within the limits of *picture_job*, or as it is."""
        job = (
            self.extra_picture_job
            if extra and self.extra_picture_job is not None
            else self.picture_job
        )
        return data if job is None else fit_picture(data, job)

    def set_picture(
        self,
        number: int,
        source: str | Path,
        *,
        embed: bool = False,
        storage: str | None = None,
        max_bytes: int = _MAX_PICTURE_BYTES,
        max_pixels: int = _MAX_PICTURE_PIXELS,
        crop: tuple[int, int, int, int] | None = None,
    ) -> Movie:
        """Link or embed a movie picture in one atomic catalog mutation."""
        updated = self.set_picture_many(
            {number: source},
            embed=embed,
            storage=storage,
            max_bytes=max_bytes,
            max_pixels=max_pixels,
            crop=crop,
        )
        return updated[0]

    def set_picture_many(
        self,
        assignments: dict[int, str | Path] | Iterable[tuple[int, str | Path]],
        *,
        embed: bool = False,
        storage: str | None = None,
        max_bytes: int = _MAX_PICTURE_BYTES,
        max_pixels: int = _MAX_PICTURE_PIXELS,
        crop: tuple[int, int, int, int] | None = None,
        crops: dict[int, tuple[int, int, int, int]] | None = None,
    ) -> list[Movie]:
        """Link or embed pictures for distinct movies in one atomic write.

        Every movie shares the same *embed*, *max_bytes*, and *max_pixels*
        settings; each movie number has its own picture source. *crop* is
        applied to every embedded picture unless a movie number has its own
        entry in *crops*, which takes precedence for that movie only.
        *storage* is a key of ``picture_tools.STORAGE`` and replaces *embed*.
        It can also copy the files beside the catalog or make relative links.
        """
        storage = storage or ("store" if embed else "link")
        if storage not in STORAGE:
            raise ValueError("Choose how to keep the picture.")
        copying = storage in {"catalog_folder", "pictures_folder"}
        reading = copying or storage == "store"
        pairs = list(assignments.items() if isinstance(assignments, dict) else assignments)
        requested = self._movie_numbers(number for number, _ in pairs)
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
            raise ValueError("max_bytes must be a non-negative integer")
        if isinstance(max_pixels, bool) or not isinstance(max_pixels, int) or max_pixels < 1:
            raise ValueError("max_pixels must be a positive integer")
        crops = dict(crops) if crops else {}
        unknown_crop_numbers = sorted(set(crops) - set(requested))
        if unknown_crop_numbers:
            raise ValueError(
                f"crops references movie numbers not in assignments: {unknown_crop_numbers}"
            )
        if not reading and (crop is not None or crops):
            raise ValueError("crop is only supported for embedded or copied pictures")
        if not requested:
            return []

        if copying:
            self._require_working_format(self.path)
            self._require_editable_version()
        prepared: dict[int, tuple[Path, bytes]] = {}
        for number, source in pairs:
            source_path = Path(source)
            data = b""
            if reading:
                movie_crop = crops.get(number, crop)
                size = source_path.stat().st_size
                if size > max_bytes:
                    raise ValueError(
                        f"picture exceeds size limit for movie {number}: {size} > {max_bytes}"
                    )
                data = source_path.read_bytes()
                if len(data) > max_bytes:
                    raise ValueError(
                        f"picture exceeds size limit for movie {number}: {len(data)} > {max_bytes}"
                    )
                data = self._prepare_picture(data, max_pixels=max_pixels, crop=movie_crop)
                data = self.fitted_picture(data)
                if len(data) > max_bytes:
                    raise ValueError(
                        f"cropped picture exceeds size limit for movie {number}: "
                        f"{len(data)} > {max_bytes}"
                    )
            prepared[number] = (source_path, data)

        copies = PictureCopies(self.path, storage) if copying else None

        def update_all(catalog: Catalog) -> list[Movie]:
            updated = []
            for number in requested:
                source_path, data = prepared[number]
                movie = catalog.get(number)
                values = movie.to_dict()
                if copies is not None:
                    link = copies.add(source_path.stem, data)
                elif storage == "store":
                    link = source_path.name
                elif storage == "relative":
                    link = relative_link(source_path, self.path)
                else:
                    link = str(source_path)
                values["picture"] = link
                extras = dict(values["extras"])
                if storage == "store":
                    extras["native_picture_base64"] = base64.b64encode(data).decode("ascii")
                else:
                    extras.pop("native_picture_base64", None)
                values["extras"] = extras
                updated.append(catalog.replace(number, Movie.from_dict(values)))
            return updated

        try:
            return self._persist(update_all)
        except BaseException:
            if copies is not None:
                copies.discard()
            raise

    def upload_picture(
        self,
        number: int,
        data: bytes,
        *,
        embed: bool,
        storage: str | None = None,
        crop: tuple[int, int, int, int] | None = None,
    ) -> Movie:
        """Validate uploaded bytes and publish an embedded or managed linked picture."""
        return self.upload_pictures({number: data}, embed=embed, storage=storage, crop=crop)[0]

    def upload_pictures(
        self,
        assignments: dict[int, bytes],
        *,
        embed: bool,
        storage: str | None = None,
        crop: tuple[int, int, int, int] | None = None,
        crops: dict[int, tuple[int, int, int, int]] | None = None,
    ) -> list[Movie]:
        """Validate all uploads before applying them in one undoable save.

        *storage* ``catalog_folder`` or ``pictures_folder`` names the files after
        the movie, in place of the managed folder for linked uploads.
        """
        if storage not in {None, "catalog_folder", "pictures_folder"}:
            raise ValueError("Choose how to keep the picture.")
        embed = embed and storage is None
        originals = [self.catalog.get(number) for number in self._movie_numbers(assignments)]
        if not originals:
            return []
        if crops and (crop or set(crops) - assignments.keys()):
            raise ValueError("Choose one crop mode and supply a picture for each crop.")
        keys = {n: (data, (crops or {}).get(n, crop)) for n, data in assignments.items()}
        prepared: dict[tuple[bytes, tuple[int, int, int, int] | None], tuple[bytes, str]] = {}
        total_bytes = 0
        for key in dict.fromkeys(keys.values()):
            data, box = key
            picture, suffix = self._checked_upload(data, box)
            total_bytes += len(picture)
            if total_bytes > _MAX_PICTURE_BYTES:
                raise ValueError("the combined pictures exceed the byte limit")
            prepared[key] = (picture, suffix)
        if embed and sum(len(prepared[item][0]) for item in keys.values()) > _MAX_PICTURE_BYTES:
            raise ValueError("the combined embedded pictures exceed the byte limit")

        paths: dict[tuple[bytes, tuple[int, int, int, int] | None], str] = {}
        embedded: dict[tuple[bytes, tuple[int, int, int, int] | None], str] = {}
        copies: PictureCopies | None = None
        try:
            if storage is not None:
                self._require_working_format(self.path)
                self._require_editable_version()
                copies = PictureCopies(self.path, storage)
                for movie in originals:
                    key = keys[movie.number]
                    if key not in paths:
                        paths[key] = copies.add(movie.display_title(), prepared[key][0])
            elif embed:
                for key, (picture, suffix) in prepared.items():
                    paths[key] = f"picture{suffix}"
                    embedded[key] = base64.b64encode(picture).decode("ascii")
            else:
                copies = ManagedPictures(self.path)
                for key, (picture, _suffix) in prepared.items():
                    paths[key] = copies.add("", picture)
            replacements = []
            for movie in originals:
                key = keys[movie.number]
                values = movie.to_dict()
                values["picture"] = paths[key]
                extras = values["extras"]
                if embed:
                    extras["native_picture_base64"] = embedded[key]
                else:
                    extras.pop("native_picture_base64", None)
                replacements.append(Movie.from_dict(values))
            return self.replace_many(replacements)
        except (Exception, KeyboardInterrupt):
            if copies is not None:
                copies.discard()
            raise

    def _checked_upload(
        self, data: bytes, crop: tuple[int, int, int, int] | None = None, *, extra: bool = False
    ) -> tuple[bytes, str]:
        """Return a checked upload and its file suffix."""
        if len(data) > _MAX_PICTURE_BYTES:
            raise ValueError("uploaded picture exceeds the byte limit")
        picture = self._prepare_picture(data, max_pixels=_MAX_PICTURE_PIXELS, crop=crop)
        picture = self.fitted_picture(picture, extra=extra)
        if len(picture) > _MAX_PICTURE_BYTES:
            raise ValueError("cropped picture exceeds the byte limit")
        try:
            return picture, picture_suffix(picture)
        except ValueError as error:
            raise ValueError("unsupported uploaded picture format") from error

    def upload_extra_pictures(
        self,
        number: int,
        uploads: Sequence[tuple[int | None, str, bytes]],
        *,
        embed: bool,
        storage: str | None = None,
    ) -> Movie:
        """Store uploads for the Extras of one movie, as one undoable save.

        Each upload is an Extra position, a file name and the bytes. A position of
        None adds an Extra that is named after the file.
        """
        if storage not in {None, "catalog_folder", "pictures_folder"}:
            raise ValueError("Choose how to keep the picture.")
        embed = embed and storage is None
        movie = self.catalog.get(number)
        if not uploads:
            raise ValueError("Choose a picture file.")
        prepared = []
        for index, name, data in uploads:
            # Browsers may send a full Windows path.
            stem = Path(name.replace("\\", "/")).stem
            try:
                picture, suffix = self._checked_upload(data, extra=True)
            except ValueError as error:
                raise ValueError(f"{stem or 'Picture'}: {error}") from error
            prepared.append((index, stem, picture, suffix))
        if sum(len(item[2]) for item in prepared) > _MAX_PICTURE_BYTES:
            raise ValueError("the combined pictures exceed the byte limit")
        self._require_working_format(self.path)
        self._require_editable_version()
        metadata = self.catalog.metadata
        xml = "amc_xml" in metadata and "native" not in metadata
        copies: PictureCopies | None = None
        if storage is not None:
            copies = PictureCopies(self.path, storage)
        elif not embed:
            copies = ManagedPictures(self.path)
        try:
            for index, stem, picture, suffix in prepared:
                stored = base64.b64encode(picture).decode("ascii") if copies is None else ""
                link = suffix if copies is None else copies.add(stem, picture)
                if index is None:
                    record = {"title": stem, "picture_path": link}
                    if stored:
                        record["picture_base64"] = stored
                    movie = paste_extras(movie, [record], xml=xml)
                    continue
                rows = supplementary_rows(movie)
                if not 0 <= index < len(rows):
                    raise ValueError("Choose an existing extra.")
                if copies is None:
                    movie = store_extra_picture(movie, rows[index], stored, suffix=suffix)
                else:
                    movie = update_extras(movie, [index], {"picture": link})
            return self.replace(number, movie)
        except (Exception, KeyboardInterrupt):
            if copies is not None:
                copies.discard()
            raise

    def sort_extras(self, numbers: Iterable[int], keys: SortKeys) -> SortResult:
        """Sort the Extras inside each movie as one undoable change."""
        result = self.preview_extras_sort(numbers, keys)
        if result.movies:
            self.replace_many(result.movies)
        return result

    def preview_extras_sort(self, numbers: Iterable[int], keys: SortKeys) -> SortResult:
        return sort_movie_extras(self.catalog, self._movie_numbers(numbers), keys)

    def clear_picture(self, number: int) -> Movie:
        """Remove both linked and embedded picture state atomically."""
        updated = self.clear_picture_many([number])
        return updated[0]

    def clear_picture_many(self, numbers: Iterable[int]) -> list[Movie]:
        """Remove linked and embedded picture state from distinct movies
        in one atomic write."""
        requested = self._movie_numbers(numbers)
        if not requested:
            return []

        def clear_all(catalog: Catalog) -> list[Movie]:
            updated = []
            for number in requested:
                movie = catalog.get(number)
                values = movie.to_dict()
                values["picture"] = ""
                extras = dict(values["extras"])
                extras.pop("native_picture_base64", None)
                values["extras"] = extras
                updated.append(catalog.replace(number, Movie.from_dict(values)))
            return updated

        return self._persist(clear_all)

    def preview_pictures(self, numbers: Iterable[int], job: PictureJob) -> PictureResult:
        return preview_pictures(self.catalog, self.path, self._movie_numbers(numbers), job)

    def convert_pictures(
        self,
        numbers: Iterable[int],
        job: PictureJob,
        progress: Callable[[int, int], bool] | None = None,
    ) -> PictureResult:
        """Move, resize or relink pictures as one undoable change."""
        self._require_working_format(self.path)
        self._require_editable_version()
        return convert_pictures(
            self.catalog, self.path, self._movie_numbers(numbers), job, self.replace_many, progress
        )

    def export_pictures(
        self,
        folder: str | Path,
        numbers: Iterable[int],
        *,
        naming: PictureNaming | None = None,
        include: str = "all",
        inside_only: bool = False,
        progress: Callable[[int, int], bool] | None = None,
    ) -> PictureResult:
        """Copy the pictures of several movies into *folder* under chosen names."""
        job = PictureJob(
            "catalog_folder",
            include=include,
            inside_only=inside_only,
            folders=self.picture_folders,
            naming=naming or PictureNaming(),
        )
        return export_pictures(
            self.catalog, self.path, Path(folder), self._movie_numbers(numbers), job, progress
        )

    def export_picture(self, number: int, destination: str | Path) -> None:
        """Atomically copy an embedded or linked picture to *destination*."""
        check_export_target(destination, self.path)
        movie = self.catalog.get(number)
        encoded = movie.extras.get("native_picture_base64", "")
        if encoded:
            if not isinstance(encoded, str):
                raise TypeError("embedded picture must be a base64 string")
            try:
                data = base64.b64decode(encoded, validate=True)
            except ValueError as error:
                raise ValueError("embedded picture is not valid base64") from error
        else:
            if not movie.picture:
                raise ValueError(f"movie {number} has no picture")
            source = linked_picture_path(movie.picture, self.path)
            if source is None:
                raise FileNotFoundError(movie.picture)
            data = source.read_bytes()
        destination = Path(destination)
        with _atomic_binary(destination) as stream:
            stream.write(data)

    @staticmethod
    def _prepare_picture(
        data: bytes,
        *,
        max_pixels: int,
        crop: tuple[int, int, int, int] | None,
    ) -> bytes:
        """Validate an image and optionally return a safely cropped encoding."""
        try:
            with Image.open(io.BytesIO(data)) as image:
                width, height = image.size
                if width < 1 or height < 1 or width * height > max_pixels:
                    raise ValueError(
                        f"picture exceeds pixel limit: {width}x{height} > {max_pixels}"
                    )
                if crop is not None:
                    if len(crop) != 4 or any(
                        isinstance(value, bool) or not isinstance(value, int) for value in crop
                    ):
                        raise TypeError("crop must contain four integers")
                    left, top, crop_width, crop_height = crop
                    if left < 0 or top < 0 or crop_width < 1 or crop_height < 1:
                        raise ValueError("crop coordinates must define a positive rectangle")
                    if left + crop_width > width or top + crop_height > height:
                        raise ValueError("crop rectangle exceeds picture bounds")
                    output = io.BytesIO()
                    cropped = image.crop((left, top, left + crop_width, top + crop_height))
                    cropped.save(output, format=image.format or "PNG")
                    return output.getvalue()
                image.verify()
                return data
        except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
            raise ValueError(f"picture is not a supported image: {error}") from error

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def is_writable(self) -> bool:
        """Return whether the active path is an internal, mutable catalog."""
        return (
            self.path.suffix.casefold() not in _READ_ONLY_INTERCHANGE_SUFFIXES
            and not self._is_legacy_native()
        )

    def _is_legacy_native(self) -> bool:
        native = self.catalog.metadata.get("native")
        return (
            self.path.suffix.casefold() == ".amc"
            and isinstance(native, dict)
            and native.get("version", "4.2") != "4.2"
        )

    def _require_editable_version(self) -> None:
        if self._is_legacy_native():
            raise ValueError("Older AMC catalogs are read-only; save a copy before editing.")

    def recent_edits(self) -> list[Movie]:
        from .identity import KEY

        current = self.catalog

        def index(catalog):
            return {
                (catalog.movie_id(m.number) if KEY in catalog.metadata else m.number): m
                for m in catalog
            }

        latest = index(current)
        result: dict[int, Movie] = {}
        following = latest
        for snapshot in reversed(self._undo):
            if (KEY in snapshot.metadata) != (KEY in current.metadata):
                break
            before = index(snapshot)
            for key, movie in following.items():
                if key in latest and before.get(key) != movie:
                    result.setdefault(latest[key].number, latest[key])
            following = before
        return list(result.values())

    def history_changes(self, steps: int) -> list[tuple[int, str, object, object]]:
        from .maintenance import differences

        if steps < 1 or steps > len(self._undo):
            raise ValueError("Select an available history step")
        return differences(
            self.catalog,
            self._undo[-steps],
            after=self.catalog if steps == 1 else self._undo[1 - steps],
        )

    @property
    def history_count(self) -> int:
        return len(self._undo)

    def undo(self) -> None:
        """Atomically restore the catalog state before the last mutation."""
        if not self._undo:
            raise ValueError("nothing to undo")
        self._require_working_format(self.path)
        previous = self._clone(self._undo[-1])
        self._require_editable_version()
        persisted = self._write(previous)
        self._undo.pop()
        self._redo.append(self._clone(self.catalog))
        del self._redo[: -self.history_limit]
        self.catalog = persisted

    def redo(self) -> None:
        """Atomically reapply the most recently undone mutation."""
        if not self._redo:
            raise ValueError("nothing to redo")
        self._require_working_format(self.path)
        following = self._clone(self._redo[-1])
        self._require_editable_version()
        persisted = self._write(following)
        self._redo.pop()
        self._undo.append(self._clone(self.catalog))
        del self._undo[: -self.history_limit]
        self.catalog = persisted

    def backup(self, destination: str | Path) -> None:
        """Copy the persisted catalog bytes to a validated backup."""
        target = Path(destination)
        check_folder(target.parent, self.path)
        try:
            copy_catalog(self.path, target)
        except OSError as error:
            problem = explain(error, target)
            if problem is None:
                raise
            raise problem from error
        remember(self.path, target, len(self.catalog))

    def back_up_now(self) -> Path:
        """Make a dated backup beside the catalog."""
        target = named_folder(self.path) / f"{stamp()}{self.path.suffix}"
        self.backup(target)
        return target

    def preview_restore(
        self, source: str | Path, *, access: PictureAccess | None = None
    ) -> RestorePreview:
        """Say what a restore would change. Nothing is written.

        A server gives the *access* that says which linked pictures it may look for.
        """
        return preview_restore(self.path, Path(source), self.catalog, self._revision, access)

    def restore(self, source: str | Path, *, seen: RestorePreview | None = None) -> None:
        """Replace the catalog with a backup. The current file is kept, and Undo goes back.

        The preview that a person has *seen* allows a restore over a file that another
        program changed, damaged or deleted.
        """
        self._require_working_format(self.path)
        with writing(self.path, self._revision if seen is None else seen.revision):
            kept = keep_whole(self.path) if self.path.exists() else None
            restored_file(Path(source), self.path)
            catalog, current = self._read(self.path)
        self._undo.append(self._clone(self.catalog))
        del self._undo[: -self.history_limit]
        self._redo.clear()
        self.catalog, self._revision, self.kept_file = catalog, current, kept
        self.dirty = False

    @classmethod
    def restore_to(cls, source: str | Path, destination: str | Path) -> CatalogService:
        """Restore a path that may currently be missing or unreadable. Its file is kept."""
        target = Path(destination)
        cls._require_working_format(target)
        with writing(target, revision(target)):
            kept = keep_whole(target) if target.exists() else None
            restored_file(Path(source), target)
            service = cls(target)
        service.kept_file = kept
        return service

    @classmethod
    def convert_to(
        cls,
        source: str | Path,
        destination: str | Path,
        *,
        max_bytes: int | None = None,
    ) -> CatalogService:
        """Load an interchange catalog and atomically write working output."""
        target = Path(destination)
        expected = revision(target)
        catalog = load(source, max_bytes=max_bytes)
        cls._require_working_format(target)
        with writing(target, expected):
            protect(target)
            save_working_catalog(catalog, target)
            return cls(destination)

    def _scoped_export_catalog(
        self,
        movies: list[Movie] | None,
        sort_by: str | Sequence[SortKey] | None,
        sort_reverse: bool,
    ) -> Catalog:
        """Build the `Catalog` an export should read from.

        Matches upstream's Export dialog offering a "Movies to include"
        scope and an export-time sort order independent of the catalog's
        current order (`docs/IMPLEMENTATION_PLAN.md` D6). *sort_by* is
        one field, or up to three with a direction each. Without it,
        *sort_reverse* turns the catalog order around. Returns the live
        catalog unchanged when nothing is requested, to avoid an
        unnecessary copy on the common path.
        """
        if movies is None and sort_by is None and not sort_reverse:
            return self.catalog
        selected = list(self.catalog) if movies is None else movies
        if sort_by is not None:
            keys = check_sort([(sort_by, False)] if isinstance(sort_by, str) else sort_by)
            known = sort_choices(self.catalog.metadata)
            if missing := [name for name, _ in keys if name[:7] == "custom:" and name not in known]:
                raise ValueError(f"unknown custom field: {missing[0].removeprefix('custom:')}")
            selected = sort_by_keys(selected, self.catalog.metadata, keys, reverse=sort_reverse)
        elif sort_reverse:
            selected = selected[::-1]
        return self.catalog.subset(selected)

    def preview_export(
        self,
        *,
        format: str,
        movies: list[Movie] | None = None,
        sort_by: str | Sequence[SortKey] | None = None,
        sort_reverse: bool = False,
        native_encoding: str = "cp1252",
        native_limits: NativeWriteLimits | None = None,
        xml_encoding: str = "utf-8",
        csv_amc_compatible: bool = False,
        csv_layout: CsvLayout | None = None,
        pictures: PictureJob | None = None,
    ) -> str:
        """Exercise the real writer and reader in isolation, reporting counts without field values."""
        from collections import Counter
        from tempfile import TemporaryDirectory

        if format not in {"json", "xml", "csv", "amc"}:
            raise ValueError("Choose JSON, XML, CSV or AMC for a round-trip check.")
        if csv_layout and not (csv_layout.titles and "number" in csv_layout.columns):
            raise ValueError("The preview needs a title row and the Number column.")
        selected = self._scoped_export_catalog(movies, sort_by, sort_reverse)
        with TemporaryDirectory() as directory:
            target = Path(directory) / ("preview." + format)
            self.export(
                target,
                format=format,
                movies=movies,
                sort_by=sort_by,
                sort_reverse=sort_reverse,
                native_encoding=native_encoding,
                native_limits=native_limits,
                xml_encoding=xml_encoding,
                csv_amc_compatible=csv_amc_compatible,
                csv_layout=csv_layout,
            )
            reopened = load(
                target,
                native_encoding=native_encoding,
                csv_encoding="cp1252" if csv_amc_compatible else "utf-8-sig",
                csv_delimiter=(
                    ";" if csv_amc_compatible else csv_layout.separator if csv_layout else ","
                ),
                csv_format=(
                    replace(csv_layout.reading, line_break=None) if csv_layout else CsvFormat()
                ),
            )
        counts: Counter[str] = Counter()
        by_number = {m.number: m for m in reopened}
        for movie in selected:
            other = by_number.pop(movie.number, None)
            if other is None:
                counts["Missing movie number"] += 1
                continue
            for key, expected in movie.to_dict().items():
                actual = getattr(other, key)
                if expected == actual or expected in (None, "", {}):
                    continue
                if key == "title" and other.display_title() == expected:
                    counts["Converted title"] += 1
                elif actual in (None, "", {}):
                    counts[f"Omitted {key}"] += 1
                else:
                    counts[f"Changed {key}"] += 1
        if by_number:
            counts["Unexpected movie number"] = len(by_number)
        notes = [
            f"{format.upper()} • {len(selected)} movies selected • {len(reopened)} reopened in AMC Python"
        ]
        if len(selected) < len(self.catalog):
            notes.append(
                "Partial export. Catalog-wide history and private metadata may be excluded."
            )
        notes.extend(f"{label}: {count}" for label, count in sorted(counts.items()))
        changed = [
            key for key, value in selected.metadata.items() if reopened.metadata.get(key) != value
        ]
        if changed:
            notes.append("Changed or omitted metadata: " + ", ".join(sorted(changed)))
        if not counts and not changed:
            notes.append("No differences detected in populated fields or source metadata.")
        if pictures is not None:
            checked = preview_pictures(
                selected, self.path, [m.number for m in selected], pictures, exporting=True
            )
            notes.append("Pictures: " + checked.summary())
            notes.extend(checked.problems[:20])
        notes.append(
            "Review personal fields before sharing. Linked files and other applications were not checked."
        )
        return "\n".join(notes)

    def export(
        self,
        destination: str | Path,
        *,
        format: str,
        template: str | Path | None = None,
        row_template: str | Path | None = None,
        native_encoding: str = "cp1252",
        native_limits: NativeWriteLimits | None = None,
        xml_encoding: str = "utf-8",
        xml_properties: CatalogProperties | None = None,
        csv_amc_compatible: bool = False,
        csv_layout: CsvLayout | None = None,
        sql_layout: SqlLayout | None = None,
        movies: list[Movie] | None = None,
        sort_by: str | Sequence[SortKey] | None = None,
        sort_reverse: bool = False,
        pictures: PictureJob | None = None,
    ) -> PictureResult | None:
        """Export a catalog through an explicitly selected adapter.

        *movies*, when given, scopes the export to exactly those movies
        instead of the whole catalog (upstream's "Movies to include");
        *sort_by*/*sort_reverse* apply an export-time order independent of
        the catalog's current order, without changing it. *pictures* copies,
        stores or leaves out the pictures of the export, and the result then
        reports any that could not be read.
        """
        check_export_target(destination, self.path)
        if format == "amc":
            protect(Path(destination))
        export_catalog = self._scoped_export_catalog(movies, sort_by, sort_reverse)
        if xml_properties is not None:
            if format != "xml":
                raise ValueError("XML properties require XML export")
            # Leave both the live catalog and its undo history untouched.
            export_catalog = export_catalog.subset(export_catalog)
            export_catalog.set_properties(xml_properties)
        if pictures is not None:
            if pictures.action == "store" and format not in {"json", "amc"}:
                raise ValueError("Only JSON and AMC exports can store pictures.")
            return export_with_pictures(
                export_catalog,
                self.path,
                Path(destination),
                pictures,
                lambda catalog: self._write_export(
                    catalog,
                    destination,
                    format=format,
                    template=template,
                    row_template=row_template,
                    native_encoding=native_encoding,
                    native_limits=native_limits,
                    xml_encoding=xml_encoding,
                    csv_amc_compatible=csv_amc_compatible,
                    csv_layout=csv_layout,
                    sql_layout=sql_layout,
                ),
            )
        self._write_export(
            export_catalog,
            destination,
            format=format,
            template=template,
            row_template=row_template,
            native_encoding=native_encoding,
            native_limits=native_limits,
            xml_encoding=xml_encoding,
            csv_amc_compatible=csv_amc_compatible,
            csv_layout=csv_layout,
            sql_layout=sql_layout,
        )
        return None

    @staticmethod
    def _write_export(
        export_catalog: Catalog,
        destination: str | Path,
        *,
        format: str,
        template: str | Path | None,
        row_template: str | Path | None,
        native_encoding: str,
        native_limits: NativeWriteLimits | None,
        xml_encoding: str,
        csv_amc_compatible: bool,
        csv_layout: CsvLayout | None,
        sql_layout: SqlLayout | None,
    ) -> None:
        if format != "xml" and xml_encoding != "utf-8":
            raise ValueError("XML encoding is only supported for XML export")
        if format != "csv" and csv_amc_compatible:
            raise ValueError("AMC CSV compatibility is only supported for CSV export")
        if csv_layout is not None and (format != "csv" or csv_amc_compatible):
            raise ValueError("Column choices are only supported for spreadsheet CSV export")
        if sql_layout is not None and format != "sql":
            raise ValueError("SQL choices are only supported for SQL export")
        if format == "html":
            save_html(
                export_catalog,
                destination,
                template=template,
                row_template=row_template,
            )
            return
        if format == "amc":
            if template is not None or row_template is not None:
                raise ValueError("templates are only supported for HTML export")
            save_native(
                export_catalog,
                destination,
                encoding=native_encoding,
                limits=native_limits,
            )
            return
        if native_encoding != "cp1252" or native_limits is not None:
            raise ValueError("native export options are only supported for AMC export")
        if template is not None or row_template is not None:
            raise ValueError("templates are only supported for HTML export")
        if format == "json":
            save(export_catalog, destination)
            return
        if format == "xml":
            save_xml(export_catalog, destination, encoding=xml_encoding)
            return
        if format == "sql":
            write_sql(export_catalog, destination, sql_layout or SqlLayout())
            return
        if format == "csv" and csv_layout is not None:
            write_csv(export_catalog, destination, csv_layout)
            return
        if format == "csv":
            save_csv(export_catalog, destination, amc_compatible=csv_amc_compatible)
            return
        raise ValueError(f"unsupported export format: {format}")

    def export_html_template(
        self,
        destination: str | Path,
        *,
        full_template: str | Path | TemplateDraft | None = None,
        individual_template: str | Path | TemplateDraft | None = None,
        include_catalog_path: bool = False,
        individual_dir: str | Path | None = None,
        individual_filename: str = "{number}.html",
        line_break: str = "<br>",
        movies: list[Movie] | None = None,
        sort_by: str | Sequence[SortKey] | None = None,
        sort_reverse: bool = False,
        copy_pictures: bool = False,
        picture_directory: str = "pictures",
        pictures_only_if_missing: bool = False,
        extra_pictures: bool = False,
        picture_problems: list[str] | None = None,
        max_width: int | None = None,
        max_height: int | None = None,
        extra_limits: tuple[int | None, int | None] | None = None,
        unresized: list[str] | None = None,
        replace_files: bool = True,
    ) -> list[Path]:
        """Render Ant Movie Catalog's own `$$TAG_NAME` HTML templates.

        Distinct from `export(..., format="html")`'s Python-owned
        `{{MOVIES}}` template: this loads a template written for real Ant
        Movie Catalog, using its placeholder syntax, so a template a user
        already has keeps working. See `amc.html_template` for scope notes.
        *movies*/*sort_by*/*sort_reverse* scope and order the export the
        same way as `export` (see `_scoped_export_catalog`).
        """
        export_catalog = self._scoped_export_catalog(movies, sort_by, sort_reverse)
        return export_html_template(
            export_catalog,
            destination,
            full_template=full_template,
            individual_template=individual_template,
            individual_dir=individual_dir,
            individual_filename=individual_filename,
            source_name=str(self.path.resolve()) if include_catalog_path else self.path.name,
            line_break=line_break,
            copy_pictures=copy_pictures,
            picture_directory=picture_directory,
            pictures_only_if_missing=pictures_only_if_missing,
            extra_pictures=extra_pictures,
            picture_problems=picture_problems,
            picture_folders=self.picture_folders,
            catalog_path=self.path,
            max_width=max_width,
            max_height=max_height,
            extra_limits=extra_limits,
            unresized=unresized,
            all_movies=self.catalog,
            replace_files=replace_files,
        )

    def _persist(
        self, mutation: Callable[[Catalog], _Result], *, log_loans: bool = False
    ) -> _Result:
        """Save a mutation before publishing it as current application state."""
        self._require_working_format(self.path)
        self._require_editable_version()
        previous = self._clone(self.catalog)
        candidate = self._clone(self.catalog)
        result = mutation(candidate)
        self.dirty = True
        try:
            persisted = self._write(candidate)
        finally:
            self.dirty = False
        self.catalog = persisted
        self._undo.append(previous)
        del self._undo[: -self.history_limit]
        self._redo.clear()
        # Replacing or importing a catalog can also extend history. Only a
        # local loan transaction should publish borrowers to the external log.
        if log_loans and self.loan_listener is not None:
            self.loan_listener(previous, persisted)
        return result

    @staticmethod
    def _require_working_format(path: Path) -> None:
        """Prevent JSON persistence from overwriting an interchange-format file."""
        if path.suffix.casefold() in _READ_ONLY_INTERCHANGE_SUFFIXES:
            raise ValueError(
                f"{path.suffix or 'interchange'} catalogs are read-only; save as an "
                "native AMC or JSON catalog before editing"
            )

    @staticmethod
    def _clone(catalog: Catalog) -> Catalog:
        return Catalog(
            (Movie.from_dict(movie.to_dict()) for movie in catalog),
            metadata=catalog.metadata,
        )

    def _clear_history(self) -> None:
        self._undo.clear()
        self._redo.clear()

    @staticmethod
    def _movie_numbers(numbers: Iterable[int]) -> list[int]:
        requested = list(numbers)
        if any(isinstance(number, bool) or not isinstance(number, int) for number in requested):
            raise TypeError("movie numbers must be integers")
        if len(set(requested)) != len(requested):
            raise ValueError("movie numbers must be unique")
        return requested

    @staticmethod
    def _expand_loan_groups(
        catalog: Catalog,
        numbers: list[int],
        *,
        include_media_label: bool,
        include_native_number: bool,
    ) -> list[int]:
        """Expand selected movies to requested source-derived loan groups."""
        if not isinstance(include_media_label, bool):
            raise TypeError("include_media_label must be a boolean")
        if not isinstance(include_native_number, bool):
            raise TypeError("include_native_number must be a boolean")
        selected = [catalog.get(number) for number in numbers]
        if not include_media_label and not include_native_number:
            return numbers
        labels = {movie.media_label.casefold() for movie in selected if movie.media_label}
        native_numbers = {
            movie.extras.get("native_movie_number", movie.number) for movie in selected
        }
        expanded = set(numbers)
        expanded.update(
            movie.number
            for movie in catalog
            if (
                include_media_label and movie.media_label and movie.media_label.casefold() in labels
            )
            or (
                include_native_number
                and movie.extras.get("native_movie_number", movie.number) in native_numbers
            )
        )
        return [movie.number for movie in catalog if movie.number in expanded]
