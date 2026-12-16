"""Compile a bounded subset of AMC field expressions for catalog browsing."""

from __future__ import annotations

import json
import operator
import re
from collections.abc import Callable

from .custom_fields import CustomField, custom_field_definitions, editable_custom_fields
from .model import Movie

_TOKEN = re.compile(
    r'\s*(\[[^\[\]\r\n]+\]|"(?:[^"\\]|\\.)*"|<--|<>|>=|<=|[=()<>]'
    r"|-?\d+(?:\.\d+)?|\b(?:and|or|not|true|false)\b)",
    re.IGNORECASE,
)
_COMPARISONS = {
    "=": operator.eq,
    "<>": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}

Predicate = Callable[[Movie], bool]
Value = str | float | int | bool | None
Operand = Callable[[Movie], Value]


def _compare(left: Value, right: Value, comparison: str) -> bool:
    if comparison == "<--":
        return (
            str(right if right is not None else "").casefold()
            in str(left if left is not None else "").casefold()
        )
    if left is None or right is None or isinstance(left, str) or isinstance(right, str):
        return bool(
            _COMPARISONS[comparison](
                str(left if left is not None else "").casefold(),
                str(right if right is not None else "").casefold(),
            )
        )
    return bool(_COMPARISONS[comparison](left, right))


def _custom_value(field: CustomField) -> Value:
    if not field.value:
        return ""
    try:
        if field.kind == "ftInteger":
            return int(field.value)
        if field.kind in {"ftReal", "ftReal1", "ftReal2"}:
            return float(field.value)
    except ValueError:
        return field.value
    if field.kind == "ftBoolean" and field.value.casefold() in {"true", "false"}:
        return field.value.casefold() == "true"
    return field.value


def compile_search(expression: str, metadata: dict[str, object]) -> Predicate:
    """Support AMC comparisons, parentheses, and logical NOT, AND and OR."""
    expression = expression.strip()
    if len(expression) > 1024:
        raise ValueError("Search expression exceeds 1,024 characters.")
    tokens = []
    offset = 0
    while offset < len(expression):
        match = _TOKEN.match(expression, offset)
        if match is None:
            raise ValueError(f"Unrecognized expression at character {offset + 1}.")
        tokens.append(match[1])
        offset = match.end()
    if len(tokens) > 128:
        raise ValueError("Search expression has too many terms.")
    index = 0
    fields = {
        name.replace("_", ""): name for name in Movie.__dataclass_fields__ if name != "extras"
    }
    fields.update({"dateadded": "date", "formattedtitle": "title", "size": "file_size"})
    tags = {item.tag.casefold(): item.tag for item in custom_field_definitions(metadata)}

    def peek() -> str:
        return tokens[index].casefold() if index < len(tokens) else ""

    def take() -> str:
        nonlocal index
        if index == len(tokens):
            raise ValueError("Unexpected end of search expression.")
        token = tokens[index]
        index += 1
        return token

    def operand() -> Operand:
        token = take()
        if token.startswith("["):
            key = token[1:-1].strip().casefold()
            name = fields.get(key.replace("_", "").replace(" ", ""))
            if name == "title":
                return lambda movie: movie.title or movie.translated_title or movie.original_title
            if name is not None:
                return lambda movie: getattr(movie, name)
            if key in tags:
                tag = tags[key]
                return lambda movie: next(
                    (
                        _custom_value(field)
                        for field in editable_custom_fields(movie, metadata)
                        if field.tag == tag
                    ),
                    "",
                )
            raise ValueError(f"Unknown search field {token}.")
        if token.startswith('"'):
            value = json.loads(token)
            return lambda _movie: value
        if token.casefold() in {"true", "false"}:
            return lambda _movie: token.casefold() == "true"
        if token[0].isdigit() or token.startswith("-"):
            number = float(token) if "." in token else int(token)
            return lambda _movie: number
        raise ValueError(f"Expected a field or value, got {token!r}.")

    def term() -> Predicate:
        if peek() == "not":
            take()
            child = term()
            return lambda movie: not child(movie)
        if peek() == "(":
            take()
            child = alternatives()
            if take() != ")":
                raise ValueError("Expected a closing parenthesis.")
            return child
        left = operand()
        comparison = take()
        if comparison != "<--" and comparison not in _COMPARISONS:
            raise ValueError(f"Unsupported comparison {comparison!r}.")
        right = operand()
        return lambda movie: _compare(left(movie), right(movie), comparison)

    def conjunction() -> Predicate:
        terms = [term()]
        while peek() == "and":
            take()
            terms.append(term())
        return lambda movie: all(test(movie) for test in terms)

    def alternatives() -> Predicate:
        clauses = [conjunction()]
        while peek() == "or":
            take()
            clauses.append(conjunction())
        return lambda movie: any(test(movie) for test in clauses)

    predicate = alternatives()
    if peek():
        raise ValueError(f"Unexpected token {take()!r}.")
    return predicate
