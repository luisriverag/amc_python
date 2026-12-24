import json
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest

from amc.advanced_search import (
    SEARCH_EXAMPLE,
    SEARCH_OPERATORS,
    compile_search,
    insertion_point,
    search_fields,
)
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.search_sites import (
    DEFAULT_SITES,
    SearchSite,
    check_sites,
    fill_address,
    read_sites,
    search_links,
    stored_sites,
    tag_choices,
)

CUSTOM = {"native": {"custom_fields": [{"tag": "Shelf", "field_type": "ftString"}]}}


def test_values_are_encoded():
    movie = Movie(
        number=1,
        original_title="Œuvre & <b>/?#",
        title="Shown",
        year=1999,
        extras={"native_custom_values": [{"tag": "Shelf", "value": "a=b&c"}]},
    )
    site = SearchSite("Site", "https://example.test/x?q=%s&y=[Year]&s=[Shelf]&t=[title]&n=[None]")
    filled = fill_address(site, movie, CUSTOM)
    assert urlsplit(filled).netloc == "example.test"
    assert parse_qs(urlsplit(filled).query, keep_blank_values=True) == {
        "q": ["Œuvre & <b>/?#"],
        "y": ["1999"],
        "s": ["a=b&c"],
        "t": ["Shown"],
        "n": [""],
    }
    assert not set("<> '\"") & set(filled)


def test_title_is_used_without_an_original_title():
    site = SearchSite("Site", "https://example.test/%s")
    assert fill_address(site, Movie(number=1, title="Heat"), {}).endswith("/Heat")


@pytest.mark.parametrize(
    "address",
    [
        "",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://",
        "https://[Title].example.test/",
        "https://%s/",
        "https://user:secret@example.test/",
        "https://example.test\\@other.test/",
        "https://example.test/a b",
        "https://example.test:99999/",
        "https://example.test/" + "a" * 5000,
    ],
)
def test_unsafe_addresses(address):
    with pytest.raises(ValueError):
        check_sites([SearchSite("Site", address)])


def test_names():
    good = "https://example.test/"
    for names in (["a", "A"], [""], ["a\nb"]):
        with pytest.raises(ValueError):
            check_sites([SearchSite(name, good) for name in names])
    assert len(check_sites([SearchSite("-"), SearchSite("-"), SearchSite("a", good)])) == 3


def test_default_sites_are_valid_and_separators_have_no_link():
    assert check_sites(DEFAULT_SITES) == DEFAULT_SITES
    links = search_links(DEFAULT_SITES, Movie(number=1, title="Heat"), {})
    assert len(links) == sum(not site.separator for site in DEFAULT_SITES)
    assert all(address.startswith("https://") for _name, address in links)


def test_preferences_keep_order_and_drop_damaged_sites(tmp_path):
    path = tmp_path / "prefs.json"
    sites = (
        SearchSite("B", "https://b.test/%s"),
        SearchSite("-"),
        SearchSite("A", "http://a.test"),
    )
    save_preferences(replace(GuiPreferences(), search_sites=sites), path)
    assert load_preferences(path).search_sites == sites
    assert read_sites(path) == sites
    path.write_text("{}")
    assert load_preferences(path).search_sites == DEFAULT_SITES
    damaged = [{"name": "Bad", "address": "ftp://x"}, 4, {"name": "A", "address": "http://a.test"}]
    assert stored_sites(damaged) == sites[2:]
    assert stored_sites([]) == ()
    path.write_text(json.dumps(damaged))
    with pytest.raises(ValueError):
        read_sites(path)
    path.write_text("{}")
    with pytest.raises(ValueError):
        read_sites(path)


def test_every_inserted_field_and_operator_is_valid_search_text():
    movie = Movie(number=1, title="Heat", year=2001, director="Scott")
    for _name, tag in search_fields(CUSTOM):
        compile_search(f'{tag} = "x"', CUSTOM)(movie)
    assert ("Title", "[Title]") in search_fields({})
    assert "[Shelf]" in dict(tag_choices(CUSTOM)).values()
    assert compile_search(SEARCH_EXAMPLE, {})(movie)
    for _name, operator in SEARCH_OPERATORS:
        assert 0 <= insertion_point(operator) <= len(operator)
    assert insertion_point('""') == 1
    assert insertion_point("[Year]") == 6
