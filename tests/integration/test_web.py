import base64
import io
import json
import os
import threading
import xml.etree.ElementTree as ET
from html import unescape
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.loans import METADATA_KEY, LoanEvent
from amc.model import Movie
from amc.storage import save
from amc.web import (
    HOST,
    PORT,
    CatalogWebState,
    handler_for,
    main,
    poster_response,
    render_catalog,
    render_loan_history,
    render_movie,
    render_statistics,
)


def _service(tmp_path: Path) -> CatalogService:
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Alien <script>", year=1979, director="Ridley Scott"),
            Movie(title="Moon", checked=True, borrower="Sam", description="Lunar mystery"),
        ]
    )
    return service


def test_catalog_serves_the_packaged_brand_icon(tmp_path: Path):
    service = _service(tmp_path)
    assert "rel='icon' type='image/png' href='/favicon.png'" in render_catalog(service)

    with ThreadingHTTPServer(
        ("127.0.0.1", 0), handler_for(CatalogWebState(service.path))
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            with urlopen(origin + "/", timeout=5) as reply:
                assert "manifest-src 'self'" in reply.headers["Content-Security-Policy"]
                assert b"href='/manifest.webmanifest'" in reply.read()
            with urlopen(origin + "/manifest.webmanifest", timeout=5) as reply:
                assert reply.headers.get_content_type() == "application/manifest+json"
            with urlopen(f"http://127.0.0.1:{server.server_port}/favicon.png", timeout=5) as reply:
                assert reply.headers.get_content_type() == "image/png"
                with Image.open(io.BytesIO(reply.read())) as icon:
                    assert icon.size == (256, 256)
                    icon.verify()
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_catalog_page_filters_and_escapes_movies(tmp_path: Path):
    page = render_catalog(_service(tmp_path), query="Moon", view="Checked")

    assert "Moon" in page
    assert "Alien <script>" not in page
    assert "Showing 1–1 of 1 matching movie(s); 2 total" in page
    assert "<option selected>Checked</option>" in page


def test_catalog_collapses_secondary_filters_until_in_use(tmp_path: Path):
    service = _service(tmp_path)
    assert "<details class='catalog-more-filters'><summary>More filters" in render_catalog(service)
    assert "<details class='catalog-more-filters' open>" in render_catalog(service, field="year")


def test_catalog_combines_grouping_advanced_search_and_multi_sort(tmp_path: Path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Zeta", category="Sci-fi, Drama", year=2020))
    service.add(Movie(title="Alpha", category="Sci-fi", year=2020))
    service.add(Movie(title="Moon", category="Sci-fi", year=2009))
    page = render_catalog(
        service,
        expression="[Year] >= 2010",
        group="Category",
        group_value="Category:Sci-fi",
        sort="year",
        descending=True,
        secondary_sort=(("title", False),),
        navigation="jump",
        jump=2,
    )
    assert "Sci-fi (2)" in page and "Drama (1)" in page
    assert page.index("id='movie-2'") < page.index("id='movie-1'")
    assert "id='movie-3'" not in page
    assert " autofocus" in page
    assert "group_value=Category%3ASci-fi" in page
    assert "sort2=title" in page
    assert "role='alert'" in render_catalog(service, expression="[Unknown] = 1")
    compact = render_catalog(service, columns=("title", "borrower"))
    assert "class='poster-cell'" not in compact
    assert "columns=title%2Cborrower" in compact


def test_catalog_page_distinguishes_empty_catalog_from_no_matches(tmp_path: Path):
    empty_catalog = CatalogService(tmp_path / "empty.json")
    assert "This catalog has no movies yet." in render_catalog(empty_catalog)

    filtered = render_catalog(_service(tmp_path), query="no such title", layout="Posters")
    assert "No movies match these filters." in filtered
    assert "layout=Posters'>Clear filters</a>" in filtered
    assert "<section class='poster-grid'" not in filtered


def test_catalog_navigation_and_filter_reset_keep_display_options(tmp_path: Path):
    page = render_catalog(
        _service(tmp_path),
        query="Moon",
        layout="Details",
        columns=("title", "year"),
        page_size=25,
        widths="title:230",
        sort="year",
        descending=True,
        csrf="sample",
    )
    link = page.split("'>Clear filters</a>")[0].rsplit("href='", 1)[1]
    assert parse_qs(urlsplit(unescape(link)).query) == {
        "layout": ["Details"],
        "columns": ["title,year"],
        "size": ["25"],
        "widths": ["title:230"],
        "sort": ["year"],
        "desc": ["1"],
    }
    assert "aria-sort='descending'" in page and "role='search'" in page
    assert "href='#results'" in page and "id='results' tabindex='-1'" in page
    assert "aria-controls='catalog-menu'" in page and "id='catalog-menu'" in page
    assert "class='selection-panel'" in page and "class='row-actions'" in page
    assert "class='selection-panel'" not in render_catalog(CatalogService(tmp_path / "movies.json"))


def test_catalog_page_escapes_untrusted_fields(tmp_path: Path):
    page = render_catalog(_service(tmp_path))

    assert "Alien &lt;script&gt;" in page
    assert "Alien <script>" not in page


def test_catalog_table_shows_posters_without_checked_or_borrower_columns(tmp_path: Path):
    service = _service(tmp_path)
    movie = service.catalog.get(1)
    movie.extras["native_picture_base64"] = "AA=="

    page = render_catalog(service)

    assert "<th scope='col'>Poster</th>" in page
    assert "class='poster-thumb' src='/poster/1'" in page
    assert ">Checked</a></th>" not in page
    assert ">Borrower</a></th>" not in page


def test_catalog_page_sorts_columns_and_preserves_filter_parameters(tmp_path: Path):
    page = render_catalog(_service(tmp_path), view="All", sort="title", descending=True)

    assert page.index("Moon") < page.index("Alien &lt;script&gt;")
    assert "Title ▼" in page
    assert "sort=year&amp;desc=0" in page
    assert "<caption class='sr-only'>Movie catalog</caption>" in page


def test_web_search_supports_fields_exact_matching_and_exclusion(tmp_path: Path):
    service = _service(tmp_path)
    service.add(Movie(title="Another film", description="Moon"))
    page = render_catalog(service, query="Moon", field="description", whole_field=True)
    assert "Showing 1–1 of 1 matching movie(s)" in page
    assert "Another film</a>" in page
    assert "<option value='description' selected>" in page
    assert "name='whole_field' value='1' checked" in page

    page = render_catalog(
        service, query="Moon", field="description", whole_field=True, reverse=True
    )
    assert "Showing 1–2 of 2 matching movie(s)" in page
    assert "Another film</a>" not in page
    assert "field=description&amp;whole_field=1&amp;reverse=1" in page


def test_statistics_page_escapes_catalog_names_and_restores_search(tmp_path: Path):
    catalog = Catalog(
        [
            Movie(number=1, title="Movie", director="<Director>", checked=True, rating=8.5),
            Movie(number=2, title="Second", director="<Director>", rating=7.0),
        ]
    )
    page = render_statistics(
        catalog, catalog_query="q=moon&field=title&reverse=1&next=//example.test"
    )
    assert "<h1>Catalog statistics</h1>" in page
    assert "<dt>Average rating</dt><dd>7.75</dd>" in page
    assert "<th scope='row'>&lt;Director&gt;</th><td>2</td>" in page
    assert "<Director>" not in page
    assert "<th scope='row'>8.5</th><td>1</td>" in page
    assert "href='/?q=moon&amp;field=title&amp;reverse=1'" in page
    assert "example.test" not in page


def test_statistics_page_charts_and_downloads_for_read_only_visitors(tmp_path: Path):
    service = _service(tmp_path)
    service.add(Movie(title="Alien Three", year=1992, country="<b>UK</b>", checked=True))
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), handler_for(CatalogWebState(service.path))
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(f"{base}/statistics?by=country&scope=Checked&q=x", timeout=5) as reply:
                assert "script-src 'self'" in reply.headers["Content-Security-Policy"]
                page = reply.read().decode()
            chart = page.partition("<svg ")[2].partition("</main>")[0]
            assert "&lt;b&gt;UK" in chart and "<script" not in chart and "<b>UK" not in page
            assert "<th scope='row'>&lt;b&gt;UK&lt;/b&gt;</th><td>1</td><td>50.0%</td>" in page
            assert "<dt>Movies</dt><dd>2</dd>" in page
            assert "<option value='country' selected>" in page
            assert "<input type='hidden' name='q' value='x'>" in page
            assert "href='/statistics.svg?q=x&amp;by=country&amp;scope=Checked'" in page
            assert "href='/?q=x'" in page

            def download(name: str, query: str) -> tuple[str, bytes]:
                with urlopen(f"{base}/statistics.{name}?{query}", timeout=5) as reply:
                    assert reply.headers["Content-Disposition"] == (
                        f'attachment; filename="statistics.{name}"'
                    )
                    return reply.headers.get_content_type(), reply.read()

            kind, data = download("svg", "by=country&chart=share")
            assert kind == "image/svg+xml"
            assert ET.fromstring(data).tag == "{http://www.w3.org/2000/svg}svg"
            kind, data = download("bmp", "by=country&chart=pie")
            assert kind == "image/bmp" and data.startswith(b"BM")
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
            kind, data = download("wmf", "by=country&chart=pie")
            assert kind == "image/wmf" and data.startswith(bytes.fromhex("d7cdc69a"))
            kind, data = download("png", "by=year")
            assert kind == "image/png"
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
            kind, data = download("csv", "by=year&every=1&scope=Selected&numbers=1,3")
            assert kind == "text/csv"
            assert data.decode("utf-8-sig").splitlines()[1:] == ["1979,1,50.0%", "1992,1,50.0%"]
            # "Filtered" uses the search that the catalog page passed on.
            _, data = download("csv", "by=title&scope=Filtered&q=moon&field=title")
            assert data.decode("utf-8-sig").splitlines()[1:] == ["Moon,1,100.0%"]

            for query in (
                "by=%3Cscript%3E",
                "scope=Other",
                "chart=unknown",
                "scope=Selected&numbers=99",
                "scope=Selected&numbers=x",
                "&".join(f"a{index}=1" for index in range(60)),
            ):
                for path in ("statistics", "statistics.svg", "statistics.csv"):
                    with pytest.raises(HTTPError) as invalid:
                        urlopen(f"{base}/{path}?{query}", timeout=5)
                    with invalid.value as response:
                        assert response.code == 422
                        body = response.read().decode()
                    assert "<script>" not in body and "Traceback" not in body
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_loan_history_paginates_newest_first_and_preserves_catalog_context(tmp_path: Path):
    service = _service(tmp_path)
    assert "No loan history has been recorded." in render_loan_history(service)
    service.catalog.metadata[METADATA_KEY] = [
        LoanEvent(
            "2026-01-01T10:00:00+00:00", "out", number, "", f"Loan {number:03}", "Sam"
        ).to_dict()
        for number in range(1, 103)
    ]
    context = "q=Moon&field=title&page=2"
    first = render_loan_history(service, catalog_query=context)
    assert "Showing 1–100 of 102 events" in first
    assert first.index("Loan 102") < first.index("Loan 003")
    assert "Loan 002" not in first
    assert "href='/loan-history?q=Moon&amp;field=title&amp;page=2&amp;history_page=2'" in first

    last = render_loan_history(service, catalog_query=context, page=2)
    assert "Showing 101–102 of 102 events" in last
    assert "Loan 002" in last and "Loan 001" in last
    assert "href='/?q=Moon&amp;field=title&amp;page=2'" in last


def test_loan_history_web_download_matches_desktop_export(tmp_path: Path):
    service = _service(tmp_path)
    service.check_out(1, "Borrower <private>")
    service.check_in(1)
    original = service.path.read_bytes()
    expected = tmp_path / "desktop.tsv"
    service.export_loan_history(expected)

    with ThreadingHTTPServer(
        ("127.0.0.1", 0), handler_for(CatalogWebState(service.path))
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(f"{base}/?q=Moon", timeout=5) as response:
                assert "href='/loan-history?q=Moon&amp;" in response.read().decode()
            with urlopen(f"{base}/loan-history?q=Moon", timeout=5) as response:
                assert response.headers["Cache-Control"] == "no-store"
                html = response.read().decode()
            assert html.index("Checked in") < html.index("Checked out")
            assert "Alien &lt;script&gt;" in html
            assert "Borrower &lt;private&gt;" in html
            assert "Borrower <private>" not in html
            assert "href='/loan-history.tsv'" in html

            with urlopen(f"{base}/loan-history.tsv", timeout=5) as response:
                assert response.headers.get_content_type() == "text/tab-separated-values"
                assert (
                    response.headers["Content-Disposition"]
                    == 'attachment; filename="loan-history.tsv"'
                )
                assert response.headers["Cache-Control"] == "no-store"
                assert response.read() == expected.read_bytes()

            with pytest.raises(HTTPError) as error:
                urlopen(f"{base}/loan-history?history_page=0", timeout=5)
            with error.value as response:
                assert response.code == 400
            assert service.path.read_bytes() == original
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_catalog_page_rejects_unknown_sort_field(tmp_path: Path):
    try:
        render_catalog(_service(tmp_path), sort="extras")
    except ValueError as error:
        assert "unknown web sort field" in str(error)
    else:
        raise AssertionError("unknown web sort field was accepted")


def test_catalog_page_paginates_bounded_rows_and_preserves_state(tmp_path: Path):
    service = CatalogService(tmp_path / "large.json")
    service.add_many([Movie(title=f"Movie {number:03}") for number in range(30)])

    page = render_catalog(service, sort="title", descending=True, page=2, page_size=25)

    assert page.count("<tr><td class='poster-cell'>") == 5
    assert "Showing 26–30 of 30 matching movie(s); 30 total" in page
    assert "Page 2 of 2" in page
    assert "size=25" in page
    assert "← Previous" in page
    assert "Next →" not in page


def test_catalog_page_rejects_unbounded_page_sizes(tmp_path: Path):
    try:
        render_catalog(_service(tmp_path), page_size=10_000)
    except ValueError as error:
        assert "unsupported web page size" in str(error)
    else:
        raise AssertionError("unbounded web page size was accepted")


def test_catalog_poster_layout_matches_desktop_view_and_escapes_cards(
    tmp_path: Path,
):
    page = render_catalog(_service(tmp_path), layout="Posters")

    assert "class='poster-grid'" in page
    assert page.count("class='card'") == 2
    assert "Alien &lt;script&gt;" in page
    assert "Loaned to Sam" in page
    assert "<table>" not in page
    assert "<option selected>Posters</option>" in page


def test_catalog_page_rejects_unknown_layout(tmp_path: Path):
    try:
        render_catalog(_service(tmp_path), layout="Editor")
    except ValueError as error:
        assert "unknown web layout" in str(error)
    else:
        raise AssertionError("unknown web layout was accepted")


@pytest.mark.parametrize("layout", ["Details", "HTML"])
def test_catalog_split_layout_keeps_table_and_selected_movie(tmp_path: Path, layout: str):
    service = _service(tmp_path)
    page = render_catalog(service, layout=layout, preview_number=2)
    assert "class='catalog-split'" in page and "id='catalog-preview'" in page
    assert "id='movie-1'" in page and "id='movie-2'" in page
    assert "preview=2#catalog-preview' aria-current='true'" in page
    preview = page.split("id='catalog-preview'", 1)[1]
    assert "<h2>Moon</h2>" in preview and "Open full details" in preview
    assert f"layout={layout}&amp;preview=2" in preview
    filtered = render_catalog(service, query="Alien", layout=layout, preview_number=2)
    assert "preview=1#catalog-preview' aria-current='true'" in filtered
    assert "id='movie-2'" not in filtered


@pytest.mark.parametrize("layout", ["Table", "Posters"])
def test_movie_links_restore_catalog_browsing_state(tmp_path: Path, layout: str):
    service = _service(tmp_path)
    service.add_many([Movie(title=f"Café & Film {i:02}", checked=True) for i in range(30)])
    page = render_catalog(
        service,
        query="Café &",
        view="Checked",
        sort="title",
        descending=True,
        page=2,
        page_size=25,
        layout=layout,
    )
    movie_link = urlsplit(unescape(page.split("href='/movie/", 1)[1].split("'", 1)[0]))
    movie = service.catalog.get(int(movie_link.path))
    detail = render_movie(service, movie, catalog_query=movie_link.query + "&next=//example.test")
    back = urlsplit(unescape(detail.split("<header><a href='", 1)[1].split("'", 1)[0]))
    assert back.path == "/"
    assert back.fragment == f"movie-{movie.number}"
    assert f"id='{back.fragment}'" in page
    assert parse_qs(back.query) == {
        "q": ["Café &"],
        "view": ["Checked"],
        "sort": ["title"],
        "desc": ["1"],
        "page": ["2"],
        "size": ["25"],
        "layout": [layout],
    }


def test_builtin_movie_card_escapes_catalog_text_and_preserves_filters(tmp_path: Path):
    service = _service(tmp_path)
    movie = service.catalog.get(1)
    page = render_movie(service, movie, catalog_query="q=Alien&movie_view=template")
    assert "<article" in page
    assert "Alien &lt;script&gt;" in page
    assert "Full details" in page
    assert "q=Alien" in page


def test_movie_page_matches_details_and_allows_only_web_links(tmp_path: Path):
    service = _service(tmp_path)
    safe = Movie(number=3, title="Safe", url="https://example.com/movie", comments="A&B")
    unsafe = Movie(number=4, title="Unsafe", url="javascript:alert(1)")

    safe_page = render_movie(service, safe)
    unsafe_page = render_movie(service, unsafe)

    assert "Open movie URL" in safe_page
    assert "A&amp;B" in safe_page
    assert "javascript:" not in unsafe_page


def test_movie_page_includes_extended_media_fields_and_native_file_path(tmp_path: Path):
    service = _service(tmp_path)
    movie = Movie(
        number=3,
        title="Media",
        producer="Producer",
        media_type="Blu-ray",
        video_format="HEVC",
        resolution="3840x2160",
        file_size=123456,
        file_path=r"D:\\Movies\\Media.mkv",
    )

    page = render_movie(service, movie)

    for label, value in (
        ("Producer", "Producer"),
        ("Media type", "Blu-ray"),
        ("Video format", "HEVC"),
        ("Resolution", "3840x2160"),
        ("File size", "123456"),
        ("File path", r"D:\\Movies\\Media.mkv"),
    ):
        assert f"<dt>{label}</dt><dd>{value}</dd>" in page


def test_poster_response_verifies_image_and_detects_mime_type(tmp_path: Path):
    service = _service(tmp_path)
    output = io.BytesIO()
    Image.new("RGB", (2, 3), "navy").save(output, format="PNG")
    data = output.getvalue()
    movie = Movie(
        number=3,
        title="Poster",
        extras={"native_picture_base64": base64.b64encode(data).decode("ascii")},
    )

    assert poster_response(service, movie) == (data, "image/png")


def test_poster_response_rejects_oversized_link_before_reading(tmp_path: Path):
    service = _service(tmp_path)
    poster = tmp_path / "large.png"
    poster.write_bytes(b"not read")
    movie = Movie(number=3, title="Large", picture=poster.name)

    with (
        patch("amc.web.MAX_POSTER_BYTES", 2),
        patch.object(Path, "read_bytes", side_effect=AssertionError("oversized poster was read")),
    ):
        try:
            poster_response(service, movie)
        except ValueError as error:
            assert "size limit" in str(error)
        else:
            raise AssertionError("oversized poster was accepted")


def test_poster_response_rejects_excessive_decoded_dimensions(tmp_path: Path):
    service = _service(tmp_path)
    output = io.BytesIO()
    Image.new("RGB", (2, 3), "navy").save(output, format="PNG")
    movie = Movie(
        number=3,
        title="Poster",
        extras={"native_picture_base64": base64.b64encode(output.getvalue()).decode("ascii")},
    )

    with patch("amc.web.MAX_POSTER_PIXELS", 5):
        try:
            poster_response(service, movie)
        except ValueError as error:
            assert "pixel limit" in str(error)
        else:
            raise AssertionError("oversized poster dimensions were accepted")


def test_poster_endpoint_uses_request_catalog_service(tmp_path: Path):
    service = CatalogService(tmp_path / "posters.json")
    poster = tmp_path / "cover.png"
    Image.new("RGB", (2, 3), "navy").save(poster)
    movie = service.add(Movie(title="Poster", picture=poster.name))
    state = CatalogWebState(service.path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state))
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        with urlopen(f"http://127.0.0.1:{server.server_port}/poster/{movie.number}") as response:
            assert response.status == 200
            assert response.headers["Content-Type"] == "image/png"
            assert response.read() == poster.read_bytes()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_read_only_api_reports_catalog_and_statistics(tmp_path: Path):
    path = tmp_path / "movies.json"
    definitions = [{"tag": "Review", "field_type": "ftList", "list_values": ["Great", "OK"]}]
    catalog = Catalog(
        [
            Movie(number=1, title="First", rating=8.5, director="Scott", category="Drama"),
            Movie(number=2, title="Second", rating=8.5, director="Scott", country="Spain"),
            Movie(number=3, title="Third", rating=5, director="Jones", category="Drama"),
        ],
        metadata={"native": {"owner": "Café", "custom_fields": definitions, "mail": "private"}},
    )
    save(catalog, path)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(CatalogWebState(path))) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/api/v1"
        try:
            with urlopen(f"{base}/catalog", timeout=5) as response:
                assert response.headers.get_content_type() == "application/json"
                assert response.headers["Cache-Control"] == "no-store"
                assert json.load(response) == {
                    "movie_count": 3,
                    "owner": "Café",
                    "description": "",
                    "custom_fields": definitions,
                }
            with urlopen(f"{base}/stats", timeout=5) as response:
                stats = json.load(response)
            assert stats["movies"] == 3
            assert stats["average_rating"] == (8.5 + 8.5 + 5) / 3
            assert stats["top_directors"] == [
                {"name": "Scott", "count": 2},
                {"name": "Jones", "count": 1},
            ]
            assert stats["top_genres"] == [{"name": "Drama", "count": 2}]
            assert stats["top_countries"] == [{"name": "Spain", "count": 1}]
            assert stats["rating_distribution"] == [
                {"rating": 5, "count": 1},
                {"rating": 8.5, "count": 2},
            ]
            save(Catalog(), path)
            with urlopen(f"{base}/stats", timeout=5) as response:
                assert json.load(response)["average_rating"] is None
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_movie_api_lists_details_and_bounded_posters(tmp_path: Path):
    service = _service(tmp_path)
    poster = io.BytesIO()
    Image.new("RGB", (2, 3), "navy").save(poster, format="PNG")
    data = poster.getvalue()
    encoded = base64.b64encode(data).decode("ascii")
    movie = service.add(
        Movie(
            title="Moons",
            checked=True,
            extras={
                "Review": "Great",
                "native_picture_base64": encoded,
                "native_supplementary_records": [{"title": "Bonus", "picture_base64": encoded}],
            },
        )
    )
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), handler_for(CatalogWebState(service.path))
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/api/v1/movies"
        try:
            with urlopen(f"{base.removesuffix('/movies')}/openapi.json", timeout=5) as response:
                assert response.headers.get_content_type() == "application/json"
                specification = json.load(response)
            assert specification["openapi"] == "3.0.3"
            assert set(specification["paths"]) == {
                "/api/v1/openapi.json",
                "/api/v1/catalog",
                "/api/v1/stats",
                "/api/v1/movies",
                "/api/v1/import",
                "/api/v1/import/apply",
                "/api/v1/export/{format}",
                "/api/v1/backup",
                "/api/v1/backups",
                "/api/v1/restore/{name}",
                "/api/v1/duplicates",
                "/api/v1/movies/bulk",
                "/api/v1/movies/{number}",
                "/api/v1/movies/{number}/picture",
            }
            schemas = specification["components"]["schemas"]
            movie_query = specification["paths"]["/api/v1/movies"]["get"]["parameters"]
            assert {"field", "whole_field", "reverse"} <= {item["name"] for item in movie_query}
            with urlopen(f"{base}?q=moon&field=title&whole_field=1", timeout=5) as response:
                assert [row["title"] for row in json.load(response)["movies"]] == ["Moon"]
            with urlopen(
                f"{base}?q=moon&field=title&whole_field=1&reverse=1", timeout=5
            ) as response:
                assert [row["title"] for row in json.load(response)["movies"]] == [
                    "Alien <script>",
                    "Moons",
                ]
            web_base = base.removesuffix("/api/v1/movies")
            with urlopen(f"{web_base}/statistics?q=moon&field=title", timeout=5) as response:
                assert response.headers.get_content_type() == "text/html"
                assert "<h1>Catalog statistics</h1>" in response.read().decode()
            with pytest.raises(HTTPError) as invalid:
                urlopen(f"{web_base}/?field=extras", timeout=5)
            with invalid.value as response:
                assert response.code == 400
            with urlopen(
                f"{base}?q=moon&view=Checked&sort=title&desc=1&size=25", timeout=5
            ) as response:
                listing = json.load(response)
            assert (listing["page"], listing["size"], listing["total"]) == (1, 25, 2)
            assert [row["title"] for row in listing["movies"]] == ["Moons", "Moon"]
            assert all("extras" not in row for row in listing["movies"])
            assert set(listing) == set(schemas["MoviePage"]["required"])
            assert set(listing["movies"][0]) == set(schemas["Movie"]["required"])
            with urlopen(f"{base}?page=2&size=25", timeout=5) as response:
                assert json.load(response)["movies"] == []
            with urlopen(f"{base}/{movie.number}", timeout=5) as response:
                detail = json.load(response)
            assert set(detail) == set(schemas["MovieDetail"]["required"])
            assert detail["extras"] == {
                "Review": "Great",
                "native_supplementary_records": [{"title": "Bonus"}],
            }
            assert detail["picture_info"] == {
                "embedded": True,
                "url": f"/api/v1/movies/{movie.number}/picture",
            }
            with urlopen(f"{base}/{movie.number}/picture", timeout=5) as response:
                assert response.headers.get_content_type() == "image/png"
                assert response.read() == data
            for suffix, expected in (
                ("?size=999", 400),
                ("?field=extras", 400),
                ("?reverse=yes", 400),
                ("/999", 404),
                ("/1/picture", 404),
            ):
                with pytest.raises(HTTPError) as error:
                    urlopen(f"{base}{suffix}", timeout=5)
                with error.value as response:
                    assert response.code == expected
                    assert json.load(response)["error"]
            with (
                patch("amc.web.MAX_POSTER_BYTES", 1),
                patch("amc.web.PictureAccess.source") as resolve_poster,
                pytest.raises(HTTPError) as error,
            ):
                urlopen(f"{base}/{movie.number}/picture", timeout=5)
            with error.value as response:
                assert response.code == 422
            resolve_poster.assert_not_called()
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_web_entry_point_defaults_to_requested_public_address():
    with patch("amc.web.run") as run:
        main(["movies.json"])

    run.assert_called_once_with(Path("movies.json"), host=HOST, port=PORT)
    assert (HOST, PORT) == ("0.0.0.0", 6910)


def test_web_module_does_not_import_tk_desktop_adapter():
    source = Path("src/amc/web.py").read_text(encoding="utf-8")
    assert "from .gui" not in source
    assert "tkinter" not in source


def test_web_state_reloads_external_catalog_changes(tmp_path: Path):
    service = _service(tmp_path)
    state = CatalogWebState(service.path)
    external = CatalogService(service.path)
    external.add(Movie(title="Arrival"))

    current = state.current()

    assert [movie.display_title() for movie in current.catalog] == [
        "Alien <script>",
        "Moon",
        "Arrival",
    ]
    assert state.reload_error is None


def test_web_state_retains_last_valid_snapshot_after_bad_external_write(
    tmp_path: Path,
):
    service = _service(tmp_path)
    state = CatalogWebState(service.path)
    original = service.path.stat()
    service.path.write_text("not json", encoding="utf-8")
    os.utime(service.path, ns=(original.st_atime_ns, original.st_mtime_ns))

    current = state.current()
    page = render_catalog(current, reload_error=state.reload_error)

    assert len(current.catalog) == 2
    assert state.reload_error
    assert "Catalog reload failed; showing the last valid snapshot" in page
