"""Text that is safe to write as XML 1.0 and to read back.

XML has no way to write most control characters, not even as a numbered reference. They
come from pasted text, and a single one makes a whole file or section unreadable.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Collection
from typing import TextIO

_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean_xml(text: str) -> str:
    """Replace each character that XML cannot hold with a space."""
    return _FORBIDDEN.sub(" ", text)


def write_fragment(element: ET.Element) -> str:
    """Return the text of an element that can always be read again."""
    return clean_xml(ET.tostring(element, encoding="unicode"))


def read_fragment(text: str) -> ET.Element:
    """Read an element. Earlier versions could store control characters in it."""
    if isinstance(text, str):
        if "<!DOCTYPE" in text:  # An entity could grow without a limit.
            raise ET.ParseError("a stored section cannot have a document type")
        text = clean_xml(text)
    return ET.fromstring(text)


def element_name(name: str, used: Collection[str]) -> str:
    """Return a free element name for a value from another file, such as a CSV heading."""
    result = re.sub(r"[^\w.-]", "_", name) or "_"
    if not re.match(r"[^\W\d]", result):
        result = f"_{result}"
    # ElementTree writes a few letters that XML does not allow in names.
    try:
        ET.fromstring(f"<{result}/>")
    except ET.ParseError:
        result = re.sub(r"[^A-Za-z0-9_.-]", "_", result)
    unique, number = result, 2
    while unique in used:
        unique, number = f"{result}_{number}", number + 1
    return unique


class CleanXmlStream:
    """Pass text to a stream without the characters that XML cannot hold."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self.encoding = stream.encoding

    def write(self, text: str) -> int:
        cleaned = clean_xml(text)
        # Some legacy encodings silently conflate distinct characters, e.g.
        # Shift JIS writes both a yen sign and a backslash as byte 0x5C.
        if self.encoding.lower() in {"shift_jis", "big5", "gb2312"} and not cleaned.isascii():
            if cleaned.encode(self.encoding).decode(self.encoding) != cleaned:
                raise ValueError("Use UTF-8 to preserve all characters.")
        return self._stream.write(cleaned)
