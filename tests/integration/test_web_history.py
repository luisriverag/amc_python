"""Cross-session history and allowlisted catalog switching in the web editor."""

from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.web import CatalogWebState


def test_foreign_history_needs_confirmation_and_revision(tmp_path):
    service = CatalogService(tmp_path / "main.amc")
    service.add(Movie(title="First"))
    with editor_server(service) as request:
        one, a = login(request)
        two, b = login(request)
        assert request("/edit/new", form={"csrf": a, "title": "Second"}, cookie=one)[0] == 303
        page = request("/manage", cookie=two)[2]
        assert b"Another session" in page and b"1 affected" in page and b"UTC" in page
        assert one.encode() not in page and a.encode() not in page
        assert b"Another session" not in request("/manage", cookie=one)[2]
        mark = field(page, "catalog_revision")
        for form in ({"csrf": b, "catalog_revision": mark}, {"csrf": b, "shared": 1}):
            assert request("/manage/undo", form=form, cookie=two)[0] == 422
        form = {"csrf": b, "catalog_revision": mark, "shared": 1}
        assert request("/manage/undo", form=form, cookie=two)[0] == 303
        assert len(load(service.path)) == 1
        assert request("/manage/redo", form={"csrf": a}, cookie=one)[0] == 422
        assert request("/manage/redo", form={"csrf": b}, cookie=two)[0] == 303


def test_open_only_approved_files_and_scope_forms(tmp_path, monkeypatch):
    monkeypatch.setenv("AMC_WEB_CATALOG_FILES", "copy.amc,empty.json,link.amc")
    service = CatalogService(tmp_path / "main.amc")
    service.add(Movie(title="First"))
    (tmp_path / "link.amc").symlink_to(service.path)
    with editor_server(service) as request:
        one, a = login(request)
        two, _ = login(request)

        def switch(name, action):
            page = request("/manage/backup", cookie=one)[2]
            form = {
                "csrf": field(page, "csrf"),
                "operation": action,
                "catalog_file": name,
                "catalog_revision": field(page, "catalog_revision"),
            }
            return request("/manage/backup", cookie=one, form=form)[0]

        for name in ("../copy.amc", "link.amc", "other.amc"):
            assert switch(name, "new") == 422
        assert switch("copy.amc", "copy") == 303
        assert len(load(tmp_path / "copy.amc")) == 1
        assert b"copy.amc" in request("/", cookie=one)[2]
        assert b"main.amc" in request("/", cookie=two)[2]
        assert request("/edit/new", form={"csrf": a, "title": "Stale"}, cookie=one)[0] == 403
        assert switch("empty.json", "new") == 303
        assert not len(load(tmp_path / "empty.json"))
        assert switch("main.amc", "new") == 422
        assert switch("main.amc", "open") == 303
        assert b"main.amc" in request("/", cookie=one)[2]


def test_retention_persists(tmp_path):
    service = CatalogService(tmp_path / "main.json")
    service.add(Movie(title="First"))
    with editor_server(service) as request:
        one, csrf = login(request)
        form = {"csrf": csrf, "operation": "limits", "history_limit": 1, "backup_limit": 2}
        for invalid in ({"history_limit": 0}, {"backup_limit": 101}):
            assert request("/manage/backup", cookie=one, form=form | invalid)[0] == 422
        assert request("/manage/backup", cookie=one, form=form)[0] == 303
        for title in ("Two", "Three"):
            assert request("/edit/new", form={"csrf": csrf, "title": title}, cookie=one)[0] == 303
        assert request("/manage/undo", form={"csrf": csrf}, cookie=one)[0] == 303
        assert request("/manage/undo", form={"csrf": csrf}, cookie=one)[0] == 422
    again = CatalogWebState(service.path)
    assert again.service.backup_limit == 2 and again.service.history_limit == 1
