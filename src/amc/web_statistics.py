"""The choices, chart and table of the web Statistics page."""

from __future__ import annotations

import io
from collections.abc import Mapping
from urllib.parse import urlencode

from . import web_html as html
from .catalog import Catalog
from .charts import (
    CHARTS,
    Drawing,
    chart_kind,
    draw_chart,
    export_bytes,
    render_image,
    render_png,
    render_svg,
    render_wmf,
)
from .collection_stats import (
    Breakdown,
    count_by,
    figure_rows,
    find_field,
    general_figures,
    stat_fields,
    table_rows,
)
from .web_tools import SCOPES, _box, _choice, selected_input


def statistics_field(catalog: Catalog, form: Mapping[str, str]) -> str:
    if form.get("by"):
        return form["by"]
    if any(
        m.year and 1 <= m.year <= 9999 and m.rating is not None and 1 <= m.rating <= 10
        for m in catalog
    ):
        return "star_vintage"
    return "category"


DOWNLOADS = {
    "/statistics.svg": (".svg", "image/svg+xml"),
    "/statistics.png": (".png", "image/png"),
    "/statistics.bmp": (".bmp", "image/bmp"),
    "/statistics.wmf": (".wmf", "image/wmf"),
    "/statistics.csv": (".csv", "text/csv; charset=utf-8"),
}
_CHOICES = (
    "by",
    "scope",
    "numbers",
    "chart",
    "every",
    "hide_empty",
    "presentation",
    "legend",
    "labels",
)
_TABLE_ROWS = 500


def _count(catalog: Catalog, form: Mapping[str, str]) -> Breakdown:
    return count_by(
        catalog,
        catalog.metadata,
        find_field(catalog.metadata, statistics_field(catalog, form)),
        group=form.get("every") != "1",
        empty_months=form.get("hide_empty") != "1",
    )


def _show(form: Mapping[str, str], name: str) -> bool:
    # Old bookmarks have no checkbox group. Show both by default.
    return form.get(name, "0" if form.get("presentation") == "1" else "1") == "1"


def _drawing(breakdown: Breakdown, form: Mapping[str, str], source: str) -> Drawing:
    choice = form.get("chart") or "auto"
    return draw_chart(
        breakdown,
        "share" if choice == "pie" else choice,
        source=source,
        say=html.translated,
        pie=choice == "pie",
        legend=_show(form, "legend"),
        labels=_show(form, "labels"),
    )


def statistics_download(
    catalog: Catalog, path: str, form: Mapping[str, str], source: str
) -> tuple[str, str, bytes]:
    """Return the name, type and content of a chart or CSV file."""
    suffix, content_type = DOWNLOADS[path]
    breakdown = _count(catalog, form)
    if suffix == ".csv":
        choice = form.get("chart") or "auto"
        kind = chart_kind(breakdown, "share" if choice == "pie" else choice)
        data = export_bytes(breakdown, suffix, kind, source=source, say=html.translated)
    else:
        drawing = _drawing(breakdown, form, source)
        if suffix == ".bmp":
            output = io.BytesIO()
            render_image(drawing).save(output, format="BMP")
            data = output.getvalue()
        elif suffix == ".wmf":
            data = render_wmf(drawing)
        elif suffix == ".png":
            data = render_png(drawing)
        else:
            data = render_svg(drawing).encode("utf-8")
    return f"statistics{suffix}", content_type, data


def extra_figures(catalog: Catalog) -> str:
    """Return the general figures that the statistics API does not have."""
    shown = {
        *("Average length", "Total size of movie files", "Total number of discs"),
        "Duplicate groups",
    }
    figures = general_figures(catalog)
    return "".join(
        f"<div><dt>{html.escape(label)}</dt><dd>{html.escape(value)}</dd></div>"
        for (name, _), (label, value) in zip(
            figure_rows(figures), figure_rows(figures, html.translated), strict=True
        )
        if name in shown
    )


def statistics_tabs(
    form: Mapping[str, str], catalog_query: Mapping[str, str], vintage: bool
) -> str:
    """Switch views without dropping the active movie selection or filter."""
    scope = {**catalog_query, **{key: form[key] for key in ("scope", "numbers") if form.get(key)}}

    def tab(label: str, field: str, chart: str, current: bool) -> str:
        if current:
            return f"<span aria-current='page'>{label}</span>"
        link = html.escape(urlencode({**scope, "by": field, "chart": chart}), quote=True)
        return f"<a href='/statistics?{link}'>{label}</a>"

    return (
        "<nav class='statistics-tabs' aria-label='Statistics'>"
        + tab("Catalog statistics", "category", "auto", not vintage)
        + tab("Star Vintage", "star_vintage", "bars", vintage)
        + "</nav>"
    )


def statistics_form(
    catalog: Catalog, form: Mapping[str, str], catalog_query: Mapping[str, str]
) -> str:
    """Return the choices. They work without JavaScript."""
    fields = {
        key: html.Value(field.name(html.translated))
        for key, field in stat_fields(catalog.metadata).items()
    }
    chosen = find_field(catalog.metadata, statistics_field(catalog, form)).key
    hidden = "".join(
        f"<input type='hidden' name='{html.escape(key, quote=True)}' "
        f"value='{html.escape(value, quote=True)}'>"
        for key, value in catalog_query.items()
    )
    return (
        f"<form action='/statistics' class='workflow-form' style='margin-bottom:1rem'>{hidden}"
        + _choice("by", "Count by", fields, chosen)
        + _choice("scope", "Movies", SCOPES, form.get("scope", "All"))
        + selected_input(form.get("numbers", ""))
        + _choice("chart", "Chart", {**CHARTS, "pie": "Pie chart"}, form.get("chart", "auto"))
        + "<input type='hidden' name='presentation' value='1'>"
        + _box("legend", "Show legend", _show(form, "legend"))
        + _box("labels", "Show labels", _show(form, "labels"))
        + _box("every", "Show every value", form.get("every") == "1")
        + _box("hide_empty", "Hide empty months", form.get("hide_empty") == "1")
        + "<button>Show</button></form>"
    )


def statistics_chart(
    catalog: Catalog,
    form: Mapping[str, str],
    catalog_query: Mapping[str, str],
    source: str,
    *,
    options: str = "",
) -> str:
    """Return the chart, its downloads and its numbers."""
    breakdown = _count(catalog, form)
    drawing = _drawing(breakdown, form, source)
    header, *rows = table_rows(breakdown, html.translated)
    values = {**catalog_query, **{key: form[key] for key in _CHOICES if form.get(key)}}
    query = html.escape(urlencode(values), quote=True)
    links = " ".join(
        f"<a href='{path}?{query}'>{suffix[1:].upper()}</a>"
        for path, (suffix, _) in DOWNLOADS.items()
    )
    more = (
        f"<p>First {_TABLE_ROWS} of {len(rows)} rows. The CSV file has them all.</p>"
        if len(rows) > _TABLE_ROWS
        else ""
    )
    headings = "".join(f"<th scope='col'>{html.escape(label)}</th>" for label in header)
    body = "".join(
        f"<tr><th scope='row'>{html.escape(name)}</th><td>{count}</td><td>{share}</td></tr>"
        for name, count, share in rows[:_TABLE_ROWS]
    )
    missing = ""
    if breakdown.field.kind == "vintage" and not any(row.vintage for row in breakdown.rows):
        missing = "<p>Choose movies with a release year and a Rating from 1 to 10.</p>"
    title = html.escape(drawing.title)
    extras = (
        f"<p>Download: {links}</p>"
        "<div class='table-scroll' tabindex='0' role='region' aria-label='Scrollable table'>"
        f"<table><caption class='sr-only'>{title}</caption><thead><tr>{headings}</tr></thead>"
        f"<tbody>{body}</tbody></table></div>{more}"
    )
    heading = f"<h2>{title}</h2>"
    if options:
        heading = ""
        extras = (
            f"<details class='chart-data'><summary>Options</summary>{options}{extras}</details>"
        )
    return (
        f"<section id='statistics-chart' style='margin-bottom:1rem;scroll-margin-top:5rem'>{heading}{missing}"
        "<div class='table-scroll' style='background:#fff;max-height:68vh' tabindex='0' role='region' "
        "aria-label='Scrollable chart'>"
        f"{html.raw(render_svg(drawing))}</div>{extras}</section>"
    )
