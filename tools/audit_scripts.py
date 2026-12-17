"""Run an offline compatibility sweep of an extracted AMC Scripts directory."""

import argparse
import json
from collections import Counter
from pathlib import Path

from amc.model import Movie
from amc.script_runtime import preview_catalog_script, validate_catalog_script


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scripts", type=Path, help="directory containing the .ifs and .pas files")
    parser.add_argument("--json", action="store_true", help="include the outcome for each script")
    parser.add_argument("--parse-only", action="store_true", help="load syntax and units only")
    args = parser.parse_args()
    paths = sorted(path for path in args.scripts.iterdir() if path.suffix.casefold() == ".ifs")
    if not paths:
        parser.error("no .ifs files found in the supplied directory")

    counts: Counter[str] = Counter()
    results = []
    for path in paths:
        reason = ""
        changes = 0
        try:
            if args.parse_only:
                validate_catalog_script(path)
            else:
                preview = preview_catalog_script(
                    path,
                    Movie(number=1, title="Example", original_title="Example"),
                    prompt_input=lambda _title, _message, default: default or "Example",
                )
                changes = len(preview.changes)
        except (ValueError, TypeError) as error:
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
        counts[status] += 1
        results.append(
            {"script": path.name, "status": status, "reason": reason, "changes": changes}
        )

    if args.json:
        print(json.dumps({"total": len(paths), "counts": counts, "scripts": results}, indent=2))
    else:
        mode = "without execution" if args.parse_only else "in an offline preview"
        print(f"{len(paths)} scripts tested {mode}")
        for status, count in sorted(counts.items()):
            print(f"{count:3} {status}")


if __name__ == "__main__":
    main()
