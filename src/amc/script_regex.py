"""Bounded regular expressions with the TRegExpr dialect used by AMC scripts."""

from __future__ import annotations

import time

import regex

_MAX_PATTERN = 4096
_MAX_REPEAT = 1000
_MAX_EXPANSION = 10_000
TIME_LIMIT = 2.0
_WORD = "0-9A-Za-z_"
_CLASSES = {"d": "0-9", "w": _WORD, "s": r" \t\n\r\f"}
_CONTROLS = {"t": r"\t", "n": r"\n", "r": r"\r", "f": r"\f", "a": r"\x07", "e": r"\x1B"}
_BOUNDARY = f"(?:(?<=[{_WORD}])(?![{_WORD}])|(?<![{_WORD}])(?=[{_WORD}]))"
_INSIDE = f"(?:(?<=[{_WORD}])(?=[{_WORD}])|(?<![{_WORD}])(?![{_WORD}]))"


class ScriptRegexTimeout(ValueError):
    """A script used its whole allowance for regular expressions."""


def _translate(pattern: str, modifiers: dict[str, bool]) -> str:
    """Return an equivalent expression, or raise ValueError when it is not supported.

    TRegExpr differs from Python in its defaults: a dot matches line breaks, `$`
    matches only the very end, and the `g` modifier can make every repeat lazy.
    """
    if len(pattern) > _MAX_PATTERN:
        raise ValueError("expression is too long")
    flags = dict(modifiers)
    scopes: list[dict[str, bool]] = []
    output: list[str] = []
    position = 0
    # Nested counted repeats multiply while compiling, before a timeout can apply.
    weights = [0]
    last = 0

    def escape(at: int, *, in_class: bool) -> tuple[str, int]:
        if at + 1 >= len(pattern):
            raise ValueError("trailing backslash")
        char = pattern[at + 1]
        if char == "x":
            if pattern[at + 2 : at + 3] == "{":
                end = pattern.find("}", at)
                digits, after = pattern[at + 3 : end], end + 1
                if end < 0:
                    raise ValueError("unfinished hexadecimal escape")
            else:
                digits, after = pattern[at + 2 : at + 4], at + 4
            code = int(digits, 16) if digits.isalnum() else -1
            if not 0 <= code <= 0x10FFFF:
                raise ValueError("invalid hexadecimal escape")
            return regex.escape(chr(code), special_only=False), after
        if char in _CONTROLS:
            return _CONTROLS[char], at + 2
        if char.lower() in _CLASSES:
            body = _CLASSES[char.lower()]
            if in_class:
                return (body if char.islower() else f"[^{body}]"), at + 2
            return f"[{'' if char.islower() else '^'}{body}]", at + 2
        if not in_class:
            if char == "b":
                return _BOUNDARY, at + 2
            if char == "B":
                return _INSIDE, at + 2
            if char in "AZ":
                return rf"\{char}", at + 2
            if char in "123456789":
                return rf"(?:\{char})", at + 2
        return regex.escape(char, special_only=False), at + 2

    while position < len(pattern):
        char = pattern[position]
        if char not in "()*+?{|":
            weights[-1] += 1
            last = 1
        if char == "\\":
            piece, position = escape(position, in_class=False)
            output.append(piece)
        elif char == "[":
            position += 1
            body = "["
            if pattern[position : position + 1] == "^":
                body += "^"
                position += 1
            first = True
            while first or pattern[position : position + 1] != "]":
                if position >= len(pattern):
                    raise ValueError("unfinished character class")
                item = pattern[position]
                if item == "\\":
                    piece, position = escape(position, in_class=True)
                    body += piece
                else:
                    # A bare hyphen keeps its range meaning. Everything else is literal.
                    body += item if item.isalnum() or item == "-" else "\\" + item
                    position += 1
                first = False
            output.append(body + "]")
            position += 1
        elif char == "(":
            if pattern.startswith("(?#", position):
                end = pattern.find(")", position)
                if end < 0:
                    raise ValueError("unfinished comment")
                position = end + 1
                continue
            opening = next(
                (
                    o
                    for o in ("(?:", "(?=", "(?!", "(?<=", "(?<!")
                    if pattern.startswith(o, position)
                ),
                "",
            )
            if not opening and pattern.startswith("(?", position):
                end = pattern.find(")", position)
                _set_modifiers(flags, pattern[position + 2 : end] if end > 0 else "?")
                position = end + 1
                continue
            scopes.append(dict(flags))
            weights.append(1)
            output.append(opening or "(")
            position += len(opening) or 1
        elif char == ")":
            if not scopes:
                raise ValueError("unmatched parenthesis")
            flags = scopes.pop()
            last = weights.pop()
            weights[-1] += last
            output.append(")")
            position += 1
        elif char in "*+?" or (
            repeat := regex.match(r"\{(\d+)(?:,(\d*))?\}", pattern, pos=position)
        ):
            if char in "*+?":
                token = char
            else:
                assert repeat is not None
                if any(int(count) > _MAX_REPEAT for count in repeat.groups() if count):
                    raise ValueError("repeat count is too large")
                token = repeat[0]
                count = max(int(value) for value in repeat.groups() if value)
                weights[-1] += last * max(count - 1, 0)
                last *= max(count, 1)
                if weights[-1] > _MAX_EXPANSION:
                    raise ValueError("nested repeats are too large")
            position += len(token)
            lazy = pattern[position : position + 1] == "?"
            if pattern[position : position + 1] == "+":
                raise ValueError("nested repeat")
            position += lazy
            output.append(token + ("?" if lazy or not flags["g"] else ""))
        else:
            position += 1
            if char == "^":
                output.append(r"(?:\A|(?<=\n)|(?<=\r)(?!\n))" if flags["m"] else r"\A")
            elif char == "$":
                output.append(r"(?:\Z|(?=\r)|(?<!\r)(?=\n))" if flags["m"] else r"\Z")
            elif char == ".":
                output.append(r"[\s\S]" if flags["s"] else r"[^\r\n]")
            elif char == "|":
                output.append("|")
            elif flags["x"] and char.isspace():
                continue
            elif flags["x"] and char == "#":
                while position < len(pattern) and pattern[position] not in "\r\n":
                    position += 1
            else:
                literal = regex.escape(char, special_only=False)
                output.append(f"(?i:{literal})" if flags["i"] and char.isalpha() else literal)
            continue
    if scopes:
        raise ValueError("unmatched parenthesis")
    return "".join(output)


def _set_modifiers(flags: dict[str, bool], text: str) -> None:
    enabled = True
    for char in text:
        if char in "+-":
            enabled = char == "+"
        elif char.lower() in flags:
            flags[char.lower()] = enabled
        else:
            raise ValueError("unknown modifier")


class ScriptRegex:
    """The single regular expression object that AMC shares with a script.

    Invalid expressions report failure to the script, as in AMC. Only the time
    allowance stops the run.
    """

    def __init__(self, output_limit: int) -> None:
        self.output_limit = output_limit
        self.modifiers = {"i": False, "r": True, "s": True, "g": True, "m": False, "x": False}
        self.source = ""
        self.compiled: tuple[str, tuple[bool, ...], regex.Pattern[str]] | None = None
        self.text = ""
        self.found: regex.Match[str] | None = None
        self.remaining = TIME_LIMIT

    def set_modifiers(self, text: str) -> bool:
        updated = dict(self.modifiers)
        try:
            _set_modifiers(updated, text)
        except ValueError:
            return False
        self.modifiers = updated
        return True

    def set(self, source: str) -> bool:
        self.source = source
        self.found = None
        return self._pattern() is not None

    def _pattern(self) -> regex.Pattern[str] | None:
        key = tuple(self.modifiers.values())
        if self.compiled and self.compiled[:2] == (self.source, key):
            return self.compiled[2]
        if not self.source:
            return None
        started = time.monotonic()
        try:
            flags = regex.VERSION1 | (regex.IGNORECASE if self.modifiers["i"] else 0)
            compiled = regex.compile(_translate(self.source, self.modifiers), flags)
        except (ValueError, regex.error, OverflowError, RecursionError):
            return None
        finally:
            self._spend(started)
        self.compiled = (self.source, key, compiled)
        return compiled

    def _spend(self, started: float) -> None:
        self.remaining -= time.monotonic() - started
        if self.remaining <= 0:
            raise ScriptRegexTimeout("script regular expression time limit reached")

    def _search(self, text: str, position: int) -> regex.Match[str] | None:
        pattern = self._pattern()
        if pattern is None or position > len(text):
            return None
        started = time.monotonic()
        try:
            return pattern.search(text, pos=position, timeout=self.remaining)
        except TimeoutError as error:
            raise ScriptRegexTimeout("script regular expression time limit reached") from error
        finally:
            self._spend(started)

    def execute(self, text: str, position: int = 0) -> bool:
        self.text = text
        self.found = self._search(text, position)
        return self.found is not None

    def execute_position(self, position: int) -> bool:
        return position >= 1 and self.execute(self.text, position - 1)

    def execute_next(self) -> bool:
        if self.found is None:
            return False
        end = self.found.end() + (self.found.end() == self.found.start())
        return self.execute(self.text, end)

    def group(self, index: int) -> str:
        return (self.found[index] or "") if self._valid(index) and self.found else ""

    def _valid(self, index: int) -> bool:
        return self.found is not None and 0 <= index <= self.found.re.groups

    def position(self, index: int) -> int:
        if not self._valid(index) or self.found is None or self.found.start(index) < 0:
            return -1
        return self.found.start(index) + 1

    def length(self, index: int) -> int:
        if not self._valid(index) or self.found is None or self.found.start(index) < 0:
            return -1
        return self.found.end(index) - self.found.start(index)

    def group_count(self) -> int:
        """Return the last numbered group that took part, or -1 without a match."""
        if self.found is None:
            return -1
        return max(
            (index for index in range(self.found.re.groups + 1) if self.found.start(index) >= 0),
            default=-1,
        )

    def substitute(self, template: str) -> str:
        return self._expand(self.found, template) if self.found is not None else ""

    def _expand(self, found: regex.Match[str], template: str) -> str:
        output: list[str] = []
        size = 0
        case = ""
        for token in regex.finditer(
            r"[$\\]([0-9])|\$\{([0-9]{1,2}|&)\}|\$(&)|\\([\s\S])|([\s\S])", template
        ):
            digit, braced, whole, escaped, literal = token.groups()
            reference = digit or braced or whole
            if reference:
                index = 0 if reference == "&" else int(reference)
                text = (found[index] or "") if index <= found.re.groups else ""
            elif escaped and escaped in "LUlu":
                case = escaped
                continue
            else:
                text = "\r\n" if escaped == "n" else escaped or literal
            if text and case:
                if case in "LU":
                    text = text.lower() if case == "L" else text.upper()
                else:
                    first = text[0].lower() if case == "l" else text[0].upper()
                    text, case = first + text[1:], ""
            size += len(text)
            if size > self.output_limit:
                raise ValueError("script string size limit reached")
            output.append(text)
        return "".join(output)

    def replace(self, text: str, replacement: str, substitute: bool) -> str:
        if self._pattern() is None:
            return ""
        output: list[str] = []
        size = position = copied = 0
        while (found := self._search(text, position)) is not None:
            value = self._expand(found, replacement) if substitute else replacement
            output += (text[copied : found.start()], value)
            size += found.start() - copied + len(value)
            if size > self.output_limit:
                raise ValueError("script string size limit reached")
            copied = found.end()
            position = copied + (found.end() == found.start())
        output.append(text[copied:])
        if size + len(text) - copied > self.output_limit:
            raise ValueError("script string size limit reached")
        return "".join(output)
