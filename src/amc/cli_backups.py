"""Commands that make, list, check and restore backups."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .application import CatalogService
from .archive_report import archive_report
from .backups import (
    KINDS,
    UNREADABLE,
    BackupCopy,
    check_copy,
    list_copies,
    lost_places,
    new_copy,
    newest_good,
    size_text,
)
from .restore_preview import preview_restore
from .sftp_backup import SftpBackup

BACKUP_COMMANDS = ("portable", "backup", "backups", "recover-latest", "restore")


def add_backup_commands(commands: Any) -> None:
    portable = commands.add_parser(
        "portable",
        help="verify a portable backup, restore to a fresh folder or rotate scheduled backups",
    )
    portable.add_argument("action", choices=("report", "pack", "restore", "rotate"))
    portable.add_argument("destination", type=Path, nargs="?")
    portable.add_argument("--template", action="append", type=Path, default=[])
    portable.add_argument(
        "--script", action="append", type=Path, default=[], help="add a script or unit"
    )
    portable.add_argument(
        "--leave-out-missing",
        action="store_true",
        help="make the archive although some pictures cannot be found; it lists them",
    )
    portable.add_argument(
        "--recover-legacy-extras",
        action="store_true",
        help="restore trusted 0.8.1 backups and report missing Extra links",
    )
    portable.add_argument("--keep", type=int, default=7)
    portable.add_argument(
        "--new-folder",
        action="store_true",
        help="rotate: start again in a folder that lost its earlier backups",
    )
    backup = commands.add_parser("backup", help="copy the catalog to a validated backup")
    backup.add_argument(
        "destination", type=Path, nargs="?", help="default: a dated copy beside the catalog"
    )
    backup.add_argument("--replace", action="store_true", help="replace an existing file")
    for command in (backup, portable):
        command.add_argument(
            "--sftp", action="store_true", help="also upload this backup to AMC_BACKUP_SFTP"
        )
    listing = commands.add_parser("backups", help="list the backups of the catalog, and check them")
    listing.add_argument(
        "--folder", action="append", type=Path, default=[], help="also look in this folder"
    )
    listing.add_argument("--no-check", action="store_true", help="do not read the copies")
    listing.add_argument("--json", action="store_true", dest="as_json")
    recover = commands.add_parser(
        "recover-latest", help="copy the newest readable nearby copy to a new file"
    )
    recover.add_argument("destination", type=Path)
    restore = commands.add_parser(
        "restore", help="replace the catalog from a validated backup; the current file is kept"
    )
    restore.add_argument("source", type=Path, nargs="?")
    restore.add_argument(
        "--latest", action="store_true", help="use the newest backup that can be read"
    )
    restore.add_argument(
        "--preview", action="store_true", help="show the changes and write nothing"
    )
    restore.add_argument(
        "--as", dest="new_file", type=Path, metavar="NEW", help="restore to a new file instead"
    )


def run_backup_command(args: argparse.Namespace) -> int:
    catalog = Path(args.catalog)
    if args.command == "portable":
        _portable(args, catalog)
    elif args.command == "backup":
        remote = SftpBackup.configured() if args.sftp else None
        service = CatalogService(catalog)
        if args.destination is None:
            target = service.back_up_now()
            print(target)
        elif args.destination.exists() and not args.replace:
            raise ValueError(f"{args.destination} already exists. Use --replace to replace it.")
        else:
            target = args.destination
            service.backup(target)
        if remote:
            print("SFTP", remote.send(target), file=sys.stderr)
    elif args.command == "backups":
        _list(args, catalog)
    elif args.command == "recover-latest":
        print(CatalogService.recover_latest(catalog, args.destination))
    else:
        _restore(args, catalog)
    return 0


def _portable(args: argparse.Namespace, catalog: Path) -> None:
    from .portable import (
        NOT_INCLUDED,
        pack_archive,
        remember_archive,
        restore_archive,
        scheduled_backup,
    )

    if args.sftp and args.action not in ("pack", "rotate"):
        raise ValueError("--sftp requires portable pack or rotate.")
    remote = SftpBackup.configured() if args.sftp else None
    templates, scripts = tuple(args.template), tuple(args.script)
    if args.recover_legacy_extras and args.action != "restore":
        raise ValueError("--recover-legacy-extras requires portable restore")
    if args.action == "report":
        print(archive_report(catalog, templates, scripts).text())
        return
    if args.destination is None:
        raise ValueError(f"portable {args.action} needs a destination.")
    if args.action == "pack":
        pack_archive(
            catalog,
            args.destination,
            templates,
            scripts=scripts,
            leave_out_missing=args.leave_out_missing,
        )
        remember_archive(catalog, args.destination)
        if remote:
            print("SFTP", remote.send(args.destination), file=sys.stderr)
        for line in archive_report(catalog, templates, scripts).summary():
            print(line, file=sys.stderr)
    elif args.action == "restore":
        print(
            restore_archive(
                catalog, args.destination, recover_legacy_extras=args.recover_legacy_extras
            )
        )
        report = args.destination / "missing-extra-pictures.json"
        if report.exists():
            print(f"Removed missing Extra links. See {report}", file=sys.stderr)
        if (args.destination / NOT_INCLUDED).exists():
            print(
                f"Files to copy separately are listed in {args.destination / NOT_INCLUDED}",
                file=sys.stderr,
            )
    else:
        archive = scheduled_backup(
            catalog,
            args.destination,
            args.keep,
            scripts=scripts,
            leave_out_missing=args.leave_out_missing,
            new_folder=args.new_folder,
        )
        print(archive)
        if remote:
            print("SFTP", remote.send(archive), file=sys.stderr)


def _list(args: argparse.Namespace, catalog: Path) -> None:
    copies = list_copies(catalog, args.folder)
    if not args.no_check:
        copies = [check_copy(catalog, copy) for copy in copies]
    lost = lost_places(catalog)
    if args.as_json:
        rows = [_as_dict(copy) for copy in copies]
        print(
            json.dumps(
                {"backups": rows, "unreachable_folders": [str(path) for path in lost]},
                ensure_ascii=False,
            )
        )
        return
    for copy in copies:
        movies = "-" if copy.movies is None else copy.movies
        print(
            f"{copy.made:%Y-%m-%d %H:%M}  {copy.state:<9}  {movies:>6} movies  "
            f"{size_text(copy.size):>9}  {KINDS[copy.kind]}\n    {copy.path}"
        )
        if copy.problem:
            print(f"    {copy.problem}")
    if not copies:
        print("No backups found.")
    elif not args.no_check:
        good = newest_good(catalog, copies)
        found = f"{good.made:%Y-%m-%d %H:%M}  {good.path}" if good else "none can be read"
        print(f"Last good backup: {found}")
    for path in lost:
        print(f"This folder with earlier backups is not reachable: {path}", file=sys.stderr)


def _as_dict(copy: BackupCopy) -> dict[str, object]:
    return {
        "path": str(copy.path),
        "kind": copy.kind,
        "made": copy.made.isoformat(timespec="seconds"),
        "size": copy.size,
        "movies": copy.movies,
        "state": copy.state,
        "problem": copy.problem,
    }


def _restore(args: argparse.Namespace, catalog: Path) -> None:
    if (args.source is None) != args.latest:
        raise ValueError("Give a backup file, or use --latest.")
    source = args.source
    if source is None:
        good = newest_good(catalog)
        if good is None or good.kind == "archive":
            good = newest_good(
                catalog, [copy for copy in list_copies(catalog) if copy.kind != "archive"]
            )
        if good is None:
            raise ValueError("No backup can be read.")
        source = good.path
        print(f"Backup: {source}", file=sys.stderr)
    if args.preview:
        try:
            known = CatalogService(catalog).catalog if catalog.exists() else None
        except UNREADABLE:
            known = None
        print(preview_restore(args.new_file or catalog, source, known).text())
        return
    if args.new_file is not None:
        new_copy(source, args.new_file)
        return
    kept = CatalogService.restore_to(source, catalog).kept_file
    if kept is not None:
        print(f"The earlier file is kept: {kept}", file=sys.stderr)
