"""Portable display settings, narrow catalog defaults and LAN job alerts."""

import json

from test_web_table_browser import catalog_browser as catalog_browser


def test_transfer_across_devices(catalog_browser, tmp_path):
    browser, base = catalog_browser
    source = browser.new_page()
    source.goto(base + "/preferences")
    source.evaluate("""localStorage.setItem("amc-ui-servers",'["private"]')""")
    source.get_by_role("button", name="Dark", exact=True).click()
    source.get_by_label("Interface text size").select_option("125")
    source.get_by_label("Previous / Next").select_option("jk")
    source.get_by_label("Larger touch controls").check()
    source.get_by_label("Phone · Layout").select_option("Posters")
    source.get_by_label("Tablet · Rows").select_option("25")
    source.locator("[name=layout]").select_option("Details")
    source.locator("[name=natural_sort]").check()
    source.locator("[name=sort]").select_option("title")
    source.locator("[name=drop]").select_option("embedded")
    source.get_by_label("Job notifications").select_option("tab")
    with source.expect_download() as downloaded:
        source.get_by_role("button", name="Download settings").click()
    path = tmp_path / "settings.json"
    downloaded.value.save_as(path)
    data = json.loads(path.read_text())
    assert "private" not in path.read_text()
    assert "drop" not in data["choices"]
    assert "ui.alerts" not in data["choices"]
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(10000)
    page.goto(base + "/preferences")
    picker = page.locator(".transfer-panel input[type=file]")
    picker.set_input_files(path)
    dialog = page.get_by_role("dialog", name="Review settings")
    dialog.wait_for()
    assert "Dark" in dialog.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    dialog.get_by_role("button", name="Cancel").click()
    assert page.locator("html").get_attribute("data-theme") == "light"
    picker.set_input_files(path)
    dialog.get_by_role("button", name="Restore settings").click()
    page.get_by_text("Settings restored.", exact=True).wait_for()
    assert page.locator("html[data-theme=dark][data-touch]").count()
    assert page.get_by_label("Interface text size").input_value() == "125"
    assert page.get_by_label("Previous / Next").input_value() == "jk"
    assert page.get_by_label("Job notifications").input_value() == "off"
    assert page.locator("[name=natural_sort]").is_checked()
    assert page.locator("[name=drop]").input_value() == ""
    page.goto(base + "/")
    page.wait_for_url("**/?screen_layout=Posters")
    assert page.locator(".catalog-filters select[name=layout]").input_value() == "Posters"
    assert page.locator(".catalog-filters select[name=sort]").input_value() == "title"
    page.goto(base + "/?layout=Table")
    assert page.locator(".catalog-filters select[name=layout]").input_value() == "Table"
    page.set_viewport_size({"width": 850, "height": 800})
    page.goto(base + "/")
    page.wait_for_url("**/?screen_size=25")
    assert page.locator(".catalog-filters select[name=size]").input_value() == "25"
    assert page.locator(".catalog-filters select[name=layout]").input_value() == "Details"
    page.goto(base + "/preferences")
    page.locator("button[value=reset]").click()
    page.wait_for_url(base + "/")
    assert page.locator(".catalog-filters select[name=size]").input_value() == "100"
    assert not page.locator("html[data-touch]").count()
    page.close()
    source.close()


def test_reject_unsafe_choices(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(7000)
    page.goto(base + "/preferences")
    for key, value in [
        ("after_add", "configured"),
        ("ui.alerts", "system"),
        ("layout", "unknown"),
        ("__proto__", {}),
        ("ui.touch", "true"),
    ]:
        page.locator(".transfer-panel input").set_input_files(
            {
                "name": "choices.json",
                "mimeType": "application/json",
                "buffer": json.dumps(
                    {
                        "format": "amc-display",
                        "version": 1,
                        "choices": {"theme": "Dark", key: value},
                    }
                ).encode(),
            }
        )
        page.get_by_text("Invalid or incompatible settings file.", exact=True).wait_for()
        assert not page.locator(".settings-review[open]").count()
        assert page.locator("html").get_attribute("data-theme") == "light"
    page.close()


def test_picture_defaults_by_source_and_reset(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(10000)
    page.goto(base + "/preferences")
    assert not page.locator(".picture-defaults").count()
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    page.locator(".picture-defaults summary", has_text="Catalog import").click()
    label = "Catalog import · Extra pictures · Maximum width in pixels"
    page.get_by_label(label).fill("250")
    page.get_by_label("Catalog import · Movie pictures · Convert to JPEG").check()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Save preferences").click()
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    assert page.get_by_label(label).input_value() == "250"
    assert (
        page.get_by_label("Media folder · Extra pictures · Maximum width in pixels").input_value()
        == ""
    )
    assert page.get_by_label("Catalog import · Movie pictures · Convert to JPEG").is_checked()
    assert (
        page.get_by_role("link", name="Search site links").get_attribute("href")
        == "/manage/search-sites"
    )
    page.locator("button[value=reset]").click()
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    assert page.get_by_label(label).input_value() == ""
    page.close()
