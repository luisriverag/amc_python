"""Saved filters stay within a catalog, tab and sign-in."""

import re
import shutil
from urllib.parse import parse_qs, urlsplit

import pytest
from test_access_table import sign_in, web_server

from amc.application import CatalogService
from amc.model import Movie


def test_filter_scope_is_private_to_the_catalog_and_login(tmp_path):
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(title="Heat"))

    def scope(request, cookie=""):
        page = request("/", cookie=cookie, Accept_Language="es")[2]
        assert b"Nombre del filtro" in page
        return re.search(rb"id='saved-filters' data-scope='([a-f0-9]{64})'", page)[1]

    with web_server(service.path) as (_, request):
        anonymous = scope(request)
        cookie = sign_in(request)
        first = scope(request, cookie)
        assert first != anonymous and first == scope(request, cookie)
        assert scope(request, sign_in(request)) != first
    with web_server(service.path) as (_, request):
        assert scope(request) != anonymous


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_saved_filters_and_recent_searches_in_a_tab(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(title="Heat", checked=True, year=1995))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(viewport={"width": 360, "height": 780})
        page = context.new_page()
        page.set_default_timeout(4000)
        page.goto(base + "/?q=Heat&view=Checked&expression=%5BYear%5D%20%3D%201995&secret=omit")
        panel = page.locator("#saved-filters")
        panel.locator("summary").click()
        name = panel.locator("#save-filter input")
        for _ in range(2):
            name.fill("<Heat>")
            name.press("Enter")
        assert panel.locator("#filter-list option").all_text_contents() == ["<Heat>"]
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth")
        data = page.evaluate("sessionStorage.getItem('amc-saved-filters')")
        assert "omit" not in data and "secret" not in data
        other = page.context.new_page()
        other.goto(base)
        assert other.locator("#filter-list option").count() == 0
        other.close()
        page.goto(base + "/?layout=Posters")
        panel.locator("summary").click()
        with page.expect_navigation():
            panel.locator("#load-filter").click()
        params = parse_qs(urlsplit(page.url).query)
        assert params["q"] == ["Heat"] and params["expression"] == ["[Year] = 1995"]
        assert params["view"] == ["Checked"] and params["layout"] == ["Posters"]
        search = page.locator(".catalog-search [name=q]")
        search.fill("New search")
        with page.expect_navigation():
            search.press("Enter")
        panel.locator("summary").click()
        assert panel.locator("#search-list option").all_text_contents() == ["New search"]
        panel.locator("#clear-searches").click()
        assert not panel.locator("#search-list option").count()
        page.reload()
        panel.locator("summary").click()
        assert not panel.locator("#search-list option").count()
        assert panel.locator("#filter-list option").count() == 1
        page.once("dialog", lambda dialog: dialog.accept())
        panel.locator("#clear-saved").click()
        assert page.evaluate("sessionStorage.getItem('amc-saved-filters')") is None
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        panel.locator("summary").click()
        name.fill("Private filter")
        name.press("Enter")
        data = page.evaluate("sessionStorage.getItem('amc-saved-filters')")
        assert "Private filter" in data and "test-editor-secret" not in data
        assert page.locator("form[action='/logout'] input[name=csrf]").input_value() not in data
        with page.expect_navigation():
            page.locator("form[action='/logout']").evaluate("form => form.requestSubmit()")
        assert page.evaluate("sessionStorage.getItem('amc-saved-filters')") is None
        browser.close()
