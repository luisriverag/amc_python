"""Reconcile two authenticated sessions without overwriting newer edits."""

import pytest
from test_web_table_browser import catalog_browser as catalog_browser

from amc.storage import load


@pytest.mark.parametrize("docked", [False, True])
def test_review_draft_after_simultaneous_edits(catalog_browser, tmp_path, docked):
    browser, base = catalog_browser

    def open_form(dock):
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.set_default_timeout(7000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        if dock:
            page.locator("[data-tool=dock]").click()
        else:
            page.goto(base + "/edit/1")
        page.locator(".editor-form [name=title]").wait_for()
        return page

    page = open_form(docked)
    other = open_form(False)

    def save(p):
        p.locator(".editor-actions button:not([type=button])").first.click()

    page.locator(".editor-form [name=title]").fill("My <draft>")
    other.locator(".editor-form [name=title]").fill("Other title")
    other.locator(".editor-form [name=media_label]").fill("New label")
    with other.expect_navigation():
        save(other)
    save(page)
    panel = page.locator(".draft-review")
    panel.wait_for()
    assert "Other title" in panel.inner_text() and "New label" in panel.inner_text()
    assert panel.locator("[data-review]").is_disabled()
    panel.locator("[data-recover=title]").check()
    with page.expect_navigation():
        panel.locator("[data-review]").click()
    path = tmp_path / "movies.json"
    assert load(path).get(1).title == "Other title"
    assert page.locator(".editor-form [name=title]").input_value() == "My <draft>"
    assert page.locator(".editor-form [name=media_label]").input_value() == "New label"
    with page.expect_navigation():
        save(page)
    assert load(path).get(1).title == "My <draft>"
    assert load(path).get(1).media_label == "New label"


def test_review_stops_if_current_record_changes_again(catalog_browser, tmp_path):
    browser, base = catalog_browser
    page = browser.new_context().new_page()
    page.set_default_timeout(5000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/edit/1")
    page.locator(".editor-form [name=title]").fill("Submitted")
    other = page.context.new_page()

    def save_other(title):
        other.goto(base + "/edit/1")
        other.locator(".editor-form [name=title]").fill(title)
        with other.expect_navigation():
            other.locator(".editor-actions button:not([type=button])").first.click()

    save_other("First update")
    page.locator(".editor-actions button:not([type=button])").first.click()
    panel = page.locator(".draft-review")
    panel.locator("[data-recover=title]").check()
    save_other("Second update")
    panel.locator("[data-review]").click()
    panel.locator("output").filter(has_text="Movie changed").wait_for()
    assert "Submitted" in panel.inner_text()
    assert load(tmp_path / "movies.json").get(1).title == "Second update"
