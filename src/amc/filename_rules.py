"""Turn file names into titles with an ordered list of replacements."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .timed_regex import compile_timed, replace_timed

RULE_LIMIT = 200
PATTERN_LENGTH = 256
_NAME_LENGTH = 300
_RULE_FILE_LIMIT = 256 * 1024
# The original program marks a regular expression this way, in its settings and its files.
_MARK = "::>"
_NOTE = re.compile(r"\s+#.*$")
_CASE = "(?-i)"


@dataclass(frozen=True, slots=True)
class FilenameRule:
    """Replace every match of *find*. Plain text ignores upper and lower case."""

    find: str
    replace: str = ""
    pattern: bool = False


def _compiled(rule: FilenameRule) -> tuple[Any, str]:
    if not rule.find or len(rule.find) > PATTERN_LENGTH or len(rule.replace) > PATTERN_LENGTH:
        raise ValueError(f"Enter 1 to {PATTERN_LENGTH} characters to find.")
    if not (rule.find + rule.replace).isprintable():
        raise ValueError("A replacement cannot hold line breaks or control characters.")
    if not rule.pattern:
        return compile_timed(re.escape(rule.find), ignore_case=True), rule.replace.replace(
            "\\", r"\\"
        )
    # A note can follow the expression, such as "dvd.* # Remove the disc type".
    text = _NOTE.sub("", rule.find)
    exact = text.startswith(_CASE)
    try:
        found = compile_timed(text.removeprefix(_CASE), ignore_case=not exact)
    except ValueError as error:
        raise ValueError(f"This expression is not valid: {rule.find} ({error})") from error
    replacement = re.sub(r"\$(\d)", r"\\g<\1>", rule.replace.replace("\\", r"\\"))
    if any(int(number) > found.groups for number in re.findall(r"\$(\d)", rule.replace)):
        raise ValueError(f"The replacement uses a group that is not there: {rule.replace}")
    return found, replacement


def check_rules(rules: Iterable[FilenameRule]) -> tuple[FilenameRule, ...]:
    rules = tuple(rules)
    if len(rules) > RULE_LIMIT:
        raise ValueError(f"Keep up to {RULE_LIMIT} replacements.")
    for rule in rules:
        _compiled(rule)
    return rules


def clean_filename(name: str, rules: Iterable[FilenameRule]) -> str:
    """Return the title for a file name. A name that would become blank stays as it was."""
    text = name[:_NAME_LENGTH]
    for rule in rules:
        found, replacement = _compiled(rule)
        text = replace_timed(found, replacement, text)[0][: 4 * _NAME_LENGTH]
    return " ".join(text.split()) or name


def parse_rules(text: str) -> tuple[FilenameRule, ...]:
    """Read one replacement per line, as ``find=replace``. A mark starts an expression.

    The original program saves its list in this form.
    """
    rules = []
    for line in text.splitlines():
        if not line.strip():
            continue
        find, separator, replacement = line.partition("=")
        if not separator:
            raise ValueError(f"Write each replacement as find=replace: {line[:60]}")
        if find.startswith(_MARK):
            rules.append(
                FilenameRule(find.removeprefix(_MARK), replacement.removeprefix(_MARK), True)
            )
        else:
            rules.append(FilenameRule(find, replacement))
    return check_rules(rules)


def format_rules(rules: Iterable[FilenameRule]) -> str:
    lines = []
    for rule in rules:
        # Read the line back at its first equals sign.
        find = rule.find.replace("=", r"\x3d") if rule.pattern else rule.find
        if "=" in find:
            raise ValueError(f"The file format cannot hold = in the text to find: {rule.find}")
        mark = _MARK if rule.pattern else ""
        group = _MARK if rule.pattern and "$" in rule.replace else ""
        lines.append(f"{mark}{find}={group}{rule.replace}")
    return "\n".join(lines) + ("\n" if lines else "")


def read_rules(path: Path) -> tuple[FilenameRule, ...]:
    """Read a list of replacements from a text file. The original writes Windows-1252."""
    if path.stat().st_size > _RULE_FILE_LIMIT:
        raise ValueError("The file with replacements is too large.")
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", "replace")
    return parse_rules(text)


def _standard() -> tuple[FilenameRule, ...]:
    """Return the list of the original program."""
    expressions = (
        (r"^(.*)$ # Add a space at both ends", " $1 "),
        (r"www\.([a-z0-9]*)(-[a-z0-9]+)?(\.[a-z]+)?[ ]+ # Remove a web address", ""),
        (r"([a-z0-9]*)(-[a-z0-9]+)?\.(com|net|org)[ ]+ # Remove a web address", ""),
        (r"\[.*\] # Remove text in brackets", " "),
        (r"\(.*\).* # Remove text in parentheses and what follows", " "),
        (r"[-_.,()\[\]&+] # Replace signs with spaces", " "),
        (r"(cd|dvd|xvid|divx)[0-9]{1,3} # Remove a disk number", " "),
        (r"\s([1-2][0-9]{3})\s.* # Remove a year and what follows", " "),
        (r" dvd.* # Remove the source and what follows", " "),
        *(
            (f" {word}.*", " ")
            for word in (
                *("hd", "bd", "bluray", "brrip", "webrip", "divx", "xvid", "x264", "h264"),
                *("avc ", "r5", "r6", "720p", "1080p", "3d ", "mp3", "aac", "ac3", "dts"),
            )
        ),
    )
    words = (
        *("multi", "vost", "vo", "subbed", "subforced", "vff", "vfq", "fr", "french"),
        *("truefrench", "tf", "vostfr", "english", "spanish", "german", "swedish", "extended"),
        *("edition", "uncut", "director's", "director", "cut", "dc", "remastered", "unrated"),
        *("limited", "festival", "int", "internal", "dubbed", "repack", "rerip", "real"),
        *("proper", "fixed", "stv", "ws", "1cd"),
    )
    return (
        *(FilenameRule(find, text, True) for find, text in expressions),
        *(FilenameRule(f" {word} ", " ") for word in words),
        FilenameRule(r"(?-i)([a-z])([A-Z]) # Split joined words", "$1 $2", True),
    )


STANDARD_RULES = _standard()


def rules_from(records: object) -> tuple[FilenameRule, ...]:
    """Read stored replacements. Leave out damaged ones. Without a list, use the standard one."""
    if not isinstance(records, list):
        return STANDARD_RULES
    found: list[FilenameRule] = []
    for record in records[:RULE_LIMIT]:
        if not isinstance(record, dict):
            continue
        find, text, pattern = (record.get(key) for key in ("find", "replace", "pattern"))
        if isinstance(find, str) and isinstance(text, str) and isinstance(pattern, bool):
            try:
                found += check_rules([FilenameRule(find, text, pattern)])
            except ValueError:
                continue
    return tuple(found)
