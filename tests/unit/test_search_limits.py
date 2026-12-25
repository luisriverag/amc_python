"""Hostile search expressions end soon with a message, and normal ones are fast."""

import time

import pytest

from amc.advanced_search import compile_search, search_movies
from amc.expression_tokens import LENGTH_LIMIT, SearchError
from amc.model import Movie

LONG = Movie(number=1, title="a" * 5_000, comments="(eval)[Comments]+(eval)[Comments]", year=2000)
FAN = Movie(
    number=2,
    title="x",
    description="+".join(["(eval)[Comments]"] * 40),
    comments="+".join(["(eval)[Description]"] * 40),
)

HOSTILE = [
    '[Title] <== "(a+)+$b"',
    '[Title] <== "(a|aa)+$b"',
    '[Title] <== "^(a?){60}a{60}b"',
    '[Title] <== "((a*)*)*b"',
    '[Title] <== "(?R)?a"',
    '[Title] <== "a{1,65000}{1,65000}b"',
    '[Title] <== "' + "(" * 900 + ")" * 900 + '"',
    " or ".join(['[Title] <== "(a+)+b"'] * 60),
    "[Year] = " + "9" * 1_500,
    "[Year] = 1e99999999",
    "[Year] = " + "*".join(["1e299"] * 60),
    "[Year] = " + "*".join(["9" * 25] * 70),
    "[Year] = (int)(1e299) * (int)(1e299) % 7",
    "[Year] ** 9999 = 1",
    "9 ^ 9 ^ 9 = 1",
    "(" * 1_900 + "1",
    "(" * 900 + "1=1" + ")" * 900,
    "[" * 1_900,
    "not " * 450 + "true",
    "(int)" * 390 + "1 = 1",
    "-" * 1_900 + "1 = 1",
    "lower(" * 300 + '"a"' + ")" * 300 + ' = "a"',
    "any(" * 300 + "1=1" + ")" * 300,
    '"' * 1_999,
    '"' + "\\" * 1_990 + '" = 1',
    "true" + " ? true" * 240 + " : false" * 5,
    "1 + " * 499 + "1 = 1",
    " " * 1_990 + "=",
    "[Year] = 1" + " " * 5_000 + "+",
    "x" * 100_000,
    "[" + "a" * 1_900 + "] = 1",
    "(eval)[Comments] = 1",
    "(eval)[Description] = 1",
    " + ".join(["(eval)[Comments]"] * 60) + " = 1",
    " + ".join(["[Title]"] * 200) + ' = ""',
    "concat(" + ", ".join(["[Title]"] * 50) + ') <== "b$"',
    "\x00\x01 = \x02",
    "\ud800 = 1",
]


@pytest.mark.parametrize("expression", HOSTILE, ids=range(len(HOSTILE)))
def test_hostile_expressions_end_soon(expression):
    started = time.perf_counter()
    try:
        search_movies([LONG, FAN] * 500, expression, {})
    except SearchError as error:
        message = str(error)
        assert " " in message and len(message) < 300
    assert time.perf_counter() - started < 6


def test_long_expressions_are_refused():
    with pytest.raises(SearchError, match=f"longer than {LENGTH_LIMIT:,}"):
        compile_search("[Year] = 1 or " * 200 + "true", {})
    with pytest.raises(SearchError, match="nested too deeply"):
        compile_search("(" * 100 + "true" + ")" * 100, {})
    with pytest.raises(SearchError, match="too many parts"):
        compile_search("1+" * 600 + "1 = 1", {})


def test_slow_patterns_name_the_pattern():
    with pytest.raises(SearchError, match="takes too long"):
        search_movies([LONG], '[Title] <== "(a|aa)+$b"', {})


def movies(count):
    return [
        Movie(
            number=number,
            title=f"Movie {number}",
            director="Ridley Scott" if number % 7 == 0 else "Someone Else",
            year=1950 + number % 75,
            rating=(number % 100) / 10,
            date="2014-01-20",
            comments="A quiet film. " * 10,
            extras={
                "native_custom_values": [{"tag": "Shelf", "value": f"A{number % 9}"}],
                "native_supplementary_records": [{"title": "Trailer", "category": "Bonus"}],
            },
        )
        for number in range(1, count + 1)
    ]


def test_twenty_thousand_movies_filter_quickly():
    metadata = {
        "native": {"custom_fields": [{"tag": "Shelf", "name": "Shelf", "field_type": "ftString"}]}
    }
    many = movies(20_000)
    for expression in (
        '[Year] >= 2000 and [Director] <-- "Scott"',
        '[Comments] <-- "quiet" and [Rating] > 7',
        '[Title] <== "[0-9]+$" and [Shelf] = "A3"',
        '[ETitle] <-- "trail" or [NbExtras] > 2',
        '[DateAdded] + 30 > "2014-01-01" and not [HasPicture]',
    ):
        started = time.perf_counter()
        found = search_movies(many, expression, metadata)
        taken = time.perf_counter() - started
        assert found
        print(f"{taken:.2f} s  {expression}")
        assert taken < 2  # About 0.2 s; the test computers can be slow and busy.
