"""How CSV files separate and quote values, and how they hold Extras."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .supplementary import SupplementaryRow

SEPARATORS = {"Comma": ",", "Semicolon": ";", "Tab": "\t"}
EXTRA_SEPARATOR = "<+>"
_EXTRA_SEPARATOR_LIMIT = 20
# Spreadsheets also accept the full-width signs of Asian keyboards.
_FORMULA_STARTS = "=+-@＝＋－＠"
_NUMBER = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+)?")
_TABS = {"tab", "[tab]", "\\t"}
# Each column holds one field of all Extras of a movie. The headings are the original ones.
EXTRA_COLUMNS = {
    "extra:checked": "EChecked",
    "extra:tag": "ETag",
    "extra:title": "ETitle",
    "extra:category": "ECategory",
    "extra:url": "EURL",
    "extra:description": "EDescription",
    "extra:comments": "EComments",
    "extra:created_by": "ECreatedBy",
    "extra:picture": "EPicture",
}
# Only these fields can hold several lines.
MULTILINE = {"actors", "description", "comments", "extra:description", "extra:comments"}


def extra_label(column: str) -> str:
    return "Extra: " + column.removeprefix("extra:").replace("_", " ").capitalize()


def _character(text: str) -> bool:
    return len(text) == 1 and (text == "\t" or text.isprintable())


def parse_separator(text: str) -> str:
    """Read a separator given as one character or as Comma, Semicolon or Tab."""
    name = text.strip().casefold()
    named = {label.casefold(): value for label, value in SEPARATORS.items()}
    value = "\t" if name in _TABS else named.get(name, text)
    if not _character(value):
        raise ValueError("Choose comma, semicolon or tab, or enter one character as separator.")
    return value


def separator_name(value: str) -> str:
    return next((label for label, item in SEPARATORS.items() if item == value), value)


def parse_quote(text: str) -> str:
    """Read a quote character. ``None`` or blank text means that values have no quotes."""
    value = "" if text.strip().casefold() in {"", "none"} else text.strip()
    if value and not _character(value):
        raise ValueError("Enter one character for quotes, or None.")
    return value


def parse_extra_separator(text: str) -> str:
    """Read the text between the values of several Extras. Blank means ``<+>``."""
    value = "\t" if text.strip().casefold() in _TABS else text or EXTRA_SEPARATOR
    if len(value) > _EXTRA_SEPARATOR_LIMIT or any(
        not character.isprintable() and character != "\t" for character in value
    ):
        raise ValueError(
            f"Use up to {_EXTRA_SEPARATOR_LIMIT} characters on one line to separate Extras."
        )
    return value


def without_formula(text: str) -> str:
    """Put an apostrophe before text that a spreadsheet could run as a formula.

    Plain numbers, such as -5, stay as they are.
    """
    start = text.lstrip()[:1]
    if not start or start not in _FORMULA_STARTS or _NUMBER.fullmatch(text.strip()):
        return text
    return "'" + text


def check_characters(separator: str, quote: str) -> None:
    if not _character(separator):
        raise ValueError("The CSV separator must be one character.")
    if quote and not _character(quote):
        raise ValueError("The CSV quote must be one character.")
    if separator == quote:
        raise ValueError("Choose different characters for the separator and the quotes.")


@dataclass(frozen=True)
class CsvFormat:
    """What a CSV import needs to know besides the separator and the encoding."""

    quote: str = '"'
    extra_separator: str = EXTRA_SEPARATOR
    # Text that stands for a line break in long text fields. None changes nothing.
    line_break: str | None = None
    # Without a heading row, the columns are named 1, 2, 3 and so on.
    headings: bool = True
    # Whether 03/04/2020 is 3 April. None works it out from the column.
    day_first: bool | None = None


STANDARD_CSV = CsvFormat()


DATE_ORDERS = {"auto": "Automatic", "day": "Day first", "month": "Month first"}


def date_order(layout: CsvFormat) -> str:
    """Return the name of the order in DATE_ORDERS."""
    return {None: "auto", True: "day", False: "month"}[layout.day_first]


def csv_format_from_text(
    quote: str = '"',
    extra_separator: str = "",
    line_break: str = "",
    headings: bool = True,
    dates: str = "auto",
) -> CsvFormat:
    if dates not in DATE_ORDERS:
        raise ValueError("Choose the order of day and month: auto, day or month.")
    return CsvFormat(
        parse_quote(quote),
        parse_extra_separator(extra_separator),
        line_break or None,
        headings,
        None if dates == "auto" else dates == "day",
    )


def extra_cell(rows: Iterable[SupplementaryRow], column: str, layout: CsvFormat) -> str:
    """Join one field of all Extras. Refuse text that could not be split again."""
    name = column.removeprefix("extra:")
    values = []
    for row in rows:
        value = getattr(row, name)
        text = str(value) if isinstance(value, bool) else value
        if layout.line_break is not None:
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            text = text.replace("\n", layout.line_break)
        values.append(text)
    cell = layout.extra_separator.join(values)
    if values and cell.split(layout.extra_separator) != values:
        raise ValueError("contains the separator for Extras. Choose another separator.")
    return cell


def extra_records(cells: Mapping[str, str], layout: CsvFormat) -> list[dict[str, object]]:
    """Return the Extras in the cells of one CSV row."""
    columns = {name: cell.split(layout.extra_separator) for name, cell in cells.items() if cell}
    records: list[dict[str, object]] = []
    for index in range(max(map(len, columns.values()), default=0)):
        record: dict[str, object] = {"title": "", "description": "", "picture_path": ""}
        for name, values in columns.items():
            text = values[index] if index < len(values) else ""
            if name in MULTILINE and layout.line_break:
                text = text.replace(layout.line_break, "\n")
            key = name.removeprefix("extra:")
            if key == "checked":
                record[key] = text.strip().casefold() in {"true", "yes", "1", "x"}
            else:
                record["picture_path" if key == "picture" else key] = text
        records.append(record)
    return records
