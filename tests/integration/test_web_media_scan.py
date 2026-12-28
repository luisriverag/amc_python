"""Read-only background scans belong to one editor and one catalog revision."""

import time
from threading import Event

from test_web_editor import editor_server, field, login

from amc import web_workflows
from amc.application import CatalogService
from amc.model import Movie

PATH = "/manage/media"


def start(request, cookie, csrf):
    status, _, page = request(
        PATH,
        cookie=cookie,
        form={
            "csrf": csrf,
            "background": "1",
            "folder": ".",
            "extensions": "mkv",
            "extraction": "skip",
        },
    )
    assert status == 200 and b"<progress " in page and b"data-poll" in page
    return {"csrf": csrf, "scan": field(page, "scan")}


def test_background_media_progress_and_cancellation(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Original"))
    for name in ("Alien & Co.mkv", "Other.mkv"):
        (tmp_path / name).write_bytes(b"fixture")
    before = service.path.read_bytes()
    reading, release, finished = Event(), Event(), Event()
    seen = []
    original = web_workflows.movie_from_media

    def pause(path, **kwargs):
        seen.append(path.name)
        reading.set()
        assert release.wait(5)
        return original(path, **kwargs)

    monkeypatch.setattr(web_workflows, "movie_from_media", pause)
    from amc.web_scan import Scan

    update = Scan.update

    def observe(self, *args):
        try:
            update(self, *args)
        finally:
            if self.cancel.is_set():
                finished.set()

    monkeypatch.setattr(Scan, "update", observe)
    with editor_server(service, media_root=tmp_path) as request:
        owner, csrf = login(request)
        stranger, token = login(request)
        try:
            form = start(request, owner, csrf)
            assert reading.wait(3)
            assert b"Original" in request("/", cookie=owner)[2]
            pending = request(PATH, cookie=owner)[2]
            assert b"Alien &amp; Co.mkv" in pending and b"max='2'" in pending
            assert form["scan"].encode() not in request(PATH, cookie=stranger)[2]
            stop = {**form, "cancel": "1"}
            assert request(PATH, cookie=stranger, form={**stop, "csrf": token})[0] == 422
            assert request(PATH, cookie=owner, form=stop)[0] == 303
            assert request(PATH, cookie=owner, form=form)[0] == 422
        finally:
            release.set()
        assert finished.wait(2)
        assert seen == ["Alien & Co.mkv"]
        assert service.path.read_bytes() == before


def test_scan_review_version_logout_and_apply(tmp_path):
    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Original"))
    (tmp_path / "Film.mkv").write_bytes(b"fixture")
    with editor_server(service, media_root=tmp_path) as request:
        owner, csrf = login(request)
        scan = start(request, owner, csrf)
        service.add(Movie(title="External"))
        assert request(PATH, cookie=owner, form=scan)[0] == 422
        scan = start(request, owner, csrf)
        assert request("/logout", cookie=owner, form={"csrf": csrf})[0] == 303
        owner, csrf = login(request)
        assert request(PATH, cookie=owner, form={**scan, "csrf": csrf})[0] == 422
        scan = start(request, owner, csrf)
        status, body = _collect(request, owner, PATH, scan)
        assert status == 200 and b"id='import-review-form'" in body
        assert b"Film" in body and len(CatalogService(service.path).catalog) == 2
        assert request(PATH, cookie=owner, form=scan)[0] == 422
        apply = {"csrf": csrf, "preview": field(body, "preview")}
        assert request("/manage/apply", cookie=owner, form=apply)[0] == 303
        assert len(CatalogService(service.path).catalog) == 3


def _background(request, cookie, csrf, path, **values):
    form = {"csrf": csrf, "background": "1", **values}
    status, _, page = request(path, cookie=cookie, form=form)
    assert status == 200 and b"data-poll" in page and b"Cancel preview" in page
    assert f"action='{path}'".encode() in page
    return {"csrf": csrf, "scan": field(page, "scan")}


def _collect(request, cookie, path, form):
    for _ in range(100):
        status, _, body = request(path, cookie=cookie, form=form)
        if b"data-poll" not in body:
            return status, body
        time.sleep(0.01)
    raise AssertionError("Preview did not finish")


def test_rescan_progress_is_route_bound_and_stops_before_second_file(tmp_path, monkeypatch):
    from amc import rescan
    from amc.web_scan import Scan

    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Original"))
    for name in ("Alien & Co.mkv", "Other.mkv"):
        (tmp_path / name).write_bytes(b"fixture")
    before = service.path.read_bytes()
    reading, release, stopped = Event(), Event(), Event()
    seen = []
    original = rescan.movie_from_media
    checkpoint = Scan.checkpoint

    def pause(path, **kwargs):
        seen.append(path.name)
        reading.set()
        assert release.wait(10)
        return original(path, **kwargs)

    def observe(self):
        if self.cancel.is_set():
            stopped.set()
        checkpoint(self)

    monkeypatch.setattr(Scan, "checkpoint", observe)
    monkeypatch.setattr(rescan, "movie_from_media", pause)
    path = "/manage/rescan"
    with editor_server(service, media_root=tmp_path) as request:
        owner, csrf = login(request)
        stranger, other = login(request)
        try:
            assert b"Preview in background" in request(path, cookie=owner)[2]
            form = _background(request, owner, csrf, path)
            assert reading.wait(3)
            assert b"Original" in request("/", cookie=owner)[2]
            pending = request(path, cookie=owner)[2]
            assert b"Alien &amp; Co.mkv" in pending and b"max='2'" in pending
            assert b"Check progress" in request("/manage", cookie=owner)[2]
            assert form["scan"].encode() not in request(path, cookie=stranger)[2]
            stop = {**form, "cancel": "1"}
            assert request(path, cookie=stranger, form={**stop, "csrf": other})[0] == 422
            assert request("/manage/media", cookie=owner, form=stop)[0] == 422
            assert request("/manage/clean", cookie=owner, form=stop)[0] == 422
            assert request(path, cookie=owner, form={**stop, "csrf": "bad"})[0] == 403
            assert request(path, cookie=owner, form=stop)[0] == 303
            assert request(path, cookie=owner, form=form)[0] == 422
        finally:
            release.set()
        assert stopped.wait(3)
        assert seen == ["Alien & Co.mkv"]
        assert service.path.read_bytes() == before


def test_background_maintenance_only_stages_reviews_and_rechecks_inputs(tmp_path):
    from amc.backups import list_copies
    from amc.storage import load

    service = CatalogService(tmp_path / "demo.json")
    service.add(Movie(title="Film", director="Original", file_path="lost/Film.mkv"))
    service.replace(1, Movie(title="Film", director="later", file_path="lost/Film.mkv"))
    copy = next(c for c in list_copies(service.path, nearby_only=True) if c.kind == "previous")
    clip = tmp_path / "Film.mkv"
    clip.write_bytes(b"movie")
    before = service.path.read_bytes()
    with editor_server(service, media_root=tmp_path) as request:
        owner, csrf = login(request)
        for path, fields, expected in [
            ("/manage/rescan", {}, b"Relink"),
            ("/manage/rollback", {"backup": copy.key}, b"Original"),
            (
                "/manage/clean",
                {"field_director": "1", "mode": "Title case", "numbers": "1"},
                b"Later",
            ),
        ]:
            page = request(path, cookie=owner)[2]
            form = _background(
                request,
                owner,
                csrf,
                path,
                catalog_revision=field(page, "catalog_revision"),
                **fields,
            )
            status, review = _collect(request, owner, path, form)
            assert status == 200 and expected in review and b"Confirm changes" in review
            assert service.path.read_bytes() == before
            assert request(path, cookie=owner, form=form)[0] == 422
            apply = {
                "csrf": csrf,
                "preview": field(review, "preview"),
                "pick_0": "1",
                "confirm": "1",
            }
            if path == "/manage/rescan":
                clip.write_bytes(b"changed")
            if path == "/manage/rollback":
                copy.path.write_bytes(copy.path.read_bytes() + b" ")
            if path == "/manage/clean":
                assert request("/manage/apply", cookie=owner, form=apply)[0] == 303
                assert load(service.path).get(1).director == "Later"
            else:
                assert request("/manage/apply", cookie=owner, form=apply)[0] == 422
                assert service.path.read_bytes() == before


def test_background_health_report_is_private_current_and_repairable(tmp_path):
    from amc.storage import load

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Alien", picture="broken.png"))
    path = "/manage/health"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert b"Check catalog health in background" in request("/manage", cookie=cookie)[2]
        form = _background(request, cookie, csrf, path)
        service.add(Movie(title="External"))
        assert request(path, cookie=cookie, form=form)[0] == 422
        form = _background(request, cookie, csrf, path)
        status, report = _collect(request, cookie, path, form)
        assert status == 200 and b"broken.png" in report and b"Fix link" in report
        assert request(path, cookie=cookie, form=form)[0] == 422
        fix = {
            "csrf": csrf,
            "catalog_revision": field(report, "catalog_revision"),
            "repair_number": "1",
            "clear_picture": "1",
        }
        assert request(path, cookie=cookie, form=fix)[0] == 303
        assert not load(service.path).get(1).picture


def test_background_health_cancel_and_failure_do_not_publish_paths(tmp_path, monkeypatch):
    from amc.picture_access import PictureAccess

    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title="<Alien>", picture="one.png"), Movie(title="Movie", picture="two.png")]
    )
    before = service.path.read_bytes()
    reading, release, stopped = Event(), Event(), Event()
    seen = []

    def pause(self, link, names=None):
        seen.append(link)
        reading.set()
        assert release.wait(10)
        return None

    path = "/manage/health"
    with editor_server(service) as request:
        owner, csrf = login(request)
        monkeypatch.setattr(PictureAccess, "find", pause)
        from amc import web_health

        original = web_health.inspect

        def observe(*args, **kwargs):
            try:
                return original(*args, **kwargs)
            finally:
                stopped.set()

        monkeypatch.setattr(web_health, "inspect", observe)
        try:
            form = _background(request, owner, csrf, path)
            assert reading.wait(3)
            pending = request(path, cookie=owner)[2]
            assert b"&lt;Alien&gt;" in pending and b"0 of 2 movies processed" in pending
            status, headers, _ = request(path, cookie=owner, form={**form, "cancel": "1"})
            assert status == 303 and headers["Location"] == "/manage"
        finally:
            release.set()
        assert stopped.wait(3) and seen == ["one.png"]

        def fail(*args):
            raise OSError("private /home/secret")

        monkeypatch.setattr(PictureAccess, "find", fail)
        form = _background(request, owner, csrf, path)
        status, body = _collect(request, owner, path, form)
        assert status == 422 and b"secret" not in body and b"Could not finish" in body
        assert service.path.read_bytes() == before


def test_cleanup_preview_can_be_cancelled_in_browser(tmp_path, monkeypatch):
    import shutil

    import pytest
    from test_access_table import web_server

    from amc import web_maintenance

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original", director="first"))
    before = service.path.read_bytes()
    release, reading, stopped = Event(), Event(), Event()
    original = web_maintenance.clean_values

    def pause(*args, **kwargs):
        progress = kwargs["progress"]

        def slow(*values):
            progress(*values)
            reading.set()
            assert release.wait(20)
            try:
                progress(*values)
            finally:
                stopped.set()

        kwargs["progress"] = slow
        return original(*args, **kwargs)

    monkeypatch.setattr(web_maintenance, "clean_values", pause)

    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(6000)
        try:
            page.goto(base + "/login")
            page.locator("[name=secret]").fill("test-editor-secret")
            page.locator("[name=secret]").press("Enter")
            page.wait_for_url(base + "/")
            path = base + "/manage/clean"
            page.goto(path + "?numbers=1")
            page.locator("[name=field_director]").check()
            page.locator("[name=mode]").select_option("Title case")
            assert page.locator("[name=background]").is_checked()
            page.get_by_role("button", name="Preview", exact=True).click()
            assert reading.wait(3)
            page.get_by_label("Refresh automatically").uncheck()
            page.goto(path)
            assert not page.get_by_label("Refresh automatically").is_checked()
            assert "Original" in page.locator(".job-status").inner_text()
            clock = page.locator(".job-status time")
            playwright.expect(clock).not_to_have_text(clock.inner_text())
            page.get_by_role("button", name="Cancel preview").click()
            page.locator("[name=field_director]").wait_for()
        finally:
            release.set()
            browser.close()
        assert stopped.wait(2)
        assert before == service.path.read_bytes()
