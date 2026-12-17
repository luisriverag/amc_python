"""Read-only import adapters. Always return a separate preview catalog."""

from __future__ import annotations

import json
import re
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from xml.etree.ElementTree import ParseError

from defusedxml.ElementTree import fromstring

from .catalog import Catalog
from .model import Movie

LIMIT = 32 * 1024**2


def number(text: str | None) -> int | None:
    return int(text) if text and text.isdecimal() else None


def import_external(path: Path) -> Catalog:
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Import exceeds 32 MiB")
    try:
        root = fromstring(raw, forbid_dtd=True)
    except ParseError as error:
        raise ValueError("Invalid collection XML") from error
    movies = []
    if root.tag == "movie":
        movies.append(
            Movie(
                title=root.findtext("title", ""),
                original_title=root.findtext("originaltitle", ""),
                director=", ".join(n.text for n in root.findall("director") if n.text),
                actors=", ".join(n.text for n in root.findall("actor/name") if n.text),
                year=number(root.findtext("year")),
                length=number(root.findtext("runtime")),
                category=", ".join(n.text for n in root.findall("genre") if n.text),
                description=root.findtext("plot", ""),
                rating=float(root.findtext("rating") or 0) if root.findtext("rating") else None,
            )
        )
    elif root.findall("DVD"):
        for node in root.findall("DVD"):
            movies.append(
                Movie(
                    title=node.findtext("Title", ""),
                    original_title=node.findtext("OriginalTitle", ""),
                    year=number(node.findtext("ProductionYear")),
                    length=number(node.findtext("RunningTime")),
                    country=node.findtext("CountryOfOrigin", ""),
                    category=", ".join(n.text for n in node.findall("Genres/Genre") if n.text),
                    certification=node.findtext("Rating", ""),
                    description=node.findtext("Overview", ""),
                    media_label=node.findtext("UPC", ""),
                )
            )
    elif root.findall("item"):
        for node in root.findall("item"):
            props = node.attrib
            year = re.search(r"\b\d{4}\b", props.get("date", ""))
            movies.append(
                Movie(
                    title=props.get("title", ""),
                    original_title=props.get("original", ""),
                    director=props.get("director", ""),
                    country=props.get("country", ""),
                    year=int(year.group()) if year else None,
                    length=number(props.get("time")),
                    media_type=props.get("format", ""),
                    description=node.findtext("synopsis", ""),
                )
            )
    if not movies or any(not (movie.title or movie.original_title).strip() for movie in movies):
        raise ValueError(
            "Choose DVD Profiler XML, a GCstar movie file or a Kodi movie NFO with titles."
        )
    return Catalog(movies)


def jellyfin_movies(server: str, token: str, cancel=None) -> Catalog:
    url = urlsplit(server)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or not re.fullmatch("[a-zA-Z0-9._~-]+", token)
    ):
        raise ValueError("Choose an HTTPS server without credentials and supply a Jellyfin token.")
    movies: list[Movie] = []
    seen: set[str] = set()
    while len(movies) < 100000:
        if cancel and cancel.is_set():
            raise ValueError("Cancelled")
        query = urlencode(
            dict(
                IncludeItemTypes="Movie",
                Recursive="true",
                Fields="Overview,Genres,OriginalTitle",
                StartIndex=len(movies),
                Limit=250,
            )
        )
        conn = HTTPSConnection(url.hostname, url.port, timeout=12)
        try:
            conn.request(
                "GET",
                url.path.rstrip("/") + "/Items?" + query,
                headers={
                    "Authorization": f'MediaBrowser Client="AMC Python", Device="Desktop", DeviceId="amc-python", Version="1", Token="{token}"'
                },
            )
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"Jellyfin returned HTTP {response.status}")
            data = response.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise ValueError("Jellyfin page exceeds 32 MiB")
            page = json.loads(data)
            items = page["Items"]
            if not isinstance(items, list):
                raise ValueError("Invalid Jellyfin movie list")
            for item in items:
                key = item["Id"]
                if not isinstance(key, str) or not key or key in seen:
                    raise ValueError("Invalid or repeated Jellyfin ID")
                seen.add(key)
                movies.append(
                    Movie.from_dict(
                        dict(
                            title=item["Name"],
                            original_title=item.get("OriginalTitle") or "",
                            year=item.get("ProductionYear"),
                            description=item.get("Overview") or "",
                            category=", ".join(item.get("Genres") or []),
                            length=round(item["RunTimeTicks"] / 600000000)
                            if item.get("RunTimeTicks")
                            else None,
                            source="Jellyfin " + key,
                        )
                    )
                )
            if len(movies) >= page["TotalRecordCount"]:
                return Catalog(movies)
            if not items:
                raise ValueError("Incomplete Jellyfin result")
        except (HTTPException, KeyError, TypeError) as error:
            raise ValueError("Invalid Jellyfin response") from error
        finally:
            conn.close()
    raise ValueError("Jellyfin collection exceeds 100,000 movies")
