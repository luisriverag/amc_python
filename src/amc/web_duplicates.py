"""Review a duplicate group before archiving the other copies."""

from . import web_html as html
from .application import CatalogService
from .maintenance import PROTECTED, merge_preview
from .model import Movie
from .title_display import shown_title
from .web_edit import post_form

_PATH = "/manage/duplicates"


def groups_page(service: CatalogService, csrf: str) -> str:
    sections = []
    for group in service.duplicate_review_groups():
        options = "".join(
            f"<option value='{movie.number}'>#{movie.number} "
            f"{html.escape(movie.original_title or shown_title(movie))}</option>"
            for movie in group
        )
        controls = post_form(
            _PATH,
            csrf,
            f"<input type='hidden' name='group' value='{service.duplicate_group_key(group)}'>"
            f"<label>Keep <select name='keep'>{options}</select></label>"
            "<button name='action' value='compare'>Compare fields</button>"
            "<button name='action' value='dismiss'>Dismiss group</button>",
        )
        sections.append(
            f"<section><h2>{html.escape(shown_title(group[0]))}</h2>{controls}</section>"
        )
    return "".join(sections) or "<p>No duplicate groups to review.</p>"


def _value(movie: Movie, field: str) -> str:
    value = getattr(movie, field)
    return html.escape(str(value)) if value not in ("", None) else "—"


def review(service: CatalogService, csrf: str, form: dict[str, str]) -> str | None:
    action = form.get("action")
    if action not in {"compare", "preview", "merge", "dismiss"}:
        raise ValueError("Choose merge or dismiss.")
    key, keep = form.get("group", ""), int(form.get("keep", "0"))
    if action == "dismiss":
        service.review_duplicate_group(key, keep=keep, dismiss=True)
        return None
    group = next(
        (g for g in service.duplicate_review_groups() if service.duplicate_group_key(g) == key),
        None,
    )
    if not group:
        raise ValueError("This duplicate group has changed. Review it again.")
    choices = {k[5:]: int(v) for k, v in form.items() if k.startswith("from_")}
    result = merge_preview(group, keep, choices)
    if action == "merge":
        if form.get("confirm") != "yes":
            raise ValueError("Confirm removal before continuing.")
        service.review_duplicate_group(key, keep=keep, choices=choices)
        return None
    primary = next(m for m in group if m.number == keep)
    rows = []
    for field in primary.to_dict():
        if field in PROTECTED or all(getattr(m, field) == getattr(primary, field) for m in group):
            continue
        label = html.shown(field.replace("_", " ").capitalize())
        if action == "compare" and field not in choices and getattr(primary, field) in ("", None):
            choices[field] = next(m.number for m in group if getattr(m, field) not in ("", None))
        selected = choices.get(field, keep)
        options = "".join(
            f"<option value='{m.number}'{' selected' if m.number == selected else ''}>"
            f"#{m.number} · {_value(m, field)}</option>"
            for m in group
        )
        donor = f"<select aria-label='{label}' name='from_{field}'>{options}</select>"
        if action == "preview":
            donor = f"#{selected}<input type='hidden' name='from_{field}' value='{selected}'>"
        rows.append(
            f"<tr><th scope='row'>{label}</th><td data-label='{html.shown('Keep')}'>{_value(primary, field)}</td><td data-label='{html.shown('Source')}'>{donor}</td>"
            + (
                f"<td data-label='{html.shown('Result')}'>{_value(result, field)}</td></tr>"
                if action == "preview"
                else "</tr>"
            )
        )
    body = (
        f"<input type='hidden' name='group' value='{key}'><input type='hidden' name='keep' value='{keep}'>"
        f"<h2>{html.shown('Keep #{number}', number=keep)} · {html.escape(shown_title(primary))}</h2>"
        "<p>Pictures, Extras, custom values and loan state stay with the retained record.</p>"
    )
    if rows:
        body += (
            f"<div class='table-scroll'><table><thead><tr><th>Field</th><th>Keep</th><th>Source</th>"
            f"{'<th>Result</th>' if action == 'preview' else ''}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
        )
    else:
        body += "<p>No differing fields to choose.</p>"
    if action == "preview":
        body += (
            f"<label><input type='checkbox' required name='confirm' value='yes'> {html.shown('Archive {count} other record(s)', count=len(group) - 1)}</label>"
            "<button name='action' value='merge'>Merge copies</button>"
            "<button name='action' value='compare' formnovalidate>Change choices</button>"
        )
    else:
        body += "<button name='action' value='preview'>Preview merge</button>"
    return post_form(
        _PATH,
        csrf,
        body + f"<a href='{_PATH}'>Cancel</a>",
        attributes="class='workflow-form duplicate-review'",
    )


CSS = """
.duplicate-review {display:flex;gap:.75rem;align-items:center}
.duplicate-review h2,.duplicate-review p {flex-basis:100%;margin:.3rem 0}
.duplicate-review button:first-of-type {background:var(--accent);color:white}
.duplicate-review .table-scroll {width:100%;min-width:0;max-height:58vh}
.duplicate-review table {width:100%;table-layout:fixed}
.duplicate-review tbody {white-space:pre-wrap;overflow-wrap:anywhere}
.duplicate-review select {width:100%;min-width:0}
.duplicate-review thead {position:sticky;top:0;z-index:1}
.duplicate-review td:last-child:not(:has(select)) {font-weight:600}
@media(max-width:700px) {
  .duplicate-review thead {display:none}
  .duplicate-review :is(table,tbody,tr,th) {display:block}
  .duplicate-review td {display:grid;grid-template-columns:5rem minmax(0,1fr);align-items:center}
  .duplicate-review td::before {content:attr(data-label);font-size:.875rem;font-weight:600;color:var(--accent)}
}
"""
