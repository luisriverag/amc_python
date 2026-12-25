"""Keep the numbers in the documents equal to the script results table."""

import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
RECORDINGS = ROOT / "tests/fixtures/script-replays"
NONE = "—"


def results():
    with (ROOT / "docs/script-results-v1.tsv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def text(name):
    """Return a document as one line, so a new line break never matters."""
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def test_documents_repeat_the_counts_of_the_results_table():
    rows = results()
    outcomes = Counter(row["Offline outcome"] for row in rows)
    assert set(outcomes) == {"preview returned", "request reached", "blocked"}
    previews, requests, blocked = (
        outcomes[name] for name in ("preview returned", "request reached", "blocked")
    )
    sources = Counter(row["Audit source"] for row in rows)
    schemes = Counter(row["Unrecorded request"].split()[0] for row in rows)
    recordings = sum(row["Recording"] != NONE for row in rows)
    audit = text("docs/v1-native-and-scripts.md")
    for sentence in (
        f"covered all {len(rows)} upstream entries. It returned {previews} previews, "
        f"reached {requests} unrecorded requests, and stopped at {blocked} other blockers.",
        f"The parser accepted {sources['installer original']} unmodified originals "
        f"and all {len(rows)} entries",
        f"{recordings} synthetic response files",
        f"Of the {requests} unmatched requests, {schemes['HTTP']} used HTTP "
        f"and {schemes['HTTPS']} used HTTPS.",
    ):
        assert sentence in audit
    assert (
        f"covered all {len(rows)} scripts. It returned {previews} previews, reached {requests} "
        f"unrecorded requests, and stopped at {blocked} other places."
    ) in text("README.md")
    tested = re.search(r"With the second set, the numbers are (\d+) scripts and (\d+) ", audit)
    assert tested
    assert f"ran {tested[1]} original scripts, including {tested[2]} " in text("README.md")


def test_results_table_and_recordings_agree():
    rows = results()
    listed = {row["Recording"] for row in rows} - {NONE}
    assert listed == {path.name for path in RECORDINGS.glob("*.ifs.json")}
    for row in rows:
        assert row["Recording"] in {NONE, row["Installer script"] + ".json"}
        waiting = row["Offline outcome"] == "request reached"
        assert waiting == (row["Unrecorded request"] != NONE), row["Installer script"]
        assert not waiting or row["Changes"] == "0"


def test_document_counts_the_scripts_with_marked_pages():
    marked = [
        path.name
        for path in RECORDINGS.glob("*.ifs.json")
        if any(item.get("synthetic") for item in json.loads(path.read_text(encoding="utf-8")))
    ]
    assert f"runs {len(marked)} original scripts from search to saved movie" in text(
        "docs/v1-native-and-scripts.md"
    )


def test_bundled_scripts_still_give_the_results_in_the_table(tmp_path):
    with ZipFile(ROOT / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        for name in archive.namelist():
            assert Path(name).name == name
            (tmp_path / name).write_bytes(archive.read(name))
    listed = {row["Installer script"]: row for row in results()}
    originals = {
        name
        for name, row in listed.items()
        if (tmp_path / name).is_file()
        and hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == row["Installer SHA-256"]
    }
    assert len(originals) == 112
    command = [sys.executable, str(ROOT / "tools/audit_scripts.py"), str(tmp_path)]
    command += ["--pick-first", "--json", "--recordings", str(RECORDINGS)]
    done = subprocess.run(command, capture_output=True, encoding="utf-8", check=True, timeout=120)
    found = {row["script"]: row for row in json.loads(done.stdout)["scripts"]}
    different = {
        name: (found[name]["status"], found[name]["changes"], found[name]["reason"])
        for name in originals
        if (found[name]["status"], str(found[name]["changes"]))
        != (listed[name]["Offline outcome"], listed[name]["Changes"])
    }
    # The package has no copy of StringUtils1.pas. These three check its version first.
    missing_unit = {"Cineguide_nl.ifs", "dvdempire.ifs", "MovieMeter (NL).ifs"}
    assert set(different) == missing_unit
    assert all("stringutils1_version" in result[2] for result in different.values())
