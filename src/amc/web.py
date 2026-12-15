"""Read-only web catalog aligned with the desktop table/details/poster UX."""

from __future__ import annotations

import argparse
import base64
import binascii
import html
import io
import json
from collections import Counter
from dataclasses import fields
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from typing import cast
from urllib.parse import parse_qs, urlencode, urlparse

from PIL import Image, UnidentifiedImageError

from .application import CatalogService
from .catalog import SEARCH_FIELDS, Catalog
from .model import Movie
from .presentation import VIEW_FILTERS, filter_movies, poster_source
from .web_schema import openapi_document

HOST = "0.0.0.0"
PORT = 6910
MAX_POSTER_BYTES = 25 * 1024 * 1024
MAX_POSTER_PIXELS = 40_000_000
PAGE_SIZES = {25, 50, 100, 250}
SORT_FIELDS = {"number", "title", "year", "director", "checked", "borrower"}
QUERY_LIMIT = 500
HISTORY_PAGE_SIZE = 100
CATALOG_QUERY_KEYS = (
    "q",
    "field",
    "whole_field",
    "reverse",
    "view",
    "sort",
    "desc",
    "page",
    "size",
    "layout",
)
MOVIE_LIST_FIELDS = tuple(field.name for field in fields(Movie) if field.name != "extras")


class CatalogWebState:
    """Reload a changed catalog safely while retaining the last valid snapshot."""

    def __init__(self, path: Path) -> None:
        self.service = CatalogService(path)
        self._version = self._file_version()
        self._lock = RLock()
        self.reload_error: str | None = None

    def current(self) -> CatalogService:
        with self._lock:
            version = self._file_version()
            if version != self._version:
                try:
                    self.service.reload()
                except (OSError, TypeError, ValueError) as error:
                    self.reload_error = str(error)
                else:
                    self._version = version
                    self.reload_error = None
            return self.service

    def _file_version(self) -> tuple[int, int, int, int] | None:
        try:
            stat = self.service.path.stat()
            return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
        except FileNotFoundError:
            return None


def _ordered_movies(
    catalog: Catalog,
    *,
    query: str,
    view: str,
    sort: str,
    descending: bool,
    field: str | None,
    whole_field: bool,
    reverse: bool,
) -> list[Movie]:
    movies = catalog.search(query, field=field, whole_field=whole_field, reverse=reverse)
    movies = filter_movies(movies, view)
    if sort not in SORT_FIELDS:
        raise ValueError(f"unknown web sort field: {sort}")
    if sort == "title":

        def key(movie: Movie) -> str | int | bool:
            return movie.display_title().casefold()
    else:

        def key(movie: Movie) -> str | int | bool:
            return getattr(movie, sort)

    present = [movie for movie in movies if key(movie) is not None]
    missing = [movie for movie in movies if key(movie) is None]
    return sorted(present, key=key, reverse=descending) + missing


def _reload_notice(error: str | None) -> str:
    if error is None:
        return ""
    return (
        "<p class='warning' role='alert'>Catalog reload failed; showing the last valid snapshot: "
        f"{html.escape(error)}</p>"
    )


def render_catalog(
    service: CatalogService,
    *,
    query: str = "",
    field: str | None = None,
    whole_field: bool = False,
    reverse: bool = False,
    view: str = "All",
    sort: str = "number",
    descending: bool = False,
    reload_error: str | None = None,
    page: int = 1,
    page_size: int = 100,
    layout: str = "Table",
) -> str:
    """Render the searchable table and selected-movie links as escaped HTML."""
    movies = _ordered_movies(
        service.catalog,
        query=query,
        view=view,
        sort=sort,
        descending=descending,
        field=field,
        whole_field=whole_field,
        reverse=reverse,
    )
    if page < 1:
        raise ValueError("web page must be positive")
    if page_size not in PAGE_SIZES:
        raise ValueError("unsupported web page size")
    if layout not in {"Table", "Posters"}:
        raise ValueError("unknown web layout")
    total_results = len(movies)
    total_pages = max(1, (total_results + page_size - 1) // page_size)
    if page > total_pages:
        page = total_pages
    start = (page - 1) * page_size
    movies = movies[start : start + page_size]
    catalog_state = {
        "q": query,
        **({"field": field} if field is not None else {}),
        **({"whole_field": 1} if whole_field else {}),
        **({"reverse": 1} if reverse else {}),
        "view": view,
        "sort": sort,
        "desc": int(descending),
        "page": page,
        "size": page_size,
        "layout": layout,
    }
    detail_query = html.escape(urlencode(catalog_state), quote=True)

    def page_link(target: int, label: str) -> str:
        params = urlencode({**catalog_state, "page": target})
        return f"<a href='/?{html.escape(params, quote=True)}'>{label}</a>"

    def heading(field: str, label: str) -> str:
        reverse = sort == field and not descending
        params = urlencode({**catalog_state, "sort": field, "desc": int(reverse), "page": 1})
        marker = " ▼" if sort == field and descending else " ▲" if sort == field else ""
        return f"<th scope='col'><a href='/?{html.escape(params, quote=True)}'>{label}{marker}</a></th>"

    rows = "".join(
        "<tr><td class='poster-cell'>{poster}</td><td>{number}</td>"
        "<td><a href='/movie/{number}?{query}'>{title}</a></td>"
        "<td>{year}</td><td>{director}</td></tr>".format(
            poster=(
                f"<img class='poster-thumb' src='/poster/{movie.number}' alt='' loading='lazy'>"
                if poster_source(movie, service.path)
                else "<span class='poster-placeholder' aria-hidden='true'>—</span>"
            ),
            number=movie.number,
            query=detail_query,
            title=html.escape(movie.display_title()),
            year=movie.year or "",
            director=html.escape(movie.director),
        )
        for movie in movies
    )
    cards = "".join(
        "<article class='card'><a href='/movie/{number}?{query}'>"
        "<div class='cover'>{poster}</div><h2>{title}</h2></a>"
        "<p>{year}{separator}{director}</p><p>{status}</p></article>".format(
            number=movie.number,
            query=detail_query,
            poster=(
                f"<img src='/poster/{movie.number}' alt='' loading='lazy'>"
                if poster_source(movie, service.path)
                else "<span aria-hidden='true'>No poster</span>"
            ),
            title=html.escape(movie.display_title()),
            year=movie.year or "",
            separator=" · " if movie.year and movie.director else "",
            director=html.escape(movie.director),
            status=(f"Loaned to {html.escape(movie.borrower)}" if movie.borrower else "Available"),
        )
        for movie in movies
    )
    options = "".join(
        f"<option{' selected' if item == view else ''}>{item}</option>" for item in VIEW_FILTERS
    )
    sizes = "".join(
        f"<option{' selected' if item == page_size else ''}>{item}</option>"
        for item in (25, 50, 100, 250)
    )
    layouts = "".join(
        f"<option{' selected' if item == layout else ''}>{item}</option>"
        for item in ("Table", "Posters")
    )
    previous = page_link(page - 1, "← Previous") if page > 1 else ""
    following = page_link(page + 1, "Next →") if page < total_pages else ""
    searchable = dict(SEARCH_FIELDS)
    if field is not None and field not in searchable.values():
        searchable[field.replace("_", " ").capitalize()] = field
    field_options = "".join(
        f"<option value='{html.escape(key or '', quote=True)}'{' selected' if key == field else ''}>"
        f"{html.escape(label)}</option>"
        for label, key in searchable.items()
    )
    body = f"""
<header><h1>AMC Python</h1><p>{html.escape(service.path.name)}</p><nav class='catalog-links' aria-label='Catalog views'><a href='/statistics?{detail_query}'>Statistics</a><a href='/loan-history?{detail_query}'>Loan history</a></nav></header>
<main><form><label>Search <input name='q' maxlength='{QUERY_LIMIT}' value='{html.escape(query, quote=True)}'></label>
<label>Search in <select name='field'>{field_options}</select></label>
<label><input type='checkbox' name='whole_field' value='1'{" checked" if whole_field else ""}> Whole field only</label>
<label><input type='checkbox' name='reverse' value='1'{" checked" if reverse else ""}> Exclude matches</label>
<label>View <select name='view'>{options}</select></label><label>Layout <select name='layout'>{layouts}</select></label><label>Rows <select name='size'>{sizes}</select></label><input type='hidden' name='sort' value='{html.escape(sort, quote=True)}'><input type='hidden' name='desc' value='{int(descending)}'><button>Apply</button></form>
{_reload_notice(reload_error)}
<p role='status'>Showing {start + 1 if total_results else 0}–{start + len(movies)} of {total_results} matching movie(s); {len(service.catalog)} total</p>
{f"<div class='table-scroll'><table><caption class='sr-only'>Movie catalog</caption><thead><tr><th scope='col'>Poster</th>{heading('number', '#')}{heading('title', 'Title')}{heading('year', 'Year')}{heading('director', 'Director')}</tr></thead><tbody>{rows}</tbody></table></div>" if layout == "Table" else f"<section class='poster-grid' aria-label='Movie posters'>{cards}</section>"}<nav aria-label='Catalog pages'>{previous}<span>Page {page} of {total_pages}</span>{following}</nav></main>"""
    return _page("Catalog", body)


def _catalog_query_values(query_string: str) -> dict[str, str]:
    params = parse_qs(query_string, keep_blank_values=True)
    return {key: params[key][0] for key in CATALOG_QUERY_KEYS if key in params}


def _catalog_back_link(query_string: str) -> str:
    query = urlencode(_catalog_query_values(query_string))
    return f"/?{html.escape(query, quote=True)}" if query else "/"


def render_movie(service: CatalogService, movie: Movie, *, catalog_query: str = "") -> str:
    """Render one movie using the desktop details/poster vocabulary."""
    back = _catalog_back_link(catalog_query)
    fields = (
        ("Number", movie.number),
        ("Original title", movie.original_title),
        ("Translated title", movie.translated_title),
        ("Director", movie.director),
        ("Producer", movie.producer),
        ("Country", movie.country),
        ("Category", movie.category),
        ("Year", movie.year),
        ("Length", movie.length),
        ("Rating", movie.rating),
        ("Date", movie.date),
        ("Borrower", movie.borrower),
        ("Media label", movie.media_label),
        ("Media type", movie.media_type),
        ("Media count", movie.media_count),
        ("Source", movie.source),
        ("Languages", movie.languages),
        ("Subtitles", movie.subtitles),
        ("Video format", movie.video_format),
        ("Video bitrate", movie.video_bitrate),
        ("Audio format", movie.audio_format),
        ("Audio bitrate", movie.audio_bitrate),
        ("Resolution", movie.resolution),
        ("Framerate", movie.framerate),
        ("File size", movie.file_size),
        ("User rating", movie.user_rating),
        ("Color tag", movie.color_tag),
        ("File path", movie.file_path or movie.extras.get("native_file_path", "")),
        ("Actors", movie.actors),
        ("Description", movie.description),
        ("Comments", movie.comments),
    )
    details = "".join(
        f"<dt>{html.escape(label)}</dt><dd>{html.escape(str(value))}</dd>"
        for label, value in fields
        if value
    )
    poster = poster_source(movie, service.path)
    image = (
        f"<img src='/poster/{movie.number}' alt='Poster for {html.escape(movie.display_title(), quote=True)}'>"
        if poster
        else "<p>No poster assigned</p>"
    )
    link = ""
    parsed = urlparse(movie.url.strip())
    if parsed.scheme.casefold() in {"http", "https"} and parsed.netloc:
        safe_url = html.escape(movie.url.strip(), quote=True)
        link = f"<p><a href='{safe_url}' rel='noopener noreferrer'>Open movie URL</a></p>"
    return _page(
        movie.display_title(),
        f"<header><a href='{back}'>← Catalog</a><h1>{html.escape(movie.display_title())}</h1></header><main class='details'>{image}<section><dl>{details}</dl>{link}</section></main>",
    )


def poster_response(service: CatalogService, movie: Movie) -> tuple[bytes, str]:
    """Return a verified, bounded poster payload and its detected MIME type."""
    embedded = movie.extras.get("native_picture_base64")
    if isinstance(embedded, str) and len(embedded) > ((MAX_POSTER_BYTES + 2) // 3) * 4:
        raise ValueError("poster exceeds the web size limit")
    source = poster_source(movie, service.path)
    if source is None:
        raise FileNotFoundError("movie has no readable poster")

    kind, value = source
    if kind == "data":
        try:
            data = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("poster contains invalid base64 data") from error
    else:
        path = Path(value)
        if path.stat().st_size > MAX_POSTER_BYTES:
            raise ValueError("poster exceeds the web size limit")
        data = path.read_bytes()

    if len(data) > MAX_POSTER_BYTES:
        raise ValueError("poster exceeds the web size limit")
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > MAX_POSTER_PIXELS:
                raise ValueError("poster exceeds the web pixel limit")
            content_type = Image.MIME.get(image.format or "")
            image.verify()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise ValueError("poster is not a supported image") from error
    if content_type is None:
        raise ValueError("poster image type is unknown")
    return data, content_type


def _catalog_summary(catalog: Catalog) -> dict[str, object]:
    metadata = catalog.metadata
    native = metadata.get("native")
    xml = metadata.get("amc_xml")
    properties = {
        **(native if isinstance(native, dict) else {}),
        **(xml if isinstance(xml, dict) else {}),
        **metadata,
    }
    fields = properties.get("custom_fields", [])
    owner = properties.get("owner")
    description = properties.get("description")
    return {
        "movie_count": len(catalog),
        "owner": owner if isinstance(owner, str) else "",
        "description": description if isinstance(description, str) else "",
        "custom_fields": [field for field in fields if isinstance(field, dict)]
        if isinstance(fields, list)
        else [],
    }


def _catalog_statistics(catalog: Catalog) -> dict[str, object]:
    result: dict[str, object] = dict(catalog.statistics())
    for label, field in (
        ("top_directors", "director"),
        ("top_genres", "category"),
        ("top_countries", "country"),
    ):
        counts = Counter(getattr(movie, field).strip() for movie in catalog)
        counts.pop("", None)
        result[label] = [
            {"name": name, "count": count}
            for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:10]
        ]
    ratings = Counter(movie.rating for movie in catalog if movie.rating is not None)
    result["rating_distribution"] = [
        {"rating": rating, "count": count} for rating, count in sorted(ratings.items())
    ]
    return result


def render_statistics(
    catalog: Catalog, *, catalog_query: str = "", reload_error: str | None = None
) -> str:
    """Render the same whole-catalog aggregates as the statistics API."""
    stats = _catalog_statistics(catalog)
    labels = (
        ("Movies", "movies"),
        ("Checked", "checked"),
        ("Total minutes", "total_length"),
        ("Average rating", "average_rating"),
        ("Earliest year", "earliest_year"),
        ("Latest year", "latest_year"),
    )
    average = stats["average_rating"]
    if isinstance(average, float):
        stats["average_rating"] = f"{average:.2f}"
    summary = "".join(
        f"<div><dt>{label}</dt><dd>{stats[key] if stats[key] is not None else '—'}</dd></div>"
        for label, key in labels
    )
    sections = []
    for label, key, column in (
        ("Top directors", "top_directors", "name"),
        ("Top categories", "top_genres", "name"),
        ("Top countries", "top_countries", "name"),
        ("Rating distribution", "rating_distribution", "rating"),
    ):
        data = cast(list[dict[str, object]], stats[key])
        rows = "".join(
            f"<tr><th scope='row'>{html.escape(str(row[column]))}</th><td>{row['count']}</td></tr>"
            for row in data
        )
        table = (
            f"<table><caption class='sr-only'>{label}</caption>"
            f"<thead><tr><th scope='col'>{column.title()}</th><th scope='col'>Movies</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            if rows
            else "<p>No data</p>"
        )
        sections.append(f"<section><h2>{label}</h2>{table}</section>")
    return _page(
        "Statistics",
        f"<header><h1>Catalog statistics</h1><a href='{_catalog_back_link(catalog_query)}'>"
        f"Back to catalog</a></header><main>{_reload_notice(reload_error)}"
        f"<dl class='stat-summary'>{summary}</dl>"
        f"<div class='stat-tables'>{''.join(sections)}</div></main>",
    )


def render_loan_history(
    service: CatalogService,
    *,
    catalog_query: str = "",
    page: int = 1,
    reload_error: str | None = None,
) -> str:
    """Render a bounded, newest-first page of retained loan events."""
    if page < 1:
        raise ValueError("history page must be positive")
    events = service.loan_history()
    total_pages = max(1, (len(events) + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
    page = min(page, total_pages)
    start = (page - 1) * HISTORY_PAGE_SIZE
    visible = events[max(0, len(events) - start - HISTORY_PAGE_SIZE) : len(events) - start]
    query_values = _catalog_query_values(catalog_query)

    def history_link(target: int, label: str) -> str:
        query = urlencode({**query_values, "history_page": target})
        return f"<a href='/loan-history?{html.escape(query, quote=True)}'>{label}</a>"

    rows = []
    for event in reversed(visible):
        cells = (
            event.timestamp,
            "Checked out" if event.action == "out" else "Checked in",
            str(event.movie_number),
            event.title,
            event.borrower,
        )
        rows.append("<tr>" + "".join(f"<td>{html.escape(value)}</td>" for value in cells) + "</tr>")
    content = "<p>No loan history has been recorded.</p>"
    if rows:
        headings = "".join(
            f"<th scope='col'>{label}</th>"
            for label in ("Date and time", "Action", "Movie #", "Movie", "Borrower")
        )
        previous = history_link(page - 1, "← Previous") if page > 1 else ""
        following = history_link(page + 1, "Next →") if page < total_pages else ""
        content = (
            f"<p>Showing {start + 1}–{start + len(visible)} of {len(events)} events</p>"
            "<div class='table-scroll'><table><caption class='sr-only'>Loan history</caption>"
            f"<thead><tr>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
            f"<nav aria-label='Loan history pages'>{previous}<span>Page {page} of {total_pages}</span>"
            f"{following}</nav>"
        )
    return _page(
        "Loan history",
        f"<header><h1>Loan history</h1><a href='{_catalog_back_link(catalog_query)}'>"
        "Back to catalog</a></header><main>"
        f"{_reload_notice(reload_error)}<p><a href='/loan-history.tsv'>Download TSV</a></p>{content}</main>",
    )


def _search_options(params: dict[str, list[str]]) -> tuple[str | None, bool, bool]:
    field = params.get("field", [""])[0] or None
    whole_field = params.get("whole_field", ["0"])[0]
    reverse = params.get("reverse", ["0"])[0]
    if whole_field not in {"0", "1"} or reverse not in {"0", "1"}:
        raise ValueError("whole_field and reverse must be 0 or 1")
    return field, whole_field == "1", reverse == "1"


def _movie_list(catalog: Catalog, query_string: str) -> dict[str, object]:
    params = parse_qs(query_string, keep_blank_values=True)
    query = params.get("q", [""])[0]
    page = int(params.get("page", ["1"])[0])
    size = int(params.get("size", ["100"])[0])
    direction = params.get("desc", ["0"])[0]
    field, whole_field, reverse = _search_options(params)
    if (
        len(query) > QUERY_LIMIT
        or page < 1
        or size not in PAGE_SIZES
        or direction not in {"0", "1"}
    ):
        raise ValueError("invalid search, pagination or sort direction")
    movies = _ordered_movies(
        catalog,
        query=query,
        view=params.get("view", ["All"])[0],
        sort=params.get("sort", ["number"])[0],
        descending=direction == "1",
        field=field,
        whole_field=whole_field,
        reverse=reverse,
    )
    start = (page - 1) * size
    return {
        "page": page,
        "size": size,
        "total": len(movies),
        "movies": [
            {field: getattr(movie, field) for field in MOVIE_LIST_FIELDS}
            for movie in movies[start : start + size]
        ],
    }


def _movie_detail(movie: Movie) -> dict[str, object]:
    data = movie.to_dict()
    extras = data["extras"]
    embedded = bool(extras.pop("native_picture_base64", None))
    records = extras.get("native_supplementary_records")
    if isinstance(records, list):
        for record in records:
            if isinstance(record, dict):
                record.pop("picture_base64", None)
    data["picture_info"] = {
        "embedded": embedded,
        "url": f"/api/v1/movies/{movie.number}/picture" if embedded or movie.picture else None,
    }
    return data


def _page(title: str, body: str) -> str:
    return f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>{html.escape(title)} — AMC Python</title><style>
:root{{--accent:#234f78;--line:#c8d2dc;--paper:#fff;--bg:#edf1f5}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);font:16px system-ui;color:#17212b}}header,main{{max-width:1100px;margin:auto;padding:1rem}}header{{background:var(--accent);color:white}}header a{{color:white}}form{{display:flex;gap:1rem;align-items:end;flex-wrap:wrap}}input,select,button{{font:inherit;padding:.5rem}}.warning{{padding:.75rem;border-left:5px solid #a33;background:#fff0f0}}.table-scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;background:var(--paper)}}th,td{{padding:.65rem;border:1px solid var(--line);text-align:left}}th{{background:#dce6ef}}th a{{color:#17212b}}tbody tr:hover{{background:#f4f8fb}}.poster-cell{{width:76px;text-align:center;padding:.3rem}}.poster-thumb{{display:block;width:56px;height:78px;object-fit:cover;margin:auto;background:#dce6ef}}.poster-placeholder{{display:grid;place-items:center;width:56px;height:78px;margin:auto;background:#e7edf2;color:#687783}}nav{{display:flex;justify-content:center;align-items:center;gap:1.5rem;padding:1rem}}.poster-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:1rem}}.card{{background:white;border:1px solid var(--line);padding:.75rem}}.card a{{color:inherit;text-decoration:none}}.card h2{{font-size:1.05rem;margin:.65rem 0}}.card p{{margin:.35rem 0;color:#45515d}}.cover{{height:250px;display:grid;place-items:center;background:#dce6ef;color:#586875}}.cover img{{width:100%;height:100%;object-fit:contain}}.details{{display:grid;grid-template-columns:minmax(220px,320px) 1fr;gap:2rem;background:white}}.details img{{max-width:100%;max-height:420px}}dt{{font-weight:700;margin-top:.8rem}}dd{{margin:.2rem 0;overflow-wrap:anywhere;white-space:pre-wrap}}.sr-only{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}}a:focus-visible,input:focus-visible,select:focus-visible,button:focus-visible{{outline:3px solid #f5b942;outline-offset:2px}}@media(max-width:650px){{.details{{grid-template-columns:1fr}}table{{font-size:.85rem}}}}
.catalog-links{{justify-content:flex-start;padding:0}}.stat-summary,.stat-tables{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:1rem}}.stat-summary{{margin:0 0 1rem}}.stat-summary div,.stat-tables section{{background:var(--paper);border:1px solid var(--line);padding:1rem}}.stat-summary dt,.stat-tables h2{{margin:0 0 .5rem}}.stat-summary dd{{font-size:1.75rem;font-weight:650}}
</style></head><body>{body}</body></html>"""


def handler_for(state: CatalogWebState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            service = state.current()
            try:
                if parsed.path == "/api/v1/openapi.json":
                    self._json(
                        openapi_document(
                            views=VIEW_FILTERS,
                            sort_fields=SORT_FIELDS,
                            page_sizes=PAGE_SIZES,
                            query_limit=QUERY_LIMIT,
                        )
                    )
                elif parsed.path == "/api/v1/catalog":
                    self._json(_catalog_summary(service.catalog))
                elif parsed.path == "/api/v1/stats":
                    self._json(_catalog_statistics(service.catalog))
                elif parsed.path == "/api/v1/movies":
                    try:
                        payload = _movie_list(service.catalog, parsed.query)
                    except ValueError as error:
                        self._json({"error": str(error)}, status=400)
                    else:
                        self._json(payload)
                elif parsed.path.startswith("/api/v1/movies/"):
                    number, separator, resource = parsed.path.removeprefix(
                        "/api/v1/movies/"
                    ).partition("/")
                    if (
                        not number.isascii()
                        or not number.isdecimal()
                        or (separator and resource != "picture")
                    ):
                        self._json({"error": "movie resource not found"}, status=404)
                        return
                    try:
                        movie = service.catalog.get(int(number))
                    except (KeyError, ValueError):
                        self._json({"error": "movie not found"}, status=404)
                    else:
                        if resource == "picture":
                            self._poster(service, movie, api=True)
                        else:
                            self._json(_movie_detail(movie))
                elif parsed.path == "/":
                    params = parse_qs(parsed.query, keep_blank_values=True)
                    query = params.get("q", [""])[0]
                    if len(query) > QUERY_LIMIT:
                        self.send_error(400, "search query is too long")
                        return
                    try:
                        field, whole_field, reverse = _search_options(params)
                        page = render_catalog(
                            service,
                            query=query,
                            field=field,
                            whole_field=whole_field,
                            reverse=reverse,
                            view=params.get("view", ["All"])[0],
                            sort=params.get("sort", ["number"])[0],
                            descending=params.get("desc", ["0"])[0] == "1",
                            reload_error=state.reload_error,
                            page=int(params.get("page", ["1"])[0]),
                            page_size=int(params.get("size", ["100"])[0]),
                            layout=params.get("layout", ["Table"])[0],
                        )
                    except ValueError:
                        self.send_error(400, "invalid catalog query")
                    else:
                        self._html(page)
                elif parsed.path == "/statistics":
                    self._html(
                        render_statistics(
                            service.catalog,
                            catalog_query=parsed.query,
                            reload_error=state.reload_error,
                        )
                    )
                elif parsed.path == "/loan-history":
                    params = parse_qs(parsed.query, keep_blank_values=True)
                    try:
                        history_page = int(params.get("history_page", ["1"])[0])
                        if history_page < 1:
                            raise ValueError
                    except ValueError:
                        self.send_error(400, "invalid history page")
                        return
                    try:
                        page_html = render_loan_history(
                            service,
                            catalog_query=parsed.query,
                            page=history_page,
                            reload_error=state.reload_error,
                        )
                    except (TypeError, ValueError):
                        self.send_error(422, "loan history could not be read")
                    else:
                        self._html(page_html, no_store=True)
                elif parsed.path == "/loan-history.tsv":
                    try:
                        data = service.loan_history_tsv().encode("utf-8")
                    except (TypeError, ValueError):
                        self.send_error(422, "loan history could not be exported")
                    else:
                        self.send_response(200)
                        self.send_header("Content-Type", "text/tab-separated-values; charset=utf-8")
                        self.send_header(
                            "Content-Disposition", 'attachment; filename="loan-history.tsv"'
                        )
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                elif parsed.path.startswith("/movie/"):
                    movie = service.catalog.get(int(parsed.path[7:]))
                    self._html(render_movie(service, movie, catalog_query=parsed.query))
                elif parsed.path.startswith("/poster/"):
                    self._poster(service, service.catalog.get(int(parsed.path[8:])))
                else:
                    self.send_error(404)
            except (KeyError, ValueError):
                self.send_error(404)

        def _json(self, value: dict[str, object], *, status: int = 200) -> None:
            data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _html(self, value: str, *, no_store: bool = False) -> None:
            data = value.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if no_store:
                self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _poster(self, service: CatalogService, movie: Movie, *, api: bool = False) -> None:
            try:
                data, content_type = poster_response(service, movie)
            except FileNotFoundError:
                if api:
                    self._json({"error": "poster is not available"}, status=404)
                else:
                    self.send_error(404, "poster is not available")
                return
            except (OSError, ValueError) as error:
                if api:
                    self._json({"error": "poster could not be served"}, status=422)
                else:
                    self.send_error(422, str(error))
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "private, max-age=300")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def run(path: Path, *, host: str = HOST, port: int = PORT) -> None:
    state = CatalogWebState(path)
    server = ThreadingHTTPServer((host, port), handler_for(state))
    print(f"AMC Python web catalog: http://{host}:{port}/")
    server.serve_forever()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="amc-web", description="AMC Python read-only web catalog")
    parser.add_argument("catalog", nargs="?", type=Path, default=Path("catalog.json"))
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    run(args.catalog, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
