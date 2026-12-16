"""Opt-in HTTPS requests for the AMC Pascal Script host."""

from __future__ import annotations

import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*")
_MAX_REQUESTS = 12
_MAX_BODY = 64 * 1024
_MAX_REPLY = 256 * 1024
_MAX_PICTURE = 2 * 1024 * 1024
_CONTENT_TYPES = {"application/x-www-form-urlencoded", "application/json"}
SCRIPT_UPDATE_URL = "https://update.antp.be/amc/scripts/"


def download_script_update(filename: str) -> bytes:
    """Fetch one named .ifs file from the publisher without following redirects."""
    if not filename.lower().endswith(".ifs") or any(char in filename for char in "/\\:"):
        raise ValueError("Invalid script filename.")
    client = ScriptWeb(("update.antp.be",))
    payload, _ = client._fetch(
        "GET", SCRIPT_UPDATE_URL + quote(filename, safe=""), "", "", _MAX_REPLY
    )
    return payload


class ScriptConnectionError(ValueError):
    """A permitted web request failed during transport."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ScriptWeb:
    def __init__(self, hosts: tuple[str, ...]) -> None:
        self.hosts = {host.lower() for host in hosts}
        if any(
            not _HOST.fullmatch(host) or host.endswith((".localhost", ".local"))
            for host in self.hosts
        ):
            raise ValueError("script web access requires explicit DNS hostnames")
        self.opener = build_opener(ProxyHandler({}), _NoRedirect())
        self.requests = 0

    def request(self, method: str, url: str, body: str, content_type: str) -> str:
        payload, encoding = self._fetch(method, url, body, content_type, _MAX_REPLY)
        try:
            return payload.decode(encoding, errors="replace")
        except LookupError as error:
            raise ValueError("unsupported script web response encoding") from error

    def picture(self, url: str) -> bytes:
        return self._fetch("GET", url, "", "", _MAX_PICTURE)[0]

    def _fetch(
        self, method: str, url: str, body: str, content_type: str, limit: int
    ) -> tuple[bytes, str]:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in self.hosts
            or parsed.netloc.lower() != parsed.hostname
            or parsed.fragment
            or any(ord(char) < 33 or ord(char) == 127 for char in url)
            or len(url) > 4096
        ):
            raise ValueError("script web request destination is not allowed")
        data = body.encode("utf-8") if method == "POST" else None
        headers = {"User-Agent": "AMC Python", "Accept": "*/*", "Accept-Encoding": "identity"}
        if data is not None:
            if len(data) > _MAX_BODY or content_type not in _CONTENT_TYPES:
                raise ValueError("unsupported script POST body or content type")
            headers["Content-Type"] = content_type
        if self.requests >= _MAX_REQUESTS:
            raise ValueError("script web request limit reached")
        self.requests += 1
        request = Request(url, data=data, method=method, headers=headers)
        try:
            with self.opener.open(request, timeout=8) as response:
                payload = response.read(limit + 1)
                encoding = response.headers.get_content_charset() or "utf-8"
        except HTTPError as error:
            raise ScriptConnectionError(f"script web request returned HTTP {error.code}") from error
        except (URLError, OSError, HTTPException) as error:
            raise ScriptConnectionError("script web request failed") from error
        if len(payload) > limit:
            raise ValueError("script web response exceeds size limit")
        return payload, encoding
