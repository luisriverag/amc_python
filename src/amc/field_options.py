"""Options of a custom field, as Ant Movie Catalog stores them with its definition."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, fields, replace
from datetime import date
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from .storage import _CUSTOM_FIELD_XML_KEYS, _camel_to_snake

VALUE_SEPARATORS = (",", ";", "|", "/", "\\")
# Only these types can hold several values.
MULTI_KINDS = {"ftString", "ftList", "ftText", "ftVirtual"}
_KINDS = (
    *("ftString", "ftInteger", "ftReal", "ftReal1", "ftReal2", "ftBoolean"),
    *("ftList", "ftDate", "ftText", "ftUrl", "ftVirtual"),
)
_DECIMALS = {"ftReal": "0.001", "ftReal1": "0.1", "ftReal2": "0.01"}
NUMBER_KINDS = {"ftInteger", *_DECIMALS}
_YES = {"true", "yes", "1", "x"}
_NO = {"false", "no", "0", ""}
_TEXT_LIMIT = 4000
# The file property that fills a field during a media import, by its original name.
MEDIA_PROPERTIES = {
    "": "None",
    "VolumeLabel": "Volume label",
    "Path": "Folder path",
    "PathName": "Path without extension",
    "PathNameExt": "Full path",
    "Name": "File name without extension",
    "NameFiltered": "Cleaned file name",
    "NameExt": "File name",
    "Folder": "Folder name",
    "FolderFiltered": "Cleaned folder name",
    "Ext": "Extension with dot",
    "ExtWithoutDot": "Extension",
    "SizeStr": "Size of each file",
    "Size": "Total size",
    "Disks": "Number of files",
    "Picture": "Picture path",
    "Length": "Length in minutes",
    "Resolution": "Resolution",
    "ResWidth": "Width",
    "ResHeight": "Height",
    "Framerate": "Frame rate",
    "VideoCodec": "Video format",
    "VideoBitrate": "Video bitrate",
    "AudioCodec": "Audio format",
    "AudioChannels": "Audio channels",
    "AudioCodecAndChannels": "Audio format and channels",
    "AudioBitrate": "Audio bitrate",
    "Languages": "Languages",
    "Subtitles": "Subtitles",
}


@dataclass(frozen=True)
class FieldOptions:
    """The attribute names are the keys in the catalog metadata."""

    extension: str = ""
    default_value: str = ""
    media_info: str = ""
    multi_values: bool = False
    multi_value_separator: str = ","
    remove_parentheses: bool = False
    patch_values: bool = False
    excluded_in_scripts: bool = False
    list_auto_add: bool = False
    list_sort: bool = False
    list_auto_complete: bool = False
    list_use_catalog_values: bool = False


FLAGS = tuple(item.name for item in fields(FieldOptions) if item.type == "bool")
LIST_FLAGS = tuple(name for name in FLAGS if name.startswith("list_"))
OPTION_LABELS = {
    "extension": "Text after the value",
    "default_value": "Default for new movies",
    "media_info": "Fill from media file",
    "multi_values": "Several values",
    "multi_value_separator": "Separator",
    "remove_parentheses": "Remove text in parentheses",
    "patch_values": "Ignore an unclosed number such as (II",
    "excluded_in_scripts": "Keep scripts from changing this field",
    "list_auto_add": "Add new values to the list",
    "list_sort": "Sort the list",
    "list_auto_complete": "Complete while typing",
    "list_use_catalog_values": "Use the values in the catalog instead of this list",
}


# Earlier versions kept some XML names in another form.
_OLD_KEYS = {
    item.name: _camel_to_snake(_CUSTOM_FIELD_XML_KEYS[item.name]) for item in fields(FieldOptions)
}


def field_kind(item: dict[str, Any]) -> str:
    """Return the type with its usual spelling. An unknown type stays as it is."""
    stored = str(item.get("field_type", item.get("type", "")))
    return next((kind for kind in _KINDS if kind.casefold() == stored.casefold()), stored)


def read_options(item: dict[str, Any]) -> FieldOptions:
    return _options(tuple(str(item.get(key, item.get(old, ""))) for key, old in _OLD_KEYS.items()))


@functools.lru_cache(maxsize=1024)
def _options(stored: tuple[str, ...]) -> FieldOptions:
    # Every movie asks for the options of every field, so they are kept.
    values: dict[str, Any] = {
        key: text.casefold() in {"true", "1"} if key in FLAGS else text
        for key, text in zip(_OLD_KEYS, stored, strict=True)
    }
    values["multi_value_separator"] = values["multi_value_separator"].strip("\0")[:1] or ","
    return FieldOptions(**values)


def fitted_options(options: FieldOptions, kind: str) -> FieldOptions:
    """Reset the options that this type cannot have."""
    changes: dict[str, Any] = {}
    if kind == "ftVirtual":
        changes["media_info"] = ""
    if kind not in MULTI_KINDS:
        changes.update(
            multi_values=False,
            multi_value_separator=",",
            remove_parentheses=False,
            patch_values=False,
        )
    if kind != "ftList":
        changes.update(dict.fromkeys(LIST_FLAGS, False))
    return replace(options, **changes)


def checked_options(new: FieldOptions, old: FieldOptions, kind: str) -> FieldOptions:
    """Validate the options that changed. Stored values that stay the same always pass."""
    separator = new.multi_value_separator or ","
    new = fitted_options(replace(new, multi_value_separator=separator), kind)
    if separator != old.multi_value_separator:
        try:
            single = len(separator.encode("cp1252")) == 1
        except UnicodeEncodeError:
            single = False
        if not single or not separator.isprintable() or separator in " ()":
            raise ValueError(
                "Use one character to separate values. It cannot be a space or a parenthesis."
            )
    if new.media_info != old.media_info and new.media_info not in MEDIA_PROPERTIES:
        raise ValueError("Choose one of the listed file properties.")
    if new.extension != old.extension and (len(new.extension) > 100 or "\n" in new.extension):
        raise ValueError("Use up to 100 characters on one line after the value.")
    if new.default_value != old.default_value:
        new = replace(new, default_value=checked_default(new.default_value, kind))
    return new


def checked_default(text: str, kind: str) -> str:
    """Return a default as the original stores it. *Today* is the current date."""
    if len(text) > _TEXT_LIMIT:
        raise ValueError(f"Default values can hold up to {_TEXT_LIMIT} characters.")
    if kind == "ftDate" and text.strip().casefold() == "today":
        return "Today"
    value = convert_value(text, kind)
    if value is None:
        raise ValueError(
            "Use True or False for the default."
            if kind == "ftBoolean"
            else "Use a date such as 2024-12-31, or Today."
            if kind == "ftDate"
            else "Use a number for the default."
        )
    return value


def write_options(
    item: dict[str, Any], old: FieldOptions, new: FieldOptions, namespace: str
) -> None:
    """Store the changed options. XML leaves out blank and false ones, as the original does."""
    for option in fields(FieldOptions):
        key, value = option.name, getattr(new, option.name)
        if value == getattr(old, key):
            continue
        item.pop(_OLD_KEYS[key], None)
        if namespace == "native":
            item[key] = value
        elif value in ("", False) or (key == "multi_value_separator" and value == ","):
            item.pop(key, None)
        else:
            item[key] = "True" if value is True else value


def convert_value(text: str, kind: str) -> str | None:
    """Return a value as the original stores it for this type, or None when it does not fit."""
    if kind == "ftBoolean":
        word = text.strip().casefold()
        return "True" if word in _YES else "" if word in _NO else None
    if not text.strip():
        return "" if kind in NUMBER_KINDS or kind == "ftDate" else text
    if kind in NUMBER_KINDS:
        try:
            number = Decimal(text.strip().replace(",", "."))
            if not number.is_finite() or number.adjusted() > 17:
                return None
            if kind == "ftInteger":
                return str(int(number.to_integral_value(ROUND_HALF_EVEN)))
            return f"{number.quantize(Decimal(_DECIMALS[kind]), ROUND_HALF_UP) + 0:f}"
        except InvalidOperation:
            return None
    if kind == "ftDate":
        try:
            return date.fromisoformat(text.strip()).isoformat()
        except ValueError:
            return None
    return text


def split_parts(text: str, separator: str, patch: bool = False) -> list[str]:
    """Split a value at separators outside parentheses. Keep all other text."""
    depth, parts, current = 0, [], ""
    # With the patch option, these opening parentheses are normal text.
    plain = {match.start() for match in unclosed_numeral(separator).finditer(text)} if patch else ()
    balanced = _balanced("".join(c for i, c in enumerate(text) if i not in plain))
    for index, character in enumerate(text):
        if balanced and index not in plain:
            depth += {"(": 1, ")": -1}.get(character, 0)
        if character == separator and not depth:
            parts.append(current)
            current = ""
        else:
            current += character
    return [part.strip() for part in (*parts, current) if part.strip()]


def _balanced(text: str) -> bool:
    depth = 0
    for character in text:
        depth += {"(": 1, ")": -1}.get(character, 0)
        if depth < 0:
            return False
    return not depth


def join_parts(parts: list[str], separator: str) -> str:
    return (separator + " " if separator in ",;" else separator).join(parts)


def add_part(text: str, part: str, options: FieldOptions) -> str:
    """Add one value to a field, unless it has it already."""
    part = " ".join(part.split())
    if not part:
        return text
    separator = options.multi_value_separator
    parts = split_parts(text, separator, options.patch_values)
    if part.casefold() in {item.casefold() for item in parts}:
        return text
    if len(split_parts(part, separator)) > 1:
        raise ValueError(f"A value cannot contain the separator {separator}")
    return join_parts([*parts, part], separator)


def unclosed_numeral(separators: str) -> re.Pattern[str]:
    """Match the opening parenthesis that the original's patch option ignores."""
    return re.compile(rf"\((?=[IVX]{{1,3}}(?:[{re.escape(separators)}\n]| \())")
