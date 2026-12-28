"""Remember the last export and import choices of a browser in small cookies.

The cookies only fill in forms. Every value is checked again when a form is sent. They never
hold a movie selection, a file name or anything about the account. The media form also
remembers its folder.
"""

from __future__ import annotations

from collections.abc import Mapping
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, urlencode

from .media_import import MEDIA_FIELDS
from .sorting import SORT_LEVELS

_LIMIT = 3000
_YEAR = 365 * 24 * 3600
SORT_SETTINGS = tuple(
    f"{name}{suffix}" for suffix in ("", *SORT_LEVELS) for name in ("sort", "descending")
)
REMEMBERED = {
    "export": (
        *("format", *SORT_SETTINGS, "encoding", "csv_dialect", "csv_fields", "csv_separator"),
        *("csv_quote_character", "csv_titles", "csv_quote", "csv_line_break", "csv_extras"),
        "csv_protect",
        *("csv_extra_separator", "sql_fields", "sql_table", "sql_extras_table", "sql_database"),
        *("sql_extras", "sql_action", "sql_line_break", "sql_date_format", "pictures", "include"),
        *("picture_source", "name_prefix", "prefix_separator", "name_movie", "name_extra"),
        *("extra_separator", "leading_zeros", "html_pictures", "html_max_width"),
        "html_max_height",
        "html_extra_max_width",
        "html_extra_max_height",
        "saved_template",
    ),
    "import": (
        *("mode", "collision", "match", "update_fields", "clear_blank", "metadata", "delimiter"),
        *("csv_encoding", "csv_columns", "csv_quote", "csv_extra_separator", "csv_line_break"),
        *("native_encoding", "csv_no_headings", "pictures", "extra_pictures", "no_extras"),
        *("extras_existing", "xml_encoding", "dates"),
    ),
    "media": (
        *("folder", "depth", "extensions", "extraction", "clean_names", "merge_parts"),
        *("disk_tag", "pictures", "size_unit", "numbering", "duplicates", "fields_shown"),
        "pictures_as_extras",
        *(f"fill_{name}" for name in MEDIA_FIELDS),
    ),
    "renumber": SORT_SETTINGS,
}
_SAVED = "saved"


def read_choices(header: str, form_name: str) -> dict[str, str]:
    """Return the choices in a Cookie header. Ignore a damaged cookie."""
    cookies: SimpleCookie = SimpleCookie()
    try:
        cookies.load(header)
        value = cookies[f"amc_{form_name}"].value
        if len(value) > _LIMIT:
            return {}
        stored = parse_qs(
            value,
            keep_blank_values=True,
            max_num_fields=max(60, len(REMEMBERED[form_name]) + 1),
            errors="strict",
        )
    except (CookieError, KeyError, ValueError):
        return {}
    known = (*REMEMBERED[form_name], _SAVED)
    return {key: values[0] for key, values in stored.items() if key in known}


def choices_cookie(form_name: str, form: Mapping[str, str], *, secure: bool) -> str:
    """Return a Set-Cookie value that keeps the choices, or removes them when not wanted.

    Choices that are too long for a cookie are not kept.
    """
    text = ""
    if form.get("remember") == "1":
        values = {key: form[key] for key in REMEMBERED[form_name] if key in form}
        text = urlencode({**values, _SAVED: "1"})
        if len(text) > _LIMIT:
            text = ""
    return (
        f"amc_{form_name}={text}; Path=/manage; Max-Age={_YEAR if text else 0}; HttpOnly; "
        f"SameSite=Strict{'; Secure' if secure else ''}"
    )


def remember_box() -> str:
    return (
        "<label><input type='checkbox' name='remember' value='1' checked>"
        " Remember these choices in this browser</label>"
    )
