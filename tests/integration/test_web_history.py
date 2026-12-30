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


def test_switch_copy_fields_clipboard_and_reopen(tmp_path, monkeypatch):
    import json

    from PIL import Image

    from amc.custom_fields import editable_custom_fields, with_custom_values
    from amc.web_edit import movie_revision

    monkeypatch.setenv("AMC_WEB_CATALOG_FILES", "new.json,blank.json")
    service = CatalogService(tmp_path / "main.json")
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    Image.new("RGB", (5, 5)).save(tmp_path / "Cover.png")
    service.add(
        with_custom_values(
            Movie(title="Film", picture="cover.png"), service.catalog.metadata, {"Shelf": "Left"}
        )
    )
    with editor_server(service) as request:
        one, a = login(request)

        def post(path, **form):
            return request("/manage/" + path, cookie=one, form={"csrf": a, **form})

        def switch(name, operation):
            nonlocal one, a
            mark = field(request("/manage/backup", cookie=one)[2], "catalog_revision")
            code, headers, _ = post(
                "backup", operation=operation, catalog_file=name, catalog_revision=mark
            )
            assert code == 303
            pref = headers["Set-Cookie"].split(";")[0]
            one = one.split(";")[0] + "; " + pref
            a = field(request("/edit/new", cookie=one)[2], "csrf")
            return pref

        assert (
            post("clipboard", operation="copy", select_1=movie_revision(service.catalog.get(1)))[0]
            == 200
        )
        switch("blank.json", "new")
        review = json.loads(post("clipboard", operation="preview")[2])
        assert review["transfer"]["missing"] == ["Shelf"]
        assert post("clipboard", operation="paste", token=review["token"])[0] == 422
        switch("main.json", "open")
        switch("new.json", "fields")
        page = request("/", cookie=one)[2]
        assert (
            "<title>AMC Python - Catalog · new.json</title>".encode() in page
            and b"Open catalog" in page
        )
        review = json.loads(post("clipboard", operation="preview")[2])
        assert review["transfer"]["linked"] == 1 and not review["transfer"]["missing"]
        (tmp_path / "Cover.png").rename(tmp_path / "Hidden.png")
        assert post("clipboard", operation="paste", token=review["token"])[0] == 422
        assert json.loads(post("clipboard", operation="preview")[2])["transfer"]["unavailable"] == [
            1
        ]
        (tmp_path / "Hidden.png").rename(tmp_path / "Cover.png")
        review = json.loads(post("clipboard", operation="preview")[2])
        assert post("clipboard", operation="paste", token=review["token"])[0] == 200
        result = load(tmp_path / "new.json")
        assert result.get(1).picture == "Cover.png"
        assert editable_custom_fields(result.get(1), result.metadata)[0].value == "Left"

        code, headers, _ = post("backup", operation="startup", startup="last")
        assert code == 303
        pref = headers["Set-Cookie"].split(";")[0]
        assert "new.json" not in pref
        code, headers, _ = request("/login", cookie=pref, form={"secret": "test-editor-secret"})
        second = headers["Set-Cookie"].split(";")[0]
        assert (
            "<title>AMC Python - Catalog · new.json</title>".encode()
            in request("/", cookie=second)[2]
        )
        csrf = field(request("/edit/new", cookie=second)[2], "csrf")
        assert (
            request(
                "/manage/clipboard", cookie=second, form={"csrf": csrf, "operation": "preview"}
            )[0]
            == 422
        )
