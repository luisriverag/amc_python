"""Desktop navigation, preferences and command shortcuts."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_desktop_controls(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First", year=1990), Movie(title="Second", year=2020)])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(color_scheme="dark")
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.locator(".theme-setting select").select_option("Light", force=True)
        page.goto(base + "/?group=Year")
        assert page.locator("html").get_attribute("data-theme") == "light"
        page.locator(".side-toggle").click()
        assert not page.locator("#catalog-tools").is_visible()
        page.locator(".side-toggle").click()
        page.locator(".group-browser input").fill("1990")
        assert page.locator(".group-browser button").count() == 1
        page.locator(".command-bar>button", has_text="Quick Commands").click()
        dialog = page.locator(".quick-options")
        dialog.locator("select").select_option("path:/manage/backup")
        dialog.get_by_text("Add", exact=True).click()
        dialog.get_by_text("Close", exact=True).click()
        page.reload()
        assert page.locator(".quick-strip button").is_visible()
        page.keyboard.press("Alt+1")
        page.wait_for_url("**/manage/backup*")
        page.context.clear_cookies()
        page.goto(base + "/")
        assert not page.locator(".quick-strip button").count()
        assert not errors
        browser.close()
