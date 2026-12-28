import csv
import re
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent.parent
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^]]+\]\(([^)]+)\)")


def test_relative_markdown_links_resolve():
    missing = []
    for document in sorted(ROOT.rglob("*.md")):
        if any(
            part in {".git", ".venv", "venv", "build", "dist", "upstream"}
            for part in document.parts
        ):
            continue
        text = document.read_text(encoding="utf-8")
        for target in MARKDOWN_LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            relative = unquote(target.split("#", 1)[0])
            if relative and not (document.parent / relative).resolve().exists():
                missing.append(f"{document.relative_to(ROOT)} -> {target}")
    assert missing == []


_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*$", re.MULTILINE)
_INLINE_CODE = re.compile(r"`([^`]*)`")
_NON_SLUG_CHAR = re.compile(r"[^\w\s-]", re.UNICODE)
_WHITESPACE_RUN = re.compile(r"\s+")


def _heading_slugs(markdown: str) -> set[str]:
    """Reproduce GitHub's heading-to-anchor slug algorithm closely enough to
    check `#anchor` links: lowercase, drop inline-code backticks (keeping
    their text), strip punctuation other than spaces/hyphens, spaces become
    hyphens, and a repeated slug gets a `-1`, `-2`, ... suffix."""
    used: dict[str, int] = {}
    slugs: set[str] = set()
    for heading in _HEADING.findall(markdown):
        text = _INLINE_CODE.sub(r"\1", heading).strip().lower()
        text = _NON_SLUG_CHAR.sub("", text)
        slug = _WHITESPACE_RUN.sub("-", text.strip())
        if slug in used:
            used[slug] += 1
            slug = f"{slug}-{used[slug]}"
        else:
            used[slug] = 0
        slugs.add(slug)
    return slugs


def test_markdown_link_anchors_resolve():
    """A `path#anchor`/`#anchor` link must name a heading that actually
    exists in the target document (or the current one), not just a file
    that exists — `test_relative_markdown_links_resolve` above deliberately
    only checks the file part."""
    documents = [
        document
        for document in sorted(ROOT.rglob("*.md"))
        if not any(
            part in {".git", ".venv", "venv", "build", "dist", "upstream"}
            for part in document.parts
        )
    ]
    slugs_by_path = {
        document: _heading_slugs(document.read_text(encoding="utf-8")) for document in documents
    }
    broken = []
    for document in documents:
        text = document.read_text(encoding="utf-8")
        for target in MARKDOWN_LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if "#" not in target:
                continue
            relative, anchor = target.split("#", 1)
            target_path = (
                document if not relative else (document.parent / unquote(relative)).resolve()
            )
            slugs = slugs_by_path.get(target_path)
            if slugs is not None and anchor not in slugs:
                broken.append(f"{document.relative_to(ROOT)} -> {target}")
    assert broken == []


def test_port_audit_current_counts_match_repository():
    audit = (ROOT / "docs" / "PORT_AUDIT.md").read_text(encoding="utf-8")
    functional_modules = [
        path for path in (ROOT / "src" / "amc").glob("*.py") if path.name != "__init__.py"
    ]
    tools = list((ROOT / "tools").glob("*.py"))
    assert f"{len(functional_modules)} functional package modules" in audit
    assert f"{len(tools)} repository tools" in audit


def test_v1_script_ledger_covers_the_installer_inventory():
    docs = ROOT / "docs"
    inventory = set(
        re.findall(
            r"^.+\.ifs$", (docs / "upstream-script-inventory.md").read_text(encoding="utf-8"), re.M
        )
    )
    with (docs / "script-results-v1.tsv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert len(rows) == len(inventory) == 242
    assert {row["Installer script"] for row in rows} == inventory
    assert all(re.fullmatch(r"[a-f0-9]{64}", row["Installer SHA-256"]) for row in rows)
    supported = {
        row["Installer script"] for row in rows if row["v1 support"] == "verified local workflow"
    }
    assert supported == {"SwapFields.ifs", "XMLImport.ifs"}


def test_readme_port_progress_matches_implementation_plan():
    plan = (ROOT / "docs" / "IMPLEMENTATION_PLAN.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    complete = len(re.findall(r"^- \[x\]", plan, re.MULTILINE))
    total = complete + len(re.findall(r"^- \[ \]", plan, re.MULTILINE))
    percent = round(complete / total * 100)

    assert f"**{percent}% — {complete} of {total} implementation-plan" in readme
    progress = re.search(r"`([█░]+)` \*\*(\d+) / (\d+)\*\*", readme)
    assert progress is not None
    assert (progress.group(1).count("█"), len(progress.group(1))) == (complete, total)
    assert progress.groups()[1:] == (str(complete), str(total))


def test_readme_commands_are_registered_by_cli_parser():
    from amc.cli import parser

    help_text = parser().format_help()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    examples = (ROOT / "docs/cli-examples.md").read_text(encoding="utf-8")
    commands = {
        match.group(1)
        for match in re.finditer(
            r"^amc(?: -c \S+)? ([a-z][a-z-]+)", readme + "\n" + examples, re.MULTILINE
        )
    }
    assert commands
    assert all(command in help_text for command in commands)


def test_collector_tasks_cover_original_forms_and_main_actions():
    plan = (ROOT / "docs/V1_PLAN.md").read_text(encoding="utf-8")
    work = set(re.findall(r"^\| ([A-E]\d+) \|", plan, re.MULTILINE))
    scenarios, crosswalk = plan.split("### Original interface crosswalk")
    tasks = {}
    for line in scenarios.splitlines():
        if line.startswith("| U"):
            task, parent, goal, check = map(str.strip, line.strip("|").split("|"))
            assert task not in tasks and parent in work and goal and check, line
            tasks[task] = parent

    forms = set()
    actions = set()
    for line in crosswalk.splitlines():
        if line.startswith("| U"):
            ids, windows, commands = line.strip("|").split("|")
            assert set(ids.split()) <= tasks.keys(), line
            forms.update(windows.split())
            actions.update(commands.split())

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"{len(tasks)} tasks" in readme
    assert f"{len(actions - {'—'})} main-window actions" in readme

    inventory = ROOT / "docs/upstream/interface-checklist.tsv"
    with inventory.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    assert forms - {"—"} == {Path(row["Form"]).stem for row in rows}
    assert actions - {"—"} == {
        row["Command or handler"].removeprefix("Action")
        for row in rows
        if row["Form"] == "main.dfm" and row["Command or handler"].startswith("Action")
    }


def test_milestone_reviews_cover_each_work_item_and_collector_task_once():
    plan = (ROOT / "docs/V1_PLAN.md").read_text(encoding="utf-8")
    work = re.findall(r"^\| ([A-E]\d+) \| P[01] \|", plan, re.MULTILINE)
    tasks = re.findall(r"^\| (U\d+) \| [A-E]\d+ \|", plan, re.MULTILINE)
    reviews = set()
    scheduled_work = []
    scheduled_tasks = []
    for line in plan.splitlines():
        if re.match(r"^\| R\d+ \|", line):
            run, milestone, items, checks, demo = map(str.strip, line.strip("|").split("|"))
            assert run not in reviews and milestone and demo, line
            reviews.add(run)
            scheduled_work.extend(items.split())
            scheduled_tasks.extend(checks.split())

    assert reviews and work and tasks
    assert sorted(scheduled_work) == sorted(work)
    assert sorted(scheduled_tasks) == sorted(tasks)


def test_every_collector_task_has_a_participant_session():
    plan = (ROOT / "docs/V1_PLAN.md").read_text(encoding="utf-8")
    tasks = set(re.findall(r"^\| (U\d+) \| [A-E]\d+ \|", plan, re.MULTILINE))
    sessions = set()
    covered = set()
    for line in plan.splitlines():
        if re.match(r"^\| S\d+ \|", line):
            session, context, checks, question = map(str.strip, line.strip("|").split("|"))
            assert session not in sessions and context and checks and question, line
            sessions.add(session)
            assert len(checks.split()) == len(set(checks.split())), line
            covered.update(checks.split())

    assert sessions and covered == tasks


def test_interface_triage_owners_and_priority_test_links():
    import ast
    from collections import Counter

    def rows(name):
        with (ROOT / "docs/upstream" / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    inventory = rows("interface-checklist.tsv")
    owners = rows("interface-triage.tsv")
    assert Counter(row["Form"] for row in owners) == Counter({row["Form"]: 1 for row in inventory})
    plan = (ROOT / "docs/V1_PLAN.md").read_text(encoding="utf-8")
    ids = set(re.findall(r"^\| ([A-E]\d+) \| P[01] \|", plan, re.MULTILINE))
    for owner in owners:
        assert owner["Follow-up"] and {owner["Desktop lead ID"], owner["Web lead ID"]} <= ids
    totals = [sum(row[k] == "Review" for row in inventory) for k in ("Desktop", "Web")]
    assert f"{totals[0]:,} desktop and {totals[1]:,} web" in plan
    tests = {}
    for row in inventory:
        if row["Priority"] not in ("P0", "P1"):
            continue
        assert "Review" not in (row["Desktop"], row["Web"])
        for selector in row["Automated test"].split(" | "):
            path, func = selector.split("::")
            if path not in tests:
                tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
                tests[path] = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
            assert func in tests[path], selector
