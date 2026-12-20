"""Local discovery and verified working copies for returning AMC collectors."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .catalog import Catalog
from .custom_fields import custom_field_definitions
from .portable import _digest, _pack_extra_pictures, pack_archive, restore_archive
from .preferences import GuiPreferences, save_preferences
from .presentation import linked_picture_path
from .storage import load
from .supplementary import supplementary_rows
from .write_guard import Revision, revision


def common_folders() -> tuple[Path, ...]:
    documents = Path.home() / "Documents"
    roots = [documents / "Catalogs", documents / "Ant Movie Catalog", documents]
    for key in ("PROGRAMDATA", "APPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        if value := os.environ.get(key):
            roots.append(Path(value) / "Ant Movie Catalog")
    return tuple(dict.fromkeys(roots))


def discover(roots: tuple[Path, ...]) -> tuple[list[Path], list[Path]]:
    """Inspect only immediate entries in the specified locations."""
    catalogs: set[Path] = set()
    installations: set[Path] = set()
    for folder in roots:
        try:
            if folder.is_symlink() or not folder.is_dir():
                continue
            for path in folder.iterdir():
                if path.is_symlink() or not path.is_file():
                    continue
                if path.suffix.lower() == ".amc":
                    catalogs.add(path)
                if path.name.lower() in {"moviecatalog.exe", "prefs.xml", "default.xml"}:
                    installations.add(folder)
        except OSError:
            continue
    return sorted(catalogs), sorted(installations)


def display_preferences(path: Path) -> GuiPreferences:
    """Map original programsettings.pas Main attributes, ignoring paths and history."""
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("Settings file is too large.")
    try:
        root = fromstring(raw)
    except (ElementTree.ParseError, DefusedXmlException) as exc:
        raise ValueError("Invalid AMC preferences.") from exc
    main = root if root.tag == "Main" else root.find(".//Main")
    if main is None or not set(main.attrib).intersection(
        {"WindowWidth", "WindowHeight", "Statusbar", "DisplayHTML", "DisplayThumbnails", "GridMode"}
    ):
        raise ValueError("No compatible AMC display settings found.")

    def flag(name: str, default: bool = False) -> bool:
        return main.get(name, str(default)).casefold() in {"true", "1", "yes"}

    layout = next(
        (
            label
            for key, label in (
                ("DisplayThumbnails", "Thumbnails"),
                ("DisplayHTML", "HTML"),
                ("GridMode", "Table"),
            )
            if flag(key)
        ),
        "Details",
    )
    return GuiPreferences(
        window_width=max(760, min(8192, int(main.get("WindowWidth", "1100")))),
        window_height=max(480, min(8192, int(main.get("WindowHeight", "720")))),
        layout=layout,
        show_status_bar=flag("Statusbar", True),
    )


@dataclass(frozen=True)
class Preview:
    source: Path
    files: tuple[tuple[Path, Revision], ...]
    resources: tuple[Path, ...]
    workspace: GuiPreferences | None
    numbers: tuple[int, ...]
    fingerprint: str
    problems: tuple[str, ...]
    summary: str


def _fingerprint(catalog: Catalog, source: Path) -> str:
    """Compare local loads including artwork bytes despite relocated picture links."""
    hashes: dict[Path, str] = {}

    def image_digest(link: str) -> str:
        path = linked_picture_path(link, source)
        if path is None or not path.is_file():
            raise ValueError(f"Missing linked image: {link}")
        if path not in hashes:
            hashes[path] = _digest(path)
        return hashes[path]

    digest = hashlib.sha256(json.dumps(catalog.metadata, sort_keys=True).encode())
    for movie in catalog:
        if movie.extras.get("native_picture_base64"):
            movie.picture = ""
        elif movie.picture:
            movie.picture = image_digest(movie.picture)
        _pack_extra_pictures(movie, image_digest)
        digest.update(json.dumps(movie.to_dict(), sort_keys=True).encode())
    return digest.hexdigest()


def preview(source: Path, data: Path | None = None) -> Preview:
    source = source.resolve(strict=True)
    if source.suffix.lower() not in {".amc", ".xml", ".json", ".csv"} or not source.is_file():
        raise ValueError("Choose an AMC, XML, JSON or CSV catalog.")
    files = {source: revision(source)}
    catalog = load(source)
    problems: list[str] = []
    linked = 0

    def picture(link: str) -> str:
        nonlocal linked
        path = linked_picture_path(link, source)
        if not path or not path.is_file():
            problems.append(f"Missing picture for movie {movie.number}: {link}")
        elif path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}:
            problems.append(f"Unsupported picture for movie {movie.number}: {link}")
        else:
            files[path] = revision(path)
            linked += 1
        return link

    for movie in catalog:
        if movie.picture and not movie.extras.get("native_picture_base64"):
            picture(movie.picture)
        _pack_extra_pictures(movie, picture)
    resources: list[Path] = []
    workspace = None
    if data is not None:
        if not data.is_dir():
            raise ValueError("Choose the original AMC data folder.")
        for name, extensions in (
            ("Scripts", {".ifs", ".pas"}),
            ("Templates", {".htm", ".html", ".tpl"}),
        ):
            folder = data / name
            if folder.is_dir() and not folder.is_symlink():
                for path in sorted(folder.iterdir()):
                    if (
                        path.suffix.lower() in extensions
                        and not path.is_symlink()
                        and path.is_file()
                    ):
                        resources.append(path)
                        files[path] = revision(path)
        prefs = data / "prefs.xml"
        if not prefs.is_symlink() and prefs.is_file():
            files[prefs] = revision(prefs)
            workspace = display_preferences(prefs)
    numbers = tuple(m.number for m in catalog)
    summary = (
        f"{source.name}\nMovies {len(catalog)} · On loan {sum(bool(m.borrower) for m in catalog)} · "
        f"Extras {sum(len(supplementary_rows(m)) for m in catalog)}\n"
        f"Custom fields {len(custom_field_definitions(catalog.metadata))} · Linked pictures {linked} · "
        f"Embedded posters {sum(bool(m.extras.get('native_picture_base64')) for m in catalog)}\n"
        f"{len(resources)} scripts, units and templates for manual review. "
        + (f"Optional workspace ({workspace.layout})." if workspace else "No settings imported.")
        + "\n\nThe working copy uses JSON. Linked pictures are copied and renamed. "
        "Media files stay in place. Native AMC uses Windows-1252. Review text and images before switching."
    )
    fingerprint = "" if problems else _fingerprint(catalog, source)
    return Preview(
        source,
        tuple(files.items()),
        tuple(resources),
        workspace,
        numbers,
        fingerprint,
        tuple(problems),
        summary,
    )


def migrate(plan: Preview, destination: Path) -> Path:
    """Stage a separate package and publish it only after reopening and comparing."""
    if plan.problems:
        raise ValueError("Resolve picture problems before migration.")

    def check_inputs() -> None:
        if any(stamp is None or revision(path) != stamp for path, stamp in plan.files):
            raise ValueError("Source files changed. Preview the migration again.")
        if destination.exists() or destination.is_symlink():
            raise ValueError("Choose a new folder. Existing folders are never merged.")

    check_inputs()
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "migration"
        stage.mkdir()
        archive = stage / "original-copy.zip"
        pack_archive(plan.source, archive)
        working = restore_archive(archive, stage / "Collection")
        restored = load(working)
        if tuple(m.number for m in restored) != plan.numbers:
            raise ValueError("Movie numbers changed during migration.")
        if _fingerprint(restored, working) != plan.fingerprint:
            raise ValueError("Restored metadata, movies or artwork differ from the preview.")
        for file in plan.resources:
            target = stage / "Review" / file.parent.name / file.name
            target.parent.mkdir(parents=True, exist_ok=True)
            with file.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        if plan.workspace:
            save_preferences(plan.workspace, stage / "AMC.workspace")
        hashes = {}
        for file in sorted(stage.rglob("*")):
            if file.is_file():
                hashes[file.relative_to(stage).as_posix()] = _digest(file)
        report = {
            "source_name": plan.source.name,
            "summary": plan.summary,
            "verified_movie_numbers": plan.numbers,
            "verified_content_sha256": plan.fingerprint,
            "sha256": hashes,
            "recovery": "Close the copy and reopen the untouched source in its original application. "
            "Restore original-copy.zip to a new folder to reset the JSON collection. "
            "Keep Review and AMC.workspace separately if present.",
        }
        (stage / "migration.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        check_inputs()
        stage.rename(destination)
    return destination / "Collection" / "catalog.json"
