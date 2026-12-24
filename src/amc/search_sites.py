"""Addresses that look up a movie on a website, with field tags such as [Year]."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

from .advanced_search import field_tag, search_fields
from .custom_fields import editable_custom_fields
from .model import Movie

SITE_LIMIT = 50
_NAME_LIMIT = 80
_ADDRESS_LIMIT = 2000
_VALUE_LIMIT = 200
_FILE_LIMIT = 1024 * 1024
_TAG = re.compile(r"%s|\[([^\[\]]+)\]")


@dataclass(frozen=True, slots=True)
class SearchSite:
    """A named address. A name that starts with a dash is a separator line in the menu."""

    name: str
    address: str = ""

    @property
    def separator(self) -> bool:
        return self.name.startswith("-")


DEFAULT_SITES = (
    SearchSite("IMDb", "https://www.imdb.com/find/?s=tt&q=%s"),
    SearchSite("TMDB", "https://www.themoviedb.org/search?query=%s"),
    SearchSite("AlloCiné", "https://www.allocine.fr/rechercher/?q=%s"),
    SearchSite("FilmAffinity", "https://www.filmaffinity.com/en/search.php?stext=%s"),
    SearchSite("-"),
    SearchSite("Wikipedia", "https://en.wikipedia.org/w/index.php?search=%s+[Year]+film"),
    SearchSite("DuckDuckGo", "https://duckduckgo.com/?q=%s+[Year]+[Director]"),
)


def check_site(site: SearchSite) -> SearchSite:
    """Return a tidy copy. Raise ValueError for a site that cannot be used."""
    name, address = site.name.strip(), site.address.strip()
    if not name or len(name) > _NAME_LIMIT or not name.isprintable():
        raise ValueError(f"Enter a name of 1 to {_NAME_LIMIT} characters.")
    if name.startswith("-"):
        return SearchSite(name)
    if len(address) > _ADDRESS_LIMIT or not address.isprintable() or re.search(r"[\s\\]", address):
        raise ValueError(f"{name}: the address is too long or has spaces or backslashes.")
    # Fields belong in the path or the query. A movie must not choose the website.
    host = re.match(r"https?://([^/?#]*)", address, re.IGNORECASE)
    if host is None:
        raise ValueError(f"{name}: the address must start with http:// or https://.")
    if not re.fullmatch(r"[\w.-]+(:\d{1,5})?|\[[0-9A-Fa-f:.]+\](:\d{1,5})?", host[1]):
        raise ValueError(f"{name}: write the website name without fields or a user name.")
    try:
        parts = urlsplit(address[: host.end()])
        valid = bool(parts.hostname) and (parts.port or 1) > 0
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(f"{name}: this is not a valid address.")
    return SearchSite(name, address)


def check_sites(sites: Iterable[SearchSite]) -> tuple[SearchSite, ...]:
    """Check a whole list. Names must differ. Separators can repeat."""
    found = tuple(check_site(site) for site in sites)
    if len(found) > SITE_LIMIT:
        raise ValueError(f"Keep up to {SITE_LIMIT} search addresses.")
    names = [site.name.casefold() for site in found if not site.separator]
    if len(names) != len(set(names)):
        raise ValueError("Give each search address a different name.")
    return found


def _site(record: object) -> SearchSite:
    if isinstance(record, dict):
        name, address = record.get("name"), record.get("address", "")
        if isinstance(name, str) and isinstance(address, str):
            return SearchSite(name, address)
    raise ValueError("Each search address needs a name and an address.")


def site_records(sites: Iterable[SearchSite]) -> list[dict[str, str]]:
    return [asdict(site) for site in sites]


def stored_sites(records: object) -> tuple[SearchSite, ...]:
    """Read saved preferences. Leave out damaged sites. Use the defaults without a list."""
    if not isinstance(records, list):
        return DEFAULT_SITES
    found: dict[str, SearchSite] = {}
    for index, record in enumerate(records[:SITE_LIMIT]):
        try:
            site = check_site(_site(record))
        except ValueError:
            continue
        found.setdefault(f"-{index}" if site.separator else site.name.casefold(), site)
    return tuple(found.values())


def read_sites(path: Path) -> tuple[SearchSite, ...]:
    """Read a JSON list of sites, or the list inside a desktop preferences file."""
    if path.stat().st_size > _FILE_LIMIT:
        raise ValueError("The file with search addresses is too large.")
    document = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(document, dict) and "search_sites" in document:
        document = document["search_sites"]
    if not isinstance(document, list):
        raise ValueError("The file has no list of search addresses.")
    return check_sites(_site(record) for record in document)


def _values(movie: Movie, metadata: Mapping[str, object]) -> dict[str, str]:
    values: dict[str, object] = {
        item.tag.casefold(): item.value for item in editable_custom_fields(movie, dict(metadata))
    }
    for name in Movie.__dataclass_fields__:
        if name != "extras":
            values[field_tag(name).casefold()] = getattr(movie, name)
    values["formattedtitle"] = movie.title or movie.translated_title or movie.original_title
    return {
        key: " ".join(("" if value is None else str(value)).split())[:_VALUE_LIMIT].strip()
        for key, value in values.items()
    }


def fill_address(site: SearchSite, movie: Movie, metadata: Mapping[str, object]) -> str:
    """Return the address for a movie. ``%s`` is its title. Unknown fields are left empty."""
    values = _values(movie, metadata)
    title = values["originaltitle"] or values["formattedtitle"]

    def fill(match: re.Match[str]) -> str:
        tag = match[1]
        text = title if tag is None else values.get(tag.strip().casefold(), "")
        return quote(text, safe="", errors="replace")

    address = check_site(site).address
    start = address.index("://") + 3
    end = next((i for i in range(start, len(address)) if address[i] in "/?#"), len(address))
    return address[:end] + _TAG.sub(fill, address[end:])


def tag_choices(metadata: dict[str, object]) -> list[tuple[str, str]]:
    """Return the name and tag of each field that an address can use."""
    return [
        ("Original title, or the title", "%s"),
        ("Displayed title", "[FormattedTitle]"),
        *search_fields(metadata),
    ]


def search_links(
    sites: Iterable[SearchSite], movie: Movie, metadata: dict[str, object]
) -> list[tuple[str, str]]:
    """Return the name and address of each site, ready to open."""
    return [
        (site.name, fill_address(site, movie, metadata)) for site in sites if not site.separator
    ]
