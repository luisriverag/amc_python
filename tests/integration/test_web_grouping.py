"""Grouping, search help and search links on the web pages."""

import html
import json
import re
from dataclasses import replace
from unittest.mock import patch

import pytest
from test_web_editor import editor_server, login

from amc import web
from amc.application import CatalogService
from amc.custom_fields import with_custom_values
from amc.model import Movie
from amc.search_sites import DEFAULT_SITES, SearchSite


@pytest.fixture
def service(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Alien", year=1979, category="Horror, Sci-Fi"),
            Movie(title="Blade Runner", year=1982, category="Sci-Fi"),
            Movie(title="Heat", year=1995, category="Crime"),
            Movie(title="Untitled"),
        ]
    )
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    movie = with_custom_values(service.catalog.get(3), service.catalog.metadata, {"Shelf": "<Top>"})
    service.replace(3, movie)
    return service


def headings(page):
    found = re.findall(r"<th scope='rowgroup'[^>]*><a href='([^']+)'>([^<]*)</a>", page.decode())
    return {html.unescape(name): html.unescape(target) for target, name in found}


def test_group_ranges_custom_fields_and_links(service):
    with editor_server(service) as request:
        found = headings(request("/?group=Year&group_format=10&group_round=down")[2])
        assert list(found) == ["1970 (1)", "1980 (1)", "1990 (1)", "(No value) (1)"]
        page = request(found["1980 (1)"])[2]
        assert b"Blade Runner" in page and b"Heat" not in page
        assert b"<option value='10' selected>" in page
        assert b"<option value='down' selected>" in page
        # An older group value does not hide the movies after a change of the settings.
        changed = found["1980 (1)"].replace("group_format=10", "group_format=100")
        assert len(headings(request(changed)[2])) == 2
        found = headings(request("/?group=custom:Shelf")[2])
        assert list(found) == ["<Top> (1)", "(No value) (3)"]
        page = request(found["<Top> (1)"])[2]
        assert b"Heat" in page and b"Alien" not in page


def test_group_settings(service):
    with editor_server(service) as request:
        page = request("/?group=Category&group_by_count=1&group_empty_first=1&group_no_counts=1")[2]
        assert list(headings(page)) == ["(No value)", "Sci-Fi", "Crime", "Horror"]
        page = request("/?group=Category&group_singles=1")[2]
        assert list(headings(page)) == ["Sci-Fi (2)", "(Groups of one movie) (2)", "(No value) (1)"]
        page = request("/?group=Category&group_split=none")[2]
        assert "Horror, Sci-Fi (1)" in headings(page)
        page = request("/?group=Category&group_closed=1")[2]
        assert b"<ul class='group-list'>" in page and b"Sci-Fi (2)" in page
        assert b"Blade Runner" not in page
        jumped = request("/?group=Category&group_closed=1&navigation=jump&jump=3")[2]
        assert b"Heat" in jumped and b"Blade Runner" not in jumped
        posters = request("/?group=Category&layout=Posters")[2]
        assert posters.count(b"class='group-heading'") == 4


def test_a_movie_in_two_groups_has_one_id_and_checkbox(service):
    with editor_server(service) as request:
        cookie, _csrf = login(request)
        for layout in ("Table", "Posters"):
            page = request(f"/?group=Category&layout={layout}", cookie=cookie)[2]
            assert page.count(b"id='movie-1'") == 1
            assert page.count(b"name='selected' value='1'") <= 1
            assert page.count(b"/movie/1?") >= 2


@pytest.mark.parametrize(
    "query",
    [
        "group=Nope",
        "group=Year&group_format=7",
        "group=Year&group_round=x",
        "group=Year&group_split=ab",
        "group=Year&group_by_count=x",
    ],
)
def test_wrong_group_settings(service, query):
    with editor_server(service) as request:
        assert request(f"/?{query}")[0] == 400
        assert request(f"/preferences?save=1&{query}")[0] == 422


def test_paging_sorting_and_editing_keep_the_groups(service):
    service.add_many([Movie(title=f"Film {n}", year=2001 + n) for n in range(40)])
    kept = "group_format=10&amp;group_round=down&amp;group_by_count=1"
    with editor_server(service) as request:
        cookie, _csrf = login(request)
        address = "/?group=Year&group_format=10&group_round=down&group_by_count=1&size=25"
        page = request(address, cookie=cookie)[2].decode()
        links = re.findall(r"href='(/\?[^']+)'", page)
        following = next(link for link in links if "page=2" in link)
        assert kept in following
        assert any("sort=title" in link and kept in link for link in links)
        assert headings(request(html.unescape(following), cookie=cookie)[2])
        movie = re.search(r"href='(/movie/\d+\?[^']+)'", page)[1]
        assert kept in movie
        detail = request(html.unescape(movie), cookie=cookie)[2].decode()
        assert kept in re.search(r"href='(/edit/[^']+|/\?[^']+)'", detail)[1]
        report = html.unescape(re.search(r"href='(/reports[^']*)'", page)[1])
        assert "group_format=10" in report


def test_statistics_use_the_chosen_group(service):
    with editor_server(service) as request:
        link = headings(request("/?group=Year&group_format=10&group_round=down")[2])["1980 (1)"]
        page = request("/statistics" + link[1:] + "&scope=Filtered&by=title")[2]
        assert b"Blade Runner" in page and b"Heat" not in page


def test_preferences_remember_groups(service):
    with editor_server(service) as request:
        saved = "/preferences?save=1&group=Year&group_format=10&group_round=down&group_no_counts=1"
        cookie = request(saved)[1]["Set-Cookie"].split(";")[0]
        assert list(headings(request("/", cookie=cookie)[2]))[0] == "1970"
        page = request("/preferences", cookie=cookie)[2]
        assert b"<option value='10' selected>" in page
        assert not headings(request("/?group=&layout=Table", cookie=cookie)[2])
        assert list(headings(request("/?group=Category", cookie=cookie)[2]))[0] == "Crime (1)"
        stale = request("/preferences?save=1&group=custom:Gone")[1]["Set-Cookie"].split(";")[0]
        assert request("/", cookie=stale)[0] == 200


def test_search_help_has_exact_text(service):
    with editor_server(service) as request:
        page = request("/")[2].decode()
        assert "data-insert='[OriginalTitle]'" in page
        assert "data-insert='[Shelf]'" in page
        assert "&lt;--" in page
        assert "<script>" not in page
        script = request("/catalog-keys.js")[2].decode()
        assert "code[data-insert]" in script


def test_search_links(service, tmp_path):
    movie = replace(service.catalog.get(3), title="Heat & 'Dust' <x>", original_title="")
    service.replace(3, movie)
    with editor_server(service) as request:
        page = request("/movie/3")[2].decode()
        assert "q=Heat%20%26%20%27Dust%27%20%3Cx%3E" in page
        assert page.count("rel='noopener noreferrer'") >= 6
    movie = service.catalog.get(3)
    assert "Search on the web" not in web.render_movie(service, movie, search_sites=())
    own = (SearchSite("<Own>", "https://own.test/?y=[Year]"),)
    page = web.render_movie(service, movie, search_sites=own)
    assert "href='https://own.test/?y=1995'" in page and "&lt;Own&gt;" in page


def test_server_option_for_search_sites(service, tmp_path):
    path = tmp_path / "sites.json"
    path.write_text(json.dumps([{"name": "Own", "address": "https://own.test/%s"}]))
    with patch("amc.web.run") as run:
        web.main([str(service.path)])
        assert "search_sites" not in run.call_args.kwargs
        web.main([str(service.path), "--search-sites", str(path)])
        assert run.call_args.kwargs["search_sites"] == (SearchSite("Own", "https://own.test/%s"),)
        path.write_text(json.dumps([{"name": "Own", "address": "javascript:x"}]))
        with pytest.raises(SystemExit):
            web.main([str(service.path), "--search-sites", str(path)])
    assert web.CatalogWebState(service.path).search_sites == DEFAULT_SITES


def test_shared_search_preferences_reject_stale_edits(service):
    with editor_server(service) as request:
        path = "/manage/search-sites"
        cookie, csrf = login(request)

        def revision():
            body = request(path, cookie=cookie)[2]
            return re.search(rb"name='revision' value='([a-f0-9]+)'", body)[1].decode()

        def save(version, text):
            return request(
                path, cookie=cookie, form={"csrf": csrf, "revision": version, "sites": text}
            )

        first = revision()
        assert (
            save(first, "Year | https://example.org/%s/[Year]\n-\nTitle | https://example.org/%s")[
                0
            ]
            == 303
        )
        current = revision()
        assert current != first
        stale = "Lost | https://example.org/%s?x=1&y=2"
        status, _, page = save(first, stale)
        assert status == 409 and html.escape(stale).encode() in page
        assert revision() == current
        assert save(current, "Title | https://example.org/%s")[0] == 303
        assert [s.name for s in web.read_sites(service.path.parent / "web-search-sites.json")] == [
            "Title"
        ]


def test_group_roman_numeral_preferences(service):
    movie = service.catalog.get(1)
    service.replace(1, replace(movie, actors="Actor (II), Name (III, Last"))
    with editor_server(service) as request:
        url = "/preferences?save=1&group=Actors&group_drop_numerals=1&group_patch_values=1"
        cookie = request(url)[1]["Set-Cookie"].split(";")[0]
        found = headings(request("/", cookie=cookie)[2])
        for key in ("Actor (1)", "Name (III (1)", "Last (1)"):
            assert key in found
            page = request(found[key])[2]
            assert b"Alien" in page and b"Heat" not in page
        settings = request("/preferences", cookie=cookie)[2]
        for name in ("group_drop_numerals", "group_patch_values"):
            assert f"name='{name}' value='1' checked".encode() in settings
            assert request("/preferences?save=1&" + name + "=2")[0] == 422
        assert "Actor (II) (1)" in headings(request("/?group=Actors&group_patch_values=1")[2])
        # Without the patch the unbalanced list falls back to simple splitting.
        assert "Actor (II) (1)" in headings(request("/?group=Actors&group_drop_numerals=1")[2])
