"""Full movie pages keep the catalog's filters, sort keys, and return page."""

import re
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from test_web_editor import editor_server

from amc.application import CatalogService
from amc.model import Movie


def target(page, rel):
    match = re.search(f"<a rel='{rel}' href='([^']+)'", page.decode())
    assert match
    return unescape(match[1])


@pytest.mark.parametrize("template", [False, True])
def test_movies_follow_filtered_sort_across_pages(tmp_path, template):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title=f"Film {number:02}", checked=True, year=2020) for number in range(1, 27)]
        + [Movie(title="Film 99", year=2020), Movie(title="Other", checked=True, year=2020)]
    )
    query = "q=Film&view=Checked&sort=year&sort2=title&desc2=1&size=25&page=1&layout=HTML&preview=2"
    if template:
        query += "&movie_view=template"
    with editor_server(service) as request:
        page = request("/movie/2?" + query + "&next=//evil.test")[2]
        assert urlsplit(target(page, "prev")).path == "/movie/3"
        following = target(page, "next")
        assert "evil.test" not in following
        assert urlsplit(following).path == "/movie/1"
        expected = {**parse_qs(query), "page": ["2"], "preview": ["1"]}
        assert parse_qs(urlsplit(following).query) == expected
        last = request(following)[2]
        assert b"rel='next'" not in last
        assert parse_qs(urlsplit(target(last, "prev")).query) == parse_qs(query)
        back = unescape(last.decode().split("<header><a href='", 1)[1].split("'", 1)[0])
        expected.pop("movie_view", None)
        assert parse_qs(urlsplit(back).query) == expected
        assert urlsplit(back).fragment == "movie-1"
        assert b"id='movie-1'" in request(back.split("#")[0])[2]


def test_movie_navigation_skips_duplicate_groups_and_excluded_movies(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Alien", category="Horror, Sci-Fi", year=1979),
            Movie(title="Heat", category="Crime", year=1995),
            Movie(title="Arrival", category="Sci-Fi", year=2016),
        ]
    )
    with editor_server(service) as request:
        page = request("/movie/1?group=Category")[2]
        assert urlsplit(target(page, "prev")).path == "/movie/2"
        assert urlsplit(target(page, "next")).path == "/movie/3"
        first = request("/movie/1?expression=%5BYear%5D%20%3C%202000")[2]
        assert b"rel='prev'" not in first
        assert urlsplit(target(first, "next")).path == "/movie/2"
        for query in ("q=Heat", "expression=%5B", "size=bad"):
            status, _, page = request("/movie/1?" + query)
            assert status == 200 and b"rel='prev'" not in page and b"rel='next'" not in page
