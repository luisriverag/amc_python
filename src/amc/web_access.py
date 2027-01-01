"""Who may use each address of the web server.

The server looks up every request here first. An address that is not in this table does not
work, so a new page needs an entry, and ``tests/integration/test_access_table.py`` tests it.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.message import Message
from ipaddress import IPv4Address, IPv4Network
from threading import Lock
from urllib.parse import urlsplit

OPEN = "everyone"
READ = "guests on a public server, readers and editors"
SESSION = "people who are signed in"
EDIT = "editors who are signed in"
TOKEN = "programs with the editor secret"

_PARTS = {
    "{number}": r"[0-9]+",
    "{position}": r"[0-9]+",
    "{name}": r"[^/]+",
    "{format}": r"[^/]+",
}


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    needs: str

    def matches(self, path: str) -> bool:
        pattern = "".join(
            _PARTS.get(part, re.escape(part)) for part in re.split(r"(\{\w+\})", self.path)
        )
        return re.fullmatch(pattern, path, re.ASCII) is not None


def _routes(method: str, needs: str, *paths: str) -> list[Route]:
    return [Route(method, path, needs) for path in paths]


_API = "/api/v1"
_SCRIPTS = "/manage/scripts"
_BOTH = (  # Pages with a form that goes to the same address.
    *("import", "media", "template", "export", "backup", "pictures", "convert-pictures"),
    *("assign-pictures", "duplicates", "custom-fields", "defaults", "lists", "name-rules"),
    *("properties", "renumber", "sort-extras", "readers"),
    *("scripts/properties", "scripts/locks", "script-sources"),
    *("html-export", "health", "batch-edit", "portable", "search-sites"),
    *("sync-start", "sync"),
    *("collections", "insights"),
    *("import-nfo", "clean", "rescan", "rollback"),
)

ROUTES: tuple[Route, ...] = (
    *_routes("GET", OPEN, "/login"),
    # Files of the program itself. They show nothing of the catalog.
    *_routes("GET", OPEN, "/catalog-keys.js", "/favicon.png", "/manifest.webmanifest"),
    *_routes("GET", OPEN, "/icon-192.png", "/icon-512.png", "/worker.js"),
    *_routes("GET", READ, "/", "/movie/{number}", "/poster/{number}"),
    *_routes("GET", READ, "/poster/{number}/extra/{position}", "/share.png"),
    *_routes("GET", READ, "/statistics", "/statistics.svg", "/statistics.png"),
    *_routes("GET", READ, "/statistics.bmp", "/statistics.wmf"),
    *_routes("GET", READ, "/statistics.csv", "/loans", "/loan-history", "/loan-history.tsv"),
    *_routes("GET", READ, "/reports", "/print", "/preferences", "/bugs", "/help", "/about"),
    *_routes("GET", READ, "/shortcuts"),
    *_routes("GET", READ, f"{_API}/openapi.json", f"{_API}/catalog", f"{_API}/stats"),
    *_routes("GET", READ, f"{_API}/movies", f"{_API}/movies/{{number}}"),
    *_routes("GET", READ, f"{_API}/movies/{{number}}/picture"),
    *_routes("GET", EDIT, "/manage", "/edit/new", "/edit/{number}", "/edit/{number}/extras"),
    *_routes("GET", EDIT, "/edit/{number}/play"),
    *_routes("GET", EDIT, "/edit/{number}/extras/{position}", "/edit/{number}/extra-values"),
    *_routes("GET", EDIT, *(f"/manage/{name}" for name in _BOTH)),
    *_routes("GET", EDIT, "/manage/media-files"),
    *_routes("GET", EDIT, "/manage/backup/report", "/manage/backup/download", "/manage/restore"),
    *_routes("GET", EDIT, _SCRIPTS, f"{_SCRIPTS}/versions", f"{_SCRIPTS}/edit"),
    *_routes("POST", OPEN, "/login"),
    *_routes("POST", SESSION, "/logout"),
    *_routes("POST", EDIT, "/revoke", "/about"),
    *_routes("POST", EDIT, "/edit/new", "/edit/{number}", "/edit/{number}/extras"),
    *_routes("POST", EDIT, "/edit/{number}/extras/{position}", "/edit/{number}/extra-values"),
    *_routes(
        "POST",
        EDIT,
        *(
            f"/edit/{{number}}/{name}"
            for name in ("checked", "out", "in", "number", "remove", "imdb")
        ),
    ),
    *_routes("POST", EDIT, "/edit/{number}/picture", "/edit/{number}/clear-picture"),
    *_routes("POST", EDIT, *(f"/manage/{name}" for name in _BOTH)),
    *_routes("POST", EDIT, "/manage/undo", "/manage/redo", "/manage/restore", "/manage/loans"),
    *_routes(
        "POST",
        EDIT,
        "/manage/restore/copy",
        "/manage/selection",
        "/manage/clipboard",
        "/manage/apply",
    ),
    *_routes(
        "POST",
        EDIT,
        *(
            f"{_SCRIPTS}/{name}"
            for name in (
                *("preview", "progress", "files", "defaults", "save", "update"),
                *("install", "back", "new"),
            )
        ),
    ),
    *_routes("GET", TOKEN, f"{_API}/backups", f"{_API}/duplicates", f"{_API}/export/{{format}}"),
    *_routes("POST", TOKEN, f"{_API}/movies", f"{_API}/movies/bulk", f"{_API}/import"),
    *_routes("POST", TOKEN, f"{_API}/import/apply", f"{_API}/backup"),
    *_routes("POST", TOKEN, f"{_API}/restore/{{name}}", f"{_API}/movies/{{number}}/picture"),
    *_routes("PUT", TOKEN, f"{_API}/movies/{{number}}"),
    *_routes("PATCH", TOKEN, f"{_API}/movies/{{number}}"),
    *_routes("DELETE", TOKEN, f"{_API}/movies/{{number}}", f"{_API}/movies/{{number}}/picture"),
)


def find_route(method: str, path: str) -> Route | None:
    return next((r for r in ROUTES if r.method == method and r.matches(path)), None)


def needs_editor(path: str) -> bool:
    """Tell whether only editors may learn that a page does not exist."""
    return path == "/manage" or path.startswith(("/manage/", "/edit/"))


# Requests of other websites


def _host_name(value: str) -> str:
    try:
        return (urlsplit(f"//{value}").hostname or "").rstrip(".").casefold()
    except ValueError:
        return ""


def is_local_name(host: str) -> bool:
    return host in {"localhost", "::1"} or re.fullmatch(r"127(\.[0-9]{1,3}){3}", host) is not None


def editor_lan_ip(value: str) -> str:
    """Only opt in to a single RFC 1918 address on the Docker host."""
    if not value:
        return ""
    address = IPv4Address(value)
    if not any(
        address in IPv4Network(block) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("AMC_LAN_IP must be a private IPv4 address.")
    return str(address)


def editor_host_allowed(host: str, lan_ip: str) -> bool:
    name = re.sub(r":[0-9]+$", "", host).lower()
    return name in {"127.0.0.1", "localhost", "[::1]"} or bool(lan_ip and name == lan_ip)


def rebound_host(headers: Message | Mapping[str, str], address: tuple[str, int]) -> bool:
    """Tell whether another website uses its own name to reach a server on this computer.

    A browser then sends that name with the port of this server. A proxy listens on another port.
    """
    host = headers.get("Host", "")
    name = _host_name(host)
    if not name or not is_local_name(address[0]) or is_local_name(name):
        return False
    try:
        port = urlsplit(f"//{host}").port or 80
    except ValueError:
        return True
    return port == address[1]


def foreign_form(headers: Message | Mapping[str, str]) -> bool:
    """Tell whether the browser says that another website sent a form."""
    site = headers.get("Sec-Fetch-Site")
    if site:
        return site not in {"same-origin", "none"}
    origin = headers.get("Origin")
    if not origin:
        return False
    try:
        name = urlsplit(origin).netloc.casefold()
    except ValueError:
        return True
    known = {headers.get(key, "").strip().casefold() for key in ("Host", "X-Forwarded-Host")}
    # The browser leaves out the standard port in both, but a proxy can add it.
    return re.sub(r":(80|443)$", "", name) not in {
        re.sub(r":(80|443)$", "", item) for item in known if item
    }


# Wrong secrets


@dataclass
class SignInLimit:
    """Slow down programs that guess secrets, without locking anyone out.

    Each address has its own count. After too many wrong secrets, its next attempts wait, and
    only a few can wait at the same time. A browser that has signed in before has a count of
    its own, so guesses from elsewhere never slow down its owner.
    """

    free: int = 10
    window: float = 300.0
    wait: float = 1.0
    waiting: int = 4
    _wrong: dict[str, list[float]] = field(default_factory=dict)
    _queue: dict[str, int] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def enter(self, who: str) -> bool:
        """Wait if needed. Return False when too many attempts are waiting already."""
        with self._lock:
            if len(self._recent(who)) < self.free:
                return True
            if self._queue.get(who, 0) >= self.waiting:
                return False
            self._queue[who] = self._queue.get(who, 0) + 1
        try:
            time.sleep(self.wait)
        finally:
            with self._lock:
                self._queue[who] -= 1
                if not self._queue[who]:
                    del self._queue[who]
        return True

    def wrong(self, who: str) -> None:
        with self._lock:
            known = [*self._recent(who), time.monotonic()][-self.free :]
            self._wrong.pop(who, None)
            while len(self._wrong) >= 1024:
                del self._wrong[next(iter(self._wrong))]
            self._wrong[who] = known

    def _recent(self, who: str) -> list[float]:
        start = time.monotonic() - self.window
        return [moment for moment in self._wrong.get(who, ()) if moment > start]


KNOWN_COOKIE = "amc_known"


def client_name(peer: str, forwarded: str) -> str:
    """Return the address that the count of wrong secrets uses.

    A proxy on this computer adds the address of the visitor at the end of the header.
    """
    last = forwarded.rpartition(",")[2].strip()
    return last[:64] if last and is_local_name(peer) else peer


def same(first: str, second: str) -> bool:
    """Compare two secret texts. The time does not depend on what they have in common."""
    return hmac.compare_digest(
        hashlib.sha256(first.encode("utf-8", "surrogateescape")).digest(),
        hashlib.sha256(second.encode("utf-8", "surrogateescape")).digest(),
    )
