"""Exercise the installed SDK against the application's stdio transport."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load

mcp = pytest.importorskip("mcp")


def test_catalog_mcp_stdio_reads_and_persists(tmp_path: Path):
    from mcp.client.stdio import stdio_client
    from pydantic import AnyUrl

    path = tmp_path / "catalog.json"
    service = CatalogService(path)
    service.add(Movie(title="Original", year=2001))
    params = mcp.StdioServerParameters(
        command=sys.executable,
        args=["-m", "amc.mcp_server", str(path)],
        env={
            **os.environ,
            "PYTHONPATH": str(Path("src").resolve()),
            "AMC_WEB_EDITOR_SECRET": "test-editor-secret",
        },
    )

    async def exercise():
        async with stdio_client(params) as (read, write):
            async with mcp.ClientSession(read, write) as session:
                await session.initialize()
                tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                assert {
                    "search_movies",
                    "get_movie",
                    "add_movie",
                    "edit_movie",
                    "remove_movie",
                    "list_borrowers",
                    "loan_out",
                    "loan_in",
                    "get_stats",
                    "imdb_lookup",
                    "apply_imdb_update",
                    "export_catalog",
                } <= tools.keys()
                add_schema = tools["add_movie"].inputSchema
                field_schema = add_schema["$defs"]["MovieFields"]["properties"]
                assert field_schema["title"]["type"] == "string"
                assert {"type": "integer"} in field_schema["year"]["anyOf"]
                assert "number" not in field_schema

                token = {"editor_token": "test-editor-secret"}
                denied = await session.call_tool("add_movie", {"movie": {"title": "Rejected"}})
                assert denied.isError
                unknown = await session.call_tool(
                    "add_movie", {"movie": {"unknown": "Rejected"}, **token}
                )
                assert unknown.isError
                added = await session.call_tool(
                    "add_movie", {"movie": {"title": "New", "year": 2024}, **token}
                )
                assert added.structuredContent == {"number": 2}
                edited = await session.call_tool(
                    "edit_movie", {"number": 2, "movie": {"director": "Example"}, **token}
                )
                assert edited.structuredContent["director"] == "Example"

                search = await session.call_tool(
                    "search_movies", {"query": "New", "field": "title", "whole_field": True}
                )
                assert search.structuredContent["total"] == 1
                checked_out = await session.call_tool(
                    "loan_out", {"numbers": [1, 2], "borrower": "Jane", **token}
                )
                assert not checked_out.isError
                borrowers = await session.call_tool("list_borrowers", {})
                assert borrowers.structuredContent["total"] == 2
                checked_in = await session.call_tool("loan_in", {"numbers": [1, 2], **token})
                assert not checked_in.isError
                movie = await session.read_resource(AnyUrl("amc://movies/2"))
                assert json.loads(movie.contents[0].text)["year"] == 2024
                metadata = await session.read_resource(AnyUrl("amc://catalog/metadata"))
                assert json.loads(metadata.contents[0].text)["movie_count"] == 2
                full = await session.read_resource(AnyUrl("amc://catalog/all"))
                assert len(json.loads(full.contents[0].text)["movies"]) == 2
                exported = await session.call_tool("export_catalog", {"format": "json"})
                assert len(json.loads(exported.structuredContent["text"])["movies"]) == 2
                removed = await session.call_tool("remove_movie", {"number": 2, **token})
                assert not removed.isError

    asyncio.run(exercise())
    assert [movie.title for movie in load(path)] == ["Original"]
