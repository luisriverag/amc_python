"""Portable working catalogs with verified, catalog-relative artwork."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

from .presentation import linked_picture_path
from .storage import _atomic_binary, load, save
from .translations import local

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


def _unpack(source: Path, root: Path) -> None:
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
            for movie in catalog:
                if movie.picture and (
                    not movie.picture.startswith("pictures/") or movie.picture not in manifest
                ):
                    raise ValueError("Missing or external archived picture")
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as error:
        raise ValueError("Unreadable migration archive") from error


def restore_archive(source: Path, destination: Path) -> Path:
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new destination folder")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "collection"
        stage.mkdir()
        _unpack(source, stage)
        stage.rename(destination)
    return destination / "catalog.json"


def pack_archive(source: Path, destination: Path, templates: tuple[Path, ...] = ()) -> None:
    if not source.is_file() or destination.suffix.lower() != ".zip" or destination.exists():
        raise ValueError("Select an existing catalog and a new ZIP file")
    catalog = load(source)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        files = {}
        for movie in catalog:
            if movie.extras.get("native_picture_base64"):
                movie.picture = ""
            elif movie.picture:
                path = linked_picture_path(movie.picture, source)
                if not path or not path.is_file():
                    raise ValueError(f"Missing picture for movie {movie.number}")
                movie.picture = f"pictures/{movie.number}{path.suffix.lower()}"
                files[movie.picture] = path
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
            archive.writestr("manifest.json", json.dumps(hashes))
        verified = root / "verify"
        verified.mkdir()
        _unpack(root / "backup.zip", verified)
        with (root / "backup.zip").open("rb") as stream, _atomic_binary(destination) as out:
            for chunk in iter(lambda: stream.read(1024**2), b""):
                out.write(chunk)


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


def migration_wizard(parent) -> None:
    from tkinter import filedialog, messagebox, simpledialog

    from .errors import CatalogError

    answer = messagebox.askyesnocancel(
        local(parent, "Portable collection"),
        "Yes — create a backup from the current catalog.\nNo — restore a trusted archive in a new folder.",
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
            parent._open_catalog_path(str(restore_archive(Path(archive), Path(folder) / name)))
    except (ValueError, OSError, CatalogError, TypeError) as error:
        messagebox.showerror(local(parent, "Portable collection"), str(error), parent=parent)
