"""Optional Chromium checks for editor actions in overflowing catalog tables."""

import shutil
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.web import CatalogWebState, handler_for
from amc.web_edit import EditorAuth


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_editor_actions_remain_visible_in_wide_tables(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="An example movie"))
    state = CatalogWebState(service.path, auth=EditorAuth("test-editor-secret"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with playwright.sync_playwright() as driver:
                check_table(driver, f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join(timeout=5)


def check_table(driver, base):
    browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    for width in (360, 1280):
        page.set_viewport_size({"width": width, "height": 780})
        columns = "poster,number,title,year,director,actors,country,category,comments,languages,subtitles,description,producer,borrower,writer,composer"
        page.goto(base + ("/?columns=" + columns if width > 650 else "/"))
        if width <= 650:
            page.locator("#menu-toggle").click()
        assert page.locator("#catalog-menu a[href^='/manage']").is_visible()
        scroller = page.locator(".table-scroll")
        assert scroller.evaluate("e => e.scrollWidth > e.clientWidth")
        for selector in ("a[href^='/edit/1']", ".row-actions summary"):
            link = page.locator(selector).first
            bounds = link.bounding_box()
            assert bounds["x"] + bounds["width"] <= width
        page.locator(".row-actions summary").first.click()
        assert page.locator(".row-actions button").first.is_visible()
        assert scroller.evaluate("e => e.scrollLeft") == 0
    browser.close()
