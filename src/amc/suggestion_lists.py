"""Lists of suggested values that people can edit, and how each list behaves."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields, replace

from .model import Movie
from .suggestions import (
    SUGGESTED_EXTRA_FIELDS,
    SUGGESTED_FIELDS,
    extra_suggestions,
    field_suggestions,
)

EXTRA = "extra:"
LIST_NAMES = {
    **{name: name.replace("_", " ").capitalize() for name in SUGGESTED_FIELDS},
    **{EXTRA + name: name.replace("_", " ").capitalize() for name in SUGGESTED_EXTRA_FIELDS},
}
VALUE_LIMIT = 500
VALUE_LENGTH = 200


@dataclass(frozen=True, slots=True)
class SuggestionList:
    """The values for one field. The defaults suggest what the catalog already uses."""

    values: tuple[str, ...] = ()
    use_catalog: bool = True
    # Keep a new value in the list after a movie with it is saved.
    auto_add: bool = False
    sort: bool = True
    # Finish a value while it is typed.
    auto_complete: bool = False


STANDARD_LIST = SuggestionList()
OPTIONS = tuple(item.name for item in fields(SuggestionList) if item.name != "values")


@dataclass(frozen=True)
class SuggestionLists:
    """Every edited list by name. A list that is not here has the standard options."""

    lists: Mapping[str, SuggestionList] = field(default_factory=dict)

    def get(self, name: str) -> SuggestionList:
        return self.lists.get(name, STANDARD_LIST)

    def with_list(self, name: str, changed: SuggestionList) -> SuggestionLists:
        if name not in LIST_NAMES:
            raise ValueError("Choose one of the listed fields.")
        lists = {**self.lists, name: replace(changed, values=clean_values(changed.values))}
        if lists[name] == STANDARD_LIST:
            del lists[name]
        return SuggestionLists(lists)

    def with_options_for_all(self, options: SuggestionList) -> SuggestionLists:
        """Give every list the options of one list. Their values stay."""
        result = self
        for name in LIST_NAMES:
            result = result.with_list(name, replace(options, values=self.get(name).values))
        return result


NO_LISTS = SuggestionLists()


def clean_values(values: Iterable[str]) -> tuple[str, ...]:
    """Tidy values in their order. Drop blanks and repeats."""
    found: dict[str, str] = {}
    for value in values:
        text = " ".join(value.split())
        if not text:
            continue
        if len(text) > VALUE_LENGTH or not text.isprintable():
            raise ValueError(f"A suggested value can hold up to {VALUE_LENGTH} plain characters.")
        found.setdefault(text.casefold(), text)
    if len(found) > VALUE_LIMIT:
        raise ValueError(f"A list can hold up to {VALUE_LIMIT} values.")
    return tuple(found.values())


def catalog_values(movies: Iterable[Movie], name: str) -> list[str]:
    """Return what the catalog uses for a list."""
    if name.startswith(EXTRA):
        return extra_suggestions(movies, name.removeprefix(EXTRA))
    return field_suggestions(movies, name)


def suggested_values(lists: SuggestionLists, movies: Iterable[Movie], name: str) -> list[str]:
    """Return the values to offer for a field."""
    chosen = lists.get(name)
    if chosen.use_catalog:
        return catalog_values(movies, name)
    return sorted(chosen.values, key=str.lower) if chosen.sort else list(chosen.values)


def with_used_values(lists: SuggestionLists, used: Mapping[str, Iterable[str]]) -> SuggestionLists:
    """Add saved values to the lists that grow by themselves. A full list stays as it is."""
    for name, values in used.items():
        chosen = lists.get(name)
        if chosen.use_catalog or not chosen.auto_add:
            continue
        try:
            lists = lists.with_list(name, replace(chosen, values=(*chosen.values, *values)))
        except ValueError:
            continue
    return lists


def lists_from_record(record: object) -> SuggestionLists:
    """Read stored lists. Leave out damaged parts."""
    lists = SuggestionLists()
    for name, item in record.items() if isinstance(record, dict) else ():
        if name not in LIST_NAMES or not isinstance(item, dict):
            continue
        values = item.get("values")
        kept: list[str] = []
        for value in values if isinstance(values, list) else ():
            try:
                kept += clean_values([value] if isinstance(value, str) else [])
            except ValueError:
                continue
        options = {key: item[key] for key in OPTIONS if isinstance(item.get(key), bool)}
        kept = list(dict.fromkeys(kept))[:VALUE_LIMIT]
        lists = lists.with_list(name, SuggestionList(tuple(kept), **options))
    return lists


def lists_record(lists: SuggestionLists) -> dict[str, dict[str, object]]:
    return {
        name: {"values": list(item.values), **{key: getattr(item, key) for key in OPTIONS}}
        for name, item in lists.lists.items()
    }
