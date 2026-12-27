"""Private background imports can be cancelled or collected once."""

import time
from threading import Event

import pytest
from test_web_editor import editor_server, field, login
from test_web_sqlite import snapshot as snapshot

from amc import web_scan, web_workflows
from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load

PATH = "/manage/import"


def test_database_status_does_not_consume_or_publish_results(tmp_path, snapshot):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    with editor_server(service) as request:
        owner, csrf = login(request)
        stranger, other = login(request)
        status, _, page = request(
            PATH,
            cookie=owner,
            form={
                "csrf": csrf,
                "background": "1",
                "sqlite_table": "Local films",
                "csv_columns": "Film name=title\nYear=year",
            },
            files={"catalog": ("local.sqlite", snapshot)},
        )
        assert status == 200
        token = field(page, "scan")
        poll = {"csrf": csrf, "scan": token}
        assert b"class='running-jobs'" in request("/", cookie=owner)[2]
        assert b"class='running-jobs'" not in request("/", cookie=stranger)[2]
        assert request(PATH, cookie=stranger, form={**poll, "csrf": other})[0] == 422
        for _ in range(100):
            body = request(PATH, cookie=owner, form={**poll, "status_only": "1"})[2]
            if b"data-ready='1'" in body:
                break
            time.sleep(0.02)
        assert b"data-ready='1'" in body and b"One, &quot;film&quot;" not in body
        assert (
            b"data-ready='1'" in request(PATH, cookie=owner, form={**poll, "status_only": "1"})[2]
        )
        review = request(PATH, cookie=owner, form=poll)[2]
        assert b"One, &quot;film&quot;" in review
        assert request(PATH, cookie=owner, form=poll)[0] == 422
        assert len(load(service.path)) == 1
        assert (
            request(
                "/manage/apply",
                cookie=owner,
                form={"csrf": csrf, "preview": field(review, "preview")},
            )[0]
            == 303
        )
        assert len(load(service.path)) == 3


@pytest.mark.parametrize("kind", ["csv", "jellyfin"])
def test_cancel_private_import_at_checkpoint(tmp_path, monkeypatch, kind):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    before = service.path.read_bytes()
    started, release, stopped = Event(), Event(), Event()
    original = web_scan.Scan.update

    def pause(self, done, total, name, phase=""):
        if done == 1:
            started.set()
            assert release.wait(5)
        try:
            original(self, done, total, name, phase)
        except InterruptedError:
            stopped.set()
            raise

    monkeypatch.setattr(web_scan.Scan, "update", pause)

    def library(*, posters, job):
        job.update(1, 0, "", "jellyfin")
        raise AssertionError

    monkeypatch.setattr(web_workflows, "read_jellyfin", library)
    with editor_server(service) as request:
        owner, csrf = login(request)
        form = {"csrf": csrf, "background": "1"}
        files = {}
        if kind == "csv":
            files["catalog"] = ("movies.csv", b"Title,Year\nExample,2020\nSecond,2021\n")
        else:
            form["import_from"] = "jellyfin"
        try:
            status, _, page = request(PATH, cookie=owner, form=form, files=files)
            assert status == 200 and started.wait(3)
            poll = {"csrf": csrf, "scan": field(page, "scan")}
            assert request(PATH, cookie=owner, form={**poll, "cancel": "1"})[0] == 303
            assert request(PATH, cookie=owner, form=poll)[0] == 422
        finally:
            release.set()
        assert stopped.wait(2)
        assert service.path.read_bytes() == before
