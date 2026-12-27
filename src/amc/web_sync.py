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
        yield SyncReview(CatalogService(local), files["other"], files["common"], keep_links=True)


def comparison_form(review: SyncReview, csrf: str, token: str = "") -> str:
    rows = review.open_rows
    if not rows:
        return "<p>The two copies are identical — nothing to sync.</p>"
    if len(rows) > 990:
        raise ValueError("Too many changes for a web form. Use the desktop sync tool.")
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
    body = []
    for row in rows:
        label = f"#{row.left} " if row.left else ""
        label += f"{row.title} — {row.field}: {row.status}"
        options = "<option value=''>Skip</option>" + "".join(
            f"<option value='{html.escape(choice)}'{' selected' if choice == row.suggested else ''}>"
            f"{html.shown(choice)}</option>"
            for choice in row.options
        )
        values = "".join(
            f"<td>{html.escape(describe(value))}</td>" for value in (row.current, row.incoming)
        )
        body.append(
            f"<tr><th scope='row'>{html.escape(label)}</th>{values}"
            f"<td><select aria-label='{html.escape(label)}' name='choice_{html.escape(row.key)}'>"
            f"{options}</select></td></tr>"
        )
    return post_form(
        "/manage/sync",
        csrf,
        hidden + "<div style='overflow:auto;max-width:100%'><table><thead><tr>"
        "<th>Change</th><th>Local</th><th>Incoming</th><th>Choice</th>"
        "</tr></thead><tbody>" + "".join(body) + "</tbody></table></div>" + button,
    )


def sync_archive(review: SyncReview, choices: dict[str, str]) -> bytes:
    review.apply(choices)
    review.save_common_copy()
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for service in review.services:
            archive.write(service.path, service.path.name)
    return output.getvalue()
