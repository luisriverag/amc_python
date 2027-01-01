"""Desktop commands respect the current role, selection and catalog filters."""

import shutil

import pytest
from test_access_table import web_server
from test_web_editor import _png, editor_server, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.model import Movie


def test_catalog_tool_access(tmp_path):
    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Sample"))
    with editor_server(service, scripts_dir=tmp_path) as request:
        assert b"id='catalog-tools'" not in request("/")[2]
        cookie, _ = login(request)
        page = request("/?q=Sample", cookie=cookie)[2]
        for tool in ("template", "import", "convert-pictures", "scripts", "backup", "health"):
            assert f"href='/manage/{tool}?q=Sample'".encode() in page
        assert b"/manage/readers" not in page


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_commands_in_browser(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First"), Movie(title="Second")])
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(base + "/")
        page.locator(".command-open").click()
        search = page.locator(".command-picker input")
        search.fill("backup")
        assert page.locator(".command-picker p").is_visible()
        search.press("Escape")
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        row = page.locator("tbody tr").nth(1)
        row.locator(".row-actions summary").click(button="right")
        page.locator(".movie-popup button").first.wait_for()
        assert not row.locator(".row-actions[open]").count()
        page.keyboard.press("Escape")
        page.locator(".movie-popup").wait_for(state="hidden")
        row.locator("td").first.click(button="right", position={"x": 2, "y": 2})
        page.locator(".movie-popup button", has_text="Toggle selection").click()
        assert page.locator("input[name=select_2]").is_checked()
        page.locator("#movie-2").focus()
        page.locator(".command-bar summary", has_text="Movie").click()
        page.locator(".command-bar details[open] button", has_text="Edit").click()
        assert "/edit/2?" in page.url
        page.goto(base + "/?q=Second")
        page.keyboard.press("Control+Shift+p")
        search.fill("table columns")
        search.press("ArrowDown")
        page.keyboard.press("Enter")
        assert page.locator("input[name=order]").is_visible()
        page.locator(".layout-switch button", has_text="Posters").click()
        page.locator(".poster-grid .card").first.wait_for()
        assert page.locator(".poster-grid .card").count() == 1
        assert page.locator(".catalog-search input[name=q]").input_value() == "Second"
        page.set_viewport_size({"width": 360, "height": 780})
        page.locator("#tools-toggle").click()
        assert page.locator("#catalog-tools a[href^='/manage/backup']").is_visible()
        page.locator(".command-open").click()
        search.fill("backup")
        search.press("Enter")
        page.wait_for_url("**/manage/backup?*")
        browser.close()


def test_catalog_history_preserves_filters(tmp_path):
    import re
    from html import unescape
    from urllib.parse import parse_qs, urlsplit

    from amc.web_edit import movie_revision

    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Sample"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        change = {"csrf": csrf, "revision": movie_revision(service.catalog.get(1))}
        assert request("/edit/1/checked", cookie=cookie, form=change)[0] == 303
        url = "/?q=Sample&layout=Posters"
        for action in ("undo", "redo"):
            page = request(url, cookie=cookie)[2].decode()
            bar = page.split("<div class='command-bar'>")[1].split("</div>")[0]
            assert f"/manage/{action}" in bar
            form = {
                name: unescape(value)
                for name, value in re.findall("name='([^']+)' value='([^']*)'", bar)
            }
            status, headers, _ = request(f"/manage/{action}", cookie=cookie, form=form)
            assert status == 303
            url = headers["Location"]
            assert urlsplit(url).path == "/"
            values = parse_qs(urlsplit(url).query)
            assert values["q"] == ["Sample"]
            assert values["layout"] == ["Posters"]
            assert CatalogService(service.path).catalog.get(1).checked == (action == "redo")


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_picture_and_record_popup_without_poster_column(tmp_path):

    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="Café: One / Two?", picture="cover.png"), Movie(title="Second")])
    (tmp_path / "cover.png").write_bytes(_png("blue"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(10000)
        url = base + "/?columns=number,title,year"
        page.goto(url)
        title = page.locator("#movie-1")
        popup = page.locator(".movie-popup")
        view = page.locator(".movie-strip [data-tool=picture]")
        assert not page.locator(".poster-thumb").count()
        page.locator("#movie-2").focus()
        assert view.is_disabled()
        title.focus()
        view.click()
        assert page.locator("#picture-viewer img").evaluate(
            "async img=>{await img.decode();return img.naturalWidth>0}"
        )
        page.keyboard.press("Escape")
        title.press("Shift+F10")
        assert "Remove movie" not in popup.inner_text()
        with page.expect_download() as downloaded:
            popup.get_by_text("Download picture", exact=True).click()
        assert downloaded.value.path().read_bytes() == _png("blue")
        assert downloaded.value.suggested_filename == "Café_ One _ Two_.png"
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(url)
        title.press("Shift+F10")
        assert popup.get_by_text("Add movie", exact=True).is_visible()
        popup.get_by_text("Remove movie", exact=True).click()
        dialog = page.locator("dialog.movie-operation")
        assert dialog.locator("input[name=confirm]").is_visible()
        dialog.get_by_text("Cancel").click()
        title.press("Shift+F10")
        popup.get_by_text("Check out", exact=True).click()
        dialog.get_by_label("Borrower").fill("Alice")
        with page.expect_navigation():
            dialog.get_by_text("Check out", exact=True).click()
        assert "columns=" in page.url
        title.press("Shift+F10")
        assert popup.get_by_text("Check in", exact=True).is_visible()
        popup.get_by_text("Check", exact=True).click()
        with page.expect_navigation():
            dialog.get_by_text("Check", exact=True).click()
        title.press("Shift+F10")
        assert popup.get_by_text("Uncheck", exact=True).is_visible()
        popup.get_by_text("Search on the web", exact=True).click()
        page.locator("#search-sites").wait_for()
        browser.close()


def test_find_catalog_tools_on_mobile(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 375, "height": 800})
    page.set_default_timeout(5000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/manage?size=25")
    search = page.locator(".tool-search input")
    search.fill("duplicates")
    assert page.locator(".tool-search output").inner_text().startswith("1 /")
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    search.press("ArrowDown")
    assert page.evaluate("document.activeElement.pathname") == "/manage/duplicates"
    page.keyboard.press("Escape")
    assert search.evaluate("el=>el===document.activeElement")
    search.press("Enter")
    page.wait_for_url(base + "/manage/duplicates?size=25")
    page.locator("header.manage-title a.all-tools").click()
    page.wait_for_url(base + "/manage?size=25")
    page.close()


def test_navigation_and_page_edges_stay_aligned(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 1920, "height": 920})
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    for width in (1920, 768, 375):
        page.set_viewport_size({"width": width, "height": 920})
        for path in (
            "/",
            "/preferences",
            "/bugs",
            "/help",
            "/reports",
            "/statistics",
            "/manage",
            "/edit/1",
        ):
            assert page.goto(base + path).ok, path
            assert page.locator("body>header.catalog-header").count() == 1
            assert page.evaluate("""() => [...document.querySelectorAll("body>header,body>main,body>.catalog-workspace")]
                .every(e=>e.getBoundingClientRect().width===document.documentElement.clientWidth)"""), (
                path
            )
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
            if width <= 768:
                toggle = page.locator("#menu-toggle")
                assert toggle.bounding_box()["x"] < 20
                if path == "/manage":
                    page.evaluate("document.documentElement.dataset.textScale='150'")
                    toggle.click()
                    assert page.locator("#catalog-menu").is_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.close()


def test_poster_download_uses_verified_format_and_keeps_inline_display(tmp_path):
    service = CatalogService(tmp_path / "posters.json")
    (tmp_path / "cover.jpg").write_bytes(_png("blue"))
    service.add_many([Movie(title="NUL", picture="cover.jpg"), Movie(picture="cover.jpg")])
    with web_server(service.path) as (_, request):
        assert request("/poster/1")[1].get("Content-Disposition") is None
        for number, name in ((1, "_NUL.png"), (2, "2.png")):
            code, headers, payload = request(f"/poster/{number}?download=1")
            assert code == 200 and headers.get_filename() == name
            assert headers.get_content_disposition() == "attachment"
            assert payload == _png("blue")
