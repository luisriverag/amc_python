"""Desktop-style selection, menu navigation and local file controls."""

import shutil

import pytest
from test_access_table import web_server
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.model import Movie


def editor_page(browser, base):
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    return page


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_catalog_selection_and_menus(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(
                title=f"Film {i:02}",
                year=1990 if i <= 26 else 2000,
                checked=i % 2 == 0,
                category="Drama, Comedy",
            )
            for i in range(1, 29)
        ]
    )
    with (
        web_server(service.path, scripts_dir=tmp_path) as (_, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = editor_page(browser, base)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + "/?group=Year&size=25")
        count = page.locator("#batch-count")
        page.locator(".choose-group").first.click()
        assert count.inner_text() == "26 selected"
        page.locator("#clear-selection").click()
        page.locator("#selection-by").select_option("checked")
        assert count.inner_text() == "14 selected"
        page.locator("#selection-by").select_option("unchecked")
        assert count.inner_text() == "28 selected"
        page.locator("#clear-selection").click()
        page.locator("input[name=select_2]").click()
        page.locator("input[name=select_5]").click(modifiers=["Shift"])
        assert count.inner_text() == "4 selected"
        bar = page.locator(".command-bar")
        assert bar.locator("summary").all_text_contents() == [
            "File",
            "Edit",
            "Movie",
            "Get information",
            "Picture",
            "Tools",
            "View",
            "Help",
        ]
        bar.locator("summary").first.press("ArrowDown")
        page.keyboard.press("ArrowRight")
        assert bar.locator("details[open] summary").inner_text() == "Edit"
        page.keyboard.press("Escape")
        bar.locator("summary", has_text="View").click()
        bar.get_by_text("Grid Settings", exact=True).click()
        page.get_by_label("Grid font").select_option("monospace")
        page.get_by_label("Text size").select_option("20px")
        page.reload()
        cell = page.locator("tbody td").first
        assert cell.evaluate("el=>getComputedStyle(el).fontSize") == "20px"
        assert cell.evaluate("el=>getComputedStyle(el).fontFamily") == "monospace"
        for layout in ("layout=Posters", "group_closed=1"):
            page.goto(base + "/?group=Category&size=100&" + layout)
            groups = page.locator(".choose-group")
            assert groups.count() == 2
            groups.first.click()
            groups.last.click()
            assert count.inner_text() == "28 selected"
            page.locator("#clear-selection").click()
        assert not errors
        browser.close()


def test_title_fields_and_list_files(catalog_browser):
    browser, base = catalog_browser
    page = editor_page(browser, base)
    page.goto(base + "/preferences")
    template = page.locator("[name=title_template]")
    template.fill("[OriginalTitle] - ")
    template.press("End")
    page.locator("#insert-title-field").select_option("Year")
    assert template.input_value() == "[OriginalTitle] - [Year]"
    assert page.locator("[name=title_show]").input_value() == "template"
    page.goto(base + "/manage/name-rules")
    data = b"old=new\n"
    page.locator(".text-files input[type=file]").set_input_files(
        dict(name="rules.txt", mimeType="text/plain", buffer=data)
    )
    page.wait_for_function(
        "() => document.querySelector('textarea[name=rules]').value === 'old=new\\n'"
    )
    with page.expect_download() as save:
        page.locator(".text-files").get_by_text("Save List As").click()
    assert save.value.path().read_bytes() == data
    page.goto(base + "/about")
    assert "Component versions" in page.content()


def test_subset_limits_and_properties_copy(tmp_path):
    import html
    import json
    import re

    from test_web_editor import editor_server, login

    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Café {i}", checked=i == 1) for i in range(1, 253)])
    before = service.path.read_bytes()
    with editor_server(service) as request:
        assert b" data-subsets='" not in request("/")[2]
        cookie, csrf = login(request)
        page = request("/?size=25", cookie=cookie)[2].decode()
        match = re.search("data-subsets='([^']*)'", page)
        assert match and json.loads(html.unescape(match[1])) == {"checked": [1]}
        assert b"name='encoding'" in request("/manage/properties", cookie=cookie)[2]
        status, _, data = request(
            "/manage/export",
            cookie=cookie,
            form={"csrf": csrf, "scope": "All", "format": "xml", "encoding": "cp1252"},
        )
        assert status == 200 and b"Caf\xe9 252" in data
        assert service.path.read_bytes() == before
