"""Optional browser coverage for multi-page editor selections."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_batch_page_toggle_keeps_other_pages_selected(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {number:02d}") for number in range(1, 27)])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(4000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/?size=25")
        toggle = page.locator("#select-page")
        count = page.locator("#batch-count")
        clear = page.locator("#clear-selection")
        assert toggle.is_visible() and clear.is_disabled()
        assert not page.locator("#batch-selection").is_visible()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.locator("input[form=batch-selection]").first.check()
        assert toggle.evaluate("el => el.indeterminate")
        assert count.inner_text() == "1 selected"
        toggle.check()
        assert count.inner_text() == "25 selected"
        page.locator("#invert-matches").click()
        assert count.inner_text() == "1 selected"
        assert not toggle.is_checked()
        page.locator("#select-all").click()
        assert count.inner_text() == "26 selected"
        page.goto(base + "/?size=25&page=2")
        assert toggle.is_checked()
        toggle.uncheck()
        assert count.inner_text() == "25 selected"
        page.locator("#invert-page").click()
        assert count.inner_text() == "26 selected"
        page.locator(".selection-panel summary").first.click()
        action = page.locator("button[value=batch_edit]")
        assert action.is_enabled()
        clear.click()
        assert count.inner_text() == "0 selected"
        assert action.is_disabled() and clear.is_disabled()
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_movie_shortcuts_respect_focus_permissions_and_layout(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {number}") for number in range(1, 4)])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.goto(base + "/")
        page.locator("#movie-1").press("F2")
        page.keyboard.press("Space")
        assert page.url == base + "/" and not page.locator("#batch-selection").count()
        page.keyboard.press("Enter")
        page.wait_for_url(base + "/movie/1?**")
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        for layout in ("Table", "Posters", "Details", "HTML"):
            page.goto(base + "/?q=Film&layout=" + layout)
            search = page.locator("input[name=q]")
            search.press("End")
            page.keyboard.press("Space")
            page.keyboard.press("F2")
            assert search.input_value() == "Film "
            page.keyboard.press("ArrowDown")
            assert page.locator("#movie-1:focus").count()
            page.keyboard.press("End")
            assert page.locator("#movie-3:focus").count()
            page.keyboard.press("Home")
            page.keyboard.press("ArrowDown")
            page.keyboard.press("Space")
            assert page.locator("#movie-2:focus").count()
            assert page.locator("input[name=select_2]").is_checked()
            page.keyboard.press("Space")
            assert not page.locator("input[name=select_2]").is_checked()
            page.keyboard.press("F2")
            page.wait_for_url(base + "/edit/2?**")
            assert "q=Film" in page.url and "layout=" + layout in page.url
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_large_selection_can_be_previewed_and_applied(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {number}") for number in range(301)])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(6000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.locator("[name=select_1]").check()
        page.locator("#invert-matches").click()
        assert page.locator("main details summary").first.inner_text() == "300 selected"
        page.goto(base + "/")
        page.locator("#review-matches").click()
        page.locator("textarea[name=comments]").fill("First line\nSecond line")
        page.locator("button[value=preview]").click()
        button = page.locator("button[value=apply]")
        assert button.inner_text() == "Apply to 301 movies"
        button.click()
        page.wait_for_url(base + "/?**")
        browser.close()
    assert CatalogService(service.path).catalog.get(301).comments.splitlines() == [
        "First line",
        "Second line",
    ]


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_manual_selection_above_one_page_keeps_exclusions_and_order(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {number}") for number in range(301)])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(12000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/?size=250")
        page.locator("#select-page").check()
        page.locator("[name=select_7]").uncheck()
        page.goto(base + "/?size=250&page=2")
        page.locator("#select-page").check()
        page.locator("[name=select_299]").uncheck()
        assert page.locator("#batch-count").inner_text() == "299 selected"
        page.locator(".selection-panel summary").first.click()
        page.locator("button[value=batch_edit]").click()
        ids = page.locator("input[name=numbers]").first.input_value()
        assert ids == ",".join(str(n) for n in range(1, 302) if n not in (7, 299))
        page.goto(base + "/reports")
        page.locator(".report-sort summary").click()
        page.locator(".report-sort").get_by_text("Add priority", exact=True).click()
        page.locator("select[name=sort6]").select_option("director")
        page.locator("[name=descending6]").check()
        page.locator(".report-sort").get_by_label("Move up 6", exact=True).click()
        assert page.locator("[name=sort5]").input_value() == "director"
        assert page.locator("[name=descending5]").is_checked()
        browser.close()
