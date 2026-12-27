"""Browser-local visual preferences should be usable on a phone and by keyboard."""

from test_web_table_browser import catalog_browser as catalog_browser


def test_accessibility_controls_persist_and_reset(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 360, "height": 760}, color_scheme="light")
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/preferences")
    panel = page.locator(".accessibility-setting")
    root = page.locator("html")
    scale = panel.get_by_label("Interface text size")
    scale.select_option("150")
    for option in ("High contrast", "Underline links", "Reduce motion"):
        box = panel.get_by_label(option)
        box.focus()
        box.press("Space")
        assert box.is_checked()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.goto(base + "/")
    assert page.evaluate("getComputedStyle(document.body).fontSize") == "24px"
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(0, 0, 0)"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert (
        page.locator(".catalog-header .app-name a").evaluate(
            "e=>getComputedStyle(e).textDecorationLine"
        )
        == "underline"
    )
    assert (
        page.locator(".working").evaluate("e=>getComputedStyle(e,'::before').animationName")
        == "none"
    )
    page.emulate_media(color_scheme="dark")
    page.wait_for_selector("html[data-theme=dark]")
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(255, 255, 255)"
    page.goto(base + "/preferences")
    assert scale.input_value() == "150"
    panel.get_by_role("button", name="Reset accessibility settings").click()
    page.reload()
    assert scale.input_value() == "100"
    for flag in ("high-contrast", "underline-links", "reduce-motion"):
        assert root.get_attribute("data-" + flag) is None
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_selector("html[data-reduce-motion]")
    assert not errors


def test_accessibility_ignores_invalid_local_values_and_resets_with_preferences(catalog_browser):
    browser, base = catalog_browser
    context = browser.new_context()
    page = context.new_page()
    page.set_default_timeout(7000)
    page.goto(base + "/preferences")
    page.evaluate("""localStorage.setItem("amc-ui-accessibility",
        JSON.stringify({scale:"8000",contrast:"true",links:123,motion:{}}))""")
    page.reload()
    scale = page.get_by_label("Interface text size")
    assert scale.input_value() == "100"
    assert page.locator(".accessibility-setting :checked[type=checkbox]").count() == 0
    other = context.new_page()
    other.goto(base + "/preferences")
    scale.select_option("125")
    other.wait_for_selector('html[data-text-scale="125"]', timeout=4000)
    assert other.get_by_label("Interface text size").input_value() == "125"
    page.locator("button[name=save][value=reset]").click()
    page.wait_for_url(base + "/")
    assert page.locator("html").get_attribute("data-text-scale") == "100"
    other.wait_for_selector('html[data-text-scale="100"]', timeout=4000)
    context.close()
