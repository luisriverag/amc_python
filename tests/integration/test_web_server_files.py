"""The approved server chooser shares no media bytes or hidden filenames."""

import json
import shutil

import pytest
from test_access_table import sign_in, web_server
from test_web_editor import _png

from amc.application import CatalogService
from amc.model import Movie
from amc.supplementary import paste_extras


def test_server_files_confined_and_paged(tmp_path):
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(title="Movie"))
    root = tmp_path / "media"
    folder = root / "Video"
    folder.mkdir(parents=True)
    for n in range(101):
        (folder / f"Title-{n:03}.MP4").write_bytes(b"movie contents")
    (tmp_path / "hidden.mp4").write_bytes(b"other")
    (folder / ".private.mp4").write_bytes(b"other")
    (folder / "cover.jpg").write_bytes(b"artwork")
    (folder / "private.txt").write_bytes(b"secret")
    try:
        (root / "outside").symlink_to(tmp_path, target_is_directory=True)
        (folder / "outside.mp4").symlink_to(tmp_path / "hidden.mp4")
    except OSError:
        pass
    with web_server(service.path, media_root=root) as (_, request):
        path = "/manage/media-files"
        assert request(path)[0] == 403
        cookie = sign_in(request)

        def get(query):
            status, headers, body = request(path + "?" + query, cookie=cookie)
            assert status == 200 and headers["Cache-Control"] == "no-store"
            assert b"private" not in body and b"movie contents" not in body
            assert str(tmp_path).encode() not in body
            return json.loads(body)

        for folder_name in (
            "../",
            "outside",
            "/tmp",
            "C:/video",
            ".private",
            "%5c%5chost",
            "foo%00",
        ):
            assert request(path + "?folder=" + folder_name, cookie=cookie)[0] == 422
        assert get("kind=folder")["entries"] == [{"name": "Video", "directory": True, "value": ""}]
        listing = get("folder=Video")
        assert len(listing["entries"]) == 100 and listing["pages"] == 2
        second = get("folder=Video&page=2")
        assert len(second["entries"]) == 1
        assert second["entries"][0]["value"] == str(
            root.relative_to(tmp_path) / "Video" / "Title-100.MP4"
        )
        assert get("folder=Video&q=title-100")["entries"] == second["entries"]
        assert [e["name"] for e in get("kind=picture&folder=Video")["entries"]] == ["cover.jpg"]


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires Chromium")
def test_dock_media_picker_and_repair_review(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(
        paste_extras(
            Movie(title="First", picture="old/One.png"),
            [{"title": "Trailer", "url": "Trailer.webm"}],
            xml=False,
        )
    )
    service.add(Movie(title="Second", picture="old/Two.png"))
    folder = tmp_path / "Media"
    folder.mkdir()
    clip = folder / "Trailer.webm"
    clip.write_bytes(b"trailer")
    for color, name in [("red", "One"), ("blue", "Two")]:
        (folder / f"{name}.png").write_bytes(_png(color))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(base_url=f"http://127.0.0.1:{request.port}")
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url("/")
        page.locator("[data-tool=dock]").click()
        dock = page.locator("aside.movie-dock")
        dock.locator(".media-info").wait_for(state="attached")
        assert dock.locator("[data-server-for=file_path]").count() == 1
        dock.locator("[data-dock-extras]").click()
        extra = page.locator(".extras-dock")
        extra.get_by_text("Open", exact=True).first.click()
        player = extra.locator("#local-media")
        player.locator("summary").click()
        player.locator("#local-file").set_input_files(clip)
        video = player.locator("video")
        assert video.get_attribute("src").startswith("blob:")
        player.locator("button").click()
        assert video.get_attribute("src") is None
        extra.locator("[data-server-for=url]").click()
        chooser = page.locator(".media-browser")
        chooser.get_by_text("Media /", exact=True).click()
        chooser.get_by_text("Trailer.webm", exact=True).click()
        assert extra.locator("[name=url]").input_value() == str(clip.relative_to(tmp_path))
        page.on("dialog", lambda dialog: dialog.accept())
        extra.press("Escape")
        page.goto("/manage/media")
        page.locator("[data-server-for=folder]").click()
        chooser.get_by_text("Media /", exact=True).click()
        chooser.get_by_text("Use this folder").click()
        assert page.locator("[name=folder]").input_value() == "Media"
        page.set_viewport_size({"width": 360, "height": 780})
        page.goto("/manage/health")
        page.locator("[value=preview_links]").click()
        assert page.locator(".link-repairs img").first.evaluate(
            "async img => {await img.decode(); return img.naturalWidth > 0}"
        )
        page.get_by_text("Clear visible", exact=True).click()
        assert page.locator("[value=apply_links]").is_disabled()
        page.get_by_placeholder("Filter repairs").fill("Second")
        page.get_by_text("Select visible", exact=True).click()
        assert not page.locator("[name=link_1]").is_checked()
        assert page.locator("[name=link_2]").is_checked()
        page.get_by_text("Invert visible", exact=True).click()
        assert page.locator("[value=apply_links]").is_disabled()
        assert not errors
        browser.close()
