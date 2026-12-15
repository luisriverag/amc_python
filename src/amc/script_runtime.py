"""Bounded Pascal Script host for catalog-only AMC maintenance scripts."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .model import Movie
from .scripts import ScriptInfo, ScriptMergePreview, inspect_script, preview_script_merge

_MAX_SOURCE = 32 * 1024
_TOKEN = re.compile(
    r"(?P<skip>\s+|\(\*[\s\S]*?\*\)|\{[^}]*\}|//[^\r\n]*)"
    r"|(?P<string>'(?:''|[^'\r\n])*')|(?P<int>[0-9]{1,9})"
    r"|(?P<word>[a-zA-Z_][a-zA-Z_0-9]*)|(?P<symbol>:=|<>|[(),;:.=+])"
)
# IDs from the upstream fields.pas runtime contract.
_FIELDS = {
    11: "original_title",
    12: "translated_title",
    13: "title",
    14: "director",
    15: "producer",
    16: "writer",
    17: "composer",
    18: "actors",
    19: "country",
    22: "category",
    23: "certification",
    24: "url",
    25: "description",
    26: "comments",
    34: "languages",
    35: "subtitles",
}
_FIELD_IDS = {field: index for index, field in _FIELDS.items()}
_CONSTANTS = {
    prefix + field.replace("_", ""): index
    for index, field in _FIELDS.items()
    for prefix in ("field", "f")
}
_CONSTANTS.update(fieldformattedtitle=13, fformattedtitle=13)
_PRECEDENCE = {"or": 1, "and": 2, "=": 3, "<>": 3, "+": 4}


class _Parser:
    def __init__(self, source: str) -> None:
        self.tokens: deque[str] = deque()
        position = 0
        while position < len(source):
            match = _TOKEN.match(source, position)
            if match is None:
                line = source.count("\n", 0, position) + 1
                raise ValueError(f"unsupported script syntax on line {line}")
            position = match.end()
            if match.lastgroup != "skip":
                token = match.group()
                self.tokens.append(token if match.lastgroup == "string" else token.lower())

    def peek(self) -> str:
        return self.tokens[0] if self.tokens else ""

    def take(self) -> str:
        if not self.tokens:
            raise ValueError("unexpected end of script")
        return self.tokens.popleft()

    def accept(self, token: str) -> bool:
        if self.peek() != token:
            return False
        self.take()
        return True

    def expect(self, token: str) -> None:
        if not self.accept(token):
            raise ValueError(f"expected {token!r}, found {self.peek()[:60]!r}")

    def identifier(self) -> str:
        name = self.take()
        if not re.fullmatch(r"[a-z_][a-z_0-9]*", name):
            raise ValueError(f"expected a script identifier, found {name[:60]!r}")
        return name

    def declarations(self) -> dict[str, int | str]:
        declared: dict[str, int | str] = {}
        while self.peek() not in {"begin", "procedure", "function", ")", ""}:
            names = [self.identifier()]
            while self.accept(","):
                names.append(self.identifier())
            self.expect(":")
            kind = self.take()
            if kind not in {"string", "integer"}:
                raise ValueError(f"unsupported variable type {kind[:60]!r}")
            if set(names) & declared.keys() or len(set(names)) != len(names):
                raise ValueError("duplicate script variable")
            declared.update(dict.fromkeys(names, "" if kind == "string" else 0))
            if not self.accept(";"):
                break
        return declared

    def program(self) -> tuple[dict[str, Any], dict[str, Any], Any]:
        if self.accept("program"):
            self.identifier()
            self.expect(";")
        globals_ = self.declarations() if self.accept("var") else {}
        routines: dict[str, Any] = {}
        while self.peek() in {"function", "procedure"}:
            kind = self.take()
            name = self.identifier()
            arguments = {}
            if self.accept("("):
                arguments = self.declarations()
                self.expect(")")
            if kind == "function":
                self.expect(":")
                result = self.take()
                if result not in {"string", "integer"}:
                    raise ValueError("unsupported function result type")
            self.expect(";")
            locals_ = self.declarations() if self.accept("var") else {}
            if name in routines or arguments.keys() & locals_.keys():
                raise ValueError("duplicate script declaration")
            routines[name] = (arguments, locals_, self.block())
            self.expect(";")
        body = self.block()
        self.expect(".")
        if self.tokens:
            raise ValueError("unexpected code after the end of the script")
        return globals_, routines, body

    def block(self) -> list[Any]:
        self.expect("begin")
        statements = []
        while not self.accept("end"):
            statements.append(self.statement())
            if not self.accept(";") and self.peek() != "end":
                self.expect(";")
        return statements

    def statement(self) -> Any:
        if self.peek() == "begin":
            return "block", self.block()
        if self.accept("if"):
            condition = self.expression()
            self.expect("then")
            branch = self.statement()
            fallback = self.statement() if self.accept("else") else None
            return "if", condition, branch, fallback
        if self.accept("exit"):
            return ("exit",)
        name = self.identifier()
        if self.accept(":="):
            return "assign", name, self.expression()
        return "call", name, self.arguments()

    def arguments(self) -> list[Any]:
        values = []
        if self.accept("(") and not self.accept(")"):
            values.append(self.expression())
            while self.accept(","):
                values.append(self.expression())
            self.expect(")")
        return values

    def expression(self, minimum: int = 1) -> Any:
        token = self.take()
        result: Any
        if token.startswith("'"):
            result = ("literal", token[1:-1].replace("''", "'"))
        elif token.isdecimal():
            result = ("literal", int(token))
        elif token == "(":
            result = self.expression()
            self.expect(")")
        elif token == "not":
            result = ("not", self.expression(5))
        elif self.peek() == "(":
            result = ("call", token, self.arguments())
        else:
            result = ("name", token)
        while _PRECEDENCE.get(self.peek(), 0) >= minimum:
            operator = self.take()
            result = ("binary", operator, result, self.expression(_PRECEDENCE[operator] + 1))
        return result


class ScriptCancelled(Exception):
    """The user declined a script field choice."""


class _ExitRoutine(Exception):
    pass


class _Host:
    def __init__(
        self,
        movie: Movie,
        script: ScriptInfo,
        source: str,
        selected_fields: tuple[str, ...],
        choose_field: Callable[[tuple[str, ...]], int | None] | None,
    ) -> None:
        self.globals, self.routines, self.body = _Parser(source).program()
        self.movie = movie
        self.script = script
        self.fields: dict[str, object] = {}
        self.selection = deque(selected_fields)
        self.choose_field = choose_field
        self.choices: dict[str, str] = {}
        self.steps = 0

    def tick(self) -> None:
        self.steps += 1
        if self.steps > 10_000:
            raise ValueError("script execution limit reached")

    def assign(self, local: dict[str, Any], name: str, value: Any) -> None:
        target = local if name in local or name == "result" else self.globals
        if name != "result" and name not in target:
            raise ValueError(f"unknown script variable {name!r}")
        if isinstance(value, str) and len(value) > _MAX_SOURCE:
            raise ValueError("script string size limit reached")
        target[name] = value

    def execute(self, statements: list[Any], local: dict[str, Any]) -> None:
        for node in statements:
            self.tick()
            kind, *args = node
            if kind == "exit":
                raise _ExitRoutine
            if kind == "block":
                self.execute(args[0], local)
            elif kind == "if":
                branch = args[1] if self.evaluate(args[0], local) else args[2]
                if branch is not None:
                    self.execute([branch], local)
            elif kind == "assign":
                self.assign(local, args[0], self.evaluate(args[1], local))
            else:
                self.call(args[0], args[1], local)

    def evaluate(self, node: Any, local: dict[str, Any]) -> Any:
        self.tick()
        kind, *args = node
        if kind == "literal":
            return args[0]
        if kind == "name":
            name = args[0]
            for values in (local, self.globals, _CONSTANTS, {"true": True, "false": False}):
                if name in values:
                    return values[name]
            return self.call(name, [], local)
        if kind == "call":
            return self.call(args[0], args[1], local)
        if kind == "not":
            return not self.evaluate(args[0], local)
        op, left, right = args
        a = self.evaluate(left, local)
        if op == "and":
            return bool(a and self.evaluate(right, local))
        if op == "or":
            return bool(a or self.evaluate(right, local))
        b = self.evaluate(right, local)
        if op == "+":
            if isinstance(a, str) and isinstance(b, str) and len(a) + len(b) > _MAX_SOURCE:
                raise ValueError("script string size limit reached")
            return a + b
        return a == b if op == "=" else a != b

    @staticmethod
    def field(index: int) -> str:
        if type(index) is not int or index not in _FIELDS:
            raise ValueError("unsupported AMC field")
        return _FIELDS[index]

    def call(self, name: str, arguments: list[Any], local: dict[str, Any]) -> Any:
        if name == "picktreeexec":
            if len(arguments) != 1 or arguments[0][0] != "name":
                raise ValueError("PickTreeExec requires a destination variable")
            if self.selection:
                choice = self.selection.popleft()
            elif self.choose_field is not None and self.choices:
                choices = tuple(self.choices)
                index = self.choose_field(tuple(self.choices.values()))
                if index is None:
                    raise ScriptCancelled
                if not 0 <= index < len(choices):
                    raise ValueError("invalid script field choice")
                choice = choices[index]
            else:
                raise ValueError("script requires another field choice; supply --field")
            if choice not in self.choices:
                raise ValueError("script field choice is not offered by this picker")
            self.assign(local, arguments[0][1], choice)
            return True

        values = [self.evaluate(arg, local) for arg in arguments]
        if name in self.routines:
            params, variables, body = self.routines[name]
            if len(params) != len(values):
                raise ValueError(f"wrong argument count for {name}")
            frame: dict[str, Any] = {**variables, **dict(zip(params, values, strict=True))}
            try:
                self.execute(body, frame)
            except _ExitRoutine:
                pass
            return frame.get("result")
        if name == "getfield" and len(values) == 1:
            field = self.field(values[0])
            return self.fields.get(field, getattr(self.movie, field))
        if name == "setfield" and len(values) == 2:
            field = self.field(values[0])
            value = values[1]
            if not isinstance(value, str) or len(value) > _MAX_SOURCE:
                raise ValueError("SetField requires a string within the script size limit")
            self.fields[field] = value
            return None
        if name == "cansetfield" and len(values) == 1:
            field = self.field(values[0])
            excluded = {item.casefold().replace("_", "") for item in self.script.excluded_fields}
            return field.replace("_", "") not in excluded
        if name == "picktreeclear" and not values:
            self.choices.clear()
            return None
        if name == "picktreeadd" and len(values) == 2:
            if values[1]:
                self.choices[values[1]] = values[0]
            return None
        if name == "inttostr" and len(values) == 1:
            return str(values[0])
        if name == "strtoint" and len(values) == 2:
            try:
                return int(values[0])
            except ValueError:
                return values[1]
        if name == "checkversion" and len(values) == 3:
            return tuple(values) <= (3, 5, 0)
        if name == "trim" and len(values) == 1:
            return str.strip(values[0])
        if name == "uppercase" and len(values) == 1:
            return str.upper(values[0])
        if name == "lowercase" and len(values) == 1:
            return str.lower(values[0])
        raise ValueError(f"unsupported AMC script operation: {name}")


def preview_catalog_script(
    path: Path,
    movie: Movie,
    *,
    selected_fields: tuple[str, ...] = (),
    choose_field: Callable[[tuple[str, ...]], int | None] | None = None,
) -> ScriptMergePreview:
    with path.open("rb") as stream:
        raw = stream.read(_MAX_SOURCE + 1)
    if len(raw) > _MAX_SOURCE:
        raise ValueError("script source exceeds size limit")
    try:
        source = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        source = raw.decode("cp1252")
    selections = []
    for field in selected_fields:
        if field not in _FIELD_IDS:
            raise ValueError(f"unsupported field choice: {field!r}")
        selections.append(str(_FIELD_IDS[field]))
    script = inspect_script(path)
    try:
        host = _Host(movie, script, source, tuple(selections), choose_field)
        try:
            host.execute(host.body, {})
        except _ExitRoutine:
            pass
    except RecursionError as error:
        raise ValueError("script nesting limit reached") from error
    return preview_script_merge(script, movie, fields=host.fields)
