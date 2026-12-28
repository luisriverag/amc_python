"""Keep the interface checklist and the numbers quoted from it true."""

import ast
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORDS = {"Available", "Partial", "Different", "Missing", "N/A", "Desktop only", "Upstream stub"}


def _rows() -> list[dict[str, str]]:
    path = ROOT / "docs/upstream/interface-checklist.tsv"
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def missing_controls(rows: list[dict[str, str]]) -> tuple[int, int, int]:
    """Count distinct controls, and those missing on the desktop and on the web.

    A control is a command of a form, or an object without a command. Several menu
    entries for one command count once. Rows that do not apply are left out. A
    control is missing when any of its entries is.
    """
    every: set[tuple[str, str]] = set()
    missing: dict[str, set[tuple[str, str]]] = {"Desktop": set(), "Web": set()}
    for row in rows:
        if row["Status"] in {"N/A", "Upstream stub"}:
            continue
        command = row["Command or handler"].strip("- ")
        control = (row["Form"], command or row["Object"])
        every.add(control)
        for side, found in missing.items():
            if row[side] == "Missing":
                found.add(control)
    return len(every), len(missing["Desktop"]), len(missing["Web"])


def test_documents_quote_the_current_number_of_missing_controls():
    total, desktop, web = missing_controls(_rows())
    sentence = (
        f"{desktop} of {total} distinct controls are missing on the desktop and {web} on the web"
    )
    for name in ("docs/ROADMAP.md", "docs/V1_PLAN.md", "README.md"):
        text = " ".join((ROOT / name).read_text(encoding="utf-8").split())
        assert sentence in text, f"{name} must say: {sentence}"
        assert len(re.findall(r"\d+ of \d+ distinct", text)) == 1, name


def test_counting_groups_commands_and_leaves_out_what_does_not_apply():
    def row(name, command, status, web="Available"):
        return {
            "Form": "a.dfm",
            "Object": name,
            "Command or handler": command,
            "Status": status,
            "Desktop": status,
            "Web": web,
        }

    rows = [
        row("Menu", "Save", "Available"),
        row("Button", "Save", "Missing", "Missing"),
        row("Box", "", "Partial", "Missing"),
        row("Label", "", "N/A", "N/A"),
    ]
    assert missing_controls(rows) == (2, 1, 2)


def test_statuses_agree_and_name_what_they_mean():
    problems = []
    for line, row in enumerate(_rows(), 2):
        status, desktop, web = row["Status"], row["Desktop"], row["Web"]
        equivalent = row["Python equivalent"] != "-"
        if not {status, desktop, web} <= WORDS:
            problems.append(f"{line}: unknown word")
        # Status repeats the desktop word. A stub has nothing to compare.
        if desktop != ("N/A" if status == "Upstream stub" else status):
            problems.append(f"{line}: Status and Desktop differ")
        if status == "Available" and not equivalent:
            problems.append(f"{line}: Available without an equivalent")
        if desktop == web == "Missing" and equivalent:
            problems.append(f"{line}: Missing with an equivalent")
        if "Missing" in (desktop, web) and row["Known differences"] == "-":
            problems.append(f"{line}: Missing without an explanation")
    assert not problems, "\n".join(problems)


def test_every_named_test_exists():
    names: dict[str, set[str]] = {}
    problems = []
    for line, row in enumerate(_rows(), 2):
        if row["Automated test"] == "-":
            continue
        for selector in row["Automated test"].split(" | "):
            path, _, function = selector.partition("::")
            if path not in names:
                file = ROOT / path
                tree = ast.parse(file.read_text(encoding="utf-8")) if file.is_file() else None
                nodes = tree.body if tree else []
                names[path] = {node.name for node in nodes if isinstance(node, ast.FunctionDef)}
            if function not in names[path]:
                problems.append(f"{line}: {selector}")
    assert not problems, "\n".join(problems)


def test_menu_commands_in_the_checklist_exist():
    """Every ``Menu → Command`` names a label of the program."""
    labels = set()
    for path in (ROOT / "src/amc").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                labels.add(node.value.rstrip(".…"))
    pattern = re.compile(r"\b(?:File|Edit|Movie|Tools|View|Help|More|Preferences) → ([^→;,(]+)")
    problems = [
        f"{line}: {label}"
        for line, row in enumerate(_rows(), 2)
        for label in pattern.findall(row["Python equivalent"])
        if label.strip() not in labels
    ]
    assert not problems, "\n".join(problems)


def test_readme_mapping_figures_match_inventories():
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    rows = _rows()
    forms = {row["Form"] for row in rows}
    statuses = [row["Web"] for row in rows]
    assert f"{len(rows):,} entries across {len(forms)} forms" in readme
    assert f"{statuses.count('Different')} entries marked Different" in readme
    assert f"{statuses.count('Desktop only')} marked Desktop only" in readme

    inventory = ROOT / "docs/upstream/retained-files.tsv"
    with inventory.open(encoding="utf-8", newline="") as stream:
        targets = [row["python_target"] for row in csv.DictReader(stream, delimiter="\t")]
    omitted = targets.count("omitted")
    references = targets.count("reference")
    mapped = len(targets) - omitted - references
    assert f"{len(targets)} retained files" in readme
    assert f"maps {mapped} paths" in readme
    assert f"records {omitted} omissions and keeps {references} as references" in readme
