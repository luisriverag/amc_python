"""A page that was open before another change must not overwrite that change."""

import re

import pytest
from test_access_table import sign_in, web_server
from test_web_editor import field

from amc.application import CatalogService
from amc.custom_fields import custom_field_definitions
from amc.model import Movie
from amc.storage import load


@pytest.fixture
def server(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    for title in ("One", "Two", "Three"):
        service.add(Movie(title=title))
    service.remove(1)
    with web_server(service.path) as (state, request):
        cookie = sign_in(request)
        csrf = state.auth.csrf(cookie.partition("=")[2])

        def get(path):
            return request(path, cookie=cookie)[2]

        def send(path, **form):
            status, _, body = request(path, cookie=cookie, form={"csrf": csrf, **form})
            return status, body.decode()

        yield service.path, get, send


@pytest.mark.parametrize(
    ("path", "name"), [("/manage/defaults", "country"), ("/manage/properties", "owner")]
)
def test_defaults_and_properties(server, path, name):
    file, get, send = server
    old = field(get(path), "revision")
    assert send(path, revision=old, **{name: "Newer"})[0] == 303
    before = file.read_bytes()
    for form in ({"revision": old}, {}, {"revision": "x"}):
        status, text = send(path, **form, **{name: "Older"})
        assert status == 422 and "changed after the form was opened" in text
    assert file.read_bytes() == before
    # A change of a movie does not matter for these forms.
    current = field(get(path), "revision")
    assert send("/edit/new", title="Four")[0] == 303
    assert send(path, revision=current, **{name: "Last"})[0] == 303


@pytest.mark.parametrize(
    ("path", "form"),
    [
        ("/manage/renumber", {"start": "1"}),
        ("/manage/pictures", {"numbers": "2"}),
        ("/manage/convert-pictures", {"numbers": "2"}),
        ("/manage/sort-extras", {"scope": "All"}),
    ],
)
def test_forms_for_the_whole_catalog(server, path, form):
    file, get, send = server
    mark = field(get(path), "catalog_revision")
    assert send("/edit/new", title="Four")[0] == 303
    before = file.read_bytes()
    status, text = send(path, catalog_revision=mark, **form)
    assert status == 422 and "catalog changed after this page was opened" in text
    assert file.read_bytes() == before


def test_undo_and_redo(server):
    file, get, send = server
    assert send("/edit/new", title="Four")[0] == 303
    mark = field(get("/manage"), "catalog_revision")
    assert send("/edit/new", title="Five")[0] == 303
    assert send("/manage/undo", catalog_revision=mark)[0] == 422
    assert len(load(file)) == 4
    mark = field(get("/manage"), "catalog_revision")
    assert send("/manage/undo", catalog_revision=mark)[0] == 303
    assert send("/manage/redo", catalog_revision=mark)[0] == 422
    assert len(load(file)) == 3


def test_loans_by_number(server):
    file, get, send = server
    page = get("/loans")
    mark = field(page, "catalog_revision")
    assert send("/manage/renumber", start="1")[0] == 303
    form = {"action": "out", "numbers": "2", "borrower": "Jane"}
    assert send("/manage/loans", catalog_revision=mark, **form)[0] == 422
    assert not any(movie.borrower for movie in load(file))
    mark = field(get("/loans"), "catalog_revision")
    assert send("/manage/loans", catalog_revision=mark, **form)[0] == 303
    assert load(file).get(2).borrower == "Jane"


def test_custom_field_definitions(server):
    file, get, send = server
    path = "/manage/custom-fields"
    form = {"action": "add", "namespace": "native", "tag": "Shelf", "label": "Shelf",
            "field_type": "ftString"}  # fmt: skip
    status, text = send(path, **form)
    assert status == 303, re.sub("<[^>]*>", " ", text)[-300:]
    old = field(get(path), "definition")
    edit = {"action": "edit", "definition": old, "label": "Shelf", "options": "1"}
    assert send(path, **edit, default_value="A")[0] == 303
    assert field(get(path), "definition") != old
    assert send(path, **edit, default_value="B")[0] == 422
    assert custom_field_definitions(load(file).metadata)[0].options.default_value == "A"
