"""Read-only web health checks. Render repair controls only in the editor request."""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import os
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from PIL import Image, ImageOps

from . import web_html as html
from .catalog import Catalog
from .media import MAX_MEDIA_FILES, MEDIA_PICTURE_EXTENSIONS
from .model import Movie
from .picture_access import PictureAccess
from .presentation import FolderNames
from .title_display import shown_title
from .web_api import MAX_BATCH_MOVIES
from .web_edit import post_form, text_input


@dataclass
class Report:
    duplicates: list[Movie] = field(default_factory=list)
    corrupt: list[Movie] = field(default_factory=list)
    broken: list[Movie] = field(default_factory=list)
    folders: tuple[str, ...] = ()


def inspect(
    catalog: Catalog,
    pictures: PictureAccess,
    progress: Callable[[int, int, str], None] | None = None,
) -> Report:
    report = Report(folders=tuple(folder.name for folder in pictures.folders))
    folder_names = FolderNames()
    seen: set[int] = set()
    for done, movie in enumerate(catalog):
        if progress:
            progress(done, len(catalog), movie.display_title())
        if movie.number in seen:
            report.duplicates.append(movie)
        seen.add(movie.number)
        embedded = movie.extras.get("native_picture_base64")
        if movie.picture and not embedded and pictures.find(movie.picture, folder_names) is None:
            report.broken.append(movie)
        if isinstance(embedded, str) and embedded:
            try:
                base64.b64decode(embedded, validate=True)
            except (ValueError, binascii.Error):
                report.corrupt.append(movie)
    if progress:
        progress(len(catalog), len(catalog), "")
    return report


def page(report: Report, csrf: str, mark: str) -> str:
    def label(movie: Movie) -> str:
        return f"#{movie.number} {html.escape(shown_title(movie))}"

    total = len(report.duplicates) + len(report.corrupt) + len(report.broken)
    body = (
        f"<p>{total} issue{'s' if total != 1 else ''} found:</p>"
        if total
        else "<p>No issues found. The catalog looks healthy.</p>"
    )
    # A moved file can still display through the catalog's filename fallback.
    # Let the collector make these links portable even when all posters load.
    options = "".join(
        f"<option value='{index}'>{index} · {html.escape(folder)}</option>"
        for index, folder in enumerate(report.folders, 1)
    )
    body += post_form(
        "/manage/health",
        csrf,
        mark + "<fieldset><legend>Repair picture links</legend>"
        "<p>Search a folder and its subfolders for missing or moved covers. "
        "Only unique filenames with readable pictures can be linked.</p>"
        "<label>Search in <select name='repair_root'><option value='0'>Catalog folder</option>"
        + options
        + "</select></label>"
        + text_input("repair_folder", "Subfolder (optional)")
        + "<button name='action' value='preview_links'>Preview repairs</button></fieldset>",
    )
    if report.duplicates or report.corrupt:
        body += "<ul>"
        body += "".join(f"<li>Duplicate number: {label(m)}</li>" for m in report.duplicates)
        body += "".join(f"<li>Corrupt embedded picture: {label(m)}</li>" for m in report.corrupt)
        body += "</ul>"
    rows = []
    for movie in report.broken:
        rows.append(
            post_form(
                "/manage/health",
                csrf,
                mark
                + f"<input type='hidden' name='repair_number' value='{movie.number}'>"
                + f"<p>Broken link: <b>{label(movie)}</b> — "
                + f"<code>{html.escape(movie.picture)}</code></p>"
                + text_input(
                    "new_picture",
                    "Replacement path (relative to catalog folder or absolute)",
                    "",
                )
                + "<label>Or upload a replacement to embed"
                + "<input type='file' name='picture' accept='image/*'></label>"
                + "<button>Fix link</button>"
                + " <button name='clear_picture' value='1'>Clear picture</button>",
                attributes="enctype='multipart/form-data'",
            )
        )
    return body + "".join(rows)


def _folder(pictures: PictureAccess, key: str, subfolder: str) -> Path:
    error = "Choose a subfolder inside an approved picture folder."
    part = PureWindowsPath(subfolder.strip())
    if part.anchor or ".." in part.parts or ":" in subfolder:
        raise ValueError(error)
    for index, root in enumerate(pictures.roots()):
        if key == str(index):
            try:
                directory = root.joinpath(*part.parts).resolve(strict=True)
                if directory.is_relative_to(root) and directory.is_dir():
                    return directory
            except (OSError, RuntimeError, ValueError):
                break
    raise ValueError(error)


def _key(filename: str) -> str:
    return unicodedata.normalize("NFC", filename).casefold()


def _index(root: Path) -> dict[str, Path | None]:
    """Fail closed on incomplete scans. Never choose between duplicate names."""
    found: dict[str, Path | None] = {}
    pending = [root]
    visited = 0
    try:
        while pending:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    visited += 1
                    if visited > MAX_MEDIA_FILES:
                        raise ValueError("Too many entries. Choose a smaller picture folder.")
                    path = Path(entry.path)
                    if entry.is_symlink() or not path.resolve().is_relative_to(root):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(path)
                    elif (
                        entry.is_file(follow_symlinks=False)
                        and path.suffix.casefold() in MEDIA_PICTURE_EXTENSIONS
                    ):
                        name = _key(entry.name)
                        found[name] = None if name in found else path
    except (OSError, RuntimeError) as error:
        raise ValueError(
            "Could not read the entire folder. Choose a smaller picture folder."
        ) from error
    return found


@dataclass
class Repairs:
    root: str
    folder: str
    matches: dict[int, tuple[Path, bytes]] = field(default_factory=dict)
    ambiguous: int = 0
    invalid: int = 0
    limited: bool = False

    def selected(self, form: dict[str, str], current: Repairs) -> list[tuple[int, str | Path]]:
        pairs: list[tuple[int, str | Path]] = []
        for number, match in self.matches.items():
            if form.get(f"link_{number}") == "1":
                if current.matches.get(number) != match:
                    raise ValueError("The picture files changed. Preview the changes again.")
                pairs.append((number, match[0]))
        if not pairs:
            raise ValueError("Select at least one repair.")
        return pairs


def repairs(
    catalog: Catalog,
    pictures: PictureAccess,
    root: str,
    folder: str,
    read_image: Callable[[Movie], bytes],
) -> Repairs:
    candidates = _index(_folder(pictures, root, folder))
    plan = Repairs(root, folder)
    home = pictures.roots()[0]
    names = FolderNames()
    for movie in catalog:
        if not movie.picture or movie.extras.get("native_picture_base64"):
            continue
        link = movie.picture.strip().strip('"')
        key = _key(PureWindowsPath(link).name)
        if key not in candidates:
            continue
        existing = home / Path(link.replace("\\", "/"))
        if pictures.allows(existing) and existing.is_file():
            continue
        path = candidates[key]
        if path is None:
            plan.ambiguous += 1
            continue
        # A previous move may already be resolved by AMC's case or basename fallback.
        # Only normalize those links if the same image is still the unique match.
        resolved = pictures.find(link, names)
        if resolved is not None and resolved != path:
            continue
        if not pictures.allows(path):
            continue
        if len(plan.matches) >= MAX_BATCH_MOVIES:
            plan.limited = True
            break
        replacement = path.relative_to(home) if path.is_relative_to(home) else path
        try:
            digest = hashlib.sha256(read_image(Movie(picture=str(replacement)))).digest()
        except (ValueError, OSError):
            plan.invalid += 1
            continue
        plan.matches[movie.number] = replacement, digest
    return plan


def thumbnail(data: bytes, digest: bytes) -> bytes:
    """Only show the image reviewed in this editor's preview."""
    if hashlib.sha256(data).digest() != digest:
        raise ValueError("The picture files changed. Preview the changes again.")
    output = io.BytesIO()
    with Image.open(io.BytesIO(data)) as original:
        original.thumbnail((240, 240))
        ImageOps.exif_transpose(original).convert("RGB").save(output, "JPEG", quality=83)
    return output.getvalue()


def review(plan: Repairs, catalog: Catalog, csrf: str, token: str) -> str:
    body = (
        f"<p>Matching covers: <b>{len(plan.matches)}</b> · "
        f"{html.shown('Ambiguous')}: {plan.ambiguous} · {html.shown('Unreadable')}: {plan.invalid}</p>"
        "<p>Only links change. The image files stay in place.</p>"
    )
    if plan.limited:
        body += "<p>Run another preview after applying these repairs to review more movies.</p>"
    back = "<a href='/manage/health'>Back to catalog health</a>"
    if not plan.matches:
        return body + back
    rows = []
    for number, (path, _) in plan.matches.items():
        movie = catalog.get(number)
        rows.append(
            f"<tr><td><img loading='lazy' alt='' src='/manage/health?thumbnail={number}&amp;preview={token}'></td>"
            f"<td><label><input type='checkbox' name='link_{number}' value='1' checked> "
            f"#{number} {html.escape(shown_title(movie))}</label></td>"
            f"<td>{html.escape(movie.picture)}</td><td>{html.escape(str(path))}</td></tr>"
        )
    return body + post_form(
        "/manage/health",
        csrf,
        f"<input type='hidden' name='preview' value='{token}'>"
        "<div class='table-scroll'><table><thead><tr><th>Picture</th><th>Movie</th>"
        "<th>Current link</th><th>Replacement</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
        "<button name='action' value='apply_links'>Apply selected repairs</button> " + back,
        attributes="class='link-repairs'",
    )


TEXTS = (
    "Select visible",
    "Clear visible",
    "Invert visible",
    "Filter repairs",
    "Selected",
    "Visible",
)
CSS = """
.repair-tools {display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin-block:.6rem}
.repair-tools output {font-weight:600}
.link-repairs table {width:100%;table-layout:fixed}
.link-repairs th:first-child {width:6rem}
.link-repairs td {overflow-wrap:anywhere;white-space:normal}
.link-repairs tr:has(input:checked) td {background:var(--tint)}
.link-repairs img {width:5rem;height:6.5rem;object-fit:contain}
@media(max-width:680px){
  .link-repairs :is(table,tbody) {display:block}
  .link-repairs thead {position:absolute;width:1px;height:1px;overflow:hidden}
  .link-repairs tr {display:grid;grid-template-columns:6rem minmax(0,1fr);margin-block:.5rem;border:1px solid var(--line)}
  .link-repairs tr[hidden] {display:none}
  .link-repairs td:first-child {grid-row:span 3}
  .link-repairs td:nth-child(n+3)::before {content:attr(data-heading) " · ";font-weight:bold}
}
"""
SCRIPT = """
for (const form of document.querySelectorAll(".link-repairs")) {
  const panel = document.createElement("div"), output=document.createElement("output");
  const rows=[...form.querySelectorAll("tbody tr")];
  const apply=form.querySelector("[value=apply_links]");
  const search=document.createElement("input");
  panel.className="repair-tools";
  search.type="search";
  search.placeholder=say("Filter repairs");
  search.setAttribute("aria-label",search.placeholder);
  const box=row=>row.querySelector("input");
  function refresh(){
    const filter=search.value.toLowerCase().trim();
    let selected=0,visible=0,outside=0;
    for(const row of rows){
      row.hidden=!row.textContent.toLowerCase().includes(filter);
      if(!row.hidden) visible++;
      if(box(row).checked) {
        selected++;
        if(row.hidden) outside++;
      }
    }
    output.textContent=say("Selected")+" "+selected+" / "+rows.length+" · "+say("Visible")+" "+visible;
    if(outside) output.textContent+=" · "+say("{count} out of view",{count:outside});
    apply.disabled=!selected;
  }
  panel.append(search);
  for (const [label,change] of [["Select visible",()=>true],["Clear visible",()=>false],["Invert visible",checked=>!checked]]) {
    panel.append(desktopButton(say(label),()=>{
      for(const row of rows) if(!row.hidden) box(row).checked=change(box(row).checked);
      refresh();
    }));
  }
  panel.append(output);
  form.querySelector(".table-scroll").before(panel);
  for(const td of form.querySelectorAll("tbody td:nth-child(n+3)")) {
    td.dataset.heading=form.querySelector("thead tr").cells[td.cellIndex].textContent;
  }
  search.oninput=refresh;
  search.onkeydown=event=>{if(event.key==="Enter") event.preventDefault();};
  form.addEventListener("change",refresh);
  refresh();
}
"""
