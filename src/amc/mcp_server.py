"""Optional MCP tools and resources backed by CatalogService."""

from __future__ import annotations

import argparse
import base64
import functools
import json
import os
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path
from typing import TYPE_CHECKING, Any, ParamSpec, TypeVar, get_type_hints

from . import proxy
from .advanced_search import expression_fields
from .advanced_search import search_movies as matching_movies
from .application import CatalogService
from .catalog import Catalog
from .expression_help import help_record
from .model import Movie
from .omdb import fetch_omdb_record, preview_omdb_update
from .web import CatalogWebState, _catalog_statistics, _catalog_summary, _movie_detail
from .web_access import same
from .web_api import movie_input
from .web_workflows import export_bytes

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

PAGE_SIZE = 100
EXPORT_CHUNK = 64 * 1024
MAX_CACHED_EXPORT = 32 * 1024 * 1024
PREVIEW_TTL = 600
WRONG_TOKEN_WAIT = 0.5

_Arguments = ParamSpec("_Arguments")
_Result = TypeVar("_Result")


def without_paths(function: Callable[_Arguments, _Result]) -> Callable[_Arguments, _Result]:
    """Replace errors about files, because their text holds a path of this computer."""

    @functools.wraps(function)
    def guarded(*args: _Arguments.args, **kwargs: _Arguments.kwargs) -> _Result:
        try:
            return function(*args, **kwargs)
        except OSError as error:
            raise ValueError("A file of the catalog could not be read or saved.") from error

    return guarded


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
    # The person who starts a local program without a secret can already read and edit the file.
    trusted = allow_local_writes and not editor_secret
    exports: dict[str, CachedExport] = {}

    def check_token(token: str) -> None:
        if editor_secret:
            if not same(token, editor_secret):
                if token:
                    # Requests run one by one, so this limits how fast a program can guess.
                    time.sleep(WRONG_TOKEN_WAIT)
                raise ValueError("A valid editor token is required.")
        elif not allow_local_writes:
            raise ValueError("Remote catalog writes require AMC_WEB_EDITOR_SECRET.")

    def current_catalog() -> CatalogService:
        # The web UI can flag a stale snapshot. MCP results carry no such notice.
        with state._lock:
            service = state.current()
            if state.reload_error:
                raise ValueError("The catalog must reload successfully before reading.")
            return service

    def readable(token: str = "") -> CatalogService:
        """Return the catalog. Without editing rights, values that the web hides are missing."""
        service = current_catalog()
        if trusted:
            return service
        if token:
            check_token(token)
            return service
        return state.reader()

    def authorize(token: str) -> None:
        check_token(token)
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
    @without_paths
    def search_movies(
        query: str = "",
        field: str | None = None,
        whole_field: bool = False,
        reverse: bool = False,
        offset: int = 0,
        limit: int = 25,
        expression: str = "",
        editor_token: str = "",
    ) -> dict[str, object]:
        """Search movie summaries. Reverse returns the movies that do not match the query.

        The expression is a condition such as [Year] >= 2000 and [Director] <-- "Scott".
        Both must match when both are given. The tool search_help lists the parts.
        """
        if len(query) > 500 or not 1 <= limit <= PAGE_SIZE or offset < 0:
            raise ValueError(
                "Use a query up to 500 characters, a nonnegative offset and a limit of 1–100."
            )
        catalog = readable(editor_token).catalog
        results = matching_movies(
            catalog.search(query, field=field, whole_field=whole_field, reverse=reverse),
            expression,
            catalog.metadata,
            catalog_name=path.stem,
        )
        return {
            "total": len(results),
            "movies": [summary(item) for item in results[offset : offset + limit]],
        }

    @server.tool()
    @without_paths
    def search_help() -> dict[str, list[dict[str, str]]]:
        """List the fields, operators and functions of search expressions, with examples."""
        return help_record(expression_fields(readable().catalog.metadata))

    @server.tool()
    @without_paths
    def get_movie(number: int, editor_token: str = "") -> dict[str, object]:
        """Return movie fields, retained extras, and current borrower."""
        return _movie_detail(readable(editor_token).catalog.get(number))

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
        server.add_tool(without_paths(function))

    @server.tool()
    @without_paths
    def remove_movie(number: int, editor_token: str = "") -> dict[str, object]:
        """Remove one existing movie from the catalog."""
        with state._lock:
            service = state.current()
            authorize(editor_token)
            service.remove(number)
            changed()
            return {"number": number, "removed": True}

    @server.tool()
    @without_paths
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
            for movie in readable().catalog
            if movie.borrower
        ]
        return {"total": len(loans), "loans": loans[offset : offset + limit]}

    @server.tool()
    @without_paths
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
    @without_paths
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
    @without_paths
    def get_stats() -> dict[str, object]:
        """Return catalog totals, ratings and top directors, categories and countries."""
        return _catalog_statistics(readable().catalog)

    @server.tool()
    @without_paths
    def imdb_lookup(number: int, imdb_id: str = "", editor_token: str = "") -> dict[str, object]:
        """Preview an OMDb update without saving. Requires a server-side OMDB_API_KEY."""
        # A lookup uses the key and the internet connection of the server.
        if not trusted:
            check_token(editor_token)
        api_key = os.environ.get("OMDB_API_KEY", "")
        with state._lock:
            service = current_catalog()
            movie = service.catalog.get(number)
            try:
                record = fetch_omdb_record(
                    api_key=api_key,
                    imdb_id=imdb_id,
                    title="" if imdb_id else movie.display_title(),
                    year=None if imdb_id else movie.year,
                )
            except OSError as error:
                raise ValueError(str(error)) from error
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
    @without_paths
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
    @without_paths
    def export_catalog(format: str = "json", editor_token: str = "") -> dict[str, object]:
        """Export JSON, XML or CSV. Large or bundled results are available as paged resources."""
        if format not in {"json", "xml", "csv"}:
            raise ValueError("Choose json, xml or csv.")
        service = readable(editor_token)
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
    @without_paths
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
    @without_paths
    def catalog_metadata() -> str:
        """Read catalog properties and custom-field definitions."""
        return json.dumps(_catalog_summary(readable().catalog), ensure_ascii=False)

    @server.resource("amc://movies/{number}", mime_type="application/json")
    @without_paths
    def movie_resource(number: int) -> str:
        """Read one movie and its retained metadata."""
        return json.dumps(get_movie(number), ensure_ascii=False)

    @server.resource("amc://catalog/pages/{page}", mime_type="application/json")
    @without_paths
    def catalog_page(page: int) -> str:
        """Read up to 100 full movie records and the next page URI."""
        if page < 1:
            raise ValueError("Catalog page must be positive.")
        catalog = readable().catalog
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
    @without_paths
    def full_catalog() -> str:
        """Read the first page of the full catalog."""
        return catalog_page(1)

    return server


def network_app(server: FastMCP, key: str) -> Any:
    """Authenticate HTTP, SSE and message posts before SDK routing or session lookup."""
    from starlette.datastructures import Headers
    from starlette.responses import PlainTextResponse

    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("AMC_MCP_KEY must contain visible ASCII characters without spaces.")
    # Tools store catalog state independently of the HTTP session.
    server.settings.stateless_http = True
    server.settings.json_response = True
    routes = server.streamable_http_app()
    routes.mount("/", server.sse_app())

    async def authenticated(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            credentials = headers.getlist("authorization")
            scheme, _, token = (
                credentials[0].partition(" ") if len(credentials) == 1 else ("", "", "")
            )
            if scheme.lower() != "bearer" or not same(token, key):
                response = PlainTextResponse(
                    "Unauthorized", 401, headers={"WWW-Authenticate": "Bearer"}
                )
                await response(scope, receive, send)
                return
            # Native clients omit Origin. Browser clients must be same-origin.
            origins = headers.getlist("origin")
            if origins and origins != [f"{scope['scheme']}://{headers.get('host', '')}"]:
                await PlainTextResponse("Forbidden", 403)(scope, receive, send)
                return
        await routes(scope, receive, send)

    return authenticated


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="amc-mcp")
    parser.add_argument("catalog", nargs="?", type=Path, default=Path("catalog.json"))
    parser.add_argument("--transport", choices=("stdio", "sse"), default="stdio")
    parser.add_argument("--port", type=int, default=6911)
    parser.add_argument(
        "--network",
        action="store_true",
        help="Serve authenticated HTTP and SSE on all interfaces using AMC_MCP_KEY",
    )
    parser.add_argument("--proxy", metavar="PROXY", help=proxy.OPTION_HELP)
    args = parser.parse_args(argv)
    try:
        proxy.start(args.proxy)
    except ValueError as error:
        parser.error(str(error))
    try:
        server = create_server(
            args.catalog,
            host="0.0.0.0" if args.network else "127.0.0.1",
            port=args.port,
            editor_secret=os.environ.get("AMC_WEB_EDITOR_SECRET", ""),
            allow_local_writes=not args.network and args.transport == "stdio",
        )
    except ModuleNotFoundError as error:
        if error.name != "mcp":
            raise
        parser.error("install the optional MCP support with pip install amc-python[mcp]")
    if args.network:
        import uvicorn

        try:
            app = network_app(server, os.environ.get("AMC_MCP_KEY", ""))
        except ValueError as error:
            parser.error(str(error))
        uvicorn.run(app, host="0.0.0.0", port=args.port, access_log=False, proxy_headers=False)
    else:
        server.run(transport=args.transport)


if __name__ == "__main__":
    main()
