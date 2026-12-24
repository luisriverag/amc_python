"""Compile a bounded subset of AMC field expressions for catalog browsing."""

from __future__ import annotations

import json
import math
import operator
import re
from collections.abc import Callable
from datetime import date

from .custom_fields import CustomField, custom_field_definitions, editable_custom_fields
from .model import Movie
from .title_display import search_title

_TOKEN = re.compile(
    r'\s*(\[[^\[\]\r\n]+\]|"(?:[^"\\]|\\.)*"|<--|<>|>=|<=|[=()<>,]'
    r"|-?\d+(?:\.\d+)?|\b(?:and|or|not|true|false|number|date|lower|upper|length|concat|if)\b)",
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

# Names shown to people, and the exact text that goes into an expression.
SEARCH_OPERATORS = (
    ("Contains", " <-- "),
    ("Is equal to", " = "),
    ("Is different from", " <> "),
    ("Is greater than", " > "),
    ("Is greater than or equal to", " >= "),
    ("Is less than", " < "),
    ("Is less than or equal to", " <= "),
    ("And", " and "),
    ("Or", " or "),
    ("Not", "not "),
    ("Group conditions", "()"),
    ("Text", '""'),
    ("Convert to a number", "number()"),
    ("Convert to a date", "date()"),
    ("Length of text", "length()"),
    ("Capital letters", "upper()"),
    ("Small letters", "lower()"),
    ("Join two texts", "concat(, )"),
    ("Choose between two values", "if(, , )"),
)
SEARCH_EXAMPLE = '[Year] >= 2000 and [Director] <-- "Scott"'

Predicate = Callable[[Movie], bool]
Value = str | float | int | bool | None
Operand = Callable[[Movie], Value]


def field_tag(name: str) -> str:
    """Return the tag of a movie field as AMC writes it, such as OriginalTitle."""
    return {"url": "URL", "file_size": "Size", "media_count": "Disks"}.get(
        name, name.title().replace("_", "")
    )


def search_fields(metadata: dict[str, object]) -> list[tuple[str, str]]:
    """Return the name and tag of each field an expression can use, such as [Year]."""
    movie = sorted(
        ("URL" if name == "url" else name.replace("_", " ").capitalize(), f"[{field_tag(name)}]")
        for name in Movie.__dataclass_fields__
        if name != "extras"
    )
    taken = {tag.casefold() for _, tag in movie}
    custom = {f"[{item.tag}]": item.label for item in custom_field_definitions(metadata)}
    return [*movie, *((name, tag) for tag, name in custom.items() if tag.casefold() not in taken)]


def insertion_point(text: str) -> int:
    """Return where to type next in inserted text: inside the brackets or quotes."""
    return next((text.index(pair) + 1 for pair in ('""', "()", "(,") if pair in text), len(text))


def _compare(left: Value, right: Value, comparison: str) -> bool:
    if comparison == "<--":
        return (
            str(right if right is not None else "").casefold()
            in str(left if left is not None else "").casefold()
        )
    if comparison in {"<", ">", "<=", ">="} and (left is None or right is None):
        return False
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


def _convert(function: str, value: Value) -> Value:
    text = "" if value is None else str(value)
    if function == "length":
        return len(text)
    if function == "lower":
        return text.lower()
    if function == "upper":
        return text.upper()
    if function == "date":
        try:
            return (
                date.fromisoformat(text).isoformat()
                if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text)
                else None
            )
        except ValueError:
            return None
    if not re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]+)?", text.strip()):
        return None
    numeric = float(text.replace(",", "."))
    return numeric if math.isfinite(numeric) else None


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
    fields.update(
        {
            "dateadded": "date",
            "formattedtitle": "shown_title",
            "size": "file_size",
            "disks": "media_count",
        }
    )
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

    def expect(symbol: str) -> None:
        if take() != symbol:
            raise ValueError(f"Expected {symbol!r} in search function.")

    def operand() -> Operand:
        token = take()
        function = token.casefold()
        if function in {"number", "date", "lower", "upper", "length", "concat", "if"}:
            expect("(")
            if function == "if":
                condition = alternatives()
                expect(",")
                yes = operand()
                expect(",")
                no = operand()
                expect(")")
                return lambda movie: yes(movie) if condition(movie) else no(movie)
            argument = operand()
            if function == "concat":
                expect(",")
                second = operand()
                expect(")")

                def concatenate(movie: Movie) -> str:
                    return "".join(
                        str(v) for v in (argument(movie), second(movie)) if v is not None
                    )

                return concatenate
            expect(")")
            return lambda movie: _convert(function, argument(movie))
        if token.startswith("["):
            key = token[1:-1].strip().casefold()
            name = fields.get(key.replace("_", "").replace(" ", ""))
            if name == "shown_title":
                return search_title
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
