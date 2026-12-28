"""Exercise desktop workspace tools on a real HTTP catalog."""

import shutil

import pytest
from test_access_table import EDITOR, web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.fixture
def studio(tmp_path):
    if not shutil.which("chromium"):
        pytest.skip("requires system Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "Collection.amc")
    service.add_many(
        [
            Movie(
                title=f"Episode {i} — A Long Name for the Collection",
                director="Billy Wilder",
                year=2000 + i % 20,
            )
            for i in range(1, 32)
        ]
    )
    service.check_out(1, "Alice")
    service.check_out(3, "Bob")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(viewport={"width": 1366, "height": 800})
        context.set_default_timeout(5000)
        page = context.new_page()
        page.goto(base + "/login")
        page.locator("[name=secret]").fill(EDITOR)
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        yield page, base
        browser.close()


def test_restore_selection_and_position_in_new_tab(studio):
    page, base = studio
    page.goto(base + "/?q=Episode")
    assert (
        page.locator(".table-scroll").evaluate("""pane => [...pane.querySelectorAll('tbody tr')]
        .filter(row=>row.getBoundingClientRect().bottom<=pane.getBoundingClientRect().bottom).length""")
        >= 8
    )
    page.get_by_role("button", name="Workspace", exact=True).click()
    option = page.get_by_label("Remember filters", exact=False)
    assert not option.is_checked()
    option.check()
    page.keyboard.press("Escape")
    page.locator("[name=select_21]").check()
    page.locator("#movie-21").focus()
    page.goto(base + "/help")
    other = page.context.new_page()
    other.goto(base + "/")
    other.wait_for_url("**/?q=Episode*")
    assert other.locator("[name=select_21]").is_checked()
    other.locator(".active-movie #movie-21").wait_for()
    assert other.locator(".table-scroll").evaluate("pane=>pane.scrollTop") > 0


def test_key_binding_toolbar_and_input_guard(studio):
    page, _ = studio
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.locator(".workspace-options").get_by_text("Customize commands").click()
    box = page.locator(".bindings")
    box.locator("input").fill("Toggle selection")
    box.get_by_text("Record shortcut").press("Alt+J")
    box.get_by_text("+ Extras").click()
    page.reload()
    page.locator("[name=q]").press("Alt+J")
    assert not page.locator("[name=select_1]").is_checked()
    page.locator("#movie-1").press("Alt+J")
    assert page.locator("[name=select_1]").is_checked()
    page.get_by_role("toolbar", name="Extras").get_by_text("Toggle selection").click()
    assert not page.locator("[name=select_1]").is_checked()


def test_statistics_and_checkin_handoff(studio):
    page, base = studio
    page.locator("[name=select_1]").check()
    page.locator("[name=select_2]").check()
    page.locator(".selection-panel summary").first.click()
    page.locator("button[value=checkin]").click()
    assert page.locator("[name=in_1]").is_checked()
    assert page.locator("[name=in_3]").count() == 0
    page.locator("[name=same_label]").first.check()
    assert page.locator("[name=same_label]").last.is_checked()
    page.goto(base + "/loans?borrower=Alice")
    assert page.locator("[name=same_label]").last.is_checked()
    assert page.evaluate("JSON.parse(localStorage['amc-ui-loan-groups'])") == {
        "same_number": False,
        "same_label": True,
    }
    page.goto(base + "/")
    page.locator(".selection-panel summary").first.click()
    page.locator("button[value=stats]").click()
    assert page.locator("[name=numbers]").input_value() == "1,2"
    page.locator("[name=chart]").select_option("bars")
    page.locator("[name=every]").check()
    page.locator("[name=hide_empty]").check()
    page.locator("form[action='/statistics'] button").click()
    page.goto(base + "/statistics")
    page.wait_for_url("**/statistics?*chart=bars*")
    assert page.locator("[name=numbers]").input_value() == ""
    assert page.locator("[name=every]").is_checked()
    assert page.locator("[name=hide_empty]").is_checked()
    page.evaluate("Object.defineProperty(navigator,'clipboard',{value:undefined})")
    page.get_by_text("Copy visible table").click()
    assert page.locator("output textarea").input_value()
