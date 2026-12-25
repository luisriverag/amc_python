"""A refused form gets its answer, and not a broken connection."""

import socket
import time

import pytest
from test_access_table import private_catalog, web_server


def send(port, body, *, length=None, wait=0.0):
    """Send a form without a session, and read until the server closes the connection."""
    with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
        connection.sendall(
            b"POST /edit/1 HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
            b"Content-Type: application/x-www-form-urlencoded\r\n"
            b"Content-Length: %d\r\n\r\n" % (port, len(body) if length is None else length)
        )
        time.sleep(wait)
        connection.sendall(body)
        answer = b""
        while part := connection.recv(65536):
            answer += part
        return answer


@pytest.fixture
def port(tmp_path):
    with web_server(private_catalog(tmp_path / "catalog").path) as (_state, request):
        yield request.port


@pytest.mark.parametrize("size", [10, 100_000, 900_000])
def test_a_refused_form_gets_the_whole_answer(port, size):
    for wait in (0.0, 0.2):
        answer = send(port, b"a=" + b"x" * size, wait=wait)
        assert answer.startswith(b"HTTP/1.0 403") and answer.rstrip().endswith(b"</html>")


def test_a_form_that_never_ends_does_not_hold_the_server(port):
    started = time.monotonic()
    assert send(port, b"a=1", length=1000).startswith(b"HTTP/1.0 403")
    assert time.monotonic() - started < 5
