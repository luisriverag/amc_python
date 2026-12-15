"""OpenAPI description of the versioned read-only HTTP endpoints."""

from __future__ import annotations

from typing import get_type_hints

from .model import Movie


def _object(properties: dict[str, object]) -> dict[str, object]:
    return {"type": "object", "properties": properties, "required": list(properties)}


def _array(items: dict[str, object]) -> dict[str, object]:
    return {"type": "array", "items": items}


def _ref(name: str) -> dict[str, object]:
    return {"$ref": f"#/components/schemas/{name}"}


def _json_response(description: str, schema: dict[str, object]) -> dict[str, object]:
    return {"description": description, "content": {"application/json": {"schema": schema}}}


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
        "view": {**string, "enum": list(views), "default": "All"},
        "sort": {**string, "enum": sorted(sort_fields), "default": "number"},
        "desc": {**string, "enum": ["0", "1"], "default": "0"},
        "page": {**integer, "minimum": 1, "default": 1},
        "size": {**integer, "enum": sorted(page_sizes), "default": 100},
    }
    number = {"name": "number", "in": "path", "required": True, "schema": {**integer, "minimum": 1}}
    missing_movie = _json_response("Movie not found.", _ref("Error"))
    paths = {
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
    return {
        "openapi": "3.0.3",
        "info": {"title": "AMC Python read-only API", "version": "1.0.0"},
        "paths": paths,
        "components": {"schemas": schemas},
    }
