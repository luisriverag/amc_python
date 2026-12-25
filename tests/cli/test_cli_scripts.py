"""Script updates, older versions and the movies of a script run on the command line."""

import json

import pytest

from amc import Catalog, Movie
from amc.cli import main
from amc.storage import load, save

UNIT = b"unit Helper;\nconst Text='old';\nend."
SCRIPT = b"uses Helper;\nbegin SetField(fieldComments, Text); end."
NEW = b"uses Helper;\nbegin SetField(fieldComments, Text + 'er'); end."


@pytest.fixture
def folder(tmp_path, monkeypatch):
    for name, data in {"a.ifs": SCRIPT, "b.ifs": SCRIPT, "Helper.pas": UNIT}.items():
        (tmp_path / name).write_bytes(data)
    monkeypatch.setattr("amc.cli_scripts.download_script_update", lambda _name: NEW)
    new = UNIT.replace(b"old", b"new")
    monkeypatch.setattr("amc.cli_scripts.PublisherUnits.download", lambda _self, _name: new)
    return tmp_path


def test_update_script_shows_installs_and_goes_back(folder, capsys):
    script = str(folder / "a.ifs")
    assert main(["update-script", script]) == 0
    text = capsys.readouterr().out
    assert "+const Text='new';" in text and "also used by b.ifs" in text
    assert "Nothing was installed." in text and (folder / "a.ifs").read_bytes() == SCRIPT
    total = next(line for line in text.splitlines() if line.startswith("SHA-256: "))[9:]
    install = ["update-script", script, "--install", "--unit", "Helper.pas=shared"]
    assert main([*install, "--sha256", "0" * 64, "--replace-changed"]) == 2
    assert main([*install, "--sha256", total]) == 2
    assert "Add --replace-changed" in capsys.readouterr().err
    assert main(["update-script", script, "--install", "--unit", "Helper"]) == 2
    assert main(["update-script", script, "--install", "--unit", "Helper=x"]) == 2
    assert (folder / "Helper.pas").read_bytes() == UNIT
    assert main([*install, "--sha256", total, "--replace-changed"]) == 0
    assert (folder / "a.ifs").read_bytes() == NEW and b"new" in (folder / "Helper.pas").read_bytes()
    capsys.readouterr()

    assert main(["script-versions", script]) == 0
    version = capsys.readouterr().out.split("\t")[0]
    assert main(["script-versions", script, "--compare", version]) == 0
    assert "+const Text='old';" in capsys.readouterr().out
    assert (folder / "a.ifs").read_bytes() == NEW
    assert main(["script-versions", script, "--restore", version]) == 0
    assert (folder / "a.ifs").read_bytes() == SCRIPT
    assert (folder / "Helper.pas").read_bytes() == UNIT
    assert main(["script-versions", script, "--restore", "../x"]) == 2
    assert main(["update-script", str(folder / "none.ifs")]) == 2


def test_run_script_on_all_or_checked_movies(folder, capsys):
    path = folder / "movies.json"
    save(Catalog([Movie(number=1, checked=True), Movie(number=2), Movie(number=3)]), path)
    run = ["-c", str(path), "run-script", str(folder / "a.ifs")]
    assert main(run) == 2
    assert main([*run, "1", "--all"]) == 2
    assert main([*run, "--all"]) == 0
    assert len(json.loads(capsys.readouterr().out)["movies"]) == 3
    assert main([*run, "--checked", "--apply", "--pictures", "pictures_folder"]) == 0
    assert [movie.comments for movie in load(path)] == ["old", "", ""]
