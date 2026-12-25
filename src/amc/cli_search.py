"""Search expressions on the command line."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable

from .advanced_search import expression_fields, search_movies
from .catalog import Catalog
from .expression_help import help_record, help_text
from .expression_tokens import SearchError
from .model import Movie


def add_expression_argument(command: argparse._ActionsContainer, text: str = "") -> None:
    command.add_argument(
        "--expression",
        "-e",
        metavar="EXPRESSION",
        help=text
        or "only movies that match, such as '[Year] >= 2000'. See the search-help command",
    )


def add_search_help(commands: argparse._SubParsersAction) -> None:
    command = commands.add_parser(
        "search-help", help="list the fields, operators and functions of search expressions"
    )
    command.add_argument("--json", action="store_true", dest="as_json")


def print_search_help(args: argparse.Namespace, catalog: Catalog) -> int:
    fields = expression_fields(catalog.metadata)
    if args.as_json:
        print(json.dumps(help_record(fields), ensure_ascii=False))
    else:
        print(help_text(fields))
    return 0


def matching_movies(
    args: argparse.Namespace, catalog: Catalog, movies: Iterable[Movie]
) -> list[Movie]:
    """Return the movies that match ``--expression``. An error shows the place."""
    try:
        return search_movies(
            movies, args.expression or "", catalog.metadata, catalog_name=args.catalog.stem
        )
    except SearchError as error:
        if error.start is None:
            raise
        raise ValueError(f"{error}\n{error.pointer(args.expression.strip())}") from error
