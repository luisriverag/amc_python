"""Decide which linked picture files the web and MCP servers may read.

A catalog can link to any file. The desktop follows those links for the person who opened the
catalog. A server answers other people, so it reads linked pictures only below the catalog
folder and below the folders that the person who runs it named.
"""

from __future__ import annotations

import io
import ntpath
import os
import posixpath
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath, PureWindowsPath

from PIL import Image

from .model import Movie
from .presentation import FolderNames, linked_picture_path, poster_source

OPTION = "--picture-folder"
VARIABLE = "AMC_WEB_PICTURE_FOLDERS"
FOLDER_HELP = (
    "also show linked pictures below this folder (can be repeated; the "
    f"{VARIABLE} environment variable adds more folders). Without it, only pictures below the "
    "catalog folder are shown"
)
OUTSIDE = (
    "The picture is outside the catalog folder. The person who runs the server can allow its "
    f"folder with {OPTION} FOLDER."
)
_FORMATS = ("JPEG", "PNG", "GIF", "BMP", "WEBP", "TIFF", "ICO", "AVIF")


def picture_folders(
    option: Iterable[Path] | None, environment: Mapping[str, str] = os.environ
) -> tuple[Path, ...]:
    """Return the allowed folders of the option and the environment variable."""
    found = []
    values = [part for part in environment.get(VARIABLE, "").split(os.pathsep) if part.strip()]
    for source, folder in [(OPTION, Path(item)) for item in option or ()] + [
        (VARIABLE, Path(item.strip())) for item in values
    ]:
        if not folder.is_dir():
            raise ValueError(f"{source}: this folder does not exist: {folder}")
        found.append(folder.resolve())
    return tuple(dict.fromkeys(found))


def foreign_share(path: PurePath, roots: Iterable[PurePath]) -> bool:
    """Tell whether a Windows path is on a network share or device that no folder is on.

    Windows signs in to a share as soon as a program looks for a file there.
    """
    drive = path.drive.replace("/", "\\").casefold()
    return drive.startswith("\\\\") and all(
        root.drive.replace("/", "\\").casefold() != drive for root in roots
    )


@dataclass(frozen=True)
class PictureAccess:
    """The linked pictures of one catalog that a server may read."""

    catalog: Path
    folders: tuple[Path, ...] = ()

    def roots(self) -> tuple[Path, ...]:
        return (self.catalog.resolve().parent, *self.folders)

    def allows(self, path: Path) -> bool:
        """Tell whether a file is below an allowed folder, after following links and ``..``."""
        roots = self.roots()
        if foreign_share(path, roots):
            return False
        try:
            real = path.resolve()
            if any(real.is_relative_to(root) for root in roots):
                return True
            # A disk can ignore case, or have two names for one folder.
            marks = {_mark(root) for root in roots} - {None}
            return any(_mark(parent) in marks for parent in real.parents)
        except (OSError, RuntimeError, ValueError):
            return False

    def find(self, link: str, names: FolderNames | None = None) -> Path | None:
        """Return the file of a link, or None when it is missing or not allowed."""
        found = linked_picture_path(
            link, self.catalog, names, self.allows, picture_folders=self.folders
        )
        return None if found is None else found.resolve()

    def keeps(self, link: str) -> bool:
        """Tell whether a default link is used. One that leaves the folder is not looked for."""
        return leaves_folder(link) or self.find(link) is not None

    def source(self, movie: Movie, names: FolderNames | None = None) -> tuple[str, str] | None:
        """Return the stored data or the allowed file of a movie's picture."""
        stored = poster_source(Movie(extras=movie.extras), self.catalog)
        if stored is not None or not movie.picture:
            return stored
        found = self.find(movie.picture, names)
        return None if found is None else ("file", str(found))

    def refuses(self, movie: Movie, names: FolderNames | None = None) -> bool:
        """Tell whether a picture is not shown because its link leaves the catalog folder.

        This depends on the link alone, so that nobody learns which other files exist.
        """
        return leaves_folder(movie.picture) and self.source(movie, names) is None


def _mark(path: Path) -> tuple[int, int] | None:
    try:
        status = path.stat()
    except OSError:
        return None
    return status.st_dev, status.st_ino


def leaves_folder(link: str) -> bool:
    """Tell whether a link names a place outside the catalog folder by itself."""
    text = link.strip().strip('"')
    windows = PureWindowsPath(text)
    if windows.drive or windows.root or text.startswith("/"):
        return True
    return posixpath.normpath(text.replace("\\", "/")).split("/")[0] == ".."


def public_link(link: str) -> str:
    """Return what readers may see of a picture link: no folder outside the catalog folder."""
    if not leaves_folder(link):
        return link
    return ntpath.basename(link.strip().strip('"').rstrip("\\/")).rpartition(":")[2] or "picture"


def checked_image(data: bytes, max_pixels: int) -> str:
    """Return the MIME type of real picture data. Raise a ValueError for anything else."""
    Image.init()
    known = tuple(name for name in _FORMATS if name in Image.OPEN)
    try:
        with Image.open(io.BytesIO(data), formats=known) as image:
            width, height = image.size
            # Many phones save this kind of JPEG with several pictures.
            kind = "image/jpeg" if image.format == "MPO" else Image.MIME.get(image.format or "")
            if 0 < width * height <= max_pixels:
                image.verify()
    except Exception as error:  # Pillow has many errors for damaged files.
        raise ValueError("poster is not a supported image") from error
    if width <= 0 or height <= 0 or width * height > max_pixels:
        raise ValueError("poster exceeds the web pixel limit")
    if kind is None:
        raise ValueError("poster image type is unknown")
    return kind
