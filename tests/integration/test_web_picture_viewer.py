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
        page.keyboard.press("+")
        assert viewer.locator("output").inner_text() == "125%"
        page.keyboard.press("0")
        assert viewer.locator("output").inner_text() == "100%"
        with page.expect_download() as downloaded:
            viewer.get_by_text("Download picture").click()
        assert downloaded.value.path().read_bytes() == png()
        page.keyboard.press("Escape")
        viewer.wait_for(state="detached")
        assert opener.evaluate("el => el === document.activeElement")
        page.locator("#movie-1").click()
        page.wait_for_url(base + "/movie/1?**")
        page.locator("button.open-picture").first.click()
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
