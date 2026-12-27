"""Secrets stay out of messages, logs, help texts and files."""

import json
import os
import subprocess
import sys

import pytest
from test_access_table import EDITOR, READER, private_catalog, sign_in, web_server

from amc import mcp_server, web

INVENTED = ("invented-editor", "invented-reader", "invented-omdb", "invented-proxy")


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setenv("AMC_WEB_EDITOR_SECRET", INVENTED[0])
    monkeypatch.setenv("AMC_WEB_READERS", json.dumps({"Guest": INVENTED[1]}))
    monkeypatch.setenv("OMDB_API_KEY", INVENTED[2])


def _failed(capsys, start, *arguments):
    with pytest.raises(SystemExit):
        start(list(arguments))
    shown = capsys.readouterr()
    text = shown.out + shown.err
    assert not [word for word in INVENTED if word in text]
    return text


def test_help_and_wrong_options(environment, capsys, tmp_path):
    for start in (web.main, mcp_server.main):
        assert "--proxy" in _failed(capsys, start, "--help")
        _failed(capsys, start, "--nothing")
        _failed(capsys, start, "--proxy", f"ftp://user:{INVENTED[3]}@proxy.example")


@pytest.mark.parametrize(
    ("accounts", "message"),
    [
        ('{"Guest": invented-reader}', "not valid JSON"),
        ('["invented-reader"]', "must be a JSON object"),
        ('{"Guest": "invented-editor"}', "distinct non-empty secrets"),
        ('{"A": "invented-reader", "B": "invented-reader"}', "distinct non-empty secrets"),
        ('{"A": 5}', "distinct non-empty secrets"),
    ],
)
def test_wrong_reader_accounts(environment, monkeypatch, capsys, accounts, message):
    monkeypatch.setenv("AMC_WEB_READERS", accounts)
    monkeypatch.setattr(web, "run", lambda *a, **k: pytest.fail("the server started"))
    text = _failed(capsys, web.main, "movies.json", "--host", "127.0.0.1")
    assert message in text and "Traceback" not in text


def test_an_empty_list_of_readers_still_works(environment, monkeypatch):
    calls = []
    monkeypatch.setenv("AMC_WEB_READERS", "")
    monkeypatch.setattr(web, "run", lambda *a, **k: calls.append(k))
    web.main(["movies.json", "--host", "127.0.0.1"])
    assert calls[0]["auth"].readers == {}


def test_logs_pages_and_files(tmp_path, capfd):
    service = private_catalog(tmp_path / "catalog")
    lists = tmp_path / "lists.json"
    pages = []
    with web_server(service.path, lists=lists) as (state, request):
        cookie = sign_in(request)
        sign_in(request, READER)
        form = {"secret": "wrong-one"}
        pages.append(request("/login", form=form)[2])
        csrf = state.auth.csrf(cookie.partition("=")[2])
        for path in ("/", "/manage", "/manage/readers", "/manage/properties", "/about", "/help"):
            pages.append(request(path, cookie=cookie)[2])
        request("/edit/new", cookie=cookie, form={"csrf": csrf, "title": "Next"})
        request("/api/v1/backups", Authorization=f"Bearer {EDITOR}")
        request(f"/nothing?secret={EDITOR}")
    shown = capfd.readouterr()
    files = [path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()]
    session = cookie.partition("=")[2]
    for word in (EDITOR, READER, "wrong-one", session):
        assert word not in shown.out + shown.err
        assert not [data for data in (*pages, *files) if word.encode() in data]


def test_secrets_are_not_in_the_process_title_or_diagnostics(tmp_path):
    """Environment variables keep secrets out of the list of processes."""
    service = private_catalog(tmp_path / "catalog")
    result = subprocess.run(
        [sys.executable, "-m", "amc.cli", "--catalog", str(service.path), "diagnostics"],
        env={
            **os.environ,
            "AMC_WEB_EDITOR_SECRET": INVENTED[0],
            "AMC_WEB_READERS": json.dumps({"Guest": INVENTED[1]}),
            "OMDB_API_KEY": INVENTED[2],
            "AMC_PROXY": f"http://user:{INVENTED[3]}@127.0.0.1:9",
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    )
    text = result.stdout + result.stderr
    assert not [word for word in (*INVENTED, "Known title", str(tmp_path)) if word in text]
    for start in (web.main, mcp_server.main):
        with pytest.raises(SystemExit):  # No option takes a secret.
            start([str(service.path), "--secret", "x"])


def test_the_mcp_server_keeps_paths_and_private_values(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from test_mcp_workflows import run_session

    monkeypatch.setattr(mcp_server, "WRONG_TOKEN_WAIT", 0)
    monkeypatch.setenv("OMDB_API_KEY", INVENTED[2])
    looked_up = []
    monkeypatch.setattr(
        mcp_server, "fetch_omdb_record", lambda **values: looked_up.append(values) or 1 / 0
    )
    service = private_catalog(tmp_path / "catalog")
    before = service.path.read_bytes()

    async def as_guest(session, _call, read):
        for token in ({}, {"editor_token": "wrong"}, {"editor_token": "\u00e9"}):
            for name, values in WRITES.items():
                assert (await session.call_tool(name, {**values, **token})).isError, name
        assert service.path.read_bytes() == before and not looked_up
        answers = [
            await session.call_tool(name, values)
            for name, values in {
                "search_movies": {"query": "hidden-folder"},
                "get_movie": {"number": 1},
                "list_borrowers": {},
                "get_stats": {},
                "export_catalog": {"format": "json"},
                "search_help": {},
            }.items()
        ]
        assert not [answer for answer in answers if answer.isError]
        assert answers[0].structuredContent["total"] == 0
        assert answers[4].structuredContent
        texts = [answer.model_dump_json() for answer in answers]
        for address in ("catalog/metadata", "movies/1", "catalog/all", "catalog/pages/1"):
            texts.append(json.dumps(await read(f"amc://{address}")))
        for text in texts:
            assert "hidden-folder" not in text and str(tmp_path) not in text
            assert "hidden-archive" not in text and "owner@example.test" not in text
        assert (await session.call_tool("get_movie", {"number": 1, "editor_token": "x"})).isError

    for options in (
        {"editor_secret": INVENTED[0]},
        {"editor_secret": INVENTED[0], "allow_local_writes": False},
        {"allow_local_writes": False},
    ):
        run_session(mcp_server.create_server(service.path, **options), as_guest)

    async def as_editor(session, _call, read):
        token = {"editor_token": INVENTED[0]}
        full = await session.call_tool("get_movie", {"number": 1, **token})
        assert "hidden-folder" in full.structuredContent["picture"]
        failed = await session.call_tool("imdb_lookup", {"number": 1, **token})
        assert failed.isError and looked_up and INVENTED[2] not in failed.model_dump_json()

    server = mcp_server.create_server(service.path, editor_secret=INVENTED[0])
    run_session(server, as_editor)

    async def as_owner(session, _call, read):
        movie = await session.call_tool("get_movie", {"number": 1})
        assert "hidden-folder" in movie.structuredContent["picture"]
        # An error of the disk names a file.
        monkeypatch.setattr(
            "amc.application.CatalogService.remove",
            lambda self, number: open(tmp_path / "gone" / "file", encoding="utf-8"),
        )
        failed = await session.call_tool("remove_movie", {"number": 1})
        assert failed.isError and str(tmp_path) not in failed.model_dump_json()

    run_session(mcp_server.create_server(service.path), as_owner)


WRITES = {
    "add_movie": {"movie": {"title": "x"}},
    "edit_movie": {"number": 1, "movie": {"title": "x"}},
    "remove_movie": {"number": 1},
    "loan_out": {"numbers": [2], "borrower": "x"},
    "loan_in": {"numbers": [1]},
    "imdb_lookup": {"number": 1},
    "apply_imdb_update": {"preview": "x"},
}


def test_every_mcp_tool_and_resource_is_known(tmp_path):
    """A new tool must be added to the tests above."""
    pytest.importorskip("mcp")
    import asyncio

    server = mcp_server.create_server(tmp_path / "movies.json")
    reads = {"search_movies", "search_help", "get_movie", "list_borrowers"}
    reads |= {"get_stats", "export_catalog"}
    tools = {tool.name for tool in asyncio.run(server.list_tools())}
    assert tools == reads | WRITES.keys()
    templates = asyncio.run(server.list_resource_templates())
    resources = asyncio.run(server.list_resources())
    assert {item.uriTemplate for item in templates} | {str(item.uri) for item in resources} == {
        "amc://exports/{key}/{page}",
        "amc://movies/{number}",
        "amc://catalog/pages/{page}",
        "amc://catalog/metadata",
        "amc://catalog/all",
    }
    hosts = server.settings.transport_security
    assert hosts.enable_dns_rebinding_protection and "127.0.0.1:*" in hosts.allowed_hosts


def test_container_editor_requires_explicit_private_access(monkeypatch, tmp_path):
    path = str(tmp_path / "catalog.json")
    calls = []
    monkeypatch.setattr(web, "run", lambda *a, **k: calls.append(k))
    monkeypatch.delenv("AMC_WEB_READERS", raising=False)
    monkeypatch.delenv("AMC_WEB_EDITOR_SECRET", raising=False)
    args = [path, "--host", "0.0.0.0"]
    with pytest.raises(SystemExit):
        web.main([*args, "--private", "--container-editor"])
    monkeypatch.setenv("AMC_WEB_EDITOR_SECRET", INVENTED[0])
    for flag in ("--private", "--container-editor"):
        with pytest.raises(SystemExit):
            web.main([*args, flag])
    assert not calls
    web.main([*args, "--private", "--container-editor"])
    assert calls[0]["container_editor"] and calls[0]["auth"].private


def test_container_editor_only_accepts_configured_lan_host():
    from amc.web_access import editor_host_allowed, editor_lan_ip

    for ip in ("0.0.0.0", "8.8.8.8", "localhost", "172.32.0.1"):
        with pytest.raises(ValueError):
            editor_lan_ip(ip)
    for ip in ("10.0.0.5", "172.16.0.2", "192.168.1.30"):
        assert not editor_host_allowed(ip, "")
        assert editor_host_allowed(ip + ":6910", editor_lan_ip(ip))
        assert not editor_host_allowed(ip + ".example.org", ip)
        assert not editor_host_allowed("192.168.1.99", ip)
        assert editor_host_allowed("127.0.0.1:6910", ip)
