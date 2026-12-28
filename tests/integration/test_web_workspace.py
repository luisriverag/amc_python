"""The live preview and fallback page share editor access and display rules."""

import shutil

import pytest
from test_access_table import web_server
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie


def test_preview_is_role_aware_and_escaped(tmp_path):
    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="A <title>", actors="Me & You", comments="<script>"))
    (tmp_path / "Template").mkdir()
    (tmp_path / "Template/movie.htm").write_text("Local: $$ITEM_FORMATTEDTITLE")
    with editor_server(service) as request:
        url = "/movie/1?panel=1&layout=Details&preview=99&q=test"
        status, headers, body = request(url)
        assert status == 200 and headers["Cache-Control"] == "no-store"
        assert b"<script>" not in body and b"Me &amp; You" in body
        assert b"/edit/" not in body and b"data-drop-number" not in body
        assert b"preview=1" in body and b"preview=99" not in body
        html = url.replace("Details", "HTML")
        assert b"Local:" not in request(html)[2]
        cookie, _ = login(request)
        page = request(html, cookie=cookie)[2]
        assert b"Local: A &lt;title&gt;" in page
        assert b"/edit/1?" in page and b"data-drop-number='1'" in page


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_live_split_view(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First"), Movie(title="Second"), Movie(title="Last")])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/?layout=Details")
        sidebar = page.get_by_role("separator", name="Resize sidebar")
        start = page.locator("#catalog-tools").bounding_box()["width"]
        sidebar.press("ArrowRight")
        sidebar.press("Shift+ArrowRight")
        assert page.locator("#catalog-tools").bounding_box()["width"] == start + 9
        assert page.locator(".layout-switch svg").count() == 5
        handle = page.locator(".preview-handle")
        handle.press("ArrowRight")
        assert handle.get_attribute("aria-valuenow") == "65"
        page.locator("#movie-1").press("ArrowDown")
        page.wait_for_selector("#catalog-preview[data-number='2']")
        assert page.locator("#catalog-preview h2").inner_text() == "Second"
        assert "preview=2" in page.url
        page.locator("input[name=select_2]").check()
        page.locator("input[name=q]").fill("unfinished")
        page.locator("#movie-3").click()
        page.wait_for_selector("#catalog-preview[data-number='3']")
        assert page.locator("input[name=q]").input_value() == "unfinished"
        assert page.locator("input[name=select_2]").is_checked()
        page.reload()
        assert handle.get_attribute("aria-valuenow") == "65"
        assert sidebar.get_attribute("aria-valuenow") == "241"
        sidebar.press("Enter")
        assert page.locator("#catalog-tools").bounding_box()["width"] == start
        page.get_by_role("button", name="Workspace", exact=True).click()
        page.get_by_label("Compact filter bar").check()
        page.keyboard.press("Escape")
        assert not page.locator("select[name=view]").is_visible()
        page.locator(".compact-filters").click()
        assert page.locator("select[name=view]").is_visible()
        page.get_by_role("button", name="Workspace", exact=True).click()
        page.get_by_label("Show catalog tools").uncheck()
        assert not sidebar.is_visible()
        assert not page.locator("#catalog-tools").is_visible()
        page.get_by_role("button", name="Reset catalog layout").click()
        assert handle.get_attribute("aria-valuenow") == "60"
        page.keyboard.press("Escape")
        page.goto(base + "/?layout=HTML")
        page.locator("#movie-2").click()
        page.wait_for_selector("#catalog-preview[data-number='2']")
        assert "Second" in page.locator("#catalog-preview").inner_text()
        page.locator(".movie-strip").get_by_role("button", name="Next Movie").click()
        page.wait_for_selector("#catalog-preview[data-number='3']")
        page.locator(".movie-strip").get_by_role("button", name="Open movie").click()
        page.wait_for_url(base + "/movie/3?**")
        assert not errors
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_restore_named_workspace_without_saving_search(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Private"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(
            base
            + "/?q=Private&layout=Details&columns=title,year&widths=year:150&sort=year&sort2=director&sort3=country&sort4=writer&sort5=producer&sort6=title&desc6=1"
        )
        open_settings = page.get_by_role("button", name="Workspace", exact=True)
        open_settings.click()
        panel = page.locator(".workspace-options")
        panel.get_by_label("Workspace name").fill("My table")
        panel.get_by_label("Compact rows").check()
        panel.get_by_role("button", name="Save Workspace").click()
        assert "Private" not in page.evaluate("localStorage.getItem('amc-workspace-profiles-v1')")
        page.goto(base + "/?layout=Posters")
        open_settings.click()
        panel.get_by_role("button", name="Load Workspace").click()
        page.wait_for_selector("#catalog-preview")
        assert page.locator("colgroup").get_attribute("data-columns") == "title,year"
        assert page.locator("input[name=widths]").input_value() == "year:150"
        assert page.locator("input[name=q]").input_value() == ""
        assert page.locator("body.compact").count()
        assert page.locator("[name=sort6]").input_value() == "title"
        assert page.locator("[name=desc6]").is_checked()
        browser.close()
