"""Authenticated local NFO previews are read-only and bound to the reviewed catalog."""

from threading import Event

import pytest
from test_web_editor import editor_server, field, login
from test_web_media_scan import _background, _collect

from amc import web_nfo
from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load

PATH = "/manage/import-nfo"


@pytest.fixture
def library(tmp_path):
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    service = CatalogService(catalog / "movies.json")
    service.add(Movie(title="Original"))
    root = tmp_path / "media"
    root.mkdir()
    (root / "First.NFO").write_text("<movie><title>First &amp; Last</title></movie>")
    extra = root / "extra"
    extra.mkdir()
    (extra / "Second.xml").write_text("<movie><title>Second</title></movie>")
    (extra / "Bad & File.nfo").write_text("private parser error")
    (tmp_path / "outside.nfo").write_text("<movie><title>Outside</title></movie>")
    return service, root


def test_background_nfo_preview_stages_only_reviewed_movies(library):
    service, root = library
    before = service.path.read_bytes()
    with editor_server(service, media_root=root) as request:
        owner, csrf = login(request)
        stranger, other = login(request)
        page = request(PATH, cookie=owner)[2]
        assert b"Preview in background" in page
        form = _background(
            request,
            owner,
            csrf,
            PATH,
            folder=".",
            recursive="1",
            action="preview",
            catalog_revision=field(page, "catalog_revision"),
        )
        status, review = _collect(request, owner, PATH, form)
        assert status == 200 and b"First &amp; Last" in review and b"Second" in review
        assert b"Bad &amp; File.nfo" in review and b"private parser error" not in review
        assert b"2 movie(s) in 3 file(s)" in review
        assert service.path.read_bytes() == before
        assert request(PATH, cookie=owner, form=form)[0] == 422
        commit = {"csrf": csrf, "preview": field(review, "preview"), "action": "import"}
        assert request(PATH, cookie=stranger, form={**commit, "csrf": other})[0] == 422
        assert request(PATH, cookie=owner, form={**commit, "csrf": "wrong"})[0] == 403
        # The reviewed records are authoritative. A changed folder must never get silently rescanned.
        (root / "First.NFO").write_text("<movie><title>New</title></movie>")
        (root / "extra" / "Second.xml").unlink()
        status, _, body = request(PATH, cookie=owner, form=commit)
        assert status == 200 and b"Imported 2 movie(s)" in body
        assert [movie.title for movie in load(service.path)] == [
            "Original",
            "First & Last",
            "Second",
        ]
        assert request(PATH, cookie=owner, form=commit)[0] == 422


def test_nfo_cancellation_interrupts_between_files(library, monkeypatch):
    service, root = library
    entered, release, stopped = Event(), Event(), Event()
    seen = []
    before = service.path.read_bytes()
    original = web_nfo._read

    def pause(path, metadata, job):
        seen.append(path.name)
        entered.set()
        assert release.wait(10)
        try:
            return original(path, metadata, job)
        except InterruptedError:
            stopped.set()
            raise

    monkeypatch.setattr(web_nfo, "_read", pause)
    with editor_server(service, media_root=root) as request:
        owner, csrf = login(request)
        visitor, other = login(request)
        try:
            form = _background(request, owner, csrf, PATH, folder=".", recursive="1")
            assert entered.wait(3)
            assert b"Original" in request("/", cookie=owner)[2]
            pending = request(PATH, cookie=owner)[2]
            assert b"First.NFO" in pending and b"0 of 3 files processed" in pending
            assert form["scan"].encode() not in request(PATH, cookie=visitor)[2]
            cancel = {**form, "cancel": "1"}
            assert request("/manage/media", cookie=owner, form=cancel)[0] == 422
            assert request(PATH, cookie=visitor, form={**cancel, "csrf": other})[0] == 422
            status, headers, _ = request(PATH, cookie=owner, form=cancel)
            assert status == 303 and headers["Location"] == PATH
            assert request(PATH, cookie=owner, form=form)[0] == 422
        finally:
            release.set()
        assert stopped.wait(3) and seen == ["First.NFO"]
        assert service.path.read_bytes() == before


def test_nfo_stale_catalog_and_discarded_preview(library):
    service, root = library
    with editor_server(service, media_root=root) as request:
        cookie, csrf = login(request)
        job = _background(request, cookie, csrf, PATH, folder=".")
        service.add(Movie(title="External"))
        assert request(PATH, cookie=cookie, form=job)[0] == 422
        for stale in (False, True):
            status, _, body = request(
                PATH, cookie=cookie, form={"csrf": csrf, "action": "preview", "folder": str(root)}
            )
            assert status == 200 and b"Second" not in body
            commit = {"csrf": csrf, "preview": field(body, "preview"), "action": "import"}
            if stale:
                service.add(Movie(title="Updated"))
            else:
                assert request(PATH, cookie=cookie, form={**commit, "action": "cancel"})[0] == 303
            assert request(PATH, cookie=cookie, form=commit)[0] == 422
        assert len(load(service.path)) == 3


def test_nfo_authorized_folders_only_and_direct_import(library, tmp_path):
    service, root = library
    (root / "escape.nfo").symlink_to(tmp_path / "outside.nfo")
    (root / "escape").symlink_to(tmp_path, target_is_directory=True)
    (service.path.parent / "copy.nfo").write_text("<movie><title>Copy</title></movie>")
    with editor_server(service, media_root=root) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "action": "import", "recursive": "1"}
        for path in ("..", str(tmp_path), "escape", "missing", ""):
            assert request(PATH, cookie=cookie, form={**form, "folder": path})[0] == 422
        assert request(PATH, cookie=cookie, form={**form, "folder": "."})[0] == 200
        assert (
            request(PATH, cookie=cookie, form={**form, "folder": str(service.path.parent)})[0]
            == 200
        )
        assert [movie.title for movie in load(service.path)] == [
            "Original",
            "First & Last",
            "Second",
            "Copy",
        ]


def test_nfo_browser_auto_review_and_discard(library):
    import shutil

    from test_access_table import web_server

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service, _ = library
    before = service.path.read_bytes()
    (service.path.parent / "Local.nfo").write_text("<movie><title>Local film</title></movie>")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(10000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + PATH)
        assert page.get_by_label("Preview in background").is_checked()
        page.get_by_role("button", name="Preview", exact=True).click()
        page.locator(".job-status").wait_for()
        page.locator("form[data-poll]").wait_for(state="detached")
        page.locator("main li", has_text="Local film").wait_for()
        assert before == service.path.read_bytes()
        page.get_by_role("button", name="Cancel preview", exact=True).click()
        page.get_by_label("Preview in background").wait_for()
        assert before == service.path.read_bytes()
        browser.close()
