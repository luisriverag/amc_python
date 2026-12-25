"""The ``sync`` and ``sync-start`` commands."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .import_notes import short
from .sync import SyncReview, prepare_copies, restore_command
from .sync_records import describe
from .sync_review import CHOICES, STATUSES, Difference, Suggestion, shown_changes

if TYPE_CHECKING:
    from argparse import _SubParsersAction

    from .application import CatalogService

_STATUS_NAMES = {name: status for status, name in STATUSES.items()}
_CHOICE_NAMES = {choice.casefold(): choice for choice in CHOICES}
_OPEN = 1  # The exit code when differences are left, as ``diff`` has it.


def add_sync_commands(commands: _SubParsersAction[argparse.ArgumentParser]) -> None:
    start = commands.add_parser(
        "sync-start",
        help="make the common copy, and a second working copy, for a later sync",
        description="Gives every movie a persistent ID, and copies the catalog. Existing files "
        "are never replaced.",
    )
    start.add_argument("common", type=Path, help="new file for the common copy. Do not edit it")
    start.add_argument("other", type=Path, nargs="?", help="new file for the second working copy")
    sync = commands.add_parser(
        "sync",
        help="compare two copies of a catalog, or synchronize them with --apply",
        description="Shows what changed in each copy since the common copy. "
        "Exit code 0: no differences are left. 1: differences are left. 2: an error. "
        "The first copy (local) is the catalog of --catalog, the second one (incoming) is OTHER.",
        epilog=f"Choices: {', '.join(_CHOICE_NAMES)}. Statuses: {', '.join(_STATUS_NAMES)}.",
    )
    sync.add_argument("other", type=Path, help="the other working copy")
    sync.add_argument("common", type=Path, help="the common copy from the last sync")
    sync.add_argument("--json", action="store_true", dest="as_json", help="write JSON")
    sync.add_argument(
        "--status",
        action="append",
        default=[],
        choices=tuple(_STATUS_NAMES),
        metavar="STATUS",
        help="show only these rows. This does not limit the choices",
    )
    sync.add_argument(
        "--one-sided",
        action="store_true",
        help="choose every change, new movie and deletion that only one copy has",
    )
    sync.add_argument(
        "--choose",
        action="append",
        default=[],
        metavar="STATUS=CHOICE",
        help="one choice for all rows with a status, such as conflict=local",
    )
    sync.add_argument(
        "--movie",
        action="append",
        default=[],
        metavar="NUMBER[.FIELD]=CHOICE",
        help="a choice for one movie, with its number in the first copy, such as 12=keep",
    )
    sync.add_argument(
        "--other-movie",
        action="append",
        default=[],
        metavar="NUMBER[.FIELD]=CHOICE",
        help="the same, with the number in the second copy",
    )
    sync.add_argument(
        "--row",
        action="append",
        default=[],
        metavar="KEY=CHOICE",
        help="a choice for one row, with its key from --json, such as catalog/catalog:owner=local",
    )
    sync.add_argument(
        "--choices", type=Path, metavar="FILE", help="JSON file with row keys and their choices"
    )
    sync.add_argument(
        "--pair",
        action="append",
        default=[],
        metavar="COMMON:LOCAL:INCOMING",
        help="compare these movie numbers as one movie. COMMON can be empty",
    )
    sync.add_argument("--apply", action="store_true", help="write the choices to both copies")
    sync.add_argument(
        "--skip-problems",
        action="store_true",
        help="leave out choices that one of the files cannot hold",
    )
    sync.add_argument(
        "--update-common",
        action="store_true",
        help="with --apply, save the new common copy for the next sync",
    )


def run_sync_start(args: argparse.Namespace, service: CatalogService) -> int:
    for item in prepare_copies(service, args.common, args.other):
        print(f"Note: {item}", file=sys.stderr)
    print(f"Common copy: {args.common.resolve()}")
    if args.other:
        print(f"Second working copy: {args.other.resolve()}")
    print("Keep the common copy as it is. Every sync needs it.")
    return 0


def _choice(text: str) -> tuple[str, str]:
    name, separator, choice = text.rpartition("=")
    if not separator or not name or choice.casefold() not in _CHOICE_NAMES:
        raise ValueError(f"Use NAME=CHOICE, with one of {', '.join(_CHOICE_NAMES)}: {text}")
    return name, _CHOICE_NAMES[choice.casefold()]


def _movie(text: str, side: int) -> tuple[int, int, str, str]:
    name, choice = _choice(text)
    number, _, field = name.partition(".")
    if not (number.isascii() and number.isdecimal()):
        raise ValueError(f"Use a movie number, such as 12=keep: {text}")
    return side, int(number), field, choice


def _pair(text: str) -> tuple[int | None, int, int]:
    parts = [part.strip() for part in text.split(":")]
    if len(parts) != 3 or not all(
        part.isascii() and part.isdecimal() for part in parts[not parts[0] :]
    ):
        raise ValueError(f"Use COMMON:LOCAL:INCOMING movie numbers, such as 3:3:7: {text}")
    return int(parts[0]) if parts[0] else None, int(parts[1]), int(parts[2])


def _choices(args: argparse.Namespace, review: SyncReview) -> dict[str, str]:
    kinds = {}
    for text in args.choose:
        name, choice = _choice(text)
        if name.casefold() not in _STATUS_NAMES:
            raise ValueError(f"Unknown status {name!r}. Use one of {', '.join(_STATUS_NAMES)}.")
        kinds[_STATUS_NAMES[name.casefold()]] = choice
    movies = [_movie(text, 0) for text in args.movie]
    movies += [_movie(text, 1) for text in args.other_movie]
    found = review.choices(kinds, movies, one_sided=args.one_sided)
    if args.choices:
        stored = json.loads(args.choices.read_text(encoding="utf-8-sig"))
        if not isinstance(stored, dict) or not all(isinstance(v, str) for v in stored.values()):
            raise ValueError("The choices file must be a JSON object with row keys and choices.")
        found.update((key, _choice(f"{key}={value}")[1]) for key, value in stored.items())
    found.update(_choice(text) for text in args.row)
    return found


def _row(row: Difference, review: SyncReview, choice: str) -> dict[str, Any]:
    return {
        "key": row.key,
        "status": STATUSES[row.status],
        "local_number": row.left,
        "incoming_number": row.right,
        "title": row.title,
        "field": row.field,
        "caption": str(review.caption(row.field)),
        "common": describe(row.base),
        "local": describe(row.current),
        "incoming": describe(row.incoming),
        "options": [option.casefold() for option in row.options],
        "choice": choice.casefold() or None,
        "changes": shown_changes(row, review.sides),
        "borrower": row.borrower or None,
    }


def _suggestion(item: Suggestion) -> dict[str, Any]:
    return {
        "pair": f"{item.base or ''}:{item.left}:{item.right}",
        "reason": item.reason,
    }


def _print_rows(rows: list[dict[str, Any]]) -> None:
    for row in rows:
        numbers = "/".join(
            f"#{number}" if number else "-"
            for number in (row["local_number"], row["incoming_number"])
        )
        title = short(row["title"]) if row["title"] else "Catalog"
        values = " | ".join(short(row[name]) or "-" for name in ("common", "local", "incoming"))
        chosen = f"  => {row['choice']}" if row["choice"] else ""
        print(f"{row['status']}\t{numbers}\t{title}\t{row['caption']}\t{values}{chosen}")
        if row["borrower"]:
            print(f"\tWarning: this movie is lent to {row['borrower']}.")
        for line in row["changes"]:
            print(f"\tChanged since the common copy: {line}")


def run_sync(args: argparse.Namespace, service: CatalogService) -> int:
    if args.update_common and not args.apply:
        raise ValueError("--update-common needs --apply.")
    review = SyncReview(service, args.other, args.common, allow_manual=True)
    if args.pair:
        review.pair_many(map(_pair, args.pair))
    choices = _choices(args, review)
    outcome = review.preview(choices)
    skipped = []
    if args.skip_problems:
        while outcome.problems:
            keys = {problem.key for problem in outcome.problems} & choices.keys()
            if not keys:
                break
            skipped += [str(problem) for problem in outcome.problems]
            choices = {key: choice for key, choice in choices.items() if key not in keys}
            outcome = review.preview(choices)
    rows = [
        _row(row, review, choices.get(row.key, ""))
        for row in review.open_rows
        if not args.status or STATUSES[row.status] in args.status
    ]
    counts = {STATUSES[status]: count for status, count in review.counts().items()}
    suggestions = [_suggestion(item) for item in review.suggestions()]
    problems = [str(problem) for problem in outcome.problems]
    report: dict[str, Any] = {
        "local": str(service.path),
        "incoming": str(review.right.path),
        "common": str(review.base.path),
        "counts": counts,
        "rows": rows,
        "chosen": len(choices),
        "suggested_pairs": suggestions,
        "not_compared": [str(item) for item in review.notes()],
        "result": [str(item) for item in outcome.summary()] if choices else [],
        "problems": problems,
        "skipped": skipped,
        "applied": False,
        "backups": [],
        "left": len(review.open_rows),
    }
    if not args.as_json:
        _print_report(report)
    if args.apply and choices:
        # The problems are in the report already, and nothing was written.
        if problems:
            raise ValueError(
                "Nothing was written, because one of the files cannot hold some choices. "
                "Change them, or add --skip-problems.\n" + "\n".join(problems)
            )
        _apply(args, review, choices, report)
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif not args.apply and rows:
        print("Nothing was written. Add choices and --apply to synchronize.")
    elif args.apply and not choices and rows:
        print("Nothing was written, because there are no choices.")
    return _OPEN if report["left"] else 0


def _apply(
    args: argparse.Namespace, review: SyncReview, choices: dict[str, str], report: dict[str, Any]
) -> None:
    backups = review.apply(choices)
    paths = (review.left.path, review.right.path)
    report["applied"] = True
    report["backups"] = [str(backup) for backup in backups]
    report["undo"] = [restore_command(path, backup) for path, backup in zip(paths, backups)]
    if not args.as_json:
        print("Both copies are synchronized. To go back, use these commands:")
        for command in report["undo"]:
            print(f"  {command}")
    try:
        report["left"] = len(review.again().open_rows)
        if args.update_common:
            common, old = review.save_common_copy()
            report["common_backup"] = str(old) if old else None
            if not args.as_json:
                print(f"New common copy: {common}")
    except (OSError, ValueError) as error:
        done = "" if not args.as_json else " Backups: " + ", ".join(report["backups"])
        raise ValueError(
            f"The sync is finished, but the common copy was not updated. {error}{done}"
        ) from error
    if not args.as_json:
        if not args.update_common:
            print("The common copy did not change. Add --update-common to renew it.")
        print(f"Differences left: {report['left']}")


def _print_report(report: dict[str, Any]) -> None:
    for name in ("local", "incoming", "common"):
        print(f"{name.capitalize()}: {report[name]}")
    counts = ", ".join(f"{name} {count}" for name, count in report["counts"].items())
    print(f"Differences: {counts or 'none'}")
    _print_rows(report["rows"])
    for item in report["suggested_pairs"]:
        print(f"Possible pair: --pair {item['pair']} ({item['reason']})")
    for line in report["result"]:
        print(f"Result: {line}")
    for name, lines in (("Problem", report["problems"]), ("Left out", report["skipped"])):
        for line in lines:
            print(f"{name}: {line}")
    for line in report["not_compared"]:
        print(f"Note: {line}")
