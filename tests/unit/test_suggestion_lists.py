"""Lists of suggested values that people edit."""

import json

import pytest

from amc.entry_file import EntryFile
from amc.filename_rules import STANDARD_RULES, FilenameRule
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.suggestion_lists import (
    LIST_NAMES,
    SuggestionList,
    SuggestionLists,
    clean_values,
    lists_from_record,
    suggested_values,
    with_used_values,
)

MOVIES = [Movie(country="France"), Movie(country="Chile")]
OWN = SuggestionList(("Peru", "Chile", "Italy"), use_catalog=False)


def test_a_list_uses_the_catalog_until_it_is_edited():
    lists = SuggestionLists()
    assert suggested_values(lists, MOVIES, "country") == ["Chile", "France"]
    lists = lists.with_list("country", OWN)
    assert suggested_values(lists, MOVIES, "country") == ["Chile", "Italy", "Peru"]
    unsorted = SuggestionList(OWN.values, use_catalog=False, sort=False)
    lists = lists.with_list("country", unsorted)
    assert suggested_values(lists, MOVIES, "country") == ["Peru", "Chile", "Italy"]
    assert lists.with_list("country", SuggestionList()).lists == {}


def test_saved_values_join_only_a_list_that_grows():
    lists = SuggestionLists().with_list("country", OWN)
    assert with_used_values(lists, {"country": ["Spain"]}) == lists
    lists = lists.with_list("country", SuggestionList(OWN.values, False, auto_add=True))
    grown = with_used_values(lists, {"country": ["Spain", "chile", ""], "source": ["Shop"]})
    assert grown.get("country").values == ("Peru", "Chile", "Italy", "Spain")
    assert grown.get("source").values == ()


def test_options_can_go_to_every_list():
    lists = SuggestionLists().with_list("country", OWN)
    every = lists.with_options_for_all(SuggestionList(sort=False, use_catalog=False))
    assert {every.get(name).sort for name in LIST_NAMES} == {False}
    assert every.get("country").values == OWN.values


def test_values_are_tidy_and_bounded():
    assert clean_values([" a  b ", "A B", "", "c"]) == ("a b", "c")
    for bad in (["x" * 201], [str(number) for number in range(501)], ["a\x00b"]):
        with pytest.raises(ValueError):
            clean_values(bad)
    with pytest.raises(ValueError):
        SuggestionLists().with_list("title", OWN)


def test_damaged_lists_keep_the_good_parts():
    lists = lists_from_record(
        {"country": {"values": ["Peru", 3, "x" * 300], "sort": "no"}, "nope": {}, "source": 4}
    )
    assert lists.get("country") == SuggestionList(("Peru",))
    assert list(lists.lists) == ["country"]


def test_preferences_and_the_web_file_share_one_form(tmp_path):
    path = tmp_path / "prefs.json"
    lists = SuggestionLists().with_list("extra:tag", OWN)
    save_preferences(GuiPreferences(suggestion_lists=lists, language="fr"), path)
    assert load_preferences(path).suggestion_lists == lists
    file = EntryFile(path)
    assert file.lists() == lists and file.rules() == STANDARD_RULES
    file.save_lists(lists.with_list("country", OWN))
    file.save_rules([FilenameRule("x", "y")])
    loaded = load_preferences(path)
    assert loaded.language == "fr" and loaded.suggestion_lists.get("country") == OWN
    assert loaded.filename_rules == (FilenameRule("x", "y"),)


def test_the_web_file_reports_problems_but_reading_stays_safe(tmp_path):
    path = tmp_path / "lists.json"
    path.write_text("[1]", encoding="utf-8")
    file = EntryFile(path)
    with pytest.raises(ValueError):
        file.check()
    assert file.lists() == SuggestionLists()
    with pytest.raises(ValueError):
        file.save_lists(SuggestionLists())
    assert json.loads(path.read_text(encoding="utf-8")) == [1]
    with pytest.raises(ValueError):
        EntryFile().save_lists(SuggestionLists())
    EntryFile(tmp_path / "new.json").note_used({"country": ["Peru"]})
    assert not (tmp_path / "new.json").exists()
