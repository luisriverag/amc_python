from email.message import Message
from io import BytesIO
from urllib.error import HTTPError

import pytest

from amc.script_web import ScriptWeb


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "https://example.com.evil.example/",
        "https://example.com@evil.example/",
        "https://example.com:444/",
        "https://example.com/#fragment",
        "https://127.0.0.1/",
    ],
)
def test_script_web_rejects_an_unapproved_url(url, monkeypatch):
    web = ScriptWeb(("example.com",))

    def unexpected(*args, **kwargs):
        pytest.fail("unapproved request reached the network")

    monkeypatch.setattr(web.opener, "open", unexpected)
    with pytest.raises(ValueError, match="destination is not allowed"):
        web.request("GET", url, "", "")


def test_script_web_bounds_requests_and_reports_redirects(monkeypatch):
    web = ScriptWeb(("example.com",))

    def redirect(request, *, timeout):
        assert timeout == 8
        raise HTTPError(
            request.full_url, 302, "redirect", {"Location": "https://elsewhere.test"}, None
        )

    monkeypatch.setattr(web.opener, "open", redirect)
    with pytest.raises(ValueError, match="HTTP 302"):
        web.request("GET", "https://example.com/", "", "")
    web.requests = 12
    with pytest.raises(ValueError, match="request limit"):
        web.request("GET", "https://example.com/", "", "")


@pytest.mark.parametrize(
    ("content_type", "payload", "expected"),
    [
        ("text/plain", b"Caf\xc3\xa9", "Café"),
        ("text/plain", b"Caf\xe9 \x93film\x94", "Café “film”"),
        ("text/plain; charset=iso-8859-15", b"\xa4", "€"),
    ],
)
def test_script_web_decodes_declared_charset_and_legacy_untagged_text(
    content_type, payload, expected, monkeypatch
):
    web = ScriptWeb(("example.com",))
    headers = Message()
    headers["Content-Type"] = content_type
    response = BytesIO(payload)
    response.headers = headers
    monkeypatch.setattr(web.opener, "open", lambda *args, **kwargs: response)
    assert web.request("GET", "https://example.com/", "", "") == expected
