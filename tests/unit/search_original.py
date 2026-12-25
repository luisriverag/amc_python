"""ExpressionParser.pas of Ant Movie Catalog, written again line by line in Python.

It works on strings as the original does, and shares nothing with ``amc.expression``. Windows
uses the date format yyyy-mm-dd here. :class:`Different` marks the cases of
``docs/search.md#differences-from-the-original`` where AMC Python does something else on purpose.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

NONE, STRING, BOOLEAN, DATE, INTEGER, FLOAT = "none", "string", "boolean", "date", "int", "float"
LEFT_TO_RIGHT = (
    ("?", ":"),
    (" or ",),
    (" and ",),
    (" not ",),
    ("<--", "<==", ">=", "<=", "<>", "=", ">", "<"),
    ("+", "-"),
    ("*", "/", "%"),
)
CASTS = ("(bool)", "(date)", "(int)", "(float)", "(string)", "(eval)")
MAX_INT = 2147483647


class Different(Exception):
    """AMC Python gives another result here on purpose."""


def to_date(text):
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    try:
        return date(*map(int, match.groups())) if match else None
    except ValueError:
        return None


def to_int(text):
    number = int(text) if re.fullmatch(r"\s*[+-]?\d+", text) else None
    return number if number is not None and abs(number) <= MAX_INT else None


def to_float(text):
    text = text.replace(",", ".").strip()
    return float(text) if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", text) else None


def type_of(text):
    if text.lower() in {"true", "false"}:
        return BOOLEAN
    if to_date(text):
        return DATE
    if to_int(text) is not None:
        return INTEGER
    return FLOAT if to_float(text) is not None else STRING


class Expression:
    """TExpression. *variables* gives the text and type of each field."""

    def __init__(self, text, variables, level=0):
        self.variables, self.level = variables, level
        self.value, self.type = text.strip(), NONE
        self.operator = self.left = self.right = None
        self.variable = False
        self.prepare()

    def prepare(self):
        s = self.value
        if not s:
            return
        parentheses = quotes = 0
        while s and s[0] == "(" and s[-1] == ")" and s.lower() not in CASTS:
            parentheses = quotes = 0
            for char in s[1:-1]:
                if char == "(" and not quotes:
                    parentheses += 1
                elif char == ")" and not quotes:
                    parentheses -= 1
                    if parentheses < 0:
                        break
                elif char == '"':
                    quotes = 1 - quotes
            if parentheses or quotes:
                break
            s = s[1:-1].strip()
        self.value = s
        if not s:
            return
        padded = f" {s} "
        for group in LEFT_TO_RIGHT:
            found, parentheses, quotes = self.search_backwards(padded, group)
            if found is None:
                return  # A bracket is wrong.
            if found:
                return
        found, parentheses, quotes = self.search_casts(padded)
        if found is None or found or parentheses or quotes:
            return
        if s[0] == '"' and s[-1] == '"':
            self.value = s[1:-1].replace('""', '"')
            self.type = DATE if to_date(self.value) else STRING
        elif s[0] == "[" and s[-1] == "]" and s[1:-1] in self.variables:
            self.value, self.variable, self.type = s[1:-1], True, "variable"
        else:
            self.type = type_of(s)

    def search_backwards(self, s, group):
        parentheses = quotes = 0
        for i in range(len(s), 0, -1):
            char = s[i - 1]
            if char == ")" and not quotes:
                if not parentheses and self.check(s, i, group, True):
                    return True, 0, 0
                parentheses += 1
            elif char == "(" and not quotes:
                parentheses -= 1
                if parentheses < 0:
                    return None, 0, 0
            elif char == '"':
                quotes = 1 - quotes
            elif not parentheses and not quotes and self.check(s, i, group, True):
                return True, 0, 0
        return False, parentheses, quotes

    def search_casts(self, s):
        parentheses = quotes = 0
        for i in range(1, len(s) + 1):
            char = s[i - 1]
            if char == "(" and not quotes:
                if not parentheses and self.check(s, i, CASTS, False):
                    return True, 0, 0
                parentheses += 1
            elif char == ")" and not quotes:
                parentheses -= 1
                if parentheses < 0:
                    return None, 0, 0
            elif char == '"':
                quotes = 1 - quotes
        return False, parentheses, quotes

    def check(self, s, i, group, backwards):
        """CheckOperators."""
        for token in group:
            start = i - len(token) if backwards else i - 1
            if start < 0 or s[start : start + len(token)].lower() != token:
                continue
            left = Expression(s[:start], self.variables, self.level)
            right = Expression(s[start + len(token) :], self.variables, self.level)
            operand = "right" if token == " not " or token in CASTS else "both"
            empty_left = left.operator is None and left.type == NONE
            empty_right = right.operator is None and right.type == NONE
            # Pascal's "and" binds before "or" in these two tests, exactly as in the source.
            wrong_left = (left.operator is None and token != ":" and empty_left) and (
                operand == "both"
            )
            wrong_left = wrong_left or (left.type != NONE and operand == "right")
            wrong_right = right.operator is None and token != "?" and empty_right
            if operand == "right" and empty_left and left.value:
                raise Different("unusable text before not or a cast, which the original ignores")
            if not (wrong_left or wrong_right):
                self.operator, self.left, self.right = token.strip(), left, right
            return True
        return False

    def eval(self):
        if self.operator:
            left, right, name = self.left, self.right, self.operator
            if name == "?":
                (a, type_a), (b, type_b) = left.eval(), right.eval()
                if NONE not in (type_a, type_b) and type_a == BOOLEAN and a.lower() == "true":
                    return b, type_b
                return "", NONE
            if name == ":":
                first = left.eval()
                return right.eval() if first[1] == NONE else first
            if name in {"or", "and"}:
                value, kind = left.eval()
                if kind == BOOLEAN and (value.lower() == "true") == (name == "and"):
                    value, kind = right.eval()
                return (value, kind) if kind == BOOLEAN else ("", NONE)
            if name == "not":
                value, kind = right.eval()
                if kind != BOOLEAN:
                    return "", NONE
                return ("false" if value.lower() == "true" else "true"), BOOLEAN
            if name in CASTS:
                return self.cast(name, *right.eval())
            a, b = left.eval(), right.eval()
            if NONE in (a[1], b[1]):
                return "", NONE
            if name in "+-*/%":
                return arithmetic(name, *a, *b)
            result = compare(name, *a, *b)
            return ("", NONE) if result is None else ("true" if result else "false", BOOLEAN)
        if self.variable:
            value, kind = self.variables[self.value]
            fits = {BOOLEAN: {BOOLEAN}, DATE: {DATE}, INTEGER: {INTEGER}, FLOAT: {FLOAT, INTEGER}}
            return value, kind if kind == STRING or type_of(value) in fits[kind] else STRING
        return self.value, self.type

    def cast(self, name, value, kind):
        if kind == NONE:
            return "", NONE
        if name == "(string)":
            return value, STRING
        if name == "(eval)":
            if kind == STRING and not value.strip():
                return "", STRING
            if to_date(value):
                raise Different("(eval) of a date")
            level = self.level + 1
            return Expression(value, self.variables if level <= 5 else {}, level).eval()
        if name == "(int)" and to_int(value) is None and to_float(value) is not None:
            return str(int(to_float(value))), INTEGER
        found = {
            "(bool)": (BOOLEAN, value.lower() in {"true", "false"}),
            "(date)": (DATE, to_date(value)),
            "(int)": (INTEGER, to_int(value) is not None),
            "(float)": (FLOAT, to_float(value) is not None),
        }[name]
        return (value, found[0]) if found[1] else ("", NONE)


def compare(name, a, type_a, b, type_b):
    types = {type_a, type_b}
    if types == {BOOLEAN}:
        if name not in {"=", "<>"}:
            raise Different("ordering yes and no")
        return ((a.lower() == "true") == (b.lower() == "true")) == (name == "=")
    if STRING not in types and name in {"<--", "<=="}:
        raise Different("contains without text")
    if types == {DATE}:
        x, y = to_date(a), to_date(b)
    elif types <= {INTEGER, FLOAT}:
        x, y = to_float(a), to_float(b)
    elif STRING in types:
        x, y = a.lower(), b.lower()
        if name == "<--":
            return y in x
        if name == "<==":
            try:
                return re.search(b, a, re.DOTALL) is not None
            except re.error:
                return None
    else:
        raise Different("comparing different types")
    return {
        "=": x == y,
        "<>": x != y,
        ">": x > y,
        "<": x < y,
        ">=": x >= y,
        "<=": x <= y,
    }[name]


def arithmetic(name, a, type_a, b, type_b):
    types = {type_a, type_b}
    if types == {DATE, INTEGER}:
        if type_a == INTEGER and name == "-":
            raise Different("a number minus a date")
        day, number = (a, b) if type_a == DATE else (b, a)
        if name not in "+-":
            return "", NONE
        moved = to_date(day) + timedelta(days=int(number) if name == "+" else -int(number))
        return moved.isoformat(), DATE
    if types == {INTEGER}:
        x, y = int(a), int(b)
        if name in "/%":
            if not y:
                return "", NONE  # Delphi stops with EDivByZero.
            quotient = abs(x) // abs(y) * (-1 if (x < 0) != (y < 0) else 1)
            result = quotient if name == "/" else x - y * quotient
        else:
            result = {"+": x + y, "-": x - y, "*": x * y}[name]
        if abs(result) > MAX_INT:
            raise Different("numbers above 32 bits")
        return str(result), INTEGER
    if types <= {INTEGER, FLOAT}:
        x, y = to_float(a), to_float(b)
        if name == "%":
            if x != int(x) or y != int(y) or not y:
                return "", NONE
            return arithmetic("%", str(int(x)), INTEGER, str(int(y)), INTEGER)
        if name == "/" and not y:
            return "", NONE
        result = {"+": x + y, "-": x - y, "*": x * y, "/": x / y if y else 0}[name]
        return f"{result:.15g}", FLOAT
    if STRING in types and name == "+":
        return a + b, STRING
    if types == {DATE} and name == "-":
        raise Different("days between two dates")
    return "", NONE


def matches(text, variables):
    """EvalAsBoolean."""
    value, kind = Expression(text, variables).eval()
    return kind != NONE and value.lower() == "true"
