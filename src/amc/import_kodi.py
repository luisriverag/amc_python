"""Read NFO files and the single-file library export of Kodi and similar media centers."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .import_notes import note
from .import_values import iso_date, names, no_date, person, rating
from .import_xml import (
    Entry,
    XmlDocument,
    flat_text,
    is_web_address,
    tag_of,
    text_of,
)
from .media_tracks import channel_text, language_name
from .model import Movie

_MOVIES = {"movie", "tvshow", "episodedetails"}
KODI_ROOTS = _MOVIES | {"videodb", "musicvideo", "set"}
_TEXTS = {"title": "title", "originaltitle": "original_title", "plot": "description"}
_LISTS = {
    "genre": "category",
    "country": "country",
    "director": "director",
    "credits": "writer",
    "writer": "writer",
    "producer": "producer",
    "composer": "composer",
}
_LABELS = {
    "sorttitle": "Sort title",
    "outline": "Outline",
    "tagline": "Tagline",
    "studio": "Studio",
    "tag": "Tags",
    "style": "Style",
    "premiered": "Release date",
    "releasedate": "Release date",
    "aired": "First aired",
    "showtitle": "Series",
    "season": "Season",
    "episode": "Episode",
    "status": "Status",
    "edition": "Edition",
    "trailer": "Trailer",
    "top250": "Top 250",
    "votes": "Votes",
    "playcount": "Times played",
    "uniqueid": "Identifiers",
    "id": "Identifiers",
    "imdbid": "Identifiers",
    "tmdbid": "Identifiers",
    "namedseason": "Seasons",
}
# Places and marks inside Kodi itself.
_PROGRAM = {"resume", "epbookmark", "userrating", "watched", "displayseason", "displayepisode"}
_PROGRAM |= {"path", "basepath", "fileorfolder", "code", "episodeguide", "generator", "lockdata"}


def _groups(node: ET.Element) -> dict[str, list[ET.Element]]:
    found: dict[str, list[ET.Element]] = {}
    for child in node:
        found.setdefault(tag_of(child), []).append(child)
    return found


def _list(nodes: list[ET.Element]) -> str:
    """Older versions wrote one element with slashes in place of several elements."""
    return names(part for node in nodes for part in re.split(r" / ", node.text or ""))


def _ratings(entry: Entry, groups: dict[str, list[ET.Element]]) -> None:
    found = []
    for item in (part for node in groups.pop("ratings", []) for part in node):
        text, best = text_of(item, "value"), _best(item)
        found.append((item.get("default", "").casefold() == "true", item, text, best))
    found.sort(key=lambda value: not value[0])
    for index, (_, item, text, best) in enumerate(found):
        name = item.get("name", "") or "Rating"
        if index == 0:
            entry.rating("rating", "Rating", text, best)
        elif rating(text, best) != 0:
            entry.keep("Other ratings", f"{name}: {text}/{best:g}")
        entry.flag("Votes", text_of(item, "votes"))
    for item in groups.pop("rating", []):
        if found:
            continue  # The same rating in the older form.
        entry.rating("rating", "Rating", item.text or "", _best(item))
    for item in groups.get("userrating", []):
        entry.rating("user_rating", "User rating", item.text or "")
    for item in groups.pop("criticrating", []):
        entry.keep("Critic rating", item.text or "")


def _best(item: ET.Element) -> float:
    text = item.get("max", "10")
    return int(text) if text.isascii() and text.isdecimal() and 0 < int(text[:5]) else 10


def _streams(entry: Entry, nodes: list[ET.Element]) -> None:
    streams: list[ET.Element] = []
    for node in nodes:
        streams += [
            part for details in node if tag_of(details) == "streamdetails" for part in details
        ]
    languages, formats, subtitles = [], [], []
    for item in streams:
        tag = tag_of(item)
        if tag == "video":
            entry.text("video_format", text_of(item, "codec"))
            width, height = text_of(item, "width"), text_of(item, "height")
            if width.strip("0") and height.strip("0"):
                entry.text("resolution", f"{width}x{height}")
            seconds = text_of(item, "durationinseconds")
            if seconds.isascii() and seconds.isdecimal() and int(seconds[:9]):
                # A length that Kodi measured is better than the one of a website.
                entry.values["length"] = max(1, round(int(seconds[:9]) / 60))
            entry.keep("Aspect ratio", text_of(item, "aspect"))
            entry.keep("3D", text_of(item, "stereomode"))
        elif tag == "audio":
            languages.append(language_name(text_of(item, "language")))
            channels = text_of(item, "channels")
            count = int(channels[:3]) if channels.isascii() and channels.isdecimal() else 0
            formats.append(" ".join(filter(None, (text_of(item, "codec"), channel_text(count)))))
        elif tag == "subtitle":
            subtitles.append(language_name(text_of(item, "language")))
    entry.text("languages", names(languages))
    entry.text("audio_format", names(formats))
    entry.text("subtitles", names(subtitles))


def _pictures(entry: Entry, groups: dict[str, list[ET.Element]], stem: str) -> None:
    art = {tag_of(part): (part.text or "").strip() for n in groups.pop("art", []) for part in n}
    title, year = entry.values.get("title", ""), entry.values.get("year", "")
    usual = (f"{stem}-poster", "poster", stem, "folder") if stem else ()
    entry.text("picture", entry.near(*usual, f"movies/{title}_{year}-poster"))
    addresses = [art.pop("poster", "")]
    for thumb in groups.pop("thumb", []):
        kind = thumb.get("aspect", "poster")
        if kind in {"", "poster", "thumb"}:
            addresses.append((thumb.text or "").strip())
    for link in filter(None, addresses):
        if is_web_address(link):
            if "Picture address" not in entry.extras:
                entry.picture(link)
        else:
            entry.text("picture", link)
    if fanart := art.pop("fanart", ""):
        entry.keep("Background picture", fanart)
    groups.pop("fanart", None)


def _read(entry: Entry, node: ET.Element, stem: str) -> Movie:
    groups = _groups(node)
    kind = tag_of(node)
    if kind != "movie":
        entry.keep("Kind", "TV series" if kind == "tvshow" else "TV episode")
    for tag, field in _TEXTS.items():
        for item in groups.pop(tag, []):
            text = item.text or ""
            entry.text(field, text if tag == "plot" else " ".join(text.split()))
    if not entry.values.get("description"):
        for tag in ("outline", "biography"):
            for item in groups.pop(tag, []):
                entry.text("description", item.text or "")
    for tag, field in _LISTS.items():
        if tag in groups:
            entry.text(field, names([str(entry.values.get(field, "")), _list(groups.pop(tag))]))
    dates = {tag: groups.get(tag, [None])[0] for tag in ("premiered", "releasedate", "aired")}
    for item in groups.pop("year", []):
        entry.year(item.text or "")
    for tag, first in dates.items():
        text = "" if first is None else (first.text or "").strip()
        if no_date(text):
            groups.pop(tag, None)
        elif day := iso_date(text):
            entry.year(day)
    for item in groups.pop("runtime", []):
        entry.length(item.text or "", "Runtime")
    _streams(entry, groups.pop("fileinfo", []))
    _ratings(entry, groups)
    for item in groups.pop("mpaa", []) + groups.pop("certification", []):
        entry.text("certification", re.sub(r"^Rated (?=\S)", "", (item.text or "").strip()))
    cast = [
        person(text_of(item, "name"), text_of(item, "role")) for item in groups.pop("actor", [])
    ]
    entry.text("actors", names(cast))
    for tag, name, label in (
        ("lastplayed", "date_watched", "Last played"),
        ("dateadded", "date", "Date added"),
    ):
        for item in groups.pop(tag, []):
            entry.date(name, label, item.text or "")
    for item in groups.get("watched", []):
        if not entry.values.get("date_watched") and "playcount" not in groups:
            entry.flag("Seen", item.text or "")
    for item in groups.pop("filenameandpath", []):
        entry.text("file_path", item.text or "")
    for item in groups.pop("set", []):
        entry.keep("Set", text_of(item, "name") or (item.text or ""))
        entry.keep("Set description", text_of(item, "overview"))
    _identifiers(entry, groups)
    _pictures(entry, groups, stem)
    for tag, nodes in groups.items():
        if tag in _PROGRAM or not tag:
            continue
        label = _LABELS.get(tag, tag.capitalize())
        text = _list(nodes) if all(not len(n) and not n.attrib for n in nodes) else ""
        for item in nodes if not text else ():
            entry.keep(label, flat_text(item))
        if text not in {"0", "-1", "false"}:
            entry.keep(label, text)
    return entry.movie()


def _identifiers(entry: Entry, groups: dict[str, list[ET.Element]]) -> None:
    found: dict[str, None] = {}
    imdb = ""
    for tag in ("uniqueid", "id", "imdbid", "tmdbid"):
        for item in groups.pop(tag, []):
            text = (item.text or "").strip()
            if not text or text == "-1":
                continue
            kind = item.get("type") or tag.removesuffix("id")
            if re.fullmatch(r"tt\d{5,10}", text):
                kind, imdb = "imdb", imdb or text
            if not any(name.endswith(f" {text}") for name in found):
                found[f"{kind} {text}".strip()] = None
    if imdb:
        entry.text("url", f"https://www.imdb.com/title/{imdb}/")
    entry.keep("Identifiers", ", ".join(found))


def read_kodi(document: XmlDocument, source: Path | None) -> list[Movie]:
    keeper = document.keeper
    nodes: list[ET.Element] = []
    whole_library = False
    for root in document.roots:
        inside = tag_of(root) == "videodb"
        whole_library |= inside
        for node in root if inside else (root,):
            if tag_of(node) not in _MOVIES:
                if tag_of(node) not in {"version", "paths"}:
                    keeper.left_out[str(node.tag)] += 1
                continue
            nodes.append(node)
            # The export puts the episodes inside their series.
            nodes += [part for part in node if tag_of(part) == "episodedetails"]
    for node in nodes:
        for part in [part for part in node if tag_of(part) == "episodedetails"]:
            node.remove(part)
    single = len(nodes) == 1 and not whole_library
    stem = source.stem if source and single else ""
    movies = [_read(Entry(keeper, source), node, stem) for node in nodes]
    if document.tail and movies:
        if single and is_web_address(document.tail) and not movies[0].url:
            movies[0].url = document.tail.split()[0]
        else:
            keeper.keep(movies[-1].extras, "Text after the data", document.tail)
    if episodes := sum(tag_of(node) == "episodedetails" for node in nodes):
        keeper.more.append(
            note("Each TV episode becomes a movie. Episodes: {count}", count=episodes)
        )
    return movies
