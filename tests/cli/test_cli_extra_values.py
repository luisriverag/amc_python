"""Extra values on the command line."""

from amc.catalog import Catalog
from amc.cli import main
from amc.model import Movie
from amc.storage import load, save


def test_extra_values_are_listed_and_adopted(tmp_path, capsys):
    path = tmp_path / "movies.json"
    movies = [
        Movie(1, title="a", extras={"Price": "3"}),
        Movie(2, title="b", extras={"Price": "4"}),
    ]
    save(Catalog(movies), path)
    assert main(["--catalog", str(path), "custom-fields", "extra-values"]) == 0
    assert capsys.readouterr().out == "Price\tmovies: 2\n"
    assert main(["--catalog", str(path), "custom-fields", "adopt", "Price"]) == 0
    assert "Price (Integer)" in capsys.readouterr().out
    assert main(["--catalog", str(path), "custom-fields", "extra-values"]) == 0
    assert capsys.readouterr().out == ""
    assert load(path).metadata["amc_xml"]["custom_fields"][0]["field_type"] == "ftInteger"
    assert main(["--catalog", str(path), "custom-fields", "adopt", "Price"]) != 0
    assert "No movie has this extra value" in capsys.readouterr().err
