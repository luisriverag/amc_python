"""The proxy server for script, OMDb, picture and update requests.

Host checks, redirect rules and certificate checks stay where they are. This module only
decides which route a request takes. A password never reaches a file, a log or an error:
it comes from this session, an environment variable or the system keyring.
"""

from __future__ import annotations

import base64
import os
import re
import ssl
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import (
    BaseHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
    urlopen,
)

# The first mode is how AMC Python always worked: scripts do not use the system proxy.
MODES = {
    "standard": "Standard: use the system proxy, but connect scripts directly",
    "system": "Use the system proxy for everything",
    "none": "Do not use a proxy",
    "manual": "Use this proxy server",
}
SETTING = "AMC_PYTHON_PROXY"
PASSWORD = "AMC_PYTHON_PROXY_PASSWORD"
KEYRING_ACCOUNT = "proxy"
OPTION_HELP = (
    "proxy for network requests: standard, system, none or http://[USER@]SERVER:PORT "
    f"(default: the {SETTING} environment variable; password: {PASSWORD})"
)
_ADDRESS_HELP = "Use standard, system, none or http://server:port for the proxy."
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,252}[A-Za-z0-9])?|[0-9A-Fa-f:]{2,39}")


@dataclass(frozen=True, slots=True)
class ProxySettings:
    """Where requests go. There is no field for a password on purpose."""

    mode: str = "standard"
    host: str = ""
    port: int = 0
    username: str = ""


def checked(settings: ProxySettings) -> ProxySettings:
    """Return valid settings, or raise ValueError with a readable reason."""
    if settings.mode not in MODES:
        raise ValueError(_ADDRESS_HELP)
    has_host = bool(_HOST.fullmatch(settings.host))
    has_port = type(settings.port) is int and 1 <= settings.port <= 65535
    if settings.host or settings.mode == "manual":
        if not has_host:
            raise ValueError("Enter the name or address of the proxy server, without http://.")
        if not has_port:
            raise ValueError("Enter a proxy port from 1 to 65535.")
    elif settings.port and not has_port:
        raise ValueError("Enter a proxy port from 1 to 65535.")
    name = settings.username
    if len(name) > 200 or ":" in name or not name.isprintable():
        raise ValueError("The proxy user name cannot contain a colon or control characters.")
    return settings


def parse_proxy(text: str) -> ProxySettings:
    """Read the text of ``--proxy`` or of the environment variable."""
    value = text.strip()
    if value in MODES and value != "manual":
        return ProxySettings(value)
    try:
        url = urlsplit(value if "://" in value else f"http://{value}")
        host, port, password = url.hostname or "", url.port, url.password
    except ValueError:
        # The original error can repeat the address, so it is not shown.
        raise ValueError(_ADDRESS_HELP) from None
    if password is not None:
        raise ValueError(f"Do not put the proxy password in the address. Set {PASSWORD}.")
    if url.scheme != "http" or not host or url.path not in ("", "/") or url.query or url.fragment:
        raise ValueError(_ADDRESS_HELP)
    return checked(ProxySettings("manual", host, port or 0, unquote(url.username or "")))


def stored_proxy(record: object) -> ProxySettings:
    """Read settings from the preferences file. Anything invalid gives the standard ones."""
    if not isinstance(record, Mapping):
        return ProxySettings()
    texts = [record.get(name, "") for name in ("mode", "host", "username")]
    port = record.get("port", 0)
    if not all(isinstance(text, str) for text in texts) or type(port) is not int:
        return ProxySettings()
    try:
        return checked(ProxySettings(texts[0], texts[1], port, texts[2]))
    except ValueError:
        return ProxySettings()


def proxy_record(settings: ProxySettings) -> dict[str, Any]:
    return asdict(settings)


_active: ProxySettings | None = None
_session_password = ""
_scoped = False


def configure(settings: ProxySettings | None, *, scoped: bool = False) -> None:
    """Use these settings from now on. None goes back to the environment variable."""
    global _active, _scoped
    validated = None if settings is None else checked(settings)
    if _scoped and (validated != _active or not scoped):
        set_password("")
    _scoped = scoped
    _active = validated


def start(option: str | None) -> None:
    """Apply a command-line option, or check the environment variable early."""
    configure(parse_proxy(option) if option else None)
    current()


def current() -> ProxySettings:
    if _active is not None:
        return _active
    text = os.environ.get(SETTING, "")
    return parse_proxy(text) if text.strip() else ProxySettings()


def validate_password(password: str) -> None:
    if any(ord(char) < 32 for char in password):
        raise ValueError("The proxy password cannot contain control characters.")


def set_password(password: str) -> None:
    """Keep a password until the program ends."""
    global _session_password
    validate_password(password)
    _session_password = password


def _account(settings: ProxySettings) -> str:
    return f"proxy/{settings.host.lower()}:{settings.port}/{settings.username}"


def remember(settings: ProxySettings, password: str) -> None:
    from .scripts import system_keyring

    if not settings.username or settings.mode != "manual":
        raise ValueError("Enter a proxy user name to use the system keyring.")
    if not password:
        return
    validate_password(password)
    try:
        system_keyring().set_password("amc-python", _account(settings), password)
    except Exception:
        raise ValueError("Configure a supported system keyring for AMC Python") from None


def needs_password() -> bool:
    """Tell whether the chosen proxy has a user name but no password yet."""
    settings = current()
    return settings.mode == "manual" and bool(settings.username) and not find_password()


def find_password() -> str:
    """Return the password from this session, the environment or the system keyring."""
    if _session_password:
        return _session_password
    if value := os.environ.get(PASSWORD, ""):
        return value
    from .scripts import keyring_parameter

    try:
        set_password(keyring_parameter(_account(current()) if _scoped else KEYRING_ACCOUNT))
    except ValueError:
        return ""
    return _session_password


class _ChosenProxy(BaseHandler):
    """Send every request through one server, also when NO_PROXY is set."""

    handler_order = 100

    def __init__(self, settings: ProxySettings, password: str) -> None:
        host = f"[{settings.host}]" if ":" in settings.host else settings.host
        self.server = f"{host}:{settings.port}"
        self.credentials = ""
        if settings.username:
            pair = f"{settings.username}:{password}".encode()
            self.credentials = "Basic " + base64.b64encode(pair).decode("ascii")

    def _route(self, request: Request) -> None:
        if self.credentials:
            # urllib sends this to the proxy only, and never to the web site.
            request.add_unredirected_header("Proxy-authorization", self.credentials)
        request.set_proxy(self.server, "http")

    http_open = https_open = _route


def handlers(*, scripts: bool = False) -> list[BaseHandler]:
    """Return the urllib handlers for the chosen route."""
    settings = current()
    if settings.mode == "manual":
        password = find_password() if settings.username else ""
        return [ProxyHandler({}), _ChosenProxy(settings, password)]
    if settings.mode == "none" or (scripts and settings.mode == "standard"):
        return [ProxyHandler({})]
    return [ProxyHandler()]


def open_url(target: str | Request, *, timeout: float, context: ssl.SSLContext | None = None):
    """Open an address like ``urlopen`` does, on the chosen route."""
    if current().mode in ("standard", "system"):
        return urlopen(target, timeout=timeout, context=context)  # noqa: S310
    route = handlers()
    if context is not None:
        route.append(HTTPSHandler(context=context))
    return build_opener(*route).open(target, timeout=timeout)


def refused_sign_in(error: BaseException) -> str:
    """Return a message when the proxy asked for another user name or password."""
    reason = getattr(error, "reason", error)
    if (isinstance(error, HTTPError) and error.code == 407) or "failed: 407" in str(reason):
        return "The proxy server did not accept the user name and password."
    return ""
