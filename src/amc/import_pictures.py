"""Store, copy or link the pictures of movies that an import adds."""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from pathlib import Path

from .catalog import Catalog
from .identity import without_identities
from .model import Movie
from .picture_tools import PictureJob, PictureResult, PictureSettings, convert_pictures
from .supplementary import supplementary_rows

# What to do with each picture. The original program has the same list.
IMPORT_PICTURES = {
    "": "Keep pictures as they are",
    "store": "Store in the catalog",
    "catalog_folder": "Copy to the catalog folder",
    "catalog_folder_linked": "Copy to the catalog folder, but keep stored pictures stored",
    "pictures_folder": "Copy to the pictures folder",
    "pictures_folder_linked": "Copy to the pictures folder, but keep stored pictures stored",
    "absolute": "Link with a full path",
    "relative": "Link with a relative path",
    "remove": "Leave pictures out",
}
_LINKED = "_linked"


@dataclass(frozen=True)
class ImportPictures:
    """The choice for movie pictures and for Extra pictures."""

    movies: str = ""
    extras: str = ""
    # Read linked files only from the catalog folder. The web server sets this.
    inside_only: bool = False
    folders: tuple[Path, ...] = ()
    settings: PictureSettings = PictureSettings()

    def __post_init__(self) -> None:
        if self.movies not in IMPORT_PICTURES or self.extras not in IMPORT_PICTURES:
            raise ValueError("Choose what to do with the pictures.")

    def __bool__(self) -> bool:
        return bool(self.movies or self.extras)


def _job(choice: str, include: str, rule: ImportPictures) -> PictureJob:
    sources = frozenset({"stored", "copied", "linked"})
    if choice.endswith(_LINKED):
        choice = choice.removesuffix(_LINKED)
        sources -= {"stored"}
    return PictureJob(
        choice,
        sources,
        include,
        inside_only=rule.inside_only,
        folders=rule.folders,
        settings=rule.settings,
    )


def place_pictures(
    path: Path,
    incoming: Catalog,
    choice: ImportPictures,
    movies: Collection[int],
    extras: Collection[int],
    save: Callable[[Catalog], object],
) -> PictureResult:
    """Change the pictures of the movies at these positions, then call *save* once.

    *path* is the catalog that gets the movies. New files are removed again when *save* fails.
    Pictures that cannot be read keep their link and are reported.
    """
    originals = list(incoming)
    total = PictureResult()

    def run(current: list[Movie], steps: list[tuple[str, str, Collection[int]]]) -> None:
        if not steps:
            save(
                Catalog(
                    (replace(new, number=old.number) for new, old in zip(current, originals)),
                    metadata=incoming.metadata,
                )
            )
            return
        (include, action, positions), *rest = steps
        saved = False

        def next_step(changed: list[Movie]) -> None:
            nonlocal saved
            saved = True
            by_number = {movie.number: movie for movie in changed}
            run([by_number.get(movie.number, movie) for movie in current], rest)

        if action:
            result = convert_pictures(
                Catalog(current, metadata=without_identities(incoming.metadata)),
                path,
                [position + 1 for position in sorted(positions)],
                _job(action, include, choice),
                next_step,
            )
            total.changed += result.changed
            total.unchanged += result.unchanged
            total.problems += [_named(problem, originals) for problem in result.problems]
        if not saved:
            run(current, rest)

    # Positions stand in for the numbers, which can be missing or repeated in a file.
    numbered = [replace(movie, number=index) for index, movie in enumerate(originals, 1)]
    run(numbered, [("movies", choice.movies, movies), ("extras", choice.extras, extras)])
    return total


def _named(problem: str, originals: list[Movie]) -> str:
    """Show the number of the file, or its row, in place of the working number."""
    label, separator, rest = problem.partition(" ")
    number = originals[int(label.removeprefix("#")) - 1].number
    return f"#{number}{separator}{rest}" if number else f"Row {label[1:]}{separator}{rest}"


def move_links(movie: Movie, relink: Callable[[str], str]) -> Movie:
    """Rewrite the picture links of Extras, so that they work from another catalog."""
    for row in supplementary_rows(movie):
        if not row.picture or (row.fragment is None and _stored(movie, row.index)):
            continue
        link = relink(row.picture)
        if link != row.picture:
            movie = row.update(movie, row.title, row.description, link)
    return movie


def _stored(movie: Movie, index: int) -> bool:
    return bool(movie.extras["native_supplementary_records"][index].get("picture_base64"))
