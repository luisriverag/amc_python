"""Random expressions give the results of the original program and of version 0.9.3."""

import random

import search_0_9_3
import search_original
from search_original import BOOLEAN, DATE, FLOAT, INTEGER, STRING, Different

from amc.advanced_search import compile_search
from amc.expression_tokens import SearchError
from amc.model import Movie

MOVIE = Movie(
    number=7,
    original_title="Alien",
    title="Alien",
    director="Scott",
    year=1979,
    length=117,
    rating=8.5,
    user_rating=9.0,
    checked=True,
    date="2014-09-20",
    media_label="12",
    comments="[Year] - 1900",
)
VARIABLES = {
    "Number": ("7", INTEGER),
    "OriginalTitle": ("Alien", STRING),
    "Director": ("Scott", STRING),
    "Year": ("1979", INTEGER),
    "Length": ("117", INTEGER),
    "Rating": ("8.5", FLOAT),
    "UserRating": ("9.0", FLOAT),
    "Checked": ("True", BOOLEAN),
    "DateAdded": ("2014-09-20", DATE),
    "MediaLabel": ("12", STRING),
    "Comments": ("[Year] - 1900", STRING),
    "Country": ("", STRING),
}
ATOMS = [
    *(f"[{name}]" for name in VARIABLES),
    *("true", "false", "0", "1", "3", "12", "1979", "8.5", "2.25", "0.50"),
    *('"Scott"', '"li"', '"12"', '"2014-09-21"', '"^A.*n$"', '"3 + 4"', '""', '"say ""hi"""'),
    *("Scott", '"[Length] > 100"'),
]
OPERATORS = [
    *("+", "-", "*", "/", "%", "=", "=", "<>", ">", ">=", "<", "<=", "<--", "<=="),
    *(" and ", " and ", " or ", " or ", "?", ":"),
]
CASTS = ("(int)", "(float)", "(string)", "(date)", "(bool)", "(eval)")


def expression(pick: random.Random, size: int) -> str:
    """Return operators and values in any order of precedence, mostly without brackets."""
    if size <= 1:
        cast = pick.choice(CASTS) if pick.random() < 0.2 else ""
        return cast + pick.choice(ATOMS)
    if pick.random() < 0.12:
        return f" not {expression(pick, size - 1)}"
    if pick.random() < 0.25:
        inner = f"({expression(pick, size - 1)})"
        return pick.choice(CASTS) + inner if pick.random() < 0.3 else inner
    left = pick.randrange(1, size)
    space = pick.choice(("", " "))
    sign = pick.choice(OPERATORS)
    return f"{expression(pick, left)}{space}{sign}{space}{expression(pick, size - left)}"


def condition(pick: random.Random) -> str:
    """Return tests that mostly make sense, joined without brackets."""
    numbers = ("[Year]", "[Length]", "[Rating]", "[UserRating]", "3", "12", "2.5", "100", "7")

    def number(size: int) -> str:
        if size <= 1:
            return pick.choice(("", "", "", "(int)", "(float)")) + pick.choice(numbers)
        text = f"{number(size - 1)} {pick.choice('+-*/%')} {number(pick.randrange(1, size))}"
        return f"({text})" if pick.random() < 0.3 else text

    def test() -> str:
        sign = pick.choice(("=", "<>", ">", ">=", "<", "<="))
        choice = pick.random()
        if choice < 0.6:
            return f"{number(pick.randrange(1, 4))} {sign} {number(pick.randrange(1, 4))}"
        if choice < 0.7:
            return f'[DateAdded] {pick.choice("+-")} {pick.randrange(9)} {sign} "2014-09-22"'
        if choice < 0.8:
            return f'[Director] + [Year] {sign} "Scott19{pick.randrange(77, 82)}"'
        return pick.choice(("[Checked]", '[Director] <-- "co"', '[Director] <== "^s"', "false"))

    parts = [pick.choice(("", "", " not ")) + test()]
    for _ in range(pick.randrange(4)):
        parts.append(pick.choice((" and ", " or ", " ? ", " : ")))
        parts.append(pick.choice(("", "", " not ")) + test())
    return "".join(parts)


def test_random_expressions_match_the_original():
    pick = random.Random(20140824)
    results = {True: 0, False: 0}
    refused = different = harmless = 0
    for index in range(12_000):
        text = condition(pick) if index % 2 else expression(pick, pick.randrange(2, 9))
        if len(text.split()) > 60:
            continue
        try:
            expected = search_original.matches(text, VARIABLES)
        except Different:
            different += 1
            continue
        try:
            found = compile_search(text, {})(MOVIE)
        except SearchError as error:
            # The original says nothing and mostly finds nothing. Here people see what is wrong.
            # A text used as a condition or number is refused even where it would not matter.
            unusable = error.template.startswith(("This is not a condition", "{sign} needs"))
            assert unusable or not expected, text
            refused += 1
            harmless += expected
            continue
        assert found is expected, text
        results[expected] += 1
    assert min(results.values()) > 1_500 and refused and different, (results, refused, different)
    assert harmless < refused / 20


# --- Version 0.9.3 ----------------------------------------------------------------------------

FIELDS = {
    "Quantity": "ftInteger",
    "Price": "ftReal2",
    "Owned": "ftBoolean",
    "Bought": "ftDate",
    "Shelf": "ftString",
}
METADATA = {
    "native": {"custom_fields": [{"tag": tag, "field_type": kind} for tag, kind in FIELDS.items()]}
}


def movies(pick: random.Random, count: int) -> list[Movie]:
    def some(*values):
        return pick.choice(values)

    return [
        Movie(
            number=number,
            title=some("", "Alien", "Amélie", "12 Monkeys", 'Say "hi"', "a\\b"),
            original_title=some("", "Le Fabuleux", "ALIEN"),
            director=some("", "Ridley Scott", "scott", "Ünal"),
            year=some(None, 1979, 2001, 5),
            rating=some(None, 8.0, 8.5, 9),
            length=some(None, 100, 0),
            checked=some(True, False),
            date=some("", "2014-09-20", "2020-01-01"),
            file_size=some(None, 700, 1400),
            comments=some("", "true", "10,25", "two\nlines"),
            extras={
                "native_custom_values": [
                    {"tag": "Quantity", "value": some("", "3", "12", "pending")},
                    {"tag": "Price", "value": some("", "2.5", "10.00")},
                    {"tag": "Owned", "value": some("", "True", "False")},
                    {"tag": "Bought", "value": some("", "2019-05-04")},
                    {"tag": "Shelf", "value": some("", "A1", "3")},
                ]
            },
        )
        for number in range(1, count + 1)
    ]


def old_expression(pick: random.Random, depth: int = 3) -> str:
    """Return an expression that version 0.9.3 could read."""

    def operand(level: int) -> str:
        if level and pick.random() < 0.3:
            name = pick.choice(("number", "date", "lower", "upper", "length", "concat", "if"))
            if name == "if":
                return f"if({test(1)}, {operand(level - 1)}, {operand(level - 1)})"
            values = [operand(level - 1) for _ in range(2 if name == "concat" else 1)]
            return f"{name}({', '.join(values)})"
        fields = (
            *("Title", "FormattedTitle", "Director", "Year", "rating", "Length", "Checked"),
            *("Date", "dateadded", "Size", "file_size", "Comments", "Original_Title", "Number"),
            *(*FIELDS, "Picture", "ColorTag", "MediaCount", "Disks"),
        )
        texts = ("", "alien", "é", "E", "2001", "8.0", "true", r"a\\b", r"\"hi\"", "2014", r"\n")
        return pick.choice(
            [
                *(f"[{pick.choice(fields)}]" for _ in range(6)),
                *(f'"{pick.choice(texts)}"' for _ in range(3)),
                *("2014-09-20".join('""'), "true", "FALSE", "5", "-3", "8.5", "1979"),
            ]
        )

    def test(level: int) -> str:
        choice = pick.random()
        if level and choice < 0.15:
            return f"not {test(level - 1)}"
        if level and choice < 0.35:
            return f"({test(level - 1)})"
        if level and choice < 0.7:
            return f"{test(level - 1)} {pick.choice(('and', 'or', 'AND'))} {test(level - 1)}"
        sign = pick.choice(("=", "<>", ">", ">=", "<", "<=", "<--"))
        return f"{operand(2)} {sign} {operand(2)}"

    return test(depth)


def test_expressions_of_0_9_3_keep_their_results():
    pick = random.Random(93)
    catalog = movies(pick, 40)
    checked = matched = 0
    while checked < 3_000:
        text = old_expression(pick)
        try:
            old = search_0_9_3.compile_search(text, METADATA)
        except ValueError:
            continue  # Too long for that version.
        found = compile_search(text, METADATA).filter(catalog)
        expected = [movie for movie in catalog if old(movie)]
        assert [movie.number for movie in found] == [movie.number for movie in expected], text
        checked += 1
        matched += len(found)
    assert 0.2 < matched / (checked * len(catalog)) < 0.8
