"""Read the XML export of DVD Profiler (Invelos), versions 2 to 4."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .import_notes import note
from .import_values import is_blank, iso_date, names, no_date, person
from .import_xml import Entry, XmlDocument, flat_text, tag_of, text_of
from .model import Movie

_MEDIA = {
    "dvd": "DVD",
    "hddvd": "HD DVD",
    "bluray": "Blu-ray",
    "ultrahd": "Ultra HD Blu-ray",
}
_CREDITS = {"direction": "director", "writing": "writer", "production": "producer"}
# Elements with a movie field, or with their own rule below.
_USED = {
    *("title", "originaltitle", "productionyear", "runningtime", "countryoforigin", "genres"),
    *("rating", "ratingsystem", "overview", "upc", "mediatypes", "audio", "subtitles", "actors"),
    *("credits", "purchaseinfo", "review", "events", "loaninfo", "notes", "discs", "boxset"),
    *("collectionnumber", "format", "features", "regions", "srp", "id", "studios", "tags"),
    *("mediacompanies", "mylinks", "countryoforigin2", "countryoforigin3"),
}
_LABELS = {
    "sorttitle": "Sort title",
    "disttrait": "Edition",
    "collectiontype": "Collection type",
    "released": "Release date",
    "casetype": "Case type",
    "caseslipcover": "Slip cover",
    "eastereggs": "Easter eggs",
    "ratingage": "Rating age",
    "ratingdetails": "Rating details",
    "wishpriority": "Wish priority",
    "purchaseprice": "Purchase price",
    "purchaseplace": "Purchase place",
    "purchaseplacetype": "Purchase place type",
    "purchaseplacewebsite": "Purchase website",
    "receivedasgift": "Received as gift",
    "giftfrom": "Gift from",
}
# These belong to the program and say nothing about the movie.
_PROGRAM = {"profiletimestamp", "locks", "exclusions", "lastedited", "ratingvariant"}
_PERSON = {"firstname", "middlename", "lastname", "role", "credittype", "creditsubtype"}


def _children(node: ET.Element, name: str) -> list[ET.Element]:
    return [child for part in node if tag_of(part) == name for child in part]


def _part(node: ET.Element, name: str) -> str:
    """Read a value that is an attribute in version 3 and an element in version 2."""
    found = next((text for key, text in node.items() if key.casefold() == name), "")
    return found.strip() or text_of(node, name)


def _name(node: ET.Element) -> str:
    return " ".join(filter(None, (_part(node, k) for k in ("firstname", "middlename", "lastname"))))


def _words(name: str) -> str:
    """Turn FeatureSceneAccess into Scene access."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", re.sub("^(?:Feature|Format)", "", name))
    return text.capitalize()


def _people(entry: Entry, node: ET.Element) -> None:
    cast, sections = [], []
    details = 0
    for item in _children(node, "actors"):
        if tag_of(item) == "divider":
            if _part(item, "type").casefold() != "enddiv" and (text := _part(item, "caption")):
                sections.append(text)
            continue
        cast.append(person(_name(item), _part(item, "role")))
        details += _other_details(item)
    entry.text("actors", names(cast))
    entry.keep("Cast sections", names(sections))
    crew: dict[str, list[str]] = {}
    for item in _children(node, "credits"):
        if tag_of(item) == "divider":
            continue
        kind = _part(item, "credittype") or "Credits"
        field = _CREDITS.get(kind.casefold(), "")
        subtype = _part(item, "creditsubtype")
        if kind.casefold() == "music":
            field = "composer"
        shown = _name(item) if field else person(_name(item), subtype)
        crew.setdefault(field or kind, []).append(shown)
        details += _other_details(item)
    for field, found in crew.items():
        if field in {"director", "writer", "producer", "composer"}:
            entry.text(field, names(found))
        else:
            entry.keep(field, names(found))
    if details:
        entry.keeper.left_out["Birth years, credited names and similar details of people"] += (
            details
        )


def _other_details(item: ET.Element) -> int:
    values = {key.casefold(): value for key, value in item.items()}
    values |= {tag_of(child): child.text or "" for child in item}
    return sum(
        value.strip().casefold() not in {"", "0", "false"}
        for key, value in values.items()
        if key not in _PERSON
    )


def _tracks(entry: Entry, node: ET.Element) -> None:
    languages, formats = [], []
    for track in _children(node, "audio"):
        languages.append(_part(track, "audiocontent") or _part(track, "audiolanguage"))
        kind = _part(track, "audioformat") or _part(track, "audiocompression")
        channels = _part(track, "audiochannels")
        formats.append(kind if channels in kind else f"{kind} {channels}".strip())
    entry.text("languages", names(languages))
    entry.text("audio_format", names(formats))
    entry.text("subtitles", names(item.text or "" for item in _children(node, "subtitles")))


def _format(entry: Entry, node: ET.Element) -> None:
    marks = []
    for item in _children(node, "format"):
        tag, text = tag_of(item), (item.text or "").strip()
        if tag == "formatvideostandard":
            entry.text("video_format", text)
        elif tag == "formataspectratio":
            entry.keep("Aspect ratio", text)
        elif len(item):
            marks += [_words(part.tag) for part in item if _is_yes(part)]
        elif _is_yes(item):
            marks.append(_words(item.tag))
        elif text.casefold() not in {"", "false", "0"}:
            entry.keep(_words(item.tag), text)
    entry.keep("Format", names(marks))
    features = []
    for item in _children(node, "features"):
        if _is_yes(item):
            features.append(_words(item.tag))
        elif (item.text or "").strip().casefold() not in {"", "false"}:
            features.append((item.text or "").strip())
    entry.keep("Features", names(features))


def _is_yes(node: ET.Element) -> bool:
    return (node.text or "").strip().casefold() == "true"


def _dates(entry: Entry, node: ET.Element) -> None:
    for item in _children(node, "purchaseinfo"):
        tag = tag_of(item)
        if tag == "purchasedate":
            entry.date("date", "Purchase date", item.text or "")
        elif tag == "receivedasgift":
            entry.flag(_LABELS[tag], item.text or "")
        elif tag == "giftfrom":
            entry.keep(_LABELS[tag], _name(item) or (item.text or ""))
        elif tag == "purchaseprice":
            _price(entry, _LABELS[tag], item)
        else:
            entry.keep(_LABELS.get(tag, item.tag), flat_text(item))
    watched = []
    for event in _children(node, "events"):
        kind, when = _part(event, "eventtype"), _part(event, "timestamp")
        user = next((_name(part) for part in event if tag_of(part) == "user"), "")
        line = " · ".join(filter(None, (when.replace("T", " "), kind, user, _part(event, "note"))))
        entry.keep("Events", line)
        if kind.casefold() == "watched" and (day := iso_date(when)):
            watched.append(day)
    if watched:
        entry.text("date_watched", max(watched))
    for loan in (part for part in node if tag_of(part) == "loaninfo"):
        users = [part for part in loan if tag_of(part) == "user"]
        borrower = next((_name(part) or (part.text or "").strip() for part in users), "")
        if text_of(loan, "Loaned").casefold() == "true":
            entry.text("borrower", borrower or "?")
            if not no_date(due := text_of(loan, "Due")):
                entry.keep("Loan due", due)


def _price(entry: Entry, label: str, node: ET.Element) -> None:
    shown = _part(node, "formattedvalue") or (node.text or "").strip()
    currency = _part(node, "denominationtype")
    if shown.strip("$€£ ").replace(",", ".") not in {"", "0", "0.00"}:
        entry.keep(label, shown if currency in shown else f"{shown} {currency}")


def _review(entry: Entry, node: ET.Element) -> None:
    for item in (part for part in node if tag_of(part) == "review"):
        for name, text in item.items():
            if name.casefold() == "film":
                entry.rating("user_rating", "Film review", text)
            elif text.strip() not in {"", "0"}:
                entry.keep(f"{name} review", text)


def _discs(entry: Entry, node: ET.Element) -> None:
    discs = _children(node, "discs")
    if discs:
        entry.values["media_count"] = len(discs)
    lines = []
    for index, disc in enumerate(discs, 1):
        keys = ("descriptionsidea", "descriptionsideb", "labelsidea", "labelsideb")
        parts = [_part(disc, key) for key in (*keys, "location", "slot")]
        if text := " · ".join(filter(None, parts)):
            lines.append(f"{index}: {text}")
    if lines:
        entry.keep("Discs", "\n".join(lines))


def _read(entry: Entry, node: ET.Element, titles: dict[str, str]) -> Movie:
    get = lambda name: text_of(node, name)  # noqa: E731
    entry.text("title", get("Title"))
    entry.text("original_title", get("OriginalTitle"))
    entry.year(get("ProductionYear"), "Production year")
    entry.length(get("RunningTime"), "Running time")
    entry.text("description", get("Overview"))
    entry.text("comments", get("Notes"))
    entry.text("media_label", get("UPC"))
    countries = [get(name) for name in ("CountryOfOrigin", "CountryOfOrigin2", "CountryOfOrigin3")]
    entry.text("country", names(countries))
    entry.text("category", names(item.text or "" for item in _children(node, "genres")))
    if not is_blank(get("Rating")):
        entry.text("certification", get("Rating"))
        entry.keep("Rating system", get("RatingSystem"))
    marks = [item for item in _children(node, "mediatypes") if _is_yes(item)]
    entry.text("media_type", names(_MEDIA.get(tag_of(item), item.tag) for item in marks))
    for item in _children(node, "mediatypes"):
        if item not in marks and (item.text or "").strip().casefold() not in {"", "false"}:
            entry.text("media_type", item.text or "")  # A type that the owner added.
    # The number of the collection can be missing or repeated. The review handles both.
    number = get("CollectionNumber")
    if number.isascii() and number.isdecimal() and 0 < int(number[:10]) < 2**31:
        entry.values["number"] = int(number)
    elif number not in {"", "0"}:
        entry.keep("Collection number", number)
    for name, label in (("Regions", "Region"), ("Studios", "Studio")):
        entry.keep(label, names(item.text or "" for item in _children(node, name.casefold())))
    entry.keep("Media company", names(i.text or "" for i in _children(node, "mediacompanies")))
    entry.keep(
        "Tags",
        names(_part(i, "fullyqualifiedname") or _part(i, "name") for i in _children(node, "tags")),
    )
    for price in (part for part in node if tag_of(part) == "srp"):
        _price(entry, "List price", price)
    for links in _children(node, "mylinks"):
        for link in links:
            entry.keep("Links", flat_text(link))
    _tracks(entry, node)
    _people(entry, node)
    _format(entry, node)
    _dates(entry, node)
    _review(entry, node)
    _discs(entry, node)
    for box in (part for part in node if tag_of(part) == "boxset"):
        parent = text_of(box, "Parent")
        entry.keep("Part of box set", titles.get(parent, parent))
        contents = [(item.text or "").strip() for item in _children(box, "contents")]
        entry.keep("Box set contents", names(titles.get(item, item) for item in contents))
    for part in node:
        tag = tag_of(part)
        if tag in _PROGRAM:
            if tag != "profiletimestamp" and flat_text(part):
                entry.keeper.left_out[part.tag] += 1
        elif tag not in _USED:
            text = flat_text(part)
            if tag == "released" and no_date(text) or tag == "wishpriority" and text == "0":
                continue
            entry.flag(_LABELS.get(tag, _words(part.tag)), text)
    key = get("ID")
    entry.keep("DVD Profiler ID", key)
    entry.text("picture", entry.near(f"{key}f", f"Images/{key}f") if key else "")
    if key and (back := entry.near(f"{key}b", f"Images/{key}b")):
        entry.extra("Back cover", picture_path=back)
    return entry.movie()


def read_dvdprofiler(document: XmlDocument, source: Path | None) -> list[Movie]:
    root = document.roots[0]
    nodes = [root] if tag_of(root) == "dvd" else [n for n in root if tag_of(n) == "dvd"]
    keeper = document.keeper
    for node in root if tag_of(root) != "dvd" else ():
        if tag_of(node) != "dvd":
            keeper.left_out[str(node.tag)] += 1
    titles = {text_of(node, "ID"): text_of(node, "Title") for node in nodes if text_of(node, "ID")}
    movies = [_read(Entry(keeper, source), node, titles) for node in nodes]
    if any("Box set contents" in movie.extras for movie in movies):
        keeper.more.append(
            note("The file has box sets. Each box and each movie in it becomes a movie.")
        )
    return movies
