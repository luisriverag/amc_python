"""Portable media inspection, link repair and printable catalog reports."""

from __future__ import annotations

import base64
import html
import io
from collections.abc import Iterable
from pathlib import Path, PureWindowsPath

from PIL import Image, ImageOps

from .media import DEFAULT_MEDIA_EXTENSIONS, MAX_MEDIA_PICTURE_BYTES, MEDIA_PICTURE_EXTENSIONS
from .model import Movie
from .presentation import poster_source

REPORTS = ("Catalog", "Loans", "Details")
LABELS = {
    "en": (
        "Catalog",
        "Loans",
        "Details",
        "Title",
        "Year",
        "Director",
        "Borrower",
        "Category",
        "Movies",
        "Print / Save PDF",
    ),
    "es": (
        "Catálogo",
        "Préstamos",
        "Detalles",
        "Título",
        "Año",
        "Dirección",
        "Prestado a",
        "Categoría",
        "Películas",
        "Imprimir / Guardar PDF",
    ),
    "fr": (
        "Catalogue",
        "Prêts",
        "Détails",
        "Titre",
        "Année",
        "Réalisation",
        "Emprunteur",
        "Catégorie",
        "Films",
        "Imprimer / Enregistrer en PDF",
    ),
}


def render_report(
    movies: Iterable[Movie],
    template: str = "Catalog",
    lang: str = "en",
    *,
    landscape: bool = False,
    online: bool = False,
    paper: str = "",
    margin: int = 14,
) -> str:
    """Standalone, escaped, offline report. No catalog markup or linked media runs."""
    if template not in REPORTS or lang not in LABELS:
        raise ValueError("Unknown report template or language")
    if paper not in ("", "A4", "A5", "Letter") or not 5 <= margin <= 40:
        raise ValueError("Invalid page size or margin")
    labels = LABELS[lang]
    heading = labels[REPORTS.index(template)]
    fields = ["title", "year", "director", "borrower", "category"]
    if template == "Loans":
        fields = ["title", "year", "borrower"]
    titles = dict(
        zip(("title", "year", "director", "borrower", "category"), labels[3:8], strict=True)
    )
    heads = "".join(f"<th scope='col'>{titles[k]}</th>" for k in fields)
    rows = []
    count = 0
    for m in movies:
        if template == "Loans" and not m.borrower:
            continue
        count += 1
        cells = "".join(
            f"<td>{html.escape(str(m.display_title() if k == 'title' else getattr(m, k) or ''))}</td>"
            for k in fields
        )
        description = (
            f"<tr><td class='description' colspan='{1 + len(fields)}'>{html.escape(m.description)}</td></tr>"
            if template == "Details" and m.description
            else ""
        )
        rows.append(f"<tbody><tr><th scope='row'>{m.number}</th>{cells}</tr>{description}</tbody>")
    printing = (
        """<script src="/catalog-keys.js" defer></script><button id="print-report">"""
        if online
        else """<button onclick="window.print()">"""
    )
    orientation = "landscape" if landscape else "portrait"
    orientation = (paper + " " + orientation).strip()
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{heading} · AMC Python</title>
<style>@page{{size:{orientation};margin:{margin}mm}}body{{font:11pt/1.45 system-ui;color:#162739;margin:4%}}
h1{{font:700 24pt Georgia}}table{{width:100%;border-collapse:collapse;text-align:left}}thead{{display:table-header-group}}
td,th{{padding:7px;vertical-align:top;overflow-wrap:anywhere;border-bottom:1px solid #ccc}}
thead th{{border-bottom:2px solid #176a6a}}.description{{white-space:pre-wrap}}tbody{{break-inside:avoid}}
button{{float:right;background:#176a6a;color:white;font:inherit;padding:.6em 1em;border:0;border-radius:4px}}
@media print{{button{{display:none}}body{{margin:0}}}}</style></head>
<body>{printing}{labels[9]}</button><h1>{heading}</h1>
<p>AMC Python · {labels[8]} · {count}</p><table><thead><tr><th>#</th>{heads}</tr></thead>{"".join(rows)}</table></body></html>"""


def picture_image(movie: Movie, path: Path) -> Image.Image:
    source = poster_source(movie, path)
    if not source:
        raise ValueError("No accessible picture for this movie.")
    kind, value = source
    if kind == "data":
        if len(value) > MAX_MEDIA_PICTURE_BYTES * 4 // 3 + 4:
            raise ValueError("Picture is too large")
        data = base64.b64decode(value, validate=True)
    else:
        with Path(value).open("rb") as stream:
            data = stream.read(MAX_MEDIA_PICTURE_BYTES + 1)
    if len(data) > MAX_MEDIA_PICTURE_BYTES:
        raise ValueError("Picture is too large")
    with Image.open(io.BytesIO(data)) as opened:
        if opened.width * opened.height > 40_000_000:
            raise ValueError("Picture exceeds 40 megapixels")
        return ImageOps.exif_transpose(opened).convert("RGBA")


def missing_links(movies: Iterable[Movie], catalog: Path) -> list[Movie]:
    return [
        m
        for m in movies
        if m.picture
        and not m.extras.get("native_picture_base64")
        and not (catalog.parent / Path(m.picture.replace(chr(92), "/"))).is_file()
    ]


def repair_candidates(movies: Iterable[Movie], catalog: Path, root: Path) -> dict[int, Path]:
    """Accept only unambiguous file names under the chosen folder."""
    missing = missing_links(movies, catalog)
    wanted = {PureWindowsPath(m.picture).name.casefold() for m in missing}
    hits: dict[str, list[Path]] = {}
    for file in root.rglob("*"):
        key = file.name.casefold()
        if (
            key in wanted
            and file.suffix.lower() in MEDIA_PICTURE_EXTENSIONS
            and file.is_file()
            and not file.is_symlink()
            and file.resolve().is_relative_to(root.resolve())
        ):
            hits.setdefault(key, []).append(file)
    result = {}
    for m in missing:
        matches = hits.get(PureWindowsPath(m.picture).name.casefold(), [])
        if len(matches) == 1:
            with Image.open(matches[0]) as image:
                image.verify()
            result[m.number] = matches[0]
    return result


def media_file(movie: Movie, catalog: Path) -> Path:
    raw = movie.file_path.strip()
    if not raw or raw.startswith(("//", "\\\\")) or "://" in raw:
        raise ValueError("Choose a movie with a local media file.")
    path = Path(raw.replace(chr(92), "/"))
    if not path.is_absolute():
        path = catalog.parent / path
    path = path.resolve(strict=True)
    if not path.is_file() or path.suffix.casefold()[1:] not in DEFAULT_MEDIA_EXTENSIONS:
        raise ValueError("Choose a supported local media file.")
    return path
