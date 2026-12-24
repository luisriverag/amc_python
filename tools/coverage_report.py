"""Summarize measured statements and branches for the Linux display job."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

DESKTOP = {"review", "getting_started", "accessibility", "template_editor", "workspace"}
# Minimum combined and branch percentages for the reference display job.
FLOORS = {
    "Total": (90, 85),
    "Desktop": (87, 78),
    "Web": (87, 81),
    "Core": (92, 87),
    "Tools": (88, 80),
    "migration.py": (95, 85),
    "portable.py": (88, 78),
    "review.py": (83, 70),
    "getting_started.py": (85, 70),
}


def group(path: str) -> str:
    module = Path(path).stem
    if path.startswith("tools/"):
        return "Tools"
    if module in DESKTOP or module == "gui" or module.startswith("gui_"):
        return "Desktop"
    if module == "web" or module.startswith("web_"):
        return "Web"
    return "Core"


def changed_lines(diff: str) -> dict[str, set[int]]:
    result: dict[str, set[int]] = {}
    current = None
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            current = None
        elif line.startswith("+++ b/"):
            current = result.setdefault(line[6:], set())
        elif current is not None and (
            match := re.match(r"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", line)
        ):
            start = int(match[1])
            current.update(range(start, start + int(match[2] or 1)))
    return result


def report(data: dict, diff: str = "") -> tuple[str, list[str]]:
    groups: dict[str, list[dict]] = {key: [] for key in FLOORS}
    changes = changed_lines(diff)
    added = missed = 0
    for path, entry in data["files"].items():
        path = path.replace("\\", "/")
        summary = entry["summary"]
        for key in ("Total", group(path), Path(path).name):
            if key in groups:
                groups[key].append(summary)
        if path in changes:
            missing = len(changes[path].intersection(entry["missing_lines"]))
            missed += missing
            added += missing + len(changes[path].intersection(entry["executed_lines"]))
    rows = ["| Area | Statements | Branches | Combined |", "| --- | ---: | ---: | ---: |"]
    errors = []
    for name, items in groups.items():
        lines = sum(s["num_statements"] for s in items)
        branches = sum(s["num_branches"] for s in items)
        hit = sum(s["covered_lines"] for s in items)
        taken = sum(s["covered_branches"] for s in items)
        if name == "Total" and hit * 100 < 93 * lines:
            errors.append("Statement coverage below 93%")
        if not lines or not branches:
            errors.append(f"Missing measurements for {name}")
            continue
        total = (hit + taken) / (lines + branches)
        branch = taken / branches
        rows.append(f"| {name} | {hit / lines:.2%} | {branch:.2%} | {total:.2%} |")
        for value, minimum, metric in zip((total, branch), FLOORS[name], ("combined", "branch")):
            if value * 100 < minimum:
                errors.append(f"{name} {metric} coverage {value:.3%} below {minimum}%")
    if added:
        rows.extend(["", f"Changed executable lines covered {added - missed}/{added}"])
        if missed * 10 > added:
            errors.append("Less than 90% of added or modified executable lines covered")
    return "\n".join(rows + ["", *errors]) + "\n", errors


def main() -> int:
    diff = ""
    if base := os.environ.get("COVERAGE_BASE"):
        diff = subprocess.check_output(
            ["git", "diff", "--no-color", "--unified=0", base, "HEAD", "--", "src/amc", "tools"],
            text=True,
        )
    summary, errors = report(json.loads(Path("coverage.json").read_text(encoding="utf-8")), diff)
    print(summary)
    if destination := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(destination).open("a", encoding="utf-8") as out:
            out.write(summary)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
