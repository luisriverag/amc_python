"""Browser workflow contracts exercised through the real HTTP handler."""

import io
import json
import re
import threading
import zipfile
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.custom_fields import custom_field_definitions, editable_custom_fields
from amc.model import Movie
from amc.picture_tools import SOURCES as PICTURE_SOURCES
from amc.storage import load
from amc.supplementary import paste_extras, supplementary_rows
from amc.web import CatalogWebState, handler_for
from amc.web_edit import EditorAuth, movie_revision


@contextmanager
def editor_server(
    service,
    *,
    media_root=None,
    scripts_dir=None,
    script_defaults=None,
    secure=False,
    private=False,
    lists=None,
):
    state = CatalogWebState(
        service.path,
        auth=EditorAuth(
            "test-editor-secret",
            secure=secure,
            private=private,
            readers={"Pat": "reader-key"} if private else None,
        ),
        media_root=media_root,
        scripts_dir=scripts_dir,
        script_defaults=script_defaults,
        lists=lists,
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state)) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)

        def request(
            path,
            *,
            form=None,
            files=None,
            cookie="",
            method=None,
            token="",
            json_body=None,
            fetch_site="",
            language="",
        ):
            headers = {"Cookie": cookie} if cookie else {}
            if fetch_site:
                headers["Sec-Fetch-Site"] = fetch_site
            if language:
                headers["Accept-Language"] = language
            if token:
                headers["Authorization"] = f"Bearer {token}"
            body = None
            if json_body is not None:
                body = json.dumps(json_body)
                headers["Content-Type"] = "application/json"
            elif form is not None:
                if files:
                    boundary = "amc-test-boundary"
                    parts = [
                        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
                        for name, value in form.items()
                    ]
                    parts += [
                        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                        "Content-Type: application/octet-stream\r\n\r\n".encode()
                        + content
                        + b"\r\n"
                        for name, (filename, content) in files.items()
                    ]
                    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
                    headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
                else:
                    body = urlencode(form)
                    headers["Content-Type"] = "application/x-www-form-urlencoded"
            connection.request(
                method or ("POST" if body is not None else "GET"), path, body=body, headers=headers
            )
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()

        try:
            yield request
        finally:
            connection.close()
            server.shutdown()
            thread.join(timeout=5)


def field(page, name):
    return re.search(rb"name='" + name.encode() + rb"' value='([^']+)'", page).group(1).decode()


def login(request):
    status, headers, _ = request("/login", form={"secret": "test-editor-secret"})
    assert status == 303
    raw = headers["Set-Cookie"]
    assert "HttpOnly" in raw and "SameSite=Strict" in raw
    cookie = raw.split(";", 1)[0]
    status, _, page = request("/edit/new", cookie=cookie)
    assert status == 200
    return cookie, field(page, "csrf")


@pytest.mark.parametrize("adding", [False, True])
def test_movie_validation_keeps_the_draft_for_correction(tmp_path, adding):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Original"))
    path = "/edit/new" if adding else "/edit/1?q=Original"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "title": "Draft <title>",
            "year": "mistyped year",
            "comments": "First line\nSecond line",
        }
        if not adding:
            form["revision"] = movie_revision(movie)
        status, _, page = request(path, cookie=cookie, form=form)
        assert status == 422
        assert b"role='alert'>Could not save movie." in page
        assert b"name='title' type='text' value='Draft &lt;title&gt;'" in page
        assert b"name='year' type='text' value='mistyped year' inputmode='numeric'" in page
        assert b"First line\nSecond line</textarea>" in page
        assert [item.title for item in load(service.path)] == ["Original"]
        if not adding:
            assert field(page, "revision") == form["revision"]
        status, _, _ = request(path, cookie=cookie, form={**form, "year": "2024"})
        assert status == 303
    saved = load(service.path).get(2 if adding else 1)
    assert (saved.title, saved.year, saved.comments) == ("Draft <title>", 2024, form["comments"])


def test_movie_write_failure_keeps_draft_for_retry(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Original"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "title": "Retry draft", "revision": movie_revision(movie)}

        def fail_write(*_args):
            raise OSError("private filesystem path")

        with monkeypatch.context() as patch:
            patch.setattr(CatalogService, "_write", fail_write)
            status, _, page = request("/edit/1", cookie=cookie, form=form)
        assert status == 500
        assert b"value='Retry draft'" in page and b"private filesystem path" not in page
        assert field(page, "revision") == form["revision"]
        assert load(service.path).get(1).title == "Original"
        assert request("/edit/1", cookie=cookie, form=form)[0] == 303
    assert load(service.path).get(1).title == "Retry draft"


def test_deleted_movie_keeps_submitted_draft_without_recreating_record(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Original"))
    path = "/edit/1?q=Original&layout=Posters"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert request(path, cookie=cookie)[0] == 200
        service.remove(movie.number)
        form = {
            "csrf": csrf,
            "revision": movie_revision(movie),
            "title": "Keep <this> title",
            "comments": "First line\nSecond line",
        }
        status, headers, page = request(path, cookie=cookie, form=form)
        assert status == 404 and headers["Cache-Control"] == "no-store"
        assert b"This movie is no longer in the catalog" in page
        assert b"Keep &lt;this&gt; title" in page and b"First line\nSecond line" in page
        assert b"href='/?q=Original&amp;layout=Posters'" in page
        assert b"Open current movie" not in page
        assert csrf.encode() not in page and form["revision"].encode() not in page
        assert len(load(service.path)) == 0


@pytest.mark.parametrize("adding", [False, True])
def test_unavailable_catalog_keeps_movie_draft_and_rejects_writes(tmp_path, adding):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Original"))
    valid_catalog = service.path.read_bytes()
    path = "/edit/new" if adding else "/edit/1?q=Original&layout=Posters"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert request(path, cookie=cookie)[0] == 200
        form = {"csrf": csrf, "title": "Keep <draft>"}
        if not adding:
            form["revision"] = movie_revision(movie)
        broken_catalog = b"unreadable catalog"
        service.path.write_bytes(broken_catalog)
        status, headers, page = request(path, cookie=cookie, form=form)
        assert status == 409 and headers["Cache-Control"] == "no-store"
        assert b"Keep &lt;draft&gt;" in page and b"readonly" in page
        assert b"unreadable catalog" not in page and csrf.encode() not in page
        assert service.path.read_bytes() == broken_catalog
        service.path.write_bytes(valid_catalog)
        assert request(path, cookie=cookie, form=form)[0] == 303
    assert load(service.path).get(2 if adding else 1).title == "Keep <draft>"


@pytest.mark.parametrize("changed_session", [False, True])
def test_ended_editor_session_returns_only_submitted_movie_draft(tmp_path, changed_session):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Original", comments="Private stored notes"))
    before = service.path.read_bytes()
    with editor_server(service, private=True) as request:
        cookie, csrf = login(request)
        assert request("/logout", cookie=cookie, form={"csrf": csrf})[0] == 303
        fresh_cookie, fresh_csrf = login(request) if changed_session else ("", "")
        form = {
            "csrf": csrf,
            "revision": movie_revision(movie),
            "title": "Unsaved <draft>",
        }
        status, headers, page = request(
            "/edit/1", cookie=fresh_cookie, form=form, fetch_site="same-origin"
        )
        assert status == 403 and headers["Cache-Control"] == "no-store"
        assert b"Unsaved &lt;draft&gt;" in page and b"readonly" in page
        assert b"Private stored notes" not in page
        assert csrf.encode() not in page and form["revision"].encode() not in page
        for fetch_site in ("", "cross-site"):
            status, _, denied = request(
                "/edit/1", cookie=fresh_cookie, form=form, fetch_site=fetch_site
            )
            assert status == 403 and b"Submitted draft" not in denied
        assert service.path.read_bytes() == before
        if not changed_session:
            fresh_cookie, fresh_csrf = login(request)
        assert (
            request(
                "/edit/1",
                cookie=fresh_cookie,
                form={**form, "csrf": fresh_csrf},
                fetch_site="same-origin",
            )[0]
            == 303
        )
    assert load(service.path).get(1).title == "Unsaved <draft>"


@pytest.mark.parametrize(
    ("header", "language", "title", "save", "draft", "bad_year"),
    [
        (
            "en;q=0.4, es-MX;q=0.9",
            "es",
            "Editar película",
            "Guardar película",
            "Borrador enviado",
            "Año debe contener un número entero",
        ),
        (
            "fr-CA, en;q=0.2",
            "fr",
            "Modifier le film",
            "Enregistrer le film",
            "Brouillon envoyé",
            "Année doit contenir un nombre entier",
        ),
        (
            "es;q=0, fr;q=invalid, de",
            "en",
            "Edit movie",
            "Save movie",
            "Submitted draft",
            "Year must be an integer",
        ),
    ],
)
def test_movie_editor_localizes_labels_validation_and_recovery(
    tmp_path, header, language, title, save, draft, bad_year
):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Original"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        status, _, page = request("/edit/1", cookie=cookie, language=header)
        editor = page.decode()
        assert status == 200 and f"<html lang='{language}'>" in editor
        assert f"<h1>{title}</h1>" in editor and f"<button>{save}</button>" in editor
        form = {
            "csrf": csrf,
            "revision": movie_revision(movie),
            "title": "Keep <draft>",
            "year": "mistyped",
        }
        status, _, page = request("/edit/1", cookie=cookie, language=header, form=form)
        assert status == 422 and bad_year in page.decode()
        status, _, page = request("/edit/1", language=header, form=form, fetch_site="same-origin")
        assert status == 403 and draft in page.decode() and b"Keep &lt;draft&gt;" in page
        assert load(service.path).get(1).title == "Original"


def test_web_batch_scripts_use_configured_sources_and_atomic_apply(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    first = service.add(Movie(title="Alien"))
    second = service.add(Movie(title="Moon"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "review.ifs").write_text(
        "begin SetField(fieldComments, 'Reviewed'); end.", encoding="utf-8"
    )
    with editor_server(service, scripts_dir=scripts) as request:
        assert request("/manage/scripts")[0] == 403
        cookie, csrf = login(request)
        status, headers, _ = request(
            "/manage/selection",
            cookie=cookie,
            form={
                "csrf": csrf,
                "action": "script",
                "select_1": movie_revision(first),
                "select_2": movie_revision(second),
            },
        )
        assert status == 303
        assert headers["Location"] == "/manage/scripts?numbers=1%2C2"
        status, _, page = request("/manage/scripts?script=review.ifs&numbers=1%2C2", cookie=cookie)
        assert status == 200 and b"Preview script" in page
        status, _, page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={"csrf": csrf, "script": "../review.ifs", "numbers": "1,2"},
        )
        assert status == 404
        status, _, page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={"csrf": csrf, "script": "review.ifs", "numbers": "1,2"},
        )
        assert status == 200 and b"2 of 2 movies will change." in page
        assert all(not movie.comments for movie in load(service.path))
        token = field(page, "preview")
        status, _, _ = request(
            "/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": token}
        )
        assert status == 303
        assert [movie.comments for movie in load(service.path)] == ["Reviewed", "Reviewed"]
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert all(not movie.comments for movie in load(service.path))


def test_web_batch_checked_rejects_stale_movie_revisions(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="Alien"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "action": "check",
            "select_1": movie_revision(movie),
            "catalog_query": "group=Year&q=Alien",
        }
        status, headers, _ = request("/manage/selection", cookie=cookie, form=form)
        assert status == 303 and headers["Location"] == "/?q=Alien&group=Year"
        assert load(service.path).get(1).checked
        assert request("/manage/selection", cookie=cookie, form=form)[0] == 422


def test_web_script_update_requires_review_and_keeps_previous_source(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "movies.json")
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    script = scripts / "review.ifs"
    original = "begin SetField(fieldComments, 'Original'); end."
    revision = "begin SetField(fieldComments, 'Updated'); end."
    script.write_text(original, encoding="utf-8")
    monkeypatch.setattr("amc.web.download_script_update", lambda _name: revision.encode())
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        status, _, page = request("/manage/scripts/edit?script=review.ifs", cookie=cookie)
        assert status == 200 and b"Original" in page
        form = {"csrf": csrf, "script": script.name, "revision": field(page, "revision")}
        status, _, page = request("/manage/scripts/update", cookie=cookie, form=form)
        assert status == 200 and b"Publisher revision loaded." in page
        assert script.read_text(encoding="utf-8") == original
        status, _, _ = request(
            "/manage/scripts/save", cookie=cookie, form={**form, "source": "broken"}
        )
        assert status == 422 and script.read_text(encoding="utf-8") == original
        status, _, _ = request(
            "/manage/scripts/save", cookie=cookie, form={**form, "source": revision}
        )
        assert status == 303 and script.read_text(encoding="utf-8") == revision
        assert script.with_suffix(".ifs.bak").read_text(encoding="utf-8") == original
        assert request("/manage/scripts/update", cookie=cookie, form=form)[0] == 422


@pytest.mark.parametrize("extension", ["amc", "json"])
def test_web_extras_crud_checks_revisions_and_reopens_catalog(tmp_path, extension):
    service = CatalogService(tmp_path / f"movies.{extension}")
    service.add(Movie(title="Alien"))
    path = "/edit/1/extras"
    with editor_server(service) as request:
        assert request(path)[0] == 403
        cookie, csrf = login(request)
        original_revision = movie_revision(load(service.path).get(1))

        def action(name, **values):
            movie = load(service.path).get(1)
            form = {"csrf": csrf, "revision": movie_revision(movie), "action": name, **values}
            status, _, _ = request(path, cookie=cookie, form=form)
            return status

        assert action("add", title="<Interview>", description="Director notes") == 303
        assert (
            request(
                path,
                cookie=cookie,
                form={
                    "csrf": csrf,
                    "revision": original_revision,
                    "action": "add",
                    "title": "Stale",
                },
            )[0]
            == 422
        )
        assert action("add", title="Trailer") == 303
        assert action("edit", index="1", title="Trailer", picture="covers/trailer.jpg") == 303
        details = {
            "category": "Video",
            "url": "https://example.test/<clip>",
            "comments": "First\r\nSecond",
            "tag": "clip",
            "created_by": "Me",
        }
        shown = {"title": "Trailer", "picture": "covers/trailer.jpg", "checked_shown": "1"}
        assert action("edit", index="1", **shown, **details, checked="1") == 303
        trailer = supplementary_rows(load(service.path).get(1))[1]
        assert trailer.checked and all(getattr(trailer, k) == v for k, v in details.items())
        page = request(path, cookie=cookie)[2]
        assert b"value='https://example.test/&lt;clip&gt;'" in page and b"value='1' checked" in page
        assert action("edit", index="1", title="Trailer", picture="covers/trailer.jpg") == 303
        assert supplementary_rows(load(service.path).get(1))[1] == trailer
        assert action("edit", index="1", **shown, category="") == 303
        trailer = supplementary_rows(load(service.path).get(1))[1]
        assert not trailer.checked and trailer.category == "" and trailer.tag == "clip"
        assert action("up", index="1") == 303
        assert [row.title for row in supplementary_rows(load(service.path).get(1))] == [
            "Trailer",
            "<Interview>",
        ]
        status, _, page = request("/movie/1")
        assert status == 200 and b"&lt;Interview&gt;" in page and b"Director notes" in page
        assert b"covers/trailer.jpg" in page
        assert action("remove", index="0") == 422
        assert action("remove", index="0", confirm="yes") == 303
        assert action("remove", index="0", confirm="yes") == 303
        assert supplementary_rows(load(service.path).get(1)) == []


@pytest.mark.parametrize(("extension", "namespace"), [("amc", "native"), ("json", "amc_xml")])
def test_web_custom_field_definition_edits_keep_existing_value(tmp_path, extension, namespace):
    service = CatalogService(tmp_path / f"movies.{extension}")
    service.add(Movie(original_title="Alien"))
    path = "/manage/custom-fields"
    with editor_server(service) as request:
        assert request(path)[0] == 403
        cookie, csrf = login(request)
        status, _, _ = request(
            path,
            cookie=cookie,
            form={
                "csrf": csrf,
                "action": "add",
                "namespace": namespace,
                "tag": "Shelf",
                "label": "Shelf",
                "field_type": "ftList",
            },
        )
        assert status == 303
        status, _, page = request(path, cookie=cookie)
        assert status == 200 and b"Shelf" in page
        revision = field(page, "definition")
        assert (
            request(
                path,
                cookie=cookie,
                form={
                    "csrf": csrf,
                    "action": "edit",
                    "definition": revision,
                    "label": "Shelf",
                    "choices": "A1\nB2",
                },
            )[0]
            == 303
        )
        movie = load(service.path).get(1)
        assert (
            request(
                "/edit/1",
                cookie=cookie,
                form={"csrf": csrf, "revision": movie_revision(movie), "custom_0": "A1"},
            )[0]
            == 303
        )
        _, _, page = request(path, cookie=cookie)
        form = {
            "csrf": csrf,
            "action": "edit",
            "definition": field(page, "definition"),
            "label": "Storage shelf",
            "choices": "B2\nC3",
        }
        assert request(path, cookie=cookie, form=form)[0] == 303
        assert request(path, cookie=cookie, form=form)[0] == 422
        catalog = load(service.path)
        (definition,) = custom_field_definitions(catalog.metadata)
        assert definition.tag == "Shelf" and definition.choices == ("B2", "C3")
        (custom,) = editable_custom_fields(catalog.get(1), catalog.metadata)
        assert (custom.label, custom.value) == ("Storage shelf", "A1")


def test_editor_requires_session_and_csrf_and_supports_movie_and_loan_actions(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    with editor_server(service) as request:
        assert request("/")[0] == 200
        assert request("/edit/1")[0] == 403
        assert request("/edit/new", form={"title": "Unauthenticated"})[0] == 403
        assert request("/login", form={"secret": "bad"})[0] == 403
        cookie, csrf = login(request)
        assert request("/edit/new", cookie=cookie, form={"title": "Missing token"})[0] == 403
        assert (
            request("/edit/new", cookie=cookie + "x", form={"title": "Tampered", "csrf": csrf})[0]
            == 403
        )
        assert (
            request(
                "/edit/new", cookie=cookie, form={"title": "New", "year": "2021", "csrf": csrf}
            )[0]
            == 303
        )
        assert load(service.path).get(2).year == 2021

        revision = movie_revision(load(service.path).get(1))
        assert (
            request(
                "/edit/1",
                cookie=cookie,
                form={"title": "Renamed", "revision": revision, "csrf": csrf},
            )[0]
            == 303
        )
        status, _, recovery = request(
            "/edit/1",
            cookie=cookie,
            form={"title": "Stale <draft>", "revision": revision, "csrf": csrf},
        )
        assert status == 422
        assert b"Title\nStale &lt;draft&gt;" in recovery
        assert b"Open current movie in a new tab" in recovery
        assert revision.encode() not in recovery and csrf.encode() not in recovery
        assert load(service.path).get(1).title == "Renamed"
        for action, changes in (("checked", {}), ("out", {"borrower": "Sam"}), ("in", {})):
            revision = movie_revision(load(service.path).get(1))
            assert (
                request(
                    f"/edit/1/{action}",
                    cookie=cookie,
                    form={"csrf": csrf, "revision": revision, **changes},
                )[0]
                == 303
            )
        assert load(service.path).get(1).checked
        assert CatalogService(service.path).loan_history()[-1].action == "in"
        revision = movie_revision(load(service.path).get(1))
        assert (
            request("/edit/1/remove", cookie=cookie, form={"csrf": csrf, "revision": revision})[0]
            == 422
        )
        assert (
            request(
                "/edit/1/remove",
                cookie=cookie,
                form={"csrf": csrf, "revision": revision, "confirm": "yes"},
            )[0]
            == 303
        )
        assert [movie.title for movie in load(service.path)] == ["New"]
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert load(service.path).get(1).title == "Renamed"
        assert request("/manage/redo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert [movie.title for movie in load(service.path)] == ["New"]


def test_picture_upload_crop_link_embed_and_batch_clear(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First"), Movie(title="Second")])
    data = io.BytesIO()
    Image.new("RGB", (10, 10), "navy").save(data, format="PNG")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        for number, storage in ((1, "Embedded"), (2, "Linked")):
            revision = movie_revision(load(service.path).get(number))
            form = {
                "csrf": csrf,
                "revision": revision,
                "storage": storage,
                "left": "1",
                "top": "1",
                "width": "4",
                "height": "5",
            }
            assert (
                request(
                    f"/edit/{number}/picture",
                    cookie=cookie,
                    form=form,
                    files={"picture": ("photo.png", data.getvalue())},
                )[0]
                == 303
            )
            status, _, body = request(f"/poster/{number}")
            assert status == 200
            with Image.open(io.BytesIO(body)) as cropped:
                assert cropped.size == (4, 5)
        assert load(service.path).get(1).extras["native_picture_base64"]
        assert (tmp_path / load(service.path).get(2).picture).is_file()
        assert (
            request("/manage/pictures", cookie=cookie, form={"csrf": csrf, "numbers": "1, 2"})[0]
            == 303
        )
        assert all(not movie.picture for movie in load(service.path))


@pytest.mark.parametrize("extension", ["amc", "json"])
def test_batch_picture_assignment_validates_all_uploads_and_undoes_one_save(tmp_path, extension):
    service = CatalogService(tmp_path / f"movies.{extension}")
    service.add(Movie(title="Alien"))
    service.add(Movie(title="Moon"))
    image = io.BytesIO()
    Image.new("RGB", (10, 10), "navy").save(image, format="PNG")
    picture = ("poster.png", image.getvalue())
    with editor_server(service) as request:
        cookie, csrf = login(request)
        current = load(service.path)
        status, headers, _ = request(
            "/manage/selection",
            cookie=cookie,
            form={
                "csrf": csrf,
                "action": "pictures",
                "catalog_query": "layout=Details",
                "select_1": movie_revision(current.get(1)),
                "select_2": movie_revision(current.get(2)),
            },
        )
        assert status == 303
        path = headers["Location"]
        status, _, page = request(path, cookie=cookie)
        assert status == 200 and b"picture_1" in page and b"picture_2" in page
        form = {
            "csrf": csrf,
            "revision_1": field(page, "revision_1"),
            "revision_2": field(page, "revision_2"),
            "catalog_query": "layout=Details",
            "storage": "Linked",
        }
        status, _, _ = request(
            "/manage/assign-pictures",
            cookie=cookie,
            form=form,
            files={"picture_1": picture, "picture_2": ("invalid.png", b"invalid image")},
        )
        assert status == 422 and all(not movie.picture for movie in load(service.path))
        assert not list(tmp_path.glob(".*-pictures"))
        status, headers, _ = request(
            "/manage/assign-pictures", cookie=cookie, form=form, files={"shared": picture}
        )
        assert status == 303 and headers["Location"] == "/?layout=Details"
        first, second = list(load(service.path))
        assert first.picture == second.picture and (tmp_path / first.picture).is_file()
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert all(not movie.picture for movie in load(service.path))
        status, _, _ = request(
            "/manage/assign-pictures",
            cookie=cookie,
            form={**form, "storage": "Embedded"},
            files={"picture_2": picture},
        )
        assert status == 303
        first, second = list(load(service.path))
        assert not first.picture and second.extras["native_picture_base64"]


def test_catalog_import_media_export_backup_and_restore(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original", checked=True))
    (tmp_path / "Movie CD1.mkv").write_bytes(b"fixture")
    (tmp_path / "Movie CD2.mkv").write_bytes(b"fixture")
    with editor_server(service, media_root=tmp_path) as request:
        cookie, csrf = login(request)
        assert (
            request("/manage/backup", cookie=cookie, form={"csrf": csrf, "name": "before"})[0]
            == 303
        )
        status, _, preview = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf, "mode": "merge", "delimiter": "Semicolon"},
            files={"catalog": ("movies.csv", b"OriginalTitle;Year\r\nImported;2004\r\n")},
        )
        assert status == 200 and b"Imported" in preview
        assert len(load(service.path)) == 1
        token = field(preview, "preview")
        assert (
            request("/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": token})[0] == 303
        )
        assert (
            request("/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": token})[0] == 422
        )

        status, _, preview = request(
            "/manage/media",
            cookie=cookie,
            form={
                "csrf": csrf,
                "folder": ".",
                "extensions": "mkv",
                "extraction": "skip",
                "merge_parts": "1",
            },
        )
        assert status == 200 and b"Add 1 movies" in preview
        assert (
            request(
                "/manage/apply",
                cookie=cookie,
                form={"csrf": csrf, "preview": field(preview, "preview")},
            )[0]
            == 303
        )
        assert len(load(service.path)) == 3

        status, headers, report = request(
            "/manage/export",
            cookie=cookie,
            form={"csrf": csrf, "format": "csv", "scope": "Checked", "preflight": "1"},
        )
        assert (
            status == 200
            and b"1 movies selected" in report
            and "Content-Disposition" not in headers
        )
        assert b"Original" not in report and b"Imported" not in report
        for kind in ("json", "xml", "csv", "html"):
            status, headers, data = request(
                "/manage/export",
                cookie=cookie,
                form={"csrf": csrf, "format": kind, "scope": "Checked"},
            )
            assert (
                status == 200
                and headers["Content-Disposition"] == f'attachment; filename="catalog.{kind}"'
            )
            assert b"Original" in data and b"Imported" not in data
        status, _, rendered = request(
            "/manage/export",
            cookie=cookie,
            form={"csrf": csrf, "format": "html", "scope": "Checked"},
            files={
                "template": (
                    "template.html",
                    b"<ul>$$ITEM_BEGIN<li>$$ITEM_FORMATTEDTITLE</li>$$ITEM_END</ul>",
                )
            },
        )
        assert status == 200 and b"<li>Original</li>" in rendered
        rejected, _, _ = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf, "mode": "merge", "collision": "error"},
            files={
                "catalog": ("movies.json", b'{"movies":[{"number":1,"title":"Duplicate number"}]}')
            },
        )
        assert rejected == 422
        restore = {"csrf": csrf, "copy": "named:before.json", "confirm": "yes"}
        assert request("/manage/restore", cookie=cookie, form=restore)[0] == 422
        preview = request("/manage/restore?copy=named:before.json", cookie=cookie)[2].decode()
        restore["catalog_revision"] = re.search(
            "name='catalog_revision' value='([0-9a-f]+)'", preview
        )[1]
        assert request("/manage/restore", cookie=cookie, form=restore)[0] == 303
        assert [movie.title for movie in load(service.path)] == ["Original"]


def test_import_replace_preview_is_session_bound_and_rejects_stale_catalog(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    upload = {"catalog": ("movies.json", b'{"movies":[{"number":1,"title":"Replacement"}]}')}
    with editor_server(service) as request:
        cookie, csrf = login(request)
        other_cookie, other_csrf = login(request)
        status, _, page = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf, "mode": "replace"},
            files=upload,
        )
        assert status == 200 and b"Replace the current catalog" in page
        token = field(page, "preview")
        assert (
            request(
                "/manage/apply", cookie=other_cookie, form={"csrf": other_csrf, "preview": token}
            )[0]
            == 422
        )
        service.add(Movie(title="External edit"))
        assert (
            request("/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": token})[0] == 422
        )
        assert [movie.title for movie in load(service.path)] == ["Original", "External edit"]

        status, _, page = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf, "mode": "replace"},
            files=upload,
        )
        assert status == 200
        assert (
            request(
                "/manage/apply",
                cookie=cookie,
                form={"csrf": csrf, "preview": field(page, "preview")},
            )[0]
            == 303
        )
        assert [movie.title for movie in load(service.path)] == ["Replacement"]


def test_duplicate_merge_and_selective_imdb_preview(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Duplicate", year=2020),
            Movie(title="Duplicate", year=2020, director="Second"),
        ]
    )
    monkeypatch.setenv("OMDB_API_KEY", "test-token")
    monkeypatch.setattr(
        "amc.web.fetch_omdb_record",
        lambda **_kwargs: {"Title": "Provider title", "Director": "Provider director"},
    )
    with editor_server(service, secure=True) as request:
        _, headers, _ = request("/login", form={"secret": "test-editor-secret"})
        assert "Secure" in headers["Set-Cookie"]
        cookie, csrf = login(request)
        status, _, page = request("/manage/duplicates", cookie=cookie)
        assert status == 200 and b"Compare fields" in page
        form = {"csrf": csrf, "group": field(page, "group"), "keep": "1"}

        def review(action, **options):
            return request(
                "/manage/duplicates", cookie=cookie, form={**form, "action": action, **options}
            )

        assert b"from_director" in review("compare")[2]
        assert b"Merge copies" in review("preview", from_director="2")[2]
        assert review("preview", from_picture="2")[0] == 422
        assert review("merge", from_director="2")[0] == 422
        assert len(load(service.path)) == 2
        assert review("merge", from_director="2", confirm="yes")[0] == 303
        assert review("merge", from_director="2", confirm="yes")[0] == 422
        catalog = load(service.path)
        assert len(catalog) == 1 and catalog.get(1).director == "Second"
        assert catalog.metadata["amc_python_duplicate_archive"][0]["number"] == 2

        status, _, preview = request(
            "/edit/1/imdb",
            cookie=cookie,
            form={"csrf": csrf, "revision": movie_revision(catalog.get(1)), "imdb": "tt1234567"},
        )
        assert status == 200 and b"Provider director" in preview
        assert (
            request(
                "/manage/apply",
                cookie=cookie,
                form={"csrf": csrf, "preview": field(preview, "preview"), "field_director": "1"},
            )[0]
            == 303
        )
        assert load(service.path).get(1).title == "Duplicate"
        assert load(service.path).get(1).director == "Provider director"


def test_api_movies_bearer_auth_patch_replace_and_atomic_bulk(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original", year=1990, extras={"Note": "kept"}))
    movies = "/api/v1/movies"
    token = "test-editor-secret"
    with editor_server(service) as request:
        cookie, _ = login(request)
        status, headers, _ = request(movies, json_body={"title": "Rejected"}, cookie=cookie)
        assert status == 401 and headers["WWW-Authenticate"].startswith("Bearer")
        status, headers, body = request(movies, json_body={"title": "Created"}, token=token)
        assert status == 201 and headers["Location"] == f"{movies}/2"
        assert json.loads(body)["number"] == 2

        assert (
            request(
                f"{movies}/1",
                method="PATCH",
                json_body={"title": "Patched", "extras": {"Other": 2}},
                token=token,
            )[0]
            == 200
        )
        patched = load(service.path).get(1)
        assert (patched.title, patched.year, patched.extras) == (
            "Patched",
            1990,
            {"Note": "kept", "Other": 2},
        )
        assert (
            request(f"{movies}/1", method="PUT", json_body={"title": "Replaced"}, token=token)[0]
            == 200
        )
        assert load(service.path).get(1).year is None

        before = service.path.read_bytes()
        assert (
            request(f"{movies}/1", method="PATCH", json_body={"number": 2}, token=token)[0] == 422
        )
        assert (
            request(
                f"{movies}/bulk",
                json_body={"movies": [{"title": "Valid"}, {"rating": "invalid"}]},
                token=token,
            )[0]
            == 422
        )
        assert (
            request(
                f"{movies}/bulk",
                json_body={
                    "mode": "replace",
                    "movies": [{"number": 1, "title": "Valid"}, {"number": 100}],
                },
                token=token,
            )[0]
            == 404
        )
        assert service.path.read_bytes() == before

        assert (
            request(
                f"{movies}/bulk",
                json_body={"movies": [{"title": "Third"}, {"title": "Fourth"}]},
                token=token,
            )[0]
            == 200
        )
        assert (
            request(
                f"{movies}/bulk",
                json_body={
                    "mode": "replace",
                    "movies": [{"number": 1, "title": "One"}, {"number": 2, "title": "Two"}],
                },
                token=token,
            )[0]
            == 200
        )
        assert request(f"{movies}/2", method="DELETE", token=token)[0] == 204
        assert request(f"{movies}/2", method="DELETE", token=token)[0] == 404
        assert [movie.title for movie in load(service.path)] == ["One", "Third", "Fourth"]


def test_api_picture_upload_and_clear_with_openapi_security(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Movie"))
    data = io.BytesIO()
    Image.new("RGB", (4, 4), "navy").save(data, format="PNG")
    endpoint = "/api/v1/movies/1/picture"
    token = "test-editor-secret"
    with editor_server(service) as request:
        _, _, data_schema = request("/api/v1/openapi.json")
        schema = json.loads(data_schema)
        operation = schema["paths"]["/api/v1/movies/{number}/picture"]["post"]
        assert operation["security"] == [{"editorBearer": []}]
        assert "multipart/form-data" in operation["requestBody"]["content"]
        status, _, movie = request(
            endpoint,
            form={"storage": "embedded", "left": "1", "top": "1", "width": "2", "height": "2"},
            files={"picture": ("poster.png", data.getvalue())},
            token=token,
        )
        assert status == 200 and json.loads(movie)["picture_info"]["embedded"]
        status, _, poster = request(endpoint)
        assert status == 200
        assert Image.open(io.BytesIO(poster)).size == (2, 2)
        assert request(endpoint, method="DELETE", token=token)[0] == 204
        assert request(endpoint)[0] == 404


def test_api_catalog_preview_export_duplicates_backup_and_restore(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(original_title="Match", checked=True), Movie(original_title="Match")])
    token = "test-editor-secret"
    base = "/api/v1"
    with editor_server(service) as request:
        assert request(f"{base}/duplicates")[0] == 401
        assert request(f"{base}/movies")[0] == 200
        code, _, groups = request(f"{base}/duplicates", token=token)
        assert code == 200 and [
            [movie["number"] for movie in group] for group in json.loads(groups)["groups"]
        ] == [[1, 2]]
        assert request(f"{base}/backup", token=token, json_body={"name": "initial"})[0] == 201
        assert request(f"{base}/backup", token=token, json_body={"name": "initial"})[0] == 409
        assert json.loads(request(f"{base}/backups", token=token)[2]) == {"backups": ["initial"]}

        path = f"{base}/import"
        code, _, payload = request(
            path,
            token=token,
            form={"mode": "merge", "collision": "renumber"},
            files={"catalog": ("movies.csv", b"OriginalTitle,Year\r\nIncoming,2024\r\n")},
        )
        preview = json.loads(payload)
        assert code == 200 and preview["diff"] == {
            "incoming": 1,
            "processed": 1,
            "added": 1,
            "removed": 0,
            "changed": 0,
            "total": 3,
        }
        assert len(load(service.path)) == 2
        apply = {"preview": preview["preview"]}
        assert request(f"{path}/apply", token=token, json_body=apply)[0] == 200
        assert request(f"{path}/apply", token=token, json_body=apply)[0] == 422
        assert len(load(service.path)) == 3

        for kind in ("json", "xml", "csv", "html", "amc"):
            code, headers, body = request(f"{base}/export/{kind}?scope=Checked", token=token)
            assert (
                code == 200
                and headers["Content-Disposition"] == f'attachment; filename="catalog.{kind}"'
            )
            assert b"Match" in body and b"Incoming" not in body
        code, _, body = request(
            f"{base}/export/json?scope=Filtered&q=Incoming&field=original_title", token=token
        )
        assert code == 200
        assert [movie["original_title"] for movie in json.loads(body)["movies"]] == ["Incoming"]

        assert request(f"{base}/restore/initial", method="POST", token=token)[0] == 200
        assert [movie.original_title for movie in load(service.path)] == ["Match", "Match"]


def test_editor_all_matching_and_revision_checked_bulk_actions(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    movies = service.add_many([Movie(title=f"Film {i}") for i in range(26)])
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/?size=25", cookie=cookie)[2]
        assert b"Select all 26 matches" in page and b"Invert page" in page
        form = {
            "csrf": csrf,
            "action": "bulk",
            "bulk_field": "category",
            "bulk_value": "Comedy",
            "select_1": movie_revision(movies[0]),
            "select_26": movie_revision(movies[-1]),
        }
        assert request("/manage/selection", cookie=cookie, form=form)[0] == 303
        assert (
            request("/manage/selection", cookie=cookie, form={**form, "action": "duplicate"})[0]
            != 303
        )
        saved = load(service.path)
        assert [m.number for m in saved if m.category == "Comedy"] == [1, 26]
        assert (
            request(
                "/manage/selection",
                cookie=cookie,
                form={
                    "csrf": csrf,
                    "action": "duplicate",
                    "select_1": movie_revision(saved.get(1)),
                },
            )[0]
            == 303
        )
        assert load(service.path).get(27).category == "Comedy"


def test_web_report_with_checked_scope(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First", checked=True), Movie(title="Second")])
    with editor_server(service) as request:
        assert request("/reports")[0] == 200
        assert b"<title>AMC Python - Catalog</title>" in request("/")[2]
        assert b"<title>AMC Python - Print reports</title>" in request("/reports")[2]
        status, headers, html = request("/print?checked=1&lang=es")
        assert b"<title>AMC Python - " in html
        assert status == 200 and b"First" in html and b"Second" not in html
        assert b"print-report" in html and headers["Cache-Control"] == "no-store"


def test_private_catalog_accounts_and_revocation(tmp_path):
    service = CatalogService(tmp_path / "private.json")
    service.add(Movie(title="Private movie"))
    with editor_server(service, private=True) as request:
        for path in ("/", "/reports", "/movie/1", "/picture/1"):
            assert request(path)[1]["Location"] == "/login"
        assert request("/api/v1/movies")[0] == 401
        assert request("/api/v1/movies", token="test-editor-secret")[0] == 200
        _, headers, _ = request("/login", form={"secret": "reader-key"})
        reader = headers["Set-Cookie"].split(";", 1)[0]
        status, headers, page = request("/", cookie=reader)
        assert status == 200 and b"Private movie" in page and b"Add movie" not in page
        assert headers["Cache-Control"] == "no-store"
        csrf = field(page, "csrf")
        assert request("/edit/new", cookie=reader)[0] == 403
        assert request("/edit/new", cookie=reader, form={"csrf": csrf, "title": "Denied"})[0] == 403
        assert (
            request("/api/v1/movies", token="reader-key", json_body={"title": "Denied"})[0] == 401
        )
        assert request("/revoke", cookie=reader, form={"csrf": csrf})[0] == 403
        editor, key = login(request)
        assert request("/logout", cookie=editor, form={"csrf": key})[0] == 303
        assert request("/edit/new", cookie=editor)[0] == 303
        editor, key = login(request)
        assert request("/revoke", cookie=editor, form={"csrf": key})[0] == 303
        assert request("/", cookie=reader)[0] == 303
        assert request("/", cookie=editor)[0] == 303
        assert len(load(service.path)) == 1


def test_private_background_script_questions_cancel_and_logout(tmp_path):
    import time

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "ask.ifs").write_text(
        "var answer: string; begin Input('Title','Value',answer); SetField(fieldComments,answer); end.",
        encoding="utf-8",
    )
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        other, token = login(request)

        def start():
            status, _, page = request(
                "/manage/scripts/preview",
                cookie=cookie,
                form={"csrf": csrf, "numbers": "1", "script": "ask.ifs", "background": "1"},
            )
            assert status == 200
            return field(page, "job")

        def progress(job, **extra):
            return request(
                "/manage/scripts/progress", cookie=cookie, form={"csrf": csrf, "job": job, **extra}
            )

        def wait(job, needle):
            for _ in range(60):
                status, _, body = progress(job)
                assert status == 200, body[-400:]
                if needle in body:
                    return body
                time.sleep(0.025)
            pytest.fail(str(body[-400:]))

        job = start()
        wait(job, b"name='nonce'")
        assert field(request("/manage/scripts", cookie=cookie)[2], "job") == job
        assert job.encode() not in request("/manage/scripts", cookie=other)[2]
        assert (
            request("/manage/scripts/progress", cookie=other, form={"csrf": token, "job": job})[0]
            == 404
        )
        assert b"cancelled" in progress(job, cancel="1")[2]
        assert progress(job)[0] == 404
        job = start()
        page = wait(job, b"name='nonce'")
        assert progress(job, nonce=field(page, "nonce"), answer="<answer>")[0] == 200
        page = wait(job, b"name='preview'")
        assert b"&lt;answer&gt;" in page
        preview = field(page, "preview")
        job = start()
        assert request("/logout", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert (
            request("/manage/scripts/progress", cookie=other, form={"csrf": token, "job": job})[0]
            == 404
        )
        assert (
            request("/manage/apply", cookie=other, form={"csrf": token, "preview": preview})[0]
            == 422
        )
        assert not load(service.path).get(1).comments


def test_layout_safe_html_and_crop_per_movie(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    first = service.add(Movie(title="Title <script>"))
    second = service.add(Movie(title="Other"))
    with editor_server(service) as request:
        status, _, page = request(
            "/?choose_columns=1&column=year&order=year,title&widths=year:100,title:320"
        )
        assert status == 200 and b"width:320px" in page
        assert b"columns=year%2Ctitle" in page
        assert request("/?widths=year:0")[0] == 400
        assert request("/manage/template")[0] == 403
        cookie, csrf = login(request)
        assert request("/manage/template", cookie=cookie)[0] == 200
        form = {"csrf": csrf, "number": "1", "template": "<h2>$$ITEM_FORMATTEDTITLE</h2>"}
        status, _, page = request("/manage/template", cookie=cookie, form=form)
        assert status == 200 and b"<h2>Title &lt;script&gt;</h2>" in page
        for bad in (
            "<script>alert(1)</script>",
            "<p onclick='x'>text</p>",
            "<img src='https://invalid.test'>",
            "<b></p>",
        ):
            assert (
                request("/manage/template", cookie=cookie, form={**form, "template": bad})[0] == 422
            )
        image = io.BytesIO()
        Image.new("RGB", (10, 10), "navy").save(image, format="PNG")
        form = {
            "csrf": csrf,
            "revision_1": movie_revision(first),
            "revision_2": movie_revision(second),
            "storage": "Linked",
            "left_2": "0",
            "top_2": "1",
            "width_2": "6",
            "height_2": "5",
        }
        files = {"shared": ("cover.png", image.getvalue())}
        assert (
            request(
                "/manage/assign-pictures",
                cookie=cookie,
                form={**form, "width_2": "99"},
                files=files,
            )[0]
            == 422
        )
        assert not any(m.picture for m in load(service.path))
        assert request("/manage/assign-pictures", cookie=cookie, form=form, files=files)[0] == 303
        for movie, size in zip(load(service.path), [(10, 10), (6, 5)], strict=True):
            with Image.open(tmp_path / movie.picture) as picture:
                assert picture.size == size


def test_new_form_prefills_custom_default_and_accepts_override(tmp_path):
    from amc.schema_review import plan_field_change

    service = CatalogService(tmp_path / "library.json")
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    definition = custom_field_definitions(service.catalog.metadata)[0]
    plan = plan_field_change(
        service.catalog, definition, tag="Shelf", kind="ftString", position=1, default="B3"
    )
    service.replace_catalog(plan.catalog)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/edit/new", cookie=cookie)[2]
        assert b"name='custom_0' type='text' value='B3'" in page
        status, _, _ = request(
            "/edit/new", cookie=cookie, form={"csrf": csrf, "title": "Example", "custom_0": "A1"}
        )
        assert status == 303
        assert load(service.path).get(1).extras["Shelf"] == "A1"


def test_access_logs_omit_search_terms_and_private_paths(tmp_path, capsys):
    service = CatalogService(tmp_path / "private.json")
    service.add(Movie(title="Example"))
    with editor_server(service) as request:
        assert request("/?q=private-query")[0] == 200
        assert request("/unknown-private-path")[0] == 404
    log = capsys.readouterr().err
    assert "HTTP 200" in log
    assert "private-query" not in log and "unknown-private-path" not in log


def test_script_form_does_not_render_sensitive_parameter_defaults(tmp_path):
    service = CatalogService(tmp_path / "private.json")
    service.add(Movie(title="Movie"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "demo.ifs").write_text(
        "(*\n[Parameters]\nAccess_Token=secret-value|secret-value|Credential\nQuery=Moon|Moon|Title\n*)\nbegin end."
    )
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, _ = login(request)
        status, _, page = request("/manage/scripts?script=demo.ifs&numbers=1", cookie=cookie)
        assert status == 200 and b"parameter_Access_Token" in page
        assert b"secret-value" not in page and b"Moon" in page


def test_edit_returns_to_filtered_catalog_without_external_redirect(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Alien"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        query = "q=Ali&layout=Posters&redirect=https%3A%2F%2Fexample.org"
        detail = request("/movie/1?" + query, cookie=cookie)[2]
        assert b"href='/edit/1?q=Ali&amp;layout=Posters'" in detail
        editor = request("/edit/1?" + query, cookie=cookie)[2]
        assert b"action='/edit/1?q=Ali&amp;layout=Posters'" in editor
        assert b"href='/?q=Ali&amp;layout=Posters#movie-1'" in editor
        assert b"id='field-finder'" in editor and b"id='field-go'" in editor
        assert b"<div class='editor-footer'><button>Save movie</button></div>" in editor
        assert b"name='rating' type='text' value='' inputmode='decimal'" in editor
        status, headers, _ = request(
            "/edit/1?" + query,
            cookie=cookie,
            form={"revision": field(editor, "revision"), "csrf": csrf, "title": "Aliens"},
        )
        assert status == 303
        assert headers["Location"] == "/?q=Ali&layout=Posters#movie-1"
        assert load(service.path).get(1).title == "Aliens"


def test_management_navigation_is_read_only_and_preserves_filters(tmp_path):
    service = CatalogService(tmp_path / "local.json")
    service.add(Movie(title="Example"))
    initial = service.path.read_bytes()
    with editor_server(service, media_root=tmp_path, scripts_dir=tmp_path) as request:
        cookie, csrf = login(request)
        for route in [
            "",
            "/import",
            "/media",
            "/template",
            "/export?q=Example",
            "/backup",
            "/pictures",
            "/duplicates",
            "/custom-fields",
            "/scripts",
        ]:
            status, _, page = request("/manage" + route, cookie=cookie)
            assert status == 200, route
            if route in ["/media", "/import", "/pictures", "/backup", "/template"]:
                assert csrf.encode() in page
            if route.startswith("/export"):
                assert b"Example" in page
    assert service.path.read_bytes() == initial


def test_picture_assignment_rejections_preserve_original_catalog(tmp_path):
    service = CatalogService(tmp_path / "local.json")
    service.add(Movie(title="Example"))
    before = service.path.read_bytes()
    with editor_server(service) as request:
        cookie, csrf = login(request)
        revision = movie_revision(load(service.path).get(1))
        picture = ("example.png", b"example")
        for extra, files in [
            ({}, {}),
            ({"revision_1": revision}, {}),
            ({"revision_1": "outdated"}, {"shared": picture}),
            ({"revision_1": revision}, {"picture_2": picture}),
            ({"revision_1": revision}, {"shared": picture, "picture_1": picture}),
            ({"revision_1": revision, "storage": "unknown"}, {"shared": picture}),
            ({"revision_1": revision, "left_1": "2"}, {"shared": picture}),
        ]:
            status, _, _ = request(
                "/manage/assign-pictures", cookie=cookie, form={"csrf": csrf, **extra}, files=files
            )
            assert status == 422
            assert service.path.read_bytes() == before


def test_extras_navigation_and_loan_actions_after_reopen(tmp_path):
    service = CatalogService(tmp_path / "local.json")
    service.add(Movie(title="Movie"))
    service.check_out(1, "Reader")
    path = "/edit/1/extras"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert b"Check in" in request("/edit/1", cookie=cookie)[2]
        for invalid in ["/edit/1/unknown", "/edit/no", "/edit/1/extras/1"]:
            assert request(invalid, cookie=cookie)[0] == 404
        for title in ("First & second", "Other"):
            movie = load(service.path).get(1)
            assert (
                request(
                    path,
                    cookie=cookie,
                    form={
                        "csrf": csrf,
                        "action": "add",
                        "title": title,
                        "revision": movie_revision(movie),
                    },
                )[0]
                == 303
            )
        status, _, page = request(path, cookie=cookie)
        assert (
            status == 200
            and b"First &amp; second" in page
            and b"Move up" in page
            and b"Move down" in page
        )
        before = service.path.read_bytes()
        for index in ("0", "5"):
            movie = load(service.path).get(1)
            assert (
                request(
                    path,
                    cookie=cookie,
                    form={
                        "csrf": csrf,
                        "action": "up",
                        "index": index,
                        "revision": movie_revision(movie),
                    },
                )[0]
                == 422
            )
        assert service.path.read_bytes() == before


def test_web_entry_points_validate_configuration_and_bind_local_editor(tmp_path, monkeypatch):
    from unittest.mock import patch

    from amc import web

    path = tmp_path / "local.json"
    monkeypatch.delenv("AMC_WEB_EDITOR_SECRET", raising=False)
    monkeypatch.delenv("AMC_WEB_READERS", raising=False)
    with patch("amc.web.ThreadingHTTPServer") as server:
        web.main([str(path)])
        web.main([str(path), "--share-origin", "https://example.org"])
        with pytest.raises(SystemExit):
            web.main([str(path), "--private"])
        monkeypatch.setenv("AMC_WEB_READERS", "[]")
        with pytest.raises(SystemExit):
            web.main([str(path)])
        monkeypatch.setenv("AMC_WEB_READERS", '{"reader":"fictional"}')
        monkeypatch.setenv("AMC_WEB_EDITOR_SECRET", "example")
        web.main([str(path), "--host", "127.0.0.1", "--private", "--secure-cookies"])
        with pytest.raises(ValueError):
            web.run(path, auth=EditorAuth("example"), host="0.0.0.0")
        assert server.return_value.serve_forever.call_count == 3


@pytest.mark.parametrize("with_recording", [False, True])
def test_web_editor_applies_and_undoes_original_bundled_script(
    tmp_path, monkeypatch, with_recording
):
    repository = Path(__file__).resolve().parents[2]
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    service = CatalogService(tmp_path / "catalog.amc")
    script = "IMDB (Actor images).ifs" if with_recording else "ClearField.ifs"
    with ZipFile(repository / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        (scripts / script).write_bytes(archive.read(script))

    service.add(
        Movie(
            original_title="Example",
            director="Original Director",
            url="https://www.imdb.com/title/tt1234567/" if with_recording else "",
        )
    )
    files = None
    options = {"fields": "director"}
    if with_recording:
        recording = repository / "tests/fixtures/script-replays" / f"{script}.json"
        files = {"responses": (recording.name, recording.read_bytes())}
        options = {"option_BatchMode": "2", "option_NumberOfActors": "1", "option_ImageLayout": "1"}

    original = load(service.path).get(1)
    before = service.path.read_bytes()
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        status, _, page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={"csrf": csrf, "script": script, "numbers": "1", **options},
            files=files,
        )
        assert status == 200 and b"1 of 1 movies will change." in page
        assert service.path.read_bytes() == before
        preview = field(page, "preview")
        apply = {"csrf": csrf, "preview": preview}

        def fail_write(_service, _catalog):
            raise OSError("test injected save failure")

        with monkeypatch.context() as failed_save:
            failed_save.setattr(CatalogService, "_write", fail_write)
            assert request("/manage/apply", cookie=cookie, form=apply)[0] == 500
        assert service.path.read_bytes() == before and load(service.path).get(1) == original
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        saved = load(service.path).get(1)
        if with_recording:
            (actor,) = saved.extras["native_supplementary_records"]
            assert actor["title"] == "Sample Actor" and actor["picture_base64"]
        else:
            assert saved.director == ""
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert load(service.path).get(1) == original


def test_web_script_batch_uses_files_shows_messages_and_renumbers(tmp_path):
    import io

    service = CatalogService(tmp_path / "movies.amc")
    service.add(Movie(original_title="One"))
    service.add(Movie(original_title="Two"))
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "batch.ifs").write_text(
        "var seen: integer; log: TStringList; begin "
        "if seen = 0 then begin log := TStringList.Create; log.LoadFromFile('C:\\in\\list.txt'); end; "
        "seen := seen + 1; ShowMessage('<b>Movie ' + IntToStr(seen)); "
        "SetField(fieldNumber, IntToStr(3 - seen)); "
        "log.Add(GetField(fieldOriginalTitle)); log.SaveToFile('out.txt'); end.",
        encoding="utf-8",
    )
    before = service.path.read_bytes()
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        other, other_csrf = login(request)
        form = {"csrf": csrf, "script": "batch.ifs", "numbers": "1,2"}
        status, _, page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={**form, "input_name_1": "C:\\in\\list.txt", "output_files": "out.txt\r\n"},
            files={"input_file_1": ("private.txt", b"start\r\n")},
        )
        assert status == 200 and b"2 of 2 movies will change." in page
        assert b"&lt;b&gt;Movie 1" in page and b"<b>Movie" not in page
        assert service.path.read_bytes() == before
        tokens = re.findall(rb"name='preview' value='([^']+)'", page)
        apply, files = (token.decode() for token in tokens)
        assert (
            request(
                "/manage/scripts/files", cookie=other, form={"csrf": other_csrf, "preview": files}
            )[0]
            != 200
        )
        assert (
            request("/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": files})[0] >= 400
        )
        assert (
            request("/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": apply})[0] == 303
        )
        status, _, data = request(
            "/manage/scripts/files", cookie=cookie, form={"csrf": csrf, "preview": files}
        )
        assert status == 200
        assert ZipFile(io.BytesIO(data)).read("out.txt") == b"start\r\nOne\r\nTwo\r\n"
        assert {m.number: m.original_title for m in load(service.path)} == {2: "One", 1: "Two"}
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert {m.number: m.original_title for m in load(service.path)} == {1: "One", 2: "Two"}
        status, _, page = request("/manage/scripts/preview", cookie=cookie, form=form)
        assert b"was not selected" in page


def test_web_script_update_installs_reviewed_companion_units(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Alien"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    script = scripts / "update.ifs"
    original = "begin SetField(fieldComments, 'Original'); end."
    script.write_text(original, encoding="utf-8")
    revision = "uses Helper;\nbegin SetField(fieldComments, Message); end."
    monkeypatch.setattr("amc.web.download_script_update", lambda _name: revision.encode())
    monkeypatch.setattr(
        "amc.web.PublisherUnits.download",
        lambda _self, name: f"unit {name}; const Message='From companion'; end.".encode(),
    )
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        other, other_csrf = login(request)
        page = request("/manage/scripts/edit?script=update.ifs", cookie=cookie)[2]
        form = {"csrf": csrf, "script": script.name, "revision": field(page, "revision")}
        page = request("/manage/scripts/update", cookie=cookie, form=form)[2]
        assert b"<legend>helper.pas</legend>" in page and b"From companion" in page
        assert [path.name for path in scripts.iterdir()] == [script.name]
        save = {"csrf": csrf, "script": script.name, "preview": field(page, "preview")}
        save = {**save, "unit_helper": "private", "replace": "1"}
        status, _, page = request(
            "/manage/scripts/install", cookie=other, form={**save, "csrf": other_csrf}
        )
        assert status == 422 and b"review expired" in page
        source = {**form, "source": revision}
        assert request("/manage/scripts/save", cookie=cookie, form=source)[0] == 422
        assert script.read_text(encoding="utf-8") == original
        assert request("/manage/scripts/install", cookie=cookie, form=save)[0] == 303
        assert not list(scripts.glob("*.pas"))

        page = request("/manage/scripts/edit?script=update.ifs", cookie=cookie)[2]
        edited = revision.replace("Message)", "Message + '!')")
        form = {**form, "revision": field(page, "revision"), "source": edited}
        assert request("/manage/scripts/save", cookie=cookie, form=form)[0] == 303
        page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={"csrf": csrf, "script": script.name, "numbers": "1"},
        )[2]
        assert b"From companion!" in page


@pytest.mark.parametrize("extension", ["amc", "json"])
def test_web_extras_selection_sort_copy_links_and_pictures(tmp_path, extension):
    from PIL import Image

    folder = tmp_path / "catalog"
    folder.mkdir()
    Image.new("RGB", (4, 4)).save(folder / "still.png")
    Image.new("RGB", (4, 4)).save(tmp_path / "private.png")
    service = CatalogService(folder / f"movies.{extension}")
    records = [
        {"title": "Beta", "url": "https://example.test/<clip>", "picture_path": "still.png"},
        {"title": "Alpha", "url": "javascript:alert(1)"},
        {"title": "Gamma", "picture_path": str(tmp_path / "private.png")},
    ]
    service.add(paste_extras(Movie(title="One"), records, xml=False))
    service.add(Movie(title="Two"))
    path = "/edit/1/extras"

    def rows(number=1):
        return supplementary_rows(load(service.path).get(number))

    with editor_server(service) as request:
        cookie, csrf = login(request)

        def action(name, **values):
            form = {
                "csrf": csrf,
                "revision": movie_revision(load(service.path).get(1)),
                "action": name,
                **{key.replace("_", "-"): value for key, value in values.items()},
            }
            return request(path, cookie=cookie, form=form)[0]

        page = request("/movie/1")[2]
        assert b"<a href='https://example.test/&lt;clip&gt;'" in page
        assert b"javascript:alert(1)" in page and b"href='javascript" not in page
        assert b"/poster/1/extra/1" in page and b"/poster/1/extra/3" not in page
        assert request("/poster/1/extra/1")[0] == 200
        # A linked file outside the catalog's folder stays private.
        for hidden in ("2", "3", "4", "0", "x"):
            assert request(f"/poster/1/extra/{hidden}")[0] == 404

        assert b"name='extra-2'" in request(path, cookie=cookie)[2]
        before = service.path.read_bytes()
        assert action("check") == 422
        assert action("remove-selected", extra_0="1") == 422
        assert action("set", extra_0="1", field="checked", value="x") == 422
        assert action("sort", sort="unknown") == 422
        for target in ("9", "", "two"):
            assert action("copy", extra_0="1", target=target) == 422
        assert service.path.read_bytes() == before

        assert action("check", extra_0="1", extra_2="1") == 303
        assert [row.checked for row in rows()] == [True, False, True]
        assert action("uncheck", extra_0="1") == 303
        assert action("set", extra_0="1", extra_1="1", field="category", value="Clip") == 303
        assert [row.category for row in rows()] == ["Clip", "Clip", ""]
        assert action("sort", sort="title") == 303
        assert [row.title for row in rows()] == ["Alpha", "Beta", "Gamma"]
        assert action("sort", sort="title", reverse="1") == 303
        assert [row.title for row in rows()] == ["Gamma", "Beta", "Alpha"]
        assert action("copy", extra_1="1", extra_2="1", target="2") == 303
        assert [row.title for row in rows(2)] == ["Beta", "Alpha"]
        assert action("remove-selected", extra_0="1", extra_2="1", confirm="yes") == 303
        assert [row.title for row in rows()] == ["Beta"]


def test_web_movie_and_extra_forms_suggest_catalog_values(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(paste_extras(Movie(country="<Spain>"), [{"category": "Clip"}], xml=False))
    service.add(Movie(title="Two"))
    with editor_server(service) as request:
        cookie, _csrf = login(request)
        for path in ("/edit/2", "/edit/new"):
            page = request(path, cookie=cookie)[2]
            assert b"list='suggest-country'" in page
            assert b"<datalist id='suggest-country'><option value='&lt;Spain&gt;'>" in page
        page = request("/edit/2/extras", cookie=cookie)[2]
        assert b"<datalist id='suggest-category'><option value='Clip'>" in page


def test_web_changes_or_swaps_a_movie_number(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One"))
    service.add(Movie(title="Two"))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def change(movie, number, **values):
            revision = movie_revision(load(service.path).get(movie))
            form = {"csrf": csrf, "revision": revision, "number": number, **values}
            return request(f"/edit/{movie}/number", cookie=cookie, form=form)[0]

        assert b"/edit/1/number" in request("/edit/1", cookie=cookie)[2]
        for bad in ("", "0", "-1", "x", "2", "9999999999"):
            assert change(1, bad) == 422
        assert change(1, "7") == 303
        assert {m.number: m.title for m in load(service.path)} == {7: "One", 2: "Two"}
        assert change(7, "2", swap="1") == 303
        assert {m.number: m.title for m in load(service.path)} == {2: "One", 7: "Two"}


@pytest.mark.parametrize("extension", ["amc", "json"])
def test_web_edits_default_values_and_catalog_properties(tmp_path, extension):
    service = CatalogService(tmp_path / f"movies.{extension}")
    service.add(Movie(title="One"))
    with editor_server(service) as request:
        assert request("/manage/defaults")[0] == 403
        cookie, csrf = login(request)

        def send(path, **values):
            values["revision"] = field(request(path, cookie=cookie)[2], "revision")
            return request(path, cookie=cookie, form={"csrf": csrf, **values})[0]

        assert send("/manage/defaults", media_count="x") == 422
        assert (
            send(
                "/manage/defaults",
                country="<Spain>",
                extra_tag="clip",
                checked="1",
                comments="First\nSecond",
            )
            == 303
        )
        page = request("/manage/defaults", cookie=cookie)[2]
        assert b"First\nSecond" in page
        assert b"value='&lt;Spain&gt;'" in page and b"name='checked' value='1' checked" in page
        assert (
            b"name='country' type='text' value='&lt;Spain&gt;'"
            in (request("/edit/new", cookie=cookie)[2])
        )
        assert (
            b"name='tag' type='text' value='clip'" in (request("/edit/1/extras", cookie=cookie)[2])
        )

        assert send("/manage/properties", owner="<Me>", description="Mine") == 303
        assert b"value='&lt;Me&gt;'" in request("/manage/properties", cookie=cookie)[2]
        assert load(service.path).properties.owner == "<Me>"
        assert send("/manage/properties", description="x" * 20_001) == 422


def test_web_csv_export_uses_the_chosen_columns(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", country="Spain"))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def export(**values):
            form = {"csrf": csrf, "format": "csv", **values}
            status, _, body = request("/manage/export", cookie=cookie, form=form)
            return status, body

        status, body = export(csv_fields="title, country", csv_separator="Tab")
        assert status == 200 and body.decode("utf-8-sig").splitlines() == [
            "title\tcountry",
            "One\tSpain",
        ]
        assert export(csv_fields="nope")[0] == 422
        assert export(csv_fields="title", csv_dialect="AMC")[0] == 422
        assert b"country" in export()[1]


def test_web_import_updates_matching_movies_only(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", year=2000, country="Spain"))
    source = b"Title,Year,Director,Country\nONE,2000,Someone,\nNew,2001,Other,France\n"
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def preview(**values):
            form = {"csrf": csrf, "mode": "merge", "collision": "update", **values}
            files = {"catalog": ("films.csv", source)}
            return request("/manage/import", cookie=cookie, form=form, files=files)

        for bad in (
            {"rows": "0"},
            {"rows": "1-9"},
            {"rows": "x"},
            {"match": "x"},
            {"update_fields": "borrower"},
            {"collision": "error", "match": "url"},
        ):
            assert preview(**bad)[0] == 422, bad
        status, _, page = preview(match="title_year")
        assert status == 200 and b"1 of 2 incoming" in page
        token = re.search(rb"name='preview' value='([^']+)'", page)[1].decode()
        form = {"csrf": csrf, "preview": token}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
        (movie,) = load(service.path)
        assert (movie.title, movie.director, movie.country) == ("ONE", "Someone", "Spain")

        for bad in ("Title", "Title=nope", "=title"):
            assert preview(csv_columns=bad)[0] == 422, bad
        page = preview(collision="renumber", csv_columns="Title=\nDirector=Title")[2]
        assert b"<td>Someone</td>" in page and b"<td>ONE</td>" not in page


def test_web_sql_export_uses_the_chosen_layout(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="It's", year=2000))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def export(**values):
            form = {"csrf": csrf, "format": "sql", "scope": "All", **values}
            return request("/manage/export", cookie=cookie, form=form)

        status, _, body = export(
            sql_fields="title, year",
            sql_table="films",
            sql_extras="No",
            sql_action="Replace tables and add rows",
        )
        assert status == 200
        assert body.decode().splitlines() == [
            "DROP TABLE IF EXISTS films;",
            "CREATE TABLE films (NUM INT NOT NULL, FORMATTEDTITLE TEXT, YEAR INT, PRIMARY KEY (NUM));",
            "INSERT INTO films (NUM, FORMATTEDTITLE, YEAR) VALUES (1, 'It''s', 2000);",
        ]
        for bad in ({"sql_table": "a;b"}, {"sql_action": "x"}, {"sql_fields": "x"}):
            assert export(**bad)[0] == 422, bad
        assert export(preflight="1")[0] == 422
        assert b"CREATE TABLE movies" in export()[2]


def test_web_picture_manager_stays_inside_the_catalog_folder(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for path in (home / "in.png", tmp_path / "out.png"):
        Image.new("RGB", (40, 60), "red").save(path)
    service = CatalogService(home / "movies.json")
    service.add(Movie(title="One", picture="in.png"))
    service.add(Movie(title="Two", picture=str(tmp_path / "out.png")))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert b"Manage pictures" in request("/manage/convert-pictures", cookie=cookie)[2]

        def send(**values):
            form = {
                "csrf": csrf,
                "action": "Store pictures in the catalog",
                "include": "Movies and Extras",
                "source_copied": "1",
                "source_linked": "1",
                **values,
            }
            return request("/manage/convert-pictures", cookie=cookie, form=form)

        status, _, page = send(preflight="1")
        assert status == 200 and b"To change: 1" in page
        assert b"outside the catalog folder" in page
        assert load(service.path).get(1).picture == "in.png"
        for bad in ({"action": "x"}, {"numbers": "9"}, {"max_width": "-1"}):
            assert send(**bad)[0] in {404, 422}, bad
        assert b"Changed: 1" in send(numbers="1, 2")[2]
        saved = load(service.path)
        assert saved.get(1).extras["native_picture_base64"]
        assert saved.get(2).picture == str(tmp_path / "out.png")


def test_web_export_adds_pictures_to_the_download(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for path in (home / "in.png", tmp_path / "out.png"):
        Image.new("RGB", (4, 6), "red").save(path)
    service = CatalogService(home / "movies.json")
    service.add(Movie(title="One", picture="in.png"))
    service.add(Movie(title="Two", picture=str(tmp_path / "out.png")))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def export(**values):
            form = {"csrf": csrf, "format": "amc", "scope": "All", **values}
            return request("/manage/export", cookie=cookie, form=form)

        choice = "Copy pictures to the pictures folder"
        status, _, body = export(pictures=choice)
        assert status == 200
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            assert set(archive.namelist()) == {
                "catalog.amc",
                "catalog_pics/in.png",
                "picture-problems.txt",
            }
            assert b"outside the catalog folder" in archive.read("picture-problems.txt")
        assert b"Pictures: To change: 1" in export(pictures=choice, preflight="1")[2]
        assert export(pictures="x")[0] == 422
        assert export(pictures=choice, picture_source="x")[0] == 422
        source = PICTURE_SOURCES["stored"]
        report = export(pictures=choice, picture_source=source, preflight="1")[2]
        assert b"Pictures: To change: 0" in report
        assert export(format="xml", pictures="Store pictures in the catalog")[0] == 422


def test_web_picture_names_copies_and_pictures_export(tmp_path):
    Image.new("RGB", (4, 6), "red").save(tmp_path / "in.png")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", picture="in.png"))
    service.add(Movie(title="Two", picture="gone.png"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/manage/export", cookie=cookie)[2]
        assert b"File names for a pictures export" in page
        form = {"csrf": csrf, "format": "pictures", "scope": "All", "name_movie": "title"}
        status, _, body = request("/manage/export", cookie=cookie, form=form)
        assert status == 200
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            assert archive.namelist() == ["One.png", "picture-problems.txt"]
        bad = request("/manage/export", cookie=cookie, form={**form, "name_movie": "x"})
        assert bad[0] == 422

        form = {
            "csrf": csrf,
            "action": "Give copied pictures new names",
            "include": "Movies only",
            "source_copied": "1",
            "name_movie": "title",
            "name_prefix": "catalog",
        }
        assert b"Changed: 1" in request("/manage/convert-pictures", cookie=cookie, form=form)[2]
        assert load(service.path).get(1).picture == "movies_One.png"

        upload = {"picture": ("photo.png", (tmp_path / "in.png").read_bytes())}
        form = {
            "csrf": csrf,
            "revision": movie_revision(load(service.path).get(2)),
            "storage": "Copy to the pictures folder",
        }
        assert request("/edit/2/picture", cookie=cookie, form=form, files=upload)[0] == 303
        assert load(service.path).get(2).picture == "movies_pics/Two.png"
        assert (tmp_path / "movies_pics" / "Two.png").is_file()


def test_web_renumbers_after_sorting(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="B"), Movie(title="A"), Movie(title="C")])
    with editor_server(service) as request:
        assert request("/manage/renumber")[0] == 403
        cookie, csrf = login(request)

        def send(**values):
            return request("/manage/renumber", cookie=cookie, form={"csrf": csrf, **values})[0]

        def titles():
            return {movie.number: movie.title for movie in load(service.path)}

        assert b"all 3 movies" in request("/manage/renumber", cookie=cookie)[2]
        assert send(start="10") == 303
        assert titles() == {10: "B", 11: "A", 12: "C"}
        assert send(start="1", sort="title", descending="1") == 303
        assert titles() == {1: "C", 2: "B", 3: "A"}
        for bad in ({"start": "0"}, {"start": "x"}, {"sort": "nope"}, {"descending": "1"}):
            assert send(**bad) == 422
        assert titles() == {1: "C", 2: "B", 3: "A"}
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert titles() == {10: "B", 11: "A", 12: "C"}


def test_web_preferences_apply_to_a_plain_catalog_page(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="Alpha", borrower="Pat"), Movie(title="Beta")])
    with editor_server(service, secure=True) as request:
        assert b"Save preferences" in request("/preferences")[2]
        query = (
            "/preferences?save=1&layout=Table&size=25&sort=title&desc=1&choose_columns=1"
            "&column=borrower&order=title,borrower&widths=title:300&lang=es"
        )
        assert request(query, fetch_site="cross-site")[0] == 403
        status, headers, _ = request(query)
        assert status == 303 and "Secure" in headers["Set-Cookie"]
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        page = request("/", cookie=cookie)[2]
        assert page.index(b"Beta") < page.index(b"Alpha")
        assert b"width:300px" in page and b"<option selected>25</option>" in page
        assert b"sort=director&amp;" not in page and b"sort=borrower&amp;" in page
        # An address with its own display settings wins.
        page = request("/?sort=title&desc=0", cookie=cookie)[2]
        assert page.index(b"Alpha") < page.index(b"Beta") and b"width:300px" not in page
        assert b"value='es' selected" in request("/reports", cookie=cookie)[2]
        editor, _ = login(request)
        assert b"<html lang='es'>" in request("/edit/new", cookie=f"{editor}; {cookie}")[2]
        # A damaged cookie changes nothing and keeps the session.
        assert request("/", cookie="amc_preferences=size=7&layout=x")[0] == 200
        assert request("/manage", cookie=f"amc_preferences=size=7; {editor}")[0] == 200
        for bad in ("size=7", "sort=nope", "widths=title:1", "lang=xx", "columns=title,title"):
            assert request(f"/preferences?save=1&{bad}")[0] == 422
        assert "Max-Age=0" in request("/preferences?save=reset")[1]["Set-Cookie"]


def test_web_help_about_and_update_check(tmp_path, monkeypatch):
    from amc import updates

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Alpha"))
    found = [None, updates.AvailableUpdate("v9.9.9", "https://example.org/r", None)]

    def check(version):
        if not found:
            raise updates.UpdateCheckError("GitHub returned HTTP 500.")
        return found.pop(0)

    monkeypatch.setattr(updates, "check_for_update", check)
    with editor_server(service) as request:
        help_page = request("/help")[2]
        assert b"href='/login'" in help_page
        for guide in (
            "web-preferences",
            "web-natural-order",
            "web-picture-settings",
            "web-search-sites",
            "web-script-preferences",
            "deployment",
        ):
            assert f"/blob/main/docs/{guide}.md'".encode() in help_page
            assert (Path(__file__).parents[2] / "docs" / f"{guide}.md").is_file()
        assert b"Check for updates" not in request("/about")[2]
        assert request("/about", form={"csrf": "x"})[0] == 403
        cookie, csrf = login(request)
        assert b"href='/manage'" in request("/help", cookie=cookie)[2]
        assert b"Version " in request("/about", cookie=cookie)[2]
        for expected in (b"No newer stable", b"v9.9.9", b"HTTP 500"):
            status, _, page = request("/about", cookie=cookie, form={"csrf": csrf})
            assert status == 200 and expected in page


@pytest.mark.parametrize(("extension", "namespace"), [("json", "native"), ("json", "amc_xml")])
def test_web_changes_and_deletes_custom_fields_after_a_preview(tmp_path, extension, namespace):
    from amc.custom_fields import custom_field_definitions, editable_custom_fields

    service = CatalogService(tmp_path / f"movies.{extension}")
    service.add(Movie(title="Alien"))
    service.add_custom_field_definition(
        namespace=namespace, tag="Shelf", label="Shelf", field_type="ftString"
    )
    path = "/manage/custom-fields"
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def preview(**values):
            revision = field(request(path, cookie=cookie)[2], "definition")
            form = {"csrf": csrf, "action": "structure", "definition": revision, "position": "1"}
            return request(path, cookie=cookie, form={**form, **values})

        def apply(page):
            form = {"csrf": csrf, "preview": field(page, "preview")}
            return request("/manage/apply", cookie=cookie, form=form)

        before = service.path.read_bytes()
        status, _, page = preview(tag="Row", field_type="ftInteger", fill="4", default="7")
        assert status == 200 and "Shelf → Row".encode() in page and b"Blanks filled: 1" in page
        assert service.path.read_bytes() == before
        status, headers, _ = apply(page)
        assert status == 303 and headers["Location"] == path
        saved = load(service.path)
        values = editable_custom_fields(saved.get(1), saved.metadata)
        assert [(item.tag, item.kind, item.value) for item in values] == [("Row", "ftInteger", "4")]
        assert b"name='default' type='text' value='7'" in request(path, cookie=cookie)[2]

        assert preview(tag="Row", field_type="ftInteger", default="word")[0] == 422
        assert preview(tag="Row", field_type="ftInteger", position="9")[0] == 422
        page = preview(tag="Row", field_type="ftInteger", remove="1")[2]
        assert b"Delete Row" in page and apply(page)[0] == 303
        assert not custom_field_definitions(load(service.path).metadata)


def test_web_exports_and_prints_a_selection(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="Alpha"), Movie(title="Beta"), Movie(title="Gamma")])
    with editor_server(service) as request:
        cookie, csrf = login(request)
        chosen = {
            f"select_{number}": movie_revision(service.catalog.get(number)) for number in (1, 3)
        }
        for action, target in (("export", "/manage/export"), ("report", "/reports")):
            form = {"csrf": csrf, "action": action, "catalog_query": "q=a", **chosen}
            status, headers, _ = request("/manage/selection", cookie=cookie, form=form)
            location = headers["Location"]
            assert status == 303 and location == f"{target}?q=a&numbers=1%2C3"
            page = request(location, cookie=cookie)[2]
            assert b"value='1,3'" in page and b"selected>Selected" in page

        def export(**values):
            form = {"csrf": csrf, "format": "csv", "scope": "Selected", **values}
            status, _, body = request("/manage/export", cookie=cookie, form=form)
            return status, body

        status, body = export(numbers="3, 1")
        assert status == 200 and b"Alpha" in body and b"Gamma" in body and b"Beta" not in body
        for bad in ("", "x", "1,9"):
            assert export(numbers=bad)[0] == 422
            assert request(f"/print?scope=Selected&numbers={bad}")[0] == 422
        report = request("/print?scope=Selected&numbers=1,3&sort=title&descending=1")[2]
        assert report.index(b"Gamma") < report.index(b"Alpha") and b"Beta" not in report
        report = request("/print?scope=Filtered&query_q=beta")[2]
        assert b"Beta" in report and b"Alpha" not in report
        assert request("/print?sort=nope")[0] == 422
        status, _, body = request(
            "/api/v1/export/csv?scope=Selected&numbers=2", token="test-editor-secret"
        )
        assert status == 200 and b"Beta" in body and b"Alpha" not in body


def _png(color):
    data = io.BytesIO()
    Image.new("RGB", (4, 4), color).save(data, format="PNG")
    return data.getvalue()


def test_web_table_shows_any_field_as_a_column(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Long", length=200, country="spain", color_tag=1, comments="x" * 500),
            Movie(title="Short", length=90, country="France <b>"),
        ]
    )
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="My <shelf>", field_type="ftString"
    )
    with editor_server(service) as request:
        columns = "title,length,country,color_tag,comments,custom:Shelf"
        page = request(f"/?columns={columns}&sort=length&desc=0&widths=custom:Shelf:90")[2]
        assert page.index(b">90</td>") < page.index(b">200</td>")
        assert b"France &lt;b&gt;" in page and b"<td>Red</td>" in page
        assert b"My &lt;shelf&gt;</th>" in page and b"width:90px" in page
        assert b"x" * 199 + "…".encode() in page and b"x" * 200 not in page
        assert b"sort=length&amp;" in page
        # Country sorts without regard to case.
        page = request("/?columns=title&sort=country&desc=0")[2]
        assert page.index(b">Short</a>") < page.index(b">Long</a>")
        # A column that outlived its field is left out. Other names are refused.
        page = request("/?columns=title,custom:Gone")[2]
        assert b"</table>" in page and b"Gone</th>" not in page
        for bad in ("title,picture", "title,extras", "title,custom:<b>", "length"):
            assert request(f"/?columns={bad}")[0] == 400
        picked = "choose_columns=1&column=length&column=custom:Shelf&order=length,title"
        status, headers, _ = request(f"/preferences?save=1&{picked}")
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        assert status == 303
        page = request("/", cookie=cookie)[2]
        assert page.index(b">Length") < page.index(b"</a></th><th scope='col'>My")
        assert b"value='custom:Shelf' checked" in request("/preferences", cookie=cookie)[2]


def test_web_html_export_copies_verified_pictures(tmp_path):
    folder = tmp_path / "catalog"
    folder.mkdir()
    (tmp_path / "outside.png").write_bytes(_png("red"))
    for name, color in (("a", "red"), ("b", "blue")):
        (folder / name).mkdir()
        (folder / name / "cover.png").write_bytes(_png(color))
    (folder / "secret.png").write_text("not a picture")
    service = CatalogService(folder / "movies.json")
    service.add_many(
        [
            Movie(title="One", picture="a/cover.png"),
            Movie(title="Two", picture="b/cover.png"),
            Movie(title="Out", picture=str(tmp_path / "outside.png")),
            Movie(title="Bad", picture="secret.png"),
            Movie(title="None"),
        ]
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def export(files=None, **values):
            form = {"csrf": csrf, "format": "html", **values}
            status, headers, body = request("/manage/export", cookie=cookie, form=form, files=files)
            return status, headers.get("Content-Type"), body

        assert export()[1] == "text/html"
        for files in (None, {"template": ("t.html", b"$$ITEM_BEGIN$$ITEM_PICTURE$$ITEM_END")}):
            status, kind, body = export(files, html_pictures="Movie and Extra pictures")
            assert status == 200 and kind == "application/zip"
            with ZipFile(io.BytesIO(body)) as archive:
                assert sorted(archive.namelist()) == [
                    "catalog.html",
                    "picture-problems.txt",
                    "pictures/cover.png",
                    "pictures/movie-2-cover.png",
                ]
                problems = archive.read("picture-problems.txt").decode()
                assert "movie-3: The picture is outside" in problems and "movie-4" in problems
                page = archive.read("catalog.html").decode()
                assert 'src="pictures/movie-2-cover.png"' in page and "$$" not in page
        assert export(html_pictures="nope")[0] == 422


def test_web_saves_a_dropped_picture_and_remembers_its_storage(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="A <b>"))
    with editor_server(service) as request:
        page = request("/")[2]
        assert b"data-drop-number='1'" not in page and b"id='picture-drop'" not in page
        cookie, csrf = login(request)
        page = request("/", cookie=cookie)[2]
        assert b"data-drop-title='#1 A &lt;b&gt;'" in page and b"data-storage=''" in page

        def drop(**values):
            revision = movie_revision(load(service.path).get(1))
            form = {"csrf": csrf, "revision": revision, "catalog_query": "q=a&bad=1", **values}
            files = {"picture": ("cover.png", _png("red"))}
            return request("/edit/1/picture", cookie=cookie, form=form, files=files)

        status, headers, _ = drop(storage="Embedded")
        assert status == 303 and headers["Location"] == "/?q=a#movie-1"
        assert "Set-Cookie" not in headers
        status, headers, _ = drop(storage="Copy to the pictures folder", remember="1")
        assert status == 303 and list((tmp_path / "movies_pics").iterdir())
        kept = headers["Set-Cookie"].split(";", 1)[0]
        page = request("/", cookie=f"{cookie}; {kept}")[2]
        assert b"data-storage='pictures_folder'" in page
        page = request("/preferences", cookie=kept)[2]
        assert b"value='pictures_folder' selected" in page
        assert drop(storage="Nowhere", remember="1")[0] == 422
        assert request("/preferences?save=1&drop=nowhere")[0] == 422


def test_web_loans_page_manages_borrowers_and_groups(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="A <b>", media_label="BOX"),
            Movie(title="B", media_label="BOX"),
            Movie(title="C"),
        ]
    )
    with editor_server(service) as request:
        page = request("/loans")[2]
        assert b"No movies are on loan" in page and b"<form" not in page
        cookie, csrf = login(request)

        def send(**values):
            form = {"csrf": csrf, **values}
            status, headers, _ = request("/manage/loans", cookie=cookie, form=form)
            return status, headers.get("Location")

        def holders():
            return [movie.borrower for movie in load(service.path)]

        revision = movie_revision(service.catalog.get(1))
        form = {"csrf": csrf, "action": "loan", "select_1": revision}
        status, headers, _ = request("/manage/selection", cookie=cookie, form=form)
        assert status == 303 and headers["Location"] == "/loans?numbers=1"
        assert b"value='1'" in request("/loans?numbers=1", cookie=cookie)[2]

        assert send(action="add", name="Pat <x>") == (303, "/loans?borrower=Pat+%3Cx%3E")
        assert send(action="add", name="pat <X>")[0] == 422
        status, location = send(action="out", numbers="1", borrower="Pat <x>", same_label="1")
        assert status == 303 and holders() == ["Pat <x>", "Pat <x>", ""]
        page = request(location, cookie=cookie)[2]
        assert b"Pat &lt;x&gt;</a> (2)" in page and b"A &lt;b&gt;" in page and b"<b>" not in page
        assert b"check in 2 movies" in page
        assert b"<form" not in request("/loans?borrower=Pat+%3Cx%3E")[2]

        for bad in (
            {"action": "in"},
            {"action": "in", "in_3": "1"},
            {"action": "out", "numbers": "9", "borrower": "Pat"},
            {"action": "out", "numbers": "3", "borrower": ""},
            {"action": "out", "numbers": "1", "borrower": "Sam"},
            {"action": "remove", "name": "Pat <x>"},
            {"action": "remove", "name": "Pat <x>", "confirm": "1"},
            {"action": "remove", "name": "Nobody", "confirm": "0"},
            {"action": "nope"},
        ):
            assert send(**bad)[0] == 422, bad
        assert holders() == ["Pat <x>", "Pat <x>", ""]

        assert send(action="in", in_1="1", shown="Pat <x>")[0] == 303
        assert holders() == ["", "Pat <x>", ""]
        assert send(action="remove", name="Pat <x>", confirm="1") == (303, "/loans")
        assert holders() == ["", "", ""] and service_names(service.path) == []
        # A name that was never added disappears with its last loan.
        assert send(action="out", numbers="3", borrower="Sam")[0] == 303
        assert send(action="in", in_3="1", shown="Sam") == (303, "/loans")


def service_names(path):
    return CatalogService(path).borrowers()


def test_template_preview_shows_lists_and_served_pictures(tmp_path):
    folder = tmp_path / "catalog"
    folder.mkdir()
    (tmp_path / "outside.png").write_bytes(_png("red"))
    (folder / "cover.png").write_bytes(_png("blue"))
    (folder / "bad.png").write_text("not a picture")
    name = "'><script>alert(1)</script>"
    records = [
        {"title": name, "picture_path": "cover.png"},
        {"title": "Outside", "picture_path": str(tmp_path / "outside.png")},
        {"title": "Bad", "picture_path": "bad.png"},
        {"title": "None"},
    ]
    service = CatalogService(folder / "movies.json")
    service.add_many(
        [
            Movie(
                title=name, picture="cover.png", extras={"native_supplementary_records": records}
            ),
            Movie(title="Bad", picture="bad.png"),
            Movie(title="Plain"),
        ]
    )
    template = (
        "<h2>$$FILENAME</h2>$$ITEM_BEGIN<div>$$ITEM_RECNR $$ITEM_FORMATTEDTITLE $$ITEM_PICTURE"
        "$$ITEM_EXTRA_BEGIN<p>$$ITEM_EXTRA_TITLE$$ITEM_EXTRA_PICTURE</p>$$ITEM_EXTRA_END</div>"
        "$$ITEM_END"
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert b"up to 25 movies" in request("/manage/template", cookie=cookie)[2]

        def preview(source, number="1"):
            form = {"csrf": csrf, "number": number, "template": source}
            return request("/manage/template", cookie=cookie, form=form)

        status, headers, page = preview(template)
        assert status == 200
        policy = headers["Content-Security-Policy"]
        assert "img-src 'self' blob:;" in policy and "script-src 'self';" in policy
        assert b"<h2>movies.json</h2>" in page and b"<div>3 Plain " in page
        body = page.split(b"<div class='template-preview'>")[1]
        assert b"<script" not in body.split(b"</main>")[0]
        sources = re.findall(rb"<img src='([^']*)' alt='[^'<>]*'>", body)
        assert sources == [b"/poster/1", b"/poster/1/extra/1"] and body.count(b"<img") == 2
        for source in sources:
            assert request(source.decode())[0] == 200
        assert b"<div>1 " not in preview(template, "2")[2]
        assert preview(template, "99")[0] == 404
        for bad in ("$$ITEM_BEGIN<p>$$ITEM_END</p>", "$$ITEM_END", "x" * 16385, ""):
            assert preview(bad)[0] == 422
        assert preview("x", "one")[0] == 422


def test_web_html_export_resizes_pictures(tmp_path):
    image = io.BytesIO()
    Image.new("RGB", (200, 100), "navy").save(image, format="PNG")
    (tmp_path / "cover.png").write_bytes(image.getvalue())
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", picture="cover.png"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        assert b"name='html_max_width'" in request("/manage/export", cookie=cookie)[2]

        def export(**values):
            form = {"csrf": csrf, "format": "html", "html_pictures": "Movie pictures", **values}
            return request("/manage/export", cookie=cookie, form=form)

        status, _, body = export(html_max_width="80", html_max_height="90")
        assert status == 200
        with ZipFile(io.BytesIO(body)) as archive:
            with Image.open(io.BytesIO(archive.read("pictures/cover.png"))) as copy:
                assert copy.size == (80, 40)
        for bad in ("wide", "-1", "0", "20001", "9" * 30):
            assert export(html_max_width=bad)[0] == 422
        assert export(html_max_width="80", html_pictures="No")[0] == 422
    assert (tmp_path / "cover.png").read_bytes() == image.getvalue()


def test_web_script_preview_leaves_out_movies_and_changes(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    for title in ("One", "<Two>", "Three"):
        service.add(Movie(title=title, director="Before"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "fields.ifs").write_text(
        "begin SetField(fieldDirector, '<b>After'); SetField(fieldYear, '1999'); end.",
        encoding="utf-8",
    )
    before = service.path.read_bytes()
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)

        def preview(numbers="1,2,3"):
            status, _, page = request(
                "/manage/scripts/preview",
                cookie=cookie,
                form={"csrf": csrf, "script": "fields.ifs", "numbers": numbers},
            )
            assert status == 200
            return page

        page = preview()
        assert b"&lt;b&gt;After" in page and b"<b>After" not in page and b"<Two>" not in page
        assert page.count(b"type='checkbox' name='movie_") == 3
        assert page.count(b"type='checkbox' name='change_") == 6
        changes = re.findall(rb"name='change_1_(\d)' value='1' checked> ([^<]+)<", page)
        index = {label.decode(): number.decode() for number, label in changes}
        assert set(index) == {"Director", "Year"}
        base = {"csrf": csrf, "preview": field(page, "preview"), "choose": "1"}

        def apply(form):
            return request("/manage/apply", cookie=cookie, form=form)[0]

        year, director = index["Year"], index["Director"]
        for bad in (
            {},
            {"movie_1": "1"},
            {f"change_1_{year}": "1"},
            {"movie_1": "1", "change_1_2": "1"},
            {"movie_4": "1", "change_4_0": "1"},
            {"movie_1": "yes", f"change_1_{year}": "1"},
            {"movie_1": "1", f"change_1_{year}": "1", "title": "Injected"},
            {"movie_1": "1", "change_1_-1": "1"},
        ):
            assert apply({**base, **bad}) == 422, bad
        assert service.path.read_bytes() == before
        chosen = {
            "movie_1": "1",
            f"change_1_{year}": "1",
            # The movie's own box is clear, so its changes do not count.
            f"change_2_{year}": "1",
            "movie_3": "1",
            f"change_3_{director}": "1",
        }
        assert apply({**base, **chosen}) == 303
        assert [(m.title, m.year, m.director) for m in load(service.path)] == [
            ("One", 1999, "Before"),
            ("<Two>", None, "Before"),
            ("Three", None, "<b>After"),
        ]
        assert apply({**base, **chosen}) == 422
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert all((m.year, m.director) == (None, "Before") for m in load(service.path))

        page = preview("1")
        base["preview"] = field(page, "preview")
        CatalogService(service.path).set_script_locks(["director"])
        assert apply({**base, "movie_1": "1", f"change_1_{year}": "1"}) == 422
        assert b"Director" not in preview("1")
        # Another session cannot use the preview.
        other, other_csrf = login(request)
        form = {**base, "csrf": other_csrf, "preview": field(preview("1"), "preview")}
        assert request("/manage/apply", cookie=other, form=form)[0] == 422


def test_web_script_language_filter_and_default_values(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    header = "(*\n[Infos]\nLanguage={}\n[Options]\nMode=2|1|1=One|2=Two|3=Three\n*)\nbegin end."
    (scripts / "both.ifs").write_text(header.format("EN,FR"), encoding="utf-8")
    (scripts / "czech.ifs").write_text(header.format("<CZ>"), encoding="utf-8")
    (scripts / "none.ifs").write_text("begin end.", encoding="utf-8")
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)

        def listed(query):
            page = request("/manage/scripts" + query, cookie=cookie)[2]
            assert b"<CZ>" not in page
            return re.findall(r"<option value='([^']+)\.ifs'", page.decode()), page

        assert listed("")[0] == ["both", "czech", "none"]
        assert listed("?language=fr")[0] == ["both"]
        assert listed("?language=%3F")[0] == ["none"]
        assert listed("?language=%27%3E%3Cscript%3E")[0] == ["both", "czech", "none"]
        # An open script stays in the list.
        assert listed("?language=EN&script=czech.ifs")[0] == ["both", "czech"]

        def mode(query="?script=both.ifs&numbers=1"):
            page = listed(query)[1]
            return re.search(rb"<option value='(\d)' selected>(?:One|Two|Three)", page)[1]

        assert mode() == b"2"
        form = {"csrf": csrf, "script": "both.ifs", "numbers": "1", "language": "FR"}
        assert (
            request(
                "/manage/scripts/preview",
                cookie=cookie,
                form={**form, "option_Mode": "3", "remember": "1"},
            )[0]
            == 200
        )
        assert mode() == b"3"
        status, headers, _ = request("/manage/scripts/defaults", cookie=cookie, form=form)
        assert status == 303
        location = headers["Location"]
        assert location == "/manage/scripts?script=both.ifs&numbers=1&language=FR&defaults=1"
        assert mode(location.removeprefix("/manage/scripts")) == b"1"
        assert mode() == b"2"
        assert request("/manage/scripts/defaults", form=form)[0] == 403
        assert (
            request(
                "/manage/scripts/defaults", cookie=cookie, form={**form, "script": "../both.ifs"}
            )[0]
            == 404
        )


def test_web_script_properties_rewrite_only_the_header(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    script = scripts / "tool.ifs"
    original = (
        b"(*\r\n[Infos]\r\nTitle=Caf\xe9 </textarea>\r\nX-Note=keep\r\nComments=a|b\r\n"
        b"[Options]\r\nMode=1|1|1=One|2=Two\r\nDeep=0|0|0=No|1=Yes\r\n"
        b"[Parameters]\r\nApiKey=hidden-value|hidden-value|Key\r\n*)\r\nbegin { \x81 }\nend."
    )
    script.write_bytes(original)
    path = "/manage/scripts/properties"
    with editor_server(service, scripts_dir=scripts) as request:
        assert request(f"{path}?script=tool.ifs")[0] == 403
        cookie, csrf = login(request)
        assert request(f"{path}?script=../tool.ifs", cookie=cookie)[0] == 404
        status, _, page = request(f"{path}?script=tool.ifs", cookie=cookie)
        assert status == 200 and b"hidden-value" not in page
        assert "Café &lt;/textarea&gt;" in page.decode() and b"\na\nb</textarea>" in page
        form = {
            "csrf": csrf,
            "script": "tool.ifs",
            "revision": field(page, "revision"),
            "title": "Café </textarea>",
            "comments": "a\r\nb",
            "get_info": "1",
            "requires_movies": "1",
            "option_0_name": "Mode",
            "option_0_default": "1",
            "option_0_choices": "1=One\r\n2=Two",
            "option_1_name": "Deep",
            "option_1_default": "0",
            "option_1_choices": "0=No\r\n1=Yes",
            "option_2_name": "",
            "option_2_default": "0",
            "parameter_0_name": "ApiKey",
            "parameter_0_default": "",
            "parameter_0_description": "Key",
        }
        assert request(path, cookie=cookie, form=form)[0] == 303
        assert script.read_bytes() == original and not script.with_suffix(".ifs.bak").exists()
        for bad in (
            {"title": "*) begin end."},
            {"title": "Łódź"},
            {"option_0_default": "9"},
            {"option_0_choices": "One"},
            {"option_0_order": "first"},
            {"option_2_choices": "1=One"},
            {"option_1_name": "mode"},
            {"revision": "0" * 64},
        ):
            assert request(path, cookie=cookie, form={**form, **bad})[0] == 422, bad
        incomplete = {k: v for k, v in form.items() if k != "option_1_name"}
        assert request(path, cookie=cookie, form=incomplete)[0] == 422
        assert request(path, cookie=cookie, form={**form, "csrf": "bad"})[0] == 403
        assert script.read_bytes() == original
        changed = {
            **form,
            "title": "Outil",
            "option_1_order": "0",
            "option_2_name": "New",
            "option_2_default": "5",
        }
        status, headers, _ = request(path, cookie=cookie, form=changed)
        assert status == 303 and headers["Location"] == "/manage/scripts?script=tool.ifs"
        assert script.read_bytes() == original.replace(
            b"Title=Caf\xe9 </textarea>", b"Title=Outil"
        ).replace(
            b"Mode=1|1|1=One|2=Two\r\nDeep=0|0|0=No|1=Yes",
            b"Deep=0|0|0=No|1=Yes\r\nMode=1|1|1=One|2=Two\r\nNew=5|5",
        )
        assert script.with_suffix(".ifs.bak").read_bytes() == original
        assert request(path, cookie=cookie, form=changed)[0] == 422


def test_web_selection_nfo_and_batch_editor(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    first = service.add(Movie(title="Fish & Chips"))
    service.add(Movie(title="Other"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "select_1": movie_revision(first)}
        status, _, data = request(
            "/manage/selection", cookie=cookie, form={**form, "action": "nfo"}
        )
        assert status == 200
        with ZipFile(io.BytesIO(data)) as archive:
            assert archive.namelist() == ["1.nfo"]
            assert b"Fish &amp; Chips" in archive.read("1.nfo")
        status, headers, _ = request(
            "/manage/selection", cookie=cookie, form={**form, "action": "batch_edit"}
        )
        assert status == 303
        status, _, page = request(headers["Location"], cookie=cookie)
        assert status == 200
        change = {
            "csrf": csrf,
            "numbers": field(page, "numbers"),
            "catalog_revision": field(page, "catalog_revision"),
            "category": "Drama",
        }
        assert request("/manage/batch-edit", cookie=cookie, form=change)[0] == 303
        assert request("/manage/batch-edit", cookie=cookie, form=change)[0] == 422
    assert [m.category for m in load(service.path)] == ["Drama", ""]


@pytest.mark.parametrize("layout", ["Table", "Posters"])
def test_movie_links_prefer_saved_card_with_full_fallback(tmp_path, layout):
    from html import unescape

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Alien", year=1979, comments="Full record"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(f"/?layout={layout}&q=Alien", cookie=cookie)[2].decode()
        href = unescape(re.search(r"href='(/movie/1[^']+)'", page)[1])
        assert "movie_view=template" in href and "q=Alien" in href
        assert b"<article" in request(href, cookie=cookie)[2]
        form = {
            "csrf": csrf,
            "name": "Movie",
            "action": "save",
            "template": "<b>$$ITEM_FORMATTEDTITLE</b>",
        }
        assert request("/manage/template", cookie=cookie, form=form)[0] == 200
        card = request(href, cookie=cookie)[2]
        assert b"<b>Alien</b>" in card and b"Full details" in card
        assert b"<b>Alien</b>" not in request(href)[2]
        assert b"Full record" in request("/movie/1", cookie=cookie)[2]
        from amc.web_templates import revision

        invalid = {
            **form,
            "revision": revision(form["template"]),
            "template": "<script>bad()</script>",
        }
        assert request("/manage/template", cookie=cookie, form=invalid)[0] == 200
        full = request(href, cookie=cookie)[2]
        assert b"Full record" in full and b"bad()" not in full
