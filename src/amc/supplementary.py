"""Shared editing helpers for native and XML movie Extras."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, replace

from .model import Movie

# Text values that AMC stores for each Extra besides its title, description and picture.
EXTRA_DETAILS = {
    "category": ("ECategory", "Category"),
    "url": ("EURL", "URL"),
    "comments": ("EComments", "Comments"),
    "tag": ("ETag", "Tag"),
    "created_by": ("ECreatedBy", "Created by"),
}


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
            section = ET.fromstring(sections[self.fragment])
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
            sections[self.fragment] = ET.tostring(section, encoding="unicode")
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
            section = ET.fromstring(sections[self.fragment])
            node = section.findall("Extra")[self.index]
            if neighbor is None:
                section.remove(node)
            else:
                assert neighbor.fragment is not None
                other = (
                    section
                    if self.fragment == neighbor.fragment
                    else ET.fromstring(sections[neighbor.fragment])
                )
                other_node = other.findall("Extra")[neighbor.index]
                here, there = list(section).index(node), list(other).index(other_node)
                section[here], other[there] = other_node, node
                sections[neighbor.fragment] = ET.tostring(other, encoding="unicode")
            sections[self.fragment] = ET.tostring(section, encoding="unicode")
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
            section = ET.fromstring(text)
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
                section = ET.fromstring(sections[index])
            except (ET.ParseError, TypeError):
                continue
            if section.tag == "Extras":
                return SupplementaryRow("", "", "", len(section.findall("Extra")), index)
        return SupplementaryRow("", "", "", 0, len(sections))
    return SupplementaryRow("", "", "", len(movie.extras.get("native_supplementary_records", [])))
