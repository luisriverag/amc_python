"""Desktop-style source history, search and workspace features."""

import shutil
from dataclasses import replace

import pytest
from test_access_table import EDITOR, web_server
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie


def test_script_sources_require_editor_and_record_last_field_change(tmp_path):
    service = CatalogService(tmp_path / "demo.json")
    service.add_many([Movie(title="First"), Movie(title="Second")])
    address = "/manage/script-sources"
    with editor_server(service) as request:
        assert request(address)[0] != 200
        cookie, csrf = login(request)
        page = request(address, cookie=cookie)[2]
        form = {"csrf": csrf, "catalog_revision": field(page, "catalog_revision")}
        assert request(address, cookie=cookie, form=form)[0] == 422
        assert request(address, cookie=cookie, form={**form, "enable": "1"})[0] == 303
    service = CatalogService(service.path)
    service.apply_script_movies(
        [replace(m, director="Crew") for m in service.catalog],
        script_name="<sample>.ifs",
        source_hash="a" * 64,
    )
    service.replace(1, replace(service.catalog.get(1), director="Changed"))
    with editor_server(service) as request:
        cookie, _ = login(request)
        page = request(address + "?numbers=1&find=sample", cookie=cookie)[2]
        assert b"&lt;sample&gt;.ifs" in page and b"<sample>" not in page
        assert b"director" in page and b"Edited" in page and b"a" * 64 in page
        assert b"Second" not in page
        assert b"Applied" in request(address + "?numbers=2", cookie=cookie)[2]


@pytest.fixture
def workspace(tmp_path):
    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "Collection.json")
    service.add(Movie(title="Heat"))
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "sample.ifs").write_text("begin end.", encoding="utf-8")
    with (
        web_server(service.path, scripts_dir=scripts) as (_, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", errors.append)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill(EDITOR)
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        yield page, base
        browser.close()
        assert not errors


@pytest.mark.parametrize("path", ["/manage/template", "/manage/scripts/edit?script=sample.ifs"])
def test_source_search_and_navigation_guard(workspace, path):
    page, base = workspace
    page.emulate_media(color_scheme="dark")
    page.goto(base + path)
    editor = page.locator(".source-box textarea")
    assert page.locator("html").get_attribute("data-theme") == "dark"
    assert editor.evaluate("e=>getComputedStyle(e).color") == "rgba(0, 0, 0, 0)"
    page.get_by_label("Syntax colors").uncheck()
    assert editor.evaluate("e=>getComputedStyle(e).color") != "rgba(0, 0, 0, 0)"
    page.get_by_label("Syntax colors").check()
    editor.fill("one. Foo. foo. other")
    editor.press("Control+f")
    find = page.locator(".source-find input[type=search]")
    find.fill("foo.")
    find.press("Enter")
    assert editor.evaluate("e=>e.selectionStart") == 5
    editor.press("F3")
    assert editor.evaluate("e=>e.selectionStart") == 10
    editor.press("Shift+F3")
    assert editor.evaluate("e=>e.selectionStart") == 5
    page.get_by_label("Match case").check()
    page.get_by_role("button", name="Find Next").click()
    assert page.locator(".source-find output").inner_text() == "1 / 1"
    if path.startswith("/manage/scripts"):
        page.get_by_role("button", name="Validate and save").click()
    else:
        page.locator("button[value=preview]").click()
    assert editor.input_value() == "one. Foo. foo. other"
    assert page.locator(".source-find strong").is_visible()
    editor.press("End")
    with page.expect_event("dialog") as prompted:
        page.once("dialog", lambda d: d.dismiss())
        page.locator(".app-name a").click(no_wait_after=True)
    assert prompted.value.type == "beforeunload"
    assert editor.input_value() == "one. Foo. foo. other"


def test_workspace_themes_and_custom_columns(workspace):
    page, base = workspace
    options = page.locator(".workspace-options")
    toggle = page.get_by_role("button", name="Workspace", exact=True)
    toggle.click()
    options.get_by_label("Toolbar Icon Theme").select_option("text")
    options.locator(".grid-family").fill("Arial")
    options.locator(".grid-family").press("Tab")
    options.get_by_role("button", name="Show Custom Fields").click()
    page.wait_for_selector("colgroup[data-columns*='custom:']", state="attached")
    assert not page.locator(".movie-strip svg").first.is_visible()
    assert "Arial" in page.locator("tbody td").first.evaluate("e=>getComputedStyle(e).fontFamily")
    toggle.click()
    options.get_by_label("Toolbar Icon Theme").select_option("color")
    options.get_by_role("button", name="Hide Custom Fields").click()
    page.wait_for_selector("colgroup:not([data-columns*='custom:'])", state="attached")
    assert page.locator(".movie-strip svg").first.is_visible()
