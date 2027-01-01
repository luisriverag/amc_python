"""Optional Chromium tests for opening and pasting local movie pictures."""

import shutil

import pytest
from test_access_table import png, web_server

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_picture_viewer_and_confirmed_clipboard_paste(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    (tmp_path / "film.png").write_bytes(png())
    service.add(Movie(title="Film", picture="film.png"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(5000)
        page.goto(base + "/?layout=Posters")
        opener = page.locator("button.open-picture").first
        opener.press("Enter")
        viewer = page.locator("#picture-viewer")
        viewer.get_by_text("100%").wait_for()
        viewer.get_by_role("button", name="Picture details").click()
        viewer.locator(".picture-info").filter(has_text="PNG").wait_for()
        assert "4 × 4 px · /poster/1" in viewer.locator(".picture-info").inner_text()
        viewer.get_by_role("button", name="Actual size").click()
        page.keyboard.press("+")
        assert viewer.locator("output").inner_text() == "125%"
        page.keyboard.press("0")
        assert viewer.locator("output").inner_text() == "100%"
        with page.expect_download() as downloaded:
            viewer.get_by_text("Download picture").click()
        assert downloaded.value.path().read_bytes() == png()
        assert downloaded.value.suggested_filename == "Film.png"
        page.keyboard.press("Escape")
        viewer.wait_for(state="detached")
        assert opener.evaluate("el => el === document.activeElement")
        page.locator("#movie-1").click()
        page.wait_for_url(base + "/movie/1?**")
        page.locator("button.open-picture").first.click()
        viewer.locator(".picture-info").filter(has_text="PNG").wait_for()
        viewer.get_by_role("button", name="Picture details").click()
        assert viewer.locator(".picture-info").is_hidden()
        viewer.get_by_role("button", name="Fit to window").click()
        viewer.get_by_role("button", name="Close").click()
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/?columns=poster,title")
        page.evaluate("""() => {
          Object.defineProperty(navigator, "clipboard", {configurable: true, value: {
            write: async items => { window.savedPictures = items; },
            read: async () => window.savedPictures
          }});
          window.alert = text => { window.lastAlert = text; };
          enhancePictures(document.querySelector("#catalog-keyboard"));
        }""")
        assert page.locator("button.open-picture").count() == 1
        page.locator("button.open-picture").first.click()
        viewer.get_by_role("button", name="Copy picture").click()
        page.wait_for_function("window.lastAlert === 'Picture copied'")
        viewer.get_by_role("button", name="Close").click()
        viewer.wait_for(state="detached")
        assert not page.locator("[name=select_1]").is_checked()
        before = service.path.read_bytes()
        page.evaluate("document.getElementById('picture-drop').dataset.storage = 'embedded'")
        paste = """(el, bytes) => {
          const data = new DataTransfer();
          data.items.add(new File([new Uint8Array(bytes)], "new.png", {type:"image/png"}));
          el.dispatchEvent(new ClipboardEvent("paste", {bubbles:true, clipboardData:data}));
        }"""
        title = page.locator("#movie-1")
        dialog = page.locator("#picture-drop")
        title.evaluate("el => pasteCatalogPicture(el.closest('tr'))")
        dialog.locator("img").wait_for()
        assert service.path.read_bytes() == before
        dialog.get_by_text("Cancel").click()
        dialog.locator("img").wait_for(state="detached")
        assert service.path.read_bytes() == before
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
        title.evaluate("el => pasteCatalogPicture(el.closest('tr'))")
        assert title.evaluate("el => el === document.activeElement")
        title.evaluate(paste, list(png("blue")))
        with page.expect_response(lambda r: r.request.method == "POST") as response:
            dialog.get_by_text("Save picture").click()
        assert response.value.status == 303
        assert load(service.path).get(1).extras["native_picture_base64"]
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_extra_picture_clipboard_without_browser_permissions(tmp_path):
    from amc.supplementary import paste_extras, supplementary_rows

    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    (tmp_path / "still.png").write_bytes(png("blue"))
    service.add(
        paste_extras(
            Movie(title="Source"), [{"title": "Still", "picture_path": "still.png"}], xml=False
        )
    )
    service.add(paste_extras(Movie(title="Destination"), [{"title": "Target"}], xml=False))
    before = service.path.read_bytes()
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {value: undefined});
                                window.alert = text => { window.notice = text; };""")
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/1/extras/1")
        page.get_by_role("button", name="Copy picture").click()
        assert "this tab" in page.evaluate("window.notice")
        page.goto(base + "/edit/2/extras/1")
        form = page.locator("[data-extra-upload]")
        paste = form.get_by_role("button", name="Paste picture")
        preview = form.locator("img")
        paste.click()
        preview.wait_for()
        assert preview.evaluate("img => img.naturalWidth") == 4
        form.get_by_role("button", name="Cancel").click()
        assert preview.is_hidden()
        assert service.path.read_bytes() == before
        paste.click()
        preview.wait_for()
        with page.expect_navigation():
            form.get_by_role("button", name="Save picture").click()
        assert page.request.get(base + "/poster/2/extra/1").body() == png("blue")
        page.goto(base + "/edit/2/extras")
        paste.click()
        preview.wait_for()
        assert len(supplementary_rows(load(service.path).get(2))) == 1
        with page.expect_navigation():
            form.get_by_role("button", name="Create Extras").click()
        assert len(supplementary_rows(load(service.path).get(2))) == 2
        assert page.request.get(base + "/poster/2/extra/2").body() == png("blue")
        browser.close()
