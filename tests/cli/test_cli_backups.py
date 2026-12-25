"""Commands for backups, and exports that would replace files."""

import json
import shutil

import pytest

from amc.application import CatalogService
from amc.cli import main
from amc.model import Movie
from amc.storage import load


@pytest.fixture
def library(tmp_path):
    folder = tmp_path / "home"
    folder.mkdir()
    service = CatalogService(folder / "library.json")
    service.add_many([Movie(title="Alien"), Movie(title="Brazil")])
    return service


def _run(library, *args):
    return main(["-c", str(library.path), *map(str, args)])


def test_make_list_and_check_backups(library, tmp_path, capsys):
    assert _run(library, "backups") == 0
    assert capsys.readouterr().out == "No backups found.\n"
    assert _run(library, "backup") == 0
    made = capsys.readouterr().out.strip()
    assert len(load(made)) == 2
    copy = tmp_path / "copy.json"
    assert _run(library, "backup", copy) == 0
    before = copy.read_bytes()
    library.add(Movie(title="Cube"))
    capsys.readouterr()
    assert _run(library, "backup", copy) == 2
    assert "--replace" in capsys.readouterr().err and copy.read_bytes() == before
    assert _run(library, "backup", copy, "--replace") == 0
    assert len(load(copy)) == 3
    copy.write_bytes(before[:60])
    capsys.readouterr()
    assert _run(library, "backups") == 0
    text = capsys.readouterr().out
    assert "damaged" in text and "2 movies" in text and f"Last good backup: {''}" in text
    assert _run(library, "backups", "--json") == 0
    rows = json.loads(capsys.readouterr().out)["backups"]
    assert {row["state"] for row in rows} == {"good", "damaged"}
    assert {"named", "file", "previous"} == {row["kind"] for row in rows}
    assert _run(library, "backups", "--no-check", "--json") == 0
    rows = json.loads(capsys.readouterr().out)["backups"]
    assert {row["state"] for row in rows} == {"unchecked"}


def test_preview_restore_and_new_file(library, tmp_path, capsys):
    copy = tmp_path / "copy.json"
    _run(library, "backup", copy)
    library.add(Movie(title="Later"))
    before = library.path.read_bytes()
    capsys.readouterr()
    assert _run(library, "restore", copy, "--preview") == 0
    assert "removed: 1. (#3 Later)" in capsys.readouterr().out
    new = tmp_path / "new.json"
    assert _run(library, "restore", copy, "--as", new) == 0
    assert len(load(new)) == 2 and library.path.read_bytes() == before
    assert _run(library, "restore", copy, "--as", new) == 2
    assert _run(library, "restore", copy, "--as", tmp_path / "new.xml") == 2
    assert _run(library, "restore") == 2
    assert _run(library, "restore", copy, "--latest") == 2
    capsys.readouterr()
    assert _run(library, "restore", copy) == 0
    kept = capsys.readouterr().err.split("kept: ")[1].strip()
    assert len(load(library.path)) == 2
    with open(kept, "rb") as stream:
        assert stream.read() == before


def test_a_damaged_catalog_points_to_its_backups(library, capsys):
    library.back_up_now()
    library.path.write_text("damaged", encoding="utf-8")
    assert _run(library, "list") == 2
    assert "backups command" in capsys.readouterr().err
    assert _run(library, "restore", "--latest", "--preview") == 0
    assert "missing or cannot be read" in capsys.readouterr().out
    assert _run(library, "restore", "--latest") == 0
    assert len(load(library.path)) == 2


def test_portable_report_scripts_and_a_missing_drive(library, tmp_path, capsys):
    library.add(Movie(title="Film", picture="gone.jpg", file_path="film.mkv"))
    script = tmp_path / "mine.ifs"
    script.write_text("program x;", encoding="utf-8")
    assert _run(library, "portable", "report", "--script", script) == 0
    text = capsys.readouterr().out
    assert "gone.jpg" in text and "film.mkv" in text and "Scripts: 1." in text
    archive = tmp_path / "all.zip"
    assert _run(library, "portable", "pack") == 2
    assert _run(library, "portable", "pack", archive) == 2 and not archive.exists()
    options = ("--leave-out-missing", "--script", script)
    assert _run(library, "portable", "pack", archive, *options) == 0
    capsys.readouterr()
    assert main(["-c", str(archive), "portable", "restore", str(tmp_path / "New")]) == 0
    assert "not-in-archive.txt" in capsys.readouterr().err
    assert (tmp_path / "New" / "scripts" / "mine.ifs").is_file()

    usb = tmp_path / "usb"
    assert _run(library, "portable", "rotate", usb, "--leave-out-missing") == 0
    shutil.move(usb, tmp_path / "usb1")
    assert _run(library, "portable", "rotate", usb, "--leave-out-missing") == 2
    assert not usb.exists()
    capsys.readouterr()
    assert _run(library, "backups", "--folder", tmp_path / "usb1") == 0
    output = capsys.readouterr()
    assert "Portable archive" in output.out and "usb" in output.err
    options = ("--leave-out-missing", "--new-folder")
    assert _run(library, "portable", "rotate", usb, *options) == 0


def test_html_export_refuses_to_replace_pages(library, tmp_path, capsys):
    template = tmp_path / "page.html"
    template.write_text("$$ITEM_FORMATTEDTITLE", encoding="utf-8")
    site = tmp_path / "site"
    site.mkdir()
    (site / "1.html").write_text("mine", encoding="utf-8")
    command = (
        *("export-html-template", site / "index.html"),
        *("--full-template", template, "--individual-template", template),
    )
    assert _run(library, *command) == 2
    assert "would replace 1 existing file(s): 1.html" in capsys.readouterr().err
    assert [path.name for path in site.iterdir()] == ["1.html"]
    assert (site / "1.html").read_text(encoding="utf-8") == "mine"
    assert _run(library, *command, "--replace") == 0
    assert (site / "1.html").read_text(encoding="utf-8") == "Alien"
    assert _run(library, *command) == 0  # The same pages again lose nothing.
