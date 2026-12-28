"""Keyboard, high contrast and touch coverage for shared web controls."""

from test_web_table_browser import catalog_browser as catalog_browser


def signed_in(browser, base, **settings):
    page = browser.new_context(**settings).new_page()
    page.set_default_timeout(10000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    return page


def test_menu_return_and_system_colors(catalog_browser):
    browser, base = catalog_browser
    page = signed_in(browser, base, forced_colors="active")
    title = page.locator("#movie-1")
    title.press("F10")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("End")
    assert page.locator(".command-bar details[open] button:last-child:focus").count()
    page.keyboard.press("Home")
    assert page.locator(".command-bar details[open] button:first-child:focus").count()
    page.keyboard.press("Escape")
    assert page.locator(".command-bar summary:focus").count()
    page.keyboard.press("Escape")
    assert page.locator("#movie-1:focus").count()
    assert title.evaluate("e=>getComputedStyle(e).outlineWidth") == "3px"
    assert page.locator(".active-movie").evaluate("e=>getComputedStyle(e).outlineStyle") == "dashed"
    title.press("Shift+F10")
    page.keyboard.press("End")
    assert page.locator(".movie-popup button:last-child:focus").count()
    page.keyboard.press("Escape")
    title.press("Space")
    assert title.evaluate("e=>getComputedStyle(e).textDecorationStyle") == "double"
    search = page.locator("input[name=q]")
    search.press("F10")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("F10")
    assert page.locator("input[name=q]:focus").count()
    search.press("F10")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Control+Shift+p")
    page.locator(".command-picker input:focus").wait_for()
    page.keyboard.press("Escape")
    assert page.locator("input[name=q]:focus").count()
    page.locator(".account-menu summary").press("ArrowUp")
    assert page.locator(".account-menu button:focus").inner_text() == "Sign out all browsers"
    page.keyboard.press("Escape")
    assert page.locator(".account-menu summary:focus").count()


def test_tablet_sidebar_and_touch(catalog_browser):
    browser, base = catalog_browser
    page = signed_in(browser, base, has_touch=True)
    hamburger = page.locator(".side-toggle")
    tools = page.locator("#catalog-tools")
    hamburger.tap()
    assert not tools.is_visible()
    page.set_viewport_size({"width": 880, "height": 800})
    page.locator("#tools-toggle").wait_for()
    hamburger.tap()
    assert tools.is_visible()
    assert hamburger.get_attribute("aria-expanded") == "true"
    page.locator("#tools-toggle").tap()
    assert not tools.is_visible()
    assert hamburger.get_attribute("aria-expanded") == "false"
    page.set_viewport_size({"width": 1366, "height": 800})
    page.locator("#tools-toggle").wait_for(state="hidden")
    assert not tools.is_visible()
    prefs = page.context.new_page()
    prefs.goto(base + "/preferences")
    prefs.get_by_label("Larger touch controls").tap()
    page.wait_for_selector("html[data-touch]", timeout=5000)
    prefs.close()
    page.set_viewport_size({"width": 360, "height": 780})
    page.goto(base + "/")
    page.locator(".command-open").tap()
    entry = page.locator(".command-picker div button").first
    assert entry.bounding_box()["height"] >= 48
    page.get_by_role("button", name="Close", exact=True).tap()
    page.locator("#movie-1").press("Shift+F10")
    action = page.locator(".movie-popup button", has_text="Toggle selection")
    assert action.bounding_box()["height"] >= 48
    action.tap()
    assert page.locator("input[name=select_1]").is_checked()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
