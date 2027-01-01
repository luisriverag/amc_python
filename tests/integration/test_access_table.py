"""Every address of the web server, for every kind of visitor.

``amc.web_access.ROUTES`` says who may use an address. These tests find the addresses in the
code, so a new page without an entry fails here, and then they try each one.
"""

import ast
import base64
import io
import re
import shutil
import threading
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

import pytest
from PIL import Image

import amc
from amc.application import CatalogService
from amc.model import Movie
from amc.supplementary import paste_extras
from amc.web import CatalogWebState, handler_for
from amc.web_access import EDIT, OPEN, READ, ROUTES, SESSION, TOKEN, find_route
from amc.web_edit import EditorAuth

EDITOR, READER, ACCOUNT = "test-editor-secret", "test-reader-secret", "Reader-7f"
SCRIPT = "program One;\nbegin\nend.\n"
SOURCE = Path(amc.__file__).parent
# Values that only editors may see.
PRIVATE = ("hidden-folder", "owner@example.test", "hidden-archive", EDITOR, READER, ACCOUNT)


def png(color="red"):
    data = io.BytesIO()
    Image.new("RGB", (4, 4), color).save(data, format="PNG")
    return data.getvalue()


def private_catalog(folder):
    """Save a catalog with one value of each kind that readers must not see."""
    folder.mkdir()
    (folder / "inside.png").write_bytes(png())
    outside = folder.parent / "hidden-folder"
    outside.mkdir()
    (outside / "cover.png").write_bytes(png("blue"))
    service = CatalogService(folder / "movies.json")
    movie = Movie(
        title="Known title",
        borrower="Jane",
        comments="A note",
        picture=str(outside / "cover.png"),
        extras={"media_path": "/hidden-folder/film.mkv", "media_parts": ["/hidden-folder/2.mkv"]},
    )
    records = [
        {"title": "Inside", "picture_path": "inside.png"},
        {"title": "Outside", "picture_path": "C:\\hidden-folder\\still.png"},
    ]
    service.add(paste_extras(movie, records, xml=False))
    service.add(
        Movie(title="Second", extras={"native_picture_base64": base64.b64encode(png()).decode()})
    )
    catalog = service.catalog
    catalog.metadata["amc_xml"] = {"owner": "Someone", "mail": "owner@example.test"}
    catalog.metadata["amc_python_note"] = "hidden-archive"
    service.replace_catalog(catalog)
    return service


@contextmanager
def web_server(path, *, auth=True, private=False, secure=False, **options):
    """Start a server on this computer. Give its state and a function that sends requests."""
    accounts = EditorAuth(EDITOR, private=private, readers={ACCOUNT: READER}, secure=secure)
    state = CatalogWebState(path, auth=accounts if auth else None, **options)
    if auth:
        state.auth.limit.free = 100_000  # The limit has its own tests.
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state)) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()

        def request(address, *, method="", form=None, cookie="", body=None, **headers):
            headers = {name.replace("_", "-"): value for name, value in headers.items()}
            if cookie:
                headers["Cookie"] = cookie
            if form is not None:
                body = urlencode(form)
                headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                connection.request(
                    method or ("GET" if body is None else "POST"), address, body, headers
                )
                response = connection.getresponse()
                return response.status, response.headers, response.read()
            finally:
                connection.close()

        request.port = server.server_port
        try:
            yield state, request
        finally:
            server.shutdown()
            thread.join(timeout=5)


def sign_in(request, secret=EDITOR):
    status, headers, _ = request("/login", form={"secret": secret})
    assert status == 303
    return next(
        value.split(";")[0]
        for value in headers.get_all("Set-Cookie")
        if value.startswith("amc_editor=")
    )


def address(route):
    names = {"{number}": "1", "{position}": "1", "{name}": "missing.json", "{format}": "json"}
    path = route.path
    if path == "/edit/{number}/play":
        return "/edit/3/play"
    if path in {"/poster/{number}", "/api/v1/movies/{number}/picture"}:
        return path.replace("{number}", "2")  # The picture of movie 1 is not allowed.
    for name, value in names.items():
        path = path.replace(name, value)
    return path


def files_below(folder):
    return {
        path: path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and not path.name.endswith(".amc-lock")
    }


# The table has every address


def _compared_paths():
    """Return the addresses that the handler compares the request with."""
    tree = ast.parse((SOURCE / "web.py").read_text(encoding="utf-8"))
    handler = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "handler_for"
    )
    for node in ast.walk(handler):
        if not isinstance(node, ast.Compare):
            continue
        if not isinstance(node.ops[0], (ast.Eq, ast.In)) or "path" not in ast.unparse(node.left):
            continue
        for item in ast.walk(node.comparators[0]):
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                yield item.value


def _linked_paths():
    """Return the addresses that pages link to or send forms to."""
    for file in SOURCE.glob("web*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.JoinedStr):
                text = "".join(
                    part.value if isinstance(part, ast.Constant) else "\0" for part in node.values
                )
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value
            else:
                continue
            for link in re.findall(r"(?:href|src|action)=['\"](/[^'\"?#]*)", text):
                yield link.replace("\0", "1")


def _known(path):
    return any(find_route(method, path) for method in ("GET", "POST"))


def test_every_address_in_the_code_has_an_entry():
    compared = {path for path in _compared_paths() if path.startswith("/")}
    assert {"/manage/readers", "/login", "/api/v1/stats", "/manage/undo"} <= compared
    linked = set(_linked_paths())
    assert {"/manage/scripts/versions", "/movie/1", "/logout"} - linked <= {"/logout"}
    missing = [
        path
        for path in sorted(compared | linked)
        if not _known(path)
        # The start of several addresses.
        and not (path.endswith("/") and any(route.path.startswith(path) for route in ROUTES))
        and path != "/manage/1"  # The menu. The next test follows its links.
    ]
    assert missing == []


def test_every_api_operation_has_an_entry(tmp_path):
    from amc.web_schema import openapi_document

    paths = openapi_document(views=("All",), sort_fields={"number"}, page_sizes={1}, query_limit=1)
    described = {
        (method.upper(), path)
        for path, operations in paths["paths"].items()
        for method in operations
        if method != "parameters"
    }
    assert described == {(r.method, r.path) for r in ROUTES if r.path.startswith("/api/")}


def test_addresses_are_unique_and_unknown_ones_do_not_work(tmp_path):
    assert len({(route.method, route.path) for route in ROUTES}) == len(ROUTES)
    service = private_catalog(tmp_path / "catalog")
    with web_server(service.path) as (_, request):
        cookie = sign_in(request)
        for path in ("/nothing", "/movie/x", "/movie/1/x", "/manage/nothing", "/edit/x"):
            assert request(path, cookie=cookie)[0] == 404
        for path in ("/manage/nothing", "/edit/x", "/edit/9", "/edit/1/nothing"):
            assert request(path)[0] == 403  # Guests do not learn which pages exist.
            assert request(path, form={"csrf": "x"})[0] == 403
        assert request("/api/v1/nothing")[0] == 404


# Each visitor on each address


def visitors(state, request, monkeypatch):
    """Return the cookies of all kinds of visitors."""
    ended = sign_in(request)
    state.auth.revoke(ended.partition("=")[2])
    with monkeypatch.context() as patch:
        patch.setattr("amc.web_edit.time.time", lambda: 1_000_000.0)
        expired = f"amc_editor={state.auth.issue()}"
    return {
        "guest": "",
        "ended": ended,
        "expired": expired,
        "forged": "amc_editor=1.a.b",
        "reader": sign_in(request, READER),
        "editor": sign_in(request),
    }


def expected(route, visitor, private):
    """Return the only status that a refused visitor gets, or None when it is allowed."""
    signed_in = visitor in {"reader", "editor"}
    api = route.path.startswith("/api/")
    if route.needs == TOKEN:
        return 401
    if private and not signed_in and route.method == "GET" and route.needs != OPEN:
        return 401 if api else 303
    if route.needs == EDIT and visitor != "editor":
        return 403
    if route.needs == SESSION and not signed_in:
        return 403
    return None


@pytest.mark.parametrize("private", [False, True])
def test_every_address_for_every_visitor(tmp_path, monkeypatch, private):
    service = private_catalog(tmp_path / "catalog")
    (service.path.parent / "test.webm").write_bytes(b"clip")
    service.add(Movie(title="Video", file_path="test.webm"))
    backup = service.back_up_now().name
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "One.ifs").write_text(SCRIPT, encoding="utf-8")
    before = files_below(tmp_path)
    options = {"scripts_dir": scripts, "share_origin": "https://movies.example"}
    with web_server(service.path, private=private, **options) as (state, request):
        cookies = visitors(state, request, monkeypatch)
        for route in ROUTES:
            path = address(route)
            for visitor, cookie in cookies.items():
                case = (route.method, path, visitor)
                wanted = expected(route, visitor, private)
                if route.method == "GET":
                    query = "?script=One.ifs" if "/scripts/" in path else ""
                    if path in {"/manage/backup/download", "/manage/restore"}:
                        query = f"?copy=named:{backup}"
                    status, headers, body = request(path + query, cookie=cookie)
                    assert status == (wanted or 200), case
                    assert visitor == "editor" or backup.encode() not in body, case
                    for link in re.findall(rb"(?:href|src|action)='(/[^'?#]*)", body):
                        assert _known(link.decode()), (*case, link)
                    if status == 303:
                        assert headers["Location"] == "/login" and body == b"", case
                elif route.path == "/login":
                    status, headers, body = request(path, cookie=cookie, form={"secret": "wrong"})
                    assert status == 403 and headers["Set-Cookie"] is None, case
                else:
                    # A valid form token does not help somebody without the right.
                    token = cookie.partition("=")[2]
                    tokens = ["", "wrong", "\u00e9", state.auth.csrf("other")]
                    if wanted == 403:
                        tokens.append(state.auth.csrf(token))
                    for csrf in tokens:
                        form = {"csrf": csrf, "confirm": "yes", "title": "Changed"}
                        status, headers, body = request(
                            path, method=route.method, cookie=cookie, form=form
                        )
                        assert status == (wanted or 403), (*case, csrf)
                assert headers["Cache-Control"], case
                if private or route.needs in {EDIT, SESSION, TOKEN}:
                    assert headers["Cache-Control"] == "no-store", case
                assert headers["X-Content-Type-Options"] == "nosniff", case
                assert "Python/" not in (headers["Server"] or ""), case
                if visitor != "editor":
                    text = body.decode("utf-8", "replace")
                    assert not [word for word in PRIVATE if word in text], case
                    assert str(tmp_path) not in text, case
                    if wanted:
                        assert "Known title" not in text, case
        assert not state.pending and not state.jobs
        assert set(state.auth.readers) == {ACCOUNT}
        assert state.auth.session(cookies["editor"]) and state.auth.session(cookies["reader"])
        assert files_below(tmp_path) == before


def test_api_changes_need_the_editor_secret(tmp_path):
    service = private_catalog(tmp_path / "catalog")
    before = files_below(tmp_path)
    routes = [route for route in ROUTES if route.path.startswith("/api/")]
    with web_server(service.path) as (state, request):
        for route in routes:
            for scheme in ("Bearer wrong", f"Bearer {READER}", "Bearer ", "Bearer \u00e9"):
                status, headers, body = request(
                    address(route), method=route.method, Authorization=scheme.encode()
                )
                assert status == 401 and headers["WWW-Authenticate"], (route, scheme)
                assert b"Known title" not in body
            # The password of a proxy is not meant for this server.
            basic = request(address(route), method=route.method, Authorization="Basic eDp5")[0]
            assert basic == (401 if route.needs == TOKEN else 200)
        assert files_below(tmp_path) == before


def test_a_server_without_an_editor_only_reads(tmp_path):
    service = private_catalog(tmp_path / "catalog")
    before = files_below(tmp_path)
    with web_server(service.path, auth=False, share_origin="https://movies.example") as (
        _,
        request,
    ):
        for route in ROUTES:
            path = address(route)
            status, _, body = request(path, method=route.method, form={"csrf": "x"})
            if route.path == "/login":
                assert status == (404 if route.method == "GET" else 405)
            elif route.needs in {OPEN, READ}:
                assert status == 200, path
            else:
                assert status == (403 if route.needs == EDIT and route.method == "GET" else 405)
            assert not [word for word in PRIVATE if word.encode() in body], path
        assert files_below(tmp_path) == before


def test_editors_can_use_every_address(tmp_path):
    """A form without its values is refused for its values, and never as forbidden."""
    original = private_catalog(tmp_path / "catalog").path
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "One.ifs").write_text(SCRIPT, encoding="utf-8")
    copy = tmp_path / "copy"
    filled = {"number": "1", "template": "$$ITEM_YEAR", "script": "One.ifs"}
    for route in ROUTES:
        if route.method == "GET" or route.path == "/login":
            continue
        shutil.copytree(original.parent, copy)
        with web_server(copy / "movies.json", scripts_dir=scripts) as (state, request):
            if route.needs == TOKEN:
                status, _, body = request(
                    address(route), method=route.method, Authorization=f"Bearer {EDITOR}"
                )
            else:
                cookie = sign_in(request)
                csrf = state.auth.csrf(cookie.partition("=")[2])
                status = 0
                if route.path != "/about":  # The update check would call GitHub.
                    status, _, body = request(
                        address(route), cookie=cookie, form={"csrf": csrf, **filled}
                    )
            assert status in {0, 200, 201, 204, 303, 404, 422}, (route, status)
            assert status != 404 or route.path.endswith(
                ("{name}", "/undo", "/redo", "/progress")
            ), route
        shutil.rmtree(copy)


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec_Fetch_Site": "cross-site"},
        {"Sec_Fetch_Site": "same-site"},
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
    ],
)
def test_forms_of_other_websites_are_refused(tmp_path, headers):
    service = private_catalog(tmp_path / "catalog")
    before = files_below(tmp_path)
    with web_server(service.path) as (state, request):
        cookie = sign_in(request)
        csrf = state.auth.csrf(cookie.partition("=")[2])
        for route in ROUTES:
            if route.method != "POST" or route.needs == TOKEN:
                continue
            form = {"csrf": csrf, "secret": EDITOR, "title": "New"}
            status, answer, body = request(address(route), cookie=cookie, form=form, **headers)
            assert status == 403 and answer["Set-Cookie"] is None, route
            assert b"Host header" in body
        assert request("/preferences?save=1&layout=Posters", **headers)[0] in {303, 403}
        assert files_below(tmp_path) == before
        assert state.auth.session(cookie)
