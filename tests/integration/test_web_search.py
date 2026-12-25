"""Search expressions on web pages, in the API and over MCP."""

import asyncio
import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

import pytest
from test_access_table import READER, private_catalog, sign_in, web_server

from amc.advanced_search import expression_fields
from amc.expression_help import EXAMPLES, FUNCTIONS, OPERATORS
from amc.expression_tokens import LENGTH_LIMIT


@pytest.fixture
def service(tmp_path):
    return private_catalog(tmp_path / "catalog")


def titles(body):
    return [name for name in ("Known title", "Second") if name.encode() in body]


def test_the_page_filters_and_marks_a_mistake(service):
    with web_server(service.path) as (_, request):
        assert titles(request("/?expression=" + quote('[ETitle] = "Inside"'))[2]) == ["Known title"]
        assert titles(request("/?expression=" + quote("count() = 0"))[2]) == ["Second"]
        status, _, body = request("/?expression=" + quote(" [Year] > 5 and [<b>] = 1"))
        assert status == 200 and not titles(body)
        text = body.decode()
        assert "Unknown search field [&lt;b&gt;]. (Character 16)" in text
        assert "<code>[Year] &gt; 5 and <mark>[&lt;b&gt;]</mark> = 1</code>" in text
        for hostile in ("(" * 1_900, '[Title] <== "(a+)+$b', "9" * 1_900, "\x00"):
            assert request("/?expression=" + quote(hostile))[0] == 200
        assert f"longer than {LENGTH_LIMIT:,}".encode() in request("/?expression=" + "1" * 3_000)[2]


def test_the_page_lists_fields_operators_and_examples(service):
    with web_server(service.path) as (_, request):
        body = request("/")[2].decode()
    inserted = [html.unescape(text) for text in re.findall("data-insert='([^']*)'", body)]
    wanted = [item.tag for item in expression_fields({})]
    wanted += [item.text for item in (*OPERATORS, *FUNCTIONS)] + [text for text, _ in EXAMPLES]
    assert not set(wanted) - set(inserted)
    assert f"maxlength='{LENGTH_LIMIT}'" in body


def test_the_api_and_print_page_use_expressions(service):
    with web_server(service.path) as (_, request):
        found = json.loads(request("/api/v1/movies?expression=" + quote("[NbExtras] = 2"))[2])
        assert found["total"] == 1 and found["movies"][0]["title"] == "Known title"
        status, _, body = request("/api/v1/movies?expression=" + quote("[Nope] = 1"))
        assert status == 400
        assert json.loads(body) == {"error": "Unknown search field [Nope]. (Character 1)"}
        schema = json.loads(request("/api/v1/openapi.json")[2])
        names = [item["name"] for item in schema["paths"]["/api/v1/movies"]["get"]["parameters"]]
        assert "expression" in names
        page = "/print?scope=Filtered&query_expression=" + quote("[NbExtras] = 2")
        assert titles(request(page)[2]) == ["Known title"]


HIDDEN = [
    '[Picture] <-- "hidden-folder"',
    '[EPicture] <-- "hidden-folder"',
    'any([EPicture] <== "hidden")',
    '(eval)"[Picture]" <-- "hidden-folder"',
    '[EPictureStatus] <-- "hidden-folder"',
]


@pytest.mark.parametrize("expression", HIDDEN)
def test_guests_and_readers_find_no_hidden_values(service, expression):
    with web_server(service.path) as (_, request):
        address = "/api/v1/movies?expression=" + quote(expression)
        for cookie in ("", sign_in(request, READER)):
            assert json.loads(request(address, cookie=cookie)[2])["total"] == 0
            assert not titles(request("/?expression=" + quote(expression), cookie=cookie)[2])
        editor = json.loads(request(address, cookie=sign_in(request))[2])["total"]
        assert editor == (0 if "Status" in expression else 1)


def test_values_without_a_field_are_not_reachable(service):
    with web_server(service.path) as (_, request):
        address = "/api/v1/movies?expression=" + quote('[media_path] <-- "hidden-folder"')
        for cookie in ("", sign_in(request)):
            status, _, body = request(address, cookie=cookie)
            assert status == 400 and b"Unknown search field [media_path]" in body


def test_mcp_searches_with_an_expression(service):
    mcp = pytest.importorskip("mcp")
    from mcp.client.stdio import stdio_client

    params = mcp.StdioServerParameters(
        command=sys.executable,
        args=["-m", "amc.mcp_server", str(service.path)],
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

                async def total(expression, **more):
                    found = await session.call_tool(
                        "search_movies", {"query": "", "expression": expression, **more}
                    )
                    return found.structuredContent["total"] if not found.isError else found

                assert await total("[NbExtras] = 2") == 1
                hidden = '[Picture] <-- "hidden-folder"'
                assert await total(hidden) == 0
                assert await total(hidden, editor_token="test-editor-secret") == 1
                wrong = await total("[Nope] = 1")
                assert "Unknown search field [Nope]. (Character 1)" in wrong.content[0].text
                shown = await session.call_tool("search_help", {})
                assert {"name", "text", "example"} == set(shown.structuredContent["operators"][0])

    asyncio.run(exercise())
