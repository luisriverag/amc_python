"""Desktop commands respect the current role, selection and catalog filters."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_catalog_window_paging_and_commands(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {n:02d}") for n in range(1, 28)])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/?q=Film&size=25")
        page.keyboard.press("F10")
        assert page.locator(".command-bar summary:focus").inner_text() == "File"
        page.locator("#movie-25").press("Shift+F10")
        page.wait_for_selector(".movie-popup button:focus")
        page.keyboard.press("Escape")
        page.locator("#movie-25").press("ArrowDown")
        page.wait_for_selector("#movie-26:focus")
        assert "q=Film" in page.url
        page.keyboard.press("ArrowUp")
        page.wait_for_selector("#movie-25:focus")
        assert "Film 25" in page.locator(".current-record").inner_text()
        jump = page.locator(".catalog-pager input")
        jump.fill("2")
        jump.press("Enter")
        page.wait_for_selector("#movie-26")
        page.locator(".catalog-pager [title='First page']").click()
        page.wait_for_selector("#movie-1")
        page.set_viewport_size({"width": 360, "height": 740})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_scan_automatic_review(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    (tmp_path / "Companion.mkv").write_bytes(b"fixture")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/media")
        page.locator("select[name=extraction]").select_option("skip")
        page.get_by_role("button", name="Preview media import").click()
        page.wait_for_selector(".scan-controls")
        page.wait_for_selector("#import-review-form")
        assert "Companion" in page.locator("#import-review-form").inner_text()
        assert len(CatalogService(service.path).catalog) == 1
        browser.close()
