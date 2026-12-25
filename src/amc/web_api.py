"""Validate mutations for the versioned movie API."""

from __future__ import annotations

import json
import re
from dataclasses import fields
from typing import Any

from .model import Movie
from .reader_view import with_private_values

MOVIE_PATH = re.compile(r"/api/v1/movies/([1-9][0-9]{0,18})(/picture)?")
MAX_BATCH_MOVIES = 250
MOVIE_KEYS = {field.name for field in fields(Movie)}


def decode_json(raw: bytes) -> dict[str, Any]:
    def object_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for name, value in items:
            if name in result:
                raise ValueError(f"duplicate JSON key: {name}")
            result[name] = value
        return result

    def reject_constant(value: str) -> None:
        raise ValueError(f"invalid JSON number: {value}")

    result = json.loads(
        raw.decode("utf-8"), object_pairs_hook=object_pairs, parse_constant=reject_constant
    )
    if not isinstance(result, dict):
        raise ValueError("the JSON body must be an object")
    return result


def movie_input(body: object, *, current: Movie | None = None, patch: bool = False) -> Movie:
    if not isinstance(body, dict):
        raise TypeError("movie data must be an object")
    if unknown := body.keys() - MOVIE_KEYS:
        raise ValueError(f"unknown movie field: {min(unknown)}")
    if "extras" in body and not isinstance(body["extras"], dict):
        raise TypeError("movie extras must be an object")
    if current is None:
        return Movie.from_dict(body)
    if "number" in body and (type(body["number"]) is not int or body["number"] != current.number):
        raise ValueError("movie number must match the request path")
    data: dict[str, Any] = (
        current.to_dict() if patch else {"picture": current.picture, "extras": current.extras}
    )
    data.update(body)
    data["number"] = current.number
    if patch and "extras" in body:
        data["extras"] = {**current.extras, **body["extras"]}
    with_private_values(data, current)
    if data["picture"] != current.picture:
        data["extras"] = dict(data["extras"])
        data["extras"].pop("native_picture_base64", None)
    return Movie.from_dict(data)
