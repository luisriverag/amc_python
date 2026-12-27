"""Optional Chromium checks for scrolling and resizing catalog tables."""

import shutil
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.web import CatalogWebState, handler_for
from amc.web_edit import EditorAuth


@pytest.fixture
def catalog_browser(tmp_path):
    if not shutil.which("chromium"):
        pytest.skip("requires system Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="An example movie"))
    state = CatalogWebState(service.path, auth=EditorAuth("test-editor-secret"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with playwright.sync_playwright() as driver:
                browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
                yield browser, f"http://127.0.0.1:{server.server_port}"
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_editor_actions_remain_visible_in_wide_tables(catalog_browser):
    browser, base = catalog_browser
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


def test_column_resizing_and_saved_preferences(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(4000)
    page.goto(base + "/?columns=year,title&widths=year:100,title:320&q=example")
    handles = page.locator(".column-resize")
    year = handles.first
    field = page.locator(".catalog-filters input[name=widths]")
    assert handles.count() == 2
    assert year.get_attribute("aria-valuenow") == "100"
    year.press("ArrowRight")
    assert field.input_value() == "year:110,title:320"
    box = year.bounding_box()
    x, y = box["x"] + 6, box["y"] + 5
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 45, y)
    page.mouse.up()
    assert field.input_value() == "year:155,title:320"
    assert year.locator("..").bounding_box()["width"] == pytest.approx(155, abs=1)
    page.locator(".table-scroll thead a").first.click()
    assert field.input_value() == "year:155,title:320"
    assert page.locator(".catalog-filters input[name=q]").input_value() == "example"
    year.press("Home")
    assert year.get_attribute("aria-valuenow") == "48"
    year.press("End")
    assert year.get_attribute("aria-valuenow") == "800"
    page.reload()
    page.locator("#catalog-menu a[href^='/preferences']").click()
    assert page.locator("input[name=widths]").input_value() == "year:800,title:320"
    page.locator("button[name=save][value='1']").click()
    page.wait_for_url(base + "/")
    assert field.input_value() == "year:800,title:320"
