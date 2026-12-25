"""Backup pages of the web server: lists, previews, restores and refusals."""

import errno
import os
import re
from pathlib import Path

from PIL import Image
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.archive_report import archive_report
from amc.backups import list_copies
from amc.model import Movie
from amc.storage import load


def _service(tmp_path, suffix=".json"):
    service = CatalogService(tmp_path / f"movies{suffix}")
    service.add(Movie(original_title="Original"))
    return service


def _links(page, start):
    found = re.findall(r"href='([^']+)'", page.decode())
    return [link.replace("&amp;", "&") for link in found if link.startswith(start)]


def _hidden(page, name):
    return re.search(f"name='{name}' value='([^']*)'", page.decode())[1]


def test_list_preview_restore_and_undo(tmp_path):
    for suffix in (".json", ".amc"):
        folder = tmp_path / suffix[1:]
        folder.mkdir()
        service = _service(folder, suffix)
        with editor_server(service) as request:
            cookie, csrf = login(request)
            page = request("/manage/backup", cookie=cookie)[2]
            assert b"No backups yet" in page
            for name in ("before", ""):
                form = {"csrf": csrf, "name": name}
                assert request("/manage/backup", cookie=cookie, form=form)[0] == 303
            assert (folder / f".movies{suffix}-backups" / f"before{suffix}").is_file()
            again = {"csrf": csrf, "name": "before"}
            assert request("/manage/backup", cookie=cookie, form=again)[0] == 422
            CatalogService(service.path).add(Movie(original_title="Later <b>"))
            page = request("/manage/backup", cookie=cookie)[2]
            assert b"Last good backup" in page and page.count(b"<td>Good</td>") >= 2
            assert b"<th>Movies</th>" in page and str(tmp_path).encode() not in page
            link = next(
                item
                for item in _links(page, "/manage/restore?")
                if item.endswith(f"before{suffix}")
            )
            before = service.path.read_bytes()
            status, _, preview = request(link, cookie=cookie)
            assert status == 200 and b"removed: 1. (#2 Later &lt;b&gt;)" in preview
            assert b"kept as a backup first" in preview and service.path.read_bytes() == before
            form = {
                "csrf": csrf,
                "copy": _hidden(preview, "copy"),
                "catalog_revision": _hidden(preview, "catalog_revision"),
            }
            assert request("/manage/restore", cookie=cookie, form=form)[0] == 422  # No tick.
            form["confirm"] = "yes"
            wrong = {**form, "catalog_revision": "old"}
            status, _, page = request("/manage/restore", cookie=cookie, form=wrong)
            assert status == 422 and b"Open the page again" in page
            del wrong["catalog_revision"]
            status, _, page = request("/manage/restore", cookie=cookie, form=wrong)
            assert status == 422 and b"Open the preview" in page
            assert service.path.read_bytes() == before
            assert request("/manage/restore", cookie=cookie, form=form)[0] == 303
            assert len(load(service.path)) == 1
            assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
            assert len(load(service.path)) == 2
            assert before in {
                copy.path.read_bytes()
                for copy in list_copies(service.path)
                if copy.kind == "restore"
            }


def test_restore_as_a_new_file_and_download(tmp_path):
    service = _service(tmp_path)
    copy = service.back_up_now()
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/manage/backup", cookie=cookie)[2]
        key = f"named:{copy.name}"
        status, headers, data = request(_links(page, "/manage/backup/download?")[0], cookie=cookie)
        assert status == 200 and data == copy.read_bytes()
        assert "attachment" in headers["Content-Disposition"]
        form = {"csrf": csrf, "copy": key, "name": "second"}
        assert request("/manage/restore/copy", cookie=cookie, form=form)[0] == 200
        assert (tmp_path / "second.json").read_bytes() == copy.read_bytes()
        for changes in ({}, {"name": "../out"}, {"name": ""}, {"name": "x", "copy": "named:../a"}):
            status, _, page = request(
                "/manage/restore/copy", cookie=cookie, form={**form, **changes}
            )
            assert status == 422 and b"Traceback" not in page
        assert not (tmp_path.parent / "out.json").exists() and not (tmp_path / "x.json").exists()
        for query in ("", "?copy=", "?copy=named:../../etc/passwd", "?copy=named:gone.json"):
            for path in ("/manage/restore", "/manage/backup/download"):
                assert request(path + query, cookie=cookie)[0] in {400, 404, 422}


def test_the_report_names_files_outside_the_archive(tmp_path):
    service = _service(tmp_path)
    service.add(Movie(title="Film", file_path="D:/<i>.mkv", picture="gone.png"))
    with editor_server(service) as request:
        cookie, _csrf = login(request)
        page = request("/manage/backup/report", cookie=cookie)[2].decode()
        assert "D:/&lt;i&gt;.mkv" in page and "gone.png" in page and "portable pack" in page


def test_backup_pages_do_not_look_for_files_outside_the_picture_folders(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    Image.new("RGB", (4, 4)).save(outside / "there.png")
    (outside / "film.mkv").write_bytes(b"x")
    folder = tmp_path / "library"
    folder.mkdir()
    service = CatalogService(folder / "movies.json")
    for name in ("there", "gone"):
        link, media = str(outside / f"{name}.png"), str(outside / "film.mkv")
        service.add(Movie(title=name, picture=link, file_path=media))
    service.add(Movie(title="Inside", picture="missing.png"))
    copy = service.back_up_now()
    service.remove(1)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        report = request("/manage/backup/report", cookie=cookie)[2].decode()
        # Only the desktop and command line say whether these files exist.
        assert "gone.png (outside the folders" in report
        assert "film.mkv (outside the folders" in report
        assert "missing.png (not found)" in report
        preview = request(f"/manage/restore?copy=named:{copy.name}", cookie=cookie)[2]
        assert b"Pictures outside the folders of this server: 2." in preview
        assert b"Picture files that are not found: 1." in preview
        form = {
            "csrf": csrf,
            "copy": _hidden(preview, "copy"),
            "catalog_revision": _hidden(preview, "catalog_revision"),
            "confirm": "yes",
        }
        assert request("/manage/restore", cookie=cookie, form=form)[0] == 303
        assert len(load(service.path)) == 3
        assert request("/poster/1", cookie=cookie)[0] == 404
    assert "gone.png (not found)" in archive_report(service.path).text()
    assert service.preview_restore(copy).missing_pictures == 2


def test_visitors_and_readers_never_see_or_use_backups(tmp_path):
    service = _service(tmp_path)
    copy = service.back_up_now()
    key = f"named:{copy.name}"
    paths = (
        "/manage/backup",
        "/manage/backup/report",
        f"/manage/restore?copy={key}",
        f"/manage/backup/download?copy={key}",
        f"/{copy.relative_to(tmp_path).as_posix()}",
        "/movies.json.bak",
    )
    before = service.path.read_bytes()
    for private in (False, True):
        with editor_server(service, private=private) as request:
            cookies = [""]
            if private:
                headers = request("/login", form={"secret": "reader-key"})[1]
                cookies.append(headers["Set-Cookie"].split(";")[0])
            for cookie in cookies:
                for path in paths:
                    status, _, body = request(path, cookie=cookie)
                    assert status in {303, 401, 403, 404}, path
                    assert copy.name.encode() not in body and b"Original" not in body
                for path in ("/manage/backup", "/manage/restore", "/manage/restore/copy"):
                    form = {"csrf": "x", "copy": key, "name": "z", "confirm": "yes"}
                    assert request(path, cookie=cookie, form=form)[0] in {303, 401, 403}
    assert service.path.read_bytes() == before and len(list_copies(service.path)) == 1


def test_a_damaged_catalog_is_restored_from_the_browser(tmp_path):
    service = _service(tmp_path)
    copy = service.back_up_now()
    with editor_server(service) as request:
        cookie, csrf = login(request)
        service.path.write_text("damaged", encoding="utf-8")
        page = request("/", cookie=cookie)[2]
        assert b"last valid snapshot" in page and b"Original" in page
        form = {"csrf": csrf, "original_title": "Lost"}
        assert request("/edit/new", cookie=cookie, form=form)[0] == 409
        export = {"csrf": csrf, "format": "json", "scope": "All"}
        status, _, data = request("/manage/export", cookie=cookie, form=export)
        assert status == 200 and b"Original" in data
        preview = request(f"/manage/restore?copy=named:{copy.name}", cookie=cookie)[2]
        assert b"Another program changed" in preview
        form = {
            "csrf": csrf,
            "copy": _hidden(preview, "copy"),
            "catalog_revision": _hidden(preview, "catalog_revision"),
            "confirm": "yes",
        }
        assert request("/manage/restore", cookie=cookie, form=form)[0] == 303
        assert len(load(service.path)) == 1
        assert b"last valid snapshot" not in request("/", cookie=cookie)[2]
        kept = [item.path for item in list_copies(service.path) if item.kind == "restore"]
        assert [path.read_text(encoding="utf-8") for path in kept] == ["damaged"]


def test_a_deleted_catalog_is_not_shown_as_an_empty_one(tmp_path):
    service = _service(tmp_path)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        service.path.unlink()
        page = request("/", cookie=cookie)[2]
        assert b"Original" in page and b"not in its folder" in page
        form = {"csrf": csrf, "original_title": "New"}
        assert request("/edit/new", cookie=cookie, form=form)[0] == 409
        assert not service.path.exists()


def test_a_full_disk_shows_the_edits_and_a_readable_message(tmp_path, monkeypatch):
    service = _service(tmp_path)
    before = service.path.read_bytes()
    opened = Path.open

    def refuse(self, mode="r", *args, **kwargs):
        if self.suffix == ".tmp" and set(mode) & set("wxa"):
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return opened(self, mode, *args, **kwargs)

    with editor_server(service) as request:
        cookie, csrf = login(request)
        monkeypatch.setattr(Path, "open", refuse)
        form = {"csrf": csrf, "original_title": "My long text"}
        status, _, page = request("/edit/new", cookie=cookie, form=form)
        assert status == 500 and b"The disk is full" in page and b"My long text" in page
        assert str(tmp_path).encode() not in page
        monkeypatch.undo()
        assert service.path.read_bytes() == before
        assert request("/edit/new", cookie=cookie, form=form)[0] == 303
        assert len(load(service.path)) == 2


def test_many_backups_are_checked_on_request(tmp_path):
    service = _service(tmp_path)
    for _ in range(12):
        service.back_up_now()
    with editor_server(service) as request:
        cookie, _csrf = login(request)
        page = request("/manage/backup", cookie=cookie)[2]
        assert page.count(b"Not checked") == 2 and b"Check all backups" in page
        page = request("/manage/backup?all=1", cookie=cookie)[2]
        assert page.count(b"Not checked") == 0 and page.count(b"<td>Good</td>") == 12
