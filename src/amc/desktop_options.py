"""Choices of the Preferences window that need no format of their own.

Every option starts with the value that AMC Python always used. An unknown or damaged
value in the preferences file gives that value back.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from typing import Any

START_WITH = {
    "default": "The standard catalog",
    "last": "The last catalog",
    "chosen": "This catalog",
    "empty": "A new, empty catalog",
}
DOUBLE_CLICK = {
    "edit": "Edit the movie",
    "picture": "View the picture",
    "media": "Play the media file",
    "url": "Open the web address",
    "none": "Do nothing",
}
PICTURE_BACKGROUNDS = {
    "": "Standard",
    "#000000": "Black",
    "#808080": "Gray",
    "#ffffff": "White",
}
# The places that script_pictures.SCRIPT_PICTURES offers.
SCRIPT_PICTURE_PLACES = ("store", "catalog_folder", "pictures_folder", "link")
MAX_RECENT = 20
MAX_PICTURE_SIDE = 10_000
MIN_THUMBNAIL, MAX_THUMBNAIL = 60, 240
_TEXT_LIMIT = 4096
_CHOICES = {
    "start_with": START_WITH,
    "double_click": DOUBLE_CLICK,
    "script_pictures": SCRIPT_PICTURE_PLACES,
    "script_extra_pictures": ("", *SCRIPT_PICTURE_PLACES),
    "script_scope": ("selected", "visible", "checked", "all"),
}
_LIMITS = {
    "classic_divider": 900,
    "recent_catalogs": MAX_RECENT,
    "picture_width": MAX_PICTURE_SIDE,
    "picture_height": MAX_PICTURE_SIDE,
    "extra_width": MAX_PICTURE_SIDE,
    "extra_height": MAX_PICTURE_SIDE,
    "thumbnail_width": MAX_THUMBNAIL,
    "cell_text_limit": 10000,
}


@dataclass(frozen=True, slots=True)
class DesktopOptions:
    # "last" is stored as reopen_last, which older versions already know.
    start_with: str = "default"
    start_catalog: str = ""
    remember_export_name: bool = False
    last_export_name: str = ""
    recent_catalogs: int = 8
    # New catalogs copy their custom fields from this catalog.
    field_catalog: str = ""
    confirm_remove: bool = True
    confirm_remove_extra: bool = True
    fit_picture: bool = True
    stretch_thumbnails: bool = False
    stretch_columns: bool = False
    hot_track: bool = False
    cell_text_limit: int = 0
    confirm_undo: bool = False
    double_click: str = "edit"
    ask_number: bool = False
    first_free_number: bool = False
    script_after_add: bool = False
    file_after_add: bool = False
    whole_ratings: bool = False
    live_movie_row: bool = False
    expand_thumbnails: bool = True
    classic_expand_grid: bool = True
    classic_amc: bool = False
    classic_extras: bool = True
    classic_divider: int = 300
    side_by_side: bool = False
    inline_edit: bool = False
    proxy_keyring: bool = False
    icon_folder: str = ""
    log_loans: bool = False
    loan_file: str = ""
    picture_background: str = ""
    details_background: str = ""
    # Limits for pictures that are stored or copied. 0 keeps the size.
    picture_width: int = 0
    picture_height: int = 0
    picture_jpeg: bool = False
    extra_width: int = 0
    extra_height: int = 0
    extra_jpeg: bool = False
    drop_volume_label: bool = False
    drop_languages: bool = True
    drop_subtitles: bool = True
    drop_channels: bool = True
    # Lookup and general scripting remember independent execution choices.
    script_show_results: bool = True
    lookup_show_results: bool = True
    script_allow_clear: bool = True
    lookup_allow_clear: bool = True
    run_last_script: bool = False
    last_script: str = ""  # Movie lookup, including existing autorun preferences.
    last_manager_script: str = ""
    lookup_close: bool = True
    script_scope: str = "selected"
    # How pictures that a script adds are kept, and whether Apply closes the Script Manager.
    script_pictures: str = "store"
    script_extra_pictures: str = ""  # Follow the movie setting in existing profiles.
    toolbar_bitmap: str = ""
    script_close: bool = True
    # The last choices of the Statistics window.
    chart_field: str = ""
    chart_kind: str = ""
    chart_group: bool = True
    chart_legend: bool = True
    chart_labels: bool = True
    chart_empty_months: bool = True
    # The thumbnails of movies. A width of 0 uses the size of the Grid Settings.
    thumbnail_width: int = 0
    thumbnail_titles: bool = True
    thumbnail_checks: bool = False


def stored_options(record: object) -> DesktopOptions:
    """Read the options one by one, so one bad value does not lose the others."""
    if not isinstance(record, Mapping):
        return DesktopOptions()
    values: dict[str, Any] = {}
    for field in fields(DesktopOptions):
        default: Any = field.default
        value: Any = record.get(field.name)
        if type(value) is not type(default):
            continue
        if isinstance(value, str) and (len(value) > _TEXT_LIMIT or "\0" in value):
            continue
        if (
            field.name in {"picture_background", "details_background"}
            and value
            and not re.fullmatch(r"#[a-fA-F0-9]{6}", value)
        ):
            continue
        if field.name in _CHOICES and value not in _CHOICES[field.name]:
            continue
        if field.name in _LIMITS and not 0 <= int(value) <= _LIMITS[field.name]:
            continue
        values[field.name] = value
    if "confirm_remove" in values and "confirm_remove_extra" not in record:
        values["confirm_remove_extra"] = values["confirm_remove"]
    return DesktopOptions(**values)


def option_record(options: DesktopOptions) -> dict[str, object]:
    return asdict(options)
