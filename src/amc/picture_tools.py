"""Move, resize and relink the pictures that a catalog already has.

Existing picture files are never changed or deleted, so Undo always works.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import secrets
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .catalog import Catalog
from .errors import CatalogError
from .model import Movie
from .picture_access import OUTSIDE, PictureAccess, leaves_folder
from .picture_names import PictureNaming
from .presentation import FolderNames, linked_picture_path, picture_status
from .storage import _atomic_binary, load
from .supplementary import (
    SupplementaryRow,
    extra_picture,
    store_extra_picture,
    supplementary_rows,
)

ACTIONS = {
    "store": "Store pictures in the catalog",
    "catalog_folder": "Copy pictures to the catalog folder",
    "pictures_folder": "Copy pictures to the pictures folder",
    "resize": "Resize or convert pictures",
    "relative": "Make links relative",
    "absolute": "Make links absolute",
    "rename": "Give copied pictures new names",
    "remove": "Remove pictures from movies",
}
EXPORT_ACTIONS = ("store", "catalog_folder", "pictures_folder", "remove")
SOURCES = {
    "stored": "Stored in the catalog",
    "copied": "In the catalog or pictures folder",
    "linked": "Linked from another folder",
}
STORAGE = {
    "store": "Store in the catalog",
    "catalog_folder": "Copy to the catalog folder",
    "pictures_folder": "Copy to the pictures folder",
    "link": "Link to the file",
    "relative": "Link with a relative path",
}
INCLUDE = {"all": "Movies and Extras", "movies": "Movies only", "extras": "Extras only"}
_SOURCE_BY_STATUS = {1: "stored", 2: "copied", 3: "copied", 4: "linked", 5: "linked"}
_SUFFIXES = {"JPEG": ".jpg", "PNG": ".png", "GIF": ".gif", "BMP": ".bmp", "WEBP": ".webp"}
_MAX_BYTES = 64 * 1024 * 1024
_MAX_PIXELS = 40_000_000
_MAX_SIDE = 20_000
_RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)")


class PictureWorkCancelled(Exception):
    """The person stopped the work. Nothing was saved."""


@dataclass(frozen=True)
class PictureFit:
    """Optional conversion when embedding or copying a new image."""

    max_width: int | None = None
    max_height: int | None = None
    jpeg: bool = False

    def __post_init__(self) -> None:
        check_picture_size(self.max_width, self.max_height)


@dataclass(frozen=True)
class PictureSettings:
    movies: PictureFit | None = None
    extras: PictureFit | None = None

    def for_row(self, row: int | None) -> PictureFit | None:
        return self.movies if row is None else self.extras


@dataclass(frozen=True)
class PictureJob:
    action: str
    sources: frozenset[str] = frozenset(SOURCES)
    include: str = "all"
    max_width: int | None = None
    max_height: int | None = None
    jpeg: bool = True
    # Read linked files only from the catalog folder. The web server sets this.
    inside_only: bool = False
    # Other folders that the person who runs the server allows.
    folders: tuple[Path, ...] = ()
    # Names for copied files. None keeps the current names.
    naming: PictureNaming | None = None
    # Only these movie numbers and Extra positions. None as a position is the movie itself.
    only: frozenset[tuple[int, int | None]] | None = None

    settings: PictureSettings = PictureSettings()
    # Optional snapshot of the old/new paths confirmed in Manage Pictures.
    expected_renames: tuple[tuple[str, str], ...] | None = None

    def check(self) -> None:
        if self.action not in ACTIONS:
            raise ValueError("Choose a picture action.")
        if self.include not in INCLUDE or not self.sources or self.sources - set(SOURCES):
            raise ValueError("Choose which pictures to change.")
        for side in (self.max_width, self.max_height):
            if side is not None and not 1 <= side <= _MAX_SIDE:
                raise ValueError(f"Picture sizes must be between 1 and {_MAX_SIDE:,} pixels.")
        if self.action == "resize" and not (self.jpeg or self.max_width or self.max_height):
            raise ValueError("Enter a maximum size or choose JPEG.")


@dataclass
class PictureResult:
    changed: int = 0
    unchanged: int = 0
    problems: list[str] = field(default_factory=list)
    renamed: list[tuple[str, str]] = field(default_factory=list)

    def summary(self, *, done: bool = False) -> str:
        change = "Changed" if done else "To change"
        parts = [f"{change}: {self.changed}", f"Left as they are: {self.unchanged}"]
        if self.problems:
            parts.append(f"Skipped with a problem: {len(self.problems)}")
        return "  ·  ".join(parts)


@dataclass(frozen=True)
class _Item:
    """One picture. The holder is a movie, or a stand-in for an Extra."""

    number: int
    holder: Movie
    row: int | None
    status: int
    movie: Movie

    @property
    def label(self) -> str:
        kind = "" if self.row is None else f" Extra {self.row + 1}"
        return f"#{self.number}{kind} {self.holder.display_title()}"


def _items(movie: Movie, stem: str, job: PictureJob) -> Iterator[_Item]:
    holders: list[tuple[int | None, Movie]] = []
    if job.include != "extras":
        holders.append((None, movie))
    if job.include != "movies":
        rows = supplementary_rows(movie)
        holders += [(index, extra_picture(movie, row)) for index, row in enumerate(rows)]
    for index, holder in holders:
        if job.only is not None and (movie.number, index) not in job.only:
            continue
        embedded = holder.extras.get("native_picture_base64")
        status = picture_status(embedded, holder.picture, stem)
        if status != 6:
            yield _Item(movie.number, holder, index, status, movie)


def _wanted(item: _Item, job: PictureJob, exporting: bool = False) -> bool:
    """Return whether the action would do something, apart from checking a size."""
    if _SOURCE_BY_STATUS[item.status] not in job.sources:
        return False
    if job.action in {"store", "catalog_folder", "pictures_folder"} and job.settings.for_row(
        item.row
    ):
        return True
    if exporting and job.action in {"catalog_folder", "pictures_folder"}:
        return True
    return {
        "store": item.status != 1,
        "catalog_folder": item.status != 2,
        "pictures_folder": item.status != 3,
        "rename": item.status in {2, 3},
        "relative": item.status == 5,
        "absolute": item.status in {2, 3, 4},
    }.get(job.action, True)


class _Files:
    """Find linked pictures and write new ones beside the catalog, or beside an export."""

    def __init__(self, catalog: Path, job: PictureJob, export: Path | None = None) -> None:
        self.source = catalog
        self.exporting = export is not None
        self.catalog = export or catalog
        self.root = self.catalog.resolve().parent
        self.job = job
        self.last_movie = 0
        self.metadata: dict[str, object] = {}
        self.created: list[Path] = []
        self.planned: dict[Path, bytes] | None = None
        # Stays set when a write fails, which stops the whole job.
        self.writing = False
        self._found: dict[str, Path | None] = {}
        self._names: dict[Path, set[str]] = {}
        self._listed = FolderNames()

    def find(self, link: str) -> Path:
        inside = self.job.inside_only
        if link not in self._found:
            self._found[link] = (
                PictureAccess(self.source, self.job.folders).find(link, self._listed)
                if inside
                else linked_picture_path(link, self.source, self._listed)
            )
        path = self._found[link]
        if path is None:
            missing = "The picture file was not found."
            raise ValueError(OUTSIDE if inside and leaves_folder(link) else missing)
        return path

    def folder(self, pictures: bool) -> Path:
        if not pictures:
            if self.planned is None:
                self.root.mkdir(parents=True, exist_ok=True)
            return self.root
        folder = self.root / f"{self.catalog.stem}_pics"
        if self.planned is None:
            folder.mkdir(parents=True, exist_ok=True)
        if folder.resolve().parent != self.root:
            raise ValueError("The pictures folder must be beside the catalog.")
        return folder

    def write(self, name: str, suffix: str, data: bytes, *, pictures: bool) -> str:
        self.writing = True
        folder = self.folder(pictures)
        if folder not in self._names:
            self._names[folder] = {child.name.casefold() for child in folder.iterdir()}
        used, stem = self._names[folder], picture_stem(name)
        target, count = f"{stem}{suffix}", 2
        # An identical file can be shared, so repeated exports do not pile up copies.
        # Another program can add a file after the first look at the folder.
        digest = hashlib.sha256(data).digest() if self.planned is not None else None
        while target.casefold() in used or os.path.lexists(folder / target):
            if self.planned is not None and self.planned.get(folder / target) == digest:
                break
            if _same_file(folder / target, data):
                break
            target, count = f"{stem}_{count}{suffix}", count + 1
        if not os.path.lexists(folder / target):
            used.add(target.casefold())
            if self.planned is not None:
                assert digest is not None
                self.planned[folder / target] = digest
            else:
                self.created.append(folder / target)
                with _atomic_binary(folder / target) as stream:
                    stream.write(data)
        self.writing = False
        # AMC recognizes its pictures folder only with a backslash.
        separator = "\\" if self.catalog.suffix.casefold() == ".amc" else "/"
        return f"{folder.name}{separator}{target}" if pictures else target

    def discard(self) -> None:
        """Remove new files, except any that a partly finished save already uses."""
        live: set[str] = set()
        if self.created and not self.exporting and self.catalog.exists():
            try:
                saved = load(self.catalog)
            except (CatalogError, OSError, TypeError, ValueError):
                return
            for movie in saved:
                for item in _items(movie, self.catalog.stem, PictureJob("store")):
                    live.add(item.holder.picture.replace("\\", "/").casefold())
        for path in self.created:
            if path.relative_to(self.root).as_posix().casefold() in live:
                continue
            with suppress(OSError):
                path.unlink(missing_ok=True)
        with suppress(OSError):
            if any(path.parent != self.root for path in self.created):
                (self.root / f"{self.catalog.stem}_pics").rmdir()


def _same_file(path: Path, data: bytes) -> bool:
    try:
        return path.stat().st_size == len(data) and path.read_bytes() == data
    except OSError:
        return False


def picture_stem(name: str) -> str:
    """Make a portable file stem for a copied or downloaded picture."""
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name)[:80].strip(" .") or "picture"
    return "_" + stem if _RESERVED.match(stem) else stem


def _read(item: _Item, files: _Files) -> tuple[bytes, str]:
    """Return a checked picture and its file suffix."""
    if item.status == 1:
        data = base64.b64decode(item.holder.extras["native_picture_base64"], validate=True)
    else:
        with files.find(item.holder.picture).open("rb") as stream:
            data = stream.read(_MAX_BYTES + 1)
    return data, picture_suffix(data)


def picture_suffix(data: bytes) -> str:
    """Check a picture, and return the file suffix of its format."""
    if len(data) > _MAX_BYTES:
        raise ValueError("The picture is too large.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > _MAX_PIXELS:
                raise ValueError("The picture exceeds 40 megapixels.")
            suffix = _SUFFIXES.get(image.format or "")
            if suffix is None:
                raise ValueError("The picture format is not supported.")
            image.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, SyntaxError) as error:
        raise ValueError("The picture is not a supported image.") from error
    return suffix


def _resize(data: bytes, suffix: str, job: PictureJob | PictureFit) -> tuple[bytes, str] | None:
    """Return the smaller or converted picture, or None when it already fits."""
    with Image.open(io.BytesIO(data)) as image:
        convert = job.jpeg and suffix != ".jpg"
        turned = ImageOps.exif_transpose(image)
        limits = (job.max_width or turned.width, job.max_height or turned.height)
        if not convert and turned.width <= limits[0] and turned.height <= limits[1]:
            return None
        if getattr(image, "n_frames", 1) > 1:
            raise ValueError("Animated pictures are not resized.")
        colors = "RGBA" if turned.has_transparency_data else "RGB"
        result = turned.convert(colors)
        result.thumbnail(limits, Image.Resampling.LANCZOS)
        output = io.BytesIO()
        if job.jpeg or suffix == ".jpg":
            if colors == "RGBA":
                paper = Image.new("RGB", result.size, "white")
                paper.paste(result, mask=result.getchannel("A"))
                result = paper
            result.save(output, format="JPEG", quality=90)
            return output.getvalue(), ".jpg"
        kind = next(key for key, value in _SUFFIXES.items() if value == suffix)
        result.save(output, format=kind)
        return output.getvalue(), suffix


def check_picture_size(max_width: int | None, max_height: int | None) -> None:
    """Raise a ValueError for a size limit that is out of range."""
    PictureJob("resize", max_width=max_width, max_height=max_height).check()


def fit_picture(data: bytes, job: PictureJob) -> bytes:
    """Resize or convert a new picture. One that cannot be changed stays as it is."""
    try:
        fitted = _resize(data, picture_suffix(data), job)
    except (OSError, SyntaxError, ValueError):
        return data
    return data if fitted is None else fitted[0]


def shrink_picture(data: bytes, max_width: int | None, max_height: int | None) -> bytes:
    """Return the picture within the limits and in its own format. It is never enlarged."""
    job = PictureJob("resize", max_width=max_width, max_height=max_height, jpeg=False)
    suffix = picture_suffix(data)
    try:
        resized = _resize(data, suffix, job)
    except (OSError, SyntaxError) as error:
        raise ValueError("The picture could not be resized.") from error
    return data if resized is None else resized[0]


def _convert(item: _Item, files: _Files, job: PictureJob) -> tuple[str, str | None] | None:
    """Return the new link and stored data, or None when nothing changes."""
    link = item.holder.picture
    if job.action == "remove":
        return "", None
    if job.action == "absolute":
        return str(files.find(link).resolve()), None
    if job.action == "relative":
        found = files.find(link).resolve()
        return relative_link(found, files.catalog), None
    data, suffix = _read(item, files)
    fit = job.settings.for_row(item.row)
    if fit and job.action in {"store", "catalog_folder", "pictures_folder"}:
        resized = _resize(data, suffix, fit)
        if resized is not None:
            data, suffix = resized
        elif job.action == "store" and item.status == 1:
            return None
    if job.action == "resize":
        resized = _resize(data, suffix, job)
        if resized is None:
            return None
        data, suffix = resized
    if job.action == "store" or (job.action == "resize" and item.status == 1):
        return suffix, base64.b64encode(data).decode("ascii")
    name = item.holder.display_title()
    if item.status != 1:
        name = files.find(link).stem
    naming = job.naming
    if job.action == "rename":
        naming = naming or PictureNaming()
        suffix = Path(link).suffix or suffix
    if naming is not None:
        rows = supplementary_rows(item.movie)
        name = naming.stem(
            item.movie,
            None if item.row is None else rows[item.row],
            0 if item.row is None else item.row + 1,
            original=name,
            catalog=files.source.stem,
            export=files.catalog.stem,
            last_movie=files.last_movie,
            last_extra=len(rows),
            metadata=files.metadata,
        )
    pictures = job.action == "pictures_folder" or (
        job.action in {"resize", "rename"} and item.status != 2
    )
    target = files.write(name, suffix, data, pictures=pictures)
    if job.action == "rename" and target.replace("\\", "/") == link.replace("\\", "/"):
        return None
    return target, None


def relative_link(picture: Path, catalog: Path) -> str:
    try:
        relative = os.path.relpath(picture.resolve(), catalog.resolve().parent)
    except ValueError as error:
        raise ValueError("The picture is on another drive.") from error
    return relative if catalog.suffix.casefold() == ".amc" else Path(relative).as_posix()


class PictureCopies:
    """Copy new pictures beside a catalog. Call *discard* if the catalog is not saved."""

    def __init__(self, catalog: Path, storage: str) -> None:
        if storage not in {"catalog_folder", "pictures_folder"}:
            raise ValueError("Choose where to copy the picture.")
        self._files = _Files(catalog, PictureJob(storage))
        self._pictures = storage == "pictures_folder"

    def add(self, name: str, data: bytes) -> str:
        """Write one picture and return its link."""
        return self._files.write(name, picture_suffix(data), data, pictures=self._pictures)

    def discard(self) -> None:
        self._files.discard()


class ManagedPictures(PictureCopies):
    """Keep uploads under random names in a hidden folder beside the catalog."""

    def __init__(self, catalog: Path) -> None:
        super().__init__(catalog, "pictures_folder")
        self._folder = self._files.root / f".{catalog.name}-pictures"

    def add(self, name: str, data: bytes) -> str:
        suffix, root = picture_suffix(data), self._files.root
        self._folder.mkdir(exist_ok=True)
        folder = self._folder.resolve()
        if folder.parent != root:
            raise ValueError("managed picture directory must be beside the catalog")
        target = folder / (secrets.token_hex(16) + suffix)
        self._files.created.append(target)
        with _atomic_binary(target) as stream:
            stream.write(data)
        return target.relative_to(root).as_posix()


def _set_picture(movie: Movie, item: _Item, link: str, stored: str | None) -> Movie:
    if item.row is not None:
        row: SupplementaryRow = supplementary_rows(movie)[item.row]
        if stored is not None:
            return store_extra_picture(movie, row, stored, suffix=link)
        return row.update(movie, row.title, row.description, link)
    extras = {k: v for k, v in movie.extras.items() if k != "native_picture_base64"}
    if stored is not None:
        extras["native_picture_base64"] = stored
    return replace(movie, picture=link, extras=extras)


def _stores_xml_extra(movie: Movie, item: _Item, job: PictureJob) -> bool:
    return (
        job.action == "store"
        and item.row is not None
        and supplementary_rows(movie)[item.row].fragment is not None
    )


def preview_pictures(
    catalog: Catalog,
    path: Path,
    numbers: Iterable[int],
    job: PictureJob,
    *,
    exporting: bool = False,
) -> PictureResult:
    """Count what would change. Sizes are checked only when the work runs."""
    job.check()
    result, files = PictureResult(), _Files(path, job)
    for number in numbers:
        movie = catalog.get(number)
        for item in _items(movie, path.stem, job):
            if not _wanted(item, job, exporting):
                result.unchanged += 1
                continue
            try:
                if _stores_xml_extra(movie, item, job):
                    raise ValueError("XML Extras can only link to pictures.")
                if item.status != 1 and job.action != "remove":
                    files.find(item.holder.picture)
            except (OSError, ValueError) as error:
                result.problems.append(f"{item.label}: {error}")
            else:
                result.changed += 1
    return result


def _copy_key(link: str, files: _Files) -> tuple[str, tuple[int, int] | None]:
    """Compare as AMC does, without merging distinct files on case-sensitive disks."""
    folded = link.replace("\\", "/").casefold()
    try:
        info = files.find(link).stat()
        return folded, (info.st_dev, info.st_ino)
    except (OSError, ValueError):
        # The regular conversion path reports missing and disallowed links.
        return folded, None


def shared_rename_scope(
    catalog: Catalog,
    path: Path,
    numbers: list[int],
    job: PictureJob,
) -> tuple[list[int], PictureJob]:
    """Keep every reference to a managed copy together. Name it from the selected record."""
    if job.action != "rename":
        raise ValueError("Choose a picture action.")
    files = _Files(path, job)
    selected = {
        _copy_key(item.holder.picture, files)
        for number in numbers
        for item in _items(catalog.get(number), path.stem, job)
        if _wanted(item, job)
    }
    # Give selected movies priority when several movies reference the same file.
    spellings = {name for name, _ in selected}
    expanded = replace(job, include="all", only=None)
    scope = dict.fromkeys(numbers)
    places = set()
    for movie in catalog:
        for item in _items(movie, path.stem, expanded):
            link = item.holder.picture
            if (
                _wanted(item, expanded)
                and link.replace("\\", "/").casefold() in spellings
                and _copy_key(link, files) in selected
            ):
                places.add((item.number, item.row))
                scope[item.number] = None
    return list(scope), replace(expanded, only=frozenset(places))


def preview_picture_names(
    catalog: Catalog, path: Path, numbers: Iterable[int], job: PictureJob
) -> PictureResult:
    """Resolve collisions and shared files without creating copies or saving changes."""
    if job.action != "rename":
        raise ValueError("Choose a picture action.")
    files = _Files(path, job)
    files.planned = {}
    return _run(catalog, files, numbers, job, lambda _: None, None)


def convert_pictures(
    catalog: Catalog,
    path: Path,
    numbers: Iterable[int],
    job: PictureJob,
    save: Callable[[list[Movie]], object],
    progress: Callable[[int, int], bool] | None = None,
) -> PictureResult:
    """Do the work, then call *save* once with every changed movie.

    *progress* gets the finished and total movie counts, and returns False to
    stop. New files are removed again unless *save* succeeds.
    """
    return _run(catalog, _Files(path, job), numbers, job, save, progress)


def export_with_pictures(
    catalog: Catalog,
    path: Path,
    destination: Path,
    job: PictureJob,
    write: Callable[[Catalog], object],
) -> PictureResult:
    """Call *write* with a copy of *catalog* whose pictures suit *destination*.

    Pictures that cannot be read keep their link and are reported.
    """
    if job.action not in EXPORT_ACTIONS:
        raise ValueError("Choose a picture action for the export.")

    def save(changed: list[Movie]) -> None:
        by_number = {movie.number: movie for movie in changed}
        movies = [by_number.get(movie.number, movie) for movie in catalog]
        write(Catalog(movies, metadata=catalog.metadata))

    numbers = [movie.number for movie in catalog]
    return _run(catalog, _Files(path, job, destination), numbers, job, save, None)


def export_pictures(
    catalog: Catalog,
    path: Path,
    folder: Path,
    numbers: Iterable[int],
    job: PictureJob,
    progress: Callable[[int, int], bool] | None = None,
) -> PictureResult:
    """Copy pictures into *folder*. Files already there are never replaced."""
    folder = folder.resolve()
    files = _Files(path, job, folder / f"{folder.name}.pictures")
    return _run(catalog, files, numbers, job, lambda _changed: None, progress)


def _run(
    catalog: Catalog,
    files: _Files,
    numbers: Iterable[int],
    job: PictureJob,
    save: Callable[[list[Movie]], object],
    progress: Callable[[int, int], bool] | None,
) -> PictureResult:
    job.check()
    result, stem = PictureResult(), files.source.stem
    files.last_movie = max((movie.number for movie in catalog), default=0)
    files.metadata = catalog.metadata
    changed: list[Movie] = []
    # Movies that share a linked file keep sharing the new one.
    shared: dict[tuple[str, PictureFit | None], tuple[str, str | None] | None] = {}
    original_links: dict[tuple[str, tuple[int, int] | None], str] = {}
    wanted = list(numbers)
    try:
        for done, number in enumerate(wanted):
            if progress is not None and not progress(done, len(wanted)):
                raise PictureWorkCancelled
            original = movie = catalog.get(number)
            for item in _items(original, stem, job):
                if not _wanted(item, job, files.exporting):
                    result.unchanged += 1
                    continue
                try:
                    if _stores_xml_extra(movie, item, job):
                        raise ValueError("XML Extras can only link to pictures.")
                    link = item.holder.picture
                    if job.action == "rename":
                        link = original_links.setdefault(_copy_key(link, files), link)
                    key = link, job.settings.for_row(item.row)
                    own_name = job.naming is not None and job.action != "rename"
                    if item.status == 1 or job.action == "remove" or own_name:
                        outcome = _convert(item, files, job)
                    else:
                        if key not in shared:
                            shared[key] = _convert(item, files, job)
                        outcome = shared[key]
                except (UnidentifiedImageError, Image.DecompressionBombError):
                    result.problems.append(f"{item.label}: The picture is not a supported image.")
                    continue
                except (OSError, SyntaxError, ValueError) as error:
                    if files.writing:
                        raise
                    result.problems.append(f"{item.label}: {error}")
                    continue
                if outcome is None:
                    result.unchanged += 1
                else:
                    movie = _set_picture(movie, item, *outcome)
                    result.changed += 1
            if movie is not original:
                changed.append(movie)
        if job.action == "rename":
            result.renamed = list(
                dict.fromkeys(
                    (link, outcome[0]) for (link, _), outcome in shared.items() if outcome
                )
            )
            if job.expected_renames is not None and tuple(result.renamed) != job.expected_renames:
                raise ValueError("Picture names changed. Review the names again before applying.")
        if changed or files.exporting:
            save(changed)
    except BaseException:
        files.discard()
        raise
    return result


def picture_details(movie: Movie, path: Path, *, stored: str = "Stored in the catalog") -> str:
    """Describe a picture's size, format and place in one line.

    *stored* names the place of a picture that is inside the catalog file.
    """
    files = _Files(path, PictureJob("store"))
    status = picture_status(movie.extras.get("native_picture_base64"), movie.picture, path.stem)
    data, _suffix = _read(_Item(movie.number, movie, None, status, movie), files)
    with Image.open(io.BytesIO(data)) as image:
        size = f"{image.width} × {image.height}  ·  {image.format}"
    place = stored if status == 1 else str(files.find(movie.picture))
    return f"{size}  ·  {max(1, round(len(data) / 1024)):,} KB  ·  {place}"
