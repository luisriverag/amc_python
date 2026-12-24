"""Run an offline compatibility sweep of an extracted AMC Scripts directory."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from amc.model import Movie
from amc.script_runtime import preview_catalog_script, validate_catalog_script


def revise(source: Path, target: Path, recipe: dict) -> None:
    """Apply line edits only to known installer bytes, never to the user's files."""
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != recipe["sha256"]:
        raise ValueError(f"{source.name} differs from the original installer")
    if source.name == "omdb.ifs":
        fixture = Path(__file__).resolve().parents[1] / "tests/fixtures/script-runtime/omdb.ifs"
        shutil.copyfile(fixture, target)
        return
    lines = raw.split(b"\n")
    for number, replacement in recipe["lines"].items():
        index = int(number) - 1
        ending = b"\r" if lines[index].endswith(b"\r") else b""
        lines[index] = replacement.encode("ascii") + ending
    target.write_bytes(b"\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scripts", type=Path, help="directory containing the .ifs and .pas files")
    parser.add_argument("--json", action="store_true", help="include the outcome for each script")
    parser.add_argument("--parse-only", action="store_true", help="load syntax and units only")
    parser.add_argument(
        "--revisions",
        action="store_true",
        help="audit nine compatibility revisions in a temporary copy of the installer set",
    )
    parser.add_argument(
        "--recordings",
        type=Path,
        help="directory of per-script response tapes named SCRIPT.ifs.json",
    )
    parser.add_argument(
        "--pick-first",
        action="store_true",
        help="choose the first list or tree result in disposable previews",
    )
    args = parser.parse_args()
    if args.parse_only and (args.recordings or args.pick_first):
        parser.error("recordings and choices require preview mode")
    if args.recordings and not args.recordings.is_dir():
        parser.error("recordings must be a directory")
    paths = sorted(path for path in args.scripts.iterdir() if path.suffix.casefold() == ".ifs")
    if not paths:
        parser.error("no .ifs files found in the supplied directory")

    if args.recordings:
        available = {p.name + ".json" for p in paths}
        supplied = {p.name for p in args.recordings.glob("*.ifs.json")}
        if not available.intersection(supplied):
            parser.error("no matching SCRIPT.ifs.json recordings")
    if args.revisions:
        recipes = json.loads(
            Path(__file__).with_name("script-revisions.json").read_text(encoding="utf-8")
        )
        missing = recipes.keys() - {p.name for p in paths}
        if missing:
            parser.error(f"missing installer scripts: {sorted(missing)}")
        with TemporaryDirectory() as work:
            scratch = Path(work)
            for original in args.scripts.iterdir():
                if original.name in recipes:
                    revise(original, scratch / original.name, recipes[original.name])
                elif original.suffix.lower() in {".ifs", ".pas"}:
                    shutil.copyfile(original, scratch / original.name)
            audit([scratch / p.name for p in paths], args)
    else:
        audit(paths, args)


def audit(paths: list[Path], args: argparse.Namespace) -> None:
    counts: Counter[str] = Counter()
    results = []
    for path in paths:
        reason = ""
        changes = 0
        notices: list[str] = []
        tape = args.recordings / (path.name + ".json") if args.recordings else None
        if tape and not tape.is_file():
            tape = None
        try:
            if args.parse_only:
                validate_catalog_script(path)
            else:
                preview = preview_catalog_script(
                    path,
                    Movie(number=1, title="Example", original_title="Example"),
                    responses=tape,
                    choose_field=(lambda choices: 0 if choices else None)
                    if args.pick_first
                    else None,
                    prompt_input=lambda _title, _message, default: default or "Example",
                    notify=notices.append,
                )
                changes = len(preview.changes)
        except (ValueError, TypeError, OSError) as error:
            reason = str(error)
            status = (
                "request reached"
                if reason.startswith(
                    ("no recorded script response ", "no recorded script picture ")
                )
                else "blocked"
            )
        else:
            status = "parsed" if args.parse_only else "preview returned"
            if notices:
                reason = "message shown: " + notices[-1][:300]
        counts[status] += 1
        row = {"script": path.name, "status": status, "reason": reason, "changes": changes}
        if tape:
            row["recording"] = tape.name
        results.append(row)

    if args.json:
        report = {"total": len(paths), "counts": counts, "scripts": results}
        if args.pick_first:
            report["pick_first"] = True
        if args.recordings:
            report["recordings"] = sum("recording" in row for row in results)
        if args.revisions:
            report["revisions"] = True
        print(json.dumps(report, indent=2))
    else:
        mode = "without execution" if args.parse_only else "in an offline preview"
        if args.revisions:
            print("Using compatibility revisions")
        print(f"{len(paths)} scripts tested {mode}")
        for status, count in sorted(counts.items()):
            print(f"{count:3} {status}")


if __name__ == "__main__":
    main()
