"""String list and XML objects of the AMC script host."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cmp_to_key
from typing import Any, Protocol

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring as safe_xml

from .script_files import ScriptFiles
from .script_functions import _natural
from .script_text import line_breaks

MAX_VALUE = 256 * 1024
MAX_LIST_ITEMS = 10_000


class ObjectHost(Protocol):
    """The parts of a script run that its objects use."""

    files: ScriptFiles

    def charge_list_text(self, text: str) -> None: ...


def _is_text(values: list[Any], count: int) -> bool:
    return len(values) == count and all(isinstance(value, str) for value in values)


def _quoted(text: str, position: int, quote: str) -> tuple[str, int]:
    """Read a quoted item at *position* and return it with the position after it."""
    output = []
    position += 1
    while position < len(text):
        end = text.find(quote, position)
        if end < 0:
            output.append(text[position:])
            return "".join(output), len(text)
        output.append(text[position:end])
        position = end + 1
        if text[position : position + 1] != quote:
            return "".join(output), position
        output.append(quote)
        position += 1
    return "".join(output), position


def _order(text: str) -> tuple[str, str]:
    return text.casefold(), text.swapcase()


@dataclass(eq=False)
class StringList:
    """TStringList, and TStringListEx with its CSV and AMC formats."""

    items: list[str]
    extended: bool = False
    freed: bool = False
    sorted: bool = False
    case_sensitive: bool = False
    strict_delimiter: bool = False
    delimiter: str = ","
    quote: str = '"'

    def set_items(self, items: list[str]) -> None:
        if len(items) > MAX_LIST_ITEMS:
            raise ValueError("script list item limit reached")
        if sum(map(len, items)) > MAX_VALUE:
            raise ValueError("script list text size limit reached")
        self.items = items
        if self.sorted:
            self.sort()

    def set_text(self, value: str) -> None:
        if len(value) > MAX_VALUE:
            raise ValueError("script list text size limit reached")
        lines = value.replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n")
        self.set_items(lines.split("\n") if value else [])

    def text(self) -> str:
        return "".join(line + "\r\n" for line in self.items)

    def check_size(self, value: str, *, replacing: str = "") -> None:
        if len(value) + sum(map(len, self.items)) - len(replacing) > MAX_VALUE:
            raise ValueError("script list text size limit reached")

    def _key(self, text: str) -> str:
        return text if self.case_sensitive else text.casefold()

    def _sort_key(self, text: str) -> tuple[str, str]:
        return (text, "") if self.case_sensitive else _order(text)

    def sort(self) -> None:
        self.items.sort(key=self._sort_key)

    def insert(self, index: int, text: str) -> None:
        if not 0 <= index <= len(self.items):
            raise ValueError("Script list index out of range.")
        if len(self.items) >= MAX_LIST_ITEMS:
            raise ValueError("script list item limit reached")
        self.check_size(text)
        self.items.insert(index, text)

    def add(self, text: str) -> int:
        index = len(self.items)
        if self.sorted:
            index = bisect_right(self.items, self._sort_key(text), key=self._sort_key)
        self.insert(index, text)
        return index

    def index_of(self, text: str) -> int:
        key = self._key(text)
        return next((i for i, item in enumerate(self.items) if self._key(item) == key), -1)

    def index_of_name(self, name: str) -> int:
        key = name.casefold()
        return next(
            (
                index
                for index, item in enumerate(self.items)
                if "=" in item and item.partition("=")[0].casefold() == key
            ),
            -1,
        )

    def set_value(self, name: str, value: str) -> None:
        index = self.index_of_name(name)
        if not value:
            if index >= 0:
                del self.items[index]
        elif index < 0:
            self.add(f"{name}={value}")
        else:
            self.check_size(f"{name}={value}", replacing=self.items[index])
            self.items[index] = f"{name}={value}"

    def _joined(self, needs_quotes: Callable[[str], bool], delimiter: str, quote: str) -> str:
        if self.items == [""]:
            return quote * 2
        text = delimiter.join(
            quote + item.replace(quote, quote * 2) + quote if quote and needs_quotes(item) else item
            for item in self.items
        )
        if len(text) > 3 * MAX_VALUE:
            raise ValueError("script list text size limit reached")
        return text

    def delimited(self, delimiter: str, quote: str) -> str:
        return self._joined(
            lambda item: any(
                char in (delimiter, quote) or (not self.strict_delimiter and char <= " ")
                for char in item
            ),
            delimiter,
            quote,
        )

    def set_delimited(self, value: str, delimiter: str, quote: str) -> None:
        """In non-strict mode unquoted spaces and control characters also separate."""
        items: list[str] = []
        position = 0
        size = len(value)

        def skip(at: int) -> int:
            if self.strict_delimiter:
                return at
            while at < size and value[at] <= " ":
                at += 1
            return at

        position = skip(position)
        while position < size:
            if len(items) > MAX_LIST_ITEMS:
                break
            if value[position] == quote:
                item, position = _quoted(value, position, quote)
            else:
                start = position
                while (
                    position < size
                    and value[position] != delimiter
                    and (self.strict_delimiter or value[position] > " ")
                ):
                    position += 1
                item = value[start:position]
            items.append(item)
            position = skip(position)
            if position < size and value[position] == delimiter:
                position = skip(position + 1)
                if position >= size:
                    items.append("")
        self.set_items(items)

    def csv_text(self) -> str:
        special = (self.quote, self.delimiter, "\n", "\r")
        return self._joined(
            lambda item: any(char in item for char in special), self.delimiter, self.quote
        )

    def set_csv_text(self, value: str) -> None:
        items: list[str] = []
        position = 0
        size = len(value)
        ends = (self.delimiter, "\r", "\n")
        while position < size and len(items) <= MAX_LIST_ITEMS:
            start = position
            while value[position : position + 1] == " ":
                position += 1
            quoted = value[position : position + 1] == self.quote
            if quoted:
                item, position = _quoted(value, position, self.quote)
            while position < size and value[position] not in ends:
                position += 1
            items.append(item if quoted else value[start:position])
            if position < size:
                position += 2 if value[position : position + 2] in ("\r\n", "\n\r") else 1
                if position >= size and value[-1] == self.delimiter:
                    items.append("")
        self.set_items(items)

    def amc_text(self) -> str:
        """Join values such as actors, and keep delimiters only inside parentheses."""
        output = []
        for item in self.items:
            text = " ".join(line_breaks(item).split("\r\n")).strip(" ")
            depth = 0
            chars = []
            for char in text:
                depth += (char == "(") - (char == ")")
                chars.append(" " if char == self.delimiter and depth == 0 else char)
            text = "(" * -depth + "".join(chars) + ")" * depth
            if text:
                output.append(text)
        return (self.delimiter + " ").join(output)

    def set_amc_text(self, value: str) -> None:
        items = []
        depth = 0
        chars: list[str] = []
        for char in value + "\n":
            if depth == 0 and char in (self.delimiter, "\r", "\n"):
                if text := "".join(chars).strip(" "):
                    items.append(text)
                chars.clear()
                continue
            depth += (char == "(") - (char == ")")
            chars.append(char)
        if text := " ".join(line_breaks("".join(chars)).split("\r\n")).strip(" "):
            items.append(text)
        self.set_items(items)

    def call(self, host: ObjectHost, member: str, values: list[Any]) -> Any:
        """Read or set a property, or run a method."""
        if self.freed:
            raise ValueError("member access requires an active script object")
        # Every text that enters a list counts toward the allowance of the run.
        if member not in {"getvalue", "indexof", "indexofname", "savetofile", "loadfromfile"}:
            for value in values:
                if isinstance(value, str):
                    host.charge_list_text(value)
        items = self.items
        if not values:
            readers: dict[str, Callable[[], Any]] = {
                "count": lambda: len(items),
                "capacity": lambda: len(items),
                "text": self.text,
                "commatext": lambda: self.delimited(",", '"'),
                "delimitedtext": lambda: self.delimited(self.delimiter, self.quote),
                "delimiter": lambda: self.delimiter,
                "strictdelimiter": lambda: self.strict_delimiter,
                "quotechar": lambda: self.quote,
                "sorted": lambda: self.sorted,
                "casesensitive": lambda: self.case_sensitive,
                "sort": self.sort,
                "beginupdate": lambda: None,
                "endupdate": lambda: None,
            }
            if self.extended:
                readers["delimitedcsvtext"] = self.csv_text
                readers["delimitedamctext"] = self.amc_text
            if member in readers:
                return readers[member]()
            if member in {"free", "clear"}:
                items.clear()
                self.freed = member == "free"
                return None
            if member == "naturalsort" and self.extended:
                ignore_case = not self.case_sensitive

                def natural(a: str, b: str) -> int:
                    return _natural(a, b, ignore_case, False)

                items.sort(key=cmp_to_key(natural))
                return None
        elif _is_text(values, 1):
            return self._text_call(host, member, values[0])
        elif _is_text(values, 2) and member == "setvalue":
            return self.set_value(*values)
        elif len(values) == 1 and isinstance(values[0], StringList) and not values[0].freed:
            other = values[0].items
            if member == "equals":
                return items == other
            if member in {"assign", "addstrings"}:
                source = list(other)
                if member == "assign":
                    items.clear()
                for item in source:
                    host.charge_list_text(item)
                    self.add(item)
                return None
        elif member == "set_strictdelimiter" and len(values) == 1 and type(values[0]) is bool:
            self.strict_delimiter = values[0]
            return None
        elif member in {"set_sorted", "set_casesensitive"} and type(values[0]) is bool:
            if member == "set_casesensitive":
                self.case_sensitive = values[0]
            else:
                self.sorted = values[0]
            if self.sorted:
                self.sort()
            return None
        elif type(values[0]) is int:
            return self._index_call(member, values[0], values[1:])
        raise ValueError(f"unsupported AMC script string list operation: {member}")

    def _text_call(self, host: ObjectHost, member: str, text: str) -> Any:
        writers: dict[str, Callable[[str], object]] = {
            "set_text": self.set_text,
            "settext": self.set_text,
            "set_commatext": lambda value: self.set_delimited(value, ",", '"'),
            "set_delimitedtext": lambda value: self.set_delimited(
                value, self.delimiter, self.quote
            ),
            "append": self.add,
        }
        if self.extended:
            writers["set_delimitedcsvtext"] = self.set_csv_text
            writers["set_delimitedamctext"] = self.set_amc_text
        if member in writers:
            writers[member](text)
            return None
        if member == "add":
            return self.add(text)
        if member == "getvalue":
            index = self.index_of_name(text)
            return self.items[index].partition("=")[2] if index >= 0 else ""
        if member == "indexof":
            return self.index_of(text)
        if member == "indexofname":
            return self.index_of_name(text)
        if member in {"set_delimiter", "set_quotechar"} and len(text) == 1:
            setattr(self, "delimiter" if member == "set_delimiter" else "quote", text)
            return None
        if member == "loadfromfile":
            raw = host.files.read(text)
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")
            host.charge_list_text(text)
            self.set_text(text)
            return None
        if member == "savetofile":
            host.files.write(text, self.text().encode("utf-8"))
            return None
        raise ValueError(f"unsupported AMC script string list operation: {member}")

    def _index_call(self, member: str, index: int, values: list[Any]) -> Any:
        items = self.items
        valid = 0 <= index < len(items)
        if not values:
            if member == "getname":
                return items[index].split("=", 1)[0] if valid and "=" in items[index] else ""
            if member == "getstring":
                return items[index] if valid else ""
            if member == "set_capacity":
                return None
            if member == "delete" and valid:
                del items[index]
                return None
        elif _is_text(values, 1):
            if member == "setstring":
                if valid:
                    self.check_size(values[0], replacing=items[index])
                    items[index] = values[0]
                return None
            if member == "insert":
                if self.sorted:
                    raise ValueError("Scripts cannot insert into a sorted list.")
                return self.insert(index, values[0])
        elif len(values) == 1 and type(values[0]) is int and valid and 0 <= values[0] < len(items):
            if member == "exchange":
                items[index], items[values[0]] = items[values[0]], items[index]
                return None
            if member == "move":
                items.insert(values[0], items.pop(index))
                return None
        raise ValueError(f"unsupported AMC script string list operation: {member}")


def _local(name: str) -> str:
    """Return an XML name without its namespace, as AMC scripts expect it."""
    return name.rpartition("}")[2]


_XML_NAME = re.compile(r"[^\W\d][\w.\-]{0,255}")


@dataclass(eq=False)
class XmlProperty:
    name: str
    value: str


@dataclass(eq=False)
class XmlElement:
    name: str
    value: str = ""
    parent: XmlElement | None = None
    items: list[XmlElement] = field(default_factory=list)
    properties: list[XmlProperty] = field(default_factory=list)

    @classmethod
    def read(cls, source: ET.Element, parent: XmlElement | None = None) -> XmlElement:
        element = cls(
            _local(source.tag),
            source.text or "",
            parent,
            properties=[XmlProperty(_local(key), value) for key, value in source.items()],
        )
        element.items = [cls.read(child, element) for child in source if type(child.tag) is str]
        return element

    def write(self) -> ET.Element:
        element = ET.Element(self.name, {item.name: item.value for item in self.properties})
        element.text = self.value
        element.extend([child.write() for child in self.items])
        return element


@dataclass(eq=False)
class XmlItems:
    """The child elements or the attributes of one element."""

    owner: XmlElement
    attributes: bool = False


@dataclass(eq=False)
class XmlDocument:
    root: XmlElement | None = None
    freed: bool = False


XML_OBJECTS = (XmlDocument, XmlElement, XmlItems, XmlProperty)


def xml_call(
    host: ObjectHost,
    instance: XmlDocument | XmlElement | XmlItems | XmlProperty,
    member: str,
    values: list[Any],
) -> Any:
    """Run a member of the TJvSimpleXml classes that AMC gives to scripts."""
    if isinstance(instance, XmlDocument):
        if not instance.freed:
            return _document_call(host, instance, member, values)
    elif isinstance(instance, XmlItems):
        return _items_call(host, instance, member, values)
    elif member in {"name", "value"} and not values:
        return getattr(instance, member)
    elif member in {"set_name", "set_value"} and _is_text(values, 1):
        host.charge_list_text(values[0])
        if member == "set_name" and not _XML_NAME.fullmatch(values[0]):
            raise ValueError("invalid script XML name")
        setattr(instance, member.removeprefix("set_"), values[0])
        return None
    elif isinstance(instance, XmlElement):
        if member in {"items", "properties"} and not values:
            return XmlItems(instance, member == "properties")
        if member == "parent" and not values:
            return instance.parent
        if member == "clear" and not values:
            instance.items.clear()
            instance.properties.clear()
            return None
        if member == "getchildindex" and len(values) == 1:
            return next((i for i, item in enumerate(instance.items) if item is values[0]), -1)
    raise ValueError(f"unsupported AMC script XML operation: {member}")


def _document_call(host: ObjectHost, document: XmlDocument, member: str, values: list[Any]) -> Any:
    if member == "root" and not values:
        return document.root
    if member == "free" and not values:
        document.root = None
        document.freed = True
        return None
    if member == "savetostring" and not values or member == "savetofile" and _is_text(values, 1):
        if document.root is None:
            raise ValueError("Script XML has no document to save.")
        payload = ET.tostring(document.root.write(), encoding="utf-8", xml_declaration=True)
        if not values:
            text = payload.decode("utf-8")
            host.charge_list_text(text)
            return text
        host.files.write(values[0], payload)
        return ""
    if member in {"loadfromstring", "loadfromfile"} and _is_text(values, 1):
        source = host.files.read(values[0]) if member == "loadfromfile" else values[0]
        if len(source) > MAX_VALUE:
            raise ValueError("script XML exceeds limits or contains a document type")
        host.charge_list_text(source if isinstance(source, str) else source.decode("latin-1"))
        try:
            document.root = XmlElement.read(safe_xml(source, forbid_dtd=True))
        except DefusedXmlException as error:
            raise ValueError("script XML exceeds limits or contains a document type") from error
        except ET.ParseError as error:
            document.root = None
            return str(error)
        return ""
    raise ValueError(f"unsupported AMC script XML operation: {member}")


def _items_call(host: ObjectHost, items: XmlItems, member: str, values: list[Any]) -> Any:
    owner = items.owner
    entries: list[Any] = owner.properties if items.attributes else owner.items
    if not values and member in {"count", "clear"}:
        return len(entries) if member == "count" else entries.clear()
    if member == "add" and _is_text(values, 2 if items.attributes else 1):
        for value in values:
            host.charge_list_text(value or " ")
        if len(entries) >= MAX_LIST_ITEMS or not _XML_NAME.fullmatch(values[0]):
            raise ValueError("invalid script XML name or item limit reached")
        entry = XmlProperty(*values) if items.attributes else XmlElement(values[0], parent=owner)
        entries.append(entry)
        return entry
    if len(values) == 1:
        index = -1
        if type(values[0]) is int and member in {"getitem", "delete"}:
            index = values[0]
        elif isinstance(values[0], str) and member in {"getitemnamed", "deletenamed"}:
            name = values[0].casefold()
            index = next((i for i, item in enumerate(entries) if item.name.casefold() == name), -1)
        else:
            raise ValueError(f"unsupported AMC script XML operation: {member}")
        found = 0 <= index < len(entries)
        if member.startswith("get"):
            return entries[index] if found else None
        if found:
            del entries[index]
        return None
    raise ValueError(f"unsupported AMC script XML operation: {member}")
