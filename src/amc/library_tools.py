"""Portable media inspection, link repair and printable catalog reports."""

from __future__ import annotations

import base64
import html
import io
from collections.abc import Callable, Iterable
from pathlib import Path, PureWindowsPath

from PIL import Image, ImageOps

from .media import DEFAULT_MEDIA_EXTENSIONS, MAX_MEDIA_PICTURE_BYTES, MEDIA_PICTURE_EXTENSIONS
from .model import Movie
from .presentation import poster_source
from .report_design import ReportDesign, ReportStyle
from .report_rtf import render_rtf
from .supplementary import extra_picture, supplementary_rows
from .title_display import shown_title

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


_PREVIEW = {
    "en": (
        "Print settings",
        "Previous page",
        "Page",
        "Next page",
        "Zoom out",
        "Fit width",
        "Zoom in",
        "Download RTF",
        "First page",
        "Last page",
        "Full page",
        "Two pages",
        "Zoom",
        "Refresh",
        "Download HTML",
    ),
    "es": (
        "Ajustes de impresión",
        "Página anterior",
        "Página",
        "Página siguiente",
        "Alejar",
        "Ajustar al ancho",
        "Acercar",
        "Descargar RTF",
        "Primera página",
        "Última página",
        "Página completa",
        "Dos páginas",
        "Zoom",
        "Actualizar",
        "Descargar HTML",
    ),
    "fr": (
        "Options d’impression",
        "Page précédente",
        "Page",
        "Page suivante",
        "Réduire",
        "Ajuster à la largeur",
        "Agrandir",
        "Télécharger le RTF",
        "Première page",
        "Dernière page",
        "Page entière",
        "Deux pages",
        "Zoom",
        "Actualiser",
        "Télécharger le HTML",
    ),
}


def _preview_bar(lang: str) -> str:
    (
        settings,
        previous,
        page,
        following,
        out,
        fit,
        zoom,
        rtf,
        first,
        last,
        full,
        two,
        percent,
        refresh,
        save,
    ) = _PREVIEW[lang]
    return (
        '<script src="/catalog-keys.js" defer></script><nav id="preview-bar">'
        f'<a href="/reports">{settings}</a>'
        '<span hidden id="preview-paging">'
        f'<button id="preview-first" aria-label="{first}" title="{first}">|‹</button>'
        f'<button id="preview-prev" aria-label="{previous}">‹</button>'
        f'<label>{page} <input id="preview-page" type="number" min="1" value="1"></label>'
        '<output id="preview-count"></output>'
        f'<button id="preview-next" aria-label="{following}">›</button>'
        f'<button id="preview-last" aria-label="{last}" title="{last}">›|</button>'
        f'<button id="preview-smaller" aria-label="{out}">−</button>'
        f'<label><input id="preview-percent" aria-label="{percent}" type="number" min="25" max="400">%</label>'
        '<output hidden id="preview-scale"></output>'
        f'<button id="preview-larger" aria-label="{zoom}">+</button>'
        f'<button id="preview-fit">{fit}</button><button id="preview-full">{full}</button>'
        f'<button id="preview-two">{two}</button>'
        f'<button id="preview-refresh" aria-label="{refresh}" title="{refresh}">↻</button>'
        f'<a id="preview-html">{save}</a><a id="preview-rtf">{rtf}</a></span>'
        '<button id="print-report">'
    )


_PREVIEW_STYLE = """
#preview-bar {position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;justify-content:center;
 align-items:center;gap:.45rem;background:#fff;border-bottom:1px solid #bdc9cb;padding:.6rem;font:15px system-ui}
#preview-bar span:not([hidden]) {display:flex;align-items:center;gap:.4rem;flex-wrap:wrap;justify-content:center}
#preview-bar button {float:none;width:auto;padding:.45em .7em;cursor:pointer;min-width:2.2em}
#preview-paging button {border:1px solid #cbd7df;background:#edf3f9;color:#165976}
#preview-paging button:hover:not(:disabled) {background:#dce7f1}
#preview-bar output {font-variant-numeric:tabular-nums}
@media(max-width:600px) {
 #preview-bar {gap:.25rem;font-size:14px;padding:.35rem}
 #preview-bar span:not([hidden]) {order:1;gap:.22rem}
 #preview-bar button {min-height:36px}
}
#preview-bar button:disabled {opacity:.5;cursor:default}
#preview-bar a {color:#135f63;padding:.35rem}
#preview-page,#preview-percent {font:inherit;width:3.6em;padding:.2em}
#preview-paging button[aria-pressed=true] {background:#165976;color:white}
@media screen {
 .preview-pages.pairs {display:grid;grid-template-columns:repeat(2,max-content);
   align-items:start;gap:8px;justify-content:center;padding-top:8px}
 .preview-pages.pairs .sheet {margin:0}
}
@media screen {
 body.preview {margin:0;background:#e4eaed;padding-bottom:var(--preview-tail,0)}
 .sheet {background:white;box-sizing:border-box;margin:1rem auto;box-shadow:0 2px 8px #12263126;
 width:var(--paper-width);min-height:var(--paper-height);padding:var(--edge)}
 .sheet table {min-width:0;table-layout:fixed}

 .sheet h1 {margin-top:0;overflow-wrap:anywhere}
}
@media print {
 #preview-bar {display:none}
 .sheet {zoom:1!important;break-after:page}
 .sheet:last-child {break-after:auto}
}
"""


def render_report(
    movies: Iterable[Movie],
    template: str = "Catalog",
    lang: str = "en",
    *,
    landscape: bool = False,
    online: bool = False,
    paper: str = "",
    margin: int = 14,
    catalog_path: Path | None = None,
    layout: str = "table",
    output: str = "html",
    heading_text: str = "",
    omit: tuple[str, ...] = (),
    columns: tuple[str, ...] = (),
    group: str = "",
    group_pages: bool = False,
    metadata: dict[str, object] | None = None,
    font_size: int | None = None,
    style: ReportStyle | None = None,
    poster: Callable[[Movie], bytes] | None = None,
) -> str:
    """Standalone, escaped, offline report. No catalog markup or linked media runs."""
    style = style or ReportStyle()
    if template not in REPORTS or lang not in LABELS:
        raise ValueError("Unknown report template or language")
    if paper not in ("", "A4", "A5", "Letter") or not 5 <= margin <= 40:
        raise ValueError("Invalid page size or margin")
    if layout not in ("table", "compact", "cards") or output not in ("html", "rtf"):
        raise ValueError("Invalid report layout or format")
    labels = LABELS[lang]
    heading = heading_text.strip()[:160] or labels[REPORTS.index(template)]
    if font_size is not None and not 8 <= font_size <= 18:
        raise ValueError("Choose a font size from 8 to 18 points.")
    titles = dict(
        zip(("title", "year", "director", "borrower", "category"), labels[3:8], strict=True)
    )
    design = ReportDesign(template, lang, metadata or {}, columns, omit, group, titles)
    fields = list(design.columns)
    for key in fields:
        if caption := style.column(key).caption:
            design.columns[key] = caption
    entries = design.rows(movies)
    if output == "rtf":
        return render_rtf(
            entries,
            template,
            heading,
            labels[8],
            design.columns,
            paper,
            margin,
            landscape,
            layout,
            poster=poster,
            group_pages=group_pages,
            font_size=font_size,
            style=style,
        )
    heading = html.escape(heading)
    titles = {k: html.escape(v) for k, v in design.columns.items()}
    heads = "".join(f"<th scope='col'>{titles[k]}</th>" for k in fields)
    rows = []
    count = 0
    artwork_size = 0
    for row in entries:
        m, values = row.movie, row.values
        group_title = html.escape(row.group)
        page_break = " class='group-page'" if row.group and group_pages and count else ""
        count += 1
        cells = "".join(f"<td>{html.escape(value)}</td>" for value in values)
        details = ""
        if template == "Details":
            if "description" not in fields:
                details = html.escape(m.description)
            if catalog_path is not None and not online:
                artwork = []
                for frame in _report_artwork(m, catalog_path):
                    artwork_size += len(frame)
                    if artwork_size > 16 * 1024 * 1024:
                        raise ValueError(
                            "Too much report artwork. Select fewer movies or omit pictures."
                        )
                    if frame:
                        artwork.append(frame)
                if artwork:
                    details += "<div class='artwork'>" + "".join(artwork) + "</div>"
        if poster and (image := poster(m)):
            details += (
                '<div class="artwork"><img alt="" src="data:image/jpeg;base64,'
                + base64.b64encode(image).decode("ascii")
                + '"></div>'
            )
        if layout == "cards":
            card_data = "".join(
                f"<dt>{titles[key]}</dt><dd>{html.escape(value)}</dd>"
                for key, value in zip(fields, values, strict=True)
                if key != "title" and value
            )
            section = f"<h3>{group_title}</h3>" if group_title else ""
            rows.append(
                f"<article{page_break}>{section}<h2>#{m.number} {html.escape(shown_title(m))}</h2><dl>{card_data}</dl>"
                f"<div class='description'>{details}</div></article>"
            )
            continue
        detail_row = (
            f"<tr><td class='description' colspan='{1 + len(fields)}'>{details}</td></tr>"
            if details
            else ""
        )
        section = (
            f"<tr><th class='group-title' scope='rowgroup' colspan='{1 + len(fields)}'>{group_title}</th></tr>"
            if group_title
            else ""
        )
        rows.append(
            f"<tbody{page_break}>{section}<tr><th scope='row'>{m.number}</th>{cells}</tr>{detail_row}</tbody>"
        )
    content = "".join(rows)
    if layout == "cards":
        content = f"<main>{content}</main>"
    else:
        content = (
            f"<div class='report-table' role='region' aria-label='{heading}' tabindex='0'>"
            f"<table><thead><tr><th>#</th>{heads}</tr></thead>{content}</table></div>"
        )
    printing = (
        (_preview_bar(lang) if online else '<button onclick="window.print()">')
        + labels[9]
        + "</button>"
    )
    if online:
        printing += "</nav>"
    width, height = {"A5": (148, 210), "Letter": (216, 279)}.get(paper, (210, 297))
    if landscape:
        width, height = height, width
    preview_style = _PREVIEW_STYLE if online else ""
    if online:
        preview_style += (
            f":root{{--paper-width:{width}mm;--paper-height:{height}mm;--edge:{margin}mm}}"
        )
    if font_size is not None:
        preview_style += f"body,body.compact table{{font-size:{font_size}pt}}"
    preview_style += style.table_css(fields)
    preview_style += (
        f"h1,h2,h3,.group-title,.page-band{{color:{style.color}}}"
        f"thead th,article,.page-band{{border-color:{style.color}}}"
    )
    top = f'<header class="page-band">{html.escape(style.header)}</header>' if style.header else ""
    numbers = "<span data-page-number>1</span>" if style.numbered else ""
    bottom = (
        f'<footer class="page-band"><span>{html.escape(style.footer)}</span>{numbers}</footer>'
        if style.footer or style.numbered
        else ""
    )
    orientation = "landscape" if landscape else "portrait"
    orientation = (paper + " " + orientation).strip()
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>AMC Python - {heading}</title>
<style>@page{{size:{orientation};margin:{margin}mm}}body{{font:11pt/1.45 system-ui;color:#162739;margin:4%}}
h1{{font:700 24pt Georgia}}
.page-band{{display:flex;justify-content:space-between;font-size:9pt;gap:1em;overflow-wrap:anywhere;line-height:1.35}}
[data-page-number]{{flex:none}}header.page-band{{border-bottom:1px solid;padding-bottom:5pt;margin-bottom:10pt}}
footer.page-band{{border-top:1px solid;padding-top:5pt;margin-top:10pt}}
.sheet{{display:flex;flex-direction:column}}.sheet>*{{flex-shrink:0}}
.sheet footer.page-band{{margin-top:auto}}
@media print{{.sheet:has(footer.page-band){{min-height:calc(var(--paper-height) - 2 * var(--edge) - 1mm)}}}}table{{width:100%;border-collapse:collapse;text-align:left}}thead{{display:table-header-group}}
td,th{{padding:7px;vertical-align:top;overflow-wrap:anywhere;border-bottom:1px solid #ccc}}
thead th{{border-bottom:2px solid #176a6a}}.description{{white-space:pre-wrap}}tbody{{break-inside:avoid}}
.artwork{{display:flex;flex-wrap:wrap;gap:.75rem;white-space:normal}}.artwork figure{{margin:.5rem 0;max-width:160px}}
.artwork img{{display:block;max-width:100%;height:auto}}
.compact table{{font-size:9pt;line-height:1.2}}.compact :is(td,th){{padding:2px 4px}}
h3,.group-title{{color:#165b5b;background:#edf5f5;margin:0 0 .6em;padding:.5em;overflow-wrap:anywhere}}
@media print{{.group-page{{break-before:page}}.sheet .group-page{{break-before:auto}}}}
article{{border-top:2px solid #176a6a;break-inside:avoid;padding:1em 0;overflow-wrap:anywhere}}
h2{{margin:0;font:700 15pt Georgia}}dl{{display:grid;grid-template-columns:auto 1fr;gap:.2em 1em}}
dt{{font-weight:bold}}dd{{margin:0}}
button{{float:right;background:#176a6a;color:white;font:inherit;padding:.6em 1em;border:0;border-radius:4px}}
@media screen{{.report-table{{overflow-x:auto}}table{{min-width:36rem}}}}
@media screen and (max-width:32rem){{button{{float:none;width:100%}}}}
@media print{{button{{display:none}}body{{margin:0}}}}{preview_style}</style></head>
<body class="{layout}">{printing}{top}<h1>{heading}</h1>
<p>AMC Python · {labels[8]} · {count}</p>{content}{bottom}</body></html>"""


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


def _report_artwork(movie: Movie, catalog_path: Path) -> Iterable[str]:
    def figure(picture: Movie, caption: str = "") -> str:
        try:
            image = picture_image(picture, catalog_path)
            image.thumbnail((160, 160))
            output = io.BytesIO()
            image.save(output, format="PNG")
        except (OSError, ValueError, Image.DecompressionBombError):
            return ""
        data = base64.b64encode(output.getvalue()).decode("ascii")
        label = f"<figcaption>{html.escape(caption)}</figcaption>" if caption else ""
        return f"<figure><img alt='' src='data:image/png;base64,{data}'>{label}</figure>"

    yield figure(movie)
    for row in supplementary_rows(movie):
        yield figure(extra_picture(movie, row), row.title)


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
