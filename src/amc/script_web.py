"""Opt-in HTTPS requests for the AMC Pascal Script host."""

from __future__ import annotations

import re
import time
from collections.abc import Mapping
from html.parser import HTMLParser
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import proxy
from .script_public_https import PublicHTTPS

_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*")
_MAX_REQUESTS = 12
_MAX_BODY = 64 * 1024
_MAX_REPLY = 256 * 1024
_MAX_PICTURE = 2 * 1024 * 1024
_MAX_SECONDS = 30
_MAX_HEADERS = 16
_MAX_HEADER = 2048
_MAX_COOKIES = 50
_CONTENT_TYPE = re.compile(
    r"application/(?:x-www-form-urlencoded|json)(?:\s*;\s*charset=\"?utf-8\"?)?", re.I
)
_META_CHARSET = re.compile(
    rb"<meta[^>]{0,200}?charset\s*=\s*[\"']?([A-Za-z0-9_.:-]{1,40})"
    rb"|^\s*<\?xml[^>]{0,200}?encoding\s*=\s*[\"']([A-Za-z0-9_.:-]{1,40})",
    re.I,
)
_TOKEN = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,128}")
# The connection itself owns these. A script must not change where or how it connects.
_CONNECTION_HEADERS = {
    "accept-encoding",
    "connection",
    "content-length",
    "content-type",
    "cookie",
    "expect",
    "host",
    "keep-alive",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "via",
}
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


class _PublisherUnitIndex(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.names: dict[str, set[str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href = dict(attrs).get("href")
        filename = unquote(href) if tag == "a" and href else ""
        if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*\.[pP][aA][sS]", filename):
            self.names.setdefault(filename[:-4].lower(), set()).add(filename)


class PublisherUnits:
    """Resolve missing companions only from the publisher's bounded HTTPS index."""

    def __init__(self) -> None:
        self.client = ScriptWeb(("update.antp.be",))
        self.index: _PublisherUnitIndex | None = None

    def download(self, name: str) -> bytes:
        if self.index is None:
            parser = _PublisherUnitIndex()
            parser.feed(self.client.request("GET", SCRIPT_UPDATE_URL, "", ""))
            self.index = parser
        names = self.index.names.get(name, set())
        if len(names) != 1:
            raise ValueError(f"AMC publisher unit missing or ambiguous: {name}")
        filename = next(iter(names))
        return self.client._fetch(
            "GET", SCRIPT_UPDATE_URL + quote(filename, safe=""), "", "", _MAX_REPLY
        )[0]


class ScriptConnectionError(ValueError):
    """A permitted web request failed during transport."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _header_value(value: str) -> str:
    """Refuse line breaks, which could add another header or request."""
    value = value.strip()
    if len(value) > _MAX_HEADER or any(not " " <= char <= "~" for char in value):
        raise ValueError("invalid script web request header")
    return value


def script_headers(text: str) -> dict[str, str]:
    """Read the `name=value` or `name: value` lines that scripts pass to AMC."""
    headers: dict[str, str] = {}
    for line in filter(None, map(str.strip, text.splitlines())):
        match = re.match(r"([^\s:=]+)\s*[:=](.*)", line)
        name = match[1].title() if match else ""
        if (
            match is None
            or not _TOKEN.fullmatch(name)
            or name.lower().startswith(("proxy-", "sec-"))
            or name.lower() in _CONNECTION_HEADERS - {"content-type"}
        ):
            raise ValueError(f"script web request header is not allowed: {line[:40]!r}")
        headers[name] = _header_value(match[2])
        if len(headers) > _MAX_HEADERS:
            raise ValueError("script web request header limit reached")
    return headers


class ScriptWeb:
    def __init__(self, hosts: tuple[str, ...], *, public_only: bool = False) -> None:
        self.public_only = public_only
        self.hosts = {host.lower() for host in hosts}
        if any(
            not _HOST.fullmatch(host) or host.endswith((".localhost", ".local"))
            for host in self.hosts
        ):
            raise ValueError("script web access requires explicit DNS hostnames")
        self.opener = (
            build_opener(ProxyHandler({}), PublicHTTPS(), _NoRedirect())
            if public_only
            else build_opener(*proxy.handlers(scripts=True), _NoRedirect())
        )
        self.requests = 0
        # Windows text without a declared encoding uses the code page of the script.
        self.code_page = "cp1252"
        # Cookies stay in memory, and each one goes back only to its own host.
        self.cookies: dict[str, dict[str, str]] = {}

    def add_cookies(self, text: str, url: str) -> None:
        """Remember `name=value` pairs for an approved host. Others are ignored."""
        host = re.sub(r"^https?://", "", url.strip(), flags=re.I).partition("/")[0].lower()
        if host in self.hosts:
            for pair in text.split(";"):
                self._store_cookie(host, pair)

    def _store_cookie(self, host: str, pair: str) -> None:
        name, separator, value = pair.strip().partition("=")
        jar = self.cookies.setdefault(host, {})
        if separator and _TOKEN.fullmatch(name) and (name in jar or len(jar) < _MAX_COOKIES):
            try:
                jar[name] = _header_value(value)
            except ValueError:
                return

    def request(
        self,
        method: str,
        url: str,
        body: str,
        content_type: str,
        *,
        referer: str = "",
        cookies: str = "",
        headers: str = "",
    ) -> str:
        if cookies:
            self.add_cookies(cookies, url)
        extra = script_headers(headers)
        if referer:
            extra["Referer"] = _header_value(referer)
        payload, encoding = self._fetch(method, url, body, content_type, _MAX_REPLY, extra)
        try:
            if encoding is None:
                try:
                    return payload.decode("utf-8-sig")
                except UnicodeDecodeError:
                    # Older AMC providers may omit the charset on Windows text.
                    declared = _META_CHARSET.search(payload[:4096])
                    encoding = self.code_page
                    if declared is not None:
                        encoding = (declared[1] or declared[2]).decode("ascii")
            return payload.decode(encoding, errors="replace")
        except LookupError as error:
            raise ValueError("unsupported script web response encoding") from error

    def picture(self, url: str, *, referer: str = "") -> bytes:
        extra = {"Referer": _header_value(referer)} if referer else {}
        return self._fetch("GET", url, "", "", _MAX_PICTURE, extra)[0]

    def _fetch(
        self,
        method: str,
        url: str,
        body: str,
        content_type: str,
        limit: int,
        extra: Mapping[str, str] | None = None,
    ) -> tuple[bytes, str | None]:
        if self.public_only:
            if method != "GET" or body:
                raise ValueError("Website previews only allow HTTPS GET requests.")
            # No script headers, credentials, cookies or referrers go out.
            extra = None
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
            if len(data) > _MAX_BODY or not _CONTENT_TYPE.fullmatch(content_type):
                raise ValueError("unsupported script POST body or content type")
            headers["Content-Type"] = content_type
        for name, value in (extra or {}).items():
            if name != "Content-Type":
                headers[name] = value
            elif data is not None and value.lower() != content_type.lower():
                raise ValueError("script POST headers name a different content type")
        jar = self.cookies.get(parsed.hostname)
        if jar and not self.public_only:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in jar.items())
        if self.requests >= _MAX_REQUESTS:
            raise ValueError("script web request limit reached")
        self.requests += 1
        request = Request(url, data=data, method=method, headers=headers)
        try:
            with self.opener.open(request, timeout=8) as response:
                payload = self._read(response, limit)
                encoding = response.headers.get_content_charset()
                for cookie in response.headers.get_all("Set-Cookie", [])[:_MAX_COOKIES]:
                    self._store_cookie(parsed.hostname, cookie.partition(";")[0])
        except HTTPError as error:
            if message := proxy.refused_sign_in(error):
                raise ScriptConnectionError(message) from error
            raise ScriptConnectionError(f"script web request returned HTTP {error.code}") from error
        except (URLError, OSError, HTTPException) as error:
            message = proxy.refused_sign_in(error) or "script web request failed"
            raise ScriptConnectionError(message) from error
        if len(payload) > limit:
            raise ValueError("script web response exceeds size limit")
        return payload, encoding

    @staticmethod
    def _read(response: Any, limit: int) -> bytes:
        """Read a reply in parts, so that a slow sender cannot hold the run open."""
        deadline = time.monotonic() + _MAX_SECONDS
        payload = b""
        while len(payload) <= limit:
            part = response.read1(min(65_536, limit + 1 - len(payload)))
            if not part:
                break
            payload += part
            if time.monotonic() > deadline:
                raise ScriptConnectionError("script web response took too long")
        return payload
