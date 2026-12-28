"""Small table edits use the same permissions and validation as the movie form."""

import json
import shutil

import pytest
from test_access_table import READER, sign_in, web_server

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.web_edit import movie_revision


@pytest.fixture
def service(tmp_path):
    catalog = CatalogService(tmp_path / "films.json")
    catalog.add(Movie(title="Film one", year=1990, comments="x" * 250))
    catalog.add(Movie(title="Film two", year=1991))
    return catalog


def test_inline_edit_respects_permissions_validation_and_revision(service):
    before = service.path.read_bytes()
    with web_server(service.path, private=True) as (state, request):
        editor = sign_in(request)
        reader = sign_in(request, READER)
        query = "/?columns=title,year,borrower,comments"
        assert b"data-cell=" not in request(query, cookie=reader)[2]
        page = request(query, cookie=editor)[2]
        assert b"data-cell='year' data-value='1990'" in page
        assert b"data-cell='borrower'" not in page
        assert page.count(b"data-cell='comments'") == 1
        revision = movie_revision(service.catalog.get(1))

        def post(cookie, year, csrf=None):
            return request(
                "/edit/1",
                cookie=cookie,
                form={
                    "csrf": csrf or state.auth.csrf(cookie.partition("=")[2]),
                    "revision": revision,
                    "year": year,
                },
                X_AMC_Inline="1",
            )

        assert post(reader, "2019")[0] == 403
        assert post(editor, "2019", "bad")[0] == 403
        assert post(editor, "oops")[0] == 422
        assert service.path.read_bytes() == before
        status, _, body = post(editor, "2019")
        assert status == 200 and json.loads(body) == {
            "saved": True,
            "revision": movie_revision(load(service.path).get(1)),
        }
        saved = service.path.read_bytes()
        status, _, body = post(editor, "2020")
        assert status == 422 and b"This movie changed after the form was opened" in body
        assert saved == service.path.read_bytes()
        changed = load(service.path).get(1)
        assert changed.year == 2019 and changed.comments == "x" * 250


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_inline_keyboard_and_gallery(service):
    playwright = pytest.importorskip("playwright.sync_api")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(base + "/?layout=Posters")
        size = page.locator("#poster-size")
        width = page.locator(".poster-grid .card").first.evaluate("el => el.offsetWidth")
        size.press("End")
        assert page.locator(".poster-grid .card").first.evaluate("el => el.offsetWidth") > width
        page.reload()
        assert size.input_value() == "336"
        page.get_by_role("button", name="Reset size").click()
        assert not page.locator(".poster-grid.adjusted").count()
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/?columns=title,year&q=Film")
        page.locator("[name=select_1]").check()
        page.locator("#movie-1").press("Shift+F2")
        editing = page.locator(".cell-form input")
        assert editing.input_value() == "Film one"
        editing.fill("Cancelled")
        editing.press("Escape")
        page.locator("[data-cell=year] .edit-cell").first.click()
        editing.fill("invalid")
        editing.press("Enter")
        page.locator(".cell-form [role=alert]").wait_for()
        assert editing.input_value() == "invalid" and load(service.path).get(1).year == 1990
        editing.fill("2024")
        with page.expect_navigation():
            editing.press("Control+s")
        assert "q=Film" in page.url
        assert load(service.path).get(1).year == 2024
        assert page.locator("#movie-1").inner_text() == "Film one"
        assert page.locator("[name=select_1]").is_checked()
        # A change made outside this tab must still invalidate the selection.
        external = CatalogService(service.path)
        movie = external.catalog.get(1)
        movie.year = 2025
        external.replace(1, movie)
        page.reload()
        assert not page.locator("[name=select_1]").is_checked()
        browser.close()
