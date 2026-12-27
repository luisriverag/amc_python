"""Interface-neutral catalog filtering and poster-source resolution."""

from __future__ import annotations

import base64
import ntpath
import os
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from .model import Movie

VIEW_FILTERS = (
    "All",
    "Loaned",
    "Available",
    "Checked",
    "Unchecked",
    "Missing poster",
    "Missing description",
    "Missing year",
    "Missing rating",
)


def filter_movies(movies: list[Movie], mode: str) -> list[Movie]:
    filters = {
        "All": lambda movie: True,
        "Loaned": lambda movie: bool(movie.borrower),
        "Available": lambda movie: not movie.borrower,
        "Checked": lambda movie: movie.checked,
        "Unchecked": lambda movie: not movie.checked,
        "Missing poster": lambda movie: (
            not movie.picture and not movie.extras.get("native_picture_base64")
        ),
        "Missing description": lambda movie: not movie.description.strip(),
        "Missing year": lambda movie: movie.year is None,
        "Missing rating": lambda movie: movie.rating is None,
    }
    try:
        predicate = filters[mode]
    except KeyError as error:
        raise ValueError(f"unknown movie view filter: {mode}") from error
    return [movie for movie in movies if predicate(movie)]


def file_details(path: Path, metadata: Mapping[str, object]) -> dict[str, str]:
    """Describe a catalog file by name, size and format."""
    kind = path.suffix.casefold().removeprefix(".")
    native = metadata.get("native")
    version = native.get("version", "4.2") if isinstance(native, Mapping) else "4.2"
    try:
        size = f"{path.stat().st_size:,}"
    except OSError:
        size = "-"
    return {
        "File": path.name,
        "Size in bytes": size,
        "Format": f"AMC {version}" if kind == "amc" else kind.upper(),
    }


def poster_source(movie: Movie, catalog_path: Path) -> tuple[str, str] | None:
    embedded = movie.extras.get("native_picture_base64")
    if isinstance(embedded, str) and embedded:
        try:
            base64.b64decode(embedded, validate=True)
        except ValueError:
            pass
        else:
            return ("data", embedded)
    if not movie.picture:
        return None
    resolved = linked_picture_path(movie.picture, catalog_path)
    return ("file", str(resolved)) if resolved is not None else None


@dataclass
class FolderNames:
    """Names found in folders by their folded spelling. None marks a name that several have."""

    below: dict[Path, dict[str, Path | None]] = field(default_factory=dict)
    inside: dict[Path, dict[str, Path | None]] = field(default_factory=dict)
    roots: dict[Path, tuple[Path, ...]] = field(default_factory=dict)


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except (OSError, ValueError):  # Such as a link that is longer than a path can be.
        return False


def linked_picture_path(
    picture: str,
    catalog_path: Path,
    names: FolderNames | None = None,
    allowed: Callable[[Path], bool] | None = None,
    *,
    picture_folders: tuple[Path, ...] = (),
) -> Path | None:
    """Resolve an AMC picture link relative to its catalog, including Windows case.

    Native AMC catalogs commonly contain backslash-separated links created on
    case-insensitive Windows filesystems. Preserve their subdirectory instead
    of falling straight back to the basename, and recover component casing
    when the catalog and picture folder are opened on Linux.

    *names* remembers the catalog roots and folder contents for one operation.
    *allowed* says which files may be used. No other file is looked for on the disk.
    """
    names = names or FolderNames()
    picture = picture.strip().strip('"')
    if not picture:
        return None
    windows_path = PureWindowsPath(picture)
    normalized = Path(picture.replace("\\", "/"))
    path = Path(*windows_path.parts[1:]) if windows_path.drive else normalized
    if catalog_path not in names.roots:
        names.roots[catalog_path] = tuple(
            dict.fromkeys((catalog_path.parent, catalog_path.resolve().parent))
        )
    catalog_roots = names.roots[catalog_path]
    candidates = [path] if path.is_absolute() else [root / path for root in catalog_roots]
    if normalized.is_absolute() and normalized != path:
        candidates.insert(0, normalized)
    if windows_path.is_absolute():
        for root in catalog_roots:
            parent_name = _fold(root.name)
            for index, part in enumerate(windows_path.parts):
                if _fold(part) == parent_name and index + 1 < len(windows_path.parts):
                    candidates.append(root.joinpath(*windows_path.parts[index + 1 :]))
                    break

    def find(candidate: Path, roots: tuple[Path, ...]) -> Path | None:
        if allowed is not None and not allowed(candidate):
            return None
        if _is_file(candidate):
            return candidate
        for root in roots:
            try:
                relative = candidate.relative_to(root)
            except ValueError:
                continue
            recovered = _case_insensitive_path(root, relative, names, allowed)
            if recovered is not None and _is_file(recovered):
                return recovered
        return None

    for candidate in candidates:
        if found := find(candidate, catalog_roots + picture_folders):
            return found

    # Drive and parent directories can change while the AMC picture folder
    # and its internal layout stay intact. Prefer that suffix to a loose file
    # with the same basename. Avoid a recursive scan of large poster libraries.
    if folder_link := _amc_picture_suffix(windows_path, catalog_path):
        part, *suffix = folder_link
        for root in catalog_roots:
            if found := find(root.joinpath(part, *suffix), (root,)):
                return found
        matches = set()
        for root in picture_folders:
            relative = suffix if _fold(root.name) == _fold(part) else (part, *suffix)
            if found := find(root.joinpath(*relative), (root,)):
                matches.add(found.resolve())
        if matches:
            return matches.pop() if len(matches) == 1 else None

    for root in catalog_roots:
        if found := find(root / windows_path.name, (root,)):
            return found
    # Some AMC catalogs retain a stale relative folder after the catalog and
    # its picture directory are moved together. As a final bounded fallback,
    # locate the stored basename below the catalog directory. Never guess when
    # more than one matching file exists.
    for root in catalog_roots:
        if root not in names.below:
            names.below[root] = _descendant_names(root)
        recovered = names.below[root].get(_fold(windows_path.name))
        if recovered is not None and (allowed is None or allowed(recovered)):
            return recovered
    return None


def _amc_picture_suffix(link: PureWindowsPath, catalog: Path) -> tuple[str, ...]:
    """Retain the picture directory and any subfolders under it after a move."""
    if len(link.parts) == 1 and not link.anchor and link.name != "..":
        return (catalog.stem + ".amc_pics", link.name)
    for index in range(len(link.parts) - 2, -1, -1):
        if _fold(link.parts[index]).endswith(".amc_pics"):
            suffix = link.parts[index:]
            return () if ".." in suffix else suffix
    return ()


def _case_insensitive_path(
    root: Path, relative: Path, names: FolderNames, allowed: Callable[[Path], bool] | None
) -> Path | None:
    current = root
    for part in relative.parts:
        if part in ("", "."):
            continue
        if part == "..":
            return None
        if current not in names.inside:
            if not current.is_dir():
                return None
            try:
                names.inside[current] = _child_names(current)
            except OSError:
                return None
        match = names.inside[current].get(_fold(part))
        if match is None or (allowed is not None and not allowed(match)):
            return None
        current = match
    return current


def _child_names(folder: Path) -> dict[str, Path | None]:
    found: dict[str, Path | None] = {}
    for name in os.listdir(folder):
        folded = _fold(name)
        found[folded] = None if folded in found else folder / name
    return found


def _descendant_names(
    root: Path, *, max_depth: int = 4, max_entries: int = 10_000
) -> dict[str, Path | None]:
    """Return the files under *root* by case/Unicode-insensitive basename, within bounds."""
    found: dict[str, Path | None] = {}
    entries = 0
    try:
        for directory, subdirectories, filenames in os.walk(root, followlinks=False):
            relative = Path(directory).relative_to(root)
            if len(relative.parts) >= max_depth:
                subdirectories.clear()
            entries += len(subdirectories) + len(filenames)
            if entries > max_entries:
                return {}
            for filename in filenames:
                name = _fold(filename)
                found[name] = None if name in found else Path(directory) / filename
    except OSError:
        return {}
    return found


def _fold(value: str) -> str:
    return unicodedata.normalize("NFC", value).casefold()


COLOR_TAGS = (
    ("No tag", ""),
    ("Red", "#ed1c24"),
    ("Orange", "#ff7f27"),
    ("Yellow", "#fff200"),
    ("Lime", "#b5e61d"),
    ("Green", "#22b14c"),
    ("Cyan", "#1ceeee"),
    ("Sky blue", "#40b0ff"),
    ("Lavender", "#a080ff"),
    ("Pink", "#ff60e0"),
    ("Purple", "#d00ee0"),
    ("Brown", "#b98657"),
    ("Gray", "#999999"),
)


def tag_name(movie: Movie) -> str:
    """Return the name of the color tag, or its number when the program has no name for it."""
    tag = movie.color_tag or 0
    return COLOR_TAGS[tag][0] if 0 < tag < len(COLOR_TAGS) else str(tag) if tag else ""


def color_tint(color: str) -> str:
    """Return a light version of a tag color, which dark text can be read on."""
    rgb = [int(color[start : start + 2], 16) for start in (1, 3, 5)]
    return "#" + "".join(f"{round(255 * 0.76 + channel * 0.24):02x}" for channel in rgb)


PICTURE_STATUS = {
    1: "1 - Picture stored in catalog",
    2: "2 - Picture copied in catalog folder",
    3: "3 - Picture copied in pictures folder",
    4: "4 - External picture with relative link",
    5: "5 - External picture with absolute link",
    6: "6 - No picture",
}


def picture_status(embedded: object, linked: object, catalog_name: str = "") -> int:
    """Classify a picture the way AMC does. The number is a key of `PICTURE_STATUS`."""
    if embedded:
        return 1
    if not isinstance(linked, str) or not linked:
        return 6
    if ntpath.basename(linked) == linked:
        return 2
    folder = (catalog_name + "_pics\\").lower()
    if catalog_name and linked.replace("/", "\\").lower().startswith(folder):
        return 3
    return 5 if ntpath.splitdrive(linked)[0] or linked[0] in "/\\" else 4
