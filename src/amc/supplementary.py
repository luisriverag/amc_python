"""Shared editing helpers for native and XML movie Extras."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path

from .model import Movie
from .text_order import text_key
from .xml_text import read_fragment, write_fragment

# Text values that AMC stores for each Extra besides its title, description and picture.
EXTRA_DETAILS = {
    "category": ("ECategory", "Category"),
    "url": ("EURL", "URL"),
    "comments": ("EComments", "Comments"),
    "tag": ("ETag", "Tag"),
    "created_by": ("ECreatedBy", "Created by"),
}

# Sort choices for Extras, by row attribute.
EXTRA_SORT_FIELDS = {
    "title": "Title",
    "description": "Description",
    "picture": "Picture",
    "checked": "Checked",
    **{key: label for key, (_, label) in EXTRA_DETAILS.items()},
}
_PICTURE_SUFFIXES = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".webp"}


@dataclass(frozen=True)
class SupplementaryRow:
    title: str
    description: str
    picture: str
    index: int
    fragment: int | None = None
    checked: bool = False
    category: str = ""
    url: str = ""
    comments: str = ""
    tag: str = ""
    created_by: str = ""

    def can_swap_with(self, neighbor: SupplementaryRow) -> bool:
        return (self.fragment is None) == (neighbor.fragment is None)

    def update(
        self,
        movie: Movie,
        title: str,
        description: str,
        picture: str | None,
        *,
        checked: bool | None = None,
        details: Mapping[str, str] | None = None,
    ) -> Movie:
        """Replace this Extra's values. Values left as None keep their stored form."""
        details = details or {}
        if unknown := details.keys() - EXTRA_DETAILS.keys():
            raise ValueError(f"Unknown Extra fields: {', '.join(sorted(unknown))}")
        extras = dict(movie.extras)
        if self.fragment is None:
            records = list(extras.get("native_supplementary_records", []))
            if self.index == len(records):
                records.append({})
            record = {
                **records[self.index],
                "title": title,
                "description": description,
                **details,
            }
            if checked is not None:
                record["checked"] = checked
            if picture is not None:
                record["picture_path"] = picture
                record.pop("picture_base64", None)
            records[self.index] = record
            extras["native_supplementary_records"] = records
        else:
            sections = list(extras.get("xml_movie_sections", []))
            if self.fragment == len(sections):
                sections.append("<Extras />")
            section = read_fragment(sections[self.fragment])
            nodes = section.findall("Extra")
            node = nodes[self.index] if self.index < len(nodes) else ET.SubElement(section, "Extra")
            for key, value in (
                ("ETitle", title),
                ("EDescription", description),
                ("EPicture", picture),
                ("EChecked", None if checked is None else "True" if checked else ""),
                *((EXTRA_DETAILS[key][0], value) for key, value in details.items()),
            ):
                if value is None:
                    continue
                if value:
                    node.set(key, value)
                else:
                    node.attrib.pop(key, None)
            sections[self.fragment] = write_fragment(section)
            extras["xml_movie_sections"] = sections
        return replace(movie, extras=extras)

    def remove_or_swap(self, movie: Movie, neighbor: SupplementaryRow | None = None) -> Movie:
        extras = dict(movie.extras)
        if self.fragment is None:
            records = list(extras["native_supplementary_records"])
            if neighbor is None:
                records.pop(self.index)
            else:
                records[self.index], records[neighbor.index] = (
                    records[neighbor.index],
                    records[self.index],
                )
            if records:
                extras["native_supplementary_records"] = records
            else:
                extras.pop("native_supplementary_records")
        else:
            sections = list(extras["xml_movie_sections"])
            section = read_fragment(sections[self.fragment])
            node = section.findall("Extra")[self.index]
            if neighbor is None:
                section.remove(node)
            else:
                assert neighbor.fragment is not None
                other = (
                    section
                    if self.fragment == neighbor.fragment
                    else read_fragment(sections[neighbor.fragment])
                )
                other_node = other.findall("Extra")[neighbor.index]
                here, there = list(section).index(node), list(other).index(other_node)
                section[here], other[there] = other_node, node
                sections[neighbor.fragment] = write_fragment(other)
            sections[self.fragment] = write_fragment(section)
            extras["xml_movie_sections"] = sections
        return replace(movie, extras=extras)


def supplementary_rows(movie: Movie) -> list[SupplementaryRow]:
    rows = []
    records = movie.extras.get("native_supplementary_records", [])
    for index, record in enumerate(records if isinstance(records, list) else ()):
        if isinstance(record, dict):
            title, description, picture = (
                str(record.get(key) or "") for key in ("title", "description", "picture_path")
            )
            rows.append(
                SupplementaryRow(
                    title,
                    description,
                    picture,
                    index,
                    fragment=None,
                    checked=bool(record.get("checked")),
                    **{key: str(record.get(key) or "") for key in EXTRA_DETAILS},
                )
            )
    fragments = movie.extras.get("xml_movie_sections", [])
    for fragment, text in enumerate(fragments if isinstance(fragments, list) else ()):
        try:
            section = read_fragment(text)
        except (ET.ParseError, TypeError):
            continue
        if section.tag == "Extras":
            rows.extend(
                SupplementaryRow(
                    node.get("ETitle", ""),
                    node.get("EDescription", ""),
                    node.get("EPicture", ""),
                    index,
                    fragment=fragment,
                    checked=node.get("EChecked", "").casefold() in {"true", "yes", "1"},
                    **{key: node.get(name, "") for key, (name, _) in EXTRA_DETAILS.items()},
                )
                for index, node in enumerate(section.findall("Extra"))
            )
    return rows


def new_supplementary_row(movie: Movie, *, xml: bool) -> SupplementaryRow:
    sections = movie.extras.get("xml_movie_sections", [])
    if xml:
        for index in range(len(sections) - 1, -1, -1):
            try:
                section = read_fragment(sections[index])
            except (ET.ParseError, TypeError):
                continue
            if section.tag == "Extras":
                return SupplementaryRow("", "", "", len(section.findall("Extra")), index)
        return SupplementaryRow("", "", "", 0, len(sections))
    return SupplementaryRow("", "", "", len(movie.extras.get("native_supplementary_records", [])))


def update_extras(movie: Movie, indexes: Iterable[int], values: Mapping[str, object]) -> Movie:
    """Set the same values on several Extras. Fields missing from *values* stay as they are."""
    known = {"title", "description", "picture", "checked", *EXTRA_DETAILS}
    if unknown := values.keys() - known:
        raise ValueError(f"Unknown Extra fields: {', '.join(sorted(unknown))}")
    rows = supplementary_rows(movie)
    for index in indexes:
        row = rows[index]
        movie = row.update(
            movie,
            str(values.get("title", row.title)),
            str(values.get("description", row.description)),
            str(values["picture"]) if "picture" in values else None,
            checked=bool(values["checked"]) if "checked" in values else None,
            details={key: str(values[key]) for key in EXTRA_DETAILS if key in values},
        )
    return movie


def remove_extras(movie: Movie, indexes: Iterable[int]) -> Movie:
    rows = supplementary_rows(movie)
    # The last one goes first, so earlier positions stay valid.
    for index in sorted(set(indexes), reverse=True):
        movie = rows[index].remove_or_swap(movie)
    return movie


def reorder_extras(movie: Movie, order: Sequence[int]) -> Movie:
    """Put the Extras in *order*, which lists every current position once."""
    rows = supplementary_rows(movie)
    if sorted(order) != list(range(len(rows))):
        raise ValueError("The new order must list every Extra once.")
    if len({row.fragment is None for row in rows}) > 1:
        raise ValueError("Save and reopen the catalog before sorting these Extras.")
    if not rows:
        return movie
    extras = dict(movie.extras)
    if rows[0].fragment is None:
        records = list(extras["native_supplementary_records"])
        moved = [records[rows[index].index] for index in order]
        for row, record in zip(rows, moved, strict=True):
            records[row.index] = record
        extras["native_supplementary_records"] = records
        return replace(movie, extras=extras)
    texts = list(extras["xml_movie_sections"])
    fragments = [row.fragment for row in rows if row.fragment is not None]
    sections = {number: read_fragment(texts[number]) for number in fragments}
    nodes = [
        sections[number].findall("Extra")[row.index]
        for number, row in zip(fragments, rows, strict=True)
    ]
    places = [
        list(sections[number]).index(node) for number, node in zip(fragments, nodes, strict=True)
    ]
    for number, place, index in zip(fragments, places, order, strict=True):
        sections[number][place] = deepcopy(nodes[index])
    for number, section in sections.items():
        texts[number] = write_fragment(section)
    extras["xml_movie_sections"] = texts
    return replace(movie, extras=extras)


def sorted_extras(
    rows: Sequence[SupplementaryRow], field: str, *, reverse: bool = False
) -> list[int]:
    """Return the order that sorts *rows* by one field. Empty values stay last."""
    if field not in EXTRA_SORT_FIELDS:
        raise ValueError(f"Unknown Extra field: {field}")
    if field == "checked":
        return sorted(range(len(rows)), key=lambda index: rows[index].checked is reverse)
    filled = [index for index, row in enumerate(rows) if getattr(row, field).strip()]
    empty = [index for index in range(len(rows)) if index not in set(filled)]
    filled.sort(key=lambda index: text_key(getattr(rows[index], field)), reverse=reverse)
    return filled + empty


def copy_extras(movie: Movie, indexes: Iterable[int]) -> list[dict[str, object]]:
    """Return independent records that paste_extras can add to another movie."""
    rows = supplementary_rows(movie)
    result: list[dict[str, object]] = []
    for index in indexes:
        row = rows[index]
        if row.fragment is None:
            result.append(deepcopy(movie.extras["native_supplementary_records"][row.index]))
        else:
            result.append(
                {
                    "title": row.title,
                    "description": row.description,
                    "picture_path": row.picture,
                    "checked": row.checked,
                    **{key: getattr(row, key) for key in EXTRA_DETAILS},
                }
            )
    return result


def paste_extras(movie: Movie, records: Iterable[Mapping[str, object]], *, xml: bool) -> Movie:
    """Add copied records after the movie's own Extras."""
    for record in records:
        # XML attributes cannot hold a stored picture, so those records keep the native form.
        row = new_supplementary_row(movie, xml=xml and not record.get("picture_base64"))
        movie = row.update(
            movie,
            str(record.get("title") or ""),
            str(record.get("description") or ""),
            str(record.get("picture_path") or ""),
            checked=bool(record.get("checked")),
            details={key: str(record.get(key) or "") for key in EXTRA_DETAILS},
        )
        if row.fragment is None:
            stored = list(movie.extras["native_supplementary_records"])
            stored[row.index] = {**deepcopy(dict(record)), **stored[row.index]}
            movie = replace(movie, extras={**movie.extras, "native_supplementary_records": stored})
    return movie


def file_link(path: Path, catalog: Path) -> str:
    """Return a relative link for a file inside the catalog's folder, or its full path."""
    root, path = catalog.resolve().parent, path.resolve()
    return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)


def extras_from_files(paths: Iterable[Path], catalog: Path) -> list[dict[str, object]]:
    """Describe files as Extras. Images become pictures and other files become links."""
    result: list[dict[str, object]] = []
    for path in paths:
        link = file_link(path, catalog)
        key = "picture_path" if path.suffix.casefold() in _PICTURE_SUFFIXES else "url"
        result.append({"title": path.stem, key: link})
    return result


def extra_picture(movie: Movie, row: SupplementaryRow) -> Movie:
    """Return a stand-in movie whose picture is this Extra's picture."""
    stored = None
    if row.fragment is None:
        stored = movie.extras["native_supplementary_records"][row.index].get("picture_base64")
    return Movie(
        title=row.title or movie.display_title(),
        picture=row.picture,
        extras={"native_picture_base64": stored} if stored else {},
    )


def store_extra_picture(
    movie: Movie, row: SupplementaryRow, picture_base64: str, *, suffix: str = ".png"
) -> Movie:
    """Keep a picture inside the catalog for one Extra."""
    if row.fragment is not None:
        raise ValueError("XML Extras link to picture files. Save the picture and choose its path.")
    records = list(movie.extras["native_supplementary_records"])
    records[row.index] = {
        **records[row.index],
        "picture_path": suffix,
        "picture_base64": picture_base64,
    }
    return replace(movie, extras={**movie.extras, "native_supplementary_records": records})
