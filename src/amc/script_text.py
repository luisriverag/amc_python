"""Text and number behavior that AMC scripts inherit from Delphi."""

from __future__ import annotations

import math
import re
from html.entities import html5

# AMC scripts are Windows text in the language of their author. The compiled program
# compared bytes, so the script and the page only match in the author's code page.
_CODE_PAGES = {
    **dict.fromkeys(("CS", "CZ", "HR", "HU", "PL", "RO", "SK", "SL"), "cp1250"),
    **dict.fromkeys(("BG", "MK", "RU", "SR", "UA", "UK"), "cp1251"),
    **dict.fromkeys(("EL", "GR"), "cp1253"),
    "TR": "cp1254",
    **dict.fromkeys(("HE", "IL"), "cp1255"),
}
DEFAULT_CODE_PAGE = "cp1252"
ANSI_CHARACTERS = frozenset(
    char
    for page in {DEFAULT_CODE_PAGE, *_CODE_PAGES.values()}
    for char in bytes(range(256)).decode(page, errors="ignore")
)
_INT32 = 2**31
_INTEGER = re.compile(r" *([+-]?)(?:(?:\$|0?[xX])([0-9A-Fa-f]+)|([0-9]+))")
_FLOAT = re.compile(r" *[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_ENTITY = re.compile(r"&(#?[0-9A-Za-z]{1,32});")


def code_page(source: str) -> str | None:
    """Return the Windows code page for the language in a script header, if it names one."""
    match = re.search(r"^Language=([^\r\n]*)", source[:16_384], re.M | re.I)
    for language in re.split(r"[^A-Za-z]+", match[1].upper()) if match else ():
        if language in _CODE_PAGES:
            return _CODE_PAGES[language]
    return DEFAULT_CODE_PAGE if match and match[1].strip() else None


def _byte(char: str, page: str) -> int | None:
    try:
        return char.encode(page)[0]
    except UnicodeEncodeError:
        # Python keeps no character for a few bytes. They travel as control codes.
        return ord(char) if 0x80 <= ord(char) < 0xA0 else None


def character(code: int, page: str = DEFAULT_CODE_PAGE) -> str:
    """Return Chr(code). Codes 128 to 255 belong to the Windows code page."""
    if not 0 <= code <= 0x10FFFF or 0xD800 <= code <= 0xDFFF:
        raise ValueError("invalid script character code")
    if 0x80 <= code <= 0xFF:
        return bytes((code,)).decode(page, errors="ignore") or chr(code)
    return chr(code)


def ordinal(char: str, page: str = DEFAULT_CODE_PAGE) -> int:
    """Return Ord(char), as a byte of the Windows code page when it has one."""
    value = _byte(char, page)
    return ord(char) if value is None else value


def recode(text: str, page: str) -> str:
    """Read text that was decoded as Windows-1252 in another code page."""
    if page == DEFAULT_CODE_PAGE or text.isascii():
        return text
    values = {char: _byte(char, DEFAULT_CODE_PAGE) for char in set(text)}
    if None in values.values():
        return text  # The file was Unicode text already.
    return "".join(
        char if value is None or value < 0x80 else character(value, page)
        for char, value in ((char, values[char]) for char in text)
    )


def literal(text: str, page: str) -> str:
    """Read script text that was written as the raw bytes of a UTF-8 page.

    Older scripts search for `AÃ±o`, because AMC did not decode the page. The Python
    host always decodes it, so the same bytes must stand for `Año` here.
    """
    if text.isascii():
        return text
    values = [ord(char) if char.isascii() else _byte(char, page) for char in text]
    if None in values:
        return text
    try:
        return bytes(value for value in values if value is not None).decode("utf-8")
    except UnicodeDecodeError:
        return text


def line_breaks(text: str) -> str:
    """Use Windows line breaks, as AMC does for every page it downloads."""
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")


_LOWER = {ord(char): char.lower() for char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
_UPPER = {ord(char): char.upper() for char in "abcdefghijklmnopqrstuvwxyz"}


def lower(text: str, *, accents: bool) -> str:
    """Change case without changing the length, so that positions stay valid."""
    if not accents or text.isascii():
        return text.translate(_LOWER)
    changed = text.lower()
    if len(changed) == len(text):
        return changed
    return "".join(char.lower() if len(char.lower()) == 1 else char for char in text)


def upper(text: str, *, accents: bool) -> str:
    """Change case without changing the length, so that positions stay valid."""
    if not accents or text.isascii():
        return text.translate(_UPPER)
    changed = text.upper()
    if len(changed) == len(text):
        return changed
    return "".join(char.upper() if len(char.upper()) == 1 else char for char in text)


def integer(text: object, default: int) -> int:
    """Return StrToInt(text, default), which rejects trailing text and large numbers."""
    if isinstance(text, int):
        return int(text)
    match = _INTEGER.fullmatch(text) if isinstance(text, str) and len(text) <= 64 else None
    if match is None:
        return default
    sign, digits, decimal = match.groups()
    value = int(digits, 16) if digits else int(decimal)
    if digits and _INT32 <= value < 2 * _INT32:
        value -= 2 * _INT32
    value = -value if sign == "-" else value
    return value if -_INT32 <= value < _INT32 else default


def real(text: str) -> float | None:
    """Return a number written with a decimal point, or None."""
    if len(text) > 512 or not _FLOAT.fullmatch(text):
        return None
    value = float(text)
    return value if math.isfinite(value) else None


def real_text(value: float) -> str:
    """Return FloatToStr(value) with a decimal point."""
    return re.sub(r"E([+-])0*", lambda m: "E" + m[1].strip("+"), format(value, ".15G"))


def html_decode(text: str) -> str:
    """Decode complete HTML entities and drop unknown ones, as AMC does.

    An address such as `?a=1&copy=2` is not an entity, because it has no semicolon.
    AMC turns `&nbsp;` into a plain space. Characters outside its code page are kept.
    """

    def replacement(match: re.Match[str]) -> str:
        name = match[1]
        if name.startswith("#"):
            code = integer(name[1:], 0)
            if code <= 0 or code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                return ""
            return character(code) if code < 256 else chr(code)
        return " " if name == "nbsp" else html5.get(name + ";", "")

    return _ENTITY.sub(replacement, text)
