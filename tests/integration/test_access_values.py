"""Values that readers must not see, find by searching, or notice in the order of a list."""

import json
from urllib.parse import quote

import pytest
from test_access_table import EDITOR, PRIVATE, READER, private_catalog, sign_in, web_server

from amc.catalog import Catalog
from amc.model import Movie
from amc.reader_view import ReaderView, public_catalog, public_movie
from amc.storage import load
from amc.supplementary import paste_extras, supplementary_rows


@pytest.fixture
def service(tmp_path):
    return private_catalog(tmp_path / "catalog")


def test_the_reader_view_leaves_the_catalog_as_it_is(service):
    before = [movie.to_dict() for movie in service.catalog]
    view = ReaderView(service)
    shown = view.catalog.get(1)
    assert shown.picture == "cover.png" and not {"media_path", "media_parts"} & shown.extras.keys()
    assert [row.picture for row in supplementary_rows(shown)] == ["inside.png", "still.png"]
    assert view.catalog.get(2) is service.catalog.get(2)
    assert "amc_python_note" not in view.catalog.metadata
    assert [movie.to_dict() for movie in service.catalog] == before
    assert not view.is_writable and not view.can_undo
    for change in (lambda: view.add(Movie(title="x")), lambda: view.undo(), lambda: view.remove(1)):
        with pytest.raises(ValueError):
            change()
    assert [movie.to_dict() for movie in load(service.path)] == before


def test_xml_extras_keep_only_the_file_name():
    movie = paste_extras(Movie(title="One", number=1), [{"title": "E"}], xml=True)
    row = supplementary_rows(movie)[0]
    movie = row.update(movie, row.title, row.description, "D:\\hidden-folder\\still.png")
    assert "hidden-folder" in json.dumps(movie.to_dict())
    shown = public_movie(movie)
    assert "hidden-folder" not in json.dumps(shown.to_dict())
    assert supplementary_rows(shown)[0].picture == "still.png"


def test_catalog_metadata_for_readers():
    metadata = {
        "amc_xml": {"owner": "Me", "mail": "me@example.test"},
        "amc_python_loan_history": [],
        "amc_python_new_records": {"picture": "/x"},
    }
    shown = public_catalog(Catalog(metadata=metadata)).metadata
    assert shown == {"amc_xml": {"owner": "Me", "mail": ""}, "amc_python_loan_history": []}


HIDDEN = [
    "/?q=hidden-folder",
    "/?q=hidden-folder&field=picture",
    "/?expression=" + quote('[Picture] contains "hidden-folder"'),
    "/api/v1/movies?q=hidden-folder",
    "/api/v1/movies?q=hidden-folder&field=picture",
    "/print?scope=Filtered&query_q=hidden-folder",
    "/statistics?q=hidden-folder",
]


@pytest.mark.parametrize("address", HIDDEN)
def test_a_search_does_not_find_hidden_values(service, address):
    with web_server(service.path) as (_, request):
        reader, editor = sign_in(request, READER), sign_in(request)
        # The answer is the same as for a word that is not in the catalog.
        other = address.replace("hidden-folder", "missing-word1")
        for cookie in ("", reader):
            found = request(address, cookie=cookie)[2].replace(b"hidden-folder", b"missing-word1")
            assert found == request(other, cookie=cookie)[2]
            assert b"Known title" not in found
        if "field=picture" in address:
            assert b"Known title" in request(address, cookie=editor)[2]


def test_hidden_values_cannot_sort_or_group():
    from amc.grouping import group_fields
    from amc.sorting import sort_choices
    from amc.web_tools import CATALOG_COLUMNS, SORT_FIELDS

    metadata = {}
    names = set(group_fields(metadata))
    for known in (CATALOG_COLUMNS, SORT_FIELDS, set(sort_choices(metadata)), names):
        known = {name.casefold() for name in known}
        assert "borrower" in known and not {"picture", "extras", "media_path"} & known


def test_what_readers_see_on_public_and_private_servers(service):
    """The docs promise borrowers and comments. They promise no folders and no mail address."""
    pages = ("/", "/movie/1", "/loans", "/print", "/print?template=Loans", "/statistics.csv",
             "/api/v1/catalog", "/api/v1/movies/1", "/api/v1/stats", "/loan-history.tsv",
             "/?layout=HTML&preview=1", "/movie/1?movie_view=template", "/reports", "/preferences")  # fmt: skip
    for private in (False, True):
        with web_server(service.path, private=private) as (_, request):
            reader = sign_in(request, READER)
            for page in pages:
                status, _, body = request(page, cookie=reader)
                assert status == 200, page
                assert not [word for word in PRIVATE if word.encode() in body], page
                assert str(service.path.parent).encode() not in body, page
            assert b"A note" in request("/movie/1", cookie=reader)[2]
            assert b"Jane" in request("/loans", cookie=reader)[2]


def test_programs_with_the_secret_get_everything(service):
    with web_server(service.path) as (_, request):
        token = {"Authorization": f"Bearer {EDITOR}"}
        full = json.loads(request("/api/v1/movies/1", **token)[2])
        assert full["extras"]["media_path"] == "/hidden-folder/film.mkv"
        assert "hidden-folder" in full["picture"]


def test_sending_back_a_public_answer_loses_nothing(service):
    with web_server(service.path) as (_, request):
        before = load(service.path).get(1)
        body = json.loads(request("/api/v1/movies/1")[2])
        del body["picture_info"]
        body["director"] = "Someone"
        headers = {"Authorization": f"Bearer {EDITOR}", "Content-Type": "application/json"}
        send = {"method": "PUT", **headers}
        assert request("/api/v1/movies/1", body=json.dumps(body), **send)[0] == 200
        after = load(service.path).get(1)
        assert after.director == "Someone"
        assert (after.picture, after.extras) == (before.picture, before.extras)
        body["extras"] = {"other": 1}
        assert request("/api/v1/movies/1", body=json.dumps(body), **send)[0] == 200
        extras = load(service.path).get(1).extras
        assert extras["media_path"] == "/hidden-folder/film.mkv" and extras["other"] == 1


def test_a_damaged_file_is_not_described_to_readers(service):
    with web_server(service.path) as (_, request):
        editor = sign_in(request)
        service.path.write_text("{broken hidden-archive", encoding="utf-8")
        for page in ("/", "/loans", "/statistics", "/loan-history"):
            text = request(page)[2].decode()
            assert (
                "reload failed" in text
                and "Expecting" not in text
                and str(service.path) not in text
            )
        assert "Expecting" in request("/", cookie=editor)[2].decode()


def test_answers_match_the_api_description(service):
    jsonschema = pytest.importorskip("jsonschema")
    with web_server(service.path) as (_, request):
        token = {"Authorization": f"Bearer {EDITOR}"}
        document = json.loads(request("/api/v1/openapi.json")[2])
        _nullable(document)

        def check(path, template, method="get", status=200, **sent):
            found, headers, body = request(path, method=method.upper(), **sent)
            assert found == status, (path, found, body[:200])
            answer = document["paths"][template][method]["responses"][str(status)]
            if status == 204:
                return None
            schema = answer["content"]["application/json"]["schema"]
            value = json.loads(body)
            jsonschema.validate(value, {**schema, "components": document["components"]})
            return value

        number = "/api/v1/movies/{number}"
        for headers in ({}, token):
            for path in ("catalog", "stats", "movies"):
                check(f"/api/v1/{path}", f"/api/v1/{path}", **headers)
            check("/api/v1/movies/1", number, **headers)
            check("/api/v1/movies/9", number, status=404, **headers)
        check("/api/v1/movies?size=1", "/api/v1/movies", status=400)
        check("/api/v1/movies", "/api/v1/movies", status=401, Authorization="Bearer no")
        check("/api/v1/backups", "/api/v1/backups", status=401)
        check("/api/v1/duplicates", "/api/v1/duplicates", **token)
        sent = {**token, "Content-Type": "application/json"}
        body = json.dumps({"title": "Third"})
        added = check("/api/v1/movies", "/api/v1/movies", "post", 201, body=body, **sent)
        place = f"/api/v1/movies/{added['number']}"
        check(place, number, "patch", body=json.dumps({"year": 2001}), **sent)
        check(place, number, "patch", 422, body=json.dumps({"year": "x"}), **sent)
        body = json.dumps({"movies": [{"title": "Fourth"}]})
        check("/api/v1/movies/bulk", "/api/v1/movies/bulk", "post", body=body, **sent)
        check(place, number, "delete", 204, **token)
        body = json.dumps({"name": "one.json"})
        check("/api/v1/backup", "/api/v1/backup", "post", 201, body=body, **sent)
        check("/api/v1/backups", "/api/v1/backups", **token)
        restore = "/api/v1/restore/{name}"
        check("/api/v1/restore/one.json", restore, "post", **token)
        upload = (
            '--b\r\nContent-Disposition: form-data; name="catalog"; filename="a.csv"\r\n\r\n'
            "Title,Picture\r\nNew,/nowhere/x.png\r\n--b\r\nContent-Disposition: form-data; "
            'name="pictures"\r\n\r\ncatalog_folder\r\n--b--\r\n'
        )
        kind = {**token, "Content-Type": "multipart/form-data; boundary=b"}
        preview = check("/api/v1/import", "/api/v1/import", "post", body=upload, **kind)
        body = json.dumps({"preview": preview["preview"]})
        applied = "/api/v1/import/apply"
        result = check(applied, applied, "post", body=body, **sent)
        assert "--picture-folder" in result["picture_problems"][0]


def _nullable(value):
    """Say in JSON Schema what OpenAPI 3.0 says with ``nullable``."""
    if isinstance(value, dict):
        if value.pop("nullable", False):
            value["type"] = [value["type"], "null"]
        for item in value.values():
            _nullable(item)
    elif isinstance(value, list):
        for item in value:
            _nullable(item)
