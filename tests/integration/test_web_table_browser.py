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


def test_reorder_grouped_columns_with_pointer_and_keyboard(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.set_default_timeout(5000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/?columns=year,title,number&widths=year:120,title:300&sort=title&group=Year")
    headers = page.locator(".table-scroll thead th:has(.column-resize)")
    title = page.locator(".column-resize[data-column=title]")
    order = page.locator(".catalog-filters input[name=order]")
    headers.nth(1).locator("a").drag_to(headers.nth(0))
    assert order.input_value() == "title,year,number"
    assert headers.nth(0).get_attribute("aria-sort") == "ascending"
    assert page.locator(".table-scroll thead th").first.inner_text() == "Actions"
    assert headers.count() == 3
    assert page.locator(".table-scroll tbody tr.group-row th").get_attribute("colspan") == "4"
    assert (
        "An example movie" in page.locator(".table-scroll tbody td:nth-child(2)").first.inner_text()
    )
    assert page.locator(".column-moving,.column-before,.column-after").count() == 0
    title.press("Alt+ArrowRight")
    title.press("Alt+ArrowRight")
    assert order.input_value() == "year,number,title"
    assert title.evaluate("e => e === document.activeElement")
    title.press("ArrowRight")
    assert headers.nth(2).bounding_box()["width"] == pytest.approx(310, abs=1)
    headers.nth(2).locator("a").click()
    assert headers.nth(2).get_attribute("aria-sort") == "descending"
    assert order.input_value() == "year,number,title"
    page.locator("#catalog-menu a[href^='/preferences']").click()
    assert page.locator("input[name=order]").input_value() == "year,number,title"
    page.locator("button[name=save][value='1']").click()
    page.wait_for_url(base + "/")
    assert order.input_value() == "year,number,title"
    assert headers.nth(2).bounding_box()["width"] == pytest.approx(310, abs=1)


def test_column_picker_search_keeps_hidden_selections(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.goto(base + "/?columns=year,title")
    page.locator(".catalog-filters > .catalog-more-filters > summary").click()
    page.locator("details:has(>fieldset[data-column-search]) > summary").click()
    chooser = page.locator("[data-column-search]")
    search = chooser.get_by_role("searchbox")
    search.fill("producer")
    producer = chooser.locator("input[value=producer]")
    assert producer.is_visible()
    assert not chooser.locator("input[value=year]").is_visible()
    producer.check()
    search.fill("unmatched")
    assert chooser.locator("output").inner_text().startswith("0 / ")
    search.clear()
    assert chooser.locator("input[value=year]").is_checked()
    page.locator(".catalog-filters").get_by_text("Apply filters", exact=True).click()
    assert page.locator(".catalog-filters input[name=order]").input_value() == "year,title,producer"


def test_fit_columns_to_content(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.goto(base + "/?columns=year,title&widths=year:800,title:800")
    page.locator(".column-resize[data-column=year]").dblclick()
    widths = page.locator("input[name=widths]")
    assert "year:800" not in widths.input_value()
    assert "title:800" in widths.input_value()
    page.locator(".command-bar summary", has_text="View").click()
    page.locator(".command-bar details[open] button", has_text="Fit Columns").click()
    assert "title:800" not in widths.input_value()
    fitted = widths.input_value()
    page.reload()
    assert widths.input_value() == fitted
