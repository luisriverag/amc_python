"""OpenAPI description of the versioned HTTP endpoints."""

from __future__ import annotations

from typing import get_type_hints

from .expression_tokens import LENGTH_LIMIT
from .import_pictures import IMPORT_PICTURES
from .model import Movie
from .sorting import SORT_LEVELS
from .web_api import MAX_BATCH_MOVIES


def _object(properties: dict[str, object], **optional: object) -> dict[str, object]:
    return {
        "type": "object",
        "properties": {**properties, **optional},
        "required": list(properties),
    }


def _array(items: dict[str, object]) -> dict[str, object]:
    return {"type": "array", "items": items}


def _ref(name: str) -> dict[str, object]:
    return {"$ref": f"#/components/schemas/{name}"}


def _json_response(description: str, schema: dict[str, object]) -> dict[str, object]:
    return {"description": description, "content": {"application/json": {"schema": schema}}}


_REFUSED = {
    "401": _json_response("Editor bearer token required.", _ref("Error")),
    "429": _json_response("Too many attempts with a wrong secret.", _ref("Error")),
}


def _public(path: dict[str, object]) -> None:
    """Say that a read works without a secret, except on a private server."""
    operation = path["get"]
    assert isinstance(operation, dict)
    operation["description"] = (
        "A private server needs a session cookie or the editor secret. Without the secret, picture "
        "links outside the catalog folder show only the file name, and media paths are missing."
    )
    operation["security"] = [{}, {"editorBearer": []}]
    operation["responses"].update(_REFUSED)


def _movie_write(
    operation: str,
    *,
    status: str = "200",
    response: str = "MovieDetail",
    body: dict[str, object] | None = None,
    content_type: str = "application/json",
) -> dict[str, object]:
    responses: dict[str, dict[str, object]] = {
        **_REFUSED,
        "404": _json_response("Movie or endpoint not found.", _ref("Error")),
        "405": _json_response("API editing is disabled.", _ref("Error")),
        "409": _json_response("Catalog is unavailable for editing.", _ref("Error")),
        "422": _json_response("Invalid mutation.", _ref("Error")),
        "500": _json_response("Catalog could not be saved.", _ref("Error")),
        status: (
            {"description": "Completed without a response body."}
            if status == "204"
            else _json_response("Saved movie data.", _ref(response))
        ),
    }
    result: dict[str, object] = {
        "operationId": operation,
        "security": [{"editorBearer": []}],
        "responses": responses,
    }
    if body is not None:
        result["requestBody"] = {"required": True, "content": {content_type: {"schema": body}}}
    if status == "201":
        responses[status]["headers"] = {"Location": {"schema": {"type": "string"}}}
    return result


def openapi_document(
    *, views: tuple[str, ...], sort_fields: set[str], page_sizes: set[int], query_limit: int
) -> dict[str, object]:
    string = {"type": "string"}
    integer = {"type": "integer"}
    numeric = {"type": "number"}
    boolean = {"type": "boolean"}
    nullable_integer = {**integer, "nullable": True}
    nullable_number = {**numeric, "nullable": True}
    movie_types = {
        str: string,
        int: integer,
        float: numeric,
        bool: boolean,
        int | None: nullable_integer,
        float | None: nullable_number,
    }
    movie = {
        name: movie_types[hint] for name, hint in get_type_hints(Movie).items() if name != "extras"
    }
    schemas = {
        "Catalog": _object(
            {
                "movie_count": integer,
                "owner": string,
                "description": string,
                "custom_fields": _array({"type": "object"}),
            }
        ),
        "Statistics": _object(
            {
                "movies": integer,
                "checked": integer,
                "total_length": integer,
                "average_rating": nullable_number,
                "earliest_year": nullable_integer,
                "latest_year": nullable_integer,
                **{
                    name: _array(_ref("NameCount"))
                    for name in ("top_directors", "top_genres", "top_countries")
                },
                "rating_distribution": _array(_object({"rating": numeric, "count": integer})),
            }
        ),
        "NameCount": _object({"name": string, "count": integer}),
        "Movie": _object(movie),
        "MovieInput": {
            "type": "object",
            "properties": {**movie, "extras": {"type": "object"}},
            "additionalProperties": False,
        },
        "BulkMovieInput": {
            "type": "object",
            "required": ["movies"],
            "additionalProperties": False,
            "properties": {
                "mode": {"type": "string", "enum": ["add", "replace"], "default": "add"},
                "movies": {
                    "type": "array",
                    "items": _ref("MovieInput"),
                    "minItems": 1,
                    "maxItems": MAX_BATCH_MOVIES,
                },
            },
        },
        "BulkMovieResult": _object({"movies": _array(_ref("MovieDetail"))}),
        "MoviePage": _object(
            {"page": integer, "size": integer, "total": integer, "movies": _array(_ref("Movie"))}
        ),
        "MovieDetail": _object(
            {
                **movie,
                "extras": {"type": "object", "description": "Retained extras without image bytes."},
                "picture_info": _object({"embedded": boolean, "url": {**string, "nullable": True}}),
            }
        ),
        "Error": _object({"error": string}),
    }
    schemas.update(
        {
            "CatalogImportPreview": _object(
                {
                    "preview": string,
                    "mode": string,
                    "notes": {"type": "array", "items": string},
                    "diff": _object(
                        {
                            key: integer
                            for key in (
                                "incoming",
                                "processed",
                                "added",
                                "removed",
                                "changed",
                                "total",
                            )
                        }
                    ),
                }
            ),
            "CatalogImportResult": _object(
                {"processed": integer, "total": integer},
                picture_problems={
                    **_array({"type": "string"}),
                    "description": "Pictures that kept their link. Missing when there are none.",
                },
            ),
            "Backup": _object({"name": string}),
            "Backups": _object({"backups": _array({"type": "string"})}),
            "RestoreResult": _object({"restored": string, "total": integer}),
            "DuplicateGroups": _object({"groups": _array(_array(_ref("MovieDetail")))}),
        }
    )
    query = {
        "q": {**string, "maxLength": query_limit, "default": ""},
        "field": {**string, "enum": ["", *movie], "default": ""},
        "whole_field": {**string, "enum": ["0", "1"], "default": "0"},
        "reverse": {
            **string,
            "enum": ["0", "1"],
            "default": "0",
            "description": "Exclude matching movies.",
        },
        "expression": {
            **string,
            "maxLength": LENGTH_LIMIT,
            "default": "",
            "description": "A condition that movies must also match, such as [Year] >= 2000.",
        },
        "view": {**string, "enum": list(views), "default": "All"},
        "sort": {**string, "enum": sorted(sort_fields), "default": "number"},
        "desc": {**string, "enum": ["0", "1"], "default": "0"},
        "page": {**integer, "minimum": 1, "default": 1},
        "size": {**integer, "enum": sorted(page_sizes), "default": 100},
    }
    number = {"name": "number", "in": "path", "required": True, "schema": {**integer, "minimum": 1}}
    missing_movie = _json_response("Movie not found.", _ref("Error"))
    paths: dict[str, dict[str, object]] = {
        "/api/v1/openapi.json": {
            "get": {
                "operationId": "getOpenApiDocument",
                "responses": {
                    "200": _json_response("This OpenAPI document.", {"type": "object"}),
                },
            }
        },
        "/api/v1/catalog": {
            "get": {
                "operationId": "getCatalog",
                "responses": {
                    "200": _json_response("Catalog metadata.", _ref("Catalog")),
                },
            }
        },
        "/api/v1/stats": {
            "get": {
                "operationId": "getStatistics",
                "responses": {
                    "200": _json_response("Catalog statistics.", _ref("Statistics")),
                },
            }
        },
        "/api/v1/movies": {
            "get": {
                "operationId": "listMovies",
                "parameters": [
                    {"name": name, "in": "query", "schema": schema}
                    for name, schema in query.items()
                ],
                "responses": {
                    "200": _json_response(
                        "Matching movies and page information.", _ref("MoviePage")
                    ),
                    "400": _json_response("Invalid query parameter.", _ref("Error")),
                },
            }
        },
        "/api/v1/movies/{number}": {
            "parameters": [number],
            "get": {
                "operationId": "getMovie",
                "responses": {
                    "200": _json_response("Movie details.", _ref("MovieDetail")),
                    "404": missing_movie,
                },
            },
        },
        "/api/v1/movies/{number}/picture": {
            "parameters": [number],
            "get": {
                "operationId": "getMoviePicture",
                "responses": {
                    "200": {
                        "description": "Original poster bytes with the detected image type.",
                        "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
                    },
                    "404": _json_response("Movie or poster not found.", _ref("Error")),
                    "422": _json_response(
                        "Image failed validation or exceeded limits.", _ref("Error")
                    ),
                },
            },
        },
    }
    for path in paths.values():
        _public(path)
    paths["/api/v1/movies"]["post"] = _movie_write(
        "addMovie", status="201", body=_ref("MovieInput")
    )
    paths["/api/v1/movies/bulk"] = {
        "post": _movie_write("writeMovies", response="BulkMovieResult", body=_ref("BulkMovieInput"))
    }
    paths["/api/v1/movies/{number}"].update(
        put=_movie_write("replaceMovie", body=_ref("MovieInput")),
        patch=_movie_write("updateMovie", body=_ref("MovieInput")),
        delete=_movie_write("removeMovie", status="204"),
    )
    paths["/api/v1/movies/{number}/picture"].update(
        post=_movie_write(
            "uploadMoviePicture",
            content_type="multipart/form-data",
            body={
                "type": "object",
                "required": ["picture"],
                "properties": {
                    "picture": {"type": "string", "format": "binary"},
                    "storage": {
                        "type": "string",
                        "enum": ["embedded", "linked", "catalog_folder", "pictures_folder"],
                        "default": "embedded",
                    },
                    **{name: {"type": "integer"} for name in ("left", "top", "width", "height")},
                },
            },
        ),
        delete=_movie_write("clearMoviePicture", status="204"),
    )
    paths.update(
        {
            "/api/v1/import": {
                "post": _movie_write(
                    "previewCatalogImport",
                    response="CatalogImportPreview",
                    content_type="multipart/form-data",
                    body={
                        "type": "object",
                        "required": ["catalog"],
                        "properties": {
                            "catalog": {"type": "string", "format": "binary"},
                            "mode": {**string, "enum": ["merge", "replace"]},
                            "collision": {
                                **string,
                                "enum": [
                                    "renumber",
                                    "error",
                                    "skip",
                                    "replace",
                                    "update",
                                    "update_add",
                                ],
                            },
                            "metadata": {
                                **string,
                                "enum": ["add", "error", "keep", "replace", "namespace"],
                            },
                            "delimiter": string,
                            "match": string,
                            "rows": string,
                            "update_fields": string,
                            "clear_blank": {**string, "enum": ["1"]},
                            "no_extras": {**string, "enum": ["1"]},
                            "extras_existing": string,
                            "pictures": {**string, "enum": list(IMPORT_PICTURES)},
                            "extra_pictures": {**string, "enum": list(IMPORT_PICTURES)},
                            "csv_encoding": string,
                            "csv_quote": string,
                            "csv_extra_separator": string,
                            "csv_line_break": string,
                            "csv_no_headings": {**string, "enum": ["1"]},
                            "csv_columns": string,
                            "native_encoding": string,
                            "xml_encoding": string,
                            "dates": {**string, "enum": ["auto", "day", "month"]},
                        },
                    },
                )
            },
            "/api/v1/import/apply": {
                "post": _movie_write(
                    "applyCatalogImport",
                    response="CatalogImportResult",
                    body=_object({"preview": string}),
                )
            },
            "/api/v1/backup": {
                "post": _movie_write(
                    "createBackup", status="201", response="Backup", body=_ref("Backup")
                )
            },
            "/api/v1/backups": {"get": _movie_write("listBackups", response="Backups")},
            "/api/v1/restore/{name}": {
                "parameters": [{"name": "name", "in": "path", "required": True, "schema": string}],
                "post": _movie_write("restoreBackup", response="RestoreResult"),
            },
            "/api/v1/duplicates": {
                "get": _movie_write("listDuplicates", response="DuplicateGroups")
            },
        }
    )
    export = _movie_write("exportCatalog")
    export["parameters"] = [
        {
            "name": "format",
            "in": "path",
            "required": True,
            "schema": {**string, "enum": ["json", "xml", "csv", "html", "sql", "amc"]},
        },
        *(
            {"name": key, "in": "query", "schema": value}
            for key, value in query.items()
            if key not in {"page", "size"}
        ),
        *(
            {"name": f"{key}{level}", "in": "query", "schema": query[key]}
            for level in SORT_LEVELS
            for key in ("sort", "desc")
        ),
        {
            "name": "scope",
            "in": "query",
            "schema": {**string, "enum": ["All", "Selected", "Checked", "Filtered"]},
        },
        {
            "name": "numbers",
            "in": "query",
            "description": "Movie numbers separated by commas, for the Selected scope.",
            "schema": string,
        },
        {"name": "encoding", "in": "query", "schema": string},
        {
            "name": "csv_dialect",
            "in": "query",
            "schema": {**string, "enum": ["Spreadsheet", "AMC"]},
        },
    ]
    export_responses = export["responses"]
    assert isinstance(export_responses, dict)
    export_responses["200"] = {
        "description": "Catalog download; XML with sidecars is packaged as a ZIP.",
        "content": {
            mime: {"schema": {"type": "string", "format": "binary"}}
            for mime in (
                "application/json",
                "application/xml",
                "text/csv",
                "text/html",
                "application/sql",
                "application/octet-stream",
                "application/zip",
            )
        },
    }
    paths["/api/v1/export/{format}"] = {"get": export}
    return {
        "openapi": "3.0.3",
        "info": {"title": "AMC Python API", "version": "1.0.0"},
        "paths": paths,
        "components": {
            "schemas": schemas,
            "securitySchemes": {"editorBearer": {"type": "http", "scheme": "bearer"}},
        },
    }
