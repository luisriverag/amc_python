"""Media stays on the visitor's device and the player needs an explicit choice."""

import shutil
import subprocess

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie


def test_local_media_uses_only_visible_media_paths(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Private", extras={"media_path": "private.mp4"}),
            Movie(title="Script", file_path="code.js"),
            Movie(title="Remote", file_path="https://example.test/film.mp4"),
            Movie(title="Film", file_path="John's <Movie>.mp4"),
        ]
    )
    with web_server(service.path) as (_, request):
        for number in range(1, 4):
            page = request(f"/movie/{number}")[2]
            assert b"id='local-media'" not in page and b"private.mp4" not in page
        status, headers, page = request("/movie/4?movie_view=template")
        assert status == 200 and "media-src blob:;" in headers["Content-Security-Policy"]
        assert b"data-path='John&#x27;s &lt;Movie&gt;.mp4'" in page
        assert request("/media/4")[0] == 404


@pytest.mark.skipif(
    not shutil.which("chromium") or not shutil.which("ffmpeg"),
    reason="requires Chromium and FFmpeg",
)
def test_folder_media_selection_stays_local_and_requires_play(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(
        Movie(title="Film", url="https://example.com/film", file_path=r"C:\Media\A\film.webm")
    )
    root = tmp_path / "videos"
    for folder in ("A", "B"):
        (root / folder).mkdir(parents=True)
    clip = root / "A" / "film.webm"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=32x32:d=2",
            "-c:v",
            "libvpx",
            "-threads",
            "1",
            str(clip),
        ],
        check=True,
    )
    (root / "B" / "film.webm").write_bytes(b"not media")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(5000)
        page.goto(base + "/movie/1")
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.get_by_text("Copy URL", exact=True).click()
        page.get_by_text("Copied", exact=True).wait_for()
        assert page.evaluate("navigator.clipboard.readText()") == "https://example.com/film"
        panel = page.locator("#local-media")
        panel.locator("summary").click()
        requests = []
        page.on("request", lambda req: requests.append(req) if req.method != "GET" else None)
        single = panel.locator("#local-file")
        single.set_input_files(service.path)
        status = panel.locator("[role=status]")
        assert "No matching filename" in status.inner_text()
        folder = panel.locator("#local-folder")
        folder.set_input_files(root)
        video = panel.locator("video")
        video.wait_for()
        assert "A/film.webm" in status.inner_text()
        page.wait_for_function("document.querySelector('video').readyState >= 1")
        assert video.evaluate("el => el.controls && el.paused && el.src.startsWith('blob:')")
        video.evaluate("el => el.play()")
        assert video.evaluate("el => !el.paused")
        panel.locator("button").click()
        assert video.is_hidden() and video.get_attribute("src") is None
        (root / "A").rename(root / "C")
        folder.set_input_files(root)
        assert "Several files match" in status.inner_text()
        assert video.is_hidden() and not requests
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/new")
        requests.clear()
        info = page.locator(".media-info")
        info.locator("summary").click()
        info.get_by_label("Read duration", exact=False).check()
        info.locator("input[type=file]").set_input_files(root / "C" / "film.webm")
        info.locator("button").click()
        page.wait_for_function("document.querySelector('[name=resolution]').value === '32x32'")
        assert page.locator("[name=length]").input_value() == "1"
        assert not requests
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_local_media_browse_uses_only_filename(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Film", url="file:///private/My%20Film.mp4"))
    clip = tmp_path / "example.webm"
    clip.write_bytes(b"private media contents")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        body = request("/movie/1")[2]
        assert b"data-path='My Film.mp4'" in body and b"/private/" not in body
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/1")
        for name in ("url", "file_path"):
            field = page.locator(f".editor-form [name={name}]")
            picker = field.locator("xpath=../following-sibling::label[1]/input[@type='file']")
            assert picker.get_attribute("name") is None
            picker.set_input_files(clip)
            assert field.input_value() == "example.webm"
        with page.expect_request(lambda r: r.method == "POST") as posted:
            page.locator(".editor-actions button:not([type=button])").first.click()
        assert "private media contents" not in posted.value.post_data
        assert str(tmp_path) not in posted.value.post_data
        browser.close()
