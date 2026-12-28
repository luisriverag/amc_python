import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.sorting import MAX_SORT_FIELDS, format_sort, parse_sort, sort_by_keys
from amc.storage import load


def test_each_sort_field_has_its_own_direction():
    movies = [
        Movie(number=number, title=title, year=year)
        for number, title, year in ((1, "B", 2000), (2, "A", 2000), (3, "C", 2010), (4, "D", None))
    ]
    order = [movie.number for movie in sort_by_keys(movies, {}, parse_sort("year:desc,title"))]
    assert order == [3, 2, 1, 4]
    order = [movie.number for movie in sort_by_keys(movies, {}, parse_sort("year,title:desc"))]
    assert order == [1, 2, 3, 4]


def test_sort_text_is_checked():
    assert parse_sort(" title , year:DESC, custom:desc") == (
        ("title", False),
        ("year", True),
        ("custom", True),
    )
    assert format_sort(parse_sort("custom:Shelf:desc,year")) == "custom:Shelf:desc,year"
    levels = ",".join(f"custom:Field{i}" for i in range(MAX_SORT_FIELDS))
    assert len(parse_sort(levels)) == MAX_SORT_FIELDS
    for text in (levels + ",title", "title,title:desc"):
        with pytest.raises(ValueError):
            parse_sort(text)


def test_exports_use_several_fields_and_refuse_unknown_ones(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="B", year=1), Movie(title="A", year=1), Movie(title="C", year=2)])
    target = tmp_path / "out.csv"
    service.export(target, format="csv", sort_by=parse_sort("year:desc,title"))
    assert [movie.title for movie in load(target)] == ["C", "A", "B"]
    service.export(target, format="csv", sort_reverse=True)
    assert [movie.title for movie in load(target)] == ["C", "A", "B"]
    for text in ("nope", "custom:nope"):
        with pytest.raises(ValueError):
            service.export(target, format="csv", sort_by=parse_sort(text))
