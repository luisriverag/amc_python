"""Movie editor sections, validation and keyboard operation with and without JS."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
@pytest.mark.parametrize("enhanced", [True, False])
def test_movie_editor_sections_and_recovery(tmp_path, enhanced):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(
            java_script_enabled=enhanced, viewport={"width": 360, "height": 780}
        )
        page.set_default_timeout(5000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/new")
        page.locator("[name=number]").fill("14")
        page.locator("[name=title]").fill("New movie")
        year = page.locator("[name=year]")
        comments = page.locator("[name=comments]")
        if enhanced:
            tabs = page.get_by_role("tab")
            assert tabs.count() == 5 and not year.is_visible()
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            tabs.first.press("ArrowRight")
            assert year.is_visible() and tabs.nth(1).get_attribute("aria-selected") == "true"
            tabs.nth(1).press("End")
            assert page.locator("[name=file_size]").is_visible()
            page.locator("#field-finder").select_option(label="Year")
            page.locator("#field-go").click()
            assert page.locator("[name=year]:focus").count()
        else:
            assert year.is_visible() and comments.is_visible()
        year.fill("oops")
        if enhanced:
            page.get_by_role("tab", name="Description").click()
        comments.fill("Retained draft")
        with page.expect_response(lambda r: r.request.method == "POST") as response:
            if enhanced:
                comments.press("Control+s")
            else:
                page.locator(".editor-footer button").click()
        assert response.value.status == 422
        page.locator("#movie-error").wait_for()
        assert page.locator("[name=number]").input_value() == "14"
        assert comments.input_value() == "Retained draft"
        if enhanced:
            assert page.locator("[name=year][aria-invalid=true]:focus").count()
        year.fill("1999")
        page.locator(".editor-actions button:not([type=button])").click()
        page.wait_for_url(base + "/edit/14")
        saved = load(service.path).get(14)
        assert (saved.title, saved.year, saved.comments) == ("New movie", 1999, "Retained draft")
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_custom_field_layout(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    for tag, kind in [("Shelf", "ftString"), ("Notes", "ftText")]:
        service.add_custom_field_definition(namespace="native", tag=tag, label=tag, field_type=kind)
    service.add(Movie(title="Original"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(has_touch=True)
        page.set_default_timeout(4000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/1")
        tab = page.get_by_role("tab", name="Custom fields")
        tab.click()
        page.get_by_text("Arrange fields", exact=True).click()
        page.get_by_role("button", name="Move up · Notes").click()
        position = page.get_by_role("textbox", name="Position · Shelf")
        position.fill("1")
        position.press("Enter")
        assert page.locator(".custom-entry").first.locator("[name=custom_0]").count()
        page.get_by_role("button", name="Move up · Notes").click()
        page.get_by_role("button", name="Start new row · Shelf").click()
        page.locator(".field-layout-options select").first.select_option("2")
        page.get_by_role("slider", name="Field width · Notes").press("ArrowLeft")
        page.get_by_role("slider", name="Field height · Notes").press("End")
        page.get_by_role("button", name="Full width · Notes").click()
        page.get_by_role("button", name="Fit text · Notes").click()
        page.get_by_role("textbox", name="Layout name").fill("Library")
        page.get_by_role("button", name="Save layout").click()
        assert page.locator(".field-layout-options [role=status]").inner_text() == "Layout saved"
        page.reload()
        tab.click()
        assert page.locator(".custom-entry").first.locator("[name=custom_1]").count()
        assert page.locator("[name=custom_1]").evaluate("el => el.rows") == 30
        assert "99%" in page.locator(".custom-entry").first.get_attribute("style")
        page.set_viewport_size({"width": 360, "height": 780})
        notes = page.locator(".custom-entry.wide textarea")
        notes.fill("Long notes " * 40)
        assert notes.evaluate("e => e.scrollHeight <= e.clientHeight")
        shelf = page.locator("[name=custom_0]")
        shelf.fill("Room A")
        # Force the layout shift that can occur when a phone keyboard closes.
        # A change on mousedown would move the button out from under the pointer.
        shelf.evaluate("""field => field.addEventListener("change", () => {
            field.closest("fieldset").querySelector(".field-layout").style.transform =
                "translateY(80px)";
        }, {once: true})""")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.get_by_text("Arrange fields", exact=True).tap()
        bar = page.locator(".field-layout")
        assert bar.evaluate("el => el.style.transform") == "translateY(80px)"
        bar.evaluate("el => el.style.transform = ''")
        # Clicking another control commits the position on blur. The same click
        # must still activate its button even when the row moves.
        position.fill("1")
        wide = page.get_by_role("button", name="Full width · Shelf")
        wide.click()
        assert wide.get_attribute("aria-pressed") == "true"
        assert page.locator(".custom-entry").first.locator("[name=custom_0]").count()
        position.fill("2")
        wide.tap()
        assert wide.get_attribute("aria-pressed") == "false"
        assert page.locator(".custom-entry").first.locator("[name=custom_1]").count()
        page.get_by_text("Reset layout", exact=True).click()
        assert page.locator(".custom-entry").first.locator("[name=custom_0]").count()
        page.get_by_role("combobox", name="Saved layouts").select_option("Library")
        page.get_by_role("button", name="Load layout").click()
        assert page.locator(".custom-entry").first.locator("[name=custom_1]").count()
        assert page.locator(".custom-entry.new-row [name=custom_0]").input_value() == "Room A"
        assert page.locator(".field-layout-options select").first.input_value() == "2"
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Delete layout").click()
        assert page.get_by_role("button", name="Load layout").is_disabled()
        with page.expect_response(lambda r: r.request.method == "POST") as response:
            notes = page.locator("[name=custom_1]")
            notes.press("Control+s")
        assert response.value.status == 303
        assert load(service.path).get(1).extras["Shelf"] == "Room A"
        browser.close()
