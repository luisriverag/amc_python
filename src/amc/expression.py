"""Read and run search expressions. Nothing here knows about movies.

The language is that of Ant Movie Catalog (ExpressionParser.pas) plus the functions of AMC
Python. ``docs/search.md`` describes it. An expression becomes a tree of small functions. No
text of a person is ever run as Python code.

An operation that cannot work gives ``ERROR`` instead of a value, as in the original. It passes
through every operator except ``:``, and a movie whose result is ``ERROR`` is not found.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, NoReturn

import regex

from .expression_tokens import (
    LENGTH_LIMIT,
    QUANTIFIERS,
    SearchError,
    Token,
    literal,
    read_tokens,
)
from .expression_values import (
    COMPARISONS,
    ERROR,
    FUNCTIONS,
    ORDERED,
    Day,
    Value,
    as_text,
    calculate,
    cast,
    compare,
)
from .timed_regex import compile_timed

DEPTH_LIMIT = 30
EVAL_LIMIT = 5  # ExprMaxSubExprEval in the original.
TIME_LIMIT = 3.0  # Processor time for one search of the whole catalog.
MATCH_LIMIT = 1.0  # Time for one regular expression on one text.
_CACHE_LIMIT = 1_000


Run = Callable[["Context"], Value]


@dataclass(slots=True)
class Field:
    """A value that an expression can name. *kinds* holds the letters b, d, n and s."""

    run: Run
    kinds: str
    row: bool = False  # A field of an Extra.


@dataclass
class Context:
    """The movie being tested, and the limits of one search."""

    fields: Callable[[str], Field | None]
    suggest: Callable[[str], str] = lambda name: ""
    rows_of: Callable[[Any], Sequence[Any]] = lambda movie: ()
    data: dict[str, Any] = field(default_factory=dict)
    movie: Any = None
    row: Any = None
    _rows: Sequence[Any] | None = None
    _started: float = 0.0
    _level: int = 0
    _parsed: dict[tuple[str, bool], Node | None] = field(default_factory=dict)
    _patterns: dict[str, regex.Pattern[str] | None] = field(default_factory=dict)

    def start(self) -> None:
        self._started = time.thread_time()

    def show(self, movie: Any) -> None:
        self.movie = movie
        self.row = self._rows = None
        self._level = 0
        self.check()

    def check(self) -> None:
        if time.thread_time() - self._started > TIME_LIMIT:
            raise SearchError("This search takes too long. Use a shorter expression.")

    def rows(self) -> Sequence[Any]:
        if self._rows is None:
            self._rows = self.rows_of(self.movie)
        return self._rows

    def pattern(self, text: str) -> regex.Pattern[str] | None:
        if text not in self._patterns:
            if len(self._patterns) >= _CACHE_LIMIT:
                self._patterns.clear()
            self.check()
            try:
                self._patterns[text] = compile_timed(text, dot_all=True)
            except ValueError:
                self._patterns[text] = None
        return self._patterns[text]

    def matches(self, pattern: regex.Pattern[str], text: str) -> bool:
        try:
            return pattern.search(text, timeout=MATCH_LIMIT) is not None
        except TimeoutError as error:
            raise SearchError(
                "This regular expression takes too long: {pattern}", pattern=pattern.pattern[:80]
            ) from error

    def evaluate(self, text: str) -> Value:
        """Run text as an expression of its own, for ``(eval)``."""
        self.check()
        text = text.strip()
        if not text:
            return ""
        found = literal(text)
        if found is not None:
            return found
        if self._level >= EVAL_LIMIT:
            return ERROR
        key = text, self.row is not None
        if key not in self._parsed:
            if len(self._parsed) >= _CACHE_LIMIT:
                self._parsed.clear()
            try:
                self._parsed[key] = _Parser(text, self, in_row=key[1]).whole()
            except SearchError:
                self._parsed[key] = None
        node = self._parsed[key]
        if node is None:
            return ERROR
        self._level += 1
        try:
            return node.run(self)
        finally:
            self._level -= 1


def _row_results(context: Context, run: Run, *, until: Value = None) -> list[Value]:
    """Test the Extras of a movie, one by one. Stop after the value *until*."""
    found: list[Value] = []
    for row in context.rows():
        context.check()
        context.row = row
        found.append(run(context))
        if found[-1] is until:
            break
    context.row = None
    return found


def _any_row(run: Run) -> Run:
    def test(context: Context) -> Value:
        results = _row_results(context, run, until=True)
        if results and results[-1] is True:
            return True
        return False if not results or any(value is False for value in results) else ERROR

    return test


def _quantifier(name: str, run: Run) -> Run:
    if name == "any":
        return _any_row(run)

    def test(context: Context) -> Value:
        results = _row_results(context, run)
        matches = sum(value is True for value in results)
        if name == "count":
            return matches
        failed = sum(value is not True and value is not False for value in results)
        if name == "none":
            return False if matches else ERROR if failed and failed == len(results) else True
        if any(value is False for value in results):
            return False
        return ERROR if failed else bool(results)

    return test


@dataclass(slots=True)
class Node:
    """A part of an expression that can run. *kinds* are the types it can give."""

    run: Run
    kinds: str
    start: int
    end: int
    row: bool = False  # Needs one Extra.
    constant: bool = False
    # An empty yes/no field counts as no where a condition is expected.
    empty_is_no: bool = False


def _constant(value: Value, start: int, end: int) -> Node:
    kinds = (
        "b"
        if isinstance(value, bool)
        else "d"
        if isinstance(value, Day)
        else "s"
        if isinstance(value, str)
        else "n"
    )
    return Node(lambda _context: value, kinds, start, end, constant=True)


def _combined(run: Run, kinds: str, parts: Sequence[Node], start: int, end: int) -> Node:
    node = Node(run, kinds, start, end, row=any(part.row for part in parts))
    if all(part.constant for part in parts):
        value = run(None)  # type: ignore[arg-type]  # Constants need no movie.
        return Node(lambda _context: value, kinds, start, end, constant=True)
    return node


class _Parser:
    def __init__(self, source: str, context: Context, *, in_row: bool = False) -> None:
        if len(source) > LENGTH_LIMIT:
            raise SearchError(
                "This expression is longer than {limit} characters.", limit=f"{LENGTH_LIMIT:,}"
            )
        self.source = source
        self.context = context
        self.tokens = read_tokens(source)
        self.index = 0
        self.depth = 0
        self.in_row = in_row

    # Tokens

    @property
    def next(self) -> Token:
        return self.tokens[self.index]

    def take(self) -> Token:
        token = self.tokens[self.index]
        self.index += token.kind != "end"
        return token

    def at(self, *signs: str) -> bool:
        return self.next.kind == "sign" and self.next.value in signs

    def expect(self, sign: str, opened: Token) -> Token:
        if self.at(sign):
            return self.take()
        token = self.next
        if token.kind == "end" or sign == ",":
            text = "A comma is missing." if sign == "," else "The bracket ( is not closed with a )."
            raise SearchError(text, *((token.start,) if sign == "," else (opened.start,)))
        self.unexpected(token)

    def unexpected(self, token: Token) -> NoReturn:
        text = self.source[token.start : token.end]
        if token.kind == "end":
            raise SearchError("A value is missing at the end.", token.start)
        if token.kind == "sign":
            if token.value == ")":
                raise SearchError("There is no ( for this bracket.", token.start)
            raise SearchError(
                "A value is missing before {text}.", token.start, token.end, text=text
            )
        raise SearchError(
            "Put an operator such as = or and before {text}.", token.start, token.end, text=text
        )

    def deeper(self, token: Token) -> None:
        self.depth += 1
        if self.depth > DEPTH_LIMIT:
            raise SearchError("This expression is nested too deeply.", token.start)

    # Levels, from the lowest precedence to the highest

    def whole(self) -> Node:
        node = self.choice()
        if self.next.kind != "end":
            self.unexpected(self.next)
        return node

    def condition(self, node: Node) -> Run:
        """Check that a part can be true or false."""
        if "b" not in node.kinds:
            raise SearchError(
                "This is not a condition: {text}. Compare it with a value, such as {example}.",
                node.start,
                node.end,
                text=self.source[node.start : node.end],
                example="[Year] = 1979",
            )
        if node.row and not self.in_row:
            node.run = _any_row(node.run)
            node.row = False
        if node.empty_is_no:
            run = node.run
            return lambda context: False if (value := run(context)) == "" else value
        return node.run

    def choice(self) -> Node:
        node = self.alternatives()
        if not self.at("?", ":"):
            return node
        parts = [node]
        steps: list[tuple[bool, Run]] = []
        kinds = node.kinds
        first = node.run
        while self.at("?", ":"):
            when = self.take().value == "?"
            if when and not steps:
                first = self.condition(node)
            elif when and "b" not in kinds:
                self.condition(Node(first, kinds, node.start, parts[-1].end))
            part = self.alternatives()
            parts.append(part)
            found = part.kinds
            if part.constant and as_text(part.run(self.context)).casefold() in {"true", "false"}:
                found += "b"  # The original accepts ? "true" : "false" as a condition.
            kinds = found if when else "".join(sorted({*kinds, *found}))
            steps.append((when, part.run))

        def run(context: Context) -> Value:
            value = first(context)
            for when, step in steps:
                if when:
                    value = step(context) if value is True else ERROR
                elif value is ERROR:
                    value = step(context)
            return value

        return Node(run, kinds, node.start, parts[-1].end, row=any(part.row for part in parts))

    def alternatives(self) -> Node:
        return self.chain("or", self.conjunction, stop=True)

    def conjunction(self) -> Node:
        return self.chain("and", self.negation, stop=False)

    def chain(self, sign: str, level: Callable[[], Node], *, stop: bool) -> Node:
        """Read ``a or b or c``. It ends at the first part that is *stop*, or an error."""
        node = level()
        if not self.at(sign):
            return node
        parts = [node]
        tests = [self.condition(node)]
        while self.at(sign):
            self.take()
            parts.append(level())
            tests.append(self.condition(parts[-1]))

        def run(context: Context) -> Value:
            for test in tests:
                value = test(context)
                if value is stop:
                    return stop
                if value is not True and value is not False:
                    return ERROR
            return not stop

        return Node(run, "b", node.start, parts[-1].end, row=any(part.row for part in parts))

    def negation(self) -> Node:
        first = self.next
        count = 0
        while self.at("not"):
            self.take()
            count += 1
        node = self.comparison()
        if not count:
            return node
        test = self.condition(node)
        odd = count % 2 == 1

        def run(context: Context) -> Value:
            value = test(context)
            return value is not odd if value is True or value is False else ERROR

        return Node(run, "b", first.start, node.end, row=node.row)

    def comparison(self) -> Node:
        node = self.sum()
        while self.at("<--", "<==", *COMPARISONS):
            sign = self.take()
            right = self.sum()
            row = node.row or right.row
            run = self.match(node, right) if sign.value == "<==" else _compared(node, right, sign)
            if row and not self.in_row:
                run, row = _any_row(run), False
            node = Node(run, "b", node.start, right.end, row=row)
        return node

    def match(self, node: Node, right: Node) -> Run:
        left, pattern = node.run, right.run
        if right.constant:
            value = pattern(self.context)
            if value is ERROR:
                return pattern
            try:
                fixed = compile_timed(as_text(value), dot_all=True)
            except ValueError as error:
                raise SearchError(
                    "This regular expression is not valid: {reason}",
                    right.start,
                    right.end,
                    reason=str(error),
                ) from error

            def run_fixed(context: Context) -> Value:
                value = left(context)
                return ERROR if value is ERROR else context.matches(fixed, as_text(value))

            return run_fixed

        def run(context: Context) -> Value:
            value, text = left(context), pattern(context)
            if value is ERROR or text is ERROR:
                return ERROR
            found = context.pattern(as_text(text))
            return ERROR if found is None else context.matches(found, as_text(value))

        return run

    def sum(self) -> Node:
        return self.calculation(("+", "-"), self.product)

    def product(self) -> Node:
        return self.calculation(("*", "/", "%"), self.unary)

    def calculation(self, signs: tuple[str, ...], level: Callable[[], Node]) -> Node:
        node = level()
        if not self.at(*signs):
            return node
        parts = [node]
        used: list[str] = []
        steps: list[tuple[str, Run]] = []
        while self.at(*signs):
            sign = self.take()
            parts.append(level())
            used.append(sign.value)
            steps.append((sign.value, parts[-1].run))
            if sign.value != "+":
                for part in parts[-2:] if len(parts) == 2 else parts[-1:]:
                    self.countable(part, sign)
        first = node.run
        text = any("s" in part.kinds for part in parts) and used[-1] == "+"
        kinds = "dn" + ("s" if text else "")

        def run(context: Context) -> Value:
            value = first(context)
            for sign, step in steps:
                value = calculate(value, step(context), sign)
            return value

        return _combined(run, kinds, parts, node.start, parts[-1].end)

    def countable(self, node: Node, sign: Token) -> None:
        if node.kinds in {"s", "b"}:
            raise SearchError(
                "{sign} needs numbers: {text}. Put a name such as {quoted} between quotes, "
                "or write (int) or (float) before a text field.",
                node.start,
                node.end,
                sign=sign.value,
                text=self.source[node.start : node.end],
                quoted='"Spider-Man"',
            )

    def unary(self) -> Node:
        first = self.next
        before: list[str] = []
        depth = self.depth
        while self.next.kind == "cast" or self.at("+", "-"):
            token = self.take()
            self.deeper(token)
            before.append(token.value)
        node = self.primary()
        for kind in reversed(before):
            node = self.changed(kind, node, first)
        self.depth = depth
        return node

    def changed(self, kind: str, node: Node, first: Token) -> Node:
        inner = node.run
        if kind == "+":
            return node
        if kind == "-":
            self.countable(node, first)

            def negative(context: Context) -> Value:
                return calculate(0, inner(context), "-")

            return _combined(negative, "n", [node], first.start, node.end)
        if kind == "eval":

            def evaluated(context: Context) -> Value:
                value = inner(context)
                if value is None or isinstance(value, str):
                    return value if isinstance(value, Day) else context.evaluate(as_text(value))
                return value

            return Node(evaluated, "bdns", first.start, node.end, row=node.row)
        empty_is_no = kind == "bool" and node.empty_is_no

        def changed(context: Context) -> Value:
            value = inner(context)
            return False if empty_is_no and value == "" else cast(value, kind)

        kinds = {"bool": "b", "date": "d", "string": "s"}.get(kind, "n")
        return _combined(changed, kinds, [node], first.start, node.end)

    def primary(self) -> Node:
        token = self.next
        if token.kind == "end" or token.kind == "sign" and token.value != "(":
            self.missing(token)
        self.take()
        if token.kind == "sign":
            self.deeper(token)
            node = self.choice()
            closed = self.expect(")", token)
            self.depth -= 1
            node.start, node.end = token.start, closed.end
            return node
        if token.kind == "name":
            return self.function(token)
        if token.kind == "field":
            return self.field(token)
        if token.kind == "text":
            return _constant(token.value, token.start, token.end)
        # Words without quotes are text, as in the original: [Director] = Ridley Scott
        last = token
        words = token.kind == "word"
        index = self.index
        while self.tokens[index].kind in {"word", "value"}:
            words = words or self.tokens[index].kind == "word"
            last = self.tokens[index]
            index += 1
        if not words:
            return _constant(token.value, token.start, token.end)
        self.index = index
        if self.at("("):
            raise SearchError(
                "There is no function {name}. Put text between double quotes.",
                last.start,
                last.end,
                name=self.source[last.start : last.end],
            )
        return _constant(self.source[token.start : last.end], token.start, last.end)

    def missing(self, token: Token) -> NoReturn:
        before = self.tokens[self.index - 1] if self.index else None
        if before is None or token.kind == "sign" and before.value != "(" and token.value != ")":
            self.unexpected(token)
        text = self.source[before.start : before.end]
        raise SearchError("A value is missing after {text}.", before.start, before.end, text=text)

    def field(self, token: Token) -> Node:
        found = self.context.fields(token.value)
        if found is None:
            close = self.context.suggest(token.value)
            text = "Unknown search field [{name}]."
            if close:
                text = "Unknown search field [{name}]. Did you mean [{close}]?"
            raise SearchError(text, token.start, token.end, name=token.value, close=close)
        return Node(
            found.run,
            found.kinds,
            token.start,
            token.end,
            row=found.row,
            empty_is_no=set(found.kinds) == {"b", "s"},
        )

    def function(self, token: Token) -> Node:
        opened = self.take()
        self.deeper(token)
        name = token.value
        if name in QUANTIFIERS:
            node = self.quantified(token, opened)
        elif name == "if":
            node = self.if_function(token, opened)
        else:
            node = self.plain_function(token, opened)
        self.depth -= 1
        return node

    def quantified(self, token: Token, opened: Token) -> Node:
        name = token.value
        if self.in_row:
            raise SearchError(
                "{name} cannot be inside any, all, none or count.",
                token.start,
                token.end,
                name=name,
            )
        if name == "count" and self.at(")"):
            run: Run = lambda context: len(context.rows())  # noqa: E731
        else:
            self.in_row = True
            test = self.condition(self.choice())
            self.in_row = False
            run = _quantifier(name, test)
        closed = self.expect(")", opened)
        return Node(run, QUANTIFIERS[name], token.start, closed.end)

    def if_function(self, token: Token, opened: Token) -> Node:
        condition = self.choice()
        test = self.condition(condition)
        self.expect(",", opened)
        yes = self.choice()
        self.expect(",", opened)
        no = self.choice()
        closed = self.expect(")", opened)

        def run(context: Context) -> Value:
            value = test(context)
            if value is True:
                return yes.run(context)
            return no.run(context) if value is False else ERROR

        kinds = "".join(sorted({*yes.kinds, *no.kinds}))
        row = condition.row or yes.row or no.row
        return Node(run, kinds, token.start, closed.end, row=row)

    def plain_function(self, token: Token, opened: Token) -> Node:
        function = FUNCTIONS[token.value]
        parts: list[Node] = []
        if not self.at(")"):
            parts.append(self.choice())
            while self.at(","):
                self.take()
                parts.append(self.choice())
        closed = self.expect(")", opened)
        if not function.least <= len(parts) <= function.most:
            text = (
                "{name} needs one value between its brackets."
                if function.most == 1
                else "{name} needs empty brackets."
                if function.most == 0
                else "{name} needs two or more values, separated by commas."
            )
            raise SearchError(text, token.start, closed.end, name=token.value)
        runs = [part.run for part in parts]
        call = function.call

        def run(context: Context) -> Value:
            values = [part(context) for part in runs]
            return ERROR if ERROR in values else call(*values)

        row = any(part.row for part in parts)
        return Node(run, function.kinds, token.start, closed.end, row=row)


def _compared(node: Node, right: Node, sign_token: Token) -> Run:
    left, other, sign = node.run, right.run, sign_token.value
    if right.constant:
        fixed = other(None)  # type: ignore[arg-type]
        if type(fixed) is str and sign != "<--":
            key, test = fixed.casefold(), COMPARISONS[sign]
            ordered = sign in ORDERED

            def run_text(context: Context) -> Value:
                value = left(context)
                if value is ERROR:
                    return ERROR
                if value is None:
                    return False if ordered else test("", key)
                return test(str(value).casefold(), key)

            return run_text
        if type(fixed) is str:
            part = fixed.casefold()

            def run_contains(context: Context) -> Value:
                value = left(context)
                return ERROR if value is ERROR else part in as_text(value).casefold()

            return run_contains
    return lambda context: compare(left(context), other(context), sign)


def parse(source: str, context: Context) -> Run:
    """Read a whole expression that must be a condition. Raise SearchError when it is wrong."""
    try:
        parser = _Parser(source, context)
        test = parser.condition(parser.whole())
    except RecursionError as error:
        raise SearchError("This expression is nested too deeply.") from error

    def run(current: Context) -> bool:
        value = test(current)
        # The original also accepts the text "true", such as from [Checked] ? "true" : "false".
        return value is True or isinstance(value, str) and value.casefold() == "true"

    return run


def close_name(name: str, names: Iterable[str]) -> str:
    """Return the known name that a mistyped one probably meant, or empty text."""
    from difflib import get_close_matches

    known = {item.casefold(): item for item in names}
    found = get_close_matches(name.casefold().replace(" ", ""), known, n=1, cutoff=0.6)
    return known[found[0]] if found else ""
