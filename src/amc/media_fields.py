"""Fill custom fields from the media files that new movies come from."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from pathlib import Path

from .custom_fields import editable_custom_fields, with_custom_values
from .field_options import MEDIA_PROPERTIES, convert_value
from .model import Movie

# A regular expression of text to remove, or a function that cleans a name.
TitleFilter = str | Callable[[str], str] | None
_NAMES = {name.casefold(): name for name in MEDIA_PROPERTIES}


def _filtered(name: str, pattern: TitleFilter) -> str:
    if pattern is None:
        return name
    if not isinstance(pattern, str):
        return pattern(name)
    return " ".join(re.sub(pattern, " ", name).split()).strip(" ._-")


def media_properties(movie: Movie, title_filter: TitleFilter = None) -> dict[str, str]:
    """Return what an imported movie says about its files, by the original's property names.

    The first file gives the names. A property that the import did not find is blank.
    Volume labels are never known.
    """
    stored = movie.extras.get("media_path")
    if not isinstance(stored, str) or not stored:
        return {}
    path = Path(stored)
    listed = movie.extras.get("media_parts")
    parts = [Path(str(part)) for part in listed] if isinstance(listed, list) else [path]
    folder = str(path.parent)
    separator = "\\" if "\\" in folder and "/" not in folder else "/"
    sizes = []
    if movie.file_size is not None:
        sizes = [str(movie.file_size)]
        if len(parts) > 1:
            sizes = [str(part.stat().st_size) for part in parts]
    size = re.fullmatch(r"(\d+)\s*[xX×]\s*(\d+)", movie.resolution.strip())
    extension = path.suffix.lower()
    values: dict[str, object] = {
        "Path": folder if folder.endswith(separator) else folder + separator,
        "PathName": path.with_suffix(""),
        "PathNameExt": path,
        "Name": path.stem,
        "NameFiltered": _filtered(path.stem, title_filter),
        "NameExt": path.name,
        "Folder": path.parent.name,
        "FolderFiltered": _filtered(path.parent.name, title_filter),
        "Ext": extension,
        "ExtWithoutDot": extension.removeprefix("."),
        "SizeStr": "+".join(sizes),
        "Size": movie.file_size,
        "Disks": len(parts),
        "Picture": movie.picture,
        "Length": movie.length,
        "Resolution": movie.resolution,
        "ResWidth": size[1] if size else None,
        "ResHeight": size[2] if size else None,
        "Framerate": None if movie.framerate is None else f"{movie.framerate:.3f}",
        "VideoCodec": movie.video_format,
        "VideoBitrate": movie.video_bitrate,
        "AudioCodec": movie.extras.get("media_audio_codec") or movie.audio_format,
        "AudioChannels": movie.extras.get("media_audio_channels"),
        "AudioCodecAndChannels": movie.audio_format,
        "AudioBitrate": movie.audio_bitrate,
        "Languages": movie.languages,
        "Subtitles": movie.subtitles,
    }
    return {name: "" if value is None else str(value) for name, value in values.items()}


def fill_media_fields(
    movies: Iterable[Movie], metadata: dict[str, object], title_filter: TitleFilter = None
) -> list[Movie]:
    """Fill the custom fields that take a file property. Text that does not fit stays out."""
    movies = list(movies)
    mapped = [
        (field, name)
        for field in editable_custom_fields(Movie(), metadata)
        if (name := _NAMES.get(field.options.media_info.casefold()))
    ]
    if not mapped:
        return movies
    result = []
    for movie in movies:
        values = media_properties(movie, title_filter)
        changes = {
            field.tag: value
            for field, name in mapped
            if (value := convert_value(values.get(name, ""), field.kind))
        }
        result.append(with_custom_values(movie, metadata, changes))
    return result
