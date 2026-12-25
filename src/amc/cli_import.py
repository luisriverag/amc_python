"""Shared parts of the import commands, and the ``import-jellyfin`` command."""

from __future__ import annotations

import argparse
import os
import sys
from typing import TYPE_CHECKING

from .catalog import Catalog
from .import_plan import METADATA, MODES, UPDATE_FIELDS, ImportPlan, apply_plan, parse_rows
from .title_display import shown_title

if TYPE_CHECKING:
    from argparse import _SubParsersAction

    from .application import CatalogService

KEY_VARIABLE = "JELLYFIN_API_KEY"
MATCH_HELP = (
    "how to match movies: number, title-year, url, or any field such as original-title or "
    "custom:Shelf (default: number)"
)


def parse_match(text: str) -> str:
    name = text.strip()
    if name.casefold().startswith("custom:"):
        return "custom:" + name[len("custom:") :]
    name = name.casefold().replace("-", "_")
    if name not in {"number", "title_year", *UPDATE_FIELDS}:
        raise argparse.ArgumentTypeError(f"unknown field: {text}")
    return name


def add_match_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--match", type=parse_match, default="number", metavar="FIELD", help=MATCH_HELP
    )
    command.add_argument(
        "--rows",
        default="",
        metavar="LIST",
        help="movies of the file to use, such as 1-20,25 (default: all)",
    )


def add_metadata_argument(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--metadata",
        choices=tuple(METADATA),
        default="add",
        help="settings and custom fields of the file: add new fields and keep the settings of "
        "the catalog, stop on a difference, keep, replace, or keep both (default: add)",
    )


def print_notes(incoming: Catalog) -> None:
    """Write what the file has no place for. The normal output stays as it is."""
    for note in incoming.notes:
        print(f"Note: {note}", file=sys.stderr)


def show_preview(
    service: CatalogService, incoming: Catalog, plan: ImportPlan, metadata: str
) -> None:
    """Show what an import would do. Nothing is written."""
    current = service.catalog
    trial = Catalog(current, metadata=current.metadata)
    apply_plan(trial, incoming, plan, metadata=metadata, path=service.path)
    before = {movie.number: movie for movie in current}
    for movie in trial:
        old = before.get(movie.number)
        if old is None:
            print(f"Add\t{movie.number}\t{shown_title(movie)}")
        elif old != movie:
            print(f"Change\t{movie.number}\t{shown_title(movie)}")
    print("Nothing was saved.")


def add_jellyfin_command(commands: _SubParsersAction[argparse.ArgumentParser]) -> None:
    command = commands.add_parser(
        "import-jellyfin",
        help="show the movies of a Jellyfin server, or import them with --apply",
        description=f"The API key comes from the {KEY_VARIABLE} environment variable, "
        "or the command asks for it.",
    )
    command.add_argument("server", help="HTTPS address of the server")
    command.add_argument("--posters", action="store_true", help="also get the posters")
    command.add_argument("--apply", action="store_true", help="save the movies")
    command.add_argument(
        "--collision",
        choices=tuple(name.replace("_", "-") for name in MODES),
        default="renumber",
        help="what to do with matching movies (default: renumber)",
    )
    add_match_arguments(command)


def run_jellyfin(args: argparse.Namespace, service: CatalogService) -> int:
    from .connectors import jellyfin_movies

    token = os.environ.get(KEY_VARIABLE, "")
    if not token:
        if not sys.stdin.isatty():
            raise ValueError(f"Set {KEY_VARIABLE} to the API key of the server.")
        import getpass

        token = getpass.getpass("Jellyfin API key: ")
    incoming = service.for_review(
        jellyfin_movies(args.server, token.strip(), pictures=args.posters)
    )
    print_notes(incoming)
    plan = ImportPlan(
        args.collision.replace("-", "_"), args.match, parse_rows(args.rows, len(incoming))
    )
    if not args.apply:
        show_preview(service, incoming, plan, "add")
        print("Add --apply to save these movies.")
        return 0
    count = service.apply_import(incoming, plan, metadata="add")
    print(f"Imported {count} movie(s)")
    return 0
