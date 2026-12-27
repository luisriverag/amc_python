"""Exercise the server in memory using real SDK dispatch and local catalog files."""

import asyncio
import base64
import json

import pytest

from amc import Catalog, Movie, mcp_server
from amc.storage import load, save

pytest.importorskip("mcp")


def run_session(server, exercise):
    from mcp.shared.memory import create_connected_server_and_client_session
    from pydantic import AnyUrl

    async def run():
        async with create_connected_server_and_client_session(server) as session:

            async def call(tool, **args):
                result = await session.call_tool(tool, args)
                assert not result.isError, result.content
                return result.structuredContent

            async def read(uri):
                result = await session.read_resource(AnyUrl(uri))
                return json.loads(result.contents[0].text)

            await exercise(session, call, read)

    asyncio.run(run())


def test_remote_read_only_and_editor_permissions(tmp_path):
    path = tmp_path / "catalog.json"
    save(Catalog([Movie(number=1, title="Original")]), path)
    before = path.read_bytes()

    async def read_only(session, call, read):
        assert (await read("amc://catalog/metadata"))["movie_count"] == 1
        assert (await read("amc://movies/1"))["title"] == "Original"
        for tool, args in [
            ("add_movie", {"movie": {"title": "New"}}),
            ("edit_movie", {"number": 1, "movie": {"title": "Changed"}}),
            ("remove_movie", {"number": 1}),
            ("loan_out", {"numbers": [1], "borrower": "Alex"}),
            ("loan_in", {"numbers": [1]}),
            ("apply_imdb_update", {"preview": "missing"}),
        ]:
            denied = await session.call_tool(tool, args)
            assert denied.isError and "Remote catalog writes" in denied.content[0].text
        assert path.read_bytes() == before

    async def editor(session, call, read):
        auth = {"editor_token": "local-test"}
        denied = await session.call_tool("remove_movie", {"number": 1, "editor_token": "wrong"})
        assert denied.isError and "valid editor token" in denied.content[0].text
        assert (await call("add_movie", movie={"title": "New"}, **auth))["number"] == 2
        await call("edit_movie", number=2, movie={"director": "A"}, **auth)
        assert (await call("get_stats"))["top_directors"] == [{"name": "A", "count": 1}]
        await call("loan_out", numbers=[1, 2], borrower="Alex", **auth)
        loans = await call("list_borrowers", offset=1, limit=1)
        assert loans["total"] == 2 and loans["loans"][0]["number"] == 2
        await call("loan_in", numbers=[2], **auth)
        assert (await call("list_borrowers"))["total"] == 1
        await call("remove_movie", number=2, **auth)

    run_session(mcp_server.create_server(path, allow_local_writes=False), read_only)
    run_session(mcp_server.create_server(path, editor_secret="local-test"), editor)
    assert [movie.borrower for movie in load(path)] == ["Alex"]


def test_preview_is_selective_and_single_use(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    save(Catalog([Movie(number=1, title="Local")]), path)
    monkeypatch.setattr(
        mcp_server, "fetch_omdb_record", lambda **kw: {"Title": "Remote", "Year": "1998"}
    )

    async def exercise(session, call, read):
        lookup = await call("imdb_lookup", number=1)
        assert {item["field"] for item in lookup["changes"]} == {"year", "title"}
        args = {"preview": lookup["preview"], "selected_fields": ["director"]}
        assert (await session.call_tool("apply_imdb_update", args)).isError
        assert load(path).get(1).year is None
        args["selected_fields"] = ["year"]
        changed = await call("apply_imdb_update", **args)
        assert changed["year"] == 1998 and changed["title"] == "Local"
        assert (await session.call_tool("apply_imdb_update", args)).isError
        assert load(path).get(1).year == 1998

    run_session(mcp_server.create_server(path), exercise)


def test_paged_catalog_and_export_reassembly(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    save(Catalog([Movie(number=n, title=f"Café {n}") for n in range(1, 4)]), path)
    monkeypatch.setattr(mcp_server, "PAGE_SIZE", 2)

    async def exercise(session, call, read):
        first = await read("amc://catalog/all")
        assert first["total"] == 3 and len(first["movies"]) == 2
        last = await read(first["next"])
        assert last["next"] is None and last["movies"][0]["number"] == 3
        results = await call("search_movies", query="Café", offset=1, limit=2)
        assert [movie["number"] for movie in results["movies"]] == [2, 3]
        for tool, args in [
            ("search_movies", {"limit": 3}),
            ("list_borrowers", {"offset": -1}),
            ("loan_in", {"numbers": []}),
            ("loan_out", {"numbers": [], "borrower": "Sam"}),
            ("export_catalog", {"format": "unsupported"}),
        ]:
            assert (await session.call_tool(tool, args)).isError

        direct = (await call("export_catalog"))["text"].encode()
        monkeypatch.setattr(mcp_server, "EXPORT_CHUNK", len(direct) // 2 + 1)
        uri = (await call("export_catalog"))["uri"]
        chunks = []
        while uri:
            page = await read(uri)
            chunks.append(base64.b64decode(page["data"], validate=True))
            uri = page["next"]
        assert len(chunks) == 2 and b"".join(chunks) == direct
        monkeypatch.setattr(mcp_server, "MAX_CACHED_EXPORT", len(direct) - 1)
        assert (await session.call_tool("export_catalog", {})).isError

    run_session(mcp_server.create_server(path), exercise)


def test_unreadable_catalog_blocks_stale_pages_exports_and_edits(tmp_path, monkeypatch):
    from mcp.shared.exceptions import McpError

    path = tmp_path / "private-library.json"
    save(Catalog([Movie(number=1, title="Original"), Movie(number=2, title="Second")]), path)
    monkeypatch.setattr(mcp_server, "PAGE_SIZE", 1)
    monkeypatch.setattr(mcp_server, "fetch_omdb_record", lambda **kw: pytest.fail("stale lookup"))

    async def exercise(session, call, read):
        first = await read("amc://catalog/all")
        assert first["next"] and first["total"] == 2
        path.write_bytes(b'{"movies": [')
        before = path.read_bytes()
        for tool, args in [
            ("get_movie", {"number": 2}),
            ("search_movies", {"limit": 1}),
            ("export_catalog", {}),
            ("edit_movie", {"number": 1, "movie": {"title": "Changed"}}),
            ("imdb_lookup", {"number": 2}),
        ]:
            result = await session.call_tool(tool, args)
            assert result.isError and "reload" in result.content[0].text
            assert str(path) not in result.content[0].text
        with pytest.raises(McpError, match="reload"):
            await read(first["next"])
        assert path.read_bytes() == before
        save(Catalog([Movie(number=1, title="Restored")]), path)
        assert (await call("get_movie", number=1))["title"] == "Restored"
        assert (await read("amc://catalog/all"))["next"] is None

    run_session(mcp_server.create_server(path), exercise)


def test_repeated_loans_do_not_duplicate_history_or_apply_partial_returns(tmp_path):
    from amc.loans import history

    path = tmp_path / "catalog.json"
    save(Catalog([Movie(number=n, title=f"Title {n}") for n in range(1, 4)]), path)

    async def exercise(session, call, read):
        for _ in range(2):
            await call("loan_out", numbers=[1, 2], borrower="Anne")
        assert len(history(load(path))) == 2
        await call("loan_in", numbers=[2])
        before = path.read_bytes()
        for numbers in ([2], [1, 2]):
            assert (await session.call_tool("loan_in", {"numbers": numbers})).isError
            assert path.read_bytes() == before
        assert len(history(load(path))) == 3
        assert (await call("list_borrowers", offset=1)) == {"total": 1, "loans": []}
        assert (await call("get_movie", number=1))["borrower"] == "Anne"

    run_session(mcp_server.create_server(path), exercise)
