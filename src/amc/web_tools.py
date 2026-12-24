"""Web pages for preferences, help, renumbering, reports and field structure."""

from __future__ import annotations

import html
from collections.abc import Iterable, Mapping
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, urlencode

from . import __version__, updates
from .custom_fields import CUSTOM_FIELD_TYPES, CustomFieldDefinition, _definitions
from .library_tools import REPORTS
from .schema_review import FieldPlan, field_defaults
from .web_edit import post_form, text_input

PAGE_SIZES = {25, 50, 100, 250}
SORT_FIELDS = {"number", "title", "year", "director", "checked", "borrower"}
CATALOG_COLUMNS = {
    "poster": "Poster",
    "number": "#",
    "title": "Title",
    "year": "Year",
    "director": "Director",
    "checked": "Checked",
    "borrower": "Borrower",
}
DEFAULT_CATALOG_COLUMNS = ("poster", "number", "title", "year", "director")
LAYOUTS = ("Table", "Details", "Posters", "HTML")
LANGUAGES = {"en": "English", "es": "Español", "fr": "Français"}
SCOPES = ("All", "Selected", "Checked", "Filtered")
PREFERENCES_COOKIE = "amc_preferences"
_DISPLAY_KEYS = {"sort", "size", "layout", "columns", "choose_columns", "widths"}
_COOKIE_LIMIT = 1024
_PROJECT = "https://github.com/luisriverag/amc_python"
_RENUMBER_ORDERS = {
    "": "The current catalog order",
    "number": "Current number",
    "title": "Title",
    "original_title": "Original title",
    "year": "Year",
    "director": "Director",
    "category": "Category",
    "date": "Date added",
    "media_label": "Media label",
}


def _options(choices: Mapping[str, str] | Iterable[str], chosen: str) -> str:
    items = choices if isinstance(choices, Mapping) else {item: item for item in choices}
    return "".join(
        f"<option value='{html.escape(value, quote=True)}'{' selected' if value == chosen else ''}>"
        f"{html.escape(label)}</option>"
        for value, label in items.items()
    )


def _choice(
    name: str, label: str, choices: Mapping[str, str] | Iterable[str], chosen: str = ""
) -> str:
    return f"<label>{label} <select name='{name}'>{_options(choices, chosen)}</select></label>"


def _box(name: str, label: str, checked: bool = False) -> str:
    return (
        f"<label><input type='checkbox' name='{name}' value='1'{' checked' if checked else ''}>"
        f" {label}</label>"
    )


def catalog_columns(params: dict[str, list[str]]) -> tuple[str, ...]:
    """Read the table columns from a query. The title always stays."""
    if params.get("choose_columns") == ["1"]:
        submitted = set(params.get("column", []))
        order = [key.strip() for key in params.get("order", [""])[0].split(",") if key.strip()]
        if any(key not in CATALOG_COLUMNS for key in order) or len(order) != len(set(order)):
            raise ValueError("Choose distinct column names in the desired order.")
        return tuple(
            name
            for name in dict.fromkeys([*order, *CATALOG_COLUMNS])
            if name == "title" or name in submitted
        )
    if "columns" in params:
        return tuple(params["columns"][0].split(","))
    return DEFAULT_CATALOG_COLUMNS


def column_widths(widths: str) -> dict[str, int]:
    """Read widths written as ``title:300,year:80``."""
    sizes: dict[str, int] = {}
    for pair in widths.split(",") if widths else ():
        column, _, pixels = pair.partition(":")
        if (
            column not in CATALOG_COLUMNS
            or column in sizes
            or not pixels.isdecimal()
            or not 48 <= int(pixels) <= 800
        ):
            raise ValueError("Enter distinct column widths between 48 and 800 pixels.")
        sizes[column] = int(pixels)
    return sizes


def preferences_from(params: dict[str, list[str]]) -> dict[str, str]:
    """Validate submitted or stored preferences."""

    def first(name: str, default: str) -> str:
        return params.get(name, [default])[0]

    layout, size = first("layout", "Table"), first("size", "100")
    sort, lang = first("sort", "number"), first("lang", "")
    columns, widths = catalog_columns(params), first("widths", "").strip()
    if layout not in LAYOUTS or sort not in SORT_FIELDS or lang not in {"", *LANGUAGES}:
        raise ValueError("Choose one of the listed preferences.")
    if size not in {str(item) for item in PAGE_SIZES}:
        raise ValueError("Choose one of the listed page sizes.")
    if (
        "title" not in columns
        or len(set(columns)) != len(columns)
        or any(name not in CATALOG_COLUMNS for name in columns)
    ):
        raise ValueError("Choose distinct table columns.")
    column_widths(widths)
    values = {
        "layout": layout,
        "size": size,
        "sort": sort,
        "desc": "1" if first("desc", "0") == "1" else "0",
        "columns": ",".join(columns),
        "widths": widths,
        "lang": lang,
    }
    if len(urlencode(values)) > _COOKIE_LIMIT:
        raise ValueError("These preferences are too long to store.")
    return values


def read_preferences(header: str) -> dict[str, str]:
    """Return the preferences in a Cookie header. Ignore damaged ones."""
    cookies: SimpleCookie = SimpleCookie()
    try:
        cookies.load(header)
        value = cookies[PREFERENCES_COOKIE].value
        if len(value) > _COOKIE_LIMIT:
            return {}
        return preferences_from(parse_qs(value, keep_blank_values=True, max_num_fields=20))
    except (CookieError, KeyError, ValueError):
        return {}


def preferences_cookie(values: Mapping[str, str] | None, *, secure: bool) -> str:
    """Return a Set-Cookie value. Without *values*, it removes the preferences."""
    age = 365 * 24 * 3600 if values else 0
    return (
        f"{PREFERENCES_COOKIE}={urlencode(values or {})}; Path=/; Max-Age={age}; HttpOnly; "
        f"SameSite=Strict{'; Secure' if secure else ''}"
    )


def with_preferences(
    params: dict[str, list[str]], preferences: Mapping[str, str]
) -> dict[str, list[str]]:
    """Apply stored display settings to a page address that names none itself."""
    if not preferences or _DISPLAY_KEYS & params.keys():
        return params
    stored = {key: [value] for key, value in preferences.items() if key != "lang" and value}
    return {**stored, **params}


def preferences_page(preferences: Mapping[str, str]) -> str:
    """Return the form. A GET form also works for visitors who have no account."""
    columns = preferences.get("columns", ",".join(DEFAULT_CATALOG_COLUMNS)).split(",")
    boxes = "".join(
        f"<label><input type='checkbox' name='column' value='{name}'"
        f"{' checked' if name in columns else ''}> "
        f"{html.escape('Movie number' if name == 'number' else label)}</label>"
        for name, label in CATALOG_COLUMNS.items()
        if name != "title"
    )
    sorts = {name: name.title() for name in sorted(SORT_FIELDS)}
    sizes = [str(size) for size in sorted(PAGE_SIZES)]
    return (
        "<p>These settings apply to this browser only. They are used when you open the catalog "
        "without choosing other display settings.</p>"
        "<form action='/preferences' class='editor-form'>"
        "<fieldset><legend>Catalog page</legend>"
        + _choice("layout", "Layout", LAYOUTS, preferences.get("layout", "Table"))
        + _choice("size", "Rows", sizes, preferences.get("size", "100"))
        + _choice("sort", "Sort by", sorts, preferences.get("sort", "number"))
        + _box("desc", "Descending", preferences.get("desc") == "1")
        + "</fieldset><fieldset><legend>Table columns</legend>"
        "<input type='hidden' name='choose_columns' value='1'>"
        + boxes
        + text_input("order", "Order", ",".join(columns))
        + text_input(
            "widths", "Widths in pixels, such as title:300,year:80", preferences.get("widths", "")
        )
        + "</fieldset><fieldset><legend>Language</legend>"
        + _choice(
            "lang",
            "Movie editor and reports",
            {"": "Same as the browser", **LANGUAGES},
            preferences.get("lang", ""),
        )
        + "</fieldset><div><button name='save' value='1'>Save preferences</button> "
        "<button name='save' value='reset'>Use the standard settings</button></div></form>"
    )


def help_page(*, signed_in: bool, can_sign_in: bool) -> str:
    """Say where the common tasks are, and link the full guides."""

    def entry(link: str, label: str, text: str) -> str:
        name = f"<a href='{link}'>{label}</a>" if link else label
        return f"<dt>{name}</dt><dd>{text}</dd>"

    editing = (
        entry("/edit/new", "Add movie", "Create a movie. Default values fill in the form.")
        + entry(
            "",
            "Batch actions",
            "Tick movies in the table to change, copy, export or print them together.",
        )
        + entry(
            "/manage",
            "Manage catalog",
            "Import, export, back up, renumber, and change pictures and custom fields. "
            "Undo and redo are there too.",
        )
        if signed_in
        else entry("/login", "Sign in", "Sign in as an editor to change the catalog.")
        if can_sign_in
        else entry("", "Editing", "This server is read-only.")
    )
    guides = "".join(
        f"<li><a href='{_PROJECT}/blob/main/docs/{name}' rel='noreferrer'>{label}</a></li>"
        for name, label in (
            ("getting-started.md", "Getting started"),
            ("web.md", "Web interface"),
            ("workflows.md", "Common tasks"),
            ("familiarity.md", "Moving from Ant Movie Catalog"),
        )
    )
    return (
        "<h2>Browse</h2><dl>"
        + entry("/", "Catalog", "Search, filter, sort and group movies under More filters.")
        + entry(
            "/preferences", "Preferences", "Choose the layout, columns and order you start with."
        )
        + entry("/reports", "Print reports", "Print all, checked, filtered or selected movies.")
        + entry("/statistics", "Statistics", "See totals and the most common values.")
        + entry("/shortcuts", "Keyboard shortcuts", "Use the catalog page from the keyboard.")
        + f"</dl><h2>Edit</h2><dl>{editing}</dl>"
        f"<h2>Guides on GitHub</h2><ul>{guides}</ul><p><a href='/about'>About AMC Python</a></p>"
    )


def about_page(csrf: str = "") -> str:
    check = post_form("/about", csrf, "<button>Check for updates</button>") if csrf else ""
    return (
        f"<p>Version {html.escape(__version__)}</p>"
        "<p>A portable Python port of Ant Movie Catalog.</p><p>License: GPL-2.0-or-later</p>"
        f"<p><a href='{_PROJECT}' rel='noreferrer'>Project page</a> · <a href='/help'>Help</a></p>"
        + check
    )


def update_notice() -> str:
    """Ask GitHub for the newest release and describe the answer."""
    link = f"<a href='{updates.RELEASES_URL}' rel='noreferrer'>All releases</a>"
    try:
        found = updates.check_for_update(__version__)
    except updates.UpdateCheckError as error:
        return f"<p role='alert'>{html.escape(str(error))}</p><p>{link}</p>"
    if found is None:
        return f"<p role='status'>No newer stable release is available for {__version__}.</p>"
    address = html.escape(found.release_url, quote=True)
    return (
        f"<p role='status'>AMC Python {html.escape(found.tag)} is available. "
        f"<a href='{address}' rel='noreferrer'>Open the release</a>. "
        "Update it on the computer that runs this server.</p>"
    )


def renumber_form(csrf: str, count: int) -> str:
    return post_form(
        "/manage/renumber",
        csrf,
        f"<p>Give all {count} movies new, consecutive numbers. "
        "You can undo this on the Manage catalog page.</p>"
        + _choice("order", "Order", _RENUMBER_ORDERS)
        + _box("descending", "Descending order")
        + "<label>First number <input type='number' name='start' min='1' value='1' required></label>"
        "<button>Renumber movies</button>",
        attributes="class='workflow-form'",
    )


def movie_numbers(text: str) -> list[int]:
    """Read distinct movie numbers separated by commas."""
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if not parts:
        raise ValueError("Enter the numbers of the selected movies.")
    if any(not part.isascii() or not part.isdecimal() or len(part) > 10 for part in parts):
        raise ValueError("Enter movie numbers separated by commas.")
    return list(dict.fromkeys(int(part) for part in parts))


def reports_form(catalog_query: Mapping[str, str], numbers: str, lang: str) -> str:
    hidden = "".join(
        f"<input type='hidden' name='query_{key}' value='{html.escape(value, quote=True)}'>"
        for key, value in catalog_query.items()
    )
    orders = {"": "Catalog order", **{name: name.title() for name in sorted(SORT_FIELDS)}}
    return (
        f"<form action='/print' class='workflow-form'>{hidden}"
        + _choice("template", "Report", REPORTS)
        + _choice("lang", "Language", LANGUAGES, lang)
        + _choice("scope", "Movies", SCOPES, "Selected" if numbers else "All")
        + text_input("numbers", "Selected movie numbers, such as 1, 4, 7", numbers)
        + _choice("sort", "Sort by", orders)
        + _box("descending", "Descending order")
        + _box("landscape", "Landscape")
        + "<button>Preview report</button></form>"
    )


def structure_form(
    csrf: str, revision: str, field: CustomFieldDefinition, metadata: dict[str, object]
) -> str:
    """Return the form that renames, converts, moves, fills or deletes one field."""
    entries = _definitions(metadata, field.namespace)
    entry = next((item for item in entries if item["tag"] == field.tag), {})
    kind = str(entry.get("field_type", entry.get("type", "")))
    try:
        default = field_defaults(metadata, field.namespace).get(field.tag, "")
    except ValueError as error:
        return f"<p role='alert'>{html.escape(str(error))}</p>"
    kinds = {value: label for label, value in CUSTOM_FIELD_TYPES.items()}
    if kind not in kinds:
        kinds = {kind: kind.removeprefix("ft") or "Unknown", **kinds}
    form = post_form(
        "/manage/custom-fields",
        csrf,
        f"<input type='hidden' name='definition' value='{revision}'>"
        + text_input("tag", "Tag", field.tag)
        + _choice("field_type", "Type", kinds, kind)
        + f"<label>Position <input type='number' name='position' min='1' max='{len(entries)}'"
        f" value='{field.index + 1}' required></label>"
        + text_input("fill", "Fill blanks once with")
        + text_input("default", "Default for new movies", default)
        + _box("remove", "Delete field and all values")
        + "<button name='action' value='structure'>Preview change</button>",
    )
    return f"<details><summary>Change structure or delete</summary>{form}</details>"


def structure_summary(
    field: CustomFieldDefinition, plan: FieldPlan, form: Mapping[str, str]
) -> str:
    kinds = {value: label for label, value in CUSTOM_FIELD_TYPES.items()}
    kind = form.get("field_type", "")
    if form.get("remove") == "1":
        lines = [f"Delete {field.tag} and its values"]
    else:
        lines = [
            f"{field.tag} → {form.get('tag', '')} ({kinds.get(kind, kind)}, "
            f"position {form.get('position', '')})",
            f"Default for new movies: {form.get('default') or '—'}",
        ]
        if field.choices and kind != "ftList":
            lines.append(f"List choices removed: {len(field.choices)}")
    lines += [
        f"Movies with a value: {plan.populated}",
        f"Blanks filled: {plan.filled}",
        "Saved filters and templates are not rewritten.",
    ]
    return "<ul>" + "".join(f"<li>{html.escape(line)}</li>" for line in lines) + "</ul>"
