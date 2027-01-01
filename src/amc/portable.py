"""Portable working catalogs with verified, catalog-relative artwork."""

from __future__ import annotations

import errno
import hashlib
import json
import lzma
import os
import re
import shutil
import stat
import struct
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections.abc import Callable, Mapping
from datetime import datetime
from functools import partial
from pathlib import Path, PureWindowsPath

from .archive_report import archive_report, archived_suffix
from .backups import BackupCopy, check_copy, check_folder, known_place, moment, remember
from .catalog import Catalog
from .model import Movie
from .presentation import FolderNames, linked_picture_path
from .storage import _atomic_binary, load, save
from .translations import local
from .write_guard import explain, revision
from .xml_text import read_fragment, write_fragment

LIMIT = 4 * 1024**3
CATALOG_LIMIT = 2 * 1024**3
MEMBER = re.compile(
    r"catalog\.json|pictures/[0-9]+\.(?:jpg|jpeg|png|gif|bmp|webp)|templates/[0-9]+\.(?:html?|tpl)"
)
SCRIPT_SUFFIXES = {".ifs", ".pas"}
STAMP = re.compile(r"amc-[0-9]{8}T[0-9]{12}Z\.zip")
# Facts about the archive inside its catalog, where older versions ignore them.
KEY = "amc_python_archive"
NOT_INCLUDED = "not-in-archive.txt"
_RESERVED = re.compile(r"(?i)(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³]) *(\.|$)")
_UNREADABLE = (
    zipfile.BadZipFile,
    RuntimeError,
    EOFError,
    KeyError,
    OverflowError,
    struct.error,
    lzma.LZMAError,
    zlib.error,
)


def _safe_member(name: str) -> bool:
    """Accept only the names that every system can store inside the new folder."""
    if MEMBER.fullmatch(name):
        return True
    folder, _, script = name.partition("/")
    return (
        folder == "scripts"
        and 0 < len(script) <= 100
        and len(script.encode("utf-8")) <= 255
        and unicodedata.normalize("NFC", script) == script
        and not re.search(r'[\x00-\x1f\x7f<>:"/\\|?*]', script)
        and script[0] not in ". "
        and script[-1] not in ". "
        and not _RESERVED.match(script)
        and Path(script).suffix.casefold() in SCRIPT_SUFFIXES
    )


def _name_key(name: str) -> str:
    """Return the same text for names that some file systems do not tell apart."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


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
                len(names) != len({_name_key(name) for name in names})
                or "manifest.json" not in names
                or "catalog.json" not in names
                or sum(i.file_size for i in archive.infolist()) > LIMIT
                or archive.getinfo("manifest.json").file_size > 32 * 1024**2
                or archive.getinfo("catalog.json").file_size > CATALOG_LIMIT
            ):
                raise ValueError("Invalid or oversized migration archive")
            if any(stat.S_ISLNK(item.external_attr >> 16) for item in archive.infolist()):
                raise ValueError("The archive has a link instead of a file")
            needed = sum(item.file_size for item in archive.infolist())
            if needed > shutil.disk_usage(root).free:
                raise ValueError(
                    f"The archive needs {needed / 1024**2:.0f} MB, and the disk has less free space."
                )
            try:
                manifest = json.loads(archive.read("manifest.json"))
            except ValueError as error:
                raise ValueError("Unreadable migration archive") from error
            if not isinstance(manifest, dict) or set(manifest) != set(names) - {"manifest.json"}:
                raise ValueError("Incomplete migration archive")
            for name, expected in manifest.items():
                if not _safe_member(name):
                    raise ValueError("Unexpected archive path")
                path = root / name
                path.parent.mkdir(exist_ok=True)
                with archive.open(name) as stream, path.open("xb") as target:
                    for chunk in iter(lambda: stream.read(1024**2), b""):
                        target.write(chunk)
                if _digest(path) != expected:
                    raise ValueError("Archive checksum mismatch")
            catalog = load(root / "catalog.json")
            left_out = set(_facts(catalog.metadata)["left_out"])

            def checked_picture(link: str) -> str:
                if link in left_out:
                    return link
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
    except _UNREADABLE as error:
        raise ValueError("Unreadable migration archive") from error
    except OSError as error:
        # Damaged bzip2 data has no error number. Windows reports a damaged position as EINVAL.
        if error.errno not in {None, errno.EINVAL}:
            raise
        raise ValueError("Unreadable migration archive") from error


def _facts(metadata: Mapping[str, object]) -> dict[str, list[str]]:
    """Return the stored facts about an archive. Anything invalid is left out."""
    data = metadata.get(KEY)
    data = data if isinstance(data, dict) else {}
    result = {}
    for key in ("left_out", "report", "templates"):
        values = data.get(key)
        items = values if isinstance(values, list) else []
        result[key] = [item for item in items if isinstance(item, str)]
    return result


def read_archive(source: Path) -> Catalog:
    """Check every file of an archive in a temporary folder, and return its catalog."""
    with tempfile.TemporaryDirectory() as temp:
        _unpack(source, Path(temp))
        return load(Path(temp) / "catalog.json")


def restore_archive(
    source: Path, destination: Path, *, recover_legacy_extras: bool = False
) -> Path:
    """Restore an archive to a new folder. A problem leaves nothing behind."""
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new destination folder")
    if not destination.parent.is_dir():
        raise ValueError(f"The folder {destination.parent} is not there.")
    try:
        with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
            stage = Path(temp) / "collection"
            stage.mkdir()
            _unpack(source, stage, recover_legacy_extras)
            _finish(stage)
            stage.rename(destination)
    except OSError as error:
        problem = explain(error, destination, state="Nothing was restored.")
        if problem is None:
            raise
        raise problem from error
    return destination / "catalog.json"


def _finish(stage: Path) -> None:
    """Turn the facts about the archive into a text file, and write everything to the disk."""
    catalog = load(stage / "catalog.json")
    if KEY in catalog.metadata:
        facts = _facts(catalog.metadata)
        catalog = Catalog(
            catalog,
            metadata={key: value for key, value in catalog.metadata.items() if key != KEY},
        )
        save(catalog, stage / "catalog.json")
        if facts["report"]:
            text = "\n".join([*facts["report"], *facts["templates"]]) + "\n"
            (stage / NOT_INCLUDED).write_text(text, encoding="utf-8")
    if os.name != "nt":
        for path in stage.rglob("*"):
            if path.is_file():
                with path.open("rb") as stream:
                    os.fsync(stream.fileno())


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
                section = read_fragment(text)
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
                sections[i] = write_fragment(section)


def pack_archive(
    source: Path,
    destination: Path,
    templates: tuple[Path, ...] = (),
    *,
    scripts: tuple[Path, ...] = (),
    leave_out_missing: bool = False,
) -> None:
    """Write a new archive, and publish it only after it was read back.

    *leave_out_missing* keeps the links of pictures without a file, and lists them.
    """
    if (
        not source.is_file()
        or destination.suffix.lower() != ".zip"
        or destination.exists()
        or destination.is_symlink()
    ):
        raise ValueError("Select an existing catalog and a new ZIP file")
    check_folder(destination.parent, source)
    try:
        _pack(source, destination, templates, scripts, leave_out_missing)
    except OSError as error:
        problem = explain(error, destination, state="No backup was made.")
        if problem is None:
            raise
        raise problem from error


def _pack(
    source: Path,
    destination: Path,
    templates: tuple[Path, ...],
    scripts: tuple[Path, ...],
    leave_out_missing: bool,
) -> None:
    source_revision = revision(source)
    catalog = load(source)
    report = archive_report(source, templates, scripts, catalog=catalog)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        files: dict[str, Path] = {}
        # Keep the numeric picture names recognized by existing restorers.
        next_extra = max((movie.number for movie in catalog), default=0) + 1
        extra_names: dict[Path, str] = {}
        left_out: list[str] = []
        problems: list[str] = []
        # A missing "1.jpg" must not find the picture of movie 1 in the restored folder.
        absent = {
            _name_key(PureWindowsPath(item.path.strip(' "')).name)
            for item in report.missing_pictures
        }
        folders = FolderNames()

        def include(number: int, picture: str, *, extra: bool = False) -> str:
            nonlocal next_extra
            if not isinstance(picture, str):
                raise ValueError(f"Invalid picture path for movie {number}")
            path = linked_picture_path(picture, source, folders)
            problem = "" if path and path.is_file() else "Missing picture"
            suffix = ""
            if path and not problem:
                try:
                    suffix = archived_suffix(path)
                except ValueError as error:
                    problem = f"Unsupported picture ({error})"
            if problem or path is None:
                problems.append(f"{problem} for movie {number}: {picture}")
                left_out.append(picture)
                return picture
            if extra and path in extra_names:
                return extra_names[path]
            if extra or f"{number}{suffix}" in absent:
                while f"{next_extra}{suffix}" in absent:
                    next_extra += 1
                number = next_extra
                next_extra += 1
            name = f"pictures/{number}{suffix}"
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
        if problems and not leave_out_missing:
            shown = "; ".join(problems[:5]) + ("; …" if len(problems) > 5 else "")
            raise ValueError(
                f"{shown}. Repair these links, or make the archive without these pictures."
            )
        for i, path in enumerate(templates, 1):
            files[f"templates/{i}{path.suffix.lower()}"] = path
        for path in scripts:
            name = f"scripts/{unicodedata.normalize('NFC', path.name)}"
            if _name_key(name) in map(_name_key, files):
                raise ValueError(f"Two scripts have the name {path.name}.")
            files[name] = path
        catalog.metadata[KEY] = {
            "version": 1,
            "catalog": source.name,
            "left_out": sorted(set(left_out)),
            "report": report.text().splitlines(),
            "templates": [
                f"templates/{i}{path.suffix.lower()} was {path.name}"
                for i, path in enumerate(templates, 1)
            ],
        }
        save(catalog, root / "catalog.json")
        files["catalog.json"] = root / "catalog.json"
        for name, path in files.items():
            if not _safe_member(name):
                raise ValueError(f"The archive cannot hold a file with this name: {path.name}")
        if (
            sum(path.stat().st_size for path in files.values()) > LIMIT
            or files["catalog.json"].stat().st_size > CATALOG_LIMIT
        ):
            raise ValueError("Collection exceeds 4 GiB")
        with zipfile.ZipFile(root / "backup.zip", "x", zipfile.ZIP_DEFLATED) as archive:
            hashes = {}
            for name, path in files.items():
                hashes[name] = _digest(path)
                # The date of a picture can be one that ZIP files do not know.
                with path.open("rb") as stream, archive.open(name, "w", force_zip64=True) as member:
                    shutil.copyfileobj(stream, member, 1024**2)
            archive.comment = b"AMC Python: Extra artwork included"
            archive.writestr("manifest.json", json.dumps(hashes))
        verified = root / "verify"
        verified.mkdir()
        _unpack(root / "backup.zip", verified)
        with (root / "backup.zip").open("rb") as stream, _atomic_binary(destination) as out:
            for chunk in iter(lambda: stream.read(1024**2), b""):
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
            if _digest(Path(out.name)) != _digest(root / "backup.zip"):
                raise ValueError("The archive on the drive is not complete. No backup was made.")
            if revision(source) != source_revision:
                raise ValueError("Catalog changed during backup. Retry with the updated catalog.")
            if destination.exists() or destination.is_symlink():
                raise ValueError("Choose a new ZIP file")


def archive_folder(source: Path, folder: Path) -> Path:
    """Return the folder of the dated archives of one catalog."""
    return folder / hashlib.sha256(str(source.resolve()).encode()).hexdigest()[:16]


def scheduled_backup(
    source: Path,
    folder: Path,
    keep: int,
    *,
    scripts: tuple[Path, ...] = (),
    leave_out_missing: bool = False,
    new_folder: bool = False,
) -> Path:
    """Make a dated archive, and then delete older ones that are more than *keep*.

    Only archives that can be read count. Other files are never deleted.
    """
    if keep < 1:
        raise ValueError("Keep at least one backup")
    target_folder = archive_folder(source, folder)
    if not target_folder.is_dir():
        if known_place(source, target_folder) and not new_folder:
            raise ValueError(
                f"The earlier backups are not in {folder}. Its drive may not be connected. "
                "No backup was made. Start again in this folder only when you want new backups there."
            )
        if not folder.is_dir():
            check_folder(folder.parent, source)
            folder.mkdir(exist_ok=True)
        target_folder.mkdir(exist_ok=True)
    target = target_folder / moment().strftime("amc-%Y%m%dT%H%M%S%fZ.zip")
    pack_archive(source, target, scripts=scripts, leave_out_missing=leave_out_missing)
    remember_archive(source, target)
    others = sorted(
        (
            path
            for path in target_folder.iterdir()
            if path != target
            and path.is_file()
            and not path.is_symlink()
            and STAMP.fullmatch(path.name)
        ),
        reverse=True,
    )
    if len(others) >= keep:
        kept = 1
        for old in others:
            copy = BackupCopy(old, "archive", datetime.now(), 0)
            if check_copy(source, copy).state != "good":
                continue  # A damaged archive does not count, and nothing deletes it.
            kept += 1
            if kept > keep:
                old.unlink()
    return target


def remember_archive(source: Path, archive: Path) -> None:
    """Note where a new archive is, so that people can find it again."""
    remember(source, archive, len(load(source)))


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
            if not target:
                return
            files = tuple(Path(t) for t in templates)
            scripts = tuple(
                path
                for path in sorted((parent.preferences_path.parent / "Scripts").glob("*"))
                if path.suffix.casefold() in SCRIPT_SUFFIXES and path.is_file()
            )
            if scripts and not messagebox.askyesno(
                local(parent, "Portable collection"),
                local(parent, "Also put your own scripts in the archive?"),
                parent=parent,
            ):
                scripts = ()
            report = archive_report(source, files, scripts)
            missing = report.missing_pictures
            if missing and not messagebox.askyesno(
                local(parent, "Portable collection"),
                local(
                    parent, "The archive cannot hold {count} pictures. Make it without them?"
                ).format(count=len(missing))
                + "\n\n"
                + "\n".join(item.text for item in missing[:8]),
                parent=parent,
            ):
                return
            if messagebox.askokcancel(
                local(parent, "Confirm backup"),
                local(
                    parent,
                    "Include catalog metadata and linked pictures? Keep the archive private.",
                )
                + "\n\n"
                + "\n".join(report.summary(lambda text: local(parent, text))),
                parent=parent,
            ):
                pack_archive(
                    source, Path(target), files, scripts=scripts, leave_out_missing=bool(missing)
                )
                remember_archive(source, Path(target))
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
                note = path.with_name(NOT_INCLUDED)
                if note.is_file() and "\n- " in note.read_text(encoding="utf-8"):
                    messagebox.showinfo(
                        local(parent, "Portable collection"),
                        local(
                            parent,
                            "Some files must be copied separately. They are listed in {path}.",
                        ).format(path=note),
                        parent=parent,
                    )
    except (ValueError, OSError, CatalogError, TypeError) as error:
        messagebox.showerror(local(parent, "Portable collection"), str(error), parent=parent)
