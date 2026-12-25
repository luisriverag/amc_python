import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.cli import main
from amc.model import Movie
from amc.storage import load, save
from amc.supplementary import supplementary_rows


def _source(tmp_path):
    extras = {"native_supplementary_records": [{"title": "Clip", "picture_path": ""}]}
    movies = [
        Movie(title="B", year=2000, date="2024-03-09", actors="One\nTwo", extras=extras),
        Movie(title="A", year=2000),
        Movie(title="C", year=2010),
    ]
    save(Catalog(movies), tmp_path / "movies.json")
    return ["-c", str(tmp_path / "movies.json")]


def test_exports_sort_by_several_fields(tmp_path):
    base, target = _source(tmp_path), tmp_path / "out.csv"
    for options, expected in (
        (["--sort-by", "year:desc,title"], "CAB"),
        (["--sort-by", "year:desc,title", "--sort-reverse"], "BAC"),
        (["--sort-by", "title"], "ABC"),
        (["--sort-by", "title", "--sort-reverse"], "CBA"),
    ):
        assert main([*base, "export-csv", str(target), *options]) == 0
        assert "".join(movie.title for movie in load(target)) == expected
    for bad in ("nope", "title,title", "a,b,c,d"):
        assert main([*base, "export-csv", str(target), "--sort-by", bad]) == 2


def test_csv_extras_and_characters_round_trip(tmp_path):
    base, target = _source(tmp_path), tmp_path / "out.csv"
    options = ["--extras", "--separator", "|", "--quote", "'", "--extra-separator", "<&>"]
    assert main([*base, "export-csv", str(target), *options, "--line-break", "<br>"]) == 0
    restored = tmp_path / "restored.json"
    reading = ["--csv-delimiter", "|", "--csv-quote", "'", "--csv-extra-separator", "<&>"]
    reading += ["--csv-line-break", "<br>"]
    assert main(["-c", str(restored), "import", str(target), *reading]) == 0
    first = load(restored).get(1)
    assert first.actors == "One\nTwo"
    assert [row.title for row in supplementary_rows(first)] == ["Clip"]


@pytest.mark.parametrize(
    "options", [["--separator", "||"], ["--quote", "ab"], ["--separator", ";", "--quote", ";"]]
)
def test_wrong_csv_characters_are_refused(tmp_path, capsys, options):
    target = tmp_path / "out.csv"
    assert main([*_source(tmp_path), "export-csv", str(target), *options]) == 2
    assert not target.exists() and "Traceback" not in capsys.readouterr().err


def test_sql_date_format(tmp_path):
    base, target = _source(tmp_path), tmp_path / "out.sql"
    assert main([*base, "export-sql", str(target), "--date-format", "dd/mm/yyyy"]) == 0
    assert "'09/03/2024'" in target.read_text(encoding="utf-8")
    assert main([*base, "export-sql", str(target), "--date-format", "nope"]) == 2


def test_csv_export_can_stop_formulas(tmp_path):
    catalog, target = tmp_path / "m.json", tmp_path / "out.csv"
    CatalogService(catalog).add(Movie(title="=1+1"))
    command = ["-c", str(catalog), "export-csv", str(target)]
    for extra, expected in (([], "=1+1"), (["--protect-formulas"], "'=1+1")):
        assert main([*command, *extra]) == 0
        assert load(target).get(1).title == expected
    assert main([*command, "--protect-formulas", "--amc-compatible"]) != 0
