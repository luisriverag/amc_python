"""Portable working catalogs with verified, catalog-relative artwork."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections.abc import Callable
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

from defusedxml.ElementTree import fromstring

from .model import Movie
from .presentation import linked_picture_path
from .storage import _atomic_binary, load, save
from .translations import local
from .write_guard import revision

LIMIT = 4 * 1024**3
MEMBER = re.compile(
    r"catalog\.json|pictures/[0-9]+\.(?:jpg|jpeg|png|gif|bmp|webp)|templates/[0-9]+\.(?:html?|tpl)"
)
STAMP = re.compile(r"amc-[0-9]{8}T[0-9]{12}Z\.zip")


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            digest.update(chunk)
    return digest.hexdigest()


class MissingExtraPicture(ValueError):
    """An older packer may have omitted linked Extra artwork."""


def _unpack(source: Path, root: Path, recover_legacy_extras: bool = False) -> None:
    try:
        with zipfile.ZipFile(source) as archive:
            names = archive.namelist()
            if (
                len(names) != len(set(names))
                or "manifest.json" not in names
                or "catalog.json" not in names
                or sum(i.file_size for i in archive.infolist()) > LIMIT
                or archive.getinfo("manifest.json").file_size > 32 * 1024**2
            ):
                raise ValueError("Invalid or oversized migration archive")
            manifest = json.loads(archive.read("manifest.json"))
            if not isinstance(manifest, dict) or set(manifest) != set(names) - {"manifest.json"}:
                raise ValueError("Incomplete migration archive")
            for name, expected in manifest.items():
                if not MEMBER.fullmatch(name):
                    raise ValueError("Unexpected archive path")
                path = root / name
                path.parent.mkdir(exist_ok=True)
                with archive.open(name) as stream, path.open("xb") as target:
                    for chunk in iter(lambda: stream.read(1024**2), b""):
                        target.write(chunk)
                if _digest(path) != expected:
                    raise ValueError("Archive checksum mismatch")
            catalog = load(root / "catalog.json")

            def checked_picture(link: str) -> str:
                if (
                    not isinstance(link, str)
                    or not link.startswith("pictures/")
                    or link not in manifest
                ):
                    raise ValueError("Missing or external archived picture")
                return link

            missing: list[dict[str, int | str]] = []

            def extra_picture(number: int, link: str) -> str:
                try:
                    return checked_picture(link)
                except ValueError as error:
                    if archive.comment or not isinstance(link, str):
                        raise
                    if not recover_legacy_extras:
                        raise MissingExtraPicture(
                            "Missing or external archived picture for an Extra. "
                            "For trusted 0.8.1 backups, try --recover-legacy-extras."
                        ) from error
                    missing.append({"movie": number, "picture": link})
                    return ""

            for movie in catalog:
                if movie.picture:
                    checked_picture(movie.picture)
            for movie in catalog:
                _pack_extra_pictures(movie, partial(extra_picture, movie.number))
            if missing:
                save(catalog, root / "catalog.json")
                (root / "missing-extra-pictures.json").write_text(
                    json.dumps(missing, indent=2), encoding="utf-8"
                )
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as error:
        raise ValueError("Unreadable migration archive") from error


def restore_archive(
    source: Path, destination: Path, *, recover_legacy_extras: bool = False
) -> Path:
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new destination folder")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "collection"
        stage.mkdir()
        _unpack(source, stage, recover_legacy_extras)
        stage.rename(destination)
    return destination / "catalog.json"


def _pack_extra_pictures(movie: Movie, include: Callable[[str], str]) -> None:
    """Rewrite only picture references on the private archive copy."""
    records = movie.extras.get("native_supplementary_records")
    if isinstance(records, list):
        for record in records:
            if not isinstance(record, dict) or not record.get("picture_path"):
                continue
            if record.get("picture_base64"):
                record["picture_path"] = ""
            else:
                record["picture_path"] = include(record["picture_path"])

    sections = movie.extras.get("xml_movie_sections")
    if isinstance(sections, list):
        for i, text in enumerate(sections):
            if not isinstance(text, str) or "EPicture" not in text:
                continue
            try:
                section = fromstring(text)
            except ET.ParseError as exc:
                raise ValueError(f"Invalid Extra XML for movie {movie.number}") from exc
            if section.tag != "Extras":
                continue
            changed = False
            for extra in section.findall("Extra"):
                if picture := extra.get("EPicture"):
                    extra.set("EPicture", include(picture))
                    changed = True
            if changed:
                sections[i] = ET.tostring(section, encoding="unicode")


def pack_archive(source: Path, destination: Path, templates: tuple[Path, ...] = ()) -> None:
    if (
        not source.is_file()
        or destination.suffix.lower() != ".zip"
        or destination.exists()
        or destination.is_symlink()
    ):
        raise ValueError("Select an existing catalog and a new ZIP file")
    source_revision = revision(source)
    catalog = load(source)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        files: dict[str, Path] = {}
        # Keep the numeric picture names recognized by existing restorers.
        next_extra = max((movie.number for movie in catalog), default=0) + 1

        extra_names: dict[Path, str] = {}

        def include(number: int, picture: str, *, extra: bool = False) -> str:
            nonlocal next_extra
            if not isinstance(picture, str):
                raise ValueError(f"Invalid picture path for movie {number}")
            path = linked_picture_path(picture, source)
            if not path or not path.is_file():
                raise ValueError(f"Missing picture for movie {number}")
            if extra:
                if path in extra_names:
                    return extra_names[path]
                number = next_extra
                next_extra += 1
            name = f"pictures/{number}{path.suffix.lower()}"
            files[name] = path
            if extra:
                extra_names[path] = name
            return name

        for movie in catalog:
            if movie.extras.get("native_picture_base64"):
                movie.picture = ""
            elif movie.picture:
                movie.picture = include(movie.number, movie.picture)
            _pack_extra_pictures(movie, partial(include, movie.number, extra=True))
        for i, path in enumerate(templates, 1):
            files[f"templates/{i}{path.suffix.lower()}"] = path
        save(catalog, root / "catalog.json")
        files["catalog.json"] = root / "catalog.json"
        if any(not MEMBER.fullmatch(name) for name in files):
            raise ValueError("Unsupported picture or template extension")
        if sum(path.stat().st_size for path in files.values()) > LIMIT:
            raise ValueError("Collection exceeds 4 GiB")
        with zipfile.ZipFile(root / "backup.zip", "x", zipfile.ZIP_DEFLATED) as archive:
            hashes = {}
            for name, path in files.items():
                hashes[name] = _digest(path)
                archive.write(path, name)
            archive.comment = b"AMC Python: Extra artwork included"
            archive.writestr("manifest.json", json.dumps(hashes))
        verified = root / "verify"
        verified.mkdir()
        _unpack(root / "backup.zip", verified)
        with (root / "backup.zip").open("rb") as stream, _atomic_binary(destination) as out:
            for chunk in iter(lambda: stream.read(1024**2), b""):
                out.write(chunk)
            if revision(source) != source_revision:
                raise ValueError("Catalog changed during backup. Retry with the updated catalog.")
            if destination.exists() or destination.is_symlink():
                raise ValueError("Choose a new ZIP file")


def scheduled_backup(source: Path, folder: Path, keep: int) -> Path:
    if keep < 1:
        raise ValueError("Keep at least one backup")
    folder = folder / hashlib.sha256(str(source.resolve()).encode()).hexdigest()[:16]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / datetime.now(timezone.utc).strftime("amc-%Y%m%dT%H%M%S%fZ.zip")
    pack_archive(source, target)
    others = sorted(
        (p for p in folder.iterdir() if p != target and p.is_file() and STAMP.fullmatch(p.name)),
        reverse=True,
    )
    for old in others[keep - 1 :]:
        old.unlink()
    return target


def diagnostics(source: Path) -> dict[str, object]:
    """Collect only aggregate counts, without reading settings or environment variables."""
    import sys

    from . import __version__

    catalog = load(source)
    return {
        "version": __version__,
        "python": list(sys.version_info[:3]),
        "platform": sys.platform,
        "movies": len(catalog),
        "linked": sum(bool(m.picture) for m in catalog),
        "embedded": sum(bool(m.extras.get("native_picture_base64")) for m in catalog),
        "identities": "amc_python_identity" in catalog.metadata,
    }


def restore_with_prompt(parent, source: Path, destination: Path) -> Path | None:
    from tkinter import messagebox

    try:
        return restore_archive(source, destination)
    except MissingExtraPicture:
        if not messagebox.askyesno(
            local(parent, "Restore portable backup"),
            local(
                parent,
                "Extra pictures are missing. Only for a trusted 0.8.1 backup, remove these links from the restored copy and list them in missing-extra-pictures.json?",
            ),
            parent=parent,
            default=messagebox.NO,
        ):
            return None
        return restore_archive(source, destination, recover_legacy_extras=True)


def migration_wizard(parent) -> None:
    from tkinter import filedialog, messagebox, simpledialog

    from .errors import CatalogError

    answer = messagebox.askyesnocancel(
        local(parent, "Portable collection"),
        local(
            parent,
            "Yes — create a backup from the current catalog.\nNo — restore a trusted archive in a new folder.",
        ),
        parent=parent,
    )
    if answer is None:
        return
    try:
        if answer:
            source = parent.service.path
            templates = filedialog.askopenfilenames(
                title=local(parent, "Choose HTML templates or cancel to skip"),
                filetypes=[("Templates", "*.html *.htm *.tpl")],
                parent=parent,
            )
            target = filedialog.asksaveasfilename(
                title=local(parent, "New portable archive"), defaultextension=".zip", parent=parent
            )
            if target and messagebox.askokcancel(
                local(parent, "Confirm backup"),
                local(
                    parent,
                    "Include catalog metadata and linked pictures? Keep the archive private.",
                ),
                parent=parent,
            ):
                pack_archive(source, Path(target), tuple(Path(t) for t in templates))
                messagebox.showinfo(
                    local(parent, "Portable collection"),
                    local(parent, "Archive created and verified."),
                    parent=parent,
                )
        else:
            archive = filedialog.askopenfilename(
                title=local(parent, "Open trusted backup"),
                filetypes=[("Portable archive", "*.zip")],
                parent=parent,
            )
            if not archive:
                return
            folder = filedialog.askdirectory(
                title=local(parent, "Choose parent folder"), parent=parent
            )
            if not folder:
                return
            name = simpledialog.askstring(
                local(parent, "New folder"),
                local(parent, "New collection folder name"),
                parent=parent,
            )
            if not name:
                return
            if Path(name).name != name or name in (".", ".."):
                raise ValueError("Enter a folder name")
            if path := restore_with_prompt(parent, Path(archive), Path(folder) / name):
                parent._open_catalog_path(str(path))
    except (ValueError, OSError, CatalogError, TypeError) as error:
        messagebox.showerror(local(parent, "Portable collection"), str(error), parent=parent)
