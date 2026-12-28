"""One active movie drives the preview, commands and nonmodal editor."""

import shutil

import pytest
from test_access_table import EDITOR, web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.fixture
def movie_workspace(tmp_path, request):
    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "test.json")
    if getattr(request, "param", None) == "overlap":
        service.add_many(
            [
                Movie(title=f"Film {i}", category="A" if i < 25 else "A, B" if i == 25 else "B")
                for i in range(1, 52)
            ]
        )
    else:
        service.add_many(
            [
                Movie(original_title="Only original"),
                Movie(
                    title="Second", extras={"native_supplementary_records": [{"title": "Trailer"}]}
                ),
                *(Movie(title=f"Episode {n:02}") for n in range(1, 52)),
            ]
        )
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", errors.append)
        base = f"http://127.0.0.1:{request.port}"
        page.goto(base + "/login")
        page.locator("[name=secret]").fill(EDITOR)
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        yield page, base
        browser.close()
        assert not errors


def test_all_active_row_changes_update_preview(movie_workspace):
    page, base = movie_workspace
    page.goto(base + "/?layout=Details")
    page.locator("input[name=select_2]").check()
    page.wait_for_selector("#catalog-preview[data-number='2']")
    panel = page.locator("#catalog-preview")
    panel.get_by_role("button", name="Extras", exact=True).click()
    assert "Trailer" in panel.inner_text()
    assert panel.get_by_text("Manage Extras").get_attribute("href") == "/edit/2/extras"
    panel.get_by_role("button", name="Custom Fields", exact=True).click()
    assert panel.get_by_text("Custom Field Definitions").is_visible()
    page.locator("label:has([name=select_3])").click()
    page.wait_for_selector("#catalog-preview[data-number='3']")
    page.locator("#movie-3").press("ArrowDown")
    page.wait_for_selector("#catalog-preview[data-number='4']")
    page.locator("tbody tr").first.locator("td").first.click(button="right")
    page.wait_for_selector("#catalog-preview[data-number='1']")
    page.keyboard.press("Escape")
    assert page.locator("input[name=select_2]").is_checked()
    assert page.locator("input[name=select_3]").is_checked()


@pytest.mark.parametrize("layout", ["Details", "Table"])
def test_dock_protects_unsaved_edits(movie_workspace, layout):
    page, base = movie_workspace
    page.goto(base + "/?layout=" + layout)
    page.locator("[data-tool=dock]").click()
    pane = page.locator(".movie-dock")
    assert "Only original" in pane.locator("h2").inner_text()
    pane.locator("[name=original_title]").fill("Draft")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.locator("#movie-2").click()
    assert pane.locator("[name=original_title]").input_value() == "Draft"
    assert page.locator(".active-movie #movie-1").is_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#movie-2").click()
    page.wait_for_selector(".movie-dock[data-number='2'] [name=title]")
    assert pane.locator("[name=title]").input_value() == "Second"
    pane.get_by_text("Cancel").click()
    assert page.locator(".active-movie #movie-2").is_visible()
    if layout == "Details":
        page.wait_for_selector("#catalog-preview[data-number='2']")


@pytest.mark.parametrize("title", ["Removed", "Episode 99"])
def test_save_next_uses_pre_save_successor(movie_workspace, title):
    page, base = movie_workspace
    page.goto(base + "/?q=Episode&size=25&sort=title")
    page.locator("#movie-27").focus()
    page.locator("[data-tool=dock]").click()
    page.locator(".movie-dock [name=title]").fill(title)
    page.locator(".movie-dock").get_by_text("Save and next").click()
    page.wait_for_selector('.movie-dock [name=title][value="Episode 26"]')
    assert "page=1" in page.url
    assert "jump" not in page.url


def test_native_custom_fields_and_title_are_visible_without_reader_actions(tmp_path):
    from amc.web import render_catalog
    from amc.web_edit import movie_form

    service = CatalogService(tmp_path / "test.amc")
    service.add(Movie(original_title="Only original"))
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Library shelf", field_type="ftString"
    )
    service = CatalogService(service.path)
    web = render_catalog(service, layout="Details")
    assert "Library shelf" in web
    assert "/edit/1" not in web
    editor = render_catalog(service, layout="Details", csrf="editor")
    assert "#custom-fields'>Edit custom fields" in editor
    form = movie_form(service.catalog.get(1), service.catalog.metadata, csrf="editor", adding=False)
    assert "data-display-title='Only original'" in form


@pytest.mark.parametrize("movie_workspace", ["overlap"], indirect=True)
def test_occurrence_and_visible_neighbors(movie_workspace):
    page, base = movie_workspace
    page.goto(base + "/?group=Category&layout=Details")
    page.locator("#movie-25-copy2").focus()
    page.locator("#catalog-preview[data-number='25']").wait_for()
    page.reload()
    page.locator(".active-movie #movie-25-copy2[aria-current=true]").wait_for()
    page.locator(".group-toggle").first.click()
    assert page.locator("[data-tool=previous]").is_disabled()
    page.locator(".group-toggle").first.click()
    assert page.locator("[data-tool=previous]").is_enabled()
    page.locator("#movie-24").focus()
    page.locator("#movie-25").focus()
    page.locator("#movie-25-copy2").focus()
    page.locator("[data-tool=dock]").click()
    dock = page.locator(".movie-dock")
    assert "/edit/26?" in dock.locator("[rel=next]").get_attribute("href")


@pytest.mark.parametrize("movie_workspace", ["overlap"], indirect=True)
def test_grouped_save_and_next_skips_repeated_movie(movie_workspace):
    page, base = movie_workspace
    page.goto(base + "/?group=Category&size=25&layout=Details")
    page.locator("#movie-25").focus()
    page.locator("[data-tool=dock]").click()
    pane = page.locator(".movie-dock")
    pane.locator("[name=title]").fill("Saved 25")
    pane.get_by_text("Save and next").click()
    page.locator(".movie-dock[data-number='26']").wait_for()
    assert "page=2" in page.url
    pane.locator("[rel=prev]").click()
    page.locator(".movie-dock[data-number='25']").wait_for()
    assert pane.locator("[name=title]").input_value() == "Saved 25"
    assert "page=2" in page.url
    pane.locator("[rel=prev]").click()
    page.locator(".movie-dock[data-number='24']").wait_for()
    assert "page=1" in page.url


@pytest.mark.parametrize("docked", [False, True])
def test_traverse_dirty_movie(movie_workspace, docked):
    page, base = movie_workspace
    query = "q=Episode&sort=number&desc=1&size=25"
    if docked:
        page.goto(base + "/?" + query)
        page.locator("[data-tool=dock]").click()
    else:
        page.goto(base + "/edit/53?" + query)
    form = page.locator(".editor-form:has(#field-finder)")
    title = form.locator("[name=title]")
    title.fill("Episode saved")
    dialog = page.locator(".traversal-choice")
    form.locator("[rel=next]").click()
    dialog.get_by_text("Cancel").click()
    assert title.input_value() == "Episode saved"
    form.locator("[rel=next]").click()
    dialog.get_by_text("Save", exact=True).click()
    page.locator(".editor-form [name=title][value='Episode 50']").wait_for()
    title.fill("Discard this")
    form.locator("[rel=prev]").click()
    dialog.get_by_text("Discard", exact=True).click()
    page.locator(".editor-form [name=title][value='Episode saved']").wait_for()
    form.locator("[rel=next]").click()
    page.locator(".editor-form [name=title][value='Episode 50']").wait_for()
    assert "desc=1" in page.url and "q=Episode" in page.url
