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
    for name in ("<Alien>.mkv", "Other.mkv"):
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
            assert b"&lt;Alien&gt;.mkv" in pending and b"max='2'" in pending
            assert form["scan"].encode() not in request(PATH, cookie=stranger)[2]
            stop = {**form, "cancel": "1"}
            assert request(PATH, cookie=stranger, form={**stop, "csrf": token})[0] == 422
            assert request(PATH, cookie=owner, form=stop)[0] == 303
            assert request(PATH, cookie=owner, form=form)[0] == 422
        finally:
            release.set()
        assert finished.wait(2)
        assert seen == ["<Alien>.mkv"]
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
        for _ in range(100):
            status, _, body = request(PATH, cookie=owner, form=scan)
            assert status == 200
            if b"import-review-form" in body:
                break
            time.sleep(0.02)
        assert b"Film" in body and len(CatalogService(service.path).catalog) == 2
        assert request(PATH, cookie=owner, form=scan)[0] == 422
        apply = {"csrf": csrf, "preview": field(body, "preview")}
        assert request("/manage/apply", cookie=owner, form=apply)[0] == 303
        assert len(CatalogService(service.path).catalog) == 3
