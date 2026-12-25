"""Bounded Pascal Script host for AMC catalog and exchange workflows."""

from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import math
import ntpath
import re
import shutil
import time
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import quote, unquote

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring as safe_xml
from PIL import Image

from .application import CatalogService
from .custom_fields import CustomField, editable_custom_fields, with_custom_values
from .model import Movie
from .presentation import PICTURE_STATUS, picture_status
from .script_files import MAX_FILE_BYTES, ScriptFiles
from .script_functions import CATALOG_DIR, DIRECTORIES, NOT_HANDLED, expand, pure_function
from .script_questions import Offer
from .script_regex import TIME_LIMIT as _REGEX_SECONDS
from .script_regex import ScriptRegex
from .script_web import ScriptConnectionError, ScriptWeb
from .scripts import (
    ScriptFieldChange,
    ScriptInfo,
    ScriptMergePreview,
    configure_script,
    inspect_script,
    load_script_configuration,
    preview_script_merge,
)
from .storage import _atomic_binary

_DATE_EPOCH = date(1899, 12, 30)
_MAX_SOURCE = 128 * 1024
_MAX_VALUE = 256 * 1024
_MAX_RECORDING = 2 * 1024 * 1024
_MAX_UNITS = 16
_MAX_UNIT_BUNDLE = 8 * 1024 * 1024
_MAX_LIST_ITEMS = 10_000
_MAX_ARRAY_SIZE = 1_000_000
_MAX_STEPS = 500_000
_MAX_NOTICES = 100
_FORM = "application/x-www-form-urlencoded"
_SCRIPT_DETAILS = {
    "authors",
    "title",
    "description",
    "site",
    "version",
    "comments",
    "license",
}
_TREE_ARITIES = {"picktreeexec": 1, "picktreeexec2": 2, "picktreeexec3": 2, "picktreeexec4": 3}
_GET_ARITIES = {"getpage": 1, "getpage2": 2, "getpage3": 3, "getpage4": 4, "getpage5": 5}
_EXTRA_KEY = "native_supplementary_records"
_PICTURE_KEY = "native_picture_base64"
_PICTURE_PROPERTIES = {"width", "height", "ext"}
_PICTURE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "GIF": ".gif", "BMP": ".bmp", "WEBP": ".webp"}
# This installer unit downloads pages by launching curl.exe for old Windows TLS.
# The host already makes HTTPS requests itself, with the same approvals as GetPage.
_REPLACED_UNITS = {
    "externalcurlhandler": """unit ExternalCurlHandler;
uses StringUtils7552;
function GetPage5Advanced(address: string; referer: string; cookies: string; content: string; headers: string): string;
begin
  Result := GetPage5(address, referer, cookies, content, headers);
end;
begin
end."""
}
_XML_TYPES = {
    "tjvsimplexml",
    "tjvsimplexmlelem",
    "tjvsimplexmlelems",
    "tjvsimplexmlprop",
    "tjvsimplexmlprops",
}
# AMC delegates URLEncode to Indy's ParamsEncode, which preserves ASCII query
# separators and encodes spaces as %20.
_URL_PARAM_SAFE = "".join(
    chr(value) for value in range(33, 127) if chr(value) not in '*<>#%"{}|\\^[]`'
)
_TOKEN = re.compile(
    r"(?P<skip>\s+|\(\*[\s\S]*?\*\)|\{[^}]*\}|//[^\r\n]*)"
    r"|(?P<string>'(?:''|[^'\r\n])*')|(?P<char>#[0-9]{1,7})"
    r"|(?P<real>[0-9]{1,10}\.[0-9]{1,15})|(?P<hex>\$[0-9A-Fa-f]{1,8})|(?P<int>[0-9]{1,10})"
    r"|(?P<word>[a-zA-Z_][a-zA-Z_0-9]*)|(?P<symbol>:=|\.\.|<>|<=|>=|[\[\](),;:.=+<>*/\-])"
)
# IDs from the upstream fields.pas runtime contract.
_FIELDS = {
    0: "number",
    1: "checked",
    2: "color_tag",
    3: "media_label",
    4: "media_type",
    5: "source",
    6: "date",
    7: "borrower",
    8: "date_watched",
    9: "user_rating",
    10: "rating",
    11: "original_title",
    12: "translated_title",
    13: "title",
    14: "director",
    15: "producer",
    16: "writer",
    17: "composer",
    18: "actors",
    19: "country",
    20: "year",
    21: "length",
    22: "category",
    23: "certification",
    24: "url",
    25: "description",
    26: "comments",
    27: "file_path",
    28: "video_format",
    29: "video_bitrate",
    30: "audio_format",
    31: "audio_bitrate",
    32: "resolution",
    33: "framerate",
    34: "languages",
    35: "subtitles",
    36: "file_size",
    37: "media_count",
}
_FIELD_TAGS = (
    "Number",
    "Checked",
    "ColorTag",
    "MediaLabel",
    "MediaType",
    "Source",
    "Date",
    "Borrower",
    "DateWatched",
    "UserRating",
    "Rating",
    "OriginalTitle",
    "TranslatedTitle",
    "FormattedTitle",
    "Director",
    "Producer",
    "Writer",
    "Composer",
    "Actors",
    "Country",
    "Year",
    "Length",
    "Category",
    "Certification",
    "URL",
    "Description",
    "Comments",
    "FilePath",
    "VideoFormat",
    "VideoBitrate",
    "AudioFormat",
    "AudioBitrate",
    "Resolution",
    "Framerate",
    "Languages",
    "Subtitles",
    "Size",
    "Disks",
    "PictureStatus",
    "NbExtras",
)
_FIELD_IDS = {field: index for index, field in _FIELDS.items()}
_CONSTANTS = {
    prefix + field.replace("_", ""): index
    for index, field in _FIELDS.items()
    for prefix in ("field", "f")
}
_CONSTANTS.update(
    fieldchecked=1,
    fchecked=1,
    fieldpicturestatus=38,
    fieldnbextras=39,
    fieldformattedtitle=13,
    fformattedtitle=13,
    fieldnumber=0,
    fnumber=0,
    fieldcolortag=2,
    fcolortag=2,
    fieldmedia=3,
    fmedia=3,
    fielddisks=37,
    fdisks=37,
    fieldsize=36,
    fsize=36,
)
_EXTRA_FIELDS = (
    "number",
    "checked",
    "tag",
    "title",
    "category",
    "url",
    "description",
    "comments",
    "created_by",
)
_CONSTANTS.update(
    {
        prefix + field.replace("_", ""): index
        for index, field in enumerate(_EXTRA_FIELDS)
        for prefix in ("extrafield", "e")
    }
)
_CONSTANTS.update(
    extrafieldpicturestatus=9,
    epicturestatus=9,
    picstatusundefine=0,
    picstatusstored=1,
    picstatuscopiedincatdir=2,
    picstatuscopiedinpicdir=3,
    picstatuslinkrel=4,
    picstatuslinkabs=5,
    picstatusnone=6,
    picimportstore=1,
    picimportcopyincatdir=2,
    picimportlinkrel=3,
    picimportlinkabs=4,
    picimportcopyinpicdir=5,
)
_EXTRA_TAGS = (
    "ENumber",
    "EChecked",
    "ETag",
    "ETitle",
    "ECategory",
    "EURL",
    "EDescription",
    "EComments",
    "ECreatedBy",
    "EPictureStatus",
)
_COLOR_TAGS = 13
_FIELD_TYPES = {
    **dict.fromkeys((0, 2, 20, 21, 29, 31, 37, 39), "ftInteger"),
    **dict.fromkeys((9, 10), "ftReal1"),
    **dict.fromkeys((6, 8), "ftDate"),
    1: "ftBoolean",
    **dict.fromkeys((24, 27), "ftUrl"),
    **dict.fromkeys((18, 25, 26), "ftText"),
    **dict.fromkeys((4, 5, 7, 19, 22, 23, 28, 30, 33, 34, 35), "ftList"),
}
_EXTRA_TYPES = {
    0: "ftInteger",
    1: "ftBoolean",
    5: "ftUrl",
    **dict.fromkeys((6, 7), "ftText"),
    **dict.fromkeys((2, 4, 8), "ftList"),
}
# Record functions by name and argument count, with AMC's answer for a missing record.
_EXTRA_RECORD_CALLS: dict[tuple[str, int], Any] = {
    ("getextrafield", 2): "",
    ("setextrafield", 3): None,
    ("setextraselected", 2): None,
    ("isextraselected", 1): False,
    ("deleteextra", 1): False,
    ("deleteextraofscript", 1): False,
    ("deleteextracreatedby", 2): False,
    ("extrapictureexists", 1): False,
    ("exportextrapicture", 2): False,
    ("getextrapicture", 2): False,
    ("getextrapicture2", 3): False,
    ("importextrapicture", 2): False,
    ("importextrapicture2", 3): False,
    ("convertextrapicture", 3): False,
    ("removeextrapicture", 1): False,
    ("getextrapicturestatus", 1): 0,
    ("getextrapicturesize", 1): -1.0,
    ("getextrapicturewidth", 1): 0,
    ("getextrapictureheight", 1): 0,
    ("getextrapictureext", 1): "",
    ("getextrapicturepath", 1): "",
    ("getextrapicturefullpath", 1): "",
}
_PRECEDENCE = {
    "or": 1,
    "xor": 1,
    "and": 2,
    "=": 3,
    "<>": 3,
    "<": 3,
    ">": 3,
    "<=": 3,
    ">=": 3,
    "+": 4,
    "-": 4,
    "*": 5,
    "/": 5,
    "div": 5,
    "mod": 5,
    "shl": 5,
    "shr": 5,
}


@dataclass
class _Extra:
    values: dict[str, Any]
    added: bool = False
    selected: bool = False
    # The position in the catalog, for a record that the script did not add.
    origin: int | None = None


@dataclass(frozen=True)
class _VariableReference:
    scope: dict[str, Any]
    name: str


@dataclass(frozen=True)
class _ArrayType:
    default: str | int | float
    low: int = 0
    size: int | None = None


@dataclass(eq=False)
class _Array:
    """A script array that stores only assigned items, so a huge length stays cheap."""

    kind: _ArrayType
    size: int
    items: dict[int, str | int | float]

    def offset(self, index: Any) -> int:
        if type(index) is not int or not 0 <= index - self.kind.low < self.size:
            raise ValueError("script array index out of bounds")
        return index - self.kind.low


@dataclass(eq=False)
class _XmlDocument:
    root: ET.Element | None = None
    freed: bool = False


@dataclass(frozen=True)
class _XmlProperty:
    name: str
    value: str


@dataclass(frozen=True)
class _XmlItems:
    items: tuple[ET.Element | _XmlProperty, ...]


# Delphi treats unquoted spaces and control characters as separators.
_COMMA_TEXT_TOKEN = re.compile(r'"(?:""|[^"])*"|,|[\x00-\x20]+|[^,\x00-\x20]+')


@dataclass(frozen=True)
class _TreeChoice:
    label: str
    address: str
    identifier: int
    heading: int


@dataclass(eq=False)
class _StringList:
    items: list[str]
    freed: bool = False

    def set_text(self, value: str) -> None:
        if len(value) > _MAX_VALUE:
            raise ValueError("script list text size limit reached")
        lines = value.replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n")
        items = lines.split("\n") if value else []
        if len(items) > _MAX_LIST_ITEMS:
            raise ValueError("script list item limit reached")
        self.items = items

    def set_comma_text(self, value: str) -> None:
        if len(value) > _MAX_VALUE:
            raise ValueError("script list text size limit reached")
        items = []
        needs_item = True
        trailing_comma = False
        for match in _COMMA_TEXT_TOKEN.finditer(value):
            token = match.group()
            if token[0] <= " ":
                continue
            trailing_comma = token == ","
            if trailing_comma:
                if needs_item:
                    items.append("")
                needs_item = True
            else:
                if len(token) >= 2 and token.startswith('"') and token.endswith('"'):
                    token = token[1:-1].replace('""', '"')
                items.append(token)
                needs_item = False
            if len(items) > _MAX_LIST_ITEMS:
                raise ValueError("script list item limit reached")
        if trailing_comma:
            items.append("")
        if len(items) > _MAX_LIST_ITEMS:
            raise ValueError("script list item limit reached")
        self.items = items

    def check_size(self, value: str, *, replacing: str = "") -> None:
        if len(value) + sum(map(len, self.items)) - len(replacing) > _MAX_VALUE:
            raise ValueError("script list text size limit reached")


class _Parser:
    def __init__(self, source: str) -> None:
        self.tokens = self._tokens(source)
        self.next_token, self.next_line = next(self.tokens, ("", 1))
        self.previous_line = 1

    @staticmethod
    def _tokens(source: str) -> Iterator[tuple[str, int]]:
        position = 0
        line = 1
        while position < len(source):
            match = _TOKEN.match(source, position)
            if match is None:
                raise ValueError(f"unsupported script syntax on line {line}")
            position = match.end()
            token = match.group()
            if match.lastgroup == "skip":
                line += token.count("\n")
            else:
                yield (token if match.lastgroup == "string" else token.lower(), line)

    def peek(self) -> str:
        return self.next_token

    def take(self) -> str:
        token = self.next_token
        if not token:
            raise ValueError("unexpected end of script")
        self.previous_line = self.next_line
        self.next_token, self.next_line = next(self.tokens, ("", self.next_line))
        return token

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

    def type_default(self) -> int | float | str | None | _ArrayType:
        defaults: dict[str, int | float | str | None] = {
            "string": "",
            "char": "",
            "integer": 0,
            "longint": 0,
            "smallint": 0,
            "word": 0,
            "byte": 0,
            "real": 0.0,
            "single": 0.0,
            "double": 0.0,
            "extended": 0.0,
            "boolean": False,
            "tstringlist": None,
            "tstrings": None,
            "tstringlistex": None,
            **dict.fromkeys(_XML_TYPES),
        }
        kind = self.take()
        if kind == "array":
            low, size = 0, None
            if self.accept("["):
                low = self.array_bound()
                self.expect("..")
                high = self.array_bound()
                self.expect("]")
                size = high - low + 1
                if not 1 <= size <= _MAX_LIST_ITEMS:
                    raise ValueError("script array bounds exceed the array item limit")
            self.expect("of")
            item_kind = self.take()
            default = defaults.get(item_kind)
            if default is None:
                raise ValueError(f"unsupported array item type {item_kind[:60]!r}")
            return _ArrayType(default, low, size)
        if kind not in defaults:
            raise ValueError(f"unsupported variable type {kind[:60]!r}")
        return defaults[kind]

    def array_bound(self) -> int:
        negative = self.accept("-")
        token = self.take()
        if not token.isdecimal():
            raise ValueError("script array bound must be an integer literal")
        return -int(token) if negative else int(token)

    def declarations(self, references: set[str] | None = None) -> dict[str, Any]:
        declared: dict[str, Any] = {}
        boundaries = {"begin", "end", "uses", "procedure", "function", ")", ""}
        if references is None:
            boundaries.update({"var", "const"})
        while self.peek() not in boundaries:
            by_reference = references is not None and self.accept("var")
            if references is not None and not by_reference:
                self.accept("const")
            names = [self.identifier()]
            while self.accept(","):
                names.append(self.identifier())
            self.expect(":")
            default = self.type_default()
            if set(names) & declared.keys() or len(set(names)) != len(names):
                raise ValueError("duplicate script variable")
            declared.update(dict.fromkeys(names, default))
            if by_reference and references is not None:
                references.update(names)
            if not self.accept(";"):
                break
        return declared

    def constant_value(self, node: Any, available: dict[str, Any]) -> Any:
        kind, *parts = node
        if kind == "literal":
            return parts[0]
        if kind == "name" and parts[0] in available:
            return available[parts[0]]
        if kind == "name" and parts[0] in _CONSTANTS:
            return _CONSTANTS[parts[0]]
        if kind == "name" and parts[0] in {"true", "false"}:
            return parts[0] == "true"
        if kind == "binary" and parts[0] == "+":
            left = self.constant_value(parts[1], available)
            right = self.constant_value(parts[2], available)
            if isinstance(left, str) and isinstance(right, str):
                if len(left) + len(right) > _MAX_VALUE:
                    raise ValueError("script constant string size limit reached")
                return left + right
        if kind == "unary" and parts[0] == "-":
            value = self.constant_value(parts[1], available)
            if type(value) in (int, float):
                return -value
        if kind == "call" and parts[0] == "chr" and len(parts[1]) == 1:
            code = self.constant_value(parts[1][0], available)
            if type(code) is int and 0 <= code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF:
                return chr(code)
        raise ValueError("unsupported script constant expression")

    def constants(self, available: dict[str, Any]) -> dict[str, Any]:
        declared: dict[str, Any] = {}
        visible = dict(available)
        text_size = 0
        while self.peek() not in {
            "begin",
            "end",
            "var",
            "const",
            "uses",
            "procedure",
            "function",
            "",
        }:
            name = self.identifier()
            self.expect("=")
            value = self.constant_value(self.expression(), visible)
            self.expect(";")
            if name in declared:
                raise ValueError("duplicate script constant")
            if isinstance(value, str):
                text_size += len(value)
                if text_size > 8 * _MAX_VALUE:
                    raise ValueError("script constant text limit reached")
            declared[name] = value
            visible[name] = value
        return declared

    def header(self, *, unit: str | None = None) -> None:
        if unit is not None:
            self.expect("unit")
            self.expect(unit)
            self.expect(";")
        elif self.accept("program"):
            self.identifier()
            self.expect(";")

    def program(
        self, inherited: dict[str, Any], include: Callable[[str], None], *, unit: bool = False
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], Any]:
        globals_: dict[str, Any] = {}
        constants: dict[str, Any] = {}
        routines: dict[str, Any] = {}
        while self.peek() in {"uses", "var", "const", "function", "procedure"}:
            section = self.take()
            if section == "uses":
                include(self.identifier())
                while self.accept(","):
                    include(self.identifier())
                self.expect(";")
                continue
            if section in {"var", "const"}:
                values = (
                    self.constants({**inherited, **constants})
                    if section == "const"
                    else self.declarations()
                )
                if values.keys() & (globals_.keys() | constants.keys() | routines.keys()):
                    raise ValueError("duplicate script declaration")
                (constants if section == "const" else globals_).update(values)
                continue
            name = self.identifier()
            arguments = {}
            references: set[str] = set()
            if self.accept("("):
                arguments = self.declarations(references)
                self.expect(")")
            result_default = None
            if section == "function":
                self.expect(":")
                result_default = self.type_default()
            self.expect(";")
            locals_ = self.declarations() if self.accept("var") else {}
            if name in (routines.keys() | globals_.keys() | constants.keys()) or (
                arguments.keys() & locals_.keys()
            ):
                raise ValueError("duplicate script declaration")
            routines[name] = (
                arguments,
                references,
                locals_,
                result_default,
                section == "function",
                self.block(),
            )
            self.expect(";")
        body = [] if unit and self.accept("end") else self.block()
        if not (unit and self.accept(";")):
            self.expect(".")
        # Some installer scripts repeat the final terminator without adding code.
        if self.accept("end"):
            self.expect(".")
        # A separate example program after a unit's final dot is documentation.
        if self.peek() and not (unit and self.peek() == "program"):
            raise ValueError("unexpected code after the end of the script")
        return globals_, constants, routines, body

    def block(self) -> list[Any]:
        self.expect("begin")
        return self.statements_until("end")

    def statements_until(self, terminator: str) -> list[Any]:
        statements = []
        while not self.accept(terminator):
            if self.accept(";"):
                continue
            statement = self.statement()
            statements.append(statement)
            if not self.accept(";") and self.peek() != terminator:
                # Some distributed scripts omit the separator after a complete
                # statement when the next statement starts on another line.
                if self.next_line <= self.previous_line or not re.fullmatch(
                    r"[a-z_][a-z_0-9]*", self.peek()
                ):
                    self.expect(";")
        return statements

    def statement(self) -> Any:
        if self.peek() == ";":
            return "block", []
        if self.peek() == "begin":
            return "block", self.block()
        if self.accept("if"):
            condition = self.expression()
            self.expect("then")
            branch = self.statement()
            fallback: Any = None
            if self.accept("else"):
                fallback = ("block", []) if self.peek() == "end" else self.statement()
            return "if", condition, branch, fallback
        if self.accept("try"):
            body = self.statements_until("finally")
            return "try_finally", body, self.statements_until("end")
        if self.accept("case"):
            value = self.expression()
            self.expect("of")
            branches = []
            while self.peek() not in {"end", "else", ""}:
                labels = [self.expression()]
                while self.accept(","):
                    labels.append(self.expression())
                self.expect(":")
                branches.append((labels, self.statement()))
                if not self.accept(";") and self.peek() not in {"end", "else"}:
                    self.expect(";")
            fallback = []
            if self.accept("else"):
                while self.peek() not in {"end", ""}:
                    fallback.append(self.statement())
                    if not self.accept(";") and self.peek() != "end":
                        self.expect(";")
            self.expect("end")
            return "case", value, branches, fallback
        if self.accept("for"):
            variable = self.identifier()
            self.expect(":=")
            start = self.expression()
            direction = self.take()
            if direction not in {"to", "downto"}:
                raise ValueError("expected to or downto in script loop")
            stop = self.expression()
            self.expect("do")
            return "for", variable, start, stop, direction, self.statement()
        if self.accept("while"):
            condition = self.expression()
            self.expect("do")
            return "while", condition, self.statement()
        if self.accept("repeat"):
            return "repeat", ("block", self.statements_until("until")), self.expression()
        if self.peek() in {"exit", "break", "continue"}:
            return (self.take(),)
        name = self.identifier()
        if self.accept("["):
            index = self.expression()
            self.expect("]")
            self.expect(":=")
            return "index_assign", name, index, self.expression()
        if self.peek() == ".":
            receiver, member, arguments = self.member_chain(("name", name))[1:]
            if self.accept(":="):
                if arguments:
                    raise ValueError("script property assignment cannot take arguments")
                return "member_assign", receiver, member, self.expression()
            return "member", receiver, member, arguments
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

    def member_chain(self, receiver: Any) -> Any:
        while self.accept("."):
            receiver = ("member", receiver, self.identifier(), self.arguments())
        return receiver

    def expression(self, minimum: int = 1) -> Any:
        token = self.take()
        result: Any
        if token.startswith(("'", "#")):
            parts = []
            while True:
                parts.append(
                    chr(int(token[1:])) if token.startswith("#") else token[1:-1].replace("''", "'")
                )
                if not self.peek().startswith(("'", "#")):
                    break
                token = self.take()
            result = ("literal", "".join(parts))
        elif token.isdecimal():
            result = ("literal", int(token))
        elif token.startswith("$"):
            result = ("literal", int(token[1:], 16))
        elif re.fullmatch(r"[0-9]+\.[0-9]+", token):
            result = ("literal", float(token))
        elif token == "(":
            result = self.expression()
            self.expect(")")
        elif token == "[":
            items = []
            if not self.accept("]"):
                items.append(self.expression())
                while self.accept(","):
                    items.append(self.expression())
                self.expect("]")
            result = ("array_literal", items)
        elif token in {"not", "-", "+"}:
            result = ("unary", token, self.expression(6))
        elif token == "nil":
            result = ("literal", None)
        elif self.peek() == "(":
            result = ("call", token, self.arguments())
        else:
            result = ("name", token)
        result = self.member_chain(result)
        while self.accept("["):
            index = self.expression()
            self.expect("]")
            result = ("index", result, index)
        while _PRECEDENCE.get(self.peek(), 0) >= minimum:
            operator = self.take()
            result = ("binary", operator, result, self.expression(_PRECEDENCE[operator] + 1))
        return result


class ScriptCancelled(Exception):
    """The user cancelled a script prompt."""


class _ExitRoutine(Exception):
    pass


class _LoopControl(Exception):
    """Stop or continue a Pascal loop."""


def _picture_property(key: str, embedded: object, linked: object) -> int | str:
    if isinstance(embedded, str) and 0 < len(embedded) <= (_MAX_RECORDING * 4 // 3 + 4):
        try:
            with Image.open(io.BytesIO(base64.b64decode(embedded, validate=True))) as image:
                if key == "ext":
                    return _PICTURE_EXTENSIONS.get(image.format or "", "")
                return image.width if key == "width" else image.height
        except (ValueError, OSError, Image.DecompressionBombError):
            pass
    if key == "ext":
        return PureWindowsPath(linked).suffix if isinstance(linked, str) and linked else ""
    return 0


@dataclass
class _ScriptScope:
    variables: dict[str, Any]
    constants: dict[str, Any]
    routines: dict[str, tuple[_ScriptScope, Any]]
    body: list[Any]


def _load_program(
    source: str,
    root: Path,
    fallback_root: Path | None = None,
    *,
    hashes: dict[str, str] | None = None,
    pinned_units: dict[str, str] | None = None,
    fetch_unit: Callable[[str], str] | None = None,
) -> tuple[_ScriptScope, list[_ScriptScope]]:
    active: set[str] = set()
    loaded: dict[str, _ScriptScope] = {}
    available: dict[str, list[Path]] | None = None

    def load(name: str) -> _ScriptScope:
        nonlocal available
        if name in loaded:
            return loaded[name]
        if name in active:
            raise ValueError(f"cyclic AMC shared unit: {name}")
        if len(active) + len(loaded) >= _MAX_UNITS:
            raise ValueError("AMC shared unit limit reached")
        if available is None:
            available = {}
            for directory in (root, fallback_root):
                if directory is None or not directory.is_dir():
                    continue
                directory_units: dict[str, list[Path]] = {}
                for path in directory.iterdir():
                    if path.suffix.casefold() == ".pas":
                        directory_units.setdefault(path.stem.casefold(), []).append(path)
                for unit, paths in directory_units.items():
                    available.setdefault(unit, paths)
        matches = available.get(name, [])
        pinned = (pinned_units or {}).get(name)
        if name == "stringutils1" and pinned is None and not matches:
            scope = _ScriptScope({"remainingtext": ""}, {}, {}, [])
        else:
            if name in _REPLACED_UNITS:
                unit_source = _REPLACED_UNITS[name]
            elif pinned is not None:
                unit_source = pinned
            elif not matches and fetch_unit is not None:
                unit_source = fetch_unit(name)
            elif len(matches) == 1 and matches[0].resolve().parent == matches[0].parent:
                unit_source = _read_source(matches[0])
            else:
                raise ValueError(f"AMC shared unit missing or ambiguous: {name}")
            active.add(name)
            if hashes is not None:
                hashes[name] = hashlib.sha256(unit_source.encode()).hexdigest()
            scope = parse(unit_source, unit=name)
            active.remove(name)
        loaded[name] = scope
        return scope

    def parse(text: str, *, unit: str | None = None) -> _ScriptScope:
        scope = _ScriptScope({}, {}, {}, [])
        parser = _Parser(text)
        parser.header(unit=unit)

        def include(name: str) -> None:
            dependency = load(name)
            # AMC resolves competing imports in their attachment order. Each
            # imported routine keeps its own scope for calls and global state.
            for key, value in dependency.variables.items():
                reference = (
                    value
                    if isinstance(value, _VariableReference)
                    else (_VariableReference(dependency.variables, key))
                )
                scope.variables.setdefault(key, reference)
            for key, value in dependency.constants.items():
                scope.constants.setdefault(key, value)
            for key, routine in dependency.routines.items():
                scope.routines.setdefault(key, routine)

        variables, constants, routines, scope.body = parser.program(
            scope.constants, include, unit=unit is not None
        )
        occupied = scope.variables.keys() | scope.constants.keys() | scope.routines.keys()
        duplicate = occupied & (variables.keys() | constants.keys() | routines.keys())
        if duplicate:
            raise ValueError(f"declaration conflicts with imported symbol: {min(duplicate)}")
        scope.variables.update(variables)
        scope.constants.update(constants)
        scope.routines.update((key, (scope, value)) for key, value in routines.items())
        return scope

    program = parse(source)
    return program, list(loaded.values())


class _Host:
    def __init__(
        self,
        movie: Movie,
        script: ScriptInfo,
        source: str,
        selected_fields: tuple[str, ...],
        choose_field: Callable[[tuple[str, ...]], int | None] | None,
        responses: dict[tuple[str, str, str], str | bytes],
        unit_root: Path,
        web: ScriptWeb | None,
        metadata: dict[str, object],
        inputs: tuple[str, ...],
        prompt_input: Callable[[str, str, str], str | None] | None,
        pick_indices: tuple[int, ...],
        choose_tree: Callable[[str, str, tuple[str, ...]], int | None] | None,
        decisions: tuple[bool, ...],
        confirm: Callable[[str, str], bool | None] | None,
        notify: Callable[[str], object] | None,
        cancelled: Callable[[], bool] | None,
        fallback_units_dir: Path | None,
        pinned_units: dict[str, str],
        files: ScriptFiles,
        catalog_name: str = "",
    ) -> None:
        hashes: dict[str, str] = {}
        self.scope, self.units = _load_program(
            source, unit_root, fallback_units_dir, hashes=hashes, pinned_units=pinned_units
        )
        digest = hashlib.sha256(source.encode())
        if hashes:
            digest.update(b"\x00" + json.dumps(hashes, sort_keys=True).encode())
        self.source_hash = digest.hexdigest()
        locks = metadata.get("script_field_locks", [])
        if not isinstance(locks, list) or not all(isinstance(item, str) for item in locks):
            raise ValueError("Invalid catalog script field locks")
        self.locks = {_normalized(item) for item in locks}
        self.script = script
        self.files = files
        self.catalog_name = catalog_name
        self.set_movie(movie, metadata)
        self.excluded_fields = {_normalized(name) for name in script.excluded_fields}
        self.extra_excluded = {_normalized(name) for name in script.excluded_extra_fields}
        self.responses = responses
        self.web = web
        self.options = {option.name.casefold(): option.value for option in script.options}
        self.option_sizes = {o.name.casefold(): len(o.values) for o in script.options}
        self.parameters = {param.name.casefold(): param.value for param in script.parameters}
        self.static: dict[str, str] = {}
        self.iteration = 0
        self.iteration_count = 1
        self.regex = ScriptRegex(_MAX_VALUE)
        self.raise_connection_errors = True
        self.selection = deque(selected_fields)
        self.choose_field = choose_field
        self.inputs = deque(inputs)
        self.prompt_input = prompt_input
        self.pick_indices = deque(pick_indices)
        self.decisions = deque(decisions)
        self.confirm = confirm
        self.notify = notify
        self.cancelled = cancelled
        self.license_accepted: int | None = None
        self.pick_list: list[str] = []
        self.pick_title = "Select a result"
        self.choose_tree = choose_tree
        self.tree_title = "Select a result"
        self.tree_more = ""
        self.tree_headings: list[str] = []
        self.choices: list[_TreeChoice] = []
        self.retained_characters = 0
        for scope in [*self.units, self.scope]:
            scope.variables.update(self.initialize_variables(scope.variables))

    def set_movie(self, movie: Movie, metadata: dict[str, object]) -> None:
        """Start on a movie with fresh proposals and allowances."""
        self.movie = movie
        self.fields: dict[str, object] = {}
        self.number: int | None = None
        self.picture_data: str | None = None
        self.custom_fields: dict[str, CustomField] = {}
        for field in editable_custom_fields(movie, metadata):
            self.custom_fields[field.tag.casefold()] = field
        self.custom_values: dict[str, str] = {}
        records = movie.to_dict()["extras"].get(_EXTRA_KEY, [])
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise ValueError("invalid supplementary records")
        self.extras = [_Extra(record, origin=index) for index, record in enumerate(records)]
        self.sleep_ms = 0
        self.steps = 0
        self.list_characters = 0
        self.array_slots = 0
        self.notices = 0

    def next_movie(self, movie: Movie, metadata: dict[str, object], web: ScriptWeb | None) -> None:
        """Continue a batch. Script variables, lists, and options keep their values."""
        self.retained_characters += self.list_characters
        if self.retained_characters > 64 * _MAX_VALUE:
            raise ValueError("script batch text limit reached")
        self.set_movie(movie, metadata)
        self.web = web
        self.regex.remaining = _REGEX_SECONDS

    def run(self) -> None:
        main = self.scope
        try:
            for unit in self.units:
                self.scope = unit
                self.execute(unit.body, {})
        finally:
            self.scope = main
        self.execute(main.body, {})

    def tick(self) -> None:
        self.steps += 1
        if self.cancelled is not None and self.steps % 64 == 0 and self.cancelled():
            raise ScriptCancelled()
        if self.steps > _MAX_STEPS:
            raise ValueError("script execution limit reached")

    def assign(self, local: dict[str, Any], name: str, value: Any) -> None:
        target = local if name in local or name == "result" else self.scope.variables
        if name != "result" and name not in target:
            raise ValueError(f"unknown script variable {name!r}")
        if isinstance(value, str) and len(value) > _MAX_VALUE:
            raise ValueError("script string size limit reached")
        reference = target.get(name)
        value = self.copy_value(value)
        if isinstance(reference, _VariableReference):
            reference.scope[reference.name] = value
        else:
            target[name] = value

    def charge_array_slots(self, size: int) -> None:
        self.array_slots += size
        if self.array_slots > 10 * _MAX_LIST_ITEMS:
            raise ValueError("script cumulative array allocation limit reached")

    def copy_value(self, value: Any) -> Any:
        if isinstance(value, _Array):
            self.charge_array_slots(len(value.items))
            return _Array(value.kind, value.size, value.items.copy())
        return value

    def initialize_variables(self, variables: dict[str, Any]) -> dict[str, Any]:
        frame = dict(variables)
        for name, kind in variables.items():
            if isinstance(kind, _ArrayType):
                frame[name] = _Array(kind, kind.size or 0, {})
        return frame

    def assign_index(self, local: dict[str, Any], name: str, index: Any, value: Any) -> None:
        sequence = self.evaluate(("name", name), local)
        if isinstance(sequence, _Array):
            offset = sequence.offset(index)
            if type(value) is not type(sequence.kind.default):
                raise ValueError("script array item has the wrong type")
            if isinstance(value, str):
                self.charge_list_text(value)
            sequence.items[offset] = value
        elif isinstance(sequence, str) and type(index) is int and 1 <= index <= len(sequence):
            if not isinstance(value, str) or len(value) != 1:
                raise ValueError("indexed script string assignment requires a character")
            self.assign(local, name, sequence[: index - 1] + value + sequence[index:])
        else:
            raise ValueError("script indexed assignment requires a valid array or string index")

    def reference(self, argument: Any, local: dict[str, Any]) -> _VariableReference:
        kind, *parts = argument
        if kind == "name":
            name = parts[0]
            for scope in (local, self.scope.variables):
                if name in scope:
                    value = scope[name]
                    if isinstance(value, _VariableReference):
                        return value
                    return _VariableReference(scope, name)
        raise ValueError("Pascal var parameter requires a writable script variable")

    def execute(self, statements: list[Any], local: dict[str, Any]) -> None:
        for node in statements:
            self.tick()
            kind, *args = node
            if kind == "exit":
                raise _ExitRoutine
            if kind in {"break", "continue"}:
                raise _LoopControl(kind)
            if kind == "block":
                self.execute(args[0], local)
            elif kind == "try_finally":
                try:
                    self.execute(args[0], local)
                finally:
                    self.execute(args[1], local)
            elif kind == "if":
                branch = args[1] if self.evaluate(args[0], local) else args[2]
                if branch is not None:
                    self.execute([branch], local)
            elif kind == "case":
                value = self.evaluate(args[0], local)
                for labels, branch in args[1]:
                    if any(value == self.evaluate(label, local) for label in labels):
                        self.execute([branch], local)
                        break
                else:
                    self.execute(args[2], local)
            elif kind == "for":
                variable, start, stop, direction, body = args
                first = self.evaluate(start, local)
                last = self.evaluate(stop, local)
                if type(first) is not int or type(last) is not int:
                    raise ValueError("script loop bounds must be integers")
                step = 1 if direction == "to" else -1
                for value in range(first, last + step, step):
                    self.assign(local, variable, value)
                    if self.loop_step(body, local):
                        break
            elif kind == "while":
                condition, body = args
                while self.evaluate(condition, local):
                    if self.loop_step(body, local):
                        break
            elif kind == "repeat":
                body, condition = args
                while True:
                    if self.loop_step(body, local) or self.evaluate(condition, local):
                        break
            elif kind == "assign":
                self.assign(local, args[0], self.evaluate(args[1], local))
            elif kind == "index_assign":
                self.assign_index(
                    local, args[0], self.evaluate(args[1], local), self.evaluate(args[2], local)
                )
            elif kind == "member_assign":
                self.member_call(args[0], f"set_{args[1]}", [args[2]], local)
            elif kind == "member":
                self.member_call(args[0], args[1], args[2], local)
            else:
                self.call(args[0], args[1], local)

    def loop_step(self, body: Any, local: dict[str, Any]) -> bool:
        try:
            self.execute([body], local)
        except _LoopControl as control:
            return control.args[0] == "break"
        return False

    def evaluate(self, node: Any, local: dict[str, Any]) -> Any:
        self.tick()
        kind, *args = node
        if kind == "literal":
            return args[0]
        if kind == "array_literal":
            items = [self.evaluate(item, local) for item in args[0]]
            if len(items) > _MAX_LIST_ITEMS:
                raise ValueError("script array literal exceeds the array item limit")
            sample = items[0] if items else 0
            if type(sample) not in (int, float, str) or any(
                type(item) is not type(sample) for item in items
            ):
                raise ValueError("script array literal requires one supported item type")
            self.charge_array_slots(len(items))
            return _Array(_ArrayType(type(sample)()), len(items), dict(enumerate(items)))
        if kind == "name":
            name = args[0]
            for values in (
                local,
                self.scope.variables,
                self.scope.constants,
                _CONSTANTS,
                {"true": True, "false": False},
            ):
                if name in values:
                    value = values[name]
                    if isinstance(value, _VariableReference):
                        return value.scope[value.name]
                    return value
            return self.call(name, [], local)
        if kind == "call":
            return self.call(args[0], args[1], local)
        if kind == "member":
            return self.member_call(args[0], args[1], args[2], local)
        if kind == "index":
            sequence = self.evaluate(args[0], local)
            index = self.evaluate(args[1], local)
            if isinstance(sequence, _Array):
                return sequence.items.get(sequence.offset(index), sequence.kind.default)
            if isinstance(sequence, str) and type(index) is int and 1 <= index <= len(sequence):
                return sequence[index - 1]
            raise ValueError("script indexed read requires a valid array or string index")
        if kind == "unary":
            value = self.evaluate(args[1], local)
            if args[0] == "not":
                return not value
            return -value if args[0] == "-" else value
        op, left, right = args
        a = self.evaluate(left, local)
        if op in {"and", "or"} and type(a) is int:
            mask = self.evaluate(right, local)
            if type(mask) is not int:
                raise ValueError(f"script {op} requires two booleans or two integers")
            return (a & mask) if op == "and" else (a | mask)
        if op == "and":
            return bool(a and self.evaluate(right, local))
        if op == "or":
            return bool(a or self.evaluate(right, local))
        b = self.evaluate(right, local)
        if op == "xor":
            if type(a) is type(b) and type(a) in (bool, int):
                return a ^ b
            raise ValueError("script xor requires two booleans or two integers")
        if op in {"shl", "shr"}:
            if type(a) is not int or type(b) is not int or not 0 <= b < 32:
                raise ValueError("script bit shift requires an integer and a count from 0 to 31")
            unsigned = a & 0xFFFFFFFF
            shifted = (unsigned << b) & 0xFFFFFFFF if op == "shl" else unsigned >> b
            return shifted if shifted < 0x80000000 else shifted - 0x100000000
        if op == "+":
            if isinstance(a, str) and isinstance(b, str) and len(a) + len(b) > _MAX_VALUE:
                raise ValueError("script string size limit reached")
            return a + b
        if op == "-":
            return a - b
        if op == "/" or (op == "*" and (type(a) is float or type(b) is float)):
            if type(a) not in (int, float) or type(b) not in (int, float):
                raise ValueError(f"{op} requires numeric operands")
            if op == "/" and b == 0:
                raise ValueError("script division by zero")
            real = a / b if op == "/" else a * b
            if not math.isfinite(real):
                raise ValueError("script real arithmetic overflow")
            return real
        if op in {"*", "div", "mod"}:
            if type(a) is not int or type(b) is not int:
                raise ValueError(f"{op} requires integer operands")
            if op in {"div", "mod"}:
                if b == 0:
                    raise ValueError("script division by zero")
                quotient = abs(a) // abs(b)
                quotient = -quotient if (a < 0) != (b < 0) else quotient
                return quotient if op == "div" else a - quotient * b
            result = a * b
            if not -(2**31) <= result < 2**31:
                raise ValueError("script integer multiplication overflow")
            return result
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
        return a == b if op == "=" else a != b

    def can_set_field(self, field: str) -> bool:
        return _normalized(field) not in self.locks | self.excluded_fields

    @staticmethod
    def field(index: int) -> str:
        if type(index) is not int or index not in _FIELDS:
            raise ValueError("unsupported AMC field")
        return _FIELDS[index]

    def _can_set_extra(self, field: str) -> bool:
        return bool(
            not {
                _normalized(field),
                "e" + _normalized(field),
                "extrafield" + _normalized(field),
            }
            & self.extra_excluded
        )

    def _picture_status(self, embedded: object, linked: object) -> int:
        return picture_status(embedded, linked, self.catalog_name)

    def _delete_extra(self, index: int, created_by: str | None = None) -> bool:
        record = self.extras[index]
        if created_by is not None and record.values.get("created_by", "") != created_by:
            return False
        if not record.added and not self.script.delete_extras:
            return False
        del self.extras[index]
        return True

    def extra_call(self, name: str, values: list[Any]) -> Any:
        """Run the host functions for supplementary records."""
        simple: dict[str, Any] = {
            "getextracount": len(self.extras),
            "canaddextras": self.script.add_extras,
            "candeleteextras": self.script.delete_extras,
            "canmodifyextras": self.script.modify_extras,
            "cansetextrapicture": self.script.extra_picture,
            "getextrafieldcount": len(_EXTRA_TAGS),
        }
        if name in simple and not values:
            return simple[name]
        if name == "addextra" and not values:
            if not self.script.add_extras:
                return -1
            if len(self.extras) >= 1000:
                raise ValueError("script supplementary record limit reached")
            self.extras.append(
                _Extra(
                    {"checked": True, "created_by": self.script.title}, added=True, selected=True
                )
            )
            return len(self.extras) - 1
        if name == "findextra" and len(values) == 1:
            tag = str(values[0]).casefold()
            return next(
                (
                    index
                    for index, item in enumerate(self.extras)
                    if str(item.values.get("tag", "")).casefold() == tag
                ),
                -1,
            )
        creator = {
            ("clearextras", 0): None,
            ("clearextrasofscript", 0): self.script.title,
            ("clearextrascreatedby", 1): values[0] if values else "",
        }
        if (name, len(values)) in creator:
            for index in reversed(range(len(self.extras))):
                self._delete_extra(index, creator[name, len(values)])
            return None
        if len(values) == 1 and name in {
            "cansetextrafield",
            "getextrafieldname",
            "getextrafieldtag",
            "getextrafieldtype",
        }:
            field_index = values[0]
            valid = type(field_index) is int and 0 <= field_index < len(_EXTRA_TAGS)
            if name == "cansetextrafield":
                return (
                    valid and field_index != 9 and self._can_set_extra(_EXTRA_FIELDS[field_index])
                )
            if not valid:
                return ""
            if name == "getextrafieldtype":
                return _EXTRA_TYPES.get(field_index, "ftString")
            tag = _EXTRA_TAGS[field_index]
            return (
                tag if name == "getextrafieldtag" else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tag[1:])
            )
        if (name, len(values)) in _EXTRA_RECORD_CALLS:
            index = values[0]
            if type(index) is not int or not 0 <= index < len(self.extras):
                return _EXTRA_RECORD_CALLS[name, len(values)]
            return self._extra_record_call(name, index, values[1:])
        raise ValueError(f"unsupported AMC script operation: {name}")

    def _extra_record_call(self, name: str, index: int, values: list[Any]) -> Any:
        record = self.extras[index]
        embedded, linked = (record.values.get(key) for key in ("picture_base64", "picture_path"))
        editable = record.added or self.script.modify_extras
        if name == "isextraselected":
            return record.selected
        if name == "setextraselected":
            record.selected = bool(values[0])
            return None
        if name == "deleteextra":
            return self._delete_extra(index)
        if name in {"deleteextraofscript", "deleteextracreatedby"}:
            return self._delete_extra(index, values[0] if values else self.script.title)
        if name == "extrapictureexists":
            return bool(embedded or linked)
        if name == "exportextrapicture":
            return self.export_picture(values[0], embedded, linked)
        if name == "getextrafield":
            if values[0] == 9:
                return PICTURE_STATUS[self._picture_status(embedded, linked)]
            field = _extra_field(values[0])
            return str(index + 1 if field == "number" else record.values.get(field, ""))
        if name == "setextrafield":
            field, value = _extra_field(values[0]), values[1]
            if not isinstance(value, str) or len(value) > _MAX_VALUE:
                raise ValueError("SetExtraField requires a string within the script size limit")
            if field == "number":
                position = int(value) - 1 if re.fullmatch(r"[0-9]{1,9}", value.strip()) else -1
                if 0 <= position < len(self.extras):
                    self.extras.insert(position, self.extras.pop(index))
            elif editable and self._can_set_extra(field):
                record.values[field] = (
                    value.casefold() not in {"", "0", "false"} if field == "checked" else value
                )
            return None
        if name.startswith("getextrapicture") and not values:
            return self._picture_details(name.removeprefix("getextrapicture"), embedded, linked)
        if not self.script.extra_picture or not editable:
            return False
        if name in {"getextrapicture", "getextrapicture2"}:
            self._check_picture_metadata(values[1] if len(values) > 1 else "")
            picture = self.download_picture(values[0])
        elif name in {"importextrapicture", "importextrapicture2"}:
            picture = self._read_picture(values[0])
        elif name == "convertextrapicture":
            picture = self._converted_picture(embedded, linked, *values)
        else:
            picture = b""  # RemoveExtraPicture
        if picture is None:
            return False
        record.values["picture_base64"] = base64.b64encode(picture).decode("ascii")
        record.values["picture_path"] = ""
        return True

    def _picture_details(self, detail: str, embedded: object, linked: object) -> Any:
        path = linked if isinstance(linked, str) and not embedded else ""
        if detail == "path":
            return path
        if detail == "fullpath":
            return expand(path) if path else ""
        if detail == "status":
            return self._picture_status(embedded, linked)
        if detail == "size":
            data = self._picture_bytes(embedded, linked, required=False)
            return float(len(data)) if data else -1.0
        if not embedded and path and self.files.exists(path) and detail != "ext":
            embedded = base64.b64encode(self.files.read(path)).decode("ascii")
        return _picture_property(detail, embedded, linked)

    def _picture_bytes(self, embedded: object, linked: object, *, required: bool) -> bytes | None:
        if isinstance(embedded, str) and embedded:
            if len(embedded) > MAX_FILE_BYTES * 4 // 3 + 4:
                raise ValueError("Script picture exceeds the file size limit.")
            return base64.b64decode(embedded, validate=True)
        if isinstance(linked, str) and linked and (required or self.files.exists(linked)):
            return self.files.read(linked)
        return None

    def _read_picture(self, name: str) -> bytes:
        return CatalogService._prepare_picture(
            self.files.read(name), max_pixels=8_000_000, crop=None
        )

    def _converted_picture(
        self, embedded: object, linked: object, width: Any, height: Any
    ) -> bytes | None:
        if type(width) is not int or type(height) is not int:
            raise ValueError("script picture dimensions must be integers")
        data = self._picture_bytes(embedded, linked, required=False)
        if data is None:
            return None
        data = CatalogService._prepare_picture(data, max_pixels=8_000_000, crop=None)
        with Image.open(io.BytesIO(data)) as image:
            limits = (width if width > 0 else image.width, height if height > 0 else image.height)
            converted = image.convert("RGB")
        converted.thumbnail(limits)
        output = io.BytesIO()
        converted.save(output, "JPEG", quality=90)
        return output.getvalue()

    def _check_picture_metadata(self, referer: str = "", content: str = "") -> None:
        if self.web is not None and (referer or content not in {"", "*/*"}):
            raise ValueError("script picture request metadata requires a response recording")

    def movie_picture(self) -> tuple[object, object]:
        """Return the embedded data and the link as this run would leave them."""
        if self.picture_data is not None:
            return self.picture_data, self.fields.get("picture", "")
        return self.movie.extras.get(_PICTURE_KEY), self.movie.picture

    def picture_call(self, name: str, values: list[Any]) -> Any:
        """Run the host functions for the movie picture, or return NOT_HANDLED."""
        embedded, linked = self.movie_picture()
        allowed = self.script.picture and "picture" not in self.locks
        if not values:
            if name == "cansetpicture":
                return allowed
            if name == "pictureexists":
                return bool(embedded or linked)
            if name == "removepicture":
                if allowed:
                    self.fields["picture"] = self.picture_data = ""
                return allowed
            detail = name.removeprefix("get").removeprefix("picture")
            if detail in {*_PICTURE_PROPERTIES, "path", "fullpath", "status", "size"}:
                return self._picture_details(detail, embedded, linked)
            return NOT_HANDLED
        if name == "exportpicture" and len(values) == 1:
            return self.export_picture(values[0], embedded, linked)
        arity = {"getpicture": 1, "getpicture2": 2, "getpicture3": 3}
        if (name, len(values)) in {
            *arity.items(),
            ("importpicture", 1),
            ("importpicture2", 2),
            ("convertpicture", 2),
        }:
            if not allowed:
                return False
            if name in arity:
                if not all(isinstance(value, str) for value in values):
                    raise ValueError("script GetPicture arguments must be strings")
                self._check_picture_metadata(*values[1:])
                picture = self.download_picture(values[0])
            elif name == "convertpicture":
                picture = self._converted_picture(embedded, linked, *values)
            else:
                picture = self._read_picture(values[0])
            return picture is not None and self.set_picture_bytes(picture)
        return NOT_HANDLED

    def file_call(self, name: str, values: list[Any]) -> Any:
        """Run file functions against approved inputs and staged outputs only."""
        if values and isinstance(values[0], str):
            path = values[0]
            if len(values) == 1:
                if name == "deletefile":
                    return self.files.discard_staged(path)
                if name == "fileexists":
                    return self.files.exists(path)
                if name == "getfilesize":
                    return float(self.files.file_size(path))
                if name == "directoryexists":
                    return self.files.folder_exists(path)
                if name == "createfolder":
                    return self.files.create_folder(path)
                if name == "directoryisempty":
                    return self.files.folder_is_empty(path)
                if name == "extractfilename":
                    return ntpath.basename(path)
                if name == "extractfilepath":
                    return path[: len(path) - len(ntpath.basename(path))]
                if name == "extractfileext":
                    return ntpath.splitext(path)[1]
            if len(values) == 2 and isinstance(values[1], str):
                if name == "changefileext":
                    return ntpath.splitext(path)[0] + values[1]
                if name == "listdirectory":
                    return self.files.list_folder(path, values[1])
                if name == "movefile":
                    return self.files.move(path, values[1])
            if name == "copyfile" and len(values) == 3 and isinstance(values[1], str):
                return self.files.copy(path, values[1], bool(values[2]))
        if name == "launch" and len(values) == 2:
            raise ValueError("Scripts cannot launch programs.")
        return NOT_HANDLED

    def regex_call(self, name: str, values: list[Any]) -> Any:
        engine = self.regex
        if any(not isinstance(value, (str, int)) for value in values):
            raise ValueError("script regular expression arguments must be text or integers")
        texts = [value for value in values if isinstance(value, str)]
        call = (name, len(texts), len(values))
        if call == ("regexprmodifiers", 1, 1):
            return engine.set_modifiers(texts[0])
        if call == ("regexprset", 1, 1):
            return engine.set(texts[0])
        if call == ("regexprexec", 1, 1):
            return engine.execute(texts[0])
        if call == ("regexprsetexec", 2, 2):
            engine.set(texts[0])
            return engine.execute(texts[1])
        if call == ("regexprexecnext", 0, 0):
            return engine.execute_next()
        if call == ("regexprexecpos", 0, 1):
            return engine.execute_position(values[0])
        if call == ("regexprsubstitute", 1, 1):
            return engine.substitute(texts[0])
        if call == ("regexprsetsubstitute", 3, 3):
            engine.set(texts[0])
            return engine.substitute(texts[2]) if engine.execute(texts[1]) else ""
        if call == ("regexprreplace", 2, 3):
            return engine.replace(texts[0], texts[1], bool(values[2]))
        if call == ("regexprsetreplace", 3, 4):
            engine.set(texts[0])
            return engine.replace(texts[1], texts[2], bool(values[3]))
        if call == ("subexprmatchcount", 0, 0):
            return engine.group_count()
        if call == ("regexprmatch", 0, 1):
            return engine.group(values[0])
        if call == ("regexprmatchpos", 0, 1):
            return engine.position(values[0])
        if call == ("regexprmatchlen", 0, 1):
            return engine.length(values[0])
        if call == ("regexprdebug", 0, 1):
            return None
        return NOT_HANDLED

    def tell(self, message: str) -> None:
        """Show a message and continue. The callback may return False to stop the run."""
        self.notices += 1
        if self.notices > _MAX_NOTICES:
            raise ValueError("script message limit reached")
        if self.notify is not None and self.notify(message) is False:
            raise ScriptCancelled

    def export_picture(self, name: str, embedded: object, linked: object) -> bool:
        data = self._picture_bytes(embedded, linked, required=True)
        if data is None:
            return False
        self.files.write(
            name, CatalogService._prepare_picture(data, max_pixels=8_000_000, crop=None)
        )
        return True

    def set_picture_bytes(self, picture: bytes) -> bool:
        with Image.open(io.BytesIO(picture)) as image:
            extension = (image.format or "").lower()
        if extension not in {"jpeg", "png", "gif", "bmp", "webp"}:
            raise ValueError("unsupported script movie picture format")
        self.fields["picture"] = f"picture.{extension}"
        self.picture_data = base64.b64encode(picture).decode("ascii")
        return True

    def download_picture(self, url: str) -> bytes | None:
        if not isinstance(url, str):
            raise ValueError("script picture URL must be a string")
        try:
            payload = self.web.picture(url) if self.web else self.responses.get(("GET", url, ""))
        except ScriptConnectionError:
            if self.raise_connection_errors:
                raise
            return None
        if not isinstance(payload, bytes):
            raise ValueError("no recorded script picture for GET request")
        return CatalogService._prepare_picture(payload, max_pixels=8_000_000, crop=None)

    def web_response(self, method: str, url: str, body: str, content: str = _FORM) -> str:
        if not isinstance(url, str) or not isinstance(body, str):
            raise ValueError("script request URL and body must be strings")
        if self.web is not None:
            try:
                return self.web.request(method, url, body, content)
            except ScriptConnectionError:
                if self.raise_connection_errors:
                    raise
                return ""
        try:
            response = self.responses[method, url, body]
        except KeyError as error:
            raise ValueError(f"no recorded script response for {method} request") from error
        if not isinstance(response, str):
            raise ValueError(f"recorded script response for {method} must contain text")
        return response

    def member_call(
        self, receiver: Any, member: str, arguments: list[Any], local: dict[str, Any]
    ) -> Any:
        if receiver in (("name", "tstringlist"), ("name", "tstringlistex")) and (
            member == "create" and not arguments
        ):
            return _StringList([])
        if (
            receiver == ("name", "tjvsimplexml")
            and member == "create"
            and (len(arguments) == 1 and self.evaluate(arguments[0], local) is None)
        ):
            return _XmlDocument()
        instance = self.evaluate(receiver, local)
        if instance is None and member == "free" and not arguments:
            return None
        values = [self.evaluate(arg, local) for arg in arguments]
        if isinstance(instance, (_XmlDocument, ET.Element, _XmlItems, _XmlProperty)):
            return self.xml_call(instance, member, values)
        if not isinstance(instance, _StringList) or instance.freed:
            raise ValueError("member access requires an active script object")
        items = instance.items
        if (member, len(values)) in {("getvalue", 1), ("setvalue", 2)} and all(
            isinstance(value, str) for value in values
        ):
            key = values[0]
            for index, item in enumerate(items):
                name, separator, value = item.partition("=")
                if separator and name.casefold() == key.casefold():
                    if member == "getvalue":
                        return value
                    if values[1]:
                        replacement = f"{key}={values[1]}"
                        instance.check_size(replacement, replacing=item)
                        self.charge_list_text(replacement)
                        items[index] = replacement
                    else:
                        del items[index]
                    return None
            if member == "getvalue":
                return ""
            if values[1]:
                replacement = f"{key}={values[1]}"
                if len(items) >= _MAX_LIST_ITEMS:
                    raise ValueError("script list item limit reached")
                instance.check_size(replacement)
                self.charge_list_text(replacement)
                items.append(replacement)
            return None
        if not values:
            if member == "count":
                return len(items)
            if member == "text":
                return "".join(line + "\r\n" for line in items)
            if member == "sort":
                items.sort(key=str.casefold)
                return None
            if member in {"free", "clear"}:
                items.clear()
                instance.freed = member == "free"
                return None
        if len(values) == 1 and isinstance(values[0], str):
            text = values[0]
            if member == "loadfromfile":
                raw = self.files.read(text)
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = raw.decode("cp1252", errors="replace")
                self.charge_list_text(text)
                instance.set_text(text)
                return None
            if member == "savetofile":
                payload = "".join(line + "\r\n" for line in items).encode("utf-8")
                self.files.write(text, payload)
                return None
            if member == "set_text":
                self.charge_list_text(text)
                instance.set_text(text)
                return None
            if member == "set_commatext":
                self.charge_list_text(text)
                instance.set_comma_text(text)
                return None
            if member in {"add", "append"}:
                if len(items) >= _MAX_LIST_ITEMS:
                    raise ValueError("script list item limit reached")
                instance.check_size(text)
                self.charge_list_text(text)
                items.append(text)
                return len(items) - 1 if member == "add" else None
            if member == "indexofname":
                return next(
                    (
                        i
                        for i, item in enumerate(items)
                        if "=" in item and item.partition("=")[0].casefold() == text.casefold()
                    ),
                    -1,
                )
            if member == "indexof":
                return next(
                    (i for i, item in enumerate(items) if item.casefold() == text.casefold()), -1
                )
        if values and type(values[0]) is int:
            index = values[0]
            valid = 0 <= index < len(items)
            if len(values) == 1 and member == "getname":
                return items[index].split("=", 1)[0] if valid and "=" in items[index] else ""
            if len(values) == 1 and member == "getstring":
                return items[index] if valid else ""
            if len(values) == 2 and member == "setstring" and isinstance(values[1], str):
                if valid:
                    instance.check_size(values[1], replacing=items[index])
                    self.charge_list_text(values[1])
                    items[index] = values[1]
                return None
            if len(values) == 2 and member == "insert" and isinstance(values[1], str):
                if not 0 <= index <= len(items):
                    raise ValueError("Script list index out of range.")
                if len(items) >= _MAX_LIST_ITEMS:
                    raise ValueError("script list item limit reached")
                instance.check_size(values[1])
                self.charge_list_text(values[1])
                items.insert(index, values[1])
                return None
            if len(values) == 1 and member == "delete" and valid:
                del items[index]
                return None
            if (
                len(values) == 2
                and member == "exchange"
                and valid
                and type(values[1]) is int
                and 0 <= values[1] < len(items)
            ):
                other = values[1]
                items[index], items[other] = items[other], items[index]
                return None
        raise ValueError(f"unsupported AMC script string list operation: {member}")

    def xml_call(
        self,
        instance: _XmlDocument | ET.Element | _XmlItems | _XmlProperty,
        member: str,
        values: list[Any],
    ) -> Any:
        if isinstance(instance, _XmlDocument) and not instance.freed:
            if member == "root" and not values:
                return instance.root
            if member == "free" and not values:
                instance.root = None
                instance.freed = True
                return None
            if member == "savetofile" and len(values) == 1 and isinstance(values[0], str):
                if instance.root is None:
                    raise ValueError("Script XML has no document to save.")
                document = ET.tostring(instance.root, encoding="utf-8", xml_declaration=True)
                self.files.write(values[0], document)
                return None
            if (
                member in {"loadfromstring", "loadfromfile"}
                and len(values) == 1
                and isinstance(values[0], str)
            ):
                text = self.files.read(values[0]) if member == "loadfromfile" else values[0]
                if len(text) > _MAX_VALUE:
                    raise ValueError("script XML exceeds limits or contains a document type")
                self.charge_list_text(text if isinstance(text, str) else text.decode("latin-1"))
                try:
                    instance.root = safe_xml(text, forbid_dtd=True)
                except DefusedXmlException as error:
                    raise ValueError(
                        "script XML exceeds limits or contains a document type"
                    ) from error
                except ET.ParseError as error:
                    instance.root = None
                    return str(error)
                return ""
        if isinstance(instance, ET.Element) and not values:
            if member == "name":
                return instance.tag
            if member == "value":
                return instance.text or ""
            if member == "items":
                return _XmlItems(tuple(instance))
            if member == "properties":
                return _XmlItems(
                    tuple(_XmlProperty(key, value) for key, value in instance.attrib.items())
                )
        if isinstance(instance, _XmlProperty) and not values:
            if member == "name":
                return instance.name
            if member == "value":
                return instance.value
        if isinstance(instance, _XmlItems):
            if member == "count" and not values:
                return len(instance.items)
            if member == "getitem" and len(values) == 1 and type(values[0]) is int:
                index = values[0]
                return instance.items[index] if 0 <= index < len(instance.items) else None
            if member == "getitemnamed" and len(values) == 1 and isinstance(values[0], str):
                name = values[0].casefold()
                return next(
                    (
                        item
                        for item in instance.items
                        if (item.tag if isinstance(item, ET.Element) else item.name).casefold()
                        == name
                    ),
                    None,
                )
        raise ValueError(f"unsupported AMC script XML operation: {member}")

    def charge_list_text(self, text: str) -> None:
        self.list_characters += len(text)
        if self.list_characters > 8 * _MAX_VALUE:
            raise ValueError("script cumulative list text limit reached")

    def request_decision(self, title: str, message: str) -> bool:
        if self.decisions:
            return self.decisions.popleft()
        if self.confirm is None:
            raise ValueError(f"{title} requires a decision; supply --decision yes or no")
        answer = self.confirm(title, message)
        if answer is None:
            raise ScriptCancelled
        return answer

    def execute_tree_picker(self, name: str, arguments: list[Any], local: dict[str, Any]) -> bool:
        message = ""
        if name in {"picktreeexec3", "picktreeexec4"}:
            message = self.evaluate(arguments[0], local)
            if not isinstance(message, str):
                raise ValueError("script tree prompt must be a string")
            arguments = arguments[1:]
        address = self.reference(arguments[0], local)
        identifier = self.reference(arguments[1], local) if len(arguments) == 2 else None
        index = -1
        selected = ""
        if self.choices or self.tree_more:
            if self.selection:
                value = self.selection.popleft()
                index = next(
                    (i for i, item in enumerate(self.choices) if value == item.address), -1
                )
                if index == -1:
                    raise ValueError("script field choice is not offered by this picker")
            elif self.pick_indices:
                index = self.pick_indices.popleft()
            elif self.choose_tree is not None or self.choose_field is not None:
                labels = Offer(
                    [item.label for item in self.choices]
                    + ["More results…"] * bool(self.tree_more),
                    kind="tree",
                    headings=self.tree_headings,
                    places=(item.heading for item in self.choices),
                    addresses=(item.address for item in self.choices),
                    more=bool(self.tree_more),
                )
                if self.choose_tree is not None:
                    choice = self.choose_tree(self.tree_title, message, labels)
                else:
                    assert self.choose_field is not None
                    choice = self.choose_field(labels)
                if choice is None:
                    raise ScriptCancelled
                index = -2 if self.tree_more and choice == len(self.choices) else choice
            else:
                raise ValueError("script requires another choice; supply --field or --pick-index")
            if index == -2 and self.tree_more:
                selected = self.tree_more
            elif 0 <= index < len(self.choices):
                item = self.choices[index]
                selected = item.address
                index = item.identifier
            else:
                raise ValueError("invalid script tree choice index")
        address.scope[address.name] = selected
        if identifier is not None:
            identifier.scope[identifier.name] = index
        return index != -1

    def call(self, name: str, arguments: list[Any], local: dict[str, Any]) -> Any:
        if name == "insert" and len(arguments) == 3:
            target = self.reference(arguments[1], local)
            source, value, position = (self.evaluate(arg, local) for arg in arguments)
            if (
                not isinstance(source, str)
                or not isinstance(value, str)
                or type(position) is not int
            ):
                raise ValueError("script Insert requires two strings and an integer position")
            if len(source) + len(value) > _MAX_VALUE:
                raise ValueError("script string size limit reached")
            start = max(position - 1, 0)
            target.scope[target.name] = value[:start] + source + value[start:]
            return None
        if name in {"setlength", "setarraylength"} and len(arguments) == 2:
            target = self.reference(arguments[0], local)
            array = target.scope[target.name]
            size = self.evaluate(arguments[1], local)
            if not isinstance(array, _Array) or array.kind.size is not None:
                raise ValueError("script SetLength requires a dynamic array")
            if type(size) is not int or not 0 <= size <= _MAX_ARRAY_SIZE:
                raise ValueError("script array size exceeds the array item limit")
            self.charge_array_slots(len(array.items))
            items = {offset: item for offset, item in array.items.items() if offset < size}
            target.scope[target.name] = _Array(array.kind, size, items)
            return None
        if name == "delete" and len(arguments) == 3:
            target = self.reference(arguments[0], local)
            value, position, count = (self.evaluate(arg, local) for arg in arguments)
            if not isinstance(value, str) or type(position) is not int or type(count) is not int:
                raise ValueError("script Delete requires a string, integer position and count")
            if position > 0 and count > 0:
                start = position - 1
                target.scope[target.name] = value[:start] + value[start + count :]
            return None
        if name == "strset" and len(arguments) == 3:
            char = self.evaluate(arguments[0], local)
            index = self.evaluate(arguments[1], local)
            target = self.reference(arguments[2], local)
            value = target.scope[target.name]
            if (
                not isinstance(char, str)
                or len(char) != 1
                or type(index) is not int
                or not isinstance(value, str)
            ):
                raise ValueError("StrSet requires a character, index and string variable")
            if 1 <= index <= len(value):
                target.scope[target.name] = value[: index - 1] + char + value[index:]
            return None
        if name == "decodedate" and len(arguments) == 4:
            decoded = _decode_date(self.evaluate(arguments[0], local))
            targets = [self.reference(argument, local) for argument in arguments[1:]]
            for target, component in zip(targets, (decoded.year, decoded.month, decoded.day)):
                target.scope[target.name] = component
            return None
        if (name, len(arguments)) in {("picklistexec", 2), ("picklistexec2", 3)}:
            prompt = self.evaluate(arguments[0], local)
            if not isinstance(prompt, str):
                raise ValueError("script list prompt must be a string")
            selected = self.reference(arguments[1], local)
            list_index = -1
            if len(self.pick_list) == 1:
                list_index = 0
            elif self.pick_list:
                if self.pick_indices:
                    list_index = self.pick_indices.popleft()
                elif self.choose_field is not None or self.choose_tree is not None:
                    offered = Offer(self.pick_list)
                    list_choice = (
                        self.choose_tree(self.pick_title, prompt, offered)
                        if self.choose_tree is not None
                        else self.choose_field(offered)
                        if self.choose_field is not None
                        else None
                    )
                    if list_choice is None:
                        raise ScriptCancelled
                    list_index = list_choice
                else:
                    raise ValueError("script requires a list choice; supply --pick-index")
                if not 0 <= list_index < len(self.pick_list):
                    raise ValueError("invalid script list choice index")
            selected.scope[selected.name] = self.pick_list[list_index] if list_index >= 0 else ""
            if len(arguments) == 3:
                destination = self.reference(arguments[2], local)
                destination.scope[destination.name] = list_index
            return list_index >= 0
        if name == "input" and len(arguments) == 3:
            target = self.reference(arguments[2], local)
            title, message, default = (self.evaluate(arg, local) for arg in arguments)
            if not all(isinstance(item, str) for item in (title, message, default)):
                raise ValueError("script Input requires three string arguments")
            answer: str | None
            if self.inputs:
                answer = self.inputs.popleft()
            elif self.prompt_input is not None:
                answer = self.prompt_input(title, message, default)
                if answer is None:
                    raise ScriptCancelled
            else:
                raise ValueError("script requires a text response; supply --input")
            if len(answer) > _MAX_VALUE:
                raise ValueError("script string size limit reached")
            target.scope[target.name] = answer
            return True
        if name in _TREE_ARITIES and len(arguments) == _TREE_ARITIES[name]:
            return self.execute_tree_picker(name, arguments, local)

        if (
            name in {"htmldecode", "htmlremovetags"}
            and len(arguments) == 1
            and arguments[0][0] == "name"
        ):
            value = self.evaluate(arguments[0], local)
            if not isinstance(value, str):
                raise ValueError(f"{name} requires a script string variable")
            transformed = (
                html.unescape(value)
                if name == "htmldecode"
                else re.sub(r"<[^>]*(?:>|$)", "", value)
            )
            self.assign(local, arguments[0][1], transformed)
            return None

        if name in self.scope.routines:
            owner, routine = self.scope.routines[name]
            params, references, variables, result_default, returns_value, body = routine
            if len(params) != len(arguments):
                raise ValueError(f"wrong argument count for {name}")
            frame = self.initialize_variables({**variables, "result": result_default})
            if returns_value:
                frame[name] = _VariableReference(frame, "result")
            for param, argument in zip(params, arguments, strict=True):
                frame[param] = (
                    self.reference(argument, local)
                    if param in references
                    else self.copy_value(self.evaluate(argument, local))
                )
            previous_scope = self.scope
            self.scope = owner
            try:
                self.execute(body, frame)
            except _ExitRoutine:
                pass
            except _LoopControl as error:
                raise ValueError(f"{error} must be inside a loop") from error
            finally:
                self.scope = previous_scope
            return frame.get("result")
        values = [self.evaluate(arg, local) for arg in arguments]
        # Long text makes every host call slower, so it uses the step allowance faster.
        self.steps += sum(len(value) for value in values if isinstance(value, str)) // 4096
        if name in _GET_ARITIES and len(values) == _GET_ARITIES[name]:
            if not all(isinstance(value, str) for value in values):
                raise ValueError("script GetPage arguments must be strings")
            url, referer, cookies, accept, headers = [*values, "", "", "", ""][:5]
            if self.web is not None and (
                referer or cookies or headers or accept not in {"", "*/*"}
            ):
                raise ValueError("script GET request metadata requires a response recording")
            return self.web_response("GET", url, "")
        if name in DIRECTORIES and not values:
            return DIRECTORIES[name]
        if name in {"dircurrentcatalog", "filecurrentcatalog"} and not values:
            if not self.catalog_name:
                return ""
            return CATALOG_DIR + (self.catalog_name if name == "filecurrentcatalog" else "")
        if "picture" in name and "extra" not in name:
            result = self.picture_call(name, values)
            if result is not NOT_HANDLED:
                return result
        if "regexpr" in name or name == "subexprmatchcount":
            result = self.regex_call(name, values)
            if result is not NOT_HANDLED:
                return result
        for handler in (self.file_call, pure_function):
            result = handler(name, values)
            if result is not NOT_HANDLED:
                return result
        if name == "urlencode" and len(values) == 1 and isinstance(values[0], str):
            return quote(values[0], safe=_URL_PARAM_SAFE)
        if name == "urldecode" and len(values) == 1 and isinstance(values[0], str):
            return unquote(values[0])
        if name == "chr" and len(values) == 1 and type(values[0]) is int:
            if not 0 <= values[0] <= 0x10FFFF or 0xD800 <= values[0] <= 0xDFFF:
                raise ValueError("invalid script character code")
            return chr(values[0])
        if name == "picklisttitle" and len(values) == 1 and isinstance(values[0], str):
            self.pick_title = values[0]
            return None
        if name == "picklistdefaulttitle" and not values:
            self.pick_title = "Select a result"
            return None
        if name == "picklistclear" and not values:
            self.pick_list.clear()
            return None
        if name == "picklistcount" and not values:
            return len(self.pick_list)
        if name == "picklistadd" and len(values) == 1 and isinstance(values[0], str):
            self.charge_list_text(values[0])
            self.pick_list.append(values[0])
            return None
        if name in {"postpage", "postpage2", "postpage3"}:
            arity = {"postpage": 2, "postpage2": 6, "postpage3": 7}[name]
            if len(values) == arity:
                content = values[2] if arity > 2 else _FORM
                if self.web is not None and arity > 2:
                    header = values[6] if arity == 7 else ""
                    if not isinstance(header, str):
                        raise ValueError("script POST headers must be a string")
                    if (
                        values[3]
                        or values[5]
                        or (header and header.strip().lower() != f"content-type={content}".lower())
                    ):
                        raise ValueError(
                            "live script POST only supports a matching Content-Type header"
                        )
                return self.web_response("POST", values[0], values[1], content)
        if name == "getoption" and len(values) == 1:
            return self.options.get(str(values[0]).casefold(), -1)
        if name == "getparam" and len(values) == 1:
            return self.parameters.get(str(values[0]).casefold(), "")
        if name == "setoption" and len(values) == 2 and type(values[1]) is int:
            option = str(values[0]).casefold()
            if 0 <= values[1] < self.option_sizes.get(option, 0):
                self.options[option] = values[1]
            return None
        if name == "setparam" and len(values) == 2 and isinstance(values[1], str):
            parameter = str(values[0]).casefold()
            if parameter in self.parameters:
                self.parameters[parameter] = values[1]
            return None
        if name == "error" and not values:
            raise ValueError("The script stopped with an error.")
        if name.startswith("getscript") and not values:
            detail = name.removeprefix("getscript")
            if detail in {"filename", "fullpath"}:
                filename = PureWindowsPath(self.script.path).name
                return filename if detail == "filename" else DIRECTORIES["dirscripts"] + filename
            if detail in _SCRIPT_DETAILS:
                return getattr(self.script, detail)
        if name == "setstatic" and len(values) == 2:
            key, value = str(values[0]).casefold(), str(values[1])
            if (
                len(self.static) >= 1024
                and key not in self.static
                or sum(len(k) + len(v) for k, v in self.static.items() if k != key)
                + len(key)
                + len(value)
                > _MAX_VALUE
            ):
                raise ValueError("script static storage limit reached")
            self.static[key] = value
            return None
        if name == "getstatic" and len(values) == 1:
            return self.static.get(str(values[0]).casefold(), "")
        if name == "getiteration" and not values:
            return self.iteration
        if name == "getiterationcount" and not values:
            return self.iteration_count
        if name == "raiseconnectionerrors" and len(values) == 1:
            self.raise_connection_errors = bool(values[0])
            return None
        if name == "sleep" and len(values) == 1:
            delay = values[0]
            if type(delay) is not int or delay < 0 or self.sleep_ms + delay > 5000:
                raise ValueError("script sleep limit reached")
            self.sleep_ms += delay
            if self.web is not None:
                time.sleep(delay / 1000)
            return None
        if name == "ord" and len(values) == 1:
            if type(values[0]) in (int, bool):
                return int(values[0])
            if isinstance(values[0], str) and len(values[0]) == 1:
                return ord(values[0])
            raise ValueError("Ord expects a single character or ordinal")
        if name in {"findline", "findfullline"} and len(values) == 3:
            pattern, strings, start = values
            if (
                not isinstance(pattern, str)
                or not isinstance(strings, _StringList)
                or strings.freed
                or type(start) is not int
            ):
                raise ValueError(
                    "script line search expects a pattern, active list and start index"
                )
            for index in range(max(start, 0), len(strings.items)):
                self.tick()
                line = strings.items[index]
                if line == pattern if name == "findfullline" else bool(pattern) and pattern in line:
                    return index
            return -1
        if name == "strtofloat" and len(values) == 1 and isinstance(values[0], str):
            text = values[0].strip()
            if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text):
                return 0.0
            value = float(text)
            return value if math.isfinite(value) else 0.0
        if name == "round" and len(values) == 1:
            number = values[0]
            if type(number) not in {int, float} or not -(2**63) <= number < 2**63:
                raise ValueError("script Round expects a number within the integer range")
            return round(number)
        if name == "floattostr" and len(values) == 1:
            return format(float(values[0]), ".15g")
        if name == "date" and not values:
            return (date.today() - _DATE_EPOCH).days
        if name == "datetostr" and len(values) == 1:
            return _decode_date(values[0]).isoformat()
        if name in {"utf8encode", "utf8decode"} and len(values) == 1:
            return values[0]  # The host already decodes request bodies to Unicode.
        if name == "acceptlicense" and len(values) == 1 and type(values[0]) is int:
            version = values[0]
            if self.license_accepted is not None and version <= self.license_accepted:
                return True
            terms = self.script.license.replace("|", "\n").strip()
            accepted = self.request_decision(
                f"Accept license for {self.script.title}",
                terms or "The script asks you to accept a license but does not include its text.",
            )
            if accepted:
                self.license_accepted = version
            return accepted
        if name in {"showconfirmation", "showwarning"} and len(values) == 1:
            return self.request_decision(
                "Script confirmation" if name == "showconfirmation" else "Script warning",
                str(values[0]),
            )
        if name in {"showinformation", "showmemo", "showmessage", "showerror"} and len(values) == 1:
            if self.notify is None and name in {"showmessage", "showerror"}:
                # Without a way to show it, a failure message must not look like success.
                raise ValueError(str(values[0])[:300])
            self.tell(str(values[0]))
            return None
        if "extra" in name:
            return self.extra_call(name, values)
        if name == "getcustomfieldcount" and not values:
            return len(self.custom_fields)
        if name == "getcustomfieldtag" and len(values) == 1:
            index = values[0]
            fields = tuple(self.custom_fields.values())
            return fields[index].tag if type(index) is int and 0 <= index < len(fields) else ""
        if name in {
            "getcustomfield",
            "getcustomfieldname",
            "getcustomfieldtype",
            "customfieldexists",
            "cansetcustomfield",
            "setcustomfield",
        } and len(values) == (2 if name == "setcustomfield" else 1):
            custom_field = self.custom_fields.get(str(values[0]).casefold())
            if name == "customfieldexists":
                return custom_field is not None
            writable = (
                custom_field is not None
                and not custom_field.options.excluded_in_scripts
                and _normalized("custom_fields." + custom_field.tag) not in self.locks
                and _normalized(custom_field.tag) not in self.excluded_fields
            )
            if name == "cansetcustomfield":
                return writable
            if name == "setcustomfield":
                if custom_field is not None and writable:
                    value = values[1]
                    if not isinstance(value, str) or len(value) > _MAX_VALUE:
                        raise ValueError(
                            "SetCustomField requires a string within the script size limit"
                        )
                    self.custom_values[custom_field.tag] = custom_field.stored(value)
                return None
            if custom_field is None:
                return ""
            if name == "getcustomfieldname":
                return custom_field.label
            if name == "getcustomfieldtype":
                return custom_field.kind
            return self.custom_values.get(custom_field.tag, custom_field.value)
        if name == "getfieldcount" and not values:
            return len(_FIELD_TAGS)
        if name in {"getfieldtag", "getfieldname"} and len(values) == 1:
            idx = values[0]
            if type(idx) is not int or not 0 <= idx < len(_FIELD_TAGS):
                return ""
            tag = _FIELD_TAGS[idx]
            return tag if name == "getfieldtag" else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tag)
        if name == "getfieldtype" and len(values) == 1:
            index = values[0]
            valid = type(index) is int and 0 <= index < len(_FIELD_TAGS)
            return _FIELD_TYPES.get(index, "ftString") if valid else ""
        if name == "getfieldls":
            name = "getfield"
        if name == "getfield" and len(values) == 1:
            if values[0] == 38:
                return PICTURE_STATUS[self._picture_status(*self.movie_picture())]
            if values[0] == 39:
                return str(len(self.extras))
            if values[0] == 0:
                return str(self.movie.number if self.number is None else self.number)
            if values[0] == 2:
                return str(self.fields.get("color_tag", self.movie.color_tag) or 0)
            field = self.field(values[0])
            stored_value = self.fields.get(field, getattr(self.movie, field))
            return "" if stored_value is None else str(stored_value)
        if name == "setfield" and len(values) == 2:
            field = self.field(values[0])
            if not self.can_set_field(field):
                return None
            value = values[1]
            if not isinstance(value, str) or len(value) > _MAX_VALUE:
                raise ValueError("SetField requires a string within the script size limit")
            if field == "number":
                self.number = int(value) if re.fullmatch(r"\s*[0-9]{1,9}\s*", value) else 0
            elif field == "checked":
                self.fields[field] = value.casefold() not in {"", "0", "false"}
            elif field == "color_tag":
                color = int(value) if re.fullmatch(r"\s*[0-9]{1,9}\s*", value) else 0
                current = self.movie.color_tag
                # An unset tag reads back as 0, so writing 0 again is not a change.
                self.fields[field] = color % _COLOR_TAGS or (0 if current else current)
            elif field in {
                "year",
                "length",
                "video_bitrate",
                "audio_bitrate",
                "file_size",
                "media_count",
            }:
                try:
                    integer = int(value)
                except ValueError:
                    integer = -1
                self.fields[field] = None if integer == -1 else integer
            elif field in {"rating", "user_rating", "framerate"}:
                try:
                    rating = float(value.replace(",", "."))
                except ValueError:
                    rating = -1.0
                self.fields[field] = (
                    None if rating == -1 else rating if field == "framerate" else round(rating, 1)
                )
            else:
                self.fields[field] = value
            return None
        if name == "cansetfield" and len(values) == 1:
            return values[0] not in (38, 39) and self.can_set_field(self.field(values[0]))
        if name == "picktreeclear" and not values:
            self.choices.clear()
            self.tree_headings.clear()
            self.tree_more = ""
            return None
        if (
            name == "picktreeadd"
            and len(values) == 2
            and all(isinstance(item, str) for item in values)
        ):
            label, address = values
            self.charge_list_text(label)
            self.charge_list_text(address)
            if address:
                self.choices.append(
                    _TreeChoice(label, address, len(self.choices), len(self.tree_headings) - 1)
                )
            else:
                self.tree_headings.append(label)
            return None
        if name == "picktreesort" and not values:

            def alphabetic(item: _TreeChoice) -> tuple[str, int, str]:
                label = item.label.casefold()
                if item.heading < 0:
                    return label, item.heading, label
                return self.tree_headings[item.heading].casefold(), item.heading, label

            self.choices.sort(key=alphabetic)
            return None
        if name == "picktreecount" and not values:
            return len(self.choices) + len(self.tree_headings)
        if name == "picktreecountaddresses" and not values:
            return len(self.choices)
        if (
            name in {"picktreetitle", "picktreemorelink"}
            and len(values) == 1
            and isinstance(values[0], str)
        ):
            if name == "picktreetitle":
                self.tree_title = values[0]
            else:
                self.tree_more = values[0]
            return None
        if name == "picktreedefaulttitle" and not values:
            self.tree_title = "Select a result"
            return None
        if name == "inttostr" and len(values) == 1:
            return str(values[0])
        if name == "strtoint" and len(values) == 2:
            try:
                value = values[0]
                return (
                    int(value[1:], 16)
                    if isinstance(value, str) and value.startswith("$")
                    else int(value)
                )
            except ValueError:
                return values[1]
        if name == "length" and len(values) == 1:
            if isinstance(values[0], _Array):
                return values[0].size
            return len(values[0])
        if name == "getarraylength" and len(values) == 1 and isinstance(values[0], _Array):
            return values[0].size
        if name in {"low", "high"} and len(values) == 1 and isinstance(values[0], _Array):
            array = values[0]
            return array.kind.low if name == "low" else array.kind.low + array.size - 1
        if name == "pos" and len(values) == 2:
            return values[1].find(values[0]) + 1 if values[0] else 0
        if name == "lastpos" and len(values) == 2:
            pattern, text = values
            if not isinstance(pattern, str) or not isinstance(text, str):
                raise ValueError("script last position search expects strings")
            position = 0
            if pattern:
                # StringUtils1 consumes each match before seeking the next.
                for match in re.finditer(re.escape(pattern), text):
                    position = match.start() + 1
            return position
        if name == "strget" and len(values) == 2:
            text, position = values
            return text[position - 1 : position] if position > 0 else ""
        if name == "stringofchar" and len(values) == 2:
            char, count = values
            if not isinstance(char, str) or len(char) != 1 or type(count) is not int:
                raise ValueError("StringOfChar requires one character and an integer count")
            if count > _MAX_VALUE:
                raise ValueError("script string size limit reached")
            return char * max(0, count)
        if name == "copy" and len(values) == 3:
            text, position, count = values
            start = max(position - 1, 0)
            return text[start : start + max(count, 0)]
        if name == "left" and len(values) == 2:
            text, count = values
            return text[: max(count, 0)]
        if name == "stringreplace2" and len(values) == 5:
            text, old, new, ignore_case, replace_all = values
            if not old:
                return text
            # Literal patterns only. Bound output before allocating replacements.
            pattern = re.compile(re.escape(old), re.I if ignore_case else 0)
            limit = 0 if replace_all else 1
            count = (
                sum(1 for _ in pattern.finditer(text))
                if replace_all
                else int(bool(pattern.search(text)))
            )
            if len(text) + count * (len(new) - len(old)) > _MAX_VALUE:
                raise ValueError("script string size limit reached")
            return pattern.sub(lambda _: new, text, count=limit)
        if name == "stringreplace" and len(values) == 3:
            text, old, new = values
            if not old:
                return text
            if len(text) + text.count(old) * max(0, len(new) - len(old)) > _MAX_VALUE:
                raise ValueError("script string size limit reached")
            return text.replace(old, new)
        if "remainingtext" in self.scope.variables:
            if name == "textbefore" and len(values) == 3:
                text, marker, limit = values
                self.assign({}, "remainingtext", text)
                if not marker:
                    return ""
                prefix, match, tail = text.partition(marker)
                if not match:
                    return ""
                self.assign({}, "remainingtext", tail)
                if not limit:
                    return prefix
                _, found, value = prefix.rpartition(limit)
                return value if found else ""
            if name == "textafter" and len(values) == 2:
                text, marker = values
                return text.partition(marker)[2] if marker else ""
            if name == "textbetween" and len(values) == 3:
                text, before, after = values
                self.assign({}, "remainingtext", text)
                if before and after:
                    _, start, tail = text.partition(before)
                    value, end, rest = tail.partition(after)
                    if start and end:
                        self.assign({}, "remainingtext", rest)
                        return value
                return ""
        if name == "checkversion" and len(values) == 3:
            return tuple(values) <= (4, 2, 3)
        if name == "fulltrim" and len(values) == 1 and isinstance(values[0], str):
            return values[0].strip(" \t\n\r")
        if name == "trim" and len(values) == 1:
            return str.strip(values[0])
        if name in {"uppercase", "ansiuppercase"} and len(values) == 1:
            return str.upper(values[0])
        if name == "ansiupfirstletter" and len(values) == 1:
            text = values[0]
            return text[:1].upper()[:1] + text[1:]
        if name == "ansimixedcase" and len(values) == 2:
            text, separators = values
            return "".join(
                char.upper()[:1] if index == 0 or text[index - 1] in separators else char
                for index, char in enumerate(text)
            )
        if name in {"lowercase", "ansilowercase"} and len(values) == 1:
            return str.lower(values[0])
        raise ValueError(f"unsupported AMC script operation: {name}")


def _normalized(name: str) -> str:
    return "".join(character for character in name.casefold() if character.isalnum())


def _extra_field(index: int) -> str:
    if type(index) is not int or not 0 <= index < len(_EXTRA_FIELDS):
        raise ValueError("unsupported AMC supplementary field")
    return _EXTRA_FIELDS[index]


def _load_responses(path: Path | None) -> dict[tuple[str, str, str], str | bytes]:
    if path is None:
        return {}
    with path.open("rb") as stream:
        raw = stream.read(_MAX_RECORDING + 1)
    if len(raw) > _MAX_RECORDING:
        raise ValueError("script response recording exceeds size limit")
    entries = json.loads(raw)
    if not isinstance(entries, list):
        raise ValueError("a script response recording must be a JSON array")
    responses: dict[tuple[str, str, str], str | bytes] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("each script response must be an object")
        method = entry.get("method")
        url = entry.get("url")
        body = entry.get("body", "")
        response = entry.get("response")
        picture = entry.get("picture_base64")
        if method not in ("GET", "POST") or not isinstance(url, str) or not isinstance(body, str):
            raise ValueError("invalid script response recording")
        if isinstance(response, str) and picture is None and len(response) <= _MAX_VALUE:
            payload: str | bytes = response
        elif isinstance(picture, str) and response is None and method == "GET" and not body:
            payload = base64.b64decode(picture, validate=True)
        else:
            raise ValueError("invalid recorded script response body")
        if (method, url, body) in responses:
            raise ValueError("duplicate request in script response recording")
        responses[method, url, body] = payload
    return responses


def _read_source(path: Path) -> str:
    with path.open("rb") as stream:
        raw = stream.read(_MAX_SOURCE + 1)
    return decode_script_source(raw)


def _decode_date(serial: object) -> date:
    if (
        isinstance(serial, bool)
        or not isinstance(serial, (int, float))
        or not -4_000_000 < serial < 4_000_000
    ):
        raise ValueError("script date operation expects a valid date serial")
    try:
        return date.fromordinal(_DATE_EPOCH.toordinal() + int(serial))
    except ValueError as error:
        raise ValueError("script date out of range") from error


def decode_script_source(raw: bytes) -> str:
    if len(raw) > _MAX_SOURCE:
        raise ValueError("script source exceeds size limit")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Preserve the five undefined CP1252 bytes as their corresponding C1
        # code points. Other legacy Windows code pages use them in script text.
        text = raw.decode("cp1252", errors="surrogateescape")
        return re.sub(r"[\udc80-\udcff]", lambda match: chr(ord(match[0]) - 0xDC00), text)


def _unit_bundle(path: Path, source: str) -> Path:
    name = path.name.removesuffix(".bak") if path.suffix.casefold() == ".bak" else path.name
    key = hashlib.sha256((name.casefold() + "\0" + source).encode()).hexdigest()
    return path.parent / ".amc-script-units" / f"{key[:24]}.json"


def _pinned_units(path: Path, source: str) -> dict[str, str]:
    try:
        with _unit_bundle(path, source).open("rb") as stream:
            raw = stream.read(_MAX_UNIT_BUNDLE + 1)
    except FileNotFoundError:
        return {}
    if len(raw) > _MAX_UNIT_BUNDLE:
        raise ValueError("Script unit bundle exceeds size limit.")
    units = json.loads(raw)
    if (
        not isinstance(units, dict)
        or len(units) > _MAX_UNITS
        or any(
            not re.fullmatch(r"[a-z_][a-z0-9_]*", key)
            or not isinstance(value, str)
            or len(value) > _MAX_SOURCE
            for key, value in units.items()
        )
    ):
        raise ValueError("Invalid script unit bundle.")
    return units


def validate_catalog_script(
    path: Path, *, units_dir: Path | None = None, fallback_units_dir: Path | None = None
) -> None:
    """Parse a legacy script and its local dependencies without executing either."""
    try:
        fallback = fallback_units_dir.resolve() if fallback_units_dir is not None else None
        source = _read_source(path)
        _load_program(
            source,
            (units_dir or path.parent).resolve(),
            fallback,
            pinned_units=_pinned_units(path, source),
        )
    except RecursionError as error:
        raise ValueError("script nesting limit reached") from error


def review_script_update(
    destination: Path,
    payload: bytes,
    fallback: Path,
    *,
    pinned_units: dict[str, str] | None = None,
    fetch_unit: Callable[[str], str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Parse downloaded code against installed units without running or replacing it."""
    source = decode_script_source(payload)
    units: dict[str, str] = {}
    try:
        _load_program(
            source,
            destination.parent.resolve(),
            fallback.resolve(),
            hashes=units,
            pinned_units=pinned_units
            if pinned_units is not None
            else _pinned_units(destination, source),
            fetch_unit=fetch_unit,
        )
    except RecursionError as exc:
        raise ValueError("Script nesting limit reached.") from exc
    return source, units


def save_catalog_script(
    destination: Path,
    payload: bytes,
    *,
    fallback_units_dir: Path | None = None,
    pinned_units: dict[str, str] | None = None,
) -> None:
    """Validate a revision before atomically saving it and keeping its previous bytes."""
    source = decode_script_source(payload)
    existing = _pinned_units(destination, source)
    if existing and pinned_units is not None and pinned_units != existing:
        raise ValueError("This script revision already has a different companion bundle.")
    units = pinned_units if pinned_units is not None else existing
    try:
        _load_program(
            source,
            destination.parent.resolve(),
            fallback_units_dir.resolve() if fallback_units_dir is not None else None,
            pinned_units=units,
        )
    except RecursionError as error:
        raise ValueError("script nesting limit reached") from error
    if units and not existing:
        packed = json.dumps(units, ensure_ascii=False).encode("utf-8")
        if len(packed) > _MAX_UNIT_BUNDLE:
            raise ValueError("Script unit bundle exceeds size limit.")
        with _atomic_binary(_unit_bundle(destination, source)) as sidecar:
            sidecar.write(packed)
    with _atomic_binary(destination) as stream:
        stream.write(payload)
        if destination.exists():
            with (
                destination.open("rb") as previous,
                _atomic_binary(destination.with_suffix(".ifs.bak")) as backup,
            ):
                shutil.copyfileobj(previous, backup)


class ScriptSession:
    """Script state that lasts from one movie to the next in a batch."""

    def __init__(self, *, repeat_answers: bool = True) -> None:
        # Prepared answers start again for each movie, or continue through the batch.
        self.repeat_answers = repeat_answers
        self.host: _Host | None = None
        self.source = ""

    @staticmethod
    def new_numbers(previews: Iterable[ScriptMergePreview]) -> dict[int, int]:
        """Collect the movie numbers a batch wants to change."""
        return {p.movie.number: p.number for p in previews if p.number is not None}

    @property
    def exports(self) -> tuple[tuple[str, bytes], ...]:
        return self.host.files.exports() if self.host is not None else ()


def preview_catalog_script(
    path: Path,
    movie: Movie,
    *,
    selected_fields: tuple[str, ...] = (),
    choose_field: Callable[[tuple[str, ...]], int | None] | None = None,
    options: dict[str, int] | None = None,
    parameters: dict[str, str] | None = None,
    settings: Path | None = None,
    responses: Path | None = None,
    units_dir: Path | None = None,
    web_hosts: tuple[str, ...] = (),
    metadata: dict[str, object] | None = None,
    inputs: tuple[str, ...] = (),
    prompt_input: Callable[[str, str, str], str | None] | None = None,
    pick_indices: tuple[int, ...] = (),
    choose_tree: Callable[[str, str, tuple[str, ...]], int | None] | None = None,
    decisions: tuple[bool, ...] = (),
    confirm: Callable[[str, str], bool | None] | None = None,
    notify: Callable[[str], object] | None = None,
    cancelled: Callable[[], bool] | None = None,
    fallback_units_dir: Path | None = None,
    iteration: int = 0,
    iteration_count: int = 1,
    batch_static: dict[str, str] | None = None,
    file_inputs: Mapping[str, bytes] | None = None,
    file_outputs: tuple[str, ...] = (),
    catalog_name: str = "",
    session: ScriptSession | None = None,
) -> ScriptMergePreview:
    """Run a script against one movie and return its proposed changes.

    Pass the same *session* for each movie of a batch. As in AMC, script variables
    then keep their values from one movie to the next.
    """
    if cancelled is not None and cancelled():
        raise ScriptCancelled()
    if responses is not None and web_hosts:
        raise ValueError("choose a response recording or live web access, not both")
    source = _read_source(path)
    selections = []
    for field in selected_fields:
        if field not in _FIELD_IDS:
            raise ValueError(f"unsupported field choice: {field!r}")
        selections.append(str(_FIELD_IDS[field]))
    script = inspect_script(path)
    if settings is not None:
        script = load_script_configuration(script, settings)
    script = configure_script(script, options=options, parameters=parameters)
    if metadata is None:
        metadata = {}
    web = ScriptWeb(web_hosts) if web_hosts else None
    try:
        host = session.host if session is not None else None
        if host is not None:
            assert session is not None
            if session.source != source:
                raise ValueError("Script changed during preview. Preview again.")
            host.next_movie(movie, metadata, web)
            host.choose_field, host.choose_tree = choose_field, choose_tree
            host.prompt_input, host.confirm = prompt_input, confirm
            host.notify, host.cancelled = notify, cancelled
            if session.repeat_answers:
                host.selection = deque(selections)
                host.inputs = deque(inputs)
                host.pick_indices = deque(pick_indices)
                host.decisions = deque(decisions)
        else:
            host = _Host(
                movie,
                script,
                source,
                tuple(selections),
                choose_field,
                _load_responses(responses),
                (units_dir or path.parent).resolve(),
                web,
                metadata,
                inputs,
                prompt_input,
                pick_indices,
                choose_tree,
                decisions,
                confirm,
                notify,
                cancelled,
                fallback_units_dir.resolve() if fallback_units_dir is not None else None,
                _pinned_units(path, source),
                ScriptFiles(file_inputs or {}, file_outputs),
                catalog_name,
            )
            if session is not None:
                session.host, session.source = host, source
        if not 0 <= iteration < iteration_count:
            raise ValueError("invalid script iteration")
        host.iteration = iteration
        host.iteration_count = iteration_count
        if batch_static is not None:
            host.static = batch_static.copy()
        try:
            host.run()
        except _ExitRoutine:
            pass
    except _LoopControl as error:
        raise ValueError(f"{error} must be inside a loop") from error
    except RecursionError as error:
        raise ValueError("script nesting limit reached") from error
    preview = preview_script_merge(script, movie, fields=host.fields)
    if host.number is not None and host.number != movie.number:
        if host.number < 1:
            raise ValueError("The script set a movie number below 1.")
        change = ScriptFieldChange("number", movie.number, host.number)
        preview = replace(preview, changes=(*preview.changes, change), number=host.number)
    if host.picture_data is not None:
        old_picture = movie.extras.get(_PICTURE_KEY)
        new_picture = host.picture_data or None
        if new_picture != old_picture:
            candidate = preview.movie.to_dict()
            if new_picture:
                candidate["extras"][_PICTURE_KEY] = new_picture
            else:
                del candidate["extras"][_PICTURE_KEY]
            change = ScriptFieldChange(f"extras.{_PICTURE_KEY}", old_picture, new_picture)
            preview = replace(
                preview, movie=Movie.from_dict(candidate), changes=(*preview.changes, change)
            )
    values: dict[str, str] = {}
    changes = []
    for custom_field in host.custom_fields.values():
        value = host.custom_values.get(custom_field.tag, custom_field.value)
        if value != custom_field.value:
            values[custom_field.tag] = value
            changes.append(
                ScriptFieldChange(f"custom_fields.{custom_field.tag}", custom_field.value, value)
            )
    if values:
        preview = replace(
            preview,
            movie=with_custom_values(preview.movie, metadata, values),
            changes=(*preview.changes, *changes),
        )
    records = [record.values for record in host.extras]
    before = movie.extras.get(_EXTRA_KEY, [])
    if batch_static is not None:
        batch_static.clear()
        batch_static.update(host.static)
    if "extras" not in host.locks and records != before:
        candidate = preview.movie.to_dict()
        candidate["extras"][_EXTRA_KEY] = records
        change = ScriptFieldChange(f"extras.{_EXTRA_KEY}", before, records)
        preview = replace(
            preview,
            movie=Movie.from_dict(candidate),
            changes=(*preview.changes, change),
            extra_origins=tuple(record.origin for record in host.extras),
        )
    return replace(
        preview, script_name=path.name, source_hash=host.source_hash, exports=host.files.exports()
    )
