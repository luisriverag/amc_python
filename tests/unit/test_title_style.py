"""The title that lists and reports show, and how articles are handled."""

from threading import Thread

import pytest

from amc.advanced_search import compile_search
from amc.catalog import Catalog, sort_movies
from amc.grouping import find_group_field, group_movies
from amc.html_template import render_individual_template
from amc.library_tools import render_report
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.title_display import (
    STANDARD,
    TITLE_CHOICES,
    TitleStyle,
    article_words,
    check_style,
    move_article,
    shown_title,
    sort_title,
    stored_style,
    use_request_style,
    use_title_style,
)

MATRIX = Movie(
    number=1,
    title="The Matrix",
    original_title="The Matrix",
    translated_title="La matriz",
    media_label="Box 4",
    year=1999,
)


@pytest.fixture
def style():
    yield use_title_style
    use_title_style(STANDARD)


@pytest.mark.parametrize(
    ("show", "expected"),
    [
        ("", "The Matrix"),
        ("original", "The Matrix"),
        ("translated", "La matriz"),
        ("original_translated", "The Matrix (La matriz)"),
        ("translated_original", "La matriz (The Matrix)"),
        ("label", "Box 4"),
        ("template", "The Matrix - 1999"),
    ],
)
def test_each_choice_shows_its_title(show, expected):
    assert shown_title(MATRIX, TitleStyle(show, template="[OriginalTitle] - [Year]")) == expected


def test_a_missing_title_uses_another_one():
    movie = Movie(title="Alien")
    for show in TITLE_CHOICES:
        assert shown_title(movie, TitleStyle(show, template="[TranslatedTitle]")) == "Alien"
    assert shown_title(Movie(), TitleStyle("original")) == "(untitled)"
    same = Movie(original_title="Heat", translated_title="Heat")
    assert shown_title(same, TitleStyle("original_translated")) == "Heat"


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("The Matrix", "Matrix, The"),
        ("the matrix", "Matrix, the"),
        ("L'avventura", "Avventura, L'"),
        ("L’avventura", "Avventura, L’"),
        ("Les 400 coups", "400 coups, Les"),
        *((title, title) for title in ("Theatre", "The", "Them!", "Alien", "")),
    ],
)
def test_an_article_moves_to_the_end(title, expected):
    assert move_article(title, article_words("The, L', Les")) == expected


def test_articles_can_be_ignored_when_sorting_only(style):
    movies = [Movie(title=title) for title in ("The Matrix", "Alien", "Zodiac", "A Bug's Life")]
    assert [m.title for m in sort_movies(movies)][0] == "A Bug's Life"
    style(TitleStyle(articles="sort"))
    order = ["Alien", "A Bug's Life", "The Matrix", "Zodiac"]
    assert [shown_title(m) for m in sort_movies(movies)] == order
    style(TitleStyle(articles="end"))
    assert [shown_title(m) for m in sort_movies(movies)][1:3] == ["Bug's Life, A", "Matrix, The"]


def test_a_style_reaches_search_groups_templates_and_reports_but_not_data(style):
    catalog = Catalog([Movie(number=1, title="The Matrix", translated_title="Matrica")])
    before = catalog.get(1).to_dict()
    style(TitleStyle("translated", "end"))
    assert [m.number for m in catalog.search("matrica", field="title")] == [1]
    assert compile_search('[FormattedTitle] = "Matrica"', {})(catalog.get(1))
    assert "Matrica" in render_individual_template(catalog.get(1), catalog, "$$ITEM_FORMATTEDTITLE")
    assert "Matrica" in render_report(list(catalog), "Catalog", "en")
    style(TitleStyle(articles="end"))
    assert "Matrix, The" in render_individual_template(
        catalog.get(1), catalog, "$$ITEM_FORMATTEDTITLE"
    )
    title = find_group_field({}, "Title")
    assert group_movies(catalog, {}, title)[0].key == "Matrix, The"
    assert catalog.get(1).to_dict() == before


def test_a_request_style_stays_in_its_thread(style):
    seen = {}

    def request():
        use_request_style(TitleStyle("translated"))
        seen["request"] = shown_title(MATRIX)

    thread = Thread(target=request)
    thread.start()
    thread.join()
    assert seen == {"request": "La matriz"} and shown_title(MATRIX) == "The Matrix"


def test_wrong_settings_are_refused_or_repaired():
    for bad in (
        TitleStyle("nope"),
        TitleStyle(articles="nope"),
        TitleStyle("template"),
        TitleStyle(template="x" * 201),
        TitleStyle(words=("two words", "x y")),
    ):
        if bad.words == ("two words", "x y"):
            with pytest.raises(ValueError):
                article_words(bad.words)
            continue
        with pytest.raises(ValueError):
            check_style(bad)
    for damaged in (None, [], "x", {"show": 3, "articles": [], "words": 5, "template": {}}):
        assert stored_style(damaged) == STANDARD
    assert stored_style({"show": "template", "template": " "}).show == ""


def test_the_setting_survives_in_the_preferences_file(tmp_path):
    path = tmp_path / "prefs.json"
    chosen = TitleStyle("template", "end", ("The", "Le"), "[Title] ([Year])")
    save_preferences(GuiPreferences(title_style=chosen), path)
    assert load_preferences(path).title_style == chosen
    path.write_text("{}", encoding="utf-8")
    assert load_preferences(path).title_style == STANDARD


def test_sort_title_of_a_custom_field_template():
    movie = Movie(title="Alien", extras={"native_custom_values": [{"tag": "Shelf", "value": "B2"}]})
    style = TitleStyle("template", template="[Shelf] [Title] [Unknown]")
    assert sort_title(movie, style) == "B2 Alien"
