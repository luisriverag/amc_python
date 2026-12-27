"""Picture upload, groups, single pages and sorting for Extras on the web."""

import io

import pytest
from PIL import Image
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.supplementary import paste_extras, supplementary_rows
from amc.web_edit import movie_revision

RECORDS = [
    {"title": "Beta", "category": "Clip", "checked": True},
    {"title": "Alpha", "category": "Clip"},
    {"title": "<Gamma>", "category": ""},
]


def _png(color="red") -> bytes:
    data = io.BytesIO()
    Image.new("RGB", (8, 6), color).save(data, format="PNG")
    return data.getvalue()


def _service(tmp_path, extension="json", movies=1, xml=False) -> CatalogService:
    service = CatalogService(tmp_path / f"movies.{extension}")
    for number in range(movies):
        service.add(paste_extras(Movie(title=f"Movie {number}"), RECORDS, xml=xml))
    return service


def _sender(service, request, cookie, csrf):
    def send(path, files=None, **values):
        revision = movie_revision(load(service.path).get(1))
        form = {"csrf": csrf, "revision": revision, **values}
        return request(path, cookie=cookie, form=form, files=files)

    return send


@pytest.mark.parametrize("extension", ["json", "amc"])
def test_upload_and_remove_an_extra_picture(tmp_path, extension):
    service = _service(tmp_path, extension)
    path = "/edit/1/extras/2"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        for storage, embedded in (
            ("Embedded", True),
            ("Linked", False),
            ("Copy to the catalog folder", False),
            ("Copy to the pictures folder", False),
        ):
            files = {"picture": ("still.png", _png())}
            status, headers, _ = send(path, files, action="upload", storage=storage)
            assert status == 303 and headers["Location"] == path
            row = supplementary_rows(load(service.path).get(1))[1]
            assert row.title == "Alpha" and row.picture.endswith(".png")
            record = load(service.path).get(1).extras["native_supplementary_records"][1]
            assert bool(record.get("picture_base64")) == embedded
            assert request("/poster/1/extra/2")[2] == _png()
            page = request(path, cookie=cookie)[2]
            assert b"download='Alpha.png'" in page and b"Remove picture" in page
        assert (tmp_path / "still.png").is_file()
        assert send(path, action="clear-picture")[0] == 303
        assert supplementary_rows(load(service.path).get(1))[1].picture == ""
        assert request("/poster/1/extra/2")[0] == 404
        assert (tmp_path / "still.png").is_file()

        before = service.path.read_bytes()
        names = sorted(item.name for item in tmp_path.rglob("*"))
        for files, values in (
            ({"picture": ("x.png", b"not a picture")}, {"storage": "Linked"}),
            ({"picture": ("x.png", _png())}, {"storage": "Elsewhere"}),
            (None, {}),
        ):
            assert send(path, files, action="upload", **values)[0] == 422
        assert service.path.read_bytes() == before
        assert sorted(item.name for item in tmp_path.rglob("*")) == names


def test_create_extras_from_picture_files(tmp_path):
    service = _service(tmp_path)
    path = "/edit/1/extras"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        files = {"pictures[]": ("One.png", _png()), "pictures[]1": ("Two.png", _png("blue"))}
        assert send(path, files, action="upload-new", storage="Embedded")[0] == 303
        rows = supplementary_rows(load(service.path).get(1))
        assert [row.title for row in rows[3:]] == ["One", "Two"]
        assert request("/poster/1/extra/5")[2] == _png("blue")
        files["pictures[]1"] = ("notes.txt", b"text")
        status, _, page = send(path, files, action="upload-new", storage="Linked")
        assert status == 422 and b"notes" in page
        assert not list(tmp_path.glob(".movies.json-pictures/*"))
        assert len(supplementary_rows(load(service.path).get(1))) == 5


def test_a_repeated_file_field_keeps_every_file():
    from amc.web_workflows import parse_upload

    def body(name):
        part = f'--x\r\nContent-Disposition: form-data; name="{name}"; filename="%s"\r\n\r\n%s\r\n'
        return ((part % ("a", "1")) + (part % ("b", "2")) + "--x--\r\n").encode()

    _, files = parse_upload("multipart/form-data; boundary=x", body("pictures[]"))
    assert [(item.name, item.data) for item in files.values()] == [("a", b"1"), ("b", b"2")]
    with pytest.raises(ValueError, match="duplicate"):
        parse_upload("multipart/form-data; boundary=x", body("picture"))


def test_failed_save_removes_uploaded_files(tmp_path, monkeypatch):
    service = _service(tmp_path)
    monkeypatch.setattr(service, "_write", lambda _catalog: (_ for _ in ()).throw(OSError("full")))
    for storage in (None, "catalog_folder", "pictures_folder"):
        with pytest.raises(OSError, match="full"):
            service.upload_extra_pictures(
                1, [(0, "still.png", _png())], embed=False, storage=storage
            )
    assert not list(tmp_path.rglob("*.png"))


def test_xml_extras_link_to_uploads(tmp_path):
    service = _service(tmp_path, xml=True)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        path = "/edit/1/extras/1"
        assert b"<option value='Embedded'" not in request(path, cookie=cookie)[2]
        files = {"picture": ("still.png", _png())}
        assert send(path, files, action="upload", storage="Embedded")[0] == 422
        assert send(path, files, action="upload", storage="Linked")[0] == 303
        assert request("/poster/1/extra/1")[0] == 200


def test_single_page_links_neighbors_and_follows_moves(tmp_path):
    service = _service(tmp_path)
    with editor_server(service) as request:
        assert request("/edit/1/extras/1")[0] == 403
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        first = request("/edit/1/extras/1", cookie=cookie)[2]
        assert b"Next Extra" in first and b"Previous Extra" not in first
        middle = request("/edit/1/extras/2", cookie=cookie)[2]
        assert b"href='/edit/1/extras/1'>Previous" in middle
        assert b"href='/edit/1/extras/3'>Next" in middle
        last = request("/edit/1/extras/3", cookie=cookie)[2]
        assert b"&lt;Gamma&gt;" in last and b"<Gamma>" not in last
        for bad in ("0", "4", "x", "01", "1/2"):
            assert request(f"/edit/1/extras/{bad}", cookie=cookie)[0] == 404
        assert request("/edit/1/other/1", cookie=cookie)[0] == 404
        assert send("/edit/1/extras/9", action="clear-picture")[0] == 404
        assert send("/edit/1/extras/1", action="down")[1]["Location"] == "/edit/1/extras/2"
        # The address names the Extra. A different index in the form has no effect.
        assert send("/edit/1/extras/1", action="edit", index="2", title="New")[0] == 303
        titles = [row.title for row in supplementary_rows(load(service.path).get(1))]
        assert titles == ["New", "Beta", "<Gamma>"]
        location = send("/edit/1/extras/3", action="remove", confirm="yes")[1]["Location"]
        assert location == "/edit/1/extras"


def test_groups_tick_boxes_without_javascript(tmp_path):
    service = _service(tmp_path)
    path = "/edit/1/extras"
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def ticked(query):
            page = request(path + query, cookie=cookie)[2].decode()
            return [
                index for index in range(3) if f"name='extra-{index}' value='1' checked" in page
            ]

        assert ticked("") == [] and ticked("?select=all") == [0, 1, 2]
        assert ticked("?select=checked") == [0] and ticked("?select=unchecked") == [1, 2]
        assert ticked("?group=category&select=group&place=0") == [0, 1]
        assert ticked("?group=category&select=group&place=99") == []
        assert ticked("?group=%3Cb%3E&select=group&place=x") == []
        page = request(path + "?group=category", cookie=cookie)[2]
        assert b"<h3>Clip (2)</h3>" in page and b"<h3>No value (1)</h3>" in page
        send = _sender(service, request, cookie, csrf)
        response = send(path, action="check", group="category", **{"extra-1": "1"})
        assert response[1]["Location"] == path + "?group=category"


def test_sort_extras_across_movies(tmp_path):
    service = _service(tmp_path, movies=3)

    def titles(number):
        return [row.title for row in supplementary_rows(load(service.path).get(number))]

    start = titles(1)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        path = "/manage/sort-extras"
        assert request(path)[0] == 403
        assert b"Then by" in request(path, cookie=cookie)[2]
        for bad in (
            {"sort": "unknown", "scope": "All"},
            {"scope": "All"},
            {"sort": "title", "sort2": "title", "scope": "All"},
            {"sort": "title", "scope": "Selected", "numbers": "9"},
            {"sort": "title", "scope": "Checked"},
        ):
            assert send(path, **bad)[0] == 422
        assert titles(1) == start
        values = {"sort": "category", "sort2": "title", "scope": "Selected", "numbers": "1, 3"}
        status, _, page = send(path, **values)
        assert status == 200 and b"Sorted the Extras of 2 movies." in page
        assert titles(1) == titles(3) == ["Alpha", "Beta", "<Gamma>"] and titles(2) == start
        assert send("/manage/undo")[0] == 303
        assert titles(1) == titles(3) == start
        # One movie, several fields.
        assert send("/edit/1/extras", action="sort", sort="number", reverse="1")[0] == 303
        assert titles(1) == start[::-1]


def test_private_readers_cannot_open_or_change_extras(tmp_path):
    service = _service(tmp_path)
    with editor_server(service, private=True) as request:
        headers = request("/login", form={"secret": "reader-key"})[1]
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        assert request("/movie/1", cookie=cookie)[0] == 200
        for path in ("/edit/1/extras", "/edit/1/extras/1", "/manage/sort-extras"):
            assert request(path, cookie=cookie)[0] == 403
            assert request(path, cookie=cookie, form={"csrf": "x", "action": "sort"})[0] == 403


def test_upload_options_are_limited_to_one_picture_request(tmp_path):
    service = _service(tmp_path)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        file = {"picture": ("still.png", _png())}
        cover = "/edit/1/picture"
        extra = "/edit/1/extras/1"
        for path in (cover, extra):
            assert send(path, file, action="upload", max_height="0")[0] == 422
            assert send(path, file, action="upload", max_width="20001")[0] == 422
            assert send(path, file, action="upload", max_width="3.5")[0] == 422
        assert send(cover, file, max_width="4", convert_jpeg="1")[0] == 303
        assert send(extra, file, action="upload", max_height="3")[0] == 303
        for path, kind in (("/poster/1", "JPEG"), ("/poster/1/extra/1", "PNG")):
            with Image.open(io.BytesIO(request(path, cookie=cookie)[2])) as image:
                assert image.size == (4, 3) and image.format == kind
        assert send(extra, file, action="upload", convert_jpeg="1")[0] == 303
        assert request("/poster/1/extra/1", cookie=cookie)[1]["Content-Type"] == "image/jpeg"
        assert send(cover, file)[0] == 303
        assert request("/poster/1", cookie=cookie)[2] == _png()


def test_desktop_picture_link_and_manager_selection(tmp_path):
    service = _service(tmp_path, movies=2)
    (tmp_path / "poster.png").write_bytes(_png())
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        assert send("/edit/1/picture", picture_link="../private.png")[0] == 422
        assert send("/edit/1/picture", picture_link="movies.json")[0] == 422
        assert send("/edit/1/picture", picture_link="poster.png")[0] == 303
        assert load(service.path).get(1).picture == "poster.png"
        assert request("/poster/1")[2] == _png()
        mark = movie_revision(load(service.path).get(1))
        status, headers, _ = send("/manage/selection", action="manage_pictures", select_1=mark)
        assert status == 303
        page = request(headers["Location"], cookie=cookie)[2]
        assert b"name='numbers' type='text' value='1'" in page
        assert send("/edit/1/out", borrower="Pat")[0] == 303
        assert b"readonly value='Pat'" in request("/edit/1", cookie=cookie)[2]
        assert send("/edit/1/in")[0] == 303


def test_desktop_extras_clipboard_and_local_files(tmp_path):
    import shutil

    from test_access_table import web_server

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = _service(tmp_path)
    service.add(Movie(title="Destination"))
    file = tmp_path / "Clip.mp4"
    file.write_bytes(b"private media contents")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/1/extras")
        page.locator("[name=extra-1]").check()
        page.locator("[data-copy-extras]").click()
        page.goto(base + "/edit/2/extras")
        with page.expect_navigation():
            page.locator("[value=paste]").click()
        panel = page.locator("[data-transfer-extras]")
        panel.locator("input[type=file]").set_input_files(file)
        with page.expect_navigation(), page.expect_request(lambda r: r.method == "POST") as req:
            panel.locator("[value=files]").click()
        assert "private media contents" not in req.value.post_data
        page.goto(base + "/edit/2/extras/2")
        assert page.locator("#local-media").get_attribute("data-path") == "Clip.mp4"
        page.locator("[name=position]").fill("1")
        with page.expect_navigation():
            page.locator("[value=position]").click()
        assert page.url.endswith("/edit/2/extras/1")
        assert [r.title for r in supplementary_rows(load(service.path).get(2))] == ["Clip", "Alpha"]
        browser.close()


def test_desktop_extra_clipboard_rejects_stale_source_and_unsafe_files(tmp_path):
    service = _service(tmp_path, movies=2)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        send = _sender(service, request, cookie, csrf)
        before = service.path.read_bytes()
        path = "/edit/1/extras"
        assert send(path, action="paste", source="2", indexes="0", source_revision="old")[0] == 422
        assert send(path, action="files", filenames="../outside.mp4")[0] == 422
        assert send(path, action="files", filenames="https://unsafe")[0] == 422
        assert service.path.read_bytes() == before
