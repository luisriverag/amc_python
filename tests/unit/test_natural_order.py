"""Natural keys compare each numeric run and preserve stable sort semantics."""

import pytest

from amc.application import CatalogService
from amc.catalog import sort_movies
from amc.custom_fields import with_custom_values
from amc.grouping import find_group_field, group_movies
from amc.model import Movie
from amc.sorting import sort_by_keys
from amc.supplementary import paste_extras, sorted_extras, supplementary_rows
from amc.text_order import natural_key
from amc.title_display import STANDARD, TitleStyle, stored_style, use_title_style


@pytest.fixture
def natural():
    use_title_style(TitleStyle(articles="sort", natural_sort=True))
    yield
    use_title_style(STANDARD)


def test_keys_skip_padding_without_converting_long_runs_to_integers():
    assert natural_key("v2.9") == natural_key("V002.٠٩") < natural_key("v2.10")
    assert natural_key("v10") > natural_key("v2.20")
    assert natural_key("v" + "9" * 5000) < natural_key("v1" + "0" * 5000)
    assert natural_key("v0") < natural_key("v1") < natural_key("vA")
    assert not stored_style({"natural_sort": "yes"}).natural_sort


def test_natural_movie_order_handles_articles_ties_and_missing_values(natural):
    movies = [
        Movie(title="The Episode 10", year=1990),
        Movie(title="Episode 02", year=2000),
        Movie(title="episode 2", year=2010),
        Movie(),
        Movie(translated_title="Episode 3", year=2020),
    ]
    assert sort_movies(movies) == [movies[i] for i in [1, 2, 4, 0, 3]]
    assert sort_movies(movies, reverse=True) == [movies[i] for i in [0, 4, 1, 2, 3]]
    keys = [("title", False), ("year", True)]
    assert sort_by_keys(movies, {}, keys) == [movies[i] for i in [2, 1, 4, 0, 3]]
    assert sort_by_keys(movies, {}, keys, reverse=True) == [movies[i] for i in [0, 4, 1, 2, 3]]
    assert sort_movies(movies, "year", reverse=True)[-1] is movies[3]


def test_natural_custom_text_groups_and_extras(natural, tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    metadata = service.catalog.metadata
    labels = ["Box 10", "Box 2", ""]
    movies = [
        with_custom_values(Movie(title=label), metadata, {"Shelf": label}) for label in labels
    ]
    assert sort_by_keys(movies, metadata, [("custom:Shelf", False)]) == [
        movies[1],
        movies[0],
        movies[2],
    ]
    groups = group_movies(movies[:2], metadata, find_group_field(metadata, "Title"))
    assert [group.key for group in groups if group.key] == ["Box 2", "Box 10"]
    rows = supplementary_rows(
        paste_extras(Movie(), [{"title": name} for name in labels], xml=False)
    )
    assert sorted_extras(rows, "title") == [1, 0, 2]
    assert sorted_extras(rows, "title", reverse=True) == [0, 1, 2]
