"""Plan and apply media-library changes without guessing ambiguous links."""

from __future__ import annotations

import base64
import hashlib
import io
import os
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from threading import Event

from PIL import Image, ImageOps

from .catalog import Catalog
from .media import DEFAULT_MEDIA_EXTENSIONS, MAX_MEDIA_FILES, movie_from_media
from .model import Movie
from .presentation import poster_source
from .write_guard import Revision, revision


@dataclass(frozen=True)
class Link:
    action: str
    path: Path
    number: int
    version: Revision
    movie: Movie | None = None
    part: int | None = None


def _media_sources(movie: Movie) -> Iterator[tuple[int | None, str]]:
    """The first part of a merged movie also supplies its primary link."""
    primary = movie.file_path or movie.extras.get("media_path")
    parts = movie.extras.get("media_parts")
    if isinstance(parts, list) and parts:
        for index, value in enumerate(parts):
            path = primary if index == 0 and primary else value
            if isinstance(path, str) and path:
                yield index, path
    elif isinstance(primary, str) and primary:
        yield None, primary


def media_scan(
    catalog: Catalog,
    base: Path,
    root: Path,
    old: str,
    cancel: Event,
    progress: Callable[[int], None],
    probe: str | None = None,
    *,
    allowed_root: Path | None = None,
    checkpoint: Callable[[], None] | None = None,
    detail: Callable[[int, int, str, str], None] | None = None,
) -> list[Link]:
    root = root.resolve(strict=True)
    if allowed_root is not None and not root.is_relative_to(allowed_root):
        raise ValueError("Choose a folder inside the media folder.")
    names: dict[str, list[Path]] = defaultdict(list)
    sizes: dict[int, list[Path]] = defaultdict(list)
    paths: set[Path] = set()
    for path in root.rglob("*"):
        if checkpoint:
            checkpoint()
        if cancel.is_set():
            return []
        if (
            path.suffix[1:].lower() not in DEFAULT_MEDIA_EXTENSIONS
            or path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(root)
        ):
            continue
        paths.add(path)
        if len(paths) > MAX_MEDIA_FILES:
            raise ValueError("Too many media files. Select a smaller folder.")
        names[path.name.casefold()].append(path)
        sizes[path.stat().st_size].append(path)
        if detail:
            detail(len(paths), 0, path.name, "discover")
        if len(paths) % 100 == 0:
            progress(len(paths))
    claimed: set[Path] = set()
    missing = []
    for index, movie in enumerate(catalog):
        if detail:
            detail(index, len(catalog), movie.display_title(), "catalog")
        if cancel.is_set():
            return []
        for part, raw in _media_sources(movie):
            if checkpoint:
                checkpoint()
            current = base.parent / Path(raw.replace(chr(92), "/"))
            if allowed_root is not None:
                # The web editor must not stat arbitrary paths stored in the catalog.
                local = Path(os.path.abspath(current))
                try:
                    valid = (
                        local.is_relative_to(allowed_root)
                        and local.resolve().is_relative_to(allowed_root)
                        and local.is_file()
                    )
                except (OSError, RuntimeError, ValueError):
                    valid = False
                if valid:
                    claimed.add(local.resolve())
                else:
                    missing.append((movie, part, raw))
            elif not raw.startswith(("//", "\\\\")) and current.is_file():
                claimed.add(current.resolve())
            else:
                missing.append((movie, part, raw))
    possible: list[list[Path]] = []
    owners: dict[Path, int] = defaultdict(int)
    for index, (m, part, raw) in enumerate(missing):
        if detail:
            detail(index, len(missing), m.display_title(), "links")
        if checkpoint:
            checkpoint()
        if cancel.is_set():
            return []
        matches = []
        if old.strip():
            source = PureWindowsPath(raw)
            if source.is_relative_to(PureWindowsPath(old)):
                suffix = source.relative_to(PureWindowsPath(old))
                mapped = root.joinpath(*suffix.parts)
                if mapped in paths:
                    matches = [mapped]
        if not matches:
            matches = names.get(PureWindowsPath(raw).name.casefold(), [])
        matches = [p for p in matches if p not in claimed]
        # A merged movie stores the sum, never an individual disc's size.
        if not matches and part is None and m.file_size:
            matches = sizes.get(m.file_size, [])
        matches = [p for p in matches if p not in claimed]
        possible.append(matches)
        for match in matches:
            owners[match] += 1
    result = []
    for (m, part, raw), candidates in zip(missing, possible, strict=True):
        if checkpoint:
            checkpoint()
        if cancel.is_set():
            return []
        if not candidates:
            result.append(Link("Missing", Path(raw), m.number, None, part=part))
        for match in candidates:
            if checkpoint:
                checkpoint()
            action = "Ambiguous"
            if len(candidates) == 1 and owners[match] == 1:
                action = (
                    "Relink"
                    if match.name.casefold() == PureWindowsPath(raw).name.casefold()
                    else "Same size"
                )
            result.append(Link(action, match, m.number, revision(match), part=part))
    additions = sorted(paths - claimed - owners.keys())
    for i, path in enumerate(additions, 1):
        if detail:
            detail(i - 1, len(additions), path.name, "files")
        if cancel.is_set():
            return []
        entry = (
            movie_from_media(path, media_root=root)
            if allowed_root is not None
            else movie_from_media(path)
        )
        entry.file_path = str(path)
        entry.extras.pop("media_path", None)
        if probe:
            entry = probe_tracks(entry, probe)
        result.append(Link("Add", path, 0, revision(path), entry))
        if i % 50 == 0:
            progress(i)
    progress(len(paths))
    return result


def apply_links(catalog: Catalog, links: list[Link]) -> None:
    additions = []
    existing = {m.number: m for m in catalog}
    for link in links:
        if (
            link.action not in ("Relink", "Same size", "Add")
            or link.version is None
            or revision(link.path) != link.version
        ):
            raise ValueError("Review fresh scan results before applying changes.")
        if link.movie is not None:
            additions.append(link.movie)
        else:
            movie = existing[link.number]
            if link.part is not None:
                parts = list(movie.extras["media_parts"])
                parts[link.part] = str(link.path)
                movie.extras["media_parts"] = parts
                if link.part != 0:
                    continue
            movie.file_path = str(link.path)
            if "media_path" in movie.extras:
                movie.extras["media_path"] = str(link.path)

    if additions:
        catalog.merge(additions, collision="renumber")


class ThumbnailCache:
    def __init__(self, capacity: int = 96) -> None:
        self.capacity = capacity
        self.tiles: OrderedDict[tuple, Image.Image] = OrderedDict()

    def get(self, movie: Movie, path: Path, width: int, height: int) -> Image.Image | None:
        try:
            source = poster_source(movie, path)
            if not source:
                return None
            kind, data = source
            key = (
                width,
                height,
                kind,
                hashlib.sha256(data.encode()).digest()
                if kind == "data"
                else (data, revision(Path(data))),
            )
            if key in self.tiles:
                self.tiles.move_to_end(key)
                return self.tiles[key]
            if kind == "data" and len(data) > 90_000_000:
                return None
            raw = io.BytesIO(base64.b64decode(data, validate=True)) if kind == "data" else data
            with Image.open(raw) as image:
                if image.width * image.height > 40_000_000:
                    return None
                image.thumbnail((width, height), Image.Resampling.LANCZOS)
                thumb = ImageOps.exif_transpose(image)
                thumb.thumbnail((width, height))
                tile = Image.new("RGB", (width, height), "#dce6ef")
                tile.paste(thumb, ((width - thumb.width) // 2, (height - thumb.height) // 2))
            self.tiles[key] = tile
            if len(self.tiles) > self.capacity:
                self.tiles.popitem(last=False)
            return tile
        except (ValueError, OSError, Image.DecompressionBombError):
            return None


def probe_tracks(movie: Movie, executable: str) -> Movie:
    """Optional local-only stream inspection for user-selected media."""
    import json
    import subprocess
    from dataclasses import replace

    path = Path(movie.file_path)
    if not path.is_file() or path.suffix[1:].lower() not in DEFAULT_MEDIA_EXTENSIONS:
        raise ValueError("Select a local video file.")
    try:
        result = subprocess.run(
            [
                executable,
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,color_transfer:stream_tags=language:format=duration",
                "-of",
                "json",
                str(path.resolve()),
            ],
            capture_output=True,
            timeout=12,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(
            f"Cannot inspect {path.name}. Check the file or disable FFprobe."
        ) from error
    info = json.loads(result.stdout)
    streams = info.get("streams", [])
    video: dict = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = [s for s in streams if s.get("codec_type") == "audio"]

    def languages(kind):
        return ", ".join(
            dict.fromkeys(
                s["tags"]["language"]
                for s in streams
                if s.get("codec_type") == kind and s.get("tags", {}).get("language")
            )
        )

    resolution = movie.resolution
    if video.get("width") and video.get("height"):
        resolution = f"{video['width']}x{video['height']}"
    transfer = {"smpte2084": " PQ", "arib-std-b67": " HLG"}.get(video.get("color_transfer", ""), "")
    duration = info.get("format", {}).get("duration")
    return replace(
        movie,
        resolution=resolution,
        video_format=video.get("codec_name", movie.video_format) + transfer,
        audio_format=", ".join(dict.fromkeys(s["codec_name"] for s in audio if s.get("codec_name")))
        or movie.audio_format,
        languages=languages("audio") or movie.languages,
        subtitles=languages("subtitle") or movie.subtitles,
        length=round(float(duration) / 60) if duration else movie.length,
    )


def write_nfo(movie: Movie, target: Path) -> None:
    from xml.etree import ElementTree as ET

    from .storage import _atomic_binary

    if target.suffix.casefold() != ".nfo":
        raise ValueError("Choose an NFO file.")
    root = ET.Element("movie")
    for tag, value in (
        ("title", movie.display_title()),
        ("originaltitle", movie.original_title),
        ("year", movie.year),
        ("plot", movie.description),
        ("director", movie.director),
        ("runtime", movie.length),
        ("rating", movie.rating),
    ):
        if value is not None and value != "":
            ET.SubElement(root, tag).text = str(value)
    for genre in movie.category.split(","):
        if genre.strip():
            ET.SubElement(root, "genre").text = genre.strip()
    with _atomic_binary(target) as stream:
        ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
