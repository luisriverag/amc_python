"""Web pages for preferences, help, renumbering, reports and field structure."""

from __future__ import annotations

import platform
import re
from collections.abc import Iterable, Mapping
from dataclasses import fields
from html import escape as escape_markup
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, urlencode

from PIL import __version__ as pillow_version

from . import __version__, updates
from . import web_html as html
from .custom_fields import (
    CUSTOM_FIELD_TYPES,
    CustomFieldDefinition,
    _definitions,
    custom_field_definitions,
    shown_custom_fields,
)
from .library_tools import REPORTS
from .model import Movie
from .preferences import PRINT_MARGINS, PRINT_PAPERS
from .presentation import tag_name
from .report_design import ACCENTS, ALIGNMENTS, TYPEFACES, WIDTHS
from .report_design import FIELDS as REPORT_FIELDS
from .report_design import SLOTS as REPORT_SLOTS
from .schema_review import FieldPlan, current_default
from .search_sites import SearchSite, fill_address
from .sorting import MAX_SORT_FIELDS, SORT_LEVELS, SortKey, check_sort, sort_choices
from .web_display import current_display, display_fields, is_display_key, stored_display
from .web_edit import post_form, text_input
from .web_entry import TITLE_KEYS, title_fields, title_values
from .web_grouping import (
    GROUP_KEYS,
    field_picker,
    first_values,
    option_controls,
    read_group_options,
    stored_group,
)
from .web_presets import presets
from .web_remember import remember_box

PAGE_SIZES = {25, 50, 100, 250}
CATALOG_COLUMNS = {
    "poster": "Poster",
    "number": "#",
    "title": "Title",
    "year": "Year",
    "director": "Director",
    "checked": "Checked",
    "borrower": "Borrower",
    # The columns above are always in view. The others are under More columns.
    **{
        item.name: item.name.replace("_", " ").capitalize().replace("Url", "Web address")
        for item in fields(Movie)
        if item.name
        not in {
            *("number", "title", "year", "director", "checked", "borrower"),
            *("picture", "extras"),
        }
    },
}
_MAIN_COLUMNS = 7
CUSTOM_COLUMN = re.compile(r"custom:[A-Za-z_][A-Za-z0-9_]{0,99}")
SORT_LABELS = {
    name: "Number" if name == "number" else label
    for name, label in CATALOG_COLUMNS.items()
    if name != "poster"
}
SORT_FIELDS = set(SORT_LABELS)
UPLOAD_STORAGE = {
    "Embedded": "embedded",
    "Linked": "linked",
    "Copy to the catalog folder": "catalog_folder",
    "Copy to the pictures folder": "pictures_folder",
}
DEFAULT_CATALOG_COLUMNS = ("poster", "number", "title", "year", "director")
LAYOUTS = ("Table", "Details", "Posters", "HTML", "Poster")
LANGUAGES = {"en": "English", "es": "Español", "fr": "Français"}
SCOPES = ("All", "Selected", "Checked", "Filtered")
PREFERENCES_COOKIE = "amc_preferences"
_DISPLAY_KEYS = {"sort", "size", "layout", "columns", "choose_columns", "widths"}
_COOKIE_LIMIT = 3000
_PROJECT = "https://github.com/luisriverag/amc_python"


def _options(choices: Mapping[str, str] | Iterable[str], chosen: str) -> str:
    items = choices if isinstance(choices, Mapping) else {item: item for item in choices}
    return "".join(
        f"<option value='{html.escape(value, quote=True)}'{' selected' if value == chosen else ''}>"
        f"{html.shown(label)}</option>"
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


def is_column(name: str) -> bool:
    return name in CATALOG_COLUMNS or CUSTOM_COLUMN.fullmatch(name) is not None


def custom_columns(metadata: dict[str, object]) -> dict[str, str]:
    """Name the custom fields of a catalog as columns."""
    labels = {
        f"custom:{item.tag}": html.Value(item.label) for item in custom_field_definitions(metadata)
    }
    return {name: label for name, label in labels.items() if CUSTOM_COLUMN.fullmatch(name)}


def column_cells(
    movie: Movie, columns: Iterable[str], metadata: dict[str, object]
) -> dict[str, str]:
    """Return the text of the chosen columns, escaped for HTML."""
    cells: dict[str, str] = {}
    limit = current_display().limit
    custom: dict[str, str] | None = None
    for name in columns:
        if name.startswith("custom:"):
            if custom is None:
                custom = {item.tag: item.value for item in shown_custom_fields(movie, metadata)}
            value: object = custom.get(name.removeprefix("custom:"), "")
        else:
            value = getattr(movie, name, "")
        if name == "color_tag":
            text = html.translated(tag_name(movie))
        elif isinstance(value, bool):
            text = html.translated("Yes") if value else ""
        else:
            text = "" if value is None else str(value)
        if (
            limit
            and len(text) > limit
            and name not in {"number", "title", "original_title", "translated_title"}
        ):
            text = text[: limit - 1].rstrip() + "…"
        cells[name] = html.escape(text)
    return cells


def column_boxes(columns: Iterable[str], custom: Mapping[str, str]) -> str:
    """Return the check boxes that choose table columns. The title is always shown."""
    chosen = set(columns)

    def box(name: str, label: str) -> str:
        return (
            f"<label><input type='checkbox' name='column' value='{html.escape(name, quote=True)}'"
            f"{' checked' if name in chosen else ''}> "
            f"{html.shown('Movie number' if name == 'number' else label)}</label>"
        )

    names = list(CATALOG_COLUMNS)
    main = "".join(
        box(name, CATALOG_COLUMNS[name]) for name in names[:_MAIN_COLUMNS] if name != "title"
    )
    more = {**{name: CATALOG_COLUMNS[name] for name in names[_MAIN_COLUMNS:]}, **custom}
    opened = " open" if chosen & more.keys() else ""
    return (
        f"{main}<details class='more-columns'{opened}><summary>More columns</summary><div>"
        + "".join(box(name, label) for name, label in more.items())
        + "</div></details>"
    )


def catalog_columns(params: dict[str, list[str]]) -> tuple[str, ...]:
    """Read the table columns from a query. The title always stays."""
    if params.get("choose_columns") == ["1"]:
        submitted = set(params.get("column", []))
        order = [key.strip() for key in params.get("order", [""])[0].split(",") if key.strip()]
        if any(not is_column(key) for key in [*order, *submitted]) or len(order) != len(set(order)):
            raise ValueError("Choose distinct column names in the desired order.")
        return tuple(
            name
            for name in dict.fromkeys([*order, *CATALOG_COLUMNS, *sorted(submitted)])
            if name == "title" or name in submitted
        )
    if "columns" in params:
        return tuple(params["columns"][0].split(","))
    return DEFAULT_CATALOG_COLUMNS


def column_widths(widths: str) -> dict[str, int]:
    """Read widths written as ``title:300,year:80``."""
    sizes: dict[str, int] = {}
    for pair in widths.split(",") if widths else ():
        column, _, pixels = pair.rpartition(":")
        if (
            not is_column(column)
            or column in sizes
            or not pixels.isdecimal()
            or not 48 <= int(pixels) <= 800
        ):
            raise ValueError("Enter distinct column widths between 48 and 800 pixels.")
        sizes[column] = int(pixels)
    return sizes


def html_separator(choice: str) -> str:
    """A custom separator is plain text, even inside a downloaded site."""
    if choice.startswith("text:"):
        return escape_markup(choice[5:])
    return {"space": " ", "keep": ""}.get(choice, "<br>")


def preferences_from(params: dict[str, list[str]]) -> dict[str, str]:
    """Validate submitted or stored preferences."""

    def first(name: str, default: str) -> str:
        return params.get(name, [default])[0]

    layout, size = first("layout", "Table"), first("size", "100")
    sort, lang = first("sort", "number"), first("lang", "")
    drop = first("drop", "")
    columns, widths = catalog_columns(params), first("widths", "").strip()
    if layout not in LAYOUTS or sort not in SORT_FIELDS or lang not in {"", *LANGUAGES}:
        raise ValueError("Choose one of the listed preferences.")
    if drop not in {"", *UPLOAD_STORAGE.values()}:
        raise ValueError("Choose one of the listed preferences.")
    if size not in {str(item) for item in PAGE_SIZES}:
        raise ValueError("Choose one of the listed page sizes.")
    if (
        "title" not in columns
        or len(set(columns)) != len(columns)
        or any(not is_column(name) for name in columns)
    ):
        raise ValueError("Choose distinct table columns.")
    column_widths(widths)
    _NAV_KEYS = ("hide_statistics", "hide_reports", "hide_loans", "hide_loan_history")
    extras = {}
    if card := first("card", ""):
        if not re.fullmatch("full|[a-f0-9]{64}", card):
            raise ValueError("Choose one of the listed preferences.")
        extras["card"] = card
    if first("after_add", "") in {"scripts", "recent", "preview", "configured"}:
        extras["after_add"] = first("after_add", "")
    if first("breaks", "") in {"space", "keep"}:
        extras["breaks"] = first("breaks", "")
    elif first("breaks", "") == "custom" or first("breaks", "").startswith("text:"):
        text = first("break_text", first("breaks", "")[5:])
        if not text or len(text) > 64 or not text.isprintable():
            raise ValueError("Enter 1 to 64 printable characters.")
        extras["breaks"] = "text:" + text
    nav_values = {key: "1" for key in _NAV_KEYS if first(key, "0") == "1"}
    values = {
        "layout": layout,
        "size": size,
        "sort": sort,
        "desc": "1" if first("desc", "0") == "1" else "0",
        "columns": ",".join(columns),
        "widths": widths,
        "lang": lang,
        "drop": drop,
        **nav_values,
        **extras,
        **stored_group(first_values(params)),
        **title_values({key: first(key, "") for key in TITLE_KEYS if key in params}),
        **stored_display({key: items[0] for key, items in params.items() if items}),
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
        return preferences_from(parse_qs(value, keep_blank_values=True, max_num_fields=80))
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
    if _DISPLAY_KEYS & params.keys():
        return params
    stored = {
        key: [value]
        for key, value in preferences.items()
        if value
        and key not in {"lang", "drop", "card", "after_add", "breaks", *TITLE_KEYS}
        and not is_display_key(key)
        # An address that chooses its groups brings all of their options.
        and not (key in GROUP_KEYS and params.keys() & set(GROUP_KEYS))
    }
    for key, choices in (("layout", LAYOUTS), ("size", tuple(map(str, PAGE_SIZES)))):
        value = params.get("screen_" + key, [""])[0]
        if value in choices:
            stored[key] = [value]
    return {**stored, **params}


def preferences_page(
    preferences: Mapping[str, str],
    metadata: dict[str, object],
    cards: Mapping[str, str] | None = None,
) -> str:
    """Return the form. A GET form also works for visitors who have no account."""
    custom = custom_columns(metadata)
    columns = preferences.get("columns", ",".join(DEFAULT_CATALOG_COLUMNS)).split(",")
    sizes = [str(size) for size in sorted(PAGE_SIZES)]
    editor = ""
    if cards is not None:
        options = "".join(
            f"<option value='{key}'{' selected' if key == preferences.get('card') else ''}>{html.escape(name)}</option>"
            for key, name in cards.items()
        )
        editor = (
            "<fieldset><legend>HTML template preview</legend>"
            "<label>Movie template <select name='card'>"
            + _options({"": "Automatic", "full": "Full details"}, preferences.get("card", ""))
            + options
            + "</select></label><a href='/manage/template'>Edit template</a>"
            + _choice(
                "breaks",
                "HTML export line breaks",
                {"": "<br>", "space": "Space", "keep": "Keep original", "custom": "Custom text"},
                "custom"
                if preferences.get("breaks", "").startswith("text:")
                else preferences.get("breaks", ""),
            )
            + text_input(
                "break_text",
                "Custom line separator",
                preferences.get("breaks", "").removeprefix("text:")
                if preferences.get("breaks", "").startswith("text:")
                else "",
            )
            + "</fieldset><fieldset><legend>Add movie</legend>"
            + _choice(
                "after_add",
                "After adding a movie",
                {
                    "": "Edit movie",
                    "scripts": "Script Manager",
                    "recent": "Open last script",
                    "preview": "Preview last script automatically",
                    "configured": "Preview configured script",
                },
                preferences.get("after_add", ""),
            )
            + "</fieldset><fieldset><legend>Shared settings</legend>"
            "<a href='/manage/search-sites'>Search site links</a>"
            "<a href='/manage/defaults'>Default values</a></fieldset>"
        )
    return (
        "<p>These settings apply to this browser only. They are used when you open the catalog "
        "without choosing other display settings.</p>"
        "<form action='/preferences' class='editor-form'>"
        "<fieldset><legend>Catalog page</legend>"
        + _choice("layout", "Layout", LAYOUTS, preferences.get("layout", "Table"))
        + _choice("size", "Rows", sizes, preferences.get("size", "100"))
        + _choice("sort", "Sort by", SORT_LABELS, preferences.get("sort", "number"))
        + _box("desc", "Descending", preferences.get("desc") == "1")
        + _box(
            "natural_sort",
            "Natural sorting (Episode 2 before Episode 10)",
            preferences.get("natural_sort") == "1",
        )
        + "</fieldset>"
        + editor
        + title_fields(preferences, metadata)
        + display_fields(preferences)
        + "<fieldset><legend>Groups</legend>"
        + field_picker(metadata, preferences.get("group", ""))
        + option_controls(read_group_options(preferences))
        + "</fieldset><fieldset><legend>Table columns</legend>"
        "<input type='hidden' name='choose_columns' value='1'>"
        + column_boxes(columns, custom)
        + text_input("order", "Order", ",".join(columns))
        + text_input(
            "widths", "Widths in pixels, such as title:300,year:80", preferences.get("widths", "")
        )
        + "</fieldset><fieldset><legend>Language</legend>"
        + _choice(
            "lang",
            "Pages and reports",
            {"": "Same as the browser", **LANGUAGES},
            preferences.get("lang", ""),
        )
        + "</fieldset><fieldset><legend>Pictures dropped on a movie</legend>"
        + _choice(
            "drop",
            "Picture storage",
            {"": "Ask every time", **{key: label for label, key in UPLOAD_STORAGE.items()}},
            preferences.get("drop", ""),
        )
        + "</fieldset><fieldset><legend>Navigation menu</legend>"
        + _box("hide_statistics", "Hide Statistics", preferences.get("hide_statistics") == "1")
        + _box("hide_reports", "Hide Print reports", preferences.get("hide_reports") == "1")
        + _box("hide_loans", "Hide Loans", preferences.get("hide_loans") == "1")
        + _box(
            "hide_loan_history", "Hide Loan history", preferences.get("hide_loan_history") == "1"
        )
        + "</fieldset><div class='preference-actions'><button name='save' value='1'>Save preferences</button> "
        "<button name='save' value='reset'>Use the standard settings</button> <a href='/'>Cancel</a></div></form>"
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
            "Tick movies in the table to edit fields, export, print, export NFO files, "
            "assign pictures, or run a script on them together.",
        )
        + entry(
            "/manage",
            "Manage catalog",
            "Import, export, back up, renumber, change pictures, sync, NFO import, "
            "health check, portable archive, and HTML site export. Undo and redo are there too.",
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
            ("web-preferences.md", "Web preferences and device profiles"),
            ("web-natural-order.md", "Natural sorting (Episode 2 before Episode 10)"),
            ("web-picture-settings.md", "Picture defaults"),
            ("web-search-sites.md", "Search site links"),
            ("web-script-preferences.md", "Script preferences for this session"),
            ("deployment.md", "Docker setup and troubleshooting"),
            ("workflows.md", "Common tasks"),
            ("familiarity.md", "Moving from Ant Movie Catalog"),
        )
    )
    return (
        "<h2>Browse</h2><dl>"
        + entry("/", "Catalog", "Search, filter, sort and group movies under More filters.")
        + entry(
            "/preferences",
            "Preferences",
            "Set the theme, sorting and screen profiles, or transfer display settings.",
        )
        + entry("/reports", "Print reports", "Print all, checked, filtered or selected movies.")
        + entry("/loans", "Loans", "See who has which movies. Editors can lend and return them.")
        + entry("/statistics", "Statistics", "See totals and the most common values.")
        + entry("/shortcuts", "Keyboard shortcuts", "Use the catalog page from the keyboard.")
        + f"</dl><h2>Edit</h2><dl>{editing}</dl>"
        f"<h2>Guides on GitHub</h2><ul>{guides}</ul><p><a href='/about'>About AMC Python</a></p>"
    )


def page_help(path: str) -> str:
    if path.startswith("/manage/scripts"):
        path = "/manage/scripts"
    if path == "/manage/html-export":
        path = "/manage/export"
    hints = {
        "/preferences": "Set the theme, sorting and screen profiles, or transfer display settings.",
        "/manage/template": "Choose a movie number and insert tags at the cursor. Preview before saving.",
        "/manage/export": "Choose the movies and format before exporting.",
        "/manage/import": "Review the source rows and matching rules before applying changes.",
        "/manage/scripts": "Choose a script and movie numbers. Preview the changes before applying them.",
        "/loans": "Choose the borrower and movies to lend or return.",
        "/reports": "Choose a layout and check the movie selection before printing.",
        "picture": "Check the movie and storage method before saving the picture.",
    }
    if path not in hints:
        return ""
    return f"<details class='page-help'><summary>Help</summary><p>{hints[path]}</p><a href='/help' target='_blank' rel='noopener'>Help</a></details>"


def about_page(csrf: str = "") -> str:
    check = post_form("/about", csrf, "<button>Check for updates</button>") if csrf else ""
    return (
        f"<p>Version {html.escape(__version__)}</p>"
        "<p>A portable Python port of Ant Movie Catalog.</p><p>License: GPL-2.0-or-later</p>"
        f"<p><a href='{_PROJECT}' rel='noreferrer'>Project page</a> · <a href='/help'>Help</a></p>"
        + f"<details><summary>Component versions</summary><dl><dt><code>Python</code></dt><dd>{html.escape(platform.python_version())}</dd><dt><code>Pillow</code></dt><dd>{html.escape(pillow_version)}</dd></dl></details>"
        + f"<details><summary>Credits</summary><p>Ant Movie Catalog · Antoine Potten · Mickaël Vanneufville</p>"
        f"<p><a href='{_PROJECT}/graphs/contributors' rel='noreferrer'>AMC Python</a> · "
        f"<a href='{_PROJECT}/blob/main/THIRD_PARTY_NOTICES.md' rel='noreferrer'>Third-party notices</a></p></details>"
        + check
    )


def update_notice() -> str:
    """Ask GitHub for the newest release and describe the answer."""
    link = f"<a href='{updates.RELEASES_URL}' rel='noreferrer'>All releases</a>"
    try:
        found = updates.check_for_update(__version__)
    except updates.UpdateCheckError as error:
        return f"<p role='alert'>{html.shown(error)}</p><p>{link}</p>"
    if found is None:
        return f"<p role='status'>No newer stable release is available for {html.escape(__version__)}.</p>"
    address = html.escape(found.release_url, quote=True)
    return (
        f"<p role='status'>AMC Python {html.escape(found.tag)} is available. "
        f"<a href='{address}' rel='noreferrer'>Open the release</a>. "
        "Update it on the computer that runs this server.</p>"
    )


def renumber_form(
    csrf: str,
    count: int,
    metadata: dict[str, object],
    chosen: Mapping[str, str] | None = None,
    mark: str = "",
) -> str:
    return post_form(
        "/manage/renumber",
        csrf,
        mark + f"<p>Give all {count} movies new, consecutive numbers. "
        "You can undo this on the Manage catalog page.</p>"
        + sort_fields(metadata, chosen)
        + "<label>First number <input type='number' name='start' min='1' value='1' required></label>"
        + remember_box()
        + "<button>Renumber movies</button>",
        attributes="class='workflow-form'",
    )


def selected_input(numbers: str) -> str:
    """Keep the opaque snapshot ID out of the editable movie numbers box."""
    if numbers.startswith("review-") and numbers.count("-") == 2:
        count = numbers.split("-")[1]
        if count.isascii() and count.isdecimal() and len(count) <= 5:
            return (
                f"<input type='hidden' name='numbers' value='{html.escape(numbers)}'>"
                + "<strong>"
                + html.shown("{count} selected", count=count)
                + "</strong>"
            )
    return text_input("numbers", "Selected movie numbers, such as 1, 4, 7", numbers)


def movie_numbers(text: str) -> list[int]:
    """Read distinct movie numbers separated by commas."""
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if not parts:
        raise ValueError("Enter the numbers of the selected movies.")
    if any(not part.isascii() or not part.isdecimal() or len(part) > 10 for part in parts):
        raise ValueError("Enter movie numbers separated by commas.")
    return list(dict.fromkeys(int(part) for part in parts))


def sort_fields(
    metadata: dict[str, object], chosen: Mapping[str, str] | None = None, *, first: str = ""
) -> str:
    """Return an expandable list of sort fields, each with its own direction.

    *first* is the first field at the start. Without it, the catalog order comes first.
    """
    chosen = chosen or {}
    fields_by_name = {**SORT_LABELS, **custom_columns(metadata)}
    rows = []
    levels = max((n for n in SORT_LEVELS if chosen.get(f"sort{n}")), default=1)
    for index in range(max(5, levels)):
        label = "Then by" if index else "Sort by"
        suffix = str(index + 1) if index else ""
        blank = {"": "Nothing else" if index else "Catalog order"}
        rows.append(
            f"<div class='sort-row{' sort-priority' if index else ''}'>"
            + _choice(
                f"sort{suffix}",
                label,
                {**blank, **fields_by_name},
                chosen.get(f"sort{suffix}", "" if index else first),
            )
            + _box(f"descending{suffix}", "Descending", chosen.get(f"descending{suffix}") == "1")
            + "</div>"
        )
    return (
        f"<fieldset class='sort-order' data-max='{MAX_SORT_FIELDS - 1}'><legend>Order</legend>"
        + "".join(rows)
        + "<button type='button' class='clear-sort' hidden>Remove all</button></fieldset>"
    )


def sort_keys(form: Mapping[str, str], metadata: dict[str, object]) -> tuple[SortKey, ...]:
    """Read the sort fields of a form. No field keeps the catalog order."""
    known = sort_choices(metadata)
    keys = []
    for suffix in ("", *SORT_LEVELS):
        if name := form.get(f"sort{suffix}", ""):
            if name not in known:
                raise ValueError("Choose one of the listed sort fields.")
            keys.append((name, form.get(f"descending{suffix}") == "1"))
    return check_sort(keys)


def reports_form(
    catalog_query: Mapping[str, str], numbers: str, lang: str, metadata: dict[str, object]
) -> str:
    hidden = "".join(
        f"<input type='hidden' name='query_{key}' value='{html.escape(value, quote=True)}'>"
        for key, value in catalog_query.items()
    )
    layouts = "".join(
        f"<label><input type='radio' name='layout' value='{key}'{' checked' if key == 'table' else ''}>"
        f"<span><i aria-hidden='true' class='{key}'></i>{label}</span></label>"
        for key, label in (("table", "Table"), ("compact", "Compact"), ("cards", "Movie cards"))
    )
    available = {**REPORT_FIELDS, **custom_columns(metadata)}
    order = "".join(
        f"<div data-print-slot><div><label><span>Field</span> {index} <select name='{key}'>"
        + _options({"": "None", **available}, "")
        + "</select></label>"
        + "<button type='button' hidden data-step='-1' aria-label='Move up'>↑</button>"
        + "<button type='button' hidden data-step='1' aria-label='Move down'>↓</button></div>"
        + "<div data-print-format>"
        + text_input(key + "_label", "Column heading")
        + _choice(key + "_width", "Relative width", WIDTHS)
        + _choice(key + "_align", "Alignment", ALIGNMENTS, "left")
        + "</div></div>"
        for index, key in enumerate(REPORT_SLOTS, 1)
    )
    return (
        f"<form action='/print' class='workflow-form report-workbench'>{hidden}<div class='report-controls'>"
        + "<fieldset><legend>Movies</legend>"
        + _choice("template", "Report", REPORTS)
        + _choice("lang", "Language", LANGUAGES, lang)
        + _choice("scope", "Movies", SCOPES, "Selected" if numbers else "All")
        + selected_input(numbers)
        + "</fieldset>"
        + "<details class='report-sort'><summary>Sort by Several Fields…</summary>"
        + sort_fields(metadata)
        + "</details>"
        + f"<fieldset class='report-layout'><legend>Report layout</legend>{layouts}</fieldset>"
        + "<fieldset><legend>Report designer</legend>"
        + text_input("heading", "Report title")
        + _box("covers", "Include posters")
        + _choice(
            "point_size",
            "Font size (pt)",
            {"": "Default", **{str(n): str(n) for n in range(8, 19)}},
        )
        + _choice("typeface", "Typeface", TYPEFACES)
        + _box("grid_lines", "Grid lines")
        + _box("striped", "Shade alternate rows")
        + _choice("report_group", "Group by", {"": "None", **available})
        + _box("group_pages", "Start each group on a new page")
        + "<details hidden data-legacy-report><summary>Recover AMC report fields</summary>"
        "<p>Search a local FreeReport file for readable field names. The file stays in this browser. "
        "Only columns are recovered. Layouts and formulas are skipped.</p>"
        "<label>FreeReport file <input type='file' accept='.frf,.txt'></label>"
        "<label>AMC field tags <textarea rows='3' placeholder='[FormattedTitle] [Year] [Director]'></textarea></label>"
        "<output role='status'></output><button type='button' disabled>Use matching columns</button></details>"
        + "<details data-report-fields><summary>Choose and order report fields</summary>"
        + "<p>Choose up to sixteen fields. Leave all blank to use the report defaults.</p>"
        + order
        + "<button type='button' hidden data-clear-fields>Reset fields</button></details>"
        + "<div data-report-defaults>"
        + "".join(
            _box("omit_" + name, "Hide " + name)
            for name in ("year", "director", "borrower", "category")
        )
        + "</div></fieldset>"
        + "<fieldset><legend>Page setup</legend>"
        + _choice("accent", "Accent color", ACCENTS, "teal")
        + _choice("paper", "Paper", PRINT_PAPERS)
        + _choice("margin", "Margin (mm)", map(str, PRINT_MARGINS))
        + _box("landscape", "Landscape")
        + text_input("page_header", "Page header")
        + text_input("page_footer", "Page footer")
        + _box("page_numbers", "Page numbers")
        + "</fieldset>"
        + presets("report")
        + "</div><div class='report-preview'>"
        + "<section hidden data-live-report><h2>Live preview</h2>"
        + "<p>Sample of up to four movies</p><div data-paper></div>"
        + "<p role='alert' hidden>Check the report settings and try again.</p></section>"
        + "<div class='report-actions'><button>Preview report</button>"
        + "<button name='format' value='rtf'>Download RTF</button></div></div></form>"
    )


def structure_form(
    csrf: str, revision: str, field: CustomFieldDefinition, metadata: dict[str, object]
) -> str:
    """Return the form that renames, converts, moves, fills or deletes one field."""
    entries = _definitions(metadata, field.namespace)
    entry = next((item for item in entries if item["tag"] == field.tag), {})
    kind = str(entry.get("field_type", entry.get("type", "")))
    try:
        default = current_default(metadata, field)
    except ValueError as error:
        return f"<p role='alert'>{html.shown(error)}</p>"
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
        lines = [html.shown("Delete {name} and its values", name=field.tag)]
    else:
        lines = [
            html.escape(f"{field.tag} → {form.get('tag', '')}")
            + f" ({html.shown(kinds.get(kind, kind))}, "
            + html.shown("position {number}", number=form.get("position", ""))
            + ")",
            html.shown("Default for new movies: {value}", value=form.get("default") or "—"),
        ]
        if field.choices and kind != "ftList":
            lines.append(f"List choices removed: {len(field.choices)}")
    lines += [
        f"Movies with a value: {plan.populated}",
        *([f"Values that will be deleted: {plan.lost}."] if plan.lost else []),
        f"Blanks filled: {plan.filled}",
        "Saved filters and templates are not rewritten.",
    ]
    return "<ul>" + "".join(f"<li>{line}</li>" for line in lines) + "</ul>"


def search_list(sites: Iterable[SearchSite], movie: Movie, metadata: dict[str, object]) -> str:
    """Link the websites where people can look up a movie."""
    links: list[str] = []
    divider = False
    for site in sites:
        if site.separator:
            divider = bool(links)
            continue
        if divider:
            links.append("<li role='separator' style='list-style:none'><hr></li>")
            divider = False
        address = fill_address(site, movie, metadata)
        links.append(
            f"<li><a href='{html.escape(address, quote=True)}' rel='noopener noreferrer'>"
            f"{html.escape(site.name)}</a></li>"
        )
    return (
        f"<h2 id='search-sites' tabindex='-1'>Search on the web</h2><ul class='search-links'>{''.join(links)}</ul>"
        if links
        else ""
    )


def with_drop_choice(preferences: Mapping[str, str], storage: str) -> dict[str, str]:
    """Remember how to keep dropped pictures, along with the other preferences."""
    return preferences_from(
        {**{key: [value] for key, value in preferences.items()}, "drop": [storage]}
    )


def drop_dialog(csrf: str, catalog_query: str, storage: str) -> str:
    """Return the question shown after a picture is dropped on a movie.

    The page script fills in the movie, its revision and the file.
    """
    form = post_form(
        "/edit/0/picture",
        csrf,
        "<input type='hidden' name='revision' value=''>"
        f"<input type='hidden' name='catalog_query' value='{catalog_query}'>"
        "<input type='file' name='picture' accept='image/*' hidden>"
        "<h2 id='picture-drop-title'>Set picture</h2><p data-drop-name></p>"
        + page_help("picture")
        + _choice(
            "storage",
            "Picture storage",
            {label: label for label in UPLOAD_STORAGE},
            next((label for label, key in UPLOAD_STORAGE.items() if key == storage), "Embedded"),
        )
        + _box("remember", "Do not ask again")
        + "<div><button>Save picture</button> <button type='button' data-close>Cancel</button></div>",
        attributes="enctype='multipart/form-data' class='editor-form'",
    )
    return (
        "<dialog id='picture-drop' aria-labelledby='picture-drop-title' "
        f"data-storage='{html.escape(storage, quote=True)}'>{form}</dialog>"
    )
