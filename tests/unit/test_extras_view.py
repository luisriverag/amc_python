import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.cli import main
from amc.extras_view import (
    ExtrasView,
    extras_order,
    group_extras,
    keys_from_text,
    view_from_record,
)
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.storage import load, save
from amc.supplementary import paste_extras, supplementary_rows


def _movie(number: int, *records: dict, xml: bool = False) -> Movie:
    return paste_extras(Movie(number, title=f"Movie {number}"), records, xml=xml)


def _titles(movie: Movie) -> list[str]:
    return [row.title for row in supplementary_rows(movie)]


RECORDS = (
    {"title": "a", "category": "Clip (HD, 4K), Trailer", "tag": "10", "checked": True},
    {"title": "b", "category": "clip", "tag": "9"},
    {"title": "c", "category": "", "tag": "9"},
)


def test_groups_follow_the_original_settings():
    rows = supplementary_rows(_movie(1, *RECORDS))

    def groups(field, **settings):
        found = group_extras(rows, field, ExtrasView(**settings))
        return [(group.name, group.indexes) for group in found]

    # Separators between parentheses do not split a value.
    assert groups("category") == [
        ("", (2,)),
        ("clip", (1,)),
        ("Clip (HD, 4K)", (0,)),
        ("Trailer", (0,)),
    ]
    assert groups("category", strip_parentheses=True, empty_last=True) == [
        ("Clip", (0, 1)),
        ("Trailer", (0,)),
        ("", (2,)),
    ]
    assert groups("category", group_multi=False)[2] == ("Clip (HD, 4K), Trailer", (0,))
    assert groups("tag") == [("9", (1, 2)), ("10", (0,))]
    assert groups("title", groups_by_count=True) == [("a", (0,)), ("b", (1,)), ("c", (2,))]
    assert groups("checked") == [("Checked", (0,)), ("Unchecked", (1, 2))]
    with pytest.raises(ValueError, match="Unknown"):
        groups("number")


def test_each_sort_field_has_its_own_direction():
    rows = supplementary_rows(_movie(1, *RECORDS))
    assert extras_order(rows, [("tag", True), ("title", True)]) == [2, 1, 0]
    assert extras_order(rows, [("tag", True), ("title", False)]) == [1, 2, 0]
    assert extras_order(rows, [("number", True)]) == [2, 1, 0]
    # Empty values stay last in both directions.
    assert extras_order(rows, [("category", True)])[-1] == 2
    assert extras_order(
        rows, [("category", False), ("tag", False), ("url", False), ("title", True)]
    ) == [1, 0, 2]
    for bad in (
        ["title", "title"],
        [],
        ["unknown"],
        ["title:up"],
        ["title", "tag", "url", "number", "title"],
    ):
        with pytest.raises(ValueError):
            keys_from_text(bad)


def test_view_settings_survive_a_round_trip_and_bad_files(tmp_path):
    path = tmp_path / "prefs.json"
    view = ExtrasView(thumbnails=True, size=200, group="tag", sort_keys=(("tag", True),))
    save_preferences(GuiPreferences(extras_view=view), path)
    assert load_preferences(path).extras_view == view
    assert view_from_record(None) == view_from_record([]) == ExtrasView()
    bad = {
        "size": 9000,
        "group": ["tag"],
        "separator": "x",
        "title": "no",
        "sort_keys": [["title", 1], 4],
        "borders": True,
    }
    assert view_from_record(bad) == ExtrasView(borders=True)


def test_sorting_many_movies_is_one_undo_and_reports_mixed_records(tmp_path):
    mixed = paste_extras(_movie(3, {"title": "z"}), [{"title": "a"}], xml=True)
    path = tmp_path / "movies.json"
    movies = [_movie(1, *reversed(RECORDS)), _movie(2, *reversed(RECORDS), xml=True), mixed]
    save(Catalog([*movies, Movie(4, title="None")]), path)
    service = CatalogService(path)
    result = service.sort_extras([1, 2, 3, 4], [("title", False)])
    assert [movie.number for movie in result.movies] == [1, 2] and len(result.problems) == 1
    assert _titles(load(path).get(1)) == _titles(load(path).get(2)) == ["a", "b", "c"]
    service.undo()
    assert _titles(load(path).get(1)) == _titles(load(path).get(2)) == ["c", "b", "a"]
    assert not service.can_undo


def test_cli_sorts_extras(tmp_path, capsys):
    path = tmp_path / "movies.json"
    save(Catalog([_movie(1, *reversed(RECORDS)), _movie(2, *reversed(RECORDS))]), path)

    def run(*arguments):
        return main(["-c", str(path), "sort-extras", *arguments])

    before = path.read_bytes()
    assert run("--by", "title", "--preview") == 0
    assert "Would sort the Extras of 2 movies." in capsys.readouterr().out
    assert run("--by", "nothing") != 0
    assert run("--by", "title", "--number", "9") != 0
    assert path.read_bytes() == before
    assert run("--by", "tag:desc", "--by", "title:desc", "--number", "2") == 0
    assert _titles(load(path).get(2)) == ["c", "b", "a"]
    assert "already" in capsys.readouterr().out
    assert run("--by", "title", "--number", "2") == 0
    assert _titles(load(path).get(2)) == ["a", "b", "c"]
    assert _titles(load(path).get(1)) == ["c", "b", "a"]
