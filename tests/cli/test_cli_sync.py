"""The sync and sync-start commands."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.cli import main
from amc.model import Movie
from amc.storage import load


@pytest.fixture
def copies(tmp_path, capsys):
    """Return the command and the two copies, with one difference of most kinds."""
    left = CatalogService(tmp_path / "desktop.json")
    left.add_many([Movie(title=f"Film {i}", year=2000 + i) for i in range(1, 7)])
    paths = [tmp_path / name for name in ("desktop.json", "common.json", "laptop.json")]
    assert main(["-c", str(paths[0]), "sync-start", str(paths[1]), str(paths[2])]) == 0
    assert "Common copy" in capsys.readouterr().out
    left, right = CatalogService(paths[0]), CatalogService(paths[2])
    left.replace(1, replace(left.catalog.get(1), director="Left"))
    right.replace(1, replace(right.catalog.get(1), director="Right", country="Peru"))
    left.replace(2, replace(left.catalog.get(2), comments="Mine"))
    left.check_out(3, "Sam")
    right.remove_many([2, 3])
    left.remove(4)
    left.add(Movie(title="New here", year=1990))
    right.add(Movie(title="New there", year=1991))
    return ["-c", str(paths[0]), "sync", str(paths[2]), str(paths[1])], paths[0], paths[2]


def run(capsys, *args):
    code = main([*args, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_preview_shows_every_row_and_writes_nothing(copies, capsys):
    command, left, right = copies
    before = left.read_bytes(), right.read_bytes()
    assert main(command) == 1
    text = capsys.readouterr().out
    assert "Changed since the common copy: Comments: — → Mine" in text
    assert "Warning: this movie is lent to Sam." in text
    assert "Nothing was written." in text and "are not compared" in text
    code, report = run(capsys, *command)
    assert code == 1 and not report["applied"]
    assert report["counts"] == {
        "conflict": 1,
        "deletion-conflict": 2,
        "local": 1,
        "incoming": 1,
        "new-local": 1,
        "new-incoming": 1,
        "deleted-local": 1,
    }
    assert len(report["rows"]) == sum(report["counts"].values())
    code, report = run(capsys, *command, "--status", "conflict")
    assert [row["field"] for row in report["rows"]] == ["director"]
    assert (left.read_bytes(), right.read_bytes()) == before


def test_choices_by_status_movie_and_row_then_an_empty_review(copies, capsys):
    command, left, right = copies
    choices = [
        *("--one-sided", "--choose", "conflict=incoming", "--choose", "deletion-conflict=delete"),
        *("--movie", "2=keep", "--apply", "--update-common"),
    ]
    code, report = run(capsys, *command, *choices)
    # Deleting for a whole status does not include a movie on loan.
    assert code == 1 and report["left"] == 1 and report["applied"]
    assert load(left).get(3).borrower == "Sam"
    assert [load(p).get(1).director for p in (left, right)] == ["Right", "Right"]
    assert [load(p).get(2).comments for p in (left, right)] == ["Mine", "Mine"]
    titles = [{movie.display_title() for movie in load(p)} for p in (left, right)]
    assert titles[0] - titles[1] == {"Film 3"} and not titles[1] - titles[0]
    assert "Film 4" not in titles[1] and {"New here", "New there"} <= titles[0]
    code, report = run(capsys, *command)
    assert (code, report["counts"]) == (1, {"deletion-conflict": 1})
    key = report["rows"][0]["key"]
    assert main([*command, "--row", f"{key}=delete", "--apply", "--update-common"]) == 0
    text = capsys.readouterr().out
    assert "Warning: “Film 3” (#3) is lent to Sam and is deleted" in text
    assert "Differences left: 0" in text
    undo = [line.strip() for line in text.splitlines() if line.startswith("  amc -c")]
    assert len(undo) == 2 and str(left) in undo[0] and str(right) in undo[1]
    assert run(capsys, *command)[0] == 0


def test_choices_file_and_pairs(tmp_path, copies, capsys):
    command, left, right = copies
    # “New here” has number 7 in both copies.
    paired = [*command, "--pair", ":7:7"]
    code, report = run(capsys, *paired)
    rows = {row["field"]: row for row in report["rows"] if row["local_number"] == 7}
    assert set(rows) >= {"movie_id", "year", "title"}
    chosen = tmp_path / "choices.json"
    chosen.write_text(json.dumps({rows["year"]["key"]: "incoming"}), encoding="utf-8")
    code, report = run(capsys, *paired, "--choices", str(chosen), "--apply")
    assert report["applied"] and load(left).get(7).year == 1991
    assert load(left).get(7).title == "New here"


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--choose", "conflict"], "NAME=CHOICE"),
        (["--choose", "nothing=local"], "Unknown status"),
        (["--choose", "conflict=keep"], "cannot use the choice"),
        (["--movie", "x=keep"], "movie number"),
        (["--movie", "99=keep"], "Movie 99 has no difference"),
        (["--row", "no/row=local"], "existing synchronization row"),
        (["--pair", "1:2"], "COMMON:LOCAL:INCOMING"),
        (["--pair", ":1:4"], "known movie identity"),
        (["--pair", ":1:2"], "Movie 2 is not in laptop.json"),
        (["--update-common"], "needs --apply"),
    ],
)
def test_wrong_choices_are_errors_and_write_nothing(copies, capsys, extra, message):
    command, left, right = copies
    before = left.read_bytes(), right.read_bytes()
    assert main([*command, *extra]) == 2
    assert message in capsys.readouterr().err
    assert (left.read_bytes(), right.read_bytes()) == before


def test_letters_that_an_amc_file_cannot_hold_are_reported_first(tmp_path, capsys):
    left = CatalogService(tmp_path / "a.json")
    left.add_many([Movie(original_title="One"), Movie(original_title="Two")])
    files = [str(tmp_path / name) for name in ("a.json", "common.json", "b.amc")]
    assert main(["-c", files[0], "sync-start", files[1], files[2]]) == 0
    left = CatalogService(files[0])
    left.replace(1, replace(left.catalog.get(1), director="黒澤"))
    left.replace(2, replace(left.catalog.get(2), director="Ana"))
    command = ["-c", files[0], "sync", files[2], files[1], "--one-sided"]
    before = (tmp_path / "b.amc").read_bytes()
    capsys.readouterr()
    assert main(command) == 1
    assert "Problem: “One” · Director: b.amc is an AMC file" in capsys.readouterr().out
    assert main([*command, "--apply"]) == 2
    assert "Nothing was written" in capsys.readouterr().err
    assert (tmp_path / "b.amc").read_bytes() == before
    assert main([*command, "--apply", "--skip-problems"]) == 1
    assert [movie.director for movie in load(files[2])] == ["", "Ana"]


def test_sync_start_never_replaces_a_file(tmp_path, capsys):
    service = CatalogService(tmp_path / "a.json")
    service.add(Movie(title="One"))
    taken = tmp_path / "taken.json"
    taken.write_text("mine", encoding="utf-8")
    assert main(["-c", str(service.path), "sync-start", str(taken)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert taken.read_text(encoding="utf-8") == "mine"
    assert main(["-c", str(service.path), "sync-start", str(service.path)]) == 2
    assert "different file" in capsys.readouterr().err
