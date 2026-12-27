"""Movie editor sections, validation and keyboard operation with and without JS."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
@pytest.mark.parametrize("enhanced", [True, False])
def test_movie_editor_sections_and_recovery(tmp_path, enhanced):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(
            java_script_enabled=enhanced, viewport={"width": 360, "height": 780}
        )
        page.set_default_timeout(5000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/new")
        page.locator("[name=number]").fill("14")
        page.locator("[name=title]").fill("New movie")
        year = page.locator("[name=year]")
        comments = page.locator("[name=comments]")
        if enhanced:
            tabs = page.get_by_role("tab")
            assert tabs.count() == 5 and not year.is_visible()
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            tabs.first.press("ArrowRight")
            assert year.is_visible() and tabs.nth(1).get_attribute("aria-selected") == "true"
            tabs.nth(1).press("End")
            assert page.locator("[name=file_size]").is_visible()
            page.locator("#field-finder").select_option(label="Year")
            page.locator("#field-go").click()
            assert page.locator("[name=year]:focus").count()
        else:
            assert year.is_visible() and comments.is_visible()
        year.fill("oops")
        if enhanced:
            page.get_by_role("tab", name="Description").click()
        comments.fill("Retained draft")
        with page.expect_response(lambda r: r.request.method == "POST") as response:
            if enhanced:
                comments.press("Control+s")
            else:
                page.locator(".editor-footer button").click()
        assert response.value.status == 422
        page.locator("#movie-error").wait_for()
        assert page.locator("[name=number]").input_value() == "14"
        assert comments.input_value() == "Retained draft"
        if enhanced:
            assert page.locator("[name=year][aria-invalid=true]:focus").count()
        year.fill("1999")
        page.locator(".editor-actions button:not([type=button])").click()
        page.wait_for_url(base + "/edit/14")
        saved = load(service.path).get(14)
        assert (saved.title, saved.year, saved.comments) == ("New movie", 1999, "Retained draft")
        browser.close()
