from dataclasses import replace

import pytest

from amc.grouping import (
    SINGLES,
    GroupOptions,
    find_group,
    find_group_field,
    group_fields,
    group_movies,
    group_options,
    stored_group_options,
)
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences

CUSTOM = {
    "native": {
        "custom_fields": [
            {"tag": "Shelf", "name": "Shelf", "field_type": "ftString"},
            {"tag": "a:b", "name": "Odd", "field_type": "ftString"},
        ]
    }
}


def grouped(field, movies, metadata=None, **options):
    metadata = metadata or {}
    found = group_movies(
        movies, metadata, find_group_field(metadata, field), GroupOptions(**options)
    )
    return {group.key: [movie.number for movie in group.movies] for group in found}


def titles(*values, field="title"):
    return [Movie(**{"number": index, field: value}) for index, value in enumerate(values, 1)]


@pytest.mark.parametrize(
    ("format", "expected"),
    [
        ("", {"Alien": [1], "Aliens": [2], "Élan": [3]}),
        ("letters1", {"A": [1, 2], "É": [3]}),
        ("letters5", {"Alien": [1, 2], "Élan": [3]}),
    ],
)
def test_letters(format, expected):
    movies = titles("Alien", "aliens" if format else "Aliens", "Élan")
    assert grouped("Title", movies, format=format) == expected


def test_dates():
    movies = titles("2024-05-01", "2024-05-30", "2024-11-02", "", field="date")
    assert grouped("Date", movies, format="year") == {"2024": [1, 2, 3], "": [4]}
    assert grouped("Date", movies, format="month") == {"2024-05": [1, 2], "2024-11": [3], "": [4]}
    # A format that does not fit leaves the value as it is, as in the original program.
    assert grouped("Title", titles("Heat"), format="month") == {"Heat": [1]}


@pytest.mark.parametrize(
    ("step", "rounding", "keys"),
    [
        ("10", "down", ["1980", "1990"]),
        ("10", "nearest", ["1990", "2000"]),
        ("10", "up", ["1990", "2000"]),
        ("1000", "down", ["1000"]),
    ],
)
def test_year_ranges(step, rounding, keys):
    movies = titles(1985, 1986, 1995, field="year")
    assert list(grouped("Year", movies, format=step, rounding=rounding)) == keys


def test_small_steps_do_not_show_binary_errors():
    movies = titles(7.05, 7.3, 0.0, field="rating")
    assert list(grouped("Rating", movies, format="0.1", rounding="down")) == ["0.0", "7.0", "7.3"]
    assert list(grouped("Rating", movies, format="0.001"))[1:] == ["7.05", "7.3"]


def test_numbers_are_in_number_order():
    assert list(grouped("Length", titles(100, 9, 20, field="length"))) == ["9", "20", "100"]


def test_lists_notes_and_separator():
    movies = titles("Weaver (Ripley, Ellen), Skerritt", "Weaver", field="producer")
    assert list(grouped("Producer", movies)) == ["Skerritt", "Weaver", "Weaver (Ripley, Ellen)"]
    assert grouped("Producer", movies, drop_notes=True) == {"Skerritt": [1], "Weaver": [1, 2]}
    assert len(grouped("Producer", movies, separator="none")) == 2
    # Role names after an actor never make a new group.
    actors = titles("Weaver (Ripley)", "Weaver", field="actors")
    assert grouped("Actors", actors) == {"Weaver": [1, 2]}
    piped = titles("Drama|Crime, true", field="category")
    assert list(grouped("Category", piped, separator="|")) == ["Crime, true", "Drama"]


def test_order_singles_and_empty_groups():
    movies = titles("B", "B", "A", "C", "", field="category")
    assert list(grouped("Category", movies)) == ["A", "B", "C", ""]
    assert list(grouped("Category", movies, by_count=True)) == ["B", "A", "C", ""]
    assert list(grouped("Category", movies, empty_first=True))[0] == ""
    joined = grouped("Category", movies, gather_singles=True)
    assert joined["B"] == [1, 2]
    assert joined[SINGLES] == [3, 4]


def test_custom_fields_and_unknown_fields():
    movies = [
        Movie(number=1, extras={"native_custom_values": [{"tag": "Shelf", "value": "Top"}]}),
        Movie(number=2),
    ]
    assert {"Category", "custom:Shelf", "custom:a:b"} <= set(group_fields(CUSTOM))
    assert grouped("custom:Shelf", movies, CUSTOM) == {"Top": [1], "": [2]}
    assert find_group_field({}, "custom:Gone") is None
    with pytest.raises(ValueError):
        find_group_field({}, "Nope")
    assert find_group([], "Gone").movies == ()


@pytest.mark.parametrize(
    "bad",
    [
        {"format": "2"},
        {"rounding": "sideways"},
        {"separator": "ab"},
        {"separator": "("},
        {"by_count": "yes"},
    ],
)
def test_wrong_options(bad, tmp_path):
    with pytest.raises(ValueError):
        group_options(bad)
    assert isinstance(stored_group_options(bad), GroupOptions)
    assert stored_group_options("text") == GroupOptions()


def test_preferences_keep_options(tmp_path):
    path = tmp_path / "prefs.json"
    wanted = GroupOptions(format="10", rounding="up", separator="|", by_count=True, collapsed=True)
    save_preferences(replace(GuiPreferences(), group_options=wanted), path)
    assert load_preferences(path).group_options == wanted
    path.write_text("{}")
    assert load_preferences(path).group_options == GroupOptions()
