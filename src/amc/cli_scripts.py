"""Commands that update a script or bring an older version back."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from .catalog import Catalog
from .cli_search import add_expression_argument, matching_movies
from .script_updates import (
    ORIGINS,
    PUBLISHER,
    UNIT_CHOICES,
    ChangedFilesError,
    back_differences,
    differences,
    go_back,
    install_update,
    review_back,
    review_update,
)
from .script_versions import script_versions
from .script_web import PublisherUnits, download_script_update

SCRIPT_COMMANDS = ("update-script", "script-versions")


def add_script_commands(commands: Any) -> None:
    update = commands.add_parser(
        "update-script", help="compare a script with the publisher's copy, and install it"
    )
    update.add_argument("path", type=Path)
    update.add_argument(
        "--install", action="store_true", help="install the script and its units as one step"
    )
    update.add_argument(
        "--unit",
        action="append",
        default=[],
        metavar="NAME=CHOICE",
        help=f"what to do with a new shared unit: {', '.join(UNIT_CHOICES)} (default: private)",
    )
    update.add_argument(
        "--sha256", metavar="SUM", help="install only the copy with this checksum, as reviewed"
    )
    versions = commands.add_parser(
        "script-versions", help="list the older versions of a script, or go back to one"
    )
    versions.add_argument("path", type=Path)
    versions.add_argument("--compare", metavar="ID", help="show what going back changes")
    versions.add_argument("--restore", metavar="ID", help="go back to this version")
    for command in (update, versions):
        command.add_argument(
            "--replace-changed",
            action="store_true",
            help="also replace files that you added or changed; the copies are kept",
        )


def add_scope_options(command: argparse.ArgumentParser) -> None:
    scope = command.add_mutually_exclusive_group()
    scope.add_argument("--all", action="store_true", help="run on every movie")
    scope.add_argument("--checked", action="store_true", help="run on the checked movies")
    add_expression_argument(scope, "run on the movies that match, such as '[Year] >= 2000'")


def chosen_numbers(catalog: Catalog, args: argparse.Namespace) -> list[int]:
    """Return the movie numbers of a run."""
    if not (args.all or args.checked or args.expression):
        if not args.numbers:
            raise ValueError("Give movie numbers, --all, --checked or --expression.")
        return list(args.numbers)
    if args.numbers:
        raise ValueError("Give movie numbers, or --all, --checked or --expression, but not both.")
    movies = [movie for movie in catalog if not args.checked or movie.checked]
    numbers = [movie.number for movie in matching_movies(args, catalog, movies)]
    if not numbers:
        raise ValueError("There are no movies for this choice.")
    return numbers


def _show(found: list[tuple[str, str]]) -> None:
    for _name, text in found:
        print(text)


def _refuse(error: ChangedFilesError) -> ValueError:
    return ValueError(f"{error}. Add --replace-changed to replace them.")


def _update(args: argparse.Namespace) -> None:
    path = args.path
    if not path.is_file():
        raise ValueError(f"There is no script {path}.")
    review = review_update(
        path, path.parent, download_script_update(path.name), PublisherUnits().download
    )
    if not review.is_new:
        print("The publisher's copy matches the local script.")
        return
    if args.sha256 and args.sha256.casefold() != review.sha256:
        raise ValueError(f"The publisher's copy has another checksum: {review.sha256}")
    choices = {}
    for item in args.unit:
        name, equals, choice = item.partition("=")
        if not equals:
            raise ValueError("Write each unit as NAME=CHOICE.")
        choices[name.casefold().removesuffix(".pas")] = choice
    _show(differences(review))
    print(f"Source: {PUBLISHER}", f"SHA-256: {review.sha256}", sep="\n")
    print(f"{review.name}: {ORIGINS[review.origin[0]]}")
    for unit in review.units:
        users = f"also used by {', '.join(unit.users)}" if unit.users else "no other script uses it"
        state = (
            UNIT_CHOICES.get(choices.get(unit.name, unit.choices[0]), "?")
            if unit.new is not None
            else unit.note or "No change"
        )
        print(f"{unit.filename}: {ORIGINS[unit.origin[0]]}; {users}. {state}.")
    if not args.install:
        print("Nothing was installed. Add --install to install these files.")
        return
    try:
        install_update(review, choices, replace_changed=args.replace_changed)
    except ChangedFilesError as error:
        raise _refuse(error) from error
    print(f"Installed {review.name}. The files from before are kept as an older version.")


def _versions(args: argparse.Namespace) -> None:
    folder, name = args.path.parent.resolve(), args.path.name
    if chosen := args.restore or args.compare:
        review = review_back(folder, name, chosen)
        _show(back_differences(review))
        if args.restore:
            try:
                go_back(folder, name, review, replace_changed=args.replace_changed)
            except ChangedFilesError as error:
                raise _refuse(error) from error
            print(f"Went back to {chosen}. The files from before are kept as an older version.")
        return
    versions = script_versions(folder, name)
    for version in versions:
        files = [f.name for f in version.files if not f.name.endswith((".json", ".bak"))]
        print(version.id, version.time, version.kind, ", ".join(files), sep="\t")
    if not versions:
        print(f"There is no older version of {name}.", file=sys.stderr)


def run_script_command(args: argparse.Namespace) -> int:
    (_update if args.command == "update-script" else _versions)(args)
    return 0
