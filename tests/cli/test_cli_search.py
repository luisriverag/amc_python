"""Search expressions on the command line."""

import json

import pytest

from amc import Catalog, Movie
from amc.cli import main
from amc.storage import save


@pytest.fixture
def run(tmp_path, capsys):
    path = tmp_path / "movies.json"
    movies = [
        Movie(number=1, title="Alien", year=1979, checked=True),
        Movie(number=2, title="Heat", year=1995),
        Movie(number=3, title="Moon", year=2009, checked=True),
    ]
    save(Catalog(movies), path)

    def call(*arguments):
        status = main(["-c", str(path), *arguments])
        captured = capsys.readouterr()
        return status, captured.out, captured.err

    return call


def numbers(answer):
    return [movie["number"] for movie in json.loads(answer[1])]


def test_search_and_list(run):
    old = ("--expression", "[Year] < 2000")
    assert numbers(run("search", *old, "--json")) == [1, 2]
    assert numbers(run("search", "alien", *old, "--json")) == [1]
    assert numbers(run("search", *old, "--reverse", "--json")) == [3]
    assert numbers(run("list", "-e", '[Title] <== "^M"', "--json")) == [3]
    status, _, error = run("search")
    assert status and "Give a text to search for, or --expression." in error


def test_a_mistake_is_marked(run):
    status, out, error = run("list", "--expression", "[Year] > 5 and [Nope] = 1")
    assert status and not out
    assert error.splitlines() == [
        "amc: Unknown search field [Nope]. (Character 16)",
        "[Year] > 5 and [Nope] = 1",
        "               ^^^^^^",
    ]


def test_exports_statistics_and_groups(run, tmp_path):
    target = tmp_path / "out.csv"
    status = run("export-csv", str(target), "--scope", "checked", "-e", "[Year] > 2000")[0]
    assert status == 0
    text = target.read_text(encoding="utf-8-sig")
    assert "Moon" in text and "Alien" not in text and "Heat" not in text
    assert json.loads(run("stats", "-e", "[Checked]", "--json")[1])["movies"] == 2
    groups = json.loads(run("groups", "year", "-e", "[Year] < 1990", "--json")[1])["groups"]
    assert [group["movies"] for group in groups] == [[1]]


def test_help_lists(run):
    text = run("search-help")[1]
    assert "[OriginalTitle]" in text and '[Title] = "Metropolis"' in text and "count()" in text
    assert len(json.loads(run("search-help", "--json")[1])["fields"]) > 70
