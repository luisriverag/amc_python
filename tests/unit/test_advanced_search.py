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
