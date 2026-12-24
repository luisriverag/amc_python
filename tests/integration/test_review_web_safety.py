"""Web forms that are out of date, incomplete or slow."""

import io
import socket
import threading
from http.server import ThreadingHTTPServer

import pytest
from PIL import Image
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.custom_fields import add_custom_field_definition, shown_custom_fields
from amc.model import Movie
from amc.storage import load
from amc.web import CatalogWebState, handler_for
from amc.web_edit import movie_revision


def _with_fields(service, *tags):
    catalog = load(service.path) if service.path.exists() else service.catalog
    catalog.metadata = {"amc_xml": {}}
    for tag in tags:
        add_custom_field_definition(
            catalog, namespace="amc_xml", tag=tag, label=tag, field_type="ftString"
        )
    service.replace_catalog(catalog)


@pytest.mark.parametrize("path", ["/edit/1", "/edit/new"])
def test_an_old_movie_form_cannot_fill_the_wrong_custom_field(tmp_path, path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="A"))
    _with_fields(service, "Shelf", "Box")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(path, cookie=cookie)[2]
        form = {"csrf": csrf, "title": "A", "custom_0": "left"}
        form["custom_revision"] = field(page, "custom_revision")
        if path == "/edit/1":
            form["revision"] = field(page, "revision")
        _with_fields(service, "Box", "Shelf")
        before = service.path.read_bytes()
        status, _, page = request(path, cookie=cookie, form=form)
        assert status == 422 and b"custom fields of this catalog changed" in page
        # The new form does not offer the value for the other field either.
        assert b"value='left'" not in page
        assert service.path.read_bytes() == before
        form["custom_revision"] = field(page, "custom_revision")
        assert request(path, cookie=cookie, form=form)[0] == 303
        saved = load(service.path)
        movie = list(saved)[-1]
        values = {f.tag: f.value for f in shown_custom_fields(movie, saved.metadata)}
        assert values == {"Box": "left", "Shelf": ""}


def test_an_old_loans_page_cannot_return_another_loan(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="A"))
    service.check_out_many([1], "Pat")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "action": "in"}
        form["in_1"] = field(request("/loans", cookie=cookie)[2], "in_1")
        service.check_in_many([1])
        service.check_out_many([1], "Sam")
        assert request("/manage/loans", cookie=cookie, form=form)[0] == 422
        assert load(service.path).get(1).borrower == "Sam"
        form["in_1"] = field(request("/loans", cookie=cookie)[2], "in_1")
        assert request("/manage/loans", cookie=cookie, form=form)[0] == 303
        assert load(service.path).get(1).borrower == ""


def test_a_dropped_picture_without_a_storage_choice_gets_an_answer(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    movie = service.add(Movie(title="A"))
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), "red").save(stream, "PNG")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "revision": movie_revision(movie), "remember": "1"}
        files = {"picture": ("a.png", stream.getvalue())}
        assert request("/edit/1/picture", cookie=cookie, form=form, files=files)[0] == 303
    assert load(service.path).get(1).extras["native_picture_base64"]


def test_a_slow_expression_gets_an_answer(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="A"))
    with editor_server(service, lists=tmp_path / "lists.json") as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "action": "test",
            "rules": "::>(a|aa)+$=x",
            "example": "a" * 90 + "b",
        }
        status, _, page = request("/manage/name-rules", cookie=cookie, form=form)
        assert status in {200, 422} and b"takes too long" in page


def test_a_visitor_who_stops_sending_is_disconnected(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="A"))
    handler = handler_for(CatalogWebState(service.path))
    assert handler.timeout and handler.timeout <= 60
    handler.timeout = 0.3
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            with socket.create_connection(server.server_address, timeout=5) as client:
                client.sendall(b"GET / HTTP/1.1\r\n")
                assert client.recv(10) == b""
        finally:
            server.shutdown()
            thread.join(timeout=5)
