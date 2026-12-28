"""Private clipboard, reviewed paste, and docked editing."""

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.web_clipboard import Clipboards
from amc.web_edit import movie_revision


def test_private_clipboard_and_stale_review(tmp_path):
    service = CatalogService(tmp_path / "test.json")
    first, second = service.add_many(
        [Movie(title="First"), Movie(title="Second", director="Blake")]
    )
    clips = Clipboards()

    def perform(operation, session="a", **params):
        return clips.perform(service, session, dict(operation=operation, **params))

    perform("copy", select_1=movie_revision(first))
    with pytest.raises(ValueError, match="Copy movies"):
        perform("preview", "b")
    target = {"select_2": movie_revision(second)}
    review = perform("fields", **target)
    assert (2, "director", "Blake", "") in review["differences"]
    with pytest.raises(ValueError, match="Fields changed"):
        perform("apply", token=review["token"], chosen="2.number", **target)
    perform("apply", token=review["token"], chosen="2.director", **target)
    assert service.catalog.get(2).director == ""
    assert service.catalog.get(2).title == "Second"
    with pytest.raises(ValueError, match="selection changed"):
        perform("apply", token=review["token"], chosen="2.title", **target)
    perform("cut", select_1=movie_revision(first), confirm="1")
    with pytest.raises(ValueError, match="Clipboard changed"):
        perform("paste", token=review["token"])
    perform("paste", token=perform("preview")["token"])
    assert [movie.title for movie in service.catalog] == ["Second", "First"]
    clips.forget("a", everyone=False)
    with pytest.raises(ValueError, match="Copy movies"):
        perform("preview")


def test_dock_and_clipboard(tmp_path):
    import shutil
    from http.server import ThreadingHTTPServer
    from threading import Thread

    from amc.web import CatalogWebState, handler_for
    from amc.web_edit import EditorAuth

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "test.json")
    service.add_many([Movie(title="First"), Movie(title="Second")])
    state = CatalogWebState(service.path, auth=EditorAuth("test-editor-secret"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with playwright.sync_playwright() as driver:
                browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
                page = browser.new_page()
                errors = []
                page.on("pageerror", errors.append)
                page.set_default_timeout(7000)
                base = f"http://127.0.0.1:{server.server_port}"
                page.goto(base + "/login")
                page.locator("[name=secret]").fill("test-editor-secret")
                page.locator("[name=secret]").press("Enter")
                page.wait_for_url(base + "/")
                page.locator("#movie-1").focus()
                page.locator("[data-tool=dock]").click()
                field = page.locator(".movie-dock [name=title]")
                field.fill("First changed")
                page.locator(".movie-dock").get_by_text("Save and next").click()
                page.wait_for_selector(".movie-dock [name=title][value=Second]")
                page.keyboard.press("Escape")
                assert state.current().catalog.get(1).title == "First changed"

                page.locator("#movie-2").focus()
                page.keyboard.press("Control+c")
                page.wait_for_selector(".movie-strip output")
                page.keyboard.press("Control+v")
                page.locator(".movie-dock button").first.click()
                page.wait_for_selector("#movie-3")
                assert state.current().catalog.get(3).title == "Second"
                state.current().add_many([Movie(title=f"Film {n}") for n in range(4, 27)])
                page.goto(base + "/?size=25&sort=number")
                page.locator("#movie-25").focus()
                page.locator("[data-tool=dock]").click()
                page.locator(".movie-dock").get_by_text("Save and next").click()
                page.wait_for_selector('.movie-dock [name=title][value="Film 26"]')
                assert "page=2" in page.url
                assert not errors
                browser.close()
        finally:
            server.shutdown()
