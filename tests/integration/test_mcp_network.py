"""Network clients must authenticate before either MCP transport sees a request."""

import pytest

from amc import CatalogService, Movie
from amc.mcp_server import create_server, network_app

pytest.importorskip("mcp")


def test_network_mcp_authentication(tmp_path):
    from starlette.testclient import TestClient

    path = tmp_path / "movies.json"
    CatalogService(path).add(Movie(title="Private movie"))
    server = create_server(path, host="0.0.0.0", allow_local_writes=False)
    for invalid in ("", " ", "two words", "a\nb"):
        with pytest.raises(ValueError, match="AMC_MCP_KEY"):
            network_app(server, invalid)

    with TestClient(
        network_app(server, "secret-test-key"), base_url="http://192.168.1.16:6911"
    ) as client:
        for route in ("/mcp", "/sse", "/messages/?session_id=123"):
            assert client.get(route).status_code == 401
            assert client.post(route, headers={"Authorization": "Bearer wrong"}).status_code == 401
            assert client.delete(route + "?key=secret-test-key").status_code == 401
        auth = {"Authorization": "Bearer secret-test-key"}
        assert (
            client.get("/mcp", headers={**auth, "Origin": "http://another-host"}).status_code == 403
        )
        assert (
            client.get(
                "/mcp",
                headers=[
                    ("Authorization", auth["Authorization"]),
                    ("Authorization", "Bearer extra"),
                ],
            ).status_code
            == 401
        )
        response = client.post(
            "/mcp",
            headers={**auth, "Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "smoke", "version": "1"},
                },
            },
        )
        assert response.status_code == 200 and "AMC Python" in response.text
