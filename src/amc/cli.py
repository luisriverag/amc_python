"""Command-line interface for managing catalogs."""

from __future__ import annotations

import argparse
import codecs
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import overload

from . import proxy
from .application import CatalogService
from .backups import list_copies
from .catalog import Catalog
from .charts import CHARTS, export_bytes
from .cli_backups import BACKUP_COMMANDS, add_backup_commands, run_backup_command
from .cli_fields import add_fields_command, run_fields_command
from .cli_import import (
    add_jellyfin_command,
    add_match_arguments,
    add_metadata_argument,
    print_notes,
    run_jellyfin,
    show_preview,
)
from .cli_scripts import (
    SCRIPT_COMMANDS,
    add_scope_options,
    add_script_commands,
    chosen_numbers,
    run_script_command,
)
from .cli_search import (
    add_expression_argument,
    add_search_help,
    matching_movies,
    print_search_help,
)
from .cli_sync import add_sync_commands, run_sync, run_sync_start
from .collection_stats import count_by, find_field, rows_text, table_rows
from .csv_export import layout_from_text
from .csv_format import DATE_ORDERS, EXTRA_SEPARATOR, csv_format_from_text, parse_separator
from .csv_sources import AUTO
from .errors import CatalogError
from .extras_view import EXTRA_ORDER_FIELDS, keys_from_text
from .filename_rules import STANDARD_RULES, clean_filename, read_rules
from .grouping import (
    GROUP_FORMATS,
    GROUP_ROUNDINGS,
    group_fields,
    group_movies,
    group_options,
)
from .import_pictures import IMPORT_PICTURES, ImportPictures
from .import_plan import EXTRAS_EXISTING, ImportPlan, parse_rows, reject_collisions, update_fields
from .inspection import DEFAULT_MAX_INSPECT_BYTES, inspect_catalog, validate_catalog
from .media import (
    DEFAULT_DISK_TAG_PATTERN,
    DEFAULT_MEDIA_EXTENSIONS,
    attach_media_pictures,
    discover_media,
    merge_media_parts,
    movie_from_media,
)
from .media_fields import fill_media_fields
from .media_import import (
    DUPLICATES,
    MEDIA_FIELDS,
    NUMBERING,
    SIZE_UNITS,
    STANDARD_FIELDS,
    MediaChoices,
    chosen_fields,
    parse_fields,
)
from .model import Movie
from .native import NativeReadLimits, NativeWriteLimits
from .omdb import (
    DEFAULT_MAX_POSTER_BYTES,
    fetch_omdb_record,
    fetch_poster,
    imdb_id_from_url,
    poster_url_from_omdb,
    preview_omdb_update,
)
from .omdb import DEFAULT_TIMEOUT as DEFAULT_OMDB_TIMEOUT
from .picture_names import EXTRA_PARTS, MOVIE_PARTS, PREFIXES, PictureNaming
from .picture_tools import (
    ACTIONS,
    EXPORT_ACTIONS,
    INCLUDE,
    SOURCES,
    STORAGE,
    PictureJob,
    PictureResult,
)
from .script_pictures import SCRIPT_PICTURES, apply_previews
from .script_versions import recover
from .scripts import (
    ScriptMergePreview,
    configure_script,
    discover_scripts,
    inspect_script,
    load_script_configuration,
    save_script_configuration,
)
from .search_sites import DEFAULT_SITES, read_sites, search_links
from .sorting import SortKey, parse_sort
from .sql_export import sql_layout_from_text
from .storage import _atomic_binary, default_catalog_path
from .title_display import (
    ARTICLE_CHOICES,
    DEFAULT_ARTICLES,
    TITLE_CHOICES,
    TitleStyle,
    article_words,
    check_style,
    shown_title,
    use_title_style,
)

EXIT_SUCCESS = 0
EXIT_INVALID_CATALOG = 1
EXIT_ERROR = 2


@overload
def _parse_crop(text: str) -> tuple[int, int, int, int]: ...
@overload
def _parse_crop(text: None) -> None: ...
def _parse_crop(text: str | None) -> tuple[int, int, int, int] | None:
    """Parse a ``--crop X,Y,WIDTH,HEIGHT`` option into four integers."""
    if text is None:
        return None
    try:
        parts = tuple(int(value) for value in text.split(","))
    except ValueError as error:
        raise ValueError("crop must be X,Y,WIDTH,HEIGHT integers") from error
    if len(parts) != 4:
        raise ValueError("crop must be X,Y,WIDTH,HEIGHT integers")
    return parts


def _parse_picture_assignments(assignments: list[str]) -> dict[int, str | Path]:
    """Parse repeated ``--assign NUMBER=PATH`` options into a mapping."""
    parsed: dict[int, str | Path] = {}
    for assignment in assignments:
        if "=" not in assignment:
            raise ValueError(f"invalid picture assignment: {assignment!r}")
        number_text, path_text = assignment.split("=", 1)
        try:
            number = int(number_text)
        except ValueError as error:
            raise ValueError(f"invalid movie number: {number_text!r}") from error
        if number in parsed:
            raise ValueError(f"movie number assigned more than once: {number}")
        parsed[number] = Path(path_text)
    return parsed


def _parse_picture_crops(crops: list[str]) -> dict[int, tuple[int, int, int, int]]:
    """Parse repeated ``--crop-for NUMBER=X,Y,WIDTH,HEIGHT`` options."""
    parsed: dict[int, tuple[int, int, int, int]] = {}
    for entry in crops:
        if "=" not in entry:
            raise ValueError(f"invalid crop assignment: {entry!r}")
        number_text, crop_text = entry.split("=", 1)
        try:
            number = int(number_text)
        except ValueError as error:
            raise ValueError(f"invalid movie number: {number_text!r}") from error
        if number in parsed:
            raise ValueError(f"movie number cropped more than once: {number}")
        parsed[number] = _parse_crop(crop_text)
    return parsed


def _add_export_scope_arguments(export_parser: argparse.ArgumentParser) -> None:
    """Shared "movies to include" scope and export-time sort, for every export command.

    Matches upstream's Export dialog (`docs/IMPLEMENTATION_PLAN.md` D6):
    "checked" scopes to checked movies the same way the desktop's Checked
    view filter does; "selected"/"visible" have no CLI equivalent since
    there is no interactive selection here. ``--expression`` narrows the scope.
    """
    export_parser.add_argument(
        "--scope",
        choices=("all", "checked"),
        default="all",
        help="movies to include: all movies, or only checked ones (default: all)",
    )
    add_expression_argument(export_parser)
    export_parser.add_argument(
        "--sort-by",
        metavar="FIELDS",
        help="up to three fields to sort by, such as year:desc,title or custom:Shelf",
    )
    export_parser.add_argument(
        "--sort-reverse", action="store_true", help="reverse the whole sort order"
    )


def _add_naming_arguments(parser: argparse.ArgumentParser) -> None:
    names = parser.add_argument_group("file names")
    names.add_argument(
        "--movie-name",
        metavar="FIELD",
        help=f"movie part: {', '.join(key or 'none' for key in MOVIE_PARTS)} or custom:TAG",
    )
    names.add_argument("--extra-name", choices=[key or "none" for key in EXTRA_PARTS])
    names.add_argument("--name-prefix", choices=[key or "none" for key in PREFIXES])
    names.add_argument("--prefix-separator", metavar="TEXT")
    names.add_argument("--extra-separator", metavar="TEXT")
    names.add_argument("--leading-zeros", action="store_true", help="pad movie and Extra numbers")


def _picture_naming(args: argparse.Namespace) -> PictureNaming | None:
    """Return the chosen names, or None when no naming option was given."""

    def part(value: str | None, default: str) -> str:
        return default if value is None else "" if value == "none" else value

    given = (args.movie_name, args.extra_name, args.name_prefix)
    separators = (args.prefix_separator, args.extra_separator)
    if all(value is None for value in (*given, *separators)) and not args.leading_zeros:
        return None
    return PictureNaming(
        part(args.name_prefix, ""),
        part(args.movie_name, "number"),
        part(args.extra_name, "number"),
        "_" if args.prefix_separator is None else args.prefix_separator,
        "_" if args.extra_separator is None else args.extra_separator,
        args.leading_zeros,
    )


def _export_picture_job(args: argparse.Namespace) -> PictureJob | None:
    if args.pictures == "keep":
        return None
    sources = frozenset(args.picture_source or SOURCES)
    return PictureJob(args.pictures.replace("-", "_"), sources, args.picture_include)


def _report_pictures(result: PictureResult | None) -> None:
    if result is not None:
        print("Pictures: " + result.summary(done=True))
        for problem in result.problems:
            print(problem, file=sys.stderr)


def _export_scope_movies(catalog: Catalog, args: argparse.Namespace) -> list[Movie] | None:
    """Return the movies of ``--scope`` and ``--expression``, or None for the whole catalog."""
    if args.scope == "all" and not args.expression:
        return None
    movies = [movie for movie in catalog if args.scope == "all" or movie.checked]
    return matching_movies(args, catalog, movies)


def _export_sort(args: argparse.Namespace) -> tuple[SortKey, ...] | None:
    return None if args.sort_by is None else parse_sort(args.sort_by)


def _field_statistics(
    args: argparse.Namespace, catalog: Catalog, movies: list[Movie] | None
) -> int:
    """Count movies by one field. Print the numbers or save them to a file."""
    if args.chart and args.output is None:
        raise ValueError("Choose a file with --output for the chart.")
    breakdown = count_by(
        catalog if movies is None else movies,
        catalog.metadata,
        find_field(catalog.metadata, args.by),
        group=not args.every_value,
        empty_months=not args.hide_empty_months,
    )
    if args.output is not None:
        if args.output.resolve() == args.catalog.resolve():
            raise ValueError("Choose another file. --output is the catalog.")
        data = export_bytes(
            breakdown, args.output.suffix, args.chart or "auto", source=args.catalog.name
        )
        with _atomic_binary(args.output) as stream:
            stream.write(data)
    if args.as_json:
        rows = [
            {"value": row.name(), "kind": row.kind, "movies": row.count} for row in breakdown.rows
        ]
        result = {"field": breakdown.field.key, "movies": breakdown.movies, "rows": rows}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif args.output is not None:
        print(f"Saved {args.output}")
    else:
        print(rows_text(table_rows(breakdown)))
    return EXIT_SUCCESS


def _print_groups(args: argparse.Namespace, catalog: Catalog) -> int:
    """Print the groups of a field, with their movies."""
    known = group_fields(catalog.metadata)
    wanted = args.field.strip().casefold()
    field = next(
        (item for name, item in known.items() if wanted in {name.casefold(), item.key.casefold()}),
        None,
    )
    if field is None:
        raise ValueError(f"Unknown group field: {args.field[:80]!r}.")
    options = group_options(
        {
            "format": args.by,
            "rounding": args.round,
            "separator": args.separator,
            "drop_notes": args.remove_notes,
            "by_count": args.sort_by_count,
            "gather_singles": args.join_single,
        }
    )
    movies = matching_movies(args, catalog, catalog)
    found = group_movies(movies, catalog.metadata, field, options, catalog_name=args.catalog.stem)
    if args.as_json:
        rows = [
            {
                "value": "" if group.kind != "value" else group.key,
                "kind": group.kind,
                "movies": [movie.number for movie in group.movies],
            }
            for group in found
        ]
        print(json.dumps({"field": field.key, "groups": rows}, ensure_ascii=False))
        return EXIT_SUCCESS
    for group in found:
        print(group.text(options))
        for movie in group.movies:
            print(f"{movie.number:>5}  {shown_title(movie)}")
    return EXIT_SUCCESS


def _print_search_links(args: argparse.Namespace, catalog: Catalog) -> int:
    sites = read_sites(args.sites) if args.sites is not None else DEFAULT_SITES
    links = search_links(sites, catalog.get(args.number), catalog.metadata)
    if args.as_json:
        print(json.dumps(dict(links), ensure_ascii=False))
    else:
        for name, address in links:
            print(f"{name}: {address}")
    return EXIT_SUCCESS


# Command line names of the choices that copy a picture or change its link.
_MEDIA_PICTURE_COPIES = {
    "relative": "relative",
    "catalog-folder": "catalog_folder",
    "pictures-folder": "pictures_folder",
}


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="amc", description="Portable Ant Movie Catalog")
    result.add_argument("--catalog", "-c", type=Path, default=default_catalog_path())
    result.add_argument(
        "--show-title",
        choices=("standard", *(name.replace("_", "-") for name in TITLE_CHOICES if name)),
        help="title to show and sort by (default: standard)",
    )
    result.add_argument(
        "--show-title-template",
        default="",
        metavar="TEXT",
        help="custom title for --show-title template, such as '[OriginalTitle] - [Year]'",
    )
    result.add_argument(
        "--articles",
        choices=("keep", *(name for name in ARTICLE_CHOICES if name)),
        default="keep",
        help="ignore articles such as The when sorting, or show them at the end",
    )
    result.add_argument(
        "--article-words", metavar="WORDS", help="articles for --articles, separated by commas"
    )
    result.add_argument("--proxy", metavar="PROXY", help=proxy.OPTION_HELP)
    commands = result.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list movies")
    add_expression_argument(listing)
    listing.add_argument("--json", action="store_true", dest="as_json")
    find = commands.add_parser("search", help="search movie metadata")
    find.add_argument("query", nargs="?")
    add_expression_argument(
        find, "an expression, such as '[Year] >= 2000'. The search-help command lists the parts"
    )
    find.add_argument(
        "--field", help="restrict the search to one movie field (default: several common fields)"
    )
    find.add_argument(
        "--whole-field",
        action="store_true",
        help="require an exact match instead of a substring",
    )
    find.add_argument(
        "--reverse",
        action="store_true",
        help="return movies that do NOT match instead of ones that do",
    )
    find.add_argument("--json", action="store_true", dest="as_json")
    add_search_help(commands)
    add = commands.add_parser("add", help="add a movie")
    add.add_argument("title")
    add.add_argument("--year", type=int)
    add.add_argument("--director", default="")
    remove = commands.add_parser("remove", help="remove a movie")
    remove.add_argument("number", type=int)
    loan_out = commands.add_parser("loan-out", help="check out a movie to a borrower")
    loan_out.add_argument("number", type=int)
    loan_out.add_argument("borrower")
    loan_out.add_argument("--include-media-label", action="store_true")
    loan_out.add_argument("--include-native-number", action="store_true")
    loan_in = commands.add_parser("loan-in", help="check in a loaned movie")
    loan_in.add_argument("number", type=int)
    loan_in.add_argument("--include-media-label", action="store_true")
    loan_in.add_argument("--include-native-number", action="store_true")
    loan_history = commands.add_parser("loan-history", help="show loan history")
    loan_history.add_argument("--json", action="store_true", dest="as_json")
    loan_export = commands.add_parser(
        "loan-history-export", help="export upstream-style tab-separated loan history"
    )
    loan_export.add_argument("destination", type=Path)
    loan_export.add_argument("--catalog-name")
    borrower_list = commands.add_parser("borrowers", help="list borrower names")
    borrower_list.add_argument("--json", action="store_true", dest="as_json")
    borrower_add = commands.add_parser("borrower-add", help="add a borrower name")
    borrower_add.add_argument("name")
    borrower_remove = commands.add_parser("borrower-remove", help="remove an unused borrower name")
    borrower_remove.add_argument("name")
    borrower_remove.add_argument(
        "--return-movies", action="store_true", help="check in the movies on loan to this borrower"
    )
    picture_set = commands.add_parser("picture-set", help="link or embed a movie picture")
    picture_set.add_argument("number", type=int)
    picture_set.add_argument("source", type=Path)
    picture_set_storage = picture_set.add_mutually_exclusive_group()
    picture_set_storage.add_argument("--embed", action="store_true")
    picture_set_storage.add_argument(
        "--storage",
        choices=[name.replace("_", "-") for name in STORAGE],
        help="store or copy the picture, or link to it (default: link)",
    )
    picture_set.add_argument("--max-bytes", type=int, default=64 * 1024 * 1024)
    picture_set.add_argument("--max-pixels", type=int, default=40_000_000)
    picture_set.add_argument(
        "--crop",
        metavar="X,Y,WIDTH,HEIGHT",
        help="crop an embedded picture before storing it",
    )
    picture_set_many = commands.add_parser(
        "picture-set-many",
        help="link or embed pictures for multiple movies in one atomic write",
    )
    picture_set_many.add_argument(
        "--assign",
        action="append",
        default=[],
        required=True,
        metavar="NUMBER=PATH",
        help="assign a picture source to a movie number; may be repeated",
    )
    picture_set_many_storage = picture_set_many.add_mutually_exclusive_group()
    picture_set_many_storage.add_argument("--embed", action="store_true")
    picture_set_many_storage.add_argument(
        "--storage",
        choices=[name.replace("_", "-") for name in STORAGE],
        help="store or copy the picture, or link to it (default: link)",
    )
    picture_set_many.add_argument("--max-bytes", type=int, default=64 * 1024 * 1024)
    picture_set_many.add_argument("--max-pixels", type=int, default=40_000_000)
    picture_set_many.add_argument(
        "--crop",
        metavar="X,Y,WIDTH,HEIGHT",
        help="crop every embedded picture using the same rectangle, unless "
        "overridden per movie with --crop-for",
    )
    picture_set_many.add_argument(
        "--crop-for",
        action="append",
        default=[],
        metavar="NUMBER=X,Y,WIDTH,HEIGHT",
        help="crop one movie's embedded picture with its own rectangle, "
        "overriding --crop for that movie; may be repeated",
    )
    picture_clear = commands.add_parser("picture-clear", help="remove one or more movie pictures")
    picture_clear.add_argument("numbers", type=int, nargs="+")
    pictures_export = commands.add_parser(
        "export-pictures", help="copy the pictures of several movies into a folder"
    )
    pictures_export.add_argument("folder", type=Path)
    pictures_export.add_argument("--number", type=int, action="append", help="movie number")
    pictures_export.add_argument("--include", choices=tuple(INCLUDE), default="all")
    _add_naming_arguments(pictures_export)
    picture_export = commands.add_parser("picture-export", help="export a movie picture")
    picture_export.add_argument("number", type=int)
    picture_export.add_argument("destination", type=Path)
    edit = commands.add_parser("edit", help="edit a movie")
    edit.add_argument("number", type=int)
    edit.add_argument("--title")
    edit.add_argument("--year", type=int)
    edit.add_argument("--director")
    edit.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="FIELD=JSON",
        help="set any movie field using a JSON value; may be repeated",
    )
    convert = commands.add_parser("import-xml", help="convert an AMC XML export to JSON")
    convert.add_argument("source", type=Path)
    convert.add_argument("--max-input-bytes", type=int)
    merge = commands.add_parser(
        "import", help="import a catalog, or a CSV, DVD Profiler, GCstar or Kodi file"
    )
    merge.add_argument("source", type=Path)
    merge.add_argument(
        "--native-encoding",
        default="cp1252",
        help="codec for native AMC strings (default: cp1252)",
    )
    merge.add_argument(
        "--csv-encoding",
        default=AUTO,
        help="CSV encoding, such as utf-8-sig, utf-16 or windows-1252 (default: auto)",
    )
    merge.add_argument(
        "--csv-delimiter",
        default=AUTO,
        help="CSV separator: auto, comma, semicolon, tab or one character (default: auto)",
    )
    merge.add_argument(
        "--csv-quote", default='"', metavar="CHARACTER", help="CSV quote character, or none"
    )
    merge.add_argument(
        "--csv-extra-separator",
        default=EXTRA_SEPARATOR,
        metavar="TEXT",
        help=f"text between the values of several Extras (default: {EXTRA_SEPARATOR})",
    )
    merge.add_argument(
        "--csv-line-break",
        default="",
        metavar="TEXT",
        help="text that stands for a line break in actors, descriptions and comments",
    )
    merge.add_argument(
        "--csv-no-headings",
        action="store_true",
        help="read the first CSV row as a movie; name the columns 1, 2, 3 in --column",
    )
    picture_choices = tuple(name.replace("_", "-") for name in IMPORT_PICTURES if name)
    for option, what in (("--pictures", "movie"), ("--extra-pictures", "Extra")):
        merge.add_argument(
            option,
            choices=("keep", *picture_choices),
            default="keep",
            help=f"what to do with {what} pictures (default: keep their links)",
        )
    merge.add_argument(
        "--no-extras", action="store_true", help="leave out the Extras of new movies"
    )
    merge.add_argument(
        "--existing-extras",
        choices=("keep", *(name for name in EXTRAS_EXISTING if name)),
        default="keep",
        help="add or replace the Extras of movies that an update changes (default: keep)",
    )
    merge.add_argument("--max-input-bytes", type=int)
    merge.add_argument("--max-movies", type=int)
    merge.add_argument("--max-picture-bytes", type=int)
    merge.add_argument("--max-total-picture-bytes", type=int)
    merge.add_argument("--max-string-bytes", type=int)
    merge.add_argument("--max-custom-fields", type=int)
    merge.add_argument("--max-list-values", type=int)
    merge.add_argument("--max-extras-per-movie", type=int)
    merge.add_argument("--max-total-extras", type=int)
    merge.add_argument(
        "--collision",
        choices=("error", "skip", "replace", "renumber", "update", "update-add"),
        default="renumber",
        help="policy for matching movies (default: renumber)",
    )
    add_match_arguments(merge)
    merge.add_argument(
        "--csv-dates",
        choices=tuple(DATE_ORDERS),
        default="auto",
        help="whether 03/04/2020 starts with the day or the month (default: auto)",
    )
    merge.add_argument(
        "--xml-encoding",
        default="",
        metavar="NAME",
        help="read an XML file with this encoding, not the one it declares",
    )
    merge.add_argument(
        "--preview", action="store_true", help="show what the import changes, and save nothing"
    )
    merge.add_argument(
        "--fields",
        default="",
        help="fields that an update changes, such as director,country,custom:Shelf",
    )
    merge.add_argument(
        "--clear-blank", action="store_true", help="let blank values clear existing ones"
    )
    merge.add_argument(
        "--column",
        action="append",
        default=[],
        metavar="HEADER=FIELD",
        help="movie field for a CSV column, such as title or custom:Shelf, "
        "blank to leave it out; may be repeated",
    )
    media_import = commands.add_parser("import-media", help="add entries from media-file metadata")
    media_import.add_argument("paths", nargs="+", type=Path)
    media_import.add_argument("--recursive", action="store_true")
    media_import.add_argument(
        "--max-depth",
        type=int,
        help="scan at most N directory levels below each input directory (0 = top level)",
    )
    media_import.add_argument(
        "--title-filter-regex",
        help="regular expression removed from each filename-derived title",
    )
    media_import.add_argument(
        "--merge-parts",
        action="store_true",
        help="merge adjacent same-title CD1/CD2-style files into one movie",
    )
    media_import.add_argument(
        "--disk-tag-regex",
        default=DEFAULT_DISK_TAG_PATTERN,
        help="regular expression removed when matching media parts",
    )
    media_import.add_argument(
        "--import-pictures",
        choices=("link", "embed", *_MEDIA_PICTURE_COPIES),
        help="attach same-stem or folder poster images: link or embed them, link them with a "
        "relative path, or copy them to the catalog folder or the pictures folder",
    )
    media_import.add_argument(
        "--pictures-as-extras",
        action="store_true",
        help="use pictures found by --import-pictures as Extras instead of covers",
    )
    media_import.add_argument(
        "--folder-picture-name",
        default="folder",
        help="fallback poster base name used by --import-pictures (default: folder)",
    )
    media_import.add_argument(
        "--extensions",
        help="comma-separated extensions to include, for example mkv,mp4,wav",
    )
    media_import.add_argument(
        "--progress",
        action="store_true",
        help="print 'Inspected N/TOTAL file(s)' to stderr while scanning a large tree",
    )
    media_import.add_argument(
        "--extract",
        choices=("full", "defer", "skip"),
        default="full",
        help="media metadata extraction mode (default: full)",
    )
    media_import.add_argument(
        "--clean-names",
        action="store_true",
        help="turn file names into titles with the standard list of replacements",
    )
    media_import.add_argument(
        "--name-rules",
        type=Path,
        metavar="FILE",
        help="use this list of replacements for --clean-names, one find=replace per line",
    )
    media_import.add_argument(
        "--fill",
        metavar="FIELDS",
        help=f"fields to fill, separated by commas: {', '.join(MEDIA_FIELDS)} "
        "(default: all but file_path and url)",
    )
    media_import.add_argument(
        "--size-unit",
        choices=tuple(SIZE_UNITS),
        default="B",
        help="unit of the file size (default: B)",
    )
    media_import.add_argument(
        "--numbers",
        choices=tuple(NUMBERING),
        default="next",
        help="number movies after the highest number, or use the first free ones (default: next)",
    )
    media_import.add_argument(
        "--duplicates",
        choices=tuple(DUPLICATES),
        default="add",
        help="add every file, or skip files or titles that the catalog has (default: add)",
    )
    add_metadata_argument(merge)
    add_jellyfin_command(commands)
    export = commands.add_parser("export-xml", help="write an AMC-compatible XML catalog")
    export.add_argument("destination", type=Path)
    export.add_argument(
        "--encoding",
        choices=("utf-8", "windows-1252"),
        default="utf-8",
        help="XML encoding (use windows-1252 for legacy AMC on Western Windows systems)",
    )
    _add_export_scope_arguments(export)
    csv_export = commands.add_parser("export-csv", help="write a spreadsheet-compatible CSV")
    csv_export.add_argument("destination", type=Path)
    csv_export.add_argument(
        "--amc-compatible", action="store_true", help="use AMC headers, Windows-1252 and semicolons"
    )
    csv_export.add_argument(
        "--fields",
        default="",
        help="columns in order, such as number,title,custom:Shelf or extra:title",
    )
    csv_export.add_argument(
        "--separator", default="comma", help="comma, semicolon, tab or one character"
    )
    csv_export.add_argument(
        "--quote", default='"', metavar="CHARACTER", help="character around values, or none"
    )
    csv_export.add_argument(
        "--extras", action="store_true", help="add a column for each field of the Extras"
    )
    csv_export.add_argument(
        "--extra-separator",
        default=EXTRA_SEPARATOR,
        metavar="TEXT",
        help=f"text between the values of several Extras (default: {EXTRA_SEPARATOR})",
    )
    csv_export.add_argument("--no-titles", action="store_true", help="leave out the title row")
    csv_export.add_argument("--quote-all", action="store_true", help="quote every value")
    csv_export.add_argument(
        "--protect-formulas",
        action="store_true",
        help="put an apostrophe before text that a spreadsheet could run as a formula",
    )
    csv_export.add_argument("--line-break", help="text that replaces line breaks inside values")
    _add_export_scope_arguments(csv_export)
    sql_export = commands.add_parser("export-sql", help="write SQL commands for a database")
    sql_export.add_argument("destination", type=Path)
    sql_export.add_argument(
        "--fields", default="", help="columns, such as title,year,custom:Shelf (default: all)"
    )
    sql_export.add_argument("--table", default="movies", help="table for movies")
    sql_export.add_argument("--extras-table", default="extras", help="table for Extras")
    sql_export.add_argument("--no-extras", action="store_true", help="leave out Extras")
    sql_export.add_argument("--drop", action="store_true", help="delete existing tables first")
    sql_export.add_argument("--no-create", action="store_true", help="do not create the tables")
    sql_export.add_argument(
        "--update", action="store_true", help="update existing rows instead of adding them"
    )
    sql_export.add_argument(
        "--database",
        choices=("mysql", "standard"),
        default="mysql",
        help="use standard for SQLite and PostgreSQL",
    )
    sql_export.add_argument("--line-break", help="text that replaces line breaks inside values")
    sql_export.add_argument(
        "--date-format",
        default="",
        metavar="FORMAT",
        help="such as dd/mm/yyyy (default: yyyy-mm-dd)",
    )
    _add_export_scope_arguments(sql_export)
    html_export = commands.add_parser("export-html", help="write a static HTML catalog")
    html_export.add_argument("destination", type=Path)
    html_export.add_argument("--template", type=Path)
    html_export.add_argument("--row-template", type=Path)
    _add_export_scope_arguments(html_export)
    ant_html_export = commands.add_parser(
        "export-html-template",
        help="render Ant Movie Catalog's own $$TAG_NAME HTML export templates",
        description=(
            "Render a template written for real Ant Movie Catalog's HTML export "
            "($$ITEM_TITLE-style placeholders), not AMC Python's own {{MOVIES}} "
            "template (see 'export-html'). At least one of --full-template/"
            "--individual-template is required."
        ),
    )
    ant_html_export.add_argument("destination", type=Path, help="path for the full-catalog page")
    ant_html_export.add_argument("--full-template", type=Path)
    ant_html_export.add_argument("--individual-template", type=Path)
    ant_html_export.add_argument(
        "--individual-dir",
        type=Path,
        help="directory for one page per movie (default: destination's own directory)",
    )
    ant_html_export.add_argument(
        "--individual-filename",
        default="{number}.html",
        help="filename pattern for individual pages, e.g. '{number}.html' (default)",
    )
    ant_html_export.add_argument("--line-break", default="<br>")
    ant_html_export.add_argument("--copy-pictures", action="store_true")
    ant_html_export.add_argument("--picture-directory", default="pictures")
    ant_html_export.add_argument("--pictures-only-if-missing", action="store_true")
    ant_html_export.add_argument(
        "--extra-pictures", action="store_true", help="also copy Extra pictures"
    )
    ant_html_export.add_argument(
        "--max-width", type=int, help="largest width of copied pictures, in pixels"
    )
    ant_html_export.add_argument(
        "--max-height", type=int, help="largest height of copied pictures, in pixels"
    )
    ant_html_export.add_argument(
        "--replace", action="store_true", help="replace existing files, which stops it otherwise"
    )
    _add_export_scope_arguments(ant_html_export)
    native_export = commands.add_parser(
        "export-amc",
        help="write an AMC 4.2 native catalog",
        description=(
            "Write an AMC 4.2 catalog. Export was verified with AMC 4.2.3.2 beta on Windows-1252. "
            "An existing destination is preserved as .bak."
        ),
    )
    native_export.add_argument("destination", type=Path)
    native_export.add_argument(
        "--encoding",
        default="cp1252",
        help="native string encoding (Windows-1252 was verified with AMC)",
    )
    native_export.add_argument("--max-output-bytes", type=int)
    native_export.add_argument("--max-string-bytes", type=int)
    native_export.add_argument("--max-picture-bytes", type=int)
    native_export.add_argument("--max-total-picture-bytes", type=int)
    native_export.add_argument("--max-movies", type=int)
    native_export.add_argument("--max-custom-fields", type=int)
    native_export.add_argument("--max-list-values", type=int)
    native_export.add_argument("--max-extras-per-movie", type=int)
    native_export.add_argument("--max-total-extras", type=int)
    for target in (export, csv_export, native_export, sql_export):
        target.add_argument(
            "--pictures",
            choices=("keep", *(name.replace("_", "-") for name in EXPORT_ACTIONS)),
            default="keep",
            help="copy, store or leave out pictures (default: keep the links)",
        )
        target.add_argument("--picture-source", choices=tuple(SOURCES), action="append")
        target.add_argument("--picture-include", choices=tuple(INCLUDE), default="all")
    for target in (export, csv_export, native_export):
        target.add_argument(
            "--preflight",
            action="store_true",
            help="report round-trip changes without writing the destination",
        )
    _add_export_scope_arguments(native_export)
    renumber = commands.add_parser("renumber", help="assign consecutive movie numbers")
    renumber.add_argument("--start", type=int, default=1, help="first number (default: 1)")
    renumber.add_argument(
        "--order",
        default="",
        metavar="FIELDS",
        help="sort by up to three fields first, such as year:desc,title",
    )
    renumber.add_argument("--descending", action="store_true", help="reverse the --order sort")
    sort_extras = commands.add_parser(
        "sort-extras", help="sort the Extras inside each movie by one or more fields"
    )
    sort_extras.add_argument(
        "--by",
        action="append",
        required=True,
        metavar="FIELD[:desc]",
        help=f"field to sort by, most important first: {', '.join(EXTRA_ORDER_FIELDS)}",
    )
    sort_extras.add_argument(
        "--number", type=int, action="append", help="movie number (default: all in --scope)"
    )
    sort_extras.add_argument("--scope", choices=("all", "checked"), default="all")
    add_expression_argument(sort_extras)
    sort_extras.add_argument("--preview", action="store_true", help="count movies without saving")
    convert = commands.add_parser("convert-pictures", help="move, resize or relink pictures")
    convert.add_argument("action", choices=[name.replace("_", "-") for name in ACTIONS])
    convert.add_argument("--number", type=int, action="append", help="movie number (default: all)")
    convert.add_argument(
        "--source",
        choices=tuple(SOURCES),
        action="append",
        help="pictures to change (default: all)",
    )
    convert.add_argument("--include", choices=tuple(INCLUDE), default="all")
    convert.add_argument("--max-width", type=int, help="largest width in pixels, for resize")
    convert.add_argument("--max-height", type=int, help="largest height in pixels, for resize")
    convert.add_argument(
        "--keep-format", action="store_true", help="resize without converting to JPEG"
    )
    _add_naming_arguments(convert)
    convert.add_argument("--preview", action="store_true", help="count changes without saving")
    commands.add_parser("diagnostics", help="print anonymous catalog counts and runtime versions")
    add_backup_commands(commands)
    stats = commands.add_parser("stats", help="show catalog statistics")
    stats.add_argument("--json", action="store_true", dest="as_json")
    stats.add_argument(
        "--by", metavar="FIELD", help="count movies by a field, such as country or custom:Shelf"
    )
    stats.add_argument(
        "--output", type=Path, help="with --by, save a .svg or .png chart, or a .csv table"
    )
    stats.add_argument("--chart", choices=tuple(CHARTS), help="chart to save (default: auto)")
    stats.add_argument("--scope", choices=("all", "checked"), default="all")
    add_expression_argument(stats)
    stats.add_argument(
        "--every-value", action="store_true", help="do not merge rare values or use ranges"
    )
    stats.add_argument(
        "--hide-empty-months", action="store_true", help="leave out months without movies"
    )
    add_fields_command(commands)
    add_sync_commands(commands)
    groups = commands.add_parser("groups", help="group movies by a field")
    groups.add_argument("field", help='field name, such as Year, "Media type" or custom:Shelf')
    groups.add_argument(
        "--by",
        default="",
        choices=tuple(GROUP_FORMATS)[1:],
        metavar="FORMAT",
        help="letters1 to letters5, year, month, or a number step from 0.001 to 1000",
    )
    groups.add_argument("--round", choices=tuple(GROUP_ROUNDINGS), default="nearest")
    groups.add_argument(
        "--separator", default="", help="character between values in lists, or none to keep them"
    )
    groups.add_argument(
        "--remove-notes", action="store_true", help="remove text in parentheses from lists"
    )
    groups.add_argument(
        "--sort-by-count", action="store_true", help="show the largest groups first"
    )
    groups.add_argument(
        "--join-single", action="store_true", help="put groups of one movie together"
    )
    add_expression_argument(groups)
    groups.add_argument("--json", action="store_true", dest="as_json")
    links = commands.add_parser("search-links", help="print web search addresses for a movie")
    links.add_argument("number", type=int)
    links.add_argument(
        "--sites",
        type=Path,
        metavar="FILE",
        help="JSON list of addresses, or a desktop preferences file that has one",
    )
    links.add_argument("--json", action="store_true", dest="as_json")
    duplicates = commands.add_parser("duplicates", help="find duplicate title/year groups")
    duplicates.add_argument("--json", action="store_true", dest="as_json")
    commands.add_parser("gui", help="open the desktop catalog manager")
    inspect = commands.add_parser("inspect", help="identify a catalog without modifying it")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("--json", action="store_true", dest="as_json")
    inspect.add_argument(
        "--max-input-bytes",
        type=int,
        help="reject files larger than this before parsing (default: 1 TiB)",
    )
    validate = commands.add_parser("validate", help="validate a catalog without modifying it")
    validate.add_argument("path", type=Path)
    validate.add_argument("--json", action="store_true", dest="as_json")
    validate.add_argument(
        "--max-input-bytes",
        type=int,
        help="reject files larger than this before parsing (default: 1 TiB)",
    )
    script = commands.add_parser(
        "inspect-script", help="inspect legacy script metadata without executing it"
    )
    script.add_argument("path", type=Path)
    scripts = commands.add_parser(
        "list-scripts", help="list legacy script metadata without executing scripts"
    )
    scripts.add_argument("directory", type=Path)
    configure = commands.add_parser(
        "configure-script",
        help="validate legacy script options without executing the script",
    )
    configure.add_argument("path", type=Path)
    configure.add_argument("--option", action="append", default=[], metavar="NAME=INTEGER")
    configure.add_argument("--parameter", action="append", default=[], metavar="NAME=VALUE")
    configure.add_argument("--load", type=Path, metavar="SETTINGS")
    configure.add_argument("--save", type=Path, metavar="SETTINGS")
    run_script = commands.add_parser("run-script", help="preview or apply a supported AMC script")
    run_script.add_argument("path", type=Path)
    run_script.add_argument(
        "numbers",
        type=int,
        nargs="*",
        metavar="number",
        help="movie number; several numbers run as one batch and share script variables",
    )
    add_scope_options(run_script)
    run_script.add_argument(
        "--list-extras",
        action="store_true",
        help="list one movie's Extras and revision without running",
    )
    run_script.add_argument(
        "--extra",
        action="append",
        type=int,
        default=[],
        metavar="NUMBER",
        help="select a one-based Extra for one movie (repeatable, see --list-extras)",
    )
    run_script.add_argument(
        "--extra-revision",
        help="revision from --list-extras, required to apply or export selected Extras",
    )
    run_script.add_argument(
        "--pictures",
        choices=tuple(SCRIPT_PICTURES),
        default="store",
        help="how to keep new pictures with --apply (default: store)",
    )
    run_script.add_argument(
        "--field", action="append", default=[], help="supply a script field choice"
    )
    run_script.add_argument("--option", action="append", default=[], metavar="NAME=INTEGER")
    run_script.add_argument("--input", action="append", default=[], help="answer a text prompt")
    run_script.add_argument(
        "--decision",
        choices=("yes", "no"),
        action="append",
        default=[],
        help="answer a license, confirmation, or warning prompt",
    )
    run_script.add_argument(
        "--pick-index", action="append", type=int, default=[], help="choose a zero-based list entry"
    )
    run_script.add_argument(
        "--keyring",
        action="append",
        default=[],
        metavar="PARAMETER=ACCOUNT",
        help="load an account from the system keyring service amc-python",
    )
    run_script.add_argument("--parameter", action="append", default=[], metavar="NAME=VALUE")
    run_script.add_argument("--load", type=Path, metavar="SETTINGS")
    run_script.add_argument("--responses", type=Path, metavar="RECORDING")
    run_script.add_argument("--units-dir", type=Path, metavar="DIRECTORY")
    run_script.add_argument("--allow-host", action="append", default=[], metavar="HOST")
    run_script.add_argument(
        "--input-file",
        action="append",
        default=[],
        metavar="NAME=FILE",
        help="allow the script to read one selected file under a virtual name",
    )
    run_script.add_argument(
        "--output-file",
        action="append",
        default=[],
        metavar="NAME",
        help="allow the script to stage one output under a virtual name",
    )
    run_script.add_argument(
        "--export-zip",
        type=Path,
        metavar="NEW_ZIP",
        help="write the staged outputs to a new ZIP archive",
    )
    run_script.add_argument("--apply", action="store_true", help="save the validated changes")
    add_script_commands(commands)
    script_workspace = commands.add_parser(
        "prepare-script-run", help="make an isolated AMC catalog for an original AMC script run"
    )
    script_workspace.add_argument("workspace", type=Path)
    script_workspace.add_argument("numbers", type=int, nargs="+")
    script_workspace.add_argument("--native-encoding", default="cp1252")
    script_results = commands.add_parser(
        "import-script-results", help="preview changes to movies in an AMC script workspace"
    )
    script_results.add_argument("workspace", type=Path)
    script_results.add_argument("--apply", action="store_true", help="save the validated changes")
    imdb = commands.add_parser(
        "imdb-lookup",
        help="preview or apply an OMDb-sourced IMDb metadata update for a movie",
    )
    imdb.add_argument("number", type=int)
    imdb.add_argument(
        "--api-key",
        help="OMDb API key (default: the OMDB_API_KEY environment variable)",
    )
    imdb.add_argument(
        "--imdb-id",
        help="look up this IMDb title ID (default: extracted from the movie's "
        "URL if it is an imdb.com link, otherwise the movie's title/year)",
    )
    imdb.add_argument("--timeout", type=float, default=DEFAULT_OMDB_TIMEOUT)
    imdb.add_argument(
        "--apply",
        action="store_true",
        help="write the previewed changes to the catalog (default: preview only)",
    )
    imdb.add_argument(
        "--download-poster",
        action="store_true",
        help="download the OMDb poster image and embed it in the catalog (implies --apply)",
    )
    imdb.add_argument(
        "--max-poster-bytes",
        type=int,
        help="maximum poster image size in bytes (default: 10 MB)",
    )
    return result


def _title_style(args: argparse.Namespace) -> TitleStyle:
    show = args.show_title or ("template" if args.show_title_template else "standard")
    if args.show_title_template and show != "template":
        raise ValueError("--show-title-template needs --show-title template.")
    return check_style(
        TitleStyle(
            "" if show == "standard" else show.replace("-", "_"),
            "" if args.articles == "keep" else args.articles,
            DEFAULT_ARTICLES if args.article_words is None else article_words(args.article_words),
            args.show_title_template,
        )
    )


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        use_title_style(_title_style(args))
        return _run(args)
    # CatalogError/OSError/TypeError/ValueError are the documented service-layer
    # failures; LookupError covers KeyError, Catalog.get()'s (and hence
    # replace/remove/check-out/check-in/set-checked/picture) signal for a movie
    # number that does not exist. See gui.py's _SERVICE_ERRORS for the same
    # boundary on the desktop side.
    except (CatalogError, OSError, TypeError, ValueError, LookupError) as error:
        print(f"amc: {error}", file=sys.stderr)
        return EXIT_ERROR


def _start_proxy(option: str | None) -> None:
    """Choose the route of network requests, and ask for a password when one is missing."""
    proxy.start(option)
    if proxy.needs_password() and sys.stdin.isatty():
        import getpass

        proxy.set_password(getpass.getpass("Proxy password: "))


def _open_catalog(path: Path) -> CatalogService:
    """Open the catalog. A damaged one names the command that finds its backups."""
    try:
        return CatalogService(path)
    except (CatalogError, TypeError, ValueError) as error:
        if not list_copies(path):
            raise
        raise ValueError(f"{error} Find an earlier copy with the backups command.") from error


def _run(args: argparse.Namespace) -> int:
    if args.proxy or args.command in {"run-script", "imdb-lookup", "update-script"}:
        _start_proxy(args.proxy)
    if args.command in SCRIPT_COMMANDS:
        return run_script_command(args)
    if args.command == "inspect-script":
        print(json.dumps(inspect_script(args.path).to_dict(), ensure_ascii=False, sort_keys=True))
        return EXIT_SUCCESS
    if args.command == "list-scripts":
        print(
            json.dumps(
                [item.to_dict() for item in discover_scripts(args.directory)],
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return EXIT_SUCCESS
    if args.command == "configure-script":
        options = {name: int(value) for name, value in _assignments(args.option, "script option")}
        parameters = dict(_assignments(args.parameter, "script parameter"))
        configured = inspect_script(args.path)
        if args.load:
            configured = load_script_configuration(configured, args.load)
        configured = configure_script(configured, options=options, parameters=parameters)
        if args.save:
            save_script_configuration(configured, args.save)
        print(json.dumps(configured.to_dict(), ensure_ascii=False, sort_keys=True))
        return EXIT_SUCCESS
    if args.command == "validate":
        max_input_bytes = (
            DEFAULT_MAX_INSPECT_BYTES if args.max_input_bytes is None else args.max_input_bytes
        )
        diagnostics = validate_catalog(args.path, max_file_bytes=max_input_bytes)
        if args.as_json:
            print(
                json.dumps(
                    [asdict(item) for item in diagnostics], ensure_ascii=False, sort_keys=True
                )
            )
        else:
            for item in diagnostics:
                location = f" at byte {item.offset}" if item.offset is not None else ""
                print(f"{item.severity.upper()} {item.code}{location}: {item.message}")
        return (
            EXIT_INVALID_CATALOG
            if any(item.severity == "error" for item in diagnostics)
            else EXIT_SUCCESS
        )
    if args.command == "inspect":
        max_input_bytes = (
            DEFAULT_MAX_INSPECT_BYTES if args.max_input_bytes is None else args.max_input_bytes
        )
        info = inspect_catalog(args.path, max_file_bytes=max_input_bytes)
        if args.as_json:
            print(json.dumps(info.to_dict(), ensure_ascii=False, sort_keys=True))
        else:
            for label, value in info.to_dict().items():
                print(f"{label.replace('_', ' ').title()}: {value if value is not None else '-'}")
        return EXIT_SUCCESS
    if args.command == "import-xml":
        CatalogService.convert_to(args.source, args.catalog, max_bytes=args.max_input_bytes)
        return EXIT_SUCCESS
    if args.command == "gui":
        from .gui import run

        run(args.catalog)
        return EXIT_SUCCESS
    if args.command == "diagnostics":
        from .portable import diagnostics as catalog_diagnostics

        print(json.dumps(catalog_diagnostics(Path(args.catalog))))
        return EXIT_SUCCESS
    if args.command in BACKUP_COMMANDS:
        return run_backup_command(args)
    service = _open_catalog(Path(args.catalog))
    catalog = service.catalog
    if args.command == "run-script":
        from .script_files import load_script_inputs, write_script_export
        from .script_runtime import ScriptSession, extra_revision, preview_catalog_script
        from .scripts import keyring_parameter

        if args.apply and (args.output_file or args.export_zip):
            raise ValueError("Apply catalog changes and export script files in separate runs.")
        if args.export_zip and not args.output_file:
            raise ValueError("Choose at least one approved --output-file for --export-zip.")
        if args.list_extras or args.extra or args.extra_revision is not None:
            if len(args.numbers) != 1 or args.checked or args.all or args.expression:
                raise ValueError("Choose one movie number for script Extras.")
            target = catalog.get(args.numbers[0])
            revision = extra_revision(target)
            if args.list_extras:
                if args.apply or args.export_zip or args.extra or args.extra_revision is not None:
                    raise ValueError("List Extras separately before selecting them.")
                extra_rows = [
                    {
                        "number": index,
                        "title": row.get("title", ""),
                        "category": row.get("category", ""),
                    }
                    for index, row in enumerate(
                        target.extras.get("native_supplementary_records", []), 1
                    )
                ]
                print(json.dumps({"revision": revision, "extras": extra_rows}, ensure_ascii=False))
                return EXIT_SUCCESS
            if not args.extra or len(set(args.extra)) != len(args.extra):
                raise ValueError("Choose each Extra once.")
            if (args.apply or args.export_zip or args.extra_revision is not None) and (
                args.extra_revision != revision
            ):
                raise ValueError("Use --list-extras and pass the current --extra-revision.")
        parameters = dict(_assignments(args.parameter, "script parameter"))
        for parameter, account in _assignments(args.keyring, "keyring parameter"):
            parameters[parameter] = keyring_parameter(account)
        args.numbers = chosen_numbers(catalog, args)
        if len(set(args.numbers)) != len(args.numbers):
            raise ValueError("Choose each movie number once.")
        if interrupted := recover(args.path.parent):
            print(
                f"An update of {interrupted} was interrupted. "
                "The files from before the update are back.",
                file=sys.stderr,
            )
        script_session = ScriptSession(repeat_answers=False)
        file_inputs = load_script_inputs(_assignments(args.input_file, "script input file"))

        def preview_movie(index: int, movie: Movie) -> ScriptMergePreview:
            return preview_catalog_script(
                args.path,
                movie,
                iteration=index,
                iteration_count=len(args.numbers),
                session=script_session,
                catalog_name=Path(args.catalog).name,
                selected_fields=tuple(args.field),
                selected_extras=tuple(number - 1 for number in args.extra),
                options={
                    name: int(value) for name, value in _assignments(args.option, "script option")
                },
                parameters=parameters,
                settings=args.load,
                responses=args.responses,
                units_dir=args.units_dir,
                web_hosts=tuple(args.allow_host),
                metadata=catalog.metadata,
                inputs=tuple(args.input),
                pick_indices=tuple(args.pick_index),
                decisions=tuple(value == "yes" for value in args.decision),
                notify=lambda message: print(message, file=sys.stderr),
                file_inputs=file_inputs,
                file_outputs=tuple(args.output_file),
            )

        # Any failure ends the batch before the catalog or the ZIP is written.
        previews = [
            preview_movie(index, catalog.get(number)) for index, number in enumerate(args.numbers)
        ]
        changed = [preview for preview in previews if preview.changes]
        if args.apply and changed:
            for problem in apply_previews(service, changed, args.pictures).problems:
                print(f"Picture not changed: {problem}", file=sys.stderr)
        if args.export_zip:
            write_script_export(args.export_zip, script_session.exports)
        exports = [
            {"name": name, "bytes": len(payload)} for name, payload in script_session.exports
        ]
        per_movie = [[asdict(change) for change in preview.changes] for preview in previews]
        script_output: object
        if len(previews) == 1:
            script_output = (
                {"changes": per_movie[0], "exports": exports} if args.output_file else per_movie[0]
            )
        else:
            script_output = {
                "movies": [
                    {"number": number, "changes": changes}
                    for number, changes in zip(args.numbers, per_movie, strict=True)
                ],
                **({"exports": exports} if args.output_file else {}),
            }
        print(json.dumps(script_output, ensure_ascii=False))
        return EXIT_SUCCESS
    if args.command == "prepare-script-run":
        from .script_exchange import prepare_script_workspace

        working = prepare_script_workspace(
            service, args.workspace, args.numbers, encoding=args.native_encoding
        )
        print(working)
        return EXIT_SUCCESS
    if args.command == "import-script-results":
        from .script_exchange import preview_script_results

        results = preview_script_results(service, args.workspace)
        output = []
        for result in results:
            old = catalog.get(result.movie.number)
            changes = [
                {"field": field}
                if field.startswith("extras.")
                else {
                    "field": field,
                    "before": getattr(old, field),
                    "after": getattr(result.movie, field),
                }
                for field in result.fields
            ]
            output.append({"number": result.movie.number, "changes": changes})
        if args.apply and results:
            service.replace_many(result.movie for result in results)
        print(json.dumps(output, ensure_ascii=False))
        return EXIT_SUCCESS
    if args.command == "import-jellyfin":
        return run_jellyfin(args, service)
    if args.command == "import":
        defaults = NativeReadLimits()
        columns = {}
        for item in args.column:
            header, separator, target = item.rpartition("=")
            if not separator or not header.strip():
                raise ValueError("Use --column HEADER=FIELD.")
            columns[header.strip()] = target.strip()
        incoming = service.prepare_import(
            args.source,
            csv_columns=columns or None,
            native_encoding=args.native_encoding,
            csv_encoding=args.csv_encoding,
            csv_delimiter=(
                AUTO if args.csv_delimiter == AUTO else parse_separator(args.csv_delimiter)
            ),
            xml_encoding=args.xml_encoding,
            csv_format=csv_format_from_text(
                args.csv_quote,
                args.csv_extra_separator,
                args.csv_line_break,
                not args.csv_no_headings,
                args.csv_dates,
            ),
            max_bytes=args.max_input_bytes,
            native_limits=NativeReadLimits(
                max_file_bytes=(
                    defaults.max_file_bytes
                    if args.max_input_bytes is None
                    else args.max_input_bytes
                ),
                max_movies=(defaults.max_movies if args.max_movies is None else args.max_movies),
                max_picture_bytes=(
                    defaults.max_picture_bytes
                    if args.max_picture_bytes is None
                    else args.max_picture_bytes
                ),
                max_total_picture_bytes=(
                    defaults.max_total_picture_bytes
                    if args.max_total_picture_bytes is None
                    else args.max_total_picture_bytes
                ),
                max_total_string_bytes=(
                    defaults.max_total_string_bytes
                    if args.max_string_bytes is None
                    else args.max_string_bytes
                ),
                max_custom_fields=(
                    defaults.max_custom_fields
                    if args.max_custom_fields is None
                    else args.max_custom_fields
                ),
                max_list_values_per_field=(
                    defaults.max_list_values_per_field
                    if args.max_list_values is None
                    else args.max_list_values
                ),
                max_extras_per_movie=(
                    defaults.max_extras_per_movie
                    if args.max_extras_per_movie is None
                    else args.max_extras_per_movie
                ),
                max_total_extras=(
                    defaults.max_total_extras
                    if args.max_total_extras is None
                    else args.max_total_extras
                ),
            ),
        )
        print_notes(incoming)
        rows = parse_rows(args.rows, len(incoming))
        movie_action, extra_action = (
            "" if text == "keep" else text.replace("-", "_")
            for text in (args.pictures, args.extra_pictures)
        )
        placing = ImportPictures(movie_action, extra_action)
        existing = "" if args.existing_extras == "keep" else args.existing_extras
        updating = args.collision in {"update", "update-add"}
        if existing and not updating:
            raise ValueError("--existing-extras needs an update collision policy.")
        if not updating and args.match == "number":
            if args.fields or args.clear_blank:
                raise ValueError("--fields and --clear-blank need an update collision policy.")
        problems: list[str] = []
        simple = not (updating or placing or args.no_extras or args.preview or rows is not None)
        if simple and args.match == "number":
            count = service.merge(incoming, collision=args.collision, metadata=args.metadata)
        else:
            mode = args.collision.replace("-", "_")
            if mode == "error" and args.match == "number" and rows is None:
                reject_collisions(catalog, incoming)
                mode = "renumber"
            chosen = tuple(name.strip() for name in args.fields.split(",") if name.strip())
            plan = ImportPlan(
                mode,
                args.match,
                rows,
                fields=chosen or update_fields(service.catalog, incoming),
                keep_blank=not args.clear_blank,
                extras_new=not args.no_extras,
                extras_existing=existing,
            )
            if args.preview:
                show_preview(service, incoming, plan, args.metadata)
                return EXIT_SUCCESS
            count, placed = service.import_with_pictures(
                incoming, plan, placing, metadata=args.metadata
            )
            problems = placed.problems
        print(f"Imported {count} movie(s)")
        for problem in problems:
            print(problem, file=sys.stderr)
    elif args.command == "import-media":
        if args.pictures_as_extras and not args.import_pictures:
            raise ValueError("--pictures-as-extras requires --import-pictures")
        extensions = None
        if args.extensions:
            extensions = (
                DEFAULT_MEDIA_EXTENSIONS
                if args.extensions.strip().casefold() == "default"
                else {item.strip() for item in args.extensions.split(",") if item.strip()}
            )
        paths = discover_media(
            args.paths,
            recursive=args.recursive,
            max_depth=args.max_depth,
            extensions=extensions,
        )
        total = len(paths)
        movies = []
        for index, media_path in enumerate(paths, start=1):
            movies.append(
                movie_from_media(
                    media_path,
                    extraction=args.extract,
                    title_filter_pattern=args.title_filter_regex,
                )
            )
            if args.progress:
                print(f"Inspected {index}/{total} file(s)", file=sys.stderr)
        source_count = len(movies)
        if args.clean_names or args.name_rules:
            if args.title_filter_regex:
                raise ValueError("Use --clean-names or --title-filter-regex, not both.")
            rules = read_rules(args.name_rules) if args.name_rules else STANDARD_RULES
            for path, movie in zip(paths, movies):
                movie.title = clean_filename(path.stem, rules)
        placement = _MEDIA_PICTURE_COPIES.get(args.import_pictures, "")
        if args.pictures_as_extras and not placement:
            placement = "store" if args.import_pictures == "embed" else "absolute"
        if args.import_pictures:
            # Deferred picture placement needs the full path until the movie is saved.
            entries = [
                (path.absolute() if placement else path, m) for path, m in zip(paths, movies)
            ]
            movies = attach_media_pictures(
                entries,
                embed=args.import_pictures == "embed" and not args.pictures_as_extras,
                folder_picture_name=args.folder_picture_name,
            )
        if args.merge_parts:
            movies = merge_media_parts(
                list(zip(paths, movies)), disk_tag_pattern=args.disk_tag_regex
            )
        media_choices = MediaChoices(
            pictures=placement,
            pictures_as_extras=args.pictures_as_extras,
            fields=STANDARD_FIELDS if args.fill is None else parse_fields(args.fill),
            size_unit=args.size_unit,
            numbering=args.numbers,
            duplicates=args.duplicates,
        )
        cleaned = args.clean_names or args.name_rules
        movies = fill_media_fields(
            movies,
            service.catalog.metadata,
            (lambda name: clean_filename(name, rules)) if cleaned else args.title_filter_regex,
        )
        count, left_out, placed = service.import_media(
            [chosen_fields(movie, media_choices) for movie in movies], media_choices
        )
        if args.merge_parts:
            print(f"Imported {count} movie(s) from {source_count} media file(s)")
        else:
            print(f"Imported {count} media file(s)")
        if left_out:
            print(f"Left out {left_out} duplicate(s)")
        for problem in placed.problems:
            print(problem, file=sys.stderr)
    elif args.command == "add":
        movie = service.add(Movie(title=args.title, year=args.year, director=args.director))
        print(f"Added #{movie.number}: {shown_title(movie)}")
    elif args.command == "remove":
        movie = service.remove(args.number)
        print(f"Removed #{movie.number}: {shown_title(movie)}")
    elif args.command == "loan-out":
        movie = service.check_out(
            args.number,
            args.borrower,
            include_media_label=args.include_media_label,
            include_native_number=args.include_native_number,
        )
        print(f"Checked out #{movie.number} to {movie.borrower}")
    elif args.command == "loan-in":
        movie = service.check_in(
            args.number,
            include_media_label=args.include_media_label,
            include_native_number=args.include_native_number,
        )
        print(f"Checked in #{movie.number}: {shown_title(movie)}")
    elif args.command == "loan-history":
        events = service.loan_history()
        if args.as_json:
            print(json.dumps([event.to_dict() for event in events], ensure_ascii=False))
        else:
            for event in events:
                print(
                    f"{event.timestamp}  {event.action.upper():>3}  "
                    f"#{event.movie_number} {event.title} — {event.borrower}"
                )
    elif args.command == "loan-history-export":
        service.export_loan_history(args.destination, catalog_name=args.catalog_name)
    elif args.command == "borrowers":
        names = service.borrowers()
        if args.as_json:
            print(json.dumps(names, ensure_ascii=False))
        else:
            for name in names:
                print(name)
    elif args.command == "borrower-add":
        print(f"Added borrower: {service.add_borrower(args.name)}")
    elif args.command == "borrower-remove":
        print(
            f"Removed borrower: {service.remove_borrower(args.name, return_movies=args.return_movies)}"
        )
    elif args.command == "picture-set":
        movie = service.set_picture(
            args.number,
            args.source,
            embed=args.embed,
            storage=args.storage and args.storage.replace("-", "_"),
            max_bytes=args.max_bytes,
            max_pixels=args.max_pixels,
            crop=_parse_crop(args.crop),
        )
        print(f"Updated picture for #{movie.number}: {movie.picture}")
    elif args.command == "picture-set-many":
        movies = service.set_picture_many(
            _parse_picture_assignments(args.assign),
            embed=args.embed,
            storage=args.storage and args.storage.replace("-", "_"),
            max_bytes=args.max_bytes,
            max_pixels=args.max_pixels,
            crop=_parse_crop(args.crop),
            crops=_parse_picture_crops(args.crop_for),
        )
        for movie in movies:
            print(f"Updated picture for #{movie.number}: {movie.picture}")
    elif args.command == "picture-clear":
        movies = service.clear_picture_many(args.numbers)
        for movie in movies:
            print(f"Cleared picture for #{movie.number}")
    elif args.command == "picture-export":
        service.export_picture(args.number, args.destination)
    elif args.command == "edit":
        movie = catalog.get(args.number)
        values = movie.to_dict()
        for field in ("title", "year", "director"):
            value = getattr(args, field)
            if value is not None:
                values[field] = value
        for assignment in args.set:
            if "=" not in assignment:
                raise ValueError(f"invalid field assignment: {assignment!r}")
            field, raw_value = assignment.split("=", 1)
            if field not in values or field == "number":
                raise ValueError(f"unknown or immutable movie field: {field}")
            try:
                values[field] = json.loads(raw_value)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"invalid JSON value for movie field {field}: {error.msg}"
                ) from error
        replacement = service.replace(args.number, Movie.from_dict(values))
        print(f"Updated #{replacement.number}: {shown_title(replacement)}")
    elif args.command == "imdb-lookup":
        movie = catalog.get(args.number)
        api_key = args.api_key or os.environ.get("OMDB_API_KEY", "")
        imdb_id = args.imdb_id or imdb_id_from_url(movie.url)
        record = fetch_omdb_record(
            api_key=api_key,
            imdb_id=imdb_id,
            title="" if imdb_id else movie.display_title(),
            year=None if imdb_id else movie.year,
            timeout=args.timeout,
        )
        preview = preview_omdb_update(movie, record)
        apply = args.apply or args.download_poster
        if not preview.changes and not args.download_poster:
            print(f"No changes for #{movie.number}: {shown_title(movie)}")
        elif apply:
            if preview.changes:
                replacement = service.replace(args.number, preview.movie)
                print(f"Updated #{replacement.number}: {shown_title(replacement)}")
            else:
                print(f"No field changes for #{movie.number}: {shown_title(movie)}")
            if args.download_poster:
                poster_url = poster_url_from_omdb(record)
                if poster_url:
                    import tempfile

                    max_poster = (
                        DEFAULT_MAX_POSTER_BYTES
                        if args.max_poster_bytes is None
                        else args.max_poster_bytes
                    )
                    poster_data = fetch_poster(
                        poster_url, timeout=args.timeout, max_bytes=max_poster
                    )
                    suffix = Path(poster_url.rstrip("/").rsplit("/", 1)[-1]).suffix or ".jpg"
                    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                        tmp.write(poster_data)
                        tmp_path = Path(tmp.name)
                    try:
                        service.set_picture(args.number, tmp_path, embed=True)
                    finally:
                        tmp_path.unlink(missing_ok=True)
                    print(f"Poster downloaded and embedded for #{args.number}.")
                else:
                    print("No poster URL in OMDb response; skipping poster download.")
        else:
            print(f"Preview for #{movie.number}: {shown_title(movie)} (use --apply to save)")
        if preview.changes:
            for change in preview.changes:
                print(f"  {change.field}: {change.before!r} -> {change.after!r}")
    elif args.command in {"export-xml", "export-csv", "export-amc"}:
        kind = args.command.removeprefix("export-")
        limits = None
        if kind == "amc":
            write_defaults = NativeWriteLimits()
            limits = NativeWriteLimits(
                max_file_bytes=(
                    write_defaults.max_file_bytes
                    if args.max_output_bytes is None
                    else args.max_output_bytes
                ),
                max_total_string_bytes=(
                    write_defaults.max_total_string_bytes
                    if args.max_string_bytes is None
                    else args.max_string_bytes
                ),
                max_picture_bytes=(
                    write_defaults.max_picture_bytes
                    if args.max_picture_bytes is None
                    else args.max_picture_bytes
                ),
                max_total_picture_bytes=(
                    write_defaults.max_total_picture_bytes
                    if args.max_total_picture_bytes is None
                    else args.max_total_picture_bytes
                ),
                max_movies=(
                    write_defaults.max_movies if args.max_movies is None else args.max_movies
                ),
                max_custom_fields=(
                    write_defaults.max_custom_fields
                    if args.max_custom_fields is None
                    else args.max_custom_fields
                ),
                max_list_values_per_field=(
                    write_defaults.max_list_values_per_field
                    if args.max_list_values is None
                    else args.max_list_values
                ),
                max_extras_per_movie=(
                    write_defaults.max_extras_per_movie
                    if args.max_extras_per_movie is None
                    else args.max_extras_per_movie
                ),
                max_total_extras=(
                    write_defaults.max_total_extras
                    if args.max_total_extras is None
                    else args.max_total_extras
                ),
            )
        export_movies = _export_scope_movies(service.catalog, args)
        native_encoding = args.encoding if kind == "amc" else "cp1252"
        xml_encoding = args.encoding if kind == "xml" else "utf-8"
        compatible = kind == "csv" and args.amc_compatible
        layout = None
        if kind == "csv" and (
            args.fields
            or args.separator != "comma"
            or args.quote != '"'
            or args.extras
            or args.extra_separator != EXTRA_SEPARATOR
            or args.no_titles
            or args.quote_all
            or args.protect_formulas
            or args.line_break is not None
        ):
            layout = layout_from_text(
                args.fields,
                separator=args.separator,
                quote=args.quote,
                extras=args.extras,
                extra_separator=args.extra_separator,
                titles=not args.no_titles,
                quote_all=args.quote_all,
                protect_formulas=args.protect_formulas,
                line_break=args.line_break,
            )
        if args.preflight:
            print(
                service.preview_export(
                    format=kind,
                    movies=export_movies,
                    sort_by=_export_sort(args),
                    sort_reverse=args.sort_reverse,
                    native_limits=limits,
                    native_encoding=native_encoding,
                    xml_encoding=xml_encoding,
                    csv_amc_compatible=compatible,
                    csv_layout=layout,
                    pictures=_export_picture_job(args),
                )
            )
        else:
            pictures = service.export(
                args.destination,
                format=kind,
                movies=export_movies,
                sort_by=_export_sort(args),
                sort_reverse=args.sort_reverse,
                native_limits=limits,
                native_encoding=native_encoding,
                xml_encoding=xml_encoding,
                csv_amc_compatible=compatible,
                csv_layout=layout,
                pictures=_export_picture_job(args),
            )
            _report_pictures(pictures)
        if kind == "amc" and codecs.lookup(args.encoding).name != "cp1252":
            print(
                f"Warning: {args.encoding} native exports have not been verified with AMC.",
                file=sys.stderr,
            )
    elif args.command == "export-sql":
        pictures = service.export(
            args.destination,
            format="sql",
            movies=_export_scope_movies(service.catalog, args),
            sort_by=_export_sort(args),
            sort_reverse=args.sort_reverse,
            sql_layout=sql_layout_from_text(
                args.fields,
                movies_table=args.table,
                extras_table=args.extras_table,
                extras=not args.no_extras,
                drop=args.drop,
                create=not args.no_create,
                update=args.update,
                line_break=args.line_break,
                escape_backslashes=args.database == "mysql",
                date_format=args.date_format,
            ),
            pictures=_export_picture_job(args),
        )
        _report_pictures(pictures)
    elif args.command == "export-html":
        service.export(
            args.destination,
            format="html",
            template=args.template,
            row_template=args.row_template,
            movies=_export_scope_movies(service.catalog, args),
            sort_by=_export_sort(args),
            sort_reverse=args.sort_reverse,
        )
    elif args.command == "export-html-template":
        unresized: list[str] = []
        written = service.export_html_template(
            args.destination,
            full_template=args.full_template,
            individual_template=args.individual_template,
            individual_dir=args.individual_dir,
            individual_filename=args.individual_filename,
            line_break=args.line_break,
            movies=_export_scope_movies(service.catalog, args),
            sort_by=_export_sort(args),
            sort_reverse=args.sort_reverse,
            copy_pictures=args.copy_pictures,
            picture_directory=args.picture_directory,
            pictures_only_if_missing=args.pictures_only_if_missing,
            extra_pictures=args.extra_pictures,
            max_width=args.max_width,
            max_height=args.max_height,
            unresized=unresized,
            replace_files=args.replace,
        )
        print(f"Wrote {len(written)} file(s)")
        for problem in unresized:
            print(problem, file=sys.stderr)
    elif args.command == "export-pictures":
        exported = service.export_pictures(
            args.folder,
            args.number or [movie.number for movie in catalog],
            naming=_picture_naming(args),
            include=args.include,
        )
        print(f"Exported: {exported.changed}  ·  Problems: {len(exported.problems)}")
        for problem in exported.problems:
            print(problem, file=sys.stderr)
    elif args.command == "convert-pictures":
        job = PictureJob(
            args.action.replace("-", "_"),
            frozenset(args.source or SOURCES),
            args.include,
            args.max_width,
            args.max_height,
            not args.keep_format,
            naming=_picture_naming(args),
        )
        numbers = args.number or [movie.number for movie in catalog]
        work = service.preview_pictures if args.preview else service.convert_pictures
        outcome = work(numbers, job)
        print(outcome.summary(done=not args.preview))
        for problem in outcome.problems:
            print(problem, file=sys.stderr)
    elif args.command == "renumber":
        service.renumber(args.start, order=args.order, reverse=args.descending)
    elif args.command == "sort-extras":
        scoped = _export_scope_movies(catalog, args)
        numbers = args.number or [m.number for m in (catalog if scoped is None else scoped)]
        if args.number and (args.scope != "all" or args.expression):
            raise ValueError("Use --number, or --scope and --expression, not both.")
        sort_work = service.preview_extras_sort if args.preview else service.sort_extras
        sort_outcome = sort_work(list(dict.fromkeys(numbers)), keys_from_text(args.by))
        print(sort_outcome.summary(done=not args.preview))
        for problem in sort_outcome.problems:
            print(problem, file=sys.stderr)
    elif args.command == "stats":
        movies_in_scope = _export_scope_movies(catalog, args)
        if args.by is not None:
            return _field_statistics(args, catalog, movies_in_scope)
        if args.output or args.chart or args.every_value or args.hide_empty_months:
            raise ValueError("Choose a field with --by first.")
        statistics = (catalog if movies_in_scope is None else Catalog(movies_in_scope)).statistics()
        if args.as_json:
            print(json.dumps(statistics, ensure_ascii=False, sort_keys=True))
        else:
            for stat_label, stat_value in statistics.items():
                print(
                    f"{stat_label.replace('_', ' ').title()}: "
                    f"{stat_value if stat_value is not None else '-'}"
                )
    elif args.command == "custom-fields":
        return run_fields_command(args, service)
    elif args.command == "sync":
        return run_sync(args, service)
    elif args.command == "sync-start":
        return run_sync_start(args, service)
    elif args.command == "search-help":
        return print_search_help(args, catalog)
    elif args.command == "groups":
        return _print_groups(args, catalog)
    elif args.command == "search-links":
        return _print_search_links(args, catalog)
    elif args.command == "duplicates":
        groups = catalog.duplicates()
        if args.as_json:
            print(
                json.dumps(
                    [[movie.to_dict() for movie in group] for group in groups], ensure_ascii=False
                )
            )
        else:
            for group in groups:
                print(", ".join(f"#{movie.number} {shown_title(movie)}" for movie in group))
    else:
        if args.command == "search":
            if args.query is None and not args.expression:
                raise ValueError("Give a text to search for, or --expression.")
            movies = catalog.search(
                args.query or "",
                field=args.field,
                whole_field=args.whole_field,
                reverse=args.reverse and args.query is not None,
            )
        else:
            movies = list(catalog)
        found = matching_movies(args, catalog, movies)
        if args.command == "search" and args.reverse and args.query is None:
            kept = {movie.number for movie in found}
            found = [movie for movie in movies if movie.number not in kept]
        movies = found
        if args.as_json:
            print(json.dumps([movie.to_dict() for movie in movies], ensure_ascii=False))
        else:
            for movie in movies:
                year = f" ({movie.year})" if movie.year else ""
                print(f"{movie.number:>5}  {shown_title(movie)}{year}")
    return EXIT_SUCCESS


def _assignments(values: list[str], label: str) -> list[tuple[str, str]]:
    """Split repeatable CLI NAME=VALUE assignments with stable diagnostics."""
    result = []
    names = set()
    for item in values:
        if "=" not in item:
            raise ValueError(f"{label} must use NAME=VALUE")
        name, value = item.split("=", 1)
        normalized = name.strip().casefold()
        if not normalized:
            raise ValueError(f"{label} name cannot be empty")
        if normalized in names:
            raise ValueError(f"duplicate {label}: {name!r}")
        names.add(normalized)
        result.append((name, value))
    return result


if __name__ == "__main__":
    raise SystemExit(main())
