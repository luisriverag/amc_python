"""Optional MCP tools and resources backed by CatalogService."""

from __future__ import annotations

import argparse
import base64
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass, fields
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_type_hints

from . import proxy
from .catalog import Catalog
from .model import Movie
from .omdb import fetch_omdb_record, preview_omdb_update
from .web import CatalogWebState, _catalog_statistics, _catalog_summary, _movie_detail
from .web_api import movie_input
from .web_workflows import export_bytes

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

PAGE_SIZE = 100
EXPORT_CHUNK = 64 * 1024
MAX_CACHED_EXPORT = 32 * 1024 * 1024
PREVIEW_TTL = 600


@dataclass(frozen=True)
class CachedExport:
    name: str
    mime: str
    data: bytes
    expires: float


def create_server(
    path: Path,
    *,
    host: str = "127.0.0.1",
    port: int = 6911,
    editor_secret: str = "",
    allow_local_writes: bool = True,
) -> FastMCP:
    """Register MCP tools without importing the optional SDK in other entry points."""
    from mcp.server.fastmcp import FastMCP
    from pydantic import ConfigDict
    from typing_extensions import TypedDict

    server = FastMCP("AMC Python", host=host, port=port)
    state = CatalogWebState(path)
    secret = editor_secret.encode()
    exports: dict[str, CachedExport] = {}

    def authorize(token: str) -> None:
        if secret:
            if not hmac.compare_digest(token.encode(), secret):
                raise ValueError("A valid editor token is required.")
        elif not allow_local_writes:
            raise ValueError("Remote catalog writes require AMC_WEB_EDITOR_SECRET.")
        if state.reload_error:
            raise ValueError("The catalog must reload successfully before editing.")

    def changed() -> None:
        state._version = state._file_version()

    def summary(movie: Movie) -> dict[str, object]:
        return {
            "number": movie.number,
            "title": movie.display_title(),
            "year": movie.year,
            "director": movie.director,
            "checked": movie.checked,
            "borrower": movie.borrower,
        }

    @server.tool()
    def search_movies(
        query: str = "",
        field: str | None = None,
        whole_field: bool = False,
        reverse: bool = False,
        offset: int = 0,
        limit: int = 25,
    ) -> dict[str, object]:
        """Search movie summaries. Reverse returns the movies that do not match."""
        if len(query) > 500 or not 1 <= limit <= PAGE_SIZE or offset < 0:
            raise ValueError(
                "Use a query up to 500 characters, a nonnegative offset and a limit of 1–100."
            )
        results = state.current().catalog.search(
            query, field=field, whole_field=whole_field, reverse=reverse
        )
        return {
            "total": len(results),
            "movies": [summary(item) for item in results[offset : offset + limit]],
        }

    @server.tool()
    def get_movie(number: int) -> dict[str, object]:
        """Return full movie fields, retained extras, and current borrower."""
        return _movie_detail(state.current().catalog.get(number))

    def add_movie(movie: dict[str, object], editor_token: str = "") -> dict[str, object]:
        """Add a movie and return its assigned number."""
        with state._lock:
            service = state.current()
            authorize(editor_token)
            result = service.add(movie_input(movie))
            changed()
            return {"number": result.number}

    def edit_movie(
        number: int, movie: dict[str, object], editor_token: str = ""
    ) -> dict[str, object]:
        """Update supplied movie fields and return the saved record."""
        with state._lock:
            service = state.current()
            authorize(editor_token)
            current = service.catalog.get(number)
            result = service.replace(number, movie_input(movie, current=current, patch=True))
            changed()
            return _movie_detail(result)

    # FastMCP reads the type annotation at registration. Derive writable fields
    # directly from Movie so SDK-generated input schemas track the domain model.
    hints = get_type_hints(Movie)
    typed_dictionary: Any = TypedDict
    movie_fields = typed_dictionary(
        "MovieFields",
        {field.name: hints[field.name] for field in fields(Movie) if field.name != "number"},
        total=False,
    )
    movie_fields.__pydantic_config__ = ConfigDict(extra="forbid", strict=True)
    for function in (add_movie, edit_movie):
        function.__annotations__["movie"] = movie_fields
        server.add_tool(function)

    @server.tool()
    def remove_movie(number: int, editor_token: str = "") -> dict[str, object]:
        """Remove one existing movie from the catalog."""
        with state._lock:
            service = state.current()
            authorize(editor_token)
            service.remove(number)
            changed()
            return {"number": number, "removed": True}

    @server.tool()
    def list_borrowers(offset: int = 0, limit: int = 100) -> dict[str, object]:
        """List active loans with borrower, movie title and media label."""
        if not 1 <= limit <= PAGE_SIZE or offset < 0:
            raise ValueError("Use a nonnegative offset and a limit of 1–100.")
        loans = [
            {
                "number": movie.number,
                "title": movie.display_title(),
                "borrower": movie.borrower,
                "media_label": movie.media_label,
            }
            for movie in state.current().catalog
            if movie.borrower
        ]
        return {"total": len(loans), "loans": loans[offset : offset + limit]}

    @server.tool()
    def loan_out(numbers: list[int], borrower: str, editor_token: str = "") -> dict[str, object]:
        """Check out the specified movies atomically."""
        if not 1 <= len(numbers) <= PAGE_SIZE:
            raise ValueError("Choose between 1 and 100 movie numbers.")
        with state._lock:
            service = state.current()
            authorize(editor_token)
            movies = service.check_out_many(numbers, borrower)
            changed()
            return {"movies": [summary(movie) for movie in movies]}

    @server.tool()
    def loan_in(numbers: list[int], editor_token: str = "") -> dict[str, object]:
        """Check in the specified movies atomically."""
        if not 1 <= len(numbers) <= PAGE_SIZE:
            raise ValueError("Choose between 1 and 100 movie numbers.")
        with state._lock:
            service = state.current()
            authorize(editor_token)
            movies = service.check_in_many(numbers)
            changed()
            return {"movies": [summary(movie) for movie in movies]}

    @server.tool()
    def get_stats() -> dict[str, object]:
        """Return catalog totals, ratings and top directors, categories and countries."""
        return _catalog_statistics(state.current().catalog)

    @server.tool()
    def imdb_lookup(number: int, imdb_id: str = "") -> dict[str, object]:
        """Preview an OMDb update without saving. Requires a server-side OMDB_API_KEY."""
        api_key = os.environ.get("OMDB_API_KEY", "")
        with state._lock:
            service = state.current()
            movie = service.catalog.get(number)
            record = fetch_omdb_record(
                api_key=api_key,
                imdb_id=imdb_id,
                title="" if imdb_id else movie.display_title(),
                year=None if imdb_id else movie.year,
            )
            preview = preview_omdb_update(movie, record)
            token = state.stage(
                "mcp",
                "imdb",
                Catalog([preview.movie]),
                {
                    "number": str(number),
                    "fields": ",".join(change.field for change in preview.changes),
                },
            )
        return {
            "preview": token,
            "changes": [
                {"field": change.field, "before": change.before, "after": change.after}
                for change in preview.changes
            ],
        }

    @server.tool()
    def apply_imdb_update(
        preview: str,
        selected_fields: list[str] | None = None,
        editor_token: str = "",
    ) -> dict[str, object]:
        """Apply a current IMDb preview, optionally choosing a subset of its fields."""
        with state._lock:
            service = state.current()
            authorize(editor_token)
            pending = state.pending_change("mcp", preview)
            number = int(pending.policy["number"])
            offered = set(filter(None, pending.policy["fields"].split(",")))
            selected = offered if selected_fields is None else set(selected_fields)
            if not selected <= offered:
                raise ValueError("Choose fields from this preview.")
            candidate = pending.incoming.get(number).to_dict()
            current = service.catalog.get(number)
            if selected:
                current = service.replace(
                    number,
                    movie_input(
                        {field: candidate[field] for field in selected}, current=current, patch=True
                    ),
                )
                changed()
            del state.pending[preview]
            return _movie_detail(current)

    @server.tool()
    def export_catalog(format: str = "json") -> dict[str, object]:
        """Export JSON, XML or CSV. Large or bundled results are available as paged resources."""
        if format not in {"json", "xml", "csv"}:
            raise ValueError("Choose json, xml or csv.")
        service = state.current()
        name, mime, data = export_bytes(service, {"format": format}, movies=None, template=None)
        if len(data) <= EXPORT_CHUNK and mime != "application/zip":
            return {"name": name, "mime_type": mime, "text": data.decode("utf-8")}
        if len(data) > MAX_CACHED_EXPORT:
            raise ValueError(
                "This export exceeds the MCP resource limit. Use the web or CLI export."
            )
        with state._lock:
            now = time.monotonic()
            for key, entry in tuple(exports.items()):
                if entry.expires <= now:
                    del exports[key]
            if len(exports) >= 2:
                del exports[next(iter(exports))]
            key = secrets.token_urlsafe(24)
            exports[key] = CachedExport(name, mime, data, now + PREVIEW_TTL)
        return {"name": name, "mime_type": mime, "uri": f"amc://exports/{key}/1"}

    @server.resource("amc://exports/{key}/{page}", mime_type="application/json")
    def exported_chunk(key: str, page: int) -> str:
        """Read a base64-encoded byte chunk of a previously exported catalog."""
        with state._lock:
            entry = exports.get(key)
            if entry is None or entry.expires <= time.monotonic():
                raise ValueError("This export has expired.")
            start = (page - 1) * EXPORT_CHUNK
            if page < 1 or start >= len(entry.data):
                raise ValueError("Export page is out of range.")
            end = start + EXPORT_CHUNK
            return json.dumps(
                {
                    "name": entry.name,
                    "mime_type": entry.mime,
                    "encoding": "base64",
                    "data": base64.b64encode(entry.data[start:end]).decode(),
                    "next": f"amc://exports/{key}/{page + 1}" if end < len(entry.data) else None,
                }
            )

    @server.resource("amc://catalog/metadata", mime_type="application/json")
    def catalog_metadata() -> str:
        """Read catalog properties and custom-field definitions."""
        return json.dumps(_catalog_summary(state.current().catalog), ensure_ascii=False)

    @server.resource("amc://movies/{number}", mime_type="application/json")
    def movie_resource(number: int) -> str:
        """Read one movie and its retained metadata."""
        return json.dumps(get_movie(number), ensure_ascii=False)

    @server.resource("amc://catalog/pages/{page}", mime_type="application/json")
    def catalog_page(page: int) -> str:
        """Read up to 100 full movie records and the next page URI."""
        if page < 1:
            raise ValueError("Catalog page must be positive.")
        catalog = state.current().catalog
        start = (page - 1) * PAGE_SIZE
        end = start + PAGE_SIZE
        return json.dumps(
            {
                "movies": [_movie_detail(movie) for movie in list(catalog)[start:end]],
                "total": len(catalog),
                "next": f"amc://catalog/pages/{page + 1}" if end < len(catalog) else None,
            },
            ensure_ascii=False,
        )

    @server.resource("amc://catalog/all", mime_type="application/json")
    def full_catalog() -> str:
        """Read the first page of the full catalog."""
        return catalog_page(1)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="amc-mcp")
    parser.add_argument("catalog", nargs="?", type=Path, default=Path("catalog.json"))
    parser.add_argument("--transport", choices=("stdio", "sse"), default="stdio")
    parser.add_argument("--port", type=int, default=6911)
    parser.add_argument("--proxy", metavar="PROXY", help=proxy.OPTION_HELP)
    args = parser.parse_args(argv)
    try:
        proxy.start(args.proxy)
    except ValueError as error:
        parser.error(str(error))
    try:
        server = create_server(
            args.catalog,
            port=args.port,
            editor_secret=os.environ.get("AMC_WEB_EDITOR_SECRET", ""),
            allow_local_writes=args.transport == "stdio",
        )
    except ModuleNotFoundError as error:
        if error.name != "mcp":
            raise
        parser.error("install the optional MCP support with pip install amc-python[mcp]")
    server.run(transport=args.transport)


if __name__ == "__main__":
    main()
