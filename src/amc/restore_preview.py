"""Say what a restore would change, before anything is written."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .catalog import Catalog
from .model import Movie
from .picture_access import PictureAccess, leaves_folder
from .presentation import FolderNames, linked_picture_path
from .storage import load
from .supplementary import extra_picture, supplementary_rows
from .write_guard import Revision, revision

_NAMES = 5


@dataclass(frozen=True)
class RestorePreview:
    source: Path
    movies: int
    current: int | None  # None when the current file cannot be used.
    back: tuple[str, ...]
    lost: tuple[str, ...]
    changed: int
    other_data: bool
    missing_pictures: int
    outside_pictures: int  # Links that a server does not follow.
    disk_changed: bool
    revision: Revision

    @property
    def same(self) -> bool:
        return (
            self.current is not None
            and not self.disk_changed
            and not (self.back or self.lost or self.changed or self.other_data)
        )

    def lines(self, say: Callable[[str], str] = str) -> list[str]:
        """Describe the changes. *say* translates each sentence."""
        result = [say("The backup has {count} movies.").format(count=self.movies)]
        if self.current is None:
            result.append(say("The current file is missing or cannot be read."))
        else:
            result.append(say("The current catalog has {count} movies.").format(count=self.current))
            for names, text in (
                (self.lost, "Movies that would be removed: {count}."),
                (self.back, "Movies that would come back: {count}."),
            ):
                if names:
                    result.append(say(text).format(count=len(names)) + " " + _some(names))
            if self.changed:
                result.append(say("Movies that would change: {count}.").format(count=self.changed))
            if self.other_data:
                result.append(say("Other catalog data, such as fields or loans, would change."))
            if self.same:
                result.append(say("The backup has the same content as the current catalog."))
        if self.disk_changed:
            result.append(say("Another program changed the current file after it was opened."))
        if self.missing_pictures:
            result.append(
                say("Picture files that are not found: {count}.").format(
                    count=self.missing_pictures
                )
            )
        if self.outside_pictures:
            result.append(
                say("Pictures outside the folders of this server: {count}.").format(
                    count=self.outside_pictures
                )
            )
        result.append(say("The current file is kept as a backup first."))
        return result

    def text(self, say: Callable[[str], str] = str) -> str:
        return "\n".join(self.lines(say))


def _some(names: tuple[str, ...]) -> str:
    shown = ", ".join(names[:_NAMES])
    return f"({shown}{', …' if len(names) > _NAMES else ''})"


def _by_identity(catalog: Catalog, use_ids: bool) -> dict[object, Movie]:
    return {
        (catalog.movie_id(movie.number) if use_ids else movie.number): movie for movie in catalog
    }


def missing_pictures(
    catalog: Catalog, path: Path, access: PictureAccess | None = None
) -> tuple[int, int]:
    """Count linked pictures of movies and Extras without a file, and links not followed.

    With *access*, a link that leaves the allowed folders counts apart, whether or not its file
    exists. Nothing outside the folders is looked for.
    """
    names = FolderNames()
    found: dict[str, bool] = {}
    missing = outside = 0
    allowed = None if access is None else access.allows
    for movie in catalog:
        for holder in (movie, *(extra_picture(movie, row) for row in supplementary_rows(movie))):
            link = holder.picture
            if not link or holder.extras.get("native_picture_base64"):
                continue
            if link not in found:
                found[link] = linked_picture_path(link, path, names, allowed) is not None
            if not found[link]:
                if access is not None and leaves_folder(link):
                    outside += 1
                else:
                    missing += 1
    return missing, outside


def preview_restore(
    path: Path,
    source: Path,
    current: Catalog | None = None,
    known: Revision = None,
    access: PictureAccess | None = None,
) -> RestorePreview:
    """Compare a backup with the current catalog. Raises when the backup cannot be read."""
    from .backups import UNREADABLE
    from .identity import KEY

    if source.suffix.casefold() == ".zip":
        raise ValueError(
            "This is a portable archive. Restore it to a new folder with Portable Collection."
        )
    backup = load(source)
    found = revision(path)
    disk_changed = current is not None and known is not None and found != known
    if current is None:
        try:
            current = load(path)
        except UNREADABLE:
            pass
    back: list[str] = []
    lost: list[str] = []
    changed, other_data = 0, False
    if current is not None:
        use_ids = KEY in current.metadata and KEY in backup.metadata
        now, then = _by_identity(current, use_ids), _by_identity(backup, use_ids)

        def names(keys, movies):
            return [f"#{movies[key].number} {movies[key].display_title()}" for key in keys]

        lost = names([key for key in now if key not in then], now)
        back = names([key for key in then if key not in now], then)
        changed = sum(then[key] != movie for key, movie in now.items() if key in then)
        other_data = current.metadata != backup.metadata
    missing, outside = missing_pictures(backup, path, access)
    return RestorePreview(
        source=source,
        movies=len(backup),
        current=None if current is None else len(current),
        back=tuple(back),
        lost=tuple(lost),
        changed=changed,
        other_data=other_data,
        missing_pictures=missing,
        outside_pictures=outside,
        disk_changed=disk_changed,
        revision=found,
    )
