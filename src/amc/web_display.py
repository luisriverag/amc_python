"""Display choices of a web visitor: row colors, sizes, and how Extras look.

They are part of the preferences cookie, so they belong to one browser.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass, fields, replace

from . import web_html as html
from .desktop_options import PICTURE_BACKGROUNDS
from .extras_view import (
    EXTRA_GROUP_FIELDS,
    EXTRA_ORDER_FIELDS,
    MAX_TILE,
    MIN_TILE,
    SEPARATORS,
    VIEW_LABELS,
    ExtrasView,
)
from .model import Movie
from .presentation import COLOR_TAGS, color_tint, tag_name

PICTURE_SIZES = {"": "Medium", "small": "Small", "large": "Large"}
# How the web shows Extras until a visitor chooses something else.
WEB_EXTRAS = ExtrasView(group_multi=False, empty_last=True)
_LIST, _EXTRAS = "show_", "extras_"
_SENT = "shown"  # A form names its boxes this way, because it leaves out empty ones.
_EXTRA_FLAGS = tuple(name for labels in VIEW_LABELS.values() for name in labels)


@dataclass(frozen=True)
class WebDisplay:
    colors: bool = True
    stripes: bool = False
    compact: bool = False
    names: bool = True
    whole: bool = False
    free: bool = False
    size: str = ""
    back: str = ""
    limit: int = 200
    tag_checks: bool = False


_FLAG_LABELS = {
    "colors": "Color movies by their color tag",
    "tag_checks": "Color checkboxes by movie tag",
    "stripes": "Alternating row colors",
    "compact": "Compact rows",
    "names": "Show titles below posters",
    "whole": "Show ratings without decimals in the movie details",
    "free": "Use the first free number for new movies",
}
_CHOICES: dict[str, Mapping[str, str]] = {"size": PICTURE_SIZES, "back": PICTURE_BACKGROUNDS}

STANDARD = WebDisplay()
_DISPLAY: ContextVar[WebDisplay] = ContextVar("web_display", default=STANDARD)
_VIEW: ContextVar[ExtrasView] = ContextVar("web_extras_view", default=WEB_EXTRAS)


# Reading and storing


def _flag(values: Mapping[str, str], prefix: str, name: str, default: bool) -> bool:
    text = values.get(prefix + name)
    if text is None:
        return False if prefix + _SENT in values else default
    if text not in {"0", "1"}:
        raise ValueError("Choose one of the listed preferences.")
    return text == "1"


def _listed(values: Mapping[str, str], name: str, choices: object, default: str) -> str:
    text = values.get(name, default)
    if text not in choices:  # type: ignore[operator]
        raise ValueError("Choose one of the listed preferences.")
    return text


def display_from(values: Mapping[str, str]) -> WebDisplay:
    """Read the choices of a form or a cookie. Raise a ValueError for a bad one."""
    flags = {name: _flag(values, _LIST, name, getattr(STANDARD, name)) for name in _FLAG_LABELS}
    chosen = {name: _listed(values, _LIST + name, items, "") for name, items in _CHOICES.items()}
    limit = values.get("show_limit", str(STANDARD.limit))
    if not (1 <= len(limit) <= 3 and limit.isascii() and limit.isdecimal()):
        raise ValueError("Choose one of the listed preferences.")
    return WebDisplay(limit=int(limit), **flags, **chosen)  # type: ignore[arg-type]


def extras_view_from(values: Mapping[str, str]) -> ExtrasView:
    base = WEB_EXTRAS
    size = values.get(_EXTRAS + "size", str(base.size)).strip()
    if not (size.isascii() and size.isdecimal() and MIN_TILE <= int(size[:5]) <= MAX_TILE):
        raise ValueError(f"Enter a thumbnail size from {MIN_TILE} to {MAX_TILE}.")
    order = _listed(values, _EXTRAS + "order", {"", *EXTRA_ORDER_FIELDS}, "")
    flags = {name: _flag(values, _EXTRAS, name, getattr(base, name)) for name in _EXTRA_FLAGS}
    return replace(
        base,
        size=int(size),
        thumbnails=_listed(values, _EXTRAS + "thumbnails", {"0", "1"}, "0") == "1",
        group=_listed(values, _EXTRAS + "group", {"", *EXTRA_GROUP_FIELDS}, ""),
        separator=_listed(values, _EXTRAS + "separator", SEPARATORS, base.separator),
        shown_order=((order, _flag(values, _EXTRAS, "descending", False)),) if order else (),
        **flags,  # type: ignore[arg-type]
    )


def _text(value: object) -> str:
    return str(int(value)) if isinstance(value, bool) else str(value)


def stored_display(values: Mapping[str, str]) -> dict[str, str]:
    """Return the checked choices that differ from the standard ones, for the cookie."""
    display, view = display_from(values), extras_view_from(values)
    found = {
        _LIST + item.name: _text(getattr(display, item.name))
        for item in fields(WebDisplay)
        if getattr(display, item.name) != item.default
    }
    found |= {
        _EXTRAS + name: _text(getattr(view, name))
        for name in ("size", "thumbnails", "group", "separator", *_EXTRA_FLAGS)
        if getattr(view, name) != getattr(WEB_EXTRAS, name)
    }
    for field, descending in view.shown_order:
        found |= {_EXTRAS + "order": field, _EXTRAS + "descending": _text(descending)}
    return found


def is_display_key(name: str) -> bool:
    return name.startswith((_LIST, _EXTRAS))


def use_display(preferences: Mapping[str, str]) -> None:
    """Use the choices of the visitor while this request is answered."""
    try:
        display, view = display_from(preferences), extras_view_from(preferences)
    except ValueError:
        display, view = STANDARD, WEB_EXTRAS
    _DISPLAY.set(display)
    _VIEW.set(view)


def current_display() -> WebDisplay:
    return _DISPLAY.get()


def current_extras_view() -> ExtrasView:
    return _VIEW.get()


# The form


def _options(choices: Mapping[str, str], chosen: str) -> str:
    return "".join(
        f"<option value='{html.escape(value, quote=True)}'{' selected' if value == chosen else ''}>"
        f"{label}</option>"
        for value, label in choices.items()
    )


def _select(name: str, label: str, choices: Mapping[str, str], chosen: str) -> str:
    return f"<label>{label} <select name='{name}'>{_options(choices, chosen)}</select></label>"


def _box(name: str, label: str, checked: bool) -> str:
    mark = " checked" if checked else ""
    return f"<label><input type='checkbox' name='{name}' value='1'{mark}> {label}</label>"


def display_fields(preferences: Mapping[str, str]) -> str:
    """Return the fields for lists and for Extras of the preferences page."""
    display, view = display_from(preferences), extras_view_from(preferences)
    order, descending = view.shown_order[0] if view.shown_order else ("", False)
    boxes = "".join(
        _box(_LIST + name, label, getattr(display, name)) for name, label in _FLAG_LABELS.items()
    )
    extras = "".join(
        _box(_EXTRAS + name, label, getattr(view, name))
        for labels in VIEW_LABELS.values()
        for name, label in labels.items()
    )
    return (
        "<fieldset><legend>Movies</legend>"
        f"<input type='hidden' name='{_LIST}{_SENT}' value='1'>{boxes}"
        + "<label>Text limit per cell (0 for all) "
        + f"<input type='number' name='show_limit' min='0' max='999' value='{display.limit}' required></label>"
        + _select(_LIST + "size", "Poster size", PICTURE_SIZES, display.size)
        + _select(_LIST + "back", "Background of posters", PICTURE_BACKGROUNDS, display.back)
        + "</fieldset><fieldset id='extras-display'><legend>Extras</legend>"
        + f"<input type='hidden' name='{_EXTRAS}{_SENT}' value='1'>"
        + _select(
            _EXTRAS + "thumbnails",
            "Layout",
            {"0": "List", "1": "Thumbnails"},
            str(int(view.thumbnails)),
        )
        + f"<label>Thumbnail size <input type='number' name='{_EXTRAS}size' value='{view.size}' "
        f"min='{MIN_TILE}' max='{MAX_TILE}'></label>"
        + _select(_EXTRAS + "group", "Group by", {"": "None", **EXTRA_GROUP_FIELDS}, view.group)
        + _select(_EXTRAS + "order", "Sort by", {"": "Catalog order", **EXTRA_ORDER_FIELDS}, order)
        + _box(_EXTRAS + "descending", "Descending", descending)
        + extras
        + _select(
            _EXTRAS + "separator",
            "Separator between categories",
            {item: item for item in SEPARATORS},
            view.separator,
        )
        + "</fieldset>"
    )


# Pages


def body_attributes() -> str:
    """Return the classes that the styles below look for."""
    display = current_display()
    names = [
        *(["stripes"] if display.stripes else []),
        *(["compact"] if display.compact else []),
        *([] if display.names else ["no-names"]),
        *([f"posters-{display.size}"] if display.size else []),
        *([f"back-{display.back.removeprefix('#')}"] if display.back else []),
    ]
    return f" class='{' '.join(names)}'" if names else ""


def tag_class(movie: Movie, *others: str) -> str:
    """Return the class attribute of a row or card, with the color of the movie."""
    tag = movie.color_tag or 0
    names = [*others]
    display = current_display()
    if 0 < tag < len(COLOR_TAGS):
        if display.colors:
            names.append(f"tag-{tag}")
        if display.tag_checks:
            names.append(f"check-tag-{tag}")
    return f" class='{' '.join(names)}'" if names else ""


def tag_note(movie: Movie) -> str:
    """Say the color to people who do not see it."""
    display = current_display()
    if not (display.colors or display.tag_checks) or not (name := tag_name(movie)):
        return ""
    return f"<span class='sr-only'> ({html.shown(name)})</span>"


def shown_rating(movie: Movie) -> float | int | None:
    if movie.rating is None or not current_display().whole:
        return movie.rating
    return int(movie.rating)


def new_number(numbers: set[int]) -> int | None:
    """Return the first free number when the visitor wants it, or None for the next one."""
    if not current_display().free:
        return None
    return next(number for number in range(1, len(numbers) + 2) if number not in numbers)


_HIDDEN = "position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)"
DISPLAY_CSS = "\n".join(
    [
        *(
            f"#catalog-keyboard .check-tag-{index} input[form=batch-selection]"
            f"{{accent-color:{color}!important;box-shadow:0 0 0 3px {color_tint(color)},0 0 0 4px {color};border-radius:1px}}"
            f".table-scroll tr.tag-{index}:not(:hover,:focus-within),"
            f".card.tag-{index}:not(:focus-within),"
            f"select[name=color_tag] option[value='{index}']{{background:{color_tint(color)}}}"
            for index, (_name, color) in enumerate(COLOR_TAGS)
            if color
        ),
        ".stripes .table-scroll tbody tr:nth-child(even):not([class],:hover,:focus-within)"
        "{background:#f1f5f8}",
        ".compact .table-scroll :is(th,td){padding:.2rem .5rem}",
        f".no-names .card:has(.cover img) :is(h2,p){{{_HIDDEN}}}",
        ".posters-small .poster-grid{grid-template-columns:repeat(auto-fill,minmax(6rem,1fr))}",
        ".posters-large .poster-grid{grid-template-columns:"
        "repeat(auto-fill,minmax(min(100%,13rem),1fr))}",
        ".posters-small .table-scroll .poster-thumb{width:36px;height:50px}",
        ".posters-large .table-scroll .poster-thumb{width:96px;height:134px}",
        *(
            f".back-{key.removeprefix('#')} :is(.cover,.details>img){{background:{key}}}"
            for key in PICTURE_BACKGROUNDS
            if key
        ),
        ".extra-grid{display:grid;gap:.75rem;margin:.5rem 0;"
        "grid-template-columns:repeat(auto-fill,minmax(min(100%,var(--tile)),1fr))}",
        ".extra-tile{min-width:0;padding:.5rem;overflow-wrap:anywhere;background:var(--paper)}",
        ".extra-tile.framed{border:1px solid var(--line);border-radius:.6rem}",
        ".extra-tile .tile-picture{display:grid;place-items:center;aspect-ratio:1;"
        "max-width:var(--tile);margin:0 auto .4rem;background:#e7edf2;color:#45515d;"
        "text-align:center;font-size:.85rem;overflow:hidden}",
        ".extra-tile .tile-picture img{width:100%;height:100%;max-height:none;object-fit:contain}",
        ".extra-tile p{margin:.25rem 0;font-size:.85rem;white-space:pre-line}",
        ".extra-group>summary{color:var(--accent);padding:.4rem 0}.extra-group h3{display:inline;margin:0}",
        ".change-fields{display:grid;gap:.5rem .75rem;"
        "grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));flex-basis:100%}",
        ".change-fields>fieldset{display:grid;gap:.3rem;align-content:start;min-width:0;margin:0;"
        "border:1px solid var(--line);border-radius:.6rem;background:var(--paper)}",
        ".change-fields>fieldset label:last-child{display:grid;gap:.2rem}",
        ".change-fields :is(input:not([type=checkbox]),textarea){width:100%;box-sizing:border-box}",
        ".back-000000 .cover{color:#fff}.back-808080 .cover{color:#000}",
    ]
)
