"""Desktop workflows in the browser editor."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.supplementary import paste_extras, supplementary_rows


@pytest.fixture
def workspace(tmp_path):
    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "collection.json")
    service.add(paste_extras(Movie(title="First"), [{"title": "Trailer"}], xml=False))
    service.add(Movie(title="Second"))
    with (
        web_server(service.path, lists=tmp_path / "lists.json") as (_, request),
        playwright.sync_playwright() as driver,
    ):
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(base_url=f"http://127.0.0.1:{request.port}")
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url("/")
        yield page, service.path
        browser.close()
        assert not errors


def test_dock_extras_transfer(workspace):
    page, path = workspace
    page.goto("/?layout=Details")
    page.locator("#movie-1").focus()
    page.locator("[data-tool=dock]").click()
    page.locator("[data-dock-extras='1']").click()
    dialog = page.locator(".extras-dock")
    box = dialog.locator("[name=extra-0]")
    box.check()
    box.press("Control+c")
    dialog.locator("[value=paste]").wait_for()
    dialog.press("Escape")
    page.locator("#movie-2").focus()
    page.locator("[data-dock-extras='2']").click()
    dialog.locator("[value=paste]").wait_for()
    dialog.press("Control+v")
    dialog.locator("[name=extra-0]").wait_for()
    assert [row.title for row in supplementary_rows(load(path).get(2))] == ["Trailer"]
    with page.expect_navigation():
        dialog.press("Escape")
    page.locator("[data-dock-extras='2']").wait_for()
    page.locator("aside.movie-dock input[name=title]").fill("Draft")
    page.locator("[data-dock-extras]").click()
    assert not dialog.count()
    assert (
        "Save movie changes"
        in page.locator("aside.movie-dock .editor-actions [role=alert]").inner_text()
    )


def test_manual_suggestions_and_completion(workspace):
    page, _ = workspace
    page.goto("/manage/lists?list=country")
    panel = page.locator("[data-list-editor]")
    page.locator("[name=use_catalog]").uncheck()
    page.locator("[name=sort]").uncheck()
    page.locator("[name=auto_complete]").check()
    for value in ("Peru", "France", "Chile"):
        panel.locator("input").fill(value)
        panel.locator("[data-step=add]").click()
    panel.locator("select").select_option(["France", "Chile"])
    panel.locator("[data-step=up]").click()
    assert page.locator("textarea[name=values]").input_value() == "France\nChile\nPeru"
    panel.locator("select").select_option("Peru")
    panel.locator("input").fill("Canada")
    panel.locator("[data-step=rename]").click()
    with page.expect_navigation():
        page.locator("button[value=save]").click()
    assert panel.locator("option").all_text_contents() == ["France", "Chile", "Canada"]
    page.goto("/edit/1")
    field = page.locator("input[name=country]")
    field.evaluate("e=>e.closest('fieldset').hidden=false")
    field.press_sequentially("Ca")
    assert field.input_value() == "Canada"
    assert field.evaluate("e=>e.selectionStart") == 2


def test_presets_collision_and_confirmation(workspace):
    page, _ = workspace
    page.goto("/reports")
    panel = page.locator("[data-presets]")
    for name in ("Home", "Office"):
        page.locator("[name=heading]").fill(name)
        panel.locator("[data-name]").fill(name)
        panel.locator("[data-save]").click()
    panel.locator("[data-name]").fill("Home")
    page.once("dialog", lambda dialog: dialog.dismiss())
    panel.locator("[data-rename]").click()
    assert panel.locator("option").all_text_contents() == ["Home", "Office"]
    panel.locator("[data-name]").fill("Library")
    panel.locator("[data-rename]").click()
    page.once("dialog", lambda dialog: dialog.dismiss())
    panel.locator("[data-delete]").click()
    page.reload()
    panel.locator("[data-choices]").select_option("Library")
    panel.locator("[data-load]").click()
    assert page.locator("[name=heading]").input_value() == "Office"


def test_duplicate_comparison_retains_explicit_blanks_and_mixes_sources(tmp_path):
    from test_web_editor import editor_server, field, login

    service = CatalogService(tmp_path / "collection.json")
    service.add_many(
        [
            Movie(title="Same", year=2015, director="Original", checked=True),
            Movie(title="Same", year=2015, director="Director", country="Ireland"),
            Movie(title="Same", year=2015, comments="Restored <cut>"),
        ]
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        path = "/manage/duplicates"
        group = field(request(path, cookie=cookie)[2], "group")
        form = dict(
            csrf=csrf, group=group, keep="1", from_director="2", from_comments="3", from_country="1"
        )

        def submit(action):
            return request(
                path,
                cookie=cookie,
                form={**form, "action": action},
            )[2]

        assert b"value='1' selected>#1" in submit("compare")
        preview = submit("preview")
        assert b"Restored &lt;cut&gt;" in preview and b"Restored <cut>" not in preview
        assert len(load(service.path)) == 3
        assert (
            request(path, cookie=cookie, form={**form, "action": "merge", "confirm": "yes"})[0]
            == 303
        )
        catalog = load(service.path)
        kept = catalog.get(1)
        assert kept.checked and kept.country == ""
        assert kept.director == "Director" and kept.comments == "Restored <cut>"
        assert len(catalog.metadata["amc_python_duplicate_archive"]) == 2
