"""Read-only import adapters. Always return a separate preview catalog."""

from __future__ import annotations

import base64
import io
import json
import re
import socket
import ssl
import warnings
from collections.abc import Callable, Mapping
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from threading import Event, Thread
from time import monotonic
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from PIL import Image

from .catalog import Catalog
from .import_notes import Keeper
from .import_values import iso_date, names, no_date, person
from .import_xml import XML_LIMIT, Entry, foreign_catalog, missing_titles, read_document
from .media_tracks import Track, Tracks, language_name

LIMIT = XML_LIMIT
_MOVIE_LIMIT = 100_000
_PAGE = 250
# Seconds without any data, and seconds for one whole answer.
_SILENCE = 12
_ANSWER = 120
_PICTURE_BYTES = 16 * 1024**2
_ALL_PICTURES = 200 * 1024**2
_PICTURE_PIXELS = 50_000_000
_FIELDS = (
    "Overview,Genres,OriginalTitle,People,ProductionLocations,Studios,Taglines,Tags,"
    "ProviderIds,MediaStreams,Path,DateCreated,SortName"
)
_CREW = {
    "actor": "actors",
    "gueststar": "actors",
    "director": "director",
    "writer": "writer",
    "producer": "producer",
    "composer": "composer",
}


def import_external(path: Path, encoding: str = "") -> Catalog:
    """Read a DVD Profiler, GCstar or Kodi file."""
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError(f"Import exceeds {LIMIT // 1024**2} MiB")
    catalog = foreign_catalog(read_document(raw, encoding), path)
    if catalog is None:
        raise ValueError("Choose DVD Profiler XML, a GCstar movie file or a Kodi movie NFO.")
    return catalog


class _Server:
    """Send the key to one HTTPS server and to no other address."""

    def __init__(self, address: str, token: str, cancel: Event | None) -> None:
        try:
            url = urlsplit(address.strip())
            self.host, self.port = url.hostname or "", url.port
        except ValueError:
            raise ValueError("The address of the server is not valid.") from None
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or re.search(r"[^!-~]", url.path)
            or not re.fullmatch("[a-zA-Z0-9._~-]+", token)
        ):
            raise ValueError(
                "Choose an HTTPS server without credentials and supply a Jellyfin token."
            )
        self.path = url.path.rstrip("/")
        self.cancel = cancel
        self.headers = {
            "Authorization": 'MediaBrowser Client="AMC Python", Device="Desktop", '
            f'DeviceId="amc-python", Version="1", Token="{token}"'
        }

    def stop_if_cancelled(self) -> None:
        if self.cancel and self.cancel.is_set():
            raise ValueError("Cancelled")

    def get(self, path: str, limit: int) -> tuple[int, bytes]:
        """Return the status and the answer. Redirects are never followed."""
        self.stop_if_cancelled()
        conn = HTTPSConnection(self.host, self.port, timeout=_SILENCE)
        finished, late = Event(), Event()
        try:
            conn.request("GET", self.path + path, headers=self.headers)
            sock = getattr(conn, "sock", None)
            Thread(target=self._watch, args=(sock, finished, late), daemon=True).start()
            response = conn.getresponse()
            data = response.read(limit + 1) if response.status == 200 else b""
            self.stop_if_cancelled()
            if late.is_set():
                raise TimeoutError
            length = getattr(response, "length", None)
            if isinstance(length, int) and length > 0 and len(data) <= limit:
                raise ValueError("The answer of the server was cut off.")
            return response.status, data
        except ssl.SSLCertVerificationError as error:
            raise ValueError(
                "The certificate of the server is not trusted, so the key was not sent: "
                f"{error.verify_message}"
            ) from error
        except HTTPException as error:
            self.stop_if_cancelled()
            raise ValueError("Invalid Jellyfin response: the answer was cut off.") from error
        except OSError as error:
            self.stop_if_cancelled()
            if late.is_set() or isinstance(error, TimeoutError):
                raise ValueError("The server took too long to answer.") from error
            raise ValueError(f"The server could not be reached: {error}") from error
        finally:
            finished.set()
            conn.close()

    def _watch(self, sock: object, finished: Event, late: Event) -> None:
        """Close the connection after a cancel, or when an answer never ends."""
        end = monotonic() + _ANSWER
        while not finished.wait(0.2):
            if monotonic() > end:
                late.set()
            if late.is_set() or (self.cancel and self.cancel.is_set()):
                if isinstance(sock, socket.socket):
                    try:
                        # The method of an encrypted socket would disturb the reading thread.
                        socket.socket.shutdown(sock, socket.SHUT_RDWR)
                    except OSError:
                        pass
                return


def check_server(server: str, token: str) -> None:
    """Raise a ValueError for an address or key that cannot be used. Nothing is sent."""
    _Server(server, token, None)


def _status_error(status: int) -> ValueError:
    if status in {401, 403}:
        return ValueError(f"The server refused the API key (HTTP {status}).")
    if 300 <= status < 400:
        return ValueError(
            f"The server sent another address (HTTP {status}). The key was not sent there. "
            "Enter the final address of your server."
        )
    if status == 404:
        return ValueError("There is no Jellyfin server at this address (HTTP 404).")
    return ValueError(f"Jellyfin returned HTTP {status}")


def jellyfin_movies(
    server: str,
    token: str,
    cancel: Event | None = None,
    *,
    pictures: bool = False,
    progress: Callable[[int], object] | None = None,
) -> Catalog:
    """Read the movies of a Jellyfin library. *pictures* also gets the posters."""
    connection = _Server(server, token, cancel)
    keeper = Keeper()
    entries: list[tuple[Entry, str, bool]] = []
    seen: set[str] = set()
    expected: int | None = None
    while True:
        query = urlencode(
            dict(
                IncludeItemTypes="Movie",
                Recursive="true",
                Fields=_FIELDS,
                SortBy="SortName,Id",
                StartIndex=len(entries),
                Limit=_PAGE,
            )
        )
        status, data = connection.get("/Items?" + query, LIMIT)
        if status != 200:
            raise _status_error(status)
        if len(data) > LIMIT:
            raise ValueError(f"Jellyfin page exceeds {LIMIT // 1024**2} MiB")
        try:
            page = json.loads(data)
            items = page["Items"]
            if not isinstance(items, list):
                raise ValueError("Invalid Jellyfin movie list")
            total = page["TotalRecordCount"]
            if type(total) is not int or total < 0:
                raise ValueError("Invalid Jellyfin response")
            if total > _MOVIE_LIMIT:
                raise ValueError("Jellyfin collection exceeds 100,000 movies")
            if expected is not None and total != expected:
                raise ValueError("Incomplete Jellyfin result")
            if len(entries) + len(items) > total:
                raise ValueError("Invalid Jellyfin response")
            expected = total
            for item in items:
                key = item["Id"]
                # Match the import planner's whitespace and case handling for Source.
                identity = " ".join(key.split()).casefold() if isinstance(key, str) else ""
                if not identity or identity in seen:
                    raise ValueError("Invalid or repeated Jellyfin ID. Try again.")
                seen.add(identity)
                poster = bool((item.get("ImageTags") or {}).get("Primary"))
                entries.append((_entry(item, key, keeper), key, poster))
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
            raise ValueError(
                "Invalid Jellyfin response: the answer is incomplete or not from Jellyfin."
            ) from error
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("Invalid Jellyfin response") from error
        if progress:
            progress(len(entries))
        connection.stop_if_cancelled()
        if len(entries) == total:
            break
        if not items:
            raise ValueError("Incomplete Jellyfin result")
    if pictures:
        _posters(connection, entries, keeper, progress)
        connection.stop_if_cancelled()
    movies = [entry.movie() for entry, _, _ in entries]
    missing_titles(movies, keeper)
    catalog = Catalog(movies)
    catalog.notes = keeper.notes()
    return catalog


def _text(item: Mapping[str, Any], name: str) -> str:
    value = item.get(name)
    return "" if value is None or isinstance(value, (dict, list)) else str(value)


def _texts(item: Mapping[str, Any], name: str) -> list[str]:
    """Return a list of names. Jellyfin writes some as text and some as objects."""
    values = item.get(name) or []
    return [str(v.get("Name") or "") if isinstance(v, dict) else str(v) for v in values]


def _entry(item: Mapping[str, Any], key: str, keeper: Keeper) -> Entry:
    entry = Entry(keeper, None)
    entry.values["source"] = "Jellyfin " + key
    entry.text("title", _text(item, "Name"))
    entry.text("original_title", _text(item, "OriginalTitle"))
    entry.text("description", _text(item, "Overview"))
    entry.year(_text(item, "ProductionYear"))
    entry.text("category", names(_texts(item, "Genres")))
    entry.text("country", names(_texts(item, "ProductionLocations")))
    entry.text("certification", _text(item, "OfficialRating"))
    entry.text("file_path", _text(item, "Path"))
    entry.rating("rating", "Rating", _text(item, "CommunityRating"))
    entry.date("date", "Date added", _text(item, "DateCreated"))
    if ticks := item.get("RunTimeTicks"):
        entry.values["length"] = max(1, round(ticks / 600_000_000))
    crew: dict[str, list[str]] = {}
    for one in item.get("People") or []:
        kind, name = _text(one, "Type"), _text(one, "Name")
        field = _CREW.get(kind.casefold(), "")
        shown = person(name, _text(one, "Role")) if field in {"", "actors"} else name
        crew.setdefault(field or kind or "People", []).append(shown)
    for field, found in crew.items():
        if field in _CREW.values():
            entry.text(field, names(found))
        else:
            entry.keep(field, names(found))
    _streams(entry, item.get("MediaStreams") or [])
    providers = {str(k): str(v) for k, v in (item.get("ProviderIds") or {}).items() if v}
    imdb = next((v for k, v in providers.items() if k.casefold() == "imdb"), "")
    if re.fullmatch(r"tt\d{5,10}", imdb):
        entry.text("url", f"https://www.imdb.com/title/{imdb}/")
    entry.keep("Identifiers", names(f"{k} {v}" for k, v in providers.items()))
    played = item.get("UserData") or {}
    if day := _text(played, "LastPlayedDate"):
        entry.date("date_watched", "Last played", day)
    entry.flag("Seen", _text(played, "Played"))
    entry.flag("Favorite", _text(played, "IsFavorite"))
    entry.keep("Studio", names(_texts(item, "Studios")))
    entry.keep("Tagline", "\n".join(_texts(item, "Taglines")))
    entry.keep("Tags", names(_texts(item, "Tags")))
    if not no_date(released := _text(item, "PremiereDate")):
        entry.keep("Release date", iso_date(released) or released)
    entry.keep("Critic rating", _text(item, "CriticRating"))
    return entry


def _streams(entry: Entry, streams: list[Mapping[str, Any]]) -> None:
    kinds = {"Audio": "audio", "Subtitle": "subtitles"}
    found = []
    for item in streams:
        if kind := kinds.get(_text(item, "Type")):
            channels = item.get("Channels")
            found.append(
                Track(
                    kind,
                    _text(item, "Codec").upper(),
                    language_name(_text(item, "Language")),
                    channels if type(channels) is int else 0,
                )
            )
        elif _text(item, "Type") == "Video":
            entry.text("video_format", _text(item, "Codec").upper())
            if item.get("Width") and item.get("Height"):
                entry.text("resolution", f"{item['Width']}x{item['Height']}")
    tracks = Tracks(tuple(found))
    entry.text("languages", tracks.languages("audio"))
    entry.text("subtitles", tracks.languages("subtitles"))
    entry.text("audio_format", tracks.audio)


def _posters(
    connection: _Server,
    entries: list[tuple[Entry, str, bool]],
    keeper: Keeper,
    progress: Callable[[int], object] | None,
) -> None:
    """Store the posters. One that cannot be used is reported and stops nothing."""
    total = failures = 0
    for index, (entry, key, poster) in enumerate(entries, 1):
        connection.stop_if_cancelled()
        if not poster:
            continue
        remaining = _ALL_PICTURES - total
        if remaining <= 0:
            keeper.left_out["Pictures beyond 200 MiB"] += 1
            continue
        path = f"/Items/{quote(key, safe='')}/Images/Primary?maxWidth=800&quality=90"
        try:
            status, data = connection.get(path, min(_PICTURE_BYTES, remaining))
        except ValueError:
            connection.stop_if_cancelled()
            failures += 1
            if failures > 3:
                raise
            status, data = 0, b""
        if len(data) > remaining:
            keeper.left_out["Pictures beyond 200 MiB"] += 1
            continue
        suffix = _picture_type(data) if status == 200 and len(data) <= _PICTURE_BYTES else ""
        if not suffix:
            keeper.left_out["Pictures that could not be read"] += 1
            continue
        total += len(data)
        entry.values["picture"] = f"poster.{suffix}"
        entry.extras["native_picture_base64"] = base64.b64encode(data).decode("ascii")
        if progress:
            progress(index)


def _picture_type(data: bytes) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "GIF", "BMP")) as image:
                if image.width * image.height > _PICTURE_PIXELS:
                    return ""
                kind = (image.format or "").lower()
                image.verify()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, Warning):
        return ""
    return "jpg" if kind == "jpeg" else kind
