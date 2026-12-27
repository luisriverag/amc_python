"""Staged web maintenance works against actual catalog and backup files."""

import json

from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.backups import list_copies
from amc.model import Movie
from amc.storage import load
from amc.web_edit import movie_revision


def test_clean_selection_presets_confirmation_and_undo(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="One", director="first", country="spain"))
    service.add(Movie(title="Two", director="second"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        status, headers, _ = request(
            "/manage/selection",
            cookie=cookie,
            form={"csrf": csrf, "action": "clean", "select_1": movie_revision(movie)},
        )
        assert status == 303
        path = headers["Location"]
        assert path == "/manage/clean?numbers=1"
        page = request(path, cookie=cookie)[2]
        form = {
            "csrf": csrf,
            "numbers": "1",
            "catalog_revision": field(page, "catalog_revision"),
            "mode": "Title case",
            "field_director": "1",
            "field_country": "1",
        }
        status, _, data = request(path, cookie=cookie, form={**form, "action": "save"})
        assert status == 200 and json.loads(data) == [["director", "country"], "Title case", "", ""]
        status, _, page = request(
            path,
            cookie=cookie,
            form={"csrf": csrf, "action": "load", "numbers": "1"},
            files={"preset": ("one.cleanup", data)},
        )
        assert status == 200 and b"value='Title case' selected" in page
        assert (
            request(
                path,
                cookie=cookie,
                form={**form, "action": "load"},
                files={"preset": ("bad.cleanup", b"[]")},
            )[0]
            == 422
        )
        status, _, preview = request(path, cookie=cookie, form=form)
        assert status == 200 and b"First" in preview
        apply = {"csrf": csrf, "preview": field(preview, "preview"), "pick_0": "1"}
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 422
        assert load(service.path).get(1).director == "first"
        apply["confirm"] = "1"
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 422
        catalog = load(service.path)
        assert catalog.get(1).director == "First" and catalog.get(1).country == "spain"
        assert catalog.get(2).director == "second"
        assert request(path, cookie=cookie, form=form)[0] == 422
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert load(service.path).get(1).director == "first"


def test_rescan_rejects_escape_and_changed_files(tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    target = media / "One.mkv"
    target.write_bytes(b"movie")
    (tmp_path / "Private.mkv").touch()
    (media / "escape").symlink_to(tmp_path, target_is_directory=True)
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", file_path="old/One.mkv"))
    with editor_server(service, media_root=media) as request:
        cookie, csrf = login(request)
        path = "/manage/rescan"
        for folder in ("..", "escape", str(tmp_path)):
            assert request(path, cookie=cookie, form={"csrf": csrf, "folder": folder})[0] == 422
        for stale in (True, False):
            status, _, preview = request(path, cookie=cookie, form={"csrf": csrf})
            assert status == 200 and b"Relink" in preview and b"Private.mkv" not in preview
            if stale:
                target.write_bytes(b"changed")
            apply = {
                "csrf": csrf,
                "preview": field(preview, "preview"),
                "pick_0": "1",
                "confirm": "1",
            }
            assert request("/manage/apply", cookie=cookie, form=apply)[0] == (422 if stale else 303)
            assert load(service.path).get(1).file_path == ("old/One.mkv" if stale else str(target))


def test_rollback_restores_only_selected_fields_and_checks_backup(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", director="Original", country="Spain"))
    service.replace(1, Movie(title="One", director="Later", country="France"))
    copy = next(c for c in list_copies(service.path, nearby_only=True) if c.kind == "previous")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        path = "/manage/rollback"
        assert (
            request(path, cookie=cookie, form={"csrf": csrf, "backup": "../movies.json"})[0] == 422
        )
        for stale in (True, False):
            status, _, preview = request(
                path, cookie=cookie, form={"csrf": csrf, "backup": copy.key}
            )
            assert status == 200 and b"Original" in preview
            if stale:
                copy.path.write_bytes(copy.path.read_bytes() + b" ")
            apply = {
                "csrf": csrf,
                "preview": field(preview, "preview"),
                "pick_0": "1",
                "confirm": "1",
            }
            assert request("/manage/apply", cookie=cookie, form=apply)[0] == (422 if stale else 303)
            movie = load(service.path).get(1)
            assert movie.director == ("Later" if stale else "Original")
            assert movie.country == "France"


def test_rescan_adds_new_movie_and_refuses_ambiguous_matches(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", file_path="lost/Movie.mkv"))
    for name in ("A", "B"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "Movie.mkv").write_bytes(b"clip")
    (tmp_path / "New.mkv").write_bytes(b"movie")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        status, _, page = request("/manage/rescan", cookie=cookie, form={"csrf": csrf})
        assert status == 200 and b"Ambiguous" in page and b"New.mkv" in page
        assert b"name='pick_1'" not in page
        form = {"csrf": csrf, "preview": field(page, "preview"), "confirm": "1"}
        assert request("/manage/apply", cookie=cookie, form={**form, "pick_1": "1"})[0] == 422
        assert request("/manage/apply", cookie=cookie, form={**form, "pick_0": "1"})[0] == 303
        catalog = load(service.path)
        assert catalog.get(1).file_path == "lost/Movie.mkv"
        assert catalog.get(2).file_path == str(tmp_path / "New.mkv")
