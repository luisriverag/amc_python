"""Review three catalogs and package synchronized copies without editing the originals."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from . import web_html as html
from .application import CatalogService
from .sync import SyncReview
from .sync_records import describe
from .sync_review import Difference
from .web_edit import form_revision, post_form
from .web_workflows import Upload
from .write_guard import revision


def upload_form(csrf: str) -> str:
    return post_form(
        "/manage/sync",
        csrf,
        "<fieldset><legend>Sync uploaded copies</legend>"
        "<p>Download both working copies and the updated common copy as a ZIP. "
        "The server catalog stays unchanged. Linked pictures are not included.</p>"
        "<label>Other working copy <input type='file' name='other' accept='.amc,.json' required></label>"
        "<label>Common copy <input type='file' name='common' accept='.amc,.json' required></label>"
        "<button name='action' value='upload'>Compare uploads</button></fieldset>",
        attributes="enctype='multipart/form-data'",
    )


@contextmanager
def uploaded_review(service: CatalogService, uploads: Mapping[str, Upload]) -> Iterator[SyncReview]:
    if set(uploads) != {"other", "common"}:
        raise ValueError("Choose both the other working copy and the common copy.")
    with TemporaryDirectory(prefix="amc-sync-") as directory:
        root = Path(directory)
        local = root / ("local" + service.path.suffix.lower())
        copyfile(service.path, local)
        if revision(service.path) != service.file_revision:
            raise ValueError("The catalog changed. Preview the changes again.")
        files = {}
        for role in ("other", "common"):
            upload = uploads[role]
            suffix = Path(upload.name).suffix.lower()
            if suffix not in {".json", ".amc"} or not upload.data:
                raise ValueError("Choose a nonempty AMC or JSON catalog.")
            files[role] = root / (role + suffix)
            files[role].write_bytes(upload.data)
        # Compare link strings only. An upload cannot grant access to server files.
        yield SyncReview(
            CatalogService(local),
            files["other"],
            files["common"],
            keep_links=True,
            allow_manual=True,
        )


_PAGE_SIZE = 100


def _fingerprint(rows: list[Difference]) -> str:
    """Bind compact choice positions to exact reviewed fields and allowed values."""
    return form_revision([(row.key, row.options) for row in rows])


def _pairs(value: str) -> list[tuple[int | None, int, int]]:
    result = []
    for item in value.split():
        base, local, incoming = item.split(",")
        result.append((int(base) if base else None, int(local), int(incoming)))
    if len(result) > 1000:
        raise ValueError("Too many manual pairs.")
    return result


def _shared(review: SyncReview) -> bool:
    local, remote, base = review.sides
    return bool(local.movies.keys() & remote.movies.keys() & base.movies.keys())


def review_choices(review: SyncReview, form: Mapping[str, str]) -> dict[str, str]:
    """Rebuild the comparison and validate choices on every navigation and write."""
    pairs = _pairs(form.get("pairs", ""))
    if pairs:
        review.pair_many(pairs)
    if form.get("action") in {"apply", "download", "suggest"} and not pairs and not _shared(review):
        raise ValueError("No shared IDs. Check the common base or review matches manually.")
    rows = review.open_rows
    choices: dict[str, str] = {}
    if "decisions" in form:
        saved = form["decisions"]
        if len(saved) != len(rows) or form.get("fields") != _fingerprint(rows):
            raise ValueError("Compare the catalogs again.")
        for row, digit in zip(rows, saved, strict=True):
            if digit not in "0123456789" or int(digit) > len(row.options):
                raise ValueError("Compare the catalogs again.")
            if digit != "0":
                choices[row.key] = row.options[int(digit) - 1]
    by_key = {row.key: row for row in rows}
    for name, value in form.items():
        if not name.startswith("choice_"):
            continue
        key = name.removeprefix("choice_")
        if key not in by_key or (value and value not in by_key[key].options):
            raise ValueError("Compare the catalogs again.")
        if value:
            choices[key] = value
        else:
            choices.pop(key, None)
    if form.get("action") == "pair":
        if not form.get("local_number") or not form.get("other_number"):
            raise ValueError("Select a movie of this copy and one of the other copy.")
        left = int(form.get("local_number", ""))
        right = int(form.get("other_number", ""))
        common = form.get("common_number", "")
        if len(pairs) >= 1000:
            raise ValueError("Too many manual pairs.")
        if not common and (
            str(left) not in review.sides[0].ids or str(right) not in review.sides[1].ids
        ):
            raise ValueError("Select a movie of this copy and one of the other copy.")
        review.pair_movies(
            int(common) if common else review.common_number(left, right), left, right
        )
    elif form.get("action") == "unpair":
        left = int(form.get("remove_pair", ""))
        if left not in {item[1] for item in pairs}:
            raise ValueError("This movie is not in a manual pair.")
        review.unpair(left)
    elif form.get("action") == "suggest":
        for row in rows:
            if row.suggested:
                choices.setdefault(row.key, row.suggested)
    return {
        r.key: choices[r.key]
        for r in review.open_rows
        if r.key in choices and by_key.get(r.key) == r
    }


def _pair_controls(review: SyncReview) -> str:
    triples = review.pairs
    encoded = " ".join(f"{base or ''},{local},{incoming}" for base, local, incoming in triples)
    body = f"<input type='hidden' name='pairs' value='{encoded}'><details><summary>Pairs <span>({len(triples)})</span></summary>"
    for key, label in (("local", "This copy"), ("other", "Other copy"), ("common", "Common copy")):
        body += f"<label>{html.shown(label)} <input type='number' min='1' name='{key}_number' placeholder='Movie number'></label>"
    body += "<button name='action' value='pair'>Pair Movies</button>"
    if triples:
        body += "<select name='remove_pair' aria-label='Pairs'>"
        for common, local, incoming in triples:
            title = review.left.catalog.get(local).display_title()
            body += f"<option value='{local}'>#{local} ↔ #{incoming} ({common or '—'}) {html.escape(title)}</option>"
        body += "</select><button name='action' value='unpair'>Separate Pair</button>"
    return body + "</details>"


def _review_row(row: Difference, choice: str) -> str:
    number = f"#{row.left or '—'} ↔ #{row.right or '—'}"
    label = f"{number} {row.title} — {row.field}: {row.status}"
    options = "<option value=''>Skip</option>" + "".join(
        f"<option value='{html.escape(value)}'{' selected' if value == choice else ''}>"
        f"{html.shown(value)}</option>"
        for value in row.options
    )
    values = "".join(
        f"<td>{html.escape(describe(value))}</td>" for value in (row.current, row.incoming)
    )
    changes = "".join(
        f"<li>{html.escape(c.field)} · {html.escape(describe(c.base))} → {html.escape(describe(c.value))}</li>"
        for c in row.changes
    )
    details = f"<details><summary>Common copy</summary>{html.escape(describe(row.base))}"
    if changes:
        details += f"<ul>{changes}</ul>"
    if row.field == "movie_id":
        details += "<p>Choose Both to remember this pair with one persistent ID.</p>"
    if row.values:
        details += html.shown("Movies with a value in this field: {count}", count=row.values)
    if row.borrower:
        details += html.shown("Warning: this movie is lent to {name}.", name=row.borrower)
    return (
        f"<tr><th scope='row'>{number} {html.escape(row.title)}<br>{html.escape(row.field)} · {html.shown(row.status)}"
        f"{details}</details></th>{values}<td><select aria-label='{html.escape(label)}' name='choice_{html.escape(row.key)}'>"
        f"{options}</select></td></tr>"
    )


def comparison_form(
    review: SyncReview,
    csrf: str,
    token: str = "",
    *,
    form: Mapping[str, str] | None = None,
    choices: dict[str, str] | None = None,
) -> str:
    rows = review.open_rows
    notes = "".join(f"<li>{html.shown(n.text, **dict(n.values))}</li>" for n in review.notes())
    excluded = (
        f"<details><summary>Not compared</summary><ul>{notes}</ul></details>" if notes else ""
    )
    if not rows and not review.pairs:
        return "<p>The two copies are identical — nothing to sync.</p>" + excluded
    if token:
        hidden = f"<input type='hidden' name='preview' value='{token}'>"
        button = "<button name='action' value='download'>Download synchronized copies</button>"
    else:
        hidden = "".join(
            f"<input type='hidden' name='{key}' value='{html.escape(str(value))}'>"
            for key, value in (
                ("other", review.right.path),
                ("common", review.base.path),
                ("revision", form_revision(review.revisions)),
            )
        )
        button = "<button name='action' value='apply'>Apply sync</button>"
    form = form or {}
    shared = _shared(review)
    if not shared and not review.pairs:
        hidden += (
            "<p role='alert'>No shared IDs. Check the common base or review matches manually.</p>"
        )
    if choices is None:
        # Never select changes on a page the editor has not yet visited.
        choices = {
            row.key: row.suggested
            for row in rows
            if row.suggested and shared and len(rows) <= _PAGE_SIZE
        }
    decisions = "".join(
        str(row.options.index(choices[row.key]) + 1) if row.key in choices else "0" for row in rows
    )
    hidden += f"<input type='hidden' name='decisions' value='{decisions}'><input type='hidden' name='fields' value='{_fingerprint(rows)}'>"
    status = form.get("status", "")
    term = form.get("find", "").strip().casefold()
    filtered = [
        r
        for r in rows
        if (not status or r.status == status)
        and (not term or term in f"{r.left} {r.right} {r.title} {r.field}".casefold())
    ]
    pages = max(1, (len(filtered) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    action = form.get("action", "")
    page = int(form.get("page", "1")) + {"next": 1, "previous": -1}.get(action, 0)
    page = max(1, min(pages, page)) if action in ("next", "previous", "go") else 1
    options = "".join(
        f"<option value='{html.escape(s)}'{' selected' if status == s else ''}>{html.shown(s)} ({count})</option>"
        for s, count in review.counts().items()
    )
    filters = (
        "<label>Show <select name='status'><option value=''>All differences</option>"
        + options
        + "</select></label>"
        f"<label>Find <input type='search' name='find' value='{html.escape(term)}'></label>"
        "<button name='action' value='filter'>Filter</button>"
        f"<span>{len(filtered)} / {len(rows)}</span>"
        f"<button name='action' value='previous'{' disabled' if page == 1 else ''}>Previous page</button>"
        f"<label>Page <input type='number' min='1' max='{pages}' name='page' value='{page}'> / {pages}</label>"
        "<button name='action' value='go'>Go</button>"
        f"<button name='action' value='next'{' disabled' if page == pages else ''}>Next page</button>"
    )
    body = "".join(
        _review_row(row, choices.get(row.key, ""))
        for row in filtered[(page - 1) * _PAGE_SIZE : page * _PAGE_SIZE]
    )
    visible = filtered[(page - 1) * _PAGE_SIZE : page * _PAGE_SIZE]
    others = len(choices) - sum(row.key in choices for row in visible)
    return post_form(
        "/manage/sync",
        csrf,
        hidden
        + filters
        + _pair_controls(review)
        + excluded
        + "<div class='table-scroll'><table><thead><tr>"
        "<th>Change</th><th>Local</th><th>Incoming</th><th>Choice</th>"
        "</tr></thead><tbody>" + body + "</tbody></table></div>"
        "<button name='action' value='suggest'>Use suggestions on all pages</button>"
        f"<output data-others='{others}'>Selected <b>{len(choices)}</b> / {len(rows)}</output>"
        + button,
        attributes="class='workflow-form sync-review'",
    )


def sync_archive(review: SyncReview, choices: dict[str, str]) -> bytes:
    review.apply(choices)
    review.save_common_copy()
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for service in review.services:
            archive.write(service.path, service.path.name)
    return output.getvalue()
