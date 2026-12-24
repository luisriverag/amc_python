"""Proxy settings, tested with a small fake proxy on this computer only."""

from __future__ import annotations

import base64
import io
import json
import socket
import ssl
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import ProxyHandler, Request

import pytest

from amc import cli, mcp_server, omdb, proxy, script_web, updates, web
from amc.proxy import ProxySettings

SECRET = "s3cret-word"


@pytest.fixture(autouse=True)
def clean_proxy(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.delenv(proxy.SETTING, raising=False)
    monkeypatch.delenv(proxy.PASSWORD, raising=False)
    proxy.configure(None)
    proxy.set_password("")
    yield
    proxy.configure(None)
    proxy.set_password("")


@contextmanager
def fake_proxy(reply: bytes, context: ssl.SSLContext | None = None):
    """Answer every connection with *reply*, and record what arrives."""
    server = socket.create_server(("127.0.0.1", 0))
    seen: list[bytes] = []
    done = threading.Event()

    def answer(connection: socket.socket) -> None:
        connection.settimeout(5)
        data = b""
        while b"\r\n\r\n" not in data and (part := connection.recv(4096)):
            data += part
        seen.append(data)
        connection.sendall(reply)
        if reply.startswith(b"HTTP/1.1 200 Connection"):
            if context is not None:
                context.wrap_socket(connection, server_side=True).close()
            else:
                seen.append(connection.recv(4096))

    def serve() -> None:
        while not done.is_set():
            connection, _ = server.accept()
            with connection:
                try:
                    answer(connection)
                except OSError:
                    pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield server.getsockname()[1], seen
    finally:
        done.set()
        # Wake accept() on every platform before closing.
        with socket.create_connection(server.getsockname(), timeout=5) as wake:
            wake.sendall(b"\r\n\r\n")
        thread.join(5)
        server.close()


def http_reply(status: str, body: bytes = b"") -> bytes:
    head = f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
    return head.encode() + body


REFUSED = http_reply("407 Proxy Authentication Required")
TUNNEL = b"HTTP/1.1 200 Connection established\r\n\r\n"


@pytest.mark.parametrize(
    "text, wanted",
    [
        ("none", ProxySettings("none")),
        ("system", ProxySettings("system")),
        ("standard", ProxySettings()),
        ("http://proxy.example:3128", ProxySettings("manual", "proxy.example", 3128)),
        ("proxy.example:3128/", ProxySettings("manual", "proxy.example", 3128)),
        ("http://jo%40home@10.0.0.1:80", ProxySettings("manual", "10.0.0.1", 80, "jo@home")),
        ("http://[::1]:80", ProxySettings("manual", "::1", 80)),
    ],
)
def test_proxy_text(text, wanted):
    assert proxy.parse_proxy(text) == wanted


@pytest.mark.parametrize(
    "text",
    [
        "",
        "manual",
        "https://proxy.example:1",
        "socks5://proxy.example:1",
        "http://proxy.example",
        "http://proxy.example:0",
        "http://proxy.example:99999",
        "http://proxy.example:abc",
        "http://pro xy:80",
        "http://proxy.example:80/path",
        "http://a%3Ab@proxy.example:80",
        "http://a%0d%0aX@proxy.example:80",
        f"http://jo:{SECRET}@proxy.example:80",
        f"http://jo:{SECRET}@proxy.example:bad",
    ],
)
def test_invalid_proxy_text_never_repeats_the_address(text):
    with pytest.raises(ValueError) as caught:
        proxy.parse_proxy(text)
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize(
    "record",
    [
        None,
        [],
        {"mode": "other"},
        {"mode": "manual"},
        {"mode": "manual", "host": "x", "port": "80"},
        {"mode": "manual", "host": "x", "port": True},
        {"mode": "manual", "host": "x\r\ny", "port": 80},
        {"mode": 3},
    ],
)
def test_bad_stored_proxy_gives_the_standard_one(record):
    assert proxy.stored_proxy(record) == ProxySettings()


def test_stored_proxy_round_trip_has_no_password():
    settings = ProxySettings("manual", "proxy.example", 80, "jo")
    record = proxy.proxy_record(settings)
    assert proxy.stored_proxy(record) == settings
    assert proxy.stored_proxy({**record, "password": SECRET}) == settings
    assert not any("pass" in name for name in record)


def test_standard_mode_keeps_the_old_routes(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://system.example:1")
    with patch.object(proxy, "urlopen", side_effect=lambda *a, **k: io.BytesIO(b"x")) as opened:
        assert omdb._default_opener("https://example.test/", 3) == b"x"
        proxy.configure(ProxySettings("system"))
        omdb._default_opener("https://example.test/", 3)
        assert opened.call_count == 2

    def script_route() -> dict[str, str]:
        opener = script_web.ScriptWeb(("example.test",)).opener
        return next((h.proxies for h in opener.handlers if isinstance(h, ProxyHandler)), {})

    assert script_route()["https"] == "http://system.example:1"
    for settings in (ProxySettings(), ProxySettings("none")):
        proxy.configure(settings)
        assert not script_route()


def test_none_ignores_the_system_proxy(monkeypatch):
    monkeypatch.setenv("http_proxy", "http://system.example:1")
    proxy.configure(ProxySettings("none"))
    with fake_proxy(http_reply("200 OK", b"direct")) as (port, seen):
        assert omdb._default_opener(f"http://127.0.0.1:{port}/a", 5) == b"direct"
    assert seen[0].startswith(b"GET /a ")


def test_chosen_proxy_gets_the_request_also_with_no_proxy_set(monkeypatch):
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv(proxy.PASSWORD, SECRET)
    with fake_proxy(http_reply("200 OK", b'{"Response":"True","Title":"Moon"}')) as (port, seen):
        proxy.configure(ProxySettings("manual", "127.0.0.1", port, "jo"))
        record = omdb.fetch_omdb_record(
            api_key="k", title="Moon", base_url="http://omdb.example.test/"
        )
        assert omdb.fetch_poster("http://pictures.example.test/a.jpg", timeout=5)
    assert record["Title"] == "Moon"
    assert seen[0].startswith(b"GET http://omdb.example.test/?")
    assert seen[1].startswith(b"GET http://pictures.example.test/a.jpg ")
    header = b"proxy-authorization: basic " + base64.b64encode(f"jo:{SECRET}".encode()).lower()
    assert all(header in item.lower() for item in seen[:2])


def test_a_refused_password_is_explained_and_never_shown():
    proxy.set_password(SECRET)
    encoded = base64.b64encode(f"jo:{SECRET}".encode()).decode()
    errors: list[BaseException] = []
    with fake_proxy(REFUSED) as (port, seen):
        proxy.configure(ProxySettings("manual", "127.0.0.1", port, "jo"))
        for request in (
            lambda: omdb.fetch_omdb_record(api_key="k", title="Moon"),
            lambda: omdb.fetch_poster("https://pictures.example.test/a.jpg"),
            lambda: script_web.ScriptWeb(("example.test",)).request(
                "GET", "https://example.test/", "", ""
            ),
            lambda: updates.check_for_update("1.0"),
        ):
            with pytest.raises((OSError, ValueError)) as caught:
                request()
            errors.append(caught.value)
    # The protocol version after the address differs between Python versions.
    assert [item.split()[:2] for item in seen[:4]] == [
        [b"CONNECT", b"www.omdbapi.com:443"],
        [b"CONNECT", b"pictures.example.test:443"],
        [b"CONNECT", b"example.test:443"],
        [b"CONNECT", b"api.github.com:443"],
    ]
    for error in errors:
        assert "did not accept the user name" in str(error)
        chain = f"{error!r} {error.__cause__!r}"
        assert SECRET not in chain and encoded not in chain


def test_host_and_redirect_checks_stay_with_a_proxy():
    redirect = b"HTTP/1.1 302 Found\r\nLocation: https://other.example/\r\n\r\n"
    with fake_proxy(redirect) as (port, seen):
        proxy.configure(ProxySettings("manual", "127.0.0.1", port))
        for name in ("127.0.0.1", "localhost", "router.local", "10.0.0.1"):
            with pytest.raises(ValueError, match="DNS hostnames"):
                script_web.ScriptWeb((name,))
        client = script_web.ScriptWeb(("example.test",))
        for url in ("http://example.test/", "https://other.example/", "https://10.0.0.1/"):
            with pytest.raises(ValueError, match="not allowed"):
                client.request("GET", url, "", "")
        assert not seen
        assert any(isinstance(h, script_web._NoRedirect) for h in client.opener.handlers)


def test_https_stays_encrypted_through_the_proxy():
    with fake_proxy(TUNNEL) as (port, seen):
        proxy.configure(ProxySettings("manual", "127.0.0.1", port))
        with pytest.raises(OSError):
            proxy.open_url(Request("https://example.test/secret-path"), timeout=5)
    assert seen[0].startswith(b"CONNECT example.test:443 ")
    # A TLS client hello, with nothing of the request in it.
    assert seen[1][:1] == b"\x16" and b"example.test" in seen[1]
    assert b"secret-path" not in b"".join(seen)


def test_a_false_certificate_behind_the_proxy_is_refused(tmp_path: Path):
    x509 = pytest.importorskip("cryptography.x509")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "example.test")])
    now = datetime.now(timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("example.test")]), False)
        .sign(key, hashes.SHA256())
    )
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    pem = tmp_path / "server.pem"
    pem.write_bytes(private + certificate.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    with fake_proxy(TUNNEL, context) as (port, _seen):
        proxy.configure(ProxySettings("manual", "127.0.0.1", port))
        with pytest.raises(OSError) as caught:
            proxy.open_url("https://example.test/", timeout=5)
        assert isinstance(getattr(caught.value, "reason", None), ssl.SSLCertVerificationError)
        with pytest.raises(ValueError, match="request failed"):
            script_web.ScriptWeb(("example.test",)).request("GET", "https://example.test/", "", "")


def test_password_sources(monkeypatch):
    proxy.configure(ProxySettings("manual", "proxy.example", 80, "jo"))
    assert proxy.needs_password()
    with patch("amc.scripts.keyring_parameter", return_value="from-keyring") as keyring:
        assert proxy.find_password() == "from-keyring"
        keyring.assert_called_once_with("proxy")
    proxy.set_password("")
    monkeypatch.setenv(proxy.PASSWORD, "from-environment")
    assert proxy.find_password() == "from-environment" and not proxy.needs_password()
    proxy.set_password("typed")
    assert proxy.find_password() == "typed"
    with pytest.raises(ValueError, match="control"):
        proxy.set_password("a\r\nX: y")


def test_environment_setting(monkeypatch):
    monkeypatch.setenv(proxy.SETTING, "http://jo@proxy.example:80")
    assert proxy.current() == ProxySettings("manual", "proxy.example", 80, "jo")
    proxy.configure(ProxySettings("none"))
    assert proxy.current().mode == "none"
    proxy.configure(None)
    monkeypatch.setenv(proxy.SETTING, f"http://jo:{SECRET}@proxy.example:80")
    with pytest.raises(updates.UpdateCheckError) as caught:
        updates.check_for_update("1.0")
    assert SECRET not in str(caught.value) and proxy.PASSWORD in str(caught.value)


def test_command_line_proxy(tmp_path, capsys, monkeypatch):
    catalog = tmp_path / "catalog.json"
    assert cli.main(["-c", str(catalog), "add", "Moon"]) == 0
    seen = []

    def fetch(**_options):
        seen.append(proxy.current())
        return {"Response": "True", "Title": "Moon"}

    command = ["-c", str(catalog), "--proxy", "http://jo@proxy.example:80", "imdb-lookup"]
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: True))
    with (
        patch("amc.cli.fetch_omdb_record", fetch),
        patch("getpass.getpass", return_value=SECRET),
    ):
        assert cli.main([*command, "1", "--api-key", "k"]) == 0
    assert seen == [ProxySettings("manual", "proxy.example", 80, "jo")]
    assert proxy.find_password() == SECRET
    capsys.readouterr()
    bad = f"http://jo:{SECRET}@proxy.example:80"
    assert cli.main(["-c", str(catalog), "--proxy", bad, "list"]) == 2
    output = capsys.readouterr()
    assert SECRET not in output.out + output.err and proxy.PASSWORD in output.err


@pytest.mark.parametrize("entry", [web.main, mcp_server.main])
def test_servers_check_the_proxy_option(entry, tmp_path, capsys):
    with pytest.raises(SystemExit) as caught:
        entry([str(tmp_path / "c.json"), "--proxy", f"http://a:{SECRET}@b:1"])
    assert caught.value.code == 2
    error = capsys.readouterr().err
    assert SECRET not in error and proxy.PASSWORD in error


def test_web_visitors_cannot_change_the_proxy():
    assert "proxy" not in web.preferences_page({}, {}).casefold()
    chosen = web.preferences_from({"proxy": ["http://x:1"], "lang": ["en"]})
    assert "proxy" not in json.dumps(sorted(chosen))
