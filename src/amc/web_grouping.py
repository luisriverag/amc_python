"""Group choices and headings for the web catalog."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace

from . import web_html as html
from .application import CatalogService
from .grouping import (
    GROUP_FORMATS,
    GROUP_ROUNDINGS,
    GROUP_SEPARATORS,
    GroupOptions,
    MovieGroup,
    find_group,
    find_group_field,
    group_fields,
    group_movies,
    group_options,
)
from .model import Movie

# The name of each option in an address. A box that is not ticked is not sent,
# so each box asks for the opposite of what people normally want.
_PARAMETERS = {
    "group_format": "format",
    "group_round": "rounding",
    "group_split": "separator",
    "group_no_notes": "drop_notes",
    "group_drop_numerals": "drop_numerals",
    "group_patch_values": "patch_values",
    "group_by_count": "by_count",
    "group_singles": "gather_singles",
    "group_empty_first": "empty_first",
    "group_no_counts": "hide_counts",
    "group_closed": "collapsed",
}
GROUP_KEYS = ("group", "group_value", *_PARAMETERS)
_BOXES = {
    "group_by_count": "Sort groups by number of movies",
    "group_singles": "Put groups of one movie together",
    "group_empty_first": "Movies without a value first",
    "group_no_notes": "Remove text in parentheses from lists",
    "group_drop_numerals": "Remove all parentheses, including Roman numerals",
    "group_patch_values": "Split lists after unclosed Roman numerals",
    "group_no_counts": "Hide the number of movies",
    "group_closed": "Show only the list of groups",
}
_BOOLEANS = {item.name for item in fields(GroupOptions) if item.default is False}


def read_group_options(values: Mapping[str, str]) -> GroupOptions:
    """Read the options of an address or form. Raise ValueError for a wrong one."""
    found: dict[str, object] = {}
    for parameter, name in _PARAMETERS.items():
        value = values.get(parameter, "")
        if name in _BOOLEANS:
            if value not in {"", "0", "1"}:
                raise ValueError("Choose one of the listed group options.")
            found[name] = value == "1"
        elif value:
            found[name] = value
    return group_options(found)


def first_values(params: Mapping[str, Sequence[str]]) -> dict[str, str]:
    """Return the group settings of a parsed address."""
    return {key: params[key][0] for key in GROUP_KEYS if params.get(key)}


def option_values(options: GroupOptions) -> dict[str, str]:
    """Return the options that are not the standard ones, for an address or a cookie."""
    standard = GroupOptions()
    return {
        parameter: "1" if name in _BOOLEANS else getattr(options, name)
        for parameter, name in _PARAMETERS.items()
        if getattr(options, name) != getattr(standard, name)
    }


def _prefix(name: str, options: GroupOptions) -> str:
    """Start each group value with the settings that made it.

    A value from an older form then does not pick an empty group after a change.
    """
    making = replace(options, by_count=False, empty_first=False, hide_counts=False, collapsed=False)
    if not options.format[:1].isdigit():
        making = replace(making, rounding=GroupOptions().rounding)
    # Preserve old links. Distinguish the two new flags from one another
    # and from drop_notes, even when only one of the three is active.
    values = option_values(making)
    for key in ("group_drop_numerals", "group_patch_values"):
        if key in values:
            values[key] = key
    return "~".join((name, *values.values())) + ":"


def stored_group(values: Mapping[str, str]) -> dict[str, str]:
    """Check the group settings for the preferences cookie."""
    name = values.get("group", "")
    if name:
        find_group_field({}, name)
        if len(name) > 120:
            raise ValueError("Choose one of the listed group fields.")
    return {**({"group": name} if name else {}), **option_values(read_group_options(values))}


@dataclass
class GroupView:
    """The groups of one catalog page."""

    name: str = ""
    options: GroupOptions = field(default_factory=GroupOptions)
    groups: list[MovieGroup] = field(default_factory=list)
    selected: MovieGroup | None = None

    @property
    def headed(self) -> bool:
        """Show headings, because no single group is chosen."""
        return bool(self.name) and self.selected is None

    def value(self, group: MovieGroup) -> str:
        return _prefix(self.name, self.options) + group.key

    def state(self) -> dict[str, str]:
        """Return what each link and form must keep."""
        return {
            **({"group": self.name} if self.name else {}),
            **({"group_value": self.value(self.selected)} if self.selected else {}),
            **option_values(self.options),
        }

    def picker(self, count: int) -> str:
        """Return the list that limits the page to one group."""
        if not self.name:
            return ""
        choices = "".join(
            f"<option value='{html.escape(self.value(group), quote=True)}'"
            f"{' selected' if group is self.selected else ''}>"
            f"{html.escape(group.text(self.options, html.translated))}</option>"
            for group in self.groups
        )
        total = "" if self.options.hide_counts else f" ({count})"
        return (
            "<label>Group <select name='group_value'>"
            f"<option value=''>All groups{total}</option>{choices}</select></label>"
        )

    def heading(self, group: MovieGroup, link: Callable[[str], str]) -> str:
        target = html.escape(link(self.value(group)), quote=True)
        return f"<a href='{target}'>{html.escape(group.text(self.options, html.translated))}</a>"


def group_view(
    service: CatalogService,
    movies: list[Movie],
    name: str,
    value: str,
    options: GroupOptions,
) -> GroupView:
    """Group the movies. A value that belongs to another field is ignored."""
    metadata = service.catalog.metadata
    found = find_group_field(metadata, name) if name else None
    if found is None:
        return GroupView(options=options)
    groups = group_movies(movies, metadata, found, options, catalog_name=service.path.stem)
    selected = None
    prefix = _prefix(name, options)
    if value.startswith(prefix):
        selected = find_group(groups, value.removeprefix(prefix))
        if selected not in groups:
            groups.append(selected)
    return GroupView(name, options, groups, selected)


def field_picker(metadata: dict[str, object], chosen: str) -> str:
    """Return the Group by list, with movie fields, custom fields and Extras."""
    sections: dict[str, list[str]] = {}
    for name, item in group_fields(metadata).items():
        text = (
            html.shown(item.label)
            if item.group != "Custom"
            else html.escape(f"{item.label} [{item.key[7:]}]")
        )
        sections.setdefault(item.group or "Movie", []).append(
            f"<option value='{html.escape(name, quote=True)}'"
            f"{' selected' if name == chosen else ''}>{text}</option>"
        )
    return (
        "<label>Group by <select name='group'><option value=''>None</option>"
        + "".join(
            f"<optgroup label='{label}'>{''.join(options)}</optgroup>"
            for label, options in sections.items()
        )
        + "</select></label>"
    )


def option_controls(options: GroupOptions) -> str:
    """Return the settings that say how to make and show groups."""

    def choice(name: str, label: str, choices: Mapping[str, str], chosen: str) -> str:
        if chosen not in choices:
            choices = {**choices, chosen: html.Value(chosen)}
        return (
            f"<label>{label} <select name='{name}'>"
            + "".join(
                f"<option value='{html.escape(value, quote=True)}'"
                f"{' selected' if value == chosen else ''}>{html.shown(text)}</option>"
                for value, text in choices.items()
            )
            + "</select></label>"
        )

    boxes = "".join(
        f"<label><input type='checkbox' name='{name}' value='1'"
        f"{' checked' if getattr(options, _PARAMETERS[name]) else ''}> {label}</label>"
        for name, label in _BOXES.items()
    )
    opened = " open" if options != GroupOptions() else ""
    return (
        f"<details class='more-columns group-options'{opened}><summary>Group options</summary><div>"
        + choice("group_format", "Group values by", GROUP_FORMATS, options.format)
        + choice("group_round", "Rounding", GROUP_ROUNDINGS, options.rounding)
        + choice("group_split", "Split lists at", GROUP_SEPARATORS, options.separator)
        + f"{boxes}</div></details>"
    )
