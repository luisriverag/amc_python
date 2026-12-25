"""The search language: results of the original's source and help, and of the additions."""

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from amc.advanced_search import compile_search, expression_fields, search_movies
from amc.expression_help import EXAMPLES, FUNCTIONS, OPERATORS, help_record, help_text
from amc.expression_tokens import SearchError
from amc.model import Movie
from amc.storage import load

SAMPLE = Path(__file__).parents[1] / "fixtures/native-sample-catalog/Sample_4.2.0.amc"

# help/search_en.html: 21 expressions with the movies that the original finds.
HELP = [
    ("[Year] >= 1990 and [Year] <= 2000", {1, 2, 4, 5, 7}),
    ("[Rating] > 7 and [UserRating] > 7", {1}),
    ("not ([Rating] > 7 and [UserRating] > 7)", {2, 3, 4, 5, 6, 7}),
    ('[Rating] > 7 and ([UserRating] > 7 or [UserRating] = "")', {1, 3, 4, 5, 6, 7}),
    ('not ([Rating] > 7 and ([UserRating] > 7 or [UserRating] = ""))', {2}),
    ("[Rating] > 7 and (int)[UserRating] > 7", {1}),
    ("not ([Rating] > 7 and (int)[UserRating] > 7)", {2}),
    ('[Rating] > 7 and ((int)[UserRating] > 7 or [UserRating] = "")', {1}),
    ('not ([Rating] > 7 and ((int)[UserRating] > 7 or [UserRating] = ""))', {2}),
    ('[Rating] > 7 and ([UserRating] = "" or (int)[UserRating] > 7)', {1, 3, 4, 5, 6, 7}),
    ('not ([Rating] > 7 and ([UserRating] = "" or (int)[UserRating] > 7))', {2}),
    # Sizes are numbers in AMC Python since its first version. The original compares text here,
    # and does not find movie 3 with its 1000 MB.
    ("[Size] > 650", {3, 5, 6}),
    ("not ([Size] > 650)", {1, 2, 4, 7}),
    ("(int)[Size] > 650", {3, 5, 6}),
    ("not ((int)[Size] > 650)", {4}),
    ("((int)[Size] > 650) : false", {3, 5, 6}),
    ("not (((int)[Size] > 650) : false)", {1, 2, 4, 7}),
    ("(eval)[Size] > 650", {3, 5, 6, 7}),
    ("not ((eval)[Size] > 650)", {1, 2, 4}),
    ('(eval)"(eval)[Size]" > 650', {3, 5, 6, 7}),
    ('not ((eval)"(eval)[Size]" > 650)', {1, 2, 4}),
]


@pytest.fixture(scope="module")
def sample():
    movies = list(load(SAMPLE))
    third = next(movie for movie in movies if movie.number == 3)
    movies[movies.index(third)] = replace(third, file_size=1000)
    return movies


@pytest.mark.parametrize(("expression", "numbers"), HELP)
def test_examples_of_the_original_help(sample, expression, numbers):
    assert {movie.number for movie in search_movies(sample, expression, {})} == numbers


FILM = Movie(
    number=4,
    title="Amélie",
    original_title="Le Fabuleux Destin d'Amélie Poulain",
    director="Jean-Pierre Jeunet",
    year=2001,
    length=122,
    rating=8.0,
    checked=True,
    date="2014-01-20",
    comments='Say "hi"\nand 3 + 4',
    media_label="12",
    file_path=r"C:\new\films",
    framerate=None,
    extras={"native_file_size_text": "700+699+698", "xml_framerate_text": "23,976"},
)

# Each expression, and whether the movie above matches.
LANGUAGE = [
    # Precedence: casts, * / %, + -, comparisons, not, and, or, ? :
    ("1 + 2 * 3 = 7", True),
    ("(1 + 2) * 3 = 9", True),
    ("10 - 3 - 2 = 5", True),
    ("100 / 10 / 5 = 2", True),
    ("7 - 2 * 3 = 1 and 7 % 4 * 2 = 6", True),
    ("true or false and false", True),
    ("(true or false) and false", False),
    ("not false and false", False),
    ("not (false and false)", True),
    ("not not true", True),
    ("not [Year] = 2001 or [Checked]", True),
    ("1 = 1 = true", True),
    ("(int)7.9 * 2 = 14", True),
    ("(int)(7.9 * 2) = 15", True),
    # ? and : go from left to right, and an error goes on to the next : like in the original.
    ("([Year] > 2000 ? 1 : 2) = 1", True),
    ("([Year] > 2010 ? 1 : 2) = 2", True),
    ("([Year] > 2010 ? 1 : [Year] > 2000 ? 5 : 3) = 5", True),
    ('[Checked] ? "true" : "false"', True),
    ("(1 / 0 : 5) = 5", True),
    ("1 / 0 = 1 : true", True),
    ("(false ? 1 : 1 / 0 : 3) = 3", True),
    # Types. Whole numbers stay whole.
    ("7 / 2 = 3", True),
    ("7 / 2.0 = 3.5", True),
    ("-7 / 2 = -3 and -7 % 2 = -1", True),
    ("[Year] - 1 = 2000", True),
    ("[Year] > -5 and -[Year] < 0 and 3 - -2 = 5", True),
    ("7.0 % 2 = 1", True),
    ("7.5 % 2 = 1 or 7.5 % 2 <> 1", False),
    ("0.1 + 0.2 = 0.3", True),
    ("1.5e3 = 1500 and 9,5 = 9.5 and .5 < 1", True),
    ("[Year] / 0 = 1 or [Year] / 0 <> 1", False),
    ("not ([Year] / 0 = 1)", False),
    ("true = 1.5 / 1.5", True),
    ("[Year] = 2001.0", True),
    ('[Year] = "2001" and [Rating] = "8.0"', True),
    ('(string)[Year] < "3" and [Year] > 3', True),
    ('[MediaLabel] > 9 or (int)[MediaLabel] > 9 and [MediaLabel] < "9"', True),
    ("[Rating] <> 8", False),
    # Joining text.
    ('[Director] + " " + [Year] = "Jean-Pierre Jeunet 2001"', True),
    ('"5" + 3 = "53" and 5 + 3 = 8 and 1 + 2 + "a" = "3a"', True),
    ('"" + 4.5 * 2 = "9" and "" + 9.50 = "9.50" and "" + [Rating] = "8.0"', True),
    ("[Country] + 1 = 1", True),
    ('[UserRating] + 1 > 0 or [UserRating] + 1 = "1"', False),
    ("[Title] + [Checked] = AmélieTrue", True),
    # Casts.
    ('(int)"12" = 12 and (int)"12.9" = 12 and (int)"-12,9" = -12', True),
    ('(int)"12 MB" = 12 or (int)"" = 0 or (int)true = 1', False),
    ('(float)"2,5" = 2.5 and (float)[Year] = 2001', True),
    ('(bool)"TRUE" and not (bool)"False"', True),
    ('(bool)"yes" or true', False),
    ('(string)true = "true" and (string)[Year] <-- "00"', True),
    ("(INT)[Rating] = 8 and ( int )[Rating] = 8", True),
    ('(int)(float)"9.9" = 9', True),
    # Dates.
    ('[DateAdded] = "2014-01-20" and [Date] = "20/01/2014" and [Date] = "2014/1/20"', True),
    ('[DateAdded] = "20.01.2014" and [DateAdded] = "01/20/2014"', True),
    ("[DateAdded] = 2014-01-20 and 2014 - 01 - 20 = 1993", True),
    ('[DateAdded] + 4 = "2014-01-24" and 12 + [DateAdded] = "2014-02-01"', True),
    ('[DateAdded] - 20 = "2013-12-31" and "2014-01-20" + 4 = "2014-01-24"', True),
    ('[DateAdded] - "2014-01-10" = 10', True),
    ('[DateAdded] < "2014-02" and [DateAdded] <-- "2014-01"', True),
    ('[DateWatched] = "" and [DateWatched] < "2020-01-01"', True),
    ('[DateWatched] + 1 = "1"', True),
    ('(date)"31/12/2013" < [DateAdded]', True),
    ('(date)"31/02/2013" < [DateAdded] or (date)[Title] < [DateAdded]', False),
    ('"9999-12-31" + 1 > [DateAdded]', False),
    # Text: capitals do not matter, accents do. Unquoted words are text.
    ('[Title] = "AMÉLIE" and [Title] <> "Amelie"', True),
    ('plain([Title]) = "amelie" and plain("Œuvre Ø") = "oeuvre o"', True),
    ("[Director] <-- jeunet and [Title] = Amélie", True),
    ("[OriginalTitle] <-- Fabuleux Destin", True),
    ('[Comments] <-- "say ""hi""" and [Comments] <-- "\\"hi\\""', True),
    ('[Comments] <-- "\\nand"', True),
    ('[Title] <-- "*" or [Title] <-- "Am?lie"', False),
    # Windows paths work as pasted, and with doubled backslashes as before.
    ('[FilePath] = "C:\\new\\films" and [FilePath] = "C:\\\\new\\\\films"', True),
    ('[FilePath] <-- "C:\\" and [FilePath] <-- "w\\\\films"', True),
    ('[FilePath] = "\\\\server\\new"', False),
    # Regular expressions find a part, know capitals, and a point matches a line end.
    ('[Title] <== "^Am.*e$"', True),
    ('[Title] <== "^am"', False),
    ('[Title] <== "(?i)^am"', True),
    ('[Year] <== "^20\\d\\d$" and [Director] <== "\\bPierre\\b"', True),
    ('[Comments] <== "hi.*and"', True),
    ('[Comments] <== "say ""|Say """', True),
    ('[Title] <== "^" + "A"', True),
    ('[Title] <== [Year] or not [Title] <== "^x"', True),
    # (eval) reads text as an expression.
    ("(eval)[Size] = 2097", True),
    ('[Size] <-- "699" and (eval)[Framerate] = 23.976', True),
    ('(eval)"[Year] > 2000"', True),
    ('(eval)"1 +" = 1 or (eval)"1 +" <> 1', False),
    ('(eval)[Title] = "Amélie" and (eval)"" = ""', True),
    ('(eval)"(eval)""1 + 1""" = 2', True),
    # Functions of AMC Python.
    ('if([Year] > 2000 and [Checked], "new", "old") = "new"', True),
    ('concat([Year], "-", [Rating], [Country]) = "2001-8.0"', True),
    ("year([DateAdded]) = 2014 and month([DateAdded]) = 1 and year([Country]) = 2014", False),
    ("length([Title] + 1) = 7 and length(today()) = 10", True),
    ("number(1,5) = 1", None),
    ("concat(1,5) = 15", True),
]


@pytest.mark.parametrize(("expression", "result"), LANGUAGE)
def test_language(expression, result):
    if result is None:
        with pytest.raises(SearchError):
            compile_search(expression, {})
    else:
        assert compile_search(expression, {})(FILM) is result


@pytest.mark.parametrize(
    ("expression", "start", "part"),
    [
        ("", 1, "missing"),
        ("[Yeer] > 2000", 1, "Did you mean [Year]"),
        ("[Year] > 2000 and [Xyzzy] = 1", 19, "Unknown search field [Xyzzy]"),
        ("[Year] >", 8, "after >"),
        ("> 5", 1, "before >"),
        ("[Year] > 5 or", 12, "after or"),
        ("[Year] = = 5", 10, "before ="),
        ("[Year] == 5", 8, "Write = instead of =="),
        ("[Year] != 5", 8, "Write <> instead of !="),
        ("[Year] = 5 && [Checked]", 12, "Write and"),
        ("[Year] ^ 2 = 5", 8, "no operator ^"),
        ("([Year] > 5", 1, "not closed"),
        ("[Year] > 5)", 11, "no ("),
        ("[Year] > 5 6", 12, "operator"),
        ("[Year] 5", 8, "operator"),
        ('[Title] = "abc', 11, "closing quote"),
        ("[Title] = 'abc'", 11, "double quotes"),
        ("[Title] = “abc”", 11, "double quotes"),
        ("[Title = 5", 1, "square brackets"),
        ("[Title]", 1, "not a condition"),
        ("[Checked] and [Title]", 15, "not a condition: [Title]"),
        ("[Title] - 1 = 2", 1, "- needs numbers"),
        ("[Title] = Spider-Man", 11, "- needs numbers"),
        ('[Title] <== "a(b"', 13, "not valid"),
        ("foo([Year]) = 1", 1, "no function foo"),
        ("length() = 1", 1, "one value"),
        ("today(5) = 1", 1, "empty brackets"),
        ("concat([Year]) = 1", 1, "two or more"),
        ("if([Checked], 1) = 1", 16, "comma"),
        ("any(count() = 1)", 5, "inside any"),
        ("[DateAdded] > 2014-02-30", 15, "does not exist"),
        ("[Year] > 1e999", 10, "too large"),
        (f"[Year] > {'9' * 301}", 10, "too large"),
    ],
)
def test_messages_say_what_is_wrong_and_where(expression, start, part):
    with pytest.raises(SearchError) as caught:
        compile_search(expression, {})
    message = str(caught.value)
    assert part in message and message.endswith(f"(Character {start})")
    line, mark = caught.value.pointer(expression).split("\n")
    assert line == expression and mark.index("^") == start - 1


# --- Fields -----------------------------------------------------------------------------------

FIELDS = {
    "Quantity": ("ftInteger", "12"),
    "Price": ("ftReal2", "2,50"),
    "Owned": ("ftBoolean", "True"),
    "Lost": ("ftBoolean", ""),
    "Bought": ("ftDate", "2019-05-04"),
    "Shelf": ("ftList", "A1"),
    "Notes": ("ftText", "one\ntwo"),
    "Site": ("ftUrl", "https://a.test/x"),
    "Shown": ("ftVirtual", ""),
    "Favorite": ("ftString", "Tea"),
    "Empty": ("ftInteger", ""),
}
EXTRAS = [
    {"title": "Making of", "category": "Bonus", "checked": True, "tag": "x", "comments": "Good"},
    {"title": "Trailer 1", "category": "Trailer", "picture_path": "t.jpg", "created_by": "Me"},
    {"title": "Trailer 2", "category": "Trailer", "url": "https://b.test", "description": "Long"},
]


def collection():
    definitions = [
        {"tag": tag, "name": tag, "field_type": kind, "default_value": "[Year]/[Shelf]"}
        for tag, (kind, _value) in FIELDS.items()
    ]
    first, second = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
    metadata = {
        "native": {"custom_fields": definitions},
        "amc_python_identity": {
            "version": 1,
            "ids": {"1": first, "2": second},
            "merged": {},
            "activity": {
                first: {
                    "favorite": True,
                    "views": ["2020-03-01", "2021-12-24"],
                    "due": "2020-01-01",
                    "profile": {
                        "Edition": "Gold",
                        "Price": "12.50",
                        "Currency": "EUR",
                        "Acquired": "2018-02-03",
                    },
                }
            },
        },
        "amc_python_loan_history": [
            {"action": "out", "movie_number": 1},
            {"action": "in", "movie_number": 1},
            {"action": "out", "movie_number": 1},
        ],
    }
    values = [{"tag": tag, "value": value} for tag, (_kind, value) in FIELDS.items()]
    full = Movie(
        number=1,
        title="Full",
        year=1999,
        borrower="Ann",
        color_tag=2,
        checked=True,
        picture="C:\\pics\\a.jpg",
        extras={"native_custom_values": values, "native_supplementary_records": EXTRAS},
    )
    return [full, Movie(number=2, title="Bare")], metadata


@pytest.mark.parametrize(
    "expression",
    [
        "[Quantity] > 9 and [quantity] / 5 = 2",
        "[Price] = 2.5 and [Price] * 2 = 5",
        "[Owned] and not [Lost] or [Owned] = false",
        "not [Lost] and [Owned]",
        '[Bought] + 1 = "2019-05-05" and [Bought] < "01/06/2019"',
        '[Shelf] = "a1" and [Notes] <-- "two" and [Site] <== "^https"',
        '[Shown] = "1999/A1"',
        "[Favorite] = tea and [@Favorite]",
        '[Empty] = "" and [Quantity] = 12 and not [Empty] = 0',
        '[Borrower] <> "" and [Loaned] and [LoanCount] = 2',
        '[HasPicture] and [PictureStatus] <-- "absolute"',
        "[ColorTag] = 2 and [Color Tag] = 2 and [color_tag] = 2",
        "[Viewings] = 2 and [LastViewed] = 2021-12-24 and [DueDate] = 2020-01-01 and [Overdue]",
        "[Edition] = Gold and [@Price] = 12.5 and year([Acquired]) = 2018",
        "[NbExtras] = 3 and count() = 3",
        # Without a word, one Extra is enough. Each comparison looks for its own Extra.
        '[ETitle] = "Trailer 1" and [ECategory] = "bonus" and [EChecked]',
        'any([ECategory] = "Bonus" and [EChecked]) and none([ETitle] = "x")',
        'count([ECategory] = "Trailer") = 2 and count([EChecked]) = 1',
        "all([ENumber] < 4) and not all([EChecked])",
        '[ETag] = "x" and [EComments] <-- "goo" and [ECreatedBy] = "me" and [EURL] <-- "b.test"',
        '[EDescription] = "long" and [EPicture] = "t.jpg" and [EPictureStatus] <== "^2"',
        'any([ETitle] <== "\\d$" and [ENumber] = 3 and [Year] = 1999)',
        '[ETitle] + [ENumber] = "Trailer 23"',
        '(eval)"[ETitle] = ""Trailer 1"""',
    ],
)
def test_every_kind_of_field(expression):
    movies, metadata = collection()
    found = search_movies(movies, expression, metadata, catalog_name="mine")
    assert [movie.number for movie in found] == [1]


def test_movies_without_extras_or_details():
    movies, metadata = collection()

    def found(expression):
        return [movie.number for movie in search_movies(movies, expression, metadata)]

    assert found('none([ECategory] = "Trailer")') == [2]
    assert found('all([ETitle] <> "x")') == [1]
    assert found('not any([ECategory] = "Trailer" and [EChecked])') == [1, 2]
    assert found("count() = 0 and [Viewings] = 0 and not [@Favorite]") == [2]
    assert found("not [EChecked]") == [2]
    assert found("not (int)[ETitle] = 1") == [2]  # An error in every Extra finds nothing.
    assert found('[LastViewed] = "" and [DueDate] = "" and not [HasPicture]') == [2]


def test_the_list_of_fields_has_only_names_that_work():
    movies, metadata = collection()
    fields = expression_fields(metadata)
    tags = [item.tag for item in fields]
    assert len(tags) == len(set(tags)) > 80
    for item in fields:
        condition = f'{item.tag} = "x"'
        assert compile_search(condition, metadata)(movies[1]) in {True, False}
    names = {item.tag: (item.label, item.group) for item in fields}
    assert names["[Favorite]"] == ("Favorite", "Custom")
    assert names["[@Favorite]"] == ("Favorite", "Collection")
    assert names["[ETitle]"] == ("Title", "Extras")
    assert "[Favorite]" in [item.tag for item in expression_fields({})]


def test_a_reader_cannot_find_hidden_values(tmp_path):
    from amc.application import CatalogService
    from amc.catalog import Catalog
    from amc.reader_view import ReaderView

    movies, metadata = collection()
    service = CatalogService(tmp_path / "mine.json")
    service.catalog = Catalog(movies, metadata=metadata)
    editor, reader = service.catalog, ReaderView(service).catalog

    def count(catalog, expression):
        return len(search_movies(catalog, expression, catalog.metadata, catalog_name="mine"))

    details = [
        *("[@Favorite]", "[Viewings] > 0", '[LastViewed] <> ""', '[DueDate] <> ""', "[Overdue]"),
        *('[Edition] <> ""', '[@Price] <> ""', '[Acquired] <> ""'),
        *('[Picture] <-- "pics"', '(eval)"[Picture]" <-- "C:"', '[PictureStatus] <-- "5"'),
    ]
    for expression in details:
        assert count(editor, expression) == 1, expression
        assert count(reader, expression) == 0, expression


# --- Help -------------------------------------------------------------------------------------


def examples_catalog():
    today = date.today()
    identity = "11111111-1111-4111-8111-111111111111"
    first = Movie(
        number=1,
        title="Metropolis",
        director="Fritz Lang",
        actors="Brigitte Helm",
        country="Germany",
        year=1927,
        length=153,
        rating=8.5,
        user_rating=7.0,
        date="2020-01-31",
        media_type="DVD",
        media_label="12",
        borrower="Ann",
        checked=True,
        color_tag=1,
        comments="Silent",
        description="x" * 120,
        extras={
            "native_file_size_text": "700+800",
            "native_supplementary_records": [
                {"title": "Trailer", "category": "Trailer", "checked": True},
                {"title": "The making of it", "category": "Trailer", "checked": True},
            ],
        },
    )
    second = Movie(
        number=2,
        title="The Others 2",
        director="Scott",
        country="USA",
        year=2010,
        length=95,
        rating=5.0,
        user_rating=5.0,
        date=(today - timedelta(days=3)).isoformat(),
        date_watched="2021-12-24",
        media_label="none",
        picture="a.jpg",
        extras={"native_supplementary_records": [{"title": "x", "category": "Trailer"}]},
    )
    third = Movie(number=3, title="Amélie", country="France", year=2001, length=122, rating=8.0)
    metadata = {
        "amc_python_identity": {
            "version": 1,
            "ids": {"1": identity},
            "merged": {},
            "activity": {identity: {"favorite": True, "views": ["2020-01-01", "2021-01-01"]}},
        },
        "amc_python_loan_history": [{"action": "out", "movie_number": 1}] * 2,
    }
    return [first, second, third], metadata


@pytest.mark.parametrize(
    "expression",
    [*(item.example for item in (*OPERATORS, *FUNCTIONS)), *(text for text, _ in EXAMPLES)],
)
def test_every_example_works_when_copied(expression):
    movies, metadata = examples_catalog()
    assert 0 < len(search_movies(movies, expression, metadata)) < len(movies)


def test_help_for_the_command_line_and_programs():
    fields = expression_fields({})
    text = help_text(fields)
    for part in (
        "[NbExtras]",
        "[ETitle]",
        "Title (Extras)",
        "<==",
        "(eval)",
        "count()",
        "Examples",
    ):
        assert part in text
    record = help_record(fields)
    assert set(record) == {"fields", "operators", "functions", "examples"}
    assert {"name": "Year", "text": "[Year]", "group": "Movie"} in record["fields"]


def test_the_help_page_lists_every_operator_and_field():
    page = (Path(__file__).parents[2] / "docs/search.md").read_text(encoding="utf-8")
    for item in (*OPERATORS, *FUNCTIONS):
        assert item.text.strip() in page, item.text
        assert item.example in page, item.example
    for text, _meaning in EXAMPLES:
        assert text in page
    for field in expression_fields({}):
        assert field.tag in page, field.tag
