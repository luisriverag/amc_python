"""Offline checks for editor validation, remote responses and catalog exchange."""

import io
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from amc import script_web as remote
from amc import web_workflows as web
from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.script_exchange import prepare_script_workspace, preview_script_results
from amc.web_api import decode_json, movie_input
from amc.web_edit import EditorAuth, movie_from_post


@pytest.mark.parametrize("data", [b"[]", b'{"rating":NaN}', b'{"extras":{"key":1,"key":2}}'])
def test_api_refuses_ambiguous_values(data):
    with pytest.raises(ValueError):
        decode_json(data)


def test_api_replacing_picture_preserves_independent_metadata():
    movie = Movie(number=1, title="Title", extras={"native_picture_base64": "YWJj", "key": "keep"})
    for invalid in [[], {"extras": []}, {"unknown": True}, {"number": True}]:
        with pytest.raises((TypeError, ValueError)):
            movie_input(invalid, current=movie, patch=True)
    updated = movie_input({"picture": "new.jpg"}, current=movie, patch=True)
    assert updated.extras == {"key": "keep"} and updated.picture == "new.jpg"
    assert movie.extras["native_picture_base64"] == "YWJj"


def test_editor_dates_text_and_ratings():
    m = Movie(number=1, title="Example", description="ABC\r\nDEF")
    edited = movie_from_post(
        m,
        {},
        {
            "description": "ABC\nDEF",
            "comments": "A\rB",
            "rating": "7.5",
            "date_watched": "2024-02-29",
        },
    )
    assert edited.description == m.description and edited.comments == "A\nB"
    assert edited.date_watched == "2024-02-29" and edited.rating == 7.5
    for invalid in [{"title": " "}, {"date_watched": "2025-02-29"}, {"date_watched": "1899-12-30"}]:
        with pytest.raises(ValueError):
            movie_from_post(m, {}, invalid)
    with pytest.raises(ValueError):
        EditorAuth("")
    with pytest.raises(ValueError):
        EditorAuth("example", readers={"one": "same", "two": "same"})


def test_browser_forms_and_invalid_transfers(tmp_path):
    service = CatalogService(tmp_path / "local.json")
    service.add(Movie(title="Local"))
    initial = service.path.read_bytes()
    assert "No backups yet" in web.backup_form(service, "token")
    backup = web.backup_path(service, "First")
    backup.parent.mkdir()
    backup.write_bytes(initial)
    for form in (
        web.import_form("token"),
        web.media_form("token"),
        web.export_form("token", {"q": "<find>"}),
        web.backup_form(service, "token"),
    ):
        assert "token" in form and "<find>" not in form
    assert "First" in web.backup_form(service, "token")
    with pytest.raises(ValueError):
        web.backup_path(service, "bad name")
    with pytest.raises(ValueError):
        web.crop_from({"left": "1"})
    with pytest.raises(ValueError):
        web.read_catalog(web.Upload("wrong.txt", b""), {})
    with pytest.raises(ValueError):
        web.read_catalog(web.Upload("test.csv", b""), {"delimiter": "Bad"})
    with pytest.raises(ValueError):
        web.preview_catalog_import(
            service.catalog, web.Upload("test.json", initial), {"mode": "bad"}
        )
    for form in [{"depth": "33"}, {"folder": ".."}]:
        with pytest.raises(ValueError):
            web.discover_movies(tmp_path, form)
    for kind in ["other", "csv"]:
        with pytest.raises(ValueError):
            web.export_bytes(
                service, {"format": kind}, movies=None, template=web.Upload("a.html", b"")
            )
    assert service.path.read_bytes() == initial


def test_template_balancing_and_multipart_boundaries():
    movie = Movie(number=1, title="Test")
    catalog = Catalog([movie])
    for value in ["", "<p>Text", "<p></div>", "$$" * 65]:
        with pytest.raises(ValueError):
            web.preview_template(catalog, movie, value)
    assert "<br>" in web.preview_template(catalog, movie, "line<br />more")
    for kind in ["text/plain", "multipart/form-data; boundary=a"]:
        with pytest.raises(ValueError):
            web.parse_upload(kind, b"invalid")


def response(body, charset="utf-8"):
    stream = io.BytesIO(body)
    stream.headers = Message()
    stream.headers["Content-Type"] = "text/plain; charset=" + charset
    return stream


def test_script_web_offline_responses_and_limits():
    url = "https://example.org/item"
    with pytest.raises(ValueError):
        remote.ScriptWeb(("host.local",))
    client = remote.ScriptWeb(("example.org",))
    with patch.object(
        client.opener,
        "open",
        side_effect=[
            response(b"caf\xe9", "latin-1"),
            response(b"x", "nonexistent"),
            response(b"abc"),
            response(b"x" * (remote._MAX_REPLY + 1)),
            URLError("unavailable"),
            HTTPError(url, 503, "unavailable", {}, None),
        ],
    ) as op:
        assert client.request("POST", url, "{}", "application/json") == "café"
        assert op.call_args.args[0].data == b"{}"
        with pytest.raises(ValueError, match="encoding"):
            client.request("GET", url, "", "")
        assert client.picture(url) == b"abc"
        with pytest.raises(ValueError, match="size limit"):
            client.request("GET", url, "", "")
        for _ in range(2):
            with pytest.raises(remote.ScriptConnectionError):
                client.request("GET", url, "", "")
        with pytest.raises(ValueError, match="content type"):
            client.request("POST", url, "abc", "text/plain")
        client.requests = remote._MAX_REQUESTS
        with pytest.raises(ValueError, match="limit reached"):
            client.picture(url)
        assert op.call_count == 6
    with patch("urllib.request.OpenerDirector.open", return_value=response(b"script")) as op:
        assert remote.download_script_update("New file.ifs") == b"script"
        assert op.call_args.args[0].full_url.endswith("New%20file.ifs")
        with pytest.raises(ValueError):
            remote.download_script_update("wrong.txt")
        op.assert_called_once()


def test_publisher_unit_index_uses_case_and_ignores_outside_links():
    from amc.script_web import PublisherUnits

    listing = (
        '<a href="Helper.pas">Helper</a><a href="archive/Other.pas">Archive</a>'
        '<a href="https://elsewhere.test/Other.pas">Outside</a>'
        '<a href="Both.pas">First</a><a href="both.pas">Second</a>'
    )
    units = PublisherUnits()
    with (
        patch.object(units.client, "request", return_value=listing) as index,
        patch.object(units.client, "_fetch", return_value=(b"unit", "utf-8")) as fetch,
    ):
        assert units.download("helper") == b"unit"
        assert fetch.call_args.args[1] == "https://update.antp.be/amc/scripts/Helper.pas"
        for name in ("other", "both"):
            with pytest.raises(ValueError, match="missing or ambiguous"):
                units.download(name)
        index.assert_called_once()
        fetch.assert_called_once()


def test_script_exchange_failure_and_mismatched_selection(tmp_path):
    service = CatalogService(tmp_path / "one.json")
    service.add(Movie(title="Original"))
    workspace = tmp_path / "work"
    with pytest.raises(ValueError):
        prepare_script_workspace(service, workspace, [1, 1])
    with (
        patch("amc.script_exchange.shutil.copyfile", side_effect=OSError("disk full")),
        pytest.raises(OSError),
    ):
        prepare_script_workspace(service, workspace, [1])
    assert not workspace.exists()
    working = prepare_script_workspace(service, workspace, [1])
    with pytest.raises(ValueError, match="different catalog"):
        preview_script_results(CatalogService(tmp_path / "other.json"), workspace)
    CatalogService(working).add(Movie(title="Unexpected"))
    with pytest.raises(ValueError, match="membership"):
        preview_script_results(service, workspace)
    assert len(service.catalog) == 1


def test_jellyfin_incomplete_or_repeated_pages_cannot_publish_partial_results():
    import json
    from threading import Event

    from amc import connectors

    url = "https://example.org"
    item = {"Id": "1", "Name": "Title", "RunTimeTicks": 600000000}
    first = {"Items": [item], "TotalRecordCount": 2}
    cancel = Event()
    cancel.set()
    with patch.object(connectors, "HTTPSConnection") as factory:
        with pytest.raises(ValueError, match="Cancelled"):
            connectors.jellyfin_movies(url, "test", cancel)
        factory.assert_not_called()
        conn = factory.return_value
        reply = conn.getresponse.return_value
        reply.status = 503
        with pytest.raises(ValueError, match="HTTP 503"):
            connectors.jellyfin_movies(url, "test")
        reply.status = 200
        for second, msg in [
            (first, "repeated"),
            ({"Items": False}, "movie list"),
            ({"Items": [], "TotalRecordCount": 2}, "Incomplete"),
            ({}, "Invalid"),
        ]:
            reply.read.side_effect = [json.dumps(first), json.dumps(second)]
            with pytest.raises(ValueError, match=msg):
                connectors.jellyfin_movies(url, "test")
            assert "StartIndex=1" in conn.request.call_args.args[1]
        with patch.object(connectors, "LIMIT", 1):
            reply.read.side_effect = [b"{}"]
            with pytest.raises(ValueError, match="exceeds"):
                connectors.jellyfin_movies(url, "test")
        assert conn.close.call_count == factory.call_count


def test_bad_import_files_rejected_before_preview(tmp_path):
    from amc import connectors

    path = tmp_path / "test.xml"
    for content in ["<broken", "<collection/>"]:
        path.write_text(content)
        with pytest.raises(ValueError):
            connectors.import_external(path)
    with patch.object(connectors, "LIMIT", 1), pytest.raises(ValueError, match="exceeds"):
        connectors.import_external(path)


def test_script_configuration_and_extra_deletion(tmp_path):
    import json
    from dataclasses import replace

    from amc import scripts

    path = tmp_path / "example.ifs"
    path.write_text("begin end.")
    info = replace(scripts.inspect_script(path), delete_extras=True)
    with pytest.raises(ValueError):
        scripts.discover_scripts(path)
    movie = Movie(number=1, title="Title", extras={"key": "keep original"})
    preview = scripts.preview_script_merge(info, movie, extras={"key": None})
    assert "key" not in preview.movie.extras and movie.extras["key"] == "keep original"
    with pytest.raises(TypeError):
        scripts.preview_script_merge(info, movie, fields={1: "wrong"})
    settings = tmp_path / "settings.json"
    valid = {"format": "amc-python-script-settings", "version": 1, "script": path.name}
    for document in [
        [],
        {},
        dict(valid, version=2),
        dict(valid, parameters={"x": 1}),
        dict(valid, parameters={"x": "v"}),
        dict(valid, options={"": 0}),
        dict(valid, options={"x": 1, "X": 1}),
    ]:
        settings.write_text(json.dumps(document))
        with pytest.raises(ValueError):
            scripts.load_script_configuration(info, settings)


def test_script_keyring_uses_only_supported_backends():
    from amc.scripts import keyring_parameter

    class TestBackend:
        __module__ = "keyring.backends.SecretService"

        def get_password(self, service, account):
            assert service == "amc-python"
            return "fictional" if account == "test" else None

    with patch("amc.scripts.importlib.import_module") as loader:
        loader.return_value.get_keyring.return_value = object()
        with pytest.raises(ValueError, match="supported"):
            keyring_parameter("test")
        loader.return_value.get_keyring.return_value = TestBackend()
        assert keyring_parameter("test") == "fictional"
        with pytest.raises(ValueError, match="Missing"):
            keyring_parameter("absent")


def test_search_custom_types_and_invalid_expressions():
    from amc.advanced_search import compile_search

    values = {
        "Quantity": ("ftInteger", "12"),
        "Price": ("ftReal", "2.5"),
        "Owned": ("ftBoolean", "True"),
        "Legacy": ("ftInteger", "pending"),
    }
    metadata = {
        "native": {
            "custom_fields": [{"tag": k, "field_type": kind} for k, (kind, _) in values.items()]
        }
    }
    movie = Movie(
        title="Example",
        extras={"native_custom_values": [{"tag": k, "value": v} for k, (_, v) in values.items()]},
    )
    for expr in ["[Quantity] > 9", "[Price] < 3", "[Owned] = true", '[Legacy] = "pending"']:
        assert compile_search(expr, metadata)(movie)
    for expr in [
        "(" * 1025,
        "1 = 1 or " * 50,
        "([year] > 1 1",
        "[year] and 2",
        "[year] > 1 2",
        "and = 1",
    ]:
        with pytest.raises(ValueError):
            compile_search(expr, metadata)


def test_extra_template_limits_and_filters():
    from amc.html_template import expand_extra_blocks
    from amc.template_editor import layout_html

    movie = Movie(
        number=1,
        title="Example",
        extras={
            "native_picture_base64": "YWJj",
            "xml_movie_sections": [
                None,
                "<bad",
                '<Extras><Extra ETitle="A" ECategory="Bonus"/><Extra ETitle="B" ECategory="Other"/></Extras>',
            ],
        },
    )
    start = "$$ITEM_EXTRA_BEGIN"
    end = "$$ITEM_EXTRA_END"
    assert expand_extra_blocks(start + "(Bonus,false,1,1)$$ITEM_EXTRA_TITLE" + end, movie) == "A"
    for expr in [start, start + "(a,b,c,d,e)" + end, (start + end) * 65]:
        with pytest.raises(ValueError):
            expand_extra_blocks(expr, movie)
    catalog = Catalog([movie])
    for opts in [dict(margin=0), dict(paper="invalid")]:
        with pytest.raises(ValueError):
            layout_html("", catalog, movie, **opts)
    with pytest.raises(ValueError):
        layout_html("x" * 1048577, catalog, movie)
    assert "base64," not in layout_html("$$ITEM_PICTURE", catalog, movie)
