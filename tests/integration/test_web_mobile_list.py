"""Small-screen list preserves the catalog's editing and navigation controls."""

import shutil

import pytest
from test_access_table import EDITOR, web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.fixture
def phone(tmp_path):
    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "Collection.json")
    service.add_many(
        [
            Movie(title="A long title " * 4, director="Billy Wilder", year=2001, category="Comedy"),
            Movie(title="Next", category="Drama"),
        ]
    )
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 800}, has_touch=True)
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", errors.append)
        yield page, base
        browser.close()
        assert not errors


def test_phone_list_switch_preserves_editing_and_table_widths(phone):
    page, base = phone
    page.goto(base + "/login")
    page.locator("[name=secret]").fill(EDITOR)
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    toggle = page.get_by_role("button", name="Mobile list")
    assert toggle.get_attribute("aria-pressed") == "true"
    assert not page.locator("#selection-tools").is_visible()
    assert not page.locator(".selection-panel>details>summary").is_visible()
    assert page.locator("#movie-1").bounding_box()["y"] < 510
    page.locator(".compact-filters").tap()
    assert page.locator(".layout-switch").is_visible()
    page.locator(".compact-filters").tap()
    assert page.locator("#movie-1").bounding_box()["width"] > 140
    page.locator("[name=select_1]").tap()
    assert page.locator(".selection-panel>details>summary").is_visible()
    page.locator(".row-actions summary").first.tap()
    assert page.locator(".row-actions [name=borrower]").first.is_visible()
    table = page.locator(".table-scroll")
    assert table.evaluate("el=>el.scrollWidth===el.clientWidth")
    page.set_viewport_size({"width": 1200, "height": 800})
    assert not toggle.is_visible() and table.locator("thead").is_visible()
    assert page.locator("[name=select_1]").is_checked()
    page.set_viewport_size({"width": 320, "height": 700})
    page.evaluate("""localStorage.setItem("amc-ui-accessibility",JSON.stringify({scale:"150"}))""")
    page.goto(base + "/?columns=year,title&widths=title:580")
    assert toggle.get_attribute("aria-pressed") == "true"
    assert table.evaluate("el=>el.scrollWidth===el.clientWidth")
    table.locator(".edit-cell").first.tap()
    assert table.locator(".cell-form input").is_visible()
    toggle.tap()
    assert table.evaluate("el=>el.scrollWidth>el.clientWidth")
    assert table.locator(".cell-form input").is_visible()
    page.locator(".cell-form input").press("Escape")
    page.reload()
    assert toggle.get_attribute("aria-pressed") == "false"
    toggle.tap()
    page.reload()
    assert toggle.get_attribute("aria-pressed") == "true"


def test_reader_phone_list_in_groups(phone):
    page, base = phone
    page.set_extra_http_headers({"Accept-Language": "es"})
    page.goto(base + "/?group=Category")
    assert page.get_by_role("button", name="Lista móvil").get_attribute("aria-pressed") == "true"
    assert not page.locator(".row-actions").count()
    page.locator(".group-toggle").first.tap()
    assert page.locator("a[id^=movie-]:visible").count() == 1
    page.locator(".group-toggle").first.tap()
    assert page.locator("a[id^=movie-]:visible").count() == 2
    page.locator("#movie-1").tap()
    page.wait_for_url(base + "/movie/1?**")
