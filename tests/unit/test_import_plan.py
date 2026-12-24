import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.import_plan import ImportPlan, find_matches, plan_import
from amc.model import Movie
from amc.storage import csv_headers, load_csv


def _catalogs() -> tuple[Catalog, Catalog]:
    current = Catalog(
        [
            Movie(1, title="One", year=2000, country="Spain", borrower="Ana"),
            Movie(2, title="Two", year=2001, url="https://x.test/2/"),
        ]
    )
    incoming = Catalog(
        [
            Movie(1, title="TWO", year=2001, director="Someone", url="https://x.test/2"),
            Movie(2, title="Three", year=2002),
        ]
    )
    return current, incoming


def test_matching_by_number_title_and_address():
    current, incoming = _catalogs()
    assert find_matches(current, incoming, "number") == [1, 2]
    assert find_matches(current, incoming, "title_year") == [2, 0]
    assert find_matches(current, incoming, "url") == [2, 0]
    # A shared title is not a safe match.
    current.add(Movie(title="Two", year=2001))
    assert find_matches(current, incoming, "title_year") == [0, 0]


def test_update_keeps_blank_values_order_and_loans(tmp_path):
    current, incoming = _catalogs()
    service = CatalogService(tmp_path / "movies.json")
    service.replace_catalog(current)
    plan = ImportPlan("update", "title_year")
    assert service.apply_import(incoming, plan) == 1
    assert [m.title for m in service.catalog] == ["One", "TWO"]
    assert service.catalog.get(2).director == "Someone"
    service.undo()

    # Number matching changes movie 1, but only in the chosen fields.
    plan = ImportPlan("update", fields=("director", "country"), keep_blank=False)
    assert service.apply_import(incoming, plan) == 1
    first = service.catalog.get(1)
    assert (first.title, first.director, first.country) == ("One", "Someone", "")
    assert first.borrower == "Ana"


def test_modes_rows_and_counts():
    current, incoming = _catalogs()

    def outcome(**options) -> tuple[list[int], int, int, int]:
        plan = plan_import(current, incoming, ImportPlan(**options))
        return sorted(plan.changed), len(plan.added), plan.skipped, plan.unchanged

    assert outcome() == ([], 2, 0, 0)
    assert outcome(mode="skip") == ([], 0, 2, 0)
    assert outcome(mode="replace", match="url") == ([2], 1, 0, 0)
    assert outcome(mode="update_add", match="url") == ([2], 1, 0, 0)
    assert outcome(mode="update", match="url") == ([2], 0, 1, 0)
    assert outcome(mode="update", match="url", fields=("country",)) == ([], 0, 1, 1)
    assert outcome(mode="update_add", rows=frozenset({1})) == ([2], 0, 0, 0)
    for bad in ({"mode": "x"}, {"match": "x"}, {"fields": ("borrower",)}, {"fields": ()}):
        with pytest.raises(ValueError):
            ImportPlan(**bad)


def test_pictures_replace_the_stored_picture():
    current = Catalog([Movie(1, title="One", extras={"native_picture_base64": "AAAA"})])
    linked = Catalog([Movie(1, picture="new.png")])
    plan = ImportPlan("update")
    (movie,) = plan_import(current, linked, plan).changed.values()
    assert movie.picture == "new.png" and "native_picture_base64" not in movie.extras
    assert plan_import(current, Catalog([Movie(1)]), plan).unchanged == 1


def test_csv_columns_can_be_reassigned_or_left_out(tmp_path):
    path = tmp_path / "films.csv"
    path.write_text("Number,Name,Title,Note\n4,Film,Ignored,Shelf 1\n", encoding="utf-8")
    assert csv_headers(path, encoding="utf-8-sig", delimiter=",") == {
        "Number": "number",
        "Name": "extras",
        "Title": "title",
        "Note": "extras",
    }
    (movie,) = load_csv(path, columns={"Name": "title", "Title": "", "Note": "comments"})
    assert (movie.number, movie.title, movie.comments, movie.extras) == (4, "Film", "Shelf 1", {})
    (movie,) = load_csv(path, columns={"Title": "extras"})
    assert movie.title == "" and movie.extras["Title"] == "Ignored"
    with pytest.raises(ValueError):
        load_csv(path, columns={"Name": "title"})
    with pytest.raises(ValueError):
        load_csv(path, columns={"Name": "nope"})


def test_command_line_update_by_title(tmp_path, capsys):
    from amc.cli import main

    catalog, source = tmp_path / "movies.json", tmp_path / "films.csv"
    CatalogService(catalog).add(Movie(title="One", year=2000))
    source.write_text("Film,Year,Director\nOne,2000,Someone\nNew,2001,Other\n")
    command = ["-c", str(catalog), "import", str(source), "--column", "Film=title"]
    assert main([*command, "--fields", "director"]) != 0
    assert main([*command, "--collision", "update", "--match", "title-year"]) == 0
    assert "Imported 1 movie" in capsys.readouterr().out
    (movie,) = CatalogService(catalog).catalog
    assert movie.director == "Someone"
