import pytest

from amc.advanced_search import compile_search
from amc.model import Movie


def test_amc_boolean_precedence_parentheses_and_empty_values():
    alien = Movie(original_title="Alien", year=1979, director="Ridley Scott")
    arrival = Movie(original_title="Arrival", year=2016)
    predicate = compile_search('[Director] <-- "scott" or [Year] >= 2000 and [Director] = ""', {})
    assert predicate(alien)
    assert predicate(arrival)
    predicate = compile_search(
        '([Director] <-- "scott" or [Year] >= 2000) and not [Director] <> ""', {}
    )
    assert not predicate(alien)
    assert predicate(arrival)
    assert compile_search('[Year] = ""', {})(Movie())


def test_amc_custom_field_can_be_found_by_tag():
    metadata = {
        "native": {"custom_fields": [{"tag": "Shelf", "name": "Shelf", "field_type": "ftString"}]}
    }
    predicate = compile_search('[Shelf] = "A1"', metadata)
    assert predicate(Movie(extras={"native_custom_values": [{"tag": "Shelf", "value": "a1"}]}))
    assert not predicate(Movie())


@pytest.mark.parametrize("expression", ["[Unknown] = 1", "[Year] + 1", "([Year] >= 2000"])
def test_amc_invalid_expressions_fail_before_filtering(expression):
    with pytest.raises(ValueError):
        compile_search(expression, {})


def test_nested_search_functions():
    movie = Movie(title="Alien", director="Scott")
    assert compile_search(
        'if(length([title]) = 5, concat(upper([director]), lower([title])), "") = "ScottAlien"', {}
    )(movie)
    assert compile_search('number("10,25") > 9.5 and date("2024-02-29") < date("2025-01-01")', {})(
        movie
    )
    assert not compile_search('date("2023-02-29") < date("2025-01-01") or number("") < 10', {})(
        movie
    )
    with pytest.raises(ValueError):
        compile_search("concat([Year]) = 2", {})
