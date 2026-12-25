"""The operators, functions and examples that people see while they write a search expression.

The desktop, the web, the command line and MCP show the same lists. A test runs every example.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import NamedTuple

Say = Callable[[str], str]


class Choice(NamedTuple):
    """A name for people, the exact text for the expression, and an example."""

    label: str
    text: str
    example: str


OPERATORS = (
    Choice("And", " and ", '[Year] >= 1990 and [Country] = "France"'),
    Choice("Or", " or ", '[Country] = "France" or [Country] = "Spain"'),
    Choice("Not", "not ", 'not [Country] = "USA"'),
    Choice("Is equal to", " = ", '[Director] = "Fritz Lang"'),
    Choice("Is different from", " <> ", '[Comments] <> ""'),
    Choice("Contains", " <-- ", '[Actors] <-- "Helm"'),
    Choice("Matches a regular expression", " <== ", '[Title] <== "^(The|A) .*"'),
    Choice("Is greater than", " > ", "[Rating] > 7.5"),
    Choice("Is greater than or equal to", " >= ", '[DateAdded] >= "2020-01-31"'),
    Choice("Is less than", " < ", "[Length] < 100"),
    Choice("Is less than or equal to", " <= ", "[Year] <= 1980"),
    Choice("Add, or join text", " + ", '[Director] + " " + [Year] = "Fritz Lang 1927"'),
    Choice("Subtract", " - ", "[Rating] - [UserRating] > 1"),
    Choice("Multiply", " * ", "[Rating] * 10 >= 85"),
    Choice("Divide", " / ", "[Length] / 60 = 2"),
    Choice("Remainder", " % ", "[Year] % 10 = 0"),
    Choice("Read as yes or no", "(bool)", '(bool)"true" = [Checked]'),
    Choice("Read as a date", "(date)", '(date)"31/01/2020" <= [DateAdded]'),
    Choice("Read as a whole number", "(int)", "(int)[Rating] = 8"),
    Choice("Read as a number", "(float)", "(float)[MediaLabel] > 10"),
    Choice("Read as text", "(string)", '(string)[Rating] <-- ".5"'),
    Choice("Calculate the text of a field", "(eval)", "(eval)[Size] > 1400"),
    Choice("If the left side is true", " ? ", '([Year] < 1980 ? "old" : "new") = "old"'),
    Choice("Otherwise, or if the left side fails", " : ", "((int)[MediaLabel] > 10) : false"),
    Choice("Group conditions", "()", '([Year] < 1980 or [Year] > 2000) and [Country] = "USA"'),
    Choice("Text", '""', '[Title] = "Metropolis"'),
)
FUNCTIONS = (
    Choice("Convert to a number", "number()", "number([MediaLabel]) > 10"),
    Choice("Convert to a date", "date()", 'date("2020-01-31") <= [DateAdded]'),
    Choice("Year of a date", "year()", "year([DateWatched]) = 2021"),
    Choice("Month of a date", "month()", "month([DateWatched]) = 12"),
    Choice("The date of today", "today()", "today() - [DateAdded] > 30"),
    Choice("Length of text", "length()", "length([Description]) > 100"),
    Choice("Capital letters", "upper()", 'upper([Title]) = "METROPOLIS"'),
    Choice("Small letters", "lower()", 'lower([MediaType]) <== "^(dvd|blu-ray)$"'),
    Choice("Without accents", "plain()", 'plain([Title]) <-- "amelie"'),
    Choice("Join texts", "concat(, )", 'concat([Country], "-", [Year]) = "Germany-1927"'),
    Choice(
        "Choose between two values", "if(, , )", 'if([Length] > 120, "long", "short") = "short"'
    ),
    Choice("At least one Extra", "any()", 'any([ECategory] = "Trailer" and [EChecked])'),
    Choice("Every Extra", "all()", "all([EChecked])"),
    Choice("No Extra", "none()", 'none([ECategory] = "Trailer")'),
    Choice("Number of Extras", "count()", 'count([ECategory] = "Trailer") >= 2'),
)
EXAMPLES = (
    ('[Year] >= 2000 and [Director] <-- "Scott"', "Movies since 2000 by a director"),
    ('([Rating] > 7 or [UserRating] > 7) and [DateWatched] = ""', "Good movies not yet watched"),
    ('[Checked] and not [Country] = "USA"', "Checked movies from other countries"),
    ("[Loaned] and [LoanCount] > 1", "Movies on loan that were lent before"),
    ("not [HasPicture]", "Movies without a picture"),
    ("[ColorTag] = 1 or [ColorTag] = 2", "Movies with a red or orange tag"),
    ('[ETitle] <-- "making of"', "Movies with an Extra of this name"),
    ("[Favorite] and [Viewings] >= 2", "Favorites viewed more than once"),
    ("today() - [DateAdded] < 30", "Movies added in the last 30 days"),
    ('[Title] <== "(?i)^the .* [0-9]+$"', "Titles that end with a number"),
)

# Older names. The whole list goes into one menu on the desktop.
SEARCH_OPERATORS = tuple((item.label, item.text) for item in (*OPERATORS, *FUNCTIONS))
SEARCH_EXAMPLE = EXAMPLES[0][0]


def insertion_point(text: str) -> int:
    """Return where to type next in inserted text: inside the brackets or quotes."""
    return next((text.index(pair) + 1 for pair in ('""', "()", "(,") if pair in text), len(text))


def field_label(label: str, group: str, say: Say = str) -> str:
    # The label of a custom field is a value of the catalog.
    name = label if group == "Custom" else say(label)
    return f"{name} ({say(group)})" if group else name


def help_text(fields: Iterable[tuple[str, str, str]], say: Say = str) -> str:
    """Return the lists as plain text, for the command line."""

    def table(rows: Iterable[tuple[str, str, str]]) -> list[str]:
        rows = [(text.strip(), label, example) for label, text, example in rows]
        wide = [max(len(row[index]) for row in rows) for index in (0, 1)]
        return [
            f"  {text:<{wide[0]}}  {label:<{wide[1]}}  {example}".rstrip()
            for text, label, example in rows
        ]

    parts = [
        ("Fields", [(field_label(label, group, say), tag, "") for label, tag, group in fields]),
        ("Operators", [(say(item.label), item.text, item.example) for item in OPERATORS]),
        ("Functions", [(say(item.label), item.text, item.example) for item in FUNCTIONS]),
        ("Examples", [(say(meaning), expression, "") for expression, meaning in EXAMPLES]),
    ]
    lines = []
    for title, rows in parts:
        lines += [say(title), *table(rows), ""]
    return "\n".join(lines).rstrip()


def help_record(fields: Iterable[tuple[str, str, str]]) -> dict[str, list[dict[str, str]]]:
    """Return the lists for programs."""
    return {
        "fields": [
            {"name": label, "text": tag, "group": group or "Movie"} for label, tag, group in fields
        ],
        "operators": [
            {"name": item.label, "text": item.text.strip(), "example": item.example}
            for item in OPERATORS
        ],
        "functions": [
            {"name": item.label, "text": item.text, "example": item.example} for item in FUNCTIONS
        ],
        "examples": [
            {"expression": expression, "meaning": meaning} for expression, meaning in EXAMPLES
        ],
    }
