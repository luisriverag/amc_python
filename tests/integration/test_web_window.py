"""Desktop commands respect the current role, selection and catalog filters."""

import shutil

import pytest
from test_access_table import web_server
from test_web_table_browser import catalog_browser as catalog_browser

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


def test_docked_catalog_and_custom_toolbar(catalog_browser, tmp_path):
    browser, base = catalog_browser
    CatalogService(tmp_path / "movies.json").add_many(
        [
            Movie(title=f"Film {n}", actors=f"Actor {n}", languages=f"Language {n}")
            for n in range(2, 36)
        ]
    )
    page = browser.new_page(viewport={"width": 1366, "height": 800})
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/?layout=Details&preview=2")
    panel = page.locator("#catalog-preview")
    panel.get_by_role("button", name="Media details").click()
    assert "Language 2" in panel.inner_text()
    page.locator("#movie-3").click()
    page.wait_for_selector("#catalog-preview[data-number='3']")
    assert "Language 3" in panel.inner_text()
    panel.get_by_role("button", name="Cast and crew").click()
    assert "Actor 3" in panel.inner_text()
    page.locator("[name=q]").press("F6")
    page.wait_for_selector("#movie-3:focus")
    page.keyboard.press("F6")
    page.wait_for_selector("#catalog-preview:focus")
    page.keyboard.press("Shift+F6")
    page.keyboard.press("PageDown")
    assert page.evaluate("document.activeElement.id.split('-')[1] > 4")
    page.locator("#movie-35").click()
    page.wait_for_selector("#catalog-preview[data-number='35']")
    assert page.locator(".table-scroll").evaluate("el => el.scrollTop > 0")
    assert page.evaluate("window.scrollY") == 0
    workspace = page.get_by_role("button", name="Workspace", exact=True)
    workspace.click()
    custom = page.locator(".toolbar-settings")
    custom.locator("summary").click()
    custom.get_by_label("Movie URL and files", exact=True).uncheck()
    custom.get_by_label("Download picture", exact=True).check()
    custom.get_by_label("Move up Edit", exact=True).click()
    page.keyboard.press("Escape")
    page.reload()
    strip = page.locator(".movie-strip")
    assert not strip.locator("[data-tool=links]").is_visible()
    assert strip.locator("[data-tool=download]").is_visible()
    keys = strip.locator("[data-tool]").evaluate_all("nodes => nodes.map(n => n.dataset.tool)")
    assert keys.index("edit") < keys.index("select")
    workspace.click()
    page.get_by_label("Scroll movie list separately").uncheck()
    assert page.locator(".table-scroll").evaluate("el => el.scrollHeight == el.clientHeight")
    page.get_by_role("button", name="Reset catalog layout").click()
    page.keyboard.press("Escape")
    assert strip.locator("[data-tool=links]").is_visible()
    assert not strip.locator("[data-tool=download]").is_visible()
    assert not errors
