import json

import pytest

from amc import Catalog, Movie
from amc.cli import main
from amc.storage import save


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "movies.json"
    movies = [Movie(number=1, title="Alien", year=1979), Movie(number=2, title="Heat", year=1995)]
    save(Catalog([*movies, Movie(number=3, title="Moon")]), path)
    return path


def test_groups(catalog, capsys):
    arguments = ["-c", str(catalog), "groups", "year", "--by", "10", "--round", "down"]
    assert main(arguments) == 0
    assert capsys.readouterr().out.splitlines()[:2] == ["1970 (1)", "    1  Alien"]
    assert main([*arguments, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "field": "year",
        "groups": [
            {"value": "1970", "kind": "value", "movies": [1]},
            {"value": "1990", "kind": "value", "movies": [2]},
            {"value": "", "kind": "empty", "movies": [3]},
        ],
    }
    assert main(["-c", str(catalog), "groups", "nope"]) == 2
    assert main(["-c", str(catalog), "groups", "year", "--separator", "ab"]) == 2


def test_search_links(catalog, capsys, tmp_path):
    assert main(["-c", str(catalog), "search-links", "2"]) == 0
    assert "https://www.imdb.com/find/?s=tt&q=Heat" in capsys.readouterr().out
    sites = tmp_path / "sites.json"
    sites.write_text('[{"name": "Own", "address": "https://own.test/[Year]"}]')
    assert main(["-c", str(catalog), "search-links", "2", "--sites", str(sites), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"Own": "https://own.test/1995"}
    sites.write_text("{}")
    assert main(["-c", str(catalog), "search-links", "2", "--sites", str(sites)]) == 2
