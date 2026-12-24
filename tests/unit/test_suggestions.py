import pytest

from amc.model import Movie
from amc.suggestions import SUGGESTION_LIMIT, extra_suggestions, field_suggestions
from amc.supplementary import paste_extras


def test_suggestions_merge_case_skip_blanks_and_sort():
    movies = [Movie(category=value) for value in ("drama", "Drama", "", "  ", "Action")]
    assert field_suggestions(movies, "category") == ["Action", "drama"]
    assert field_suggestions([Movie(framerate=25.0), Movie()], "framerate") == ["25.0"]
    with pytest.raises(ValueError):
        field_suggestions(movies, "extras")


def test_suggestions_keep_the_most_common_values():
    movies = [Movie(country=f"Country {index}") for index in range(SUGGESTION_LIMIT + 5)]
    movies += [Movie(country="Zambia")] * 2
    values = field_suggestions(movies, "country")
    assert len(values) == SUGGESTION_LIMIT and values[-1] == "Zambia"


def test_extra_suggestions_come_from_every_movie():
    movie = paste_extras(Movie(), [{"tag": "clip"}, {"tag": "still"}, {"title": "x"}], xml=False)
    assert extra_suggestions([movie, Movie()], "tag") == ["clip", "still"]
    with pytest.raises(ValueError):
        extra_suggestions([movie], "comments")
