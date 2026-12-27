"""Review incoming movies without changing the order used to match and import them."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import islice

from . import web_html as html
from .catalog import Catalog
from .import_plan import ImportPlan, find_matches
from .model import Movie
from .title_display import shown_title
from .web_edit import post_form
from .web_remember import REMEMBERED
from .web_sqlite import QUERY_FIELDS

_LIMIT = 500


def row_options(policy: dict[str, str], incoming: Catalog) -> dict[str, str] | None:
    """Keep only merge choices needed to calculate a new preview from staged rows."""
    if (
        len(incoming) > _LIMIT
        or policy.get("mode") == "replace"
        or policy.get("collision") == "error"
    ):
        return None
    keys = (
        "collision",
        "metadata",
        "match",
        "no_extras",
        "update_fields",
        "clear_blank",
        "extras_existing",
        "pictures",
        "extra_pictures",
    )
    return {key: policy[key] for key in keys if key in policy}


def revise(
    options: dict[str, str] | None, incoming: Catalog, form: dict[str, str]
) -> dict[str, str]:
    if options is None:
        raise ValueError("This preview expired. Preview the changes again.")
    selected = [str(n) for n in range(1, len(incoming) + 1) if form.get(f"row_{n}") == "1"]
    if not selected:
        raise ValueError("Select one or more movies on the current page.")
    return {**options, "rows": ",".join(selected)}


def reload_form(kind: str, csrf: str, token: str, options: dict[str, str]) -> str:
    """Preserve reading settings, never raw uploads, account or API credentials."""
    names = (
        *REMEMBERED[kind],
        "remember",
        "background",
        "query_from",
        "query_where",
        "rows",
        *QUERY_FIELDS,
    )
    settings = "".join(
        f"<input type='hidden' name='{name}' value='{html.escape(options[name])}'>"
        for name in names
        if name in options
    )
    upload = (
        "<label>Catalog file <input type='file' name='catalog' required></label>"
        if kind == "import" and not options.get("sqlite_source")
        else ""
    )
    return post_form(
        f"/manage/{kind}",
        csrf,
        f"<input type='hidden' name='reload_preview' value='{token}'>"
        + settings
        + upload
        + "<button>Reload</button>",
        attributes="enctype='multipart/form-data' class='workflow-form'",
    )


def table(
    incoming: Catalog,
    csrf: str,
    token: str,
    plan: ImportPlan | None = None,
    editable: bool = False,
    current: Catalog | None = None,
    picture_controls: str = "",
) -> str:
    selected = plan.rows if plan else None
    matches = (
        find_matches(current, incoming, plan.match if plan else "number")
        if editable and current is not None
        else []
    )
    rows = []
    visible: Iterator[tuple[int, Movie]]
    indexed = enumerate(incoming)
    if len(incoming) > _LIMIT and selected is not None:
        # A requested range can begin beyond the preview window.
        visible = ((i, movie) for i, movie in indexed if i in selected)
    else:
        visible = iter(indexed)
    for index, movie in islice(visible, _LIMIT):
        number = index + 1
        checked = " checked" if selected is None or index in selected else ""
        box = (
            f"<input type='checkbox' name='row_{number}' value='1' disabled{checked}> "
            if editable or selected is not None
            else ""
        )
        existing = f" data-existing='{int(bool(matches[index]))}'" if matches else ""
        rows.append(
            f"<tr data-source='{number}'{existing}><td><label>{box}{number}</label></td>"
            f"<td>{html.escape(shown_title(movie))}</td><td>{movie.year or ''}</td>"
            f"<td>{html.escape(movie.director)}</td><td>{html.escape(movie.file_path)}</td></tr>"
        )
    body = f"<input type='hidden' name='preview' value='{token}'>"
    if rows:
        headings = "".join(
            f"<th scope='col'>{label}</th>"
            for label in ("Source row", "Movie", "Year", "Director", "Path")
        )
        bulk = (
            "<label>Search rows <input type='search' data-row-filter></label>"
            "<button type='button' data-mark='visible'>Check matches</button>"
            "<button type='button' data-mark='hide'>Uncheck matches</button>"
            "<button type='button' data-mark='all'>Check all</button>"
            "<button type='button' data-mark='none'>Check none</button>"
            "<button type='button' data-mark='existing'>Check existing movies</button>"
            "<button type='button' data-mark='exclude'>Uncheck existing movies</button>"
            if matches
            else ""
        )
        body += (
            "<div data-review-tools hidden><button type='button' data-size>Auto size columns</button>"
            "<button type='button' data-reset>Reset columns</button>" + bulk + "</div>"
            "<div class='table-scroll' tabindex='0'><table id='import-review'>"
            "<caption class='sr-only'>Preview movies</caption>"
            f"<thead><tr>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
        )
        count = len(selected) if selected is not None else len(incoming)
        if count > _LIMIT:
            body += f"<p>{count - _LIMIT} more movies</p>"
        if editable:
            body += (
                "<button formaction='/manage/import' name='revise' value='1' hidden>"
                "Preview selected rows</button>"
            )
    return post_form(
        "/manage/apply",
        csrf,
        body + picture_controls + "<button data-apply>Apply changes</button>",
        attributes="id='import-review-form'",
    )


REVIEW_CSS = """
#import-review-form {display:block;min-width:0}
#import-review-form .table-scroll {max-height:60vh;margin:.65rem 0}
#import-review thead {position:sticky;top:0;z-index:1}
#import-review th button {background:none;color:inherit;border:0;padding:.3rem;white-space:nowrap}
#import-review th button::after {content:" ↕"}
#import-review th[aria-sort=ascending] button::after {content:" ↑"}
#import-review th[aria-sort=descending] button::after {content:" ↓"}
#import-review td:first-child {white-space:nowrap}
#import-review.fit {width:max-content}
#import-review.fit td {white-space:nowrap}
"""

REVIEW_SCRIPT = """
const reviewTable = document.getElementById("import-review");
if (reviewTable) {
  const form = reviewTable.closest("form");
  const tools = form.querySelector("[data-review-tools]");
  tools.hidden = false;
  const body = reviewTable.tBodies[0];
  const rows = Array.from(body.rows);
  const headers = Array.from(reviewTable.tHead.rows[0].cells);
  const compare = new Intl.Collator(document.documentElement.lang || undefined,
                                    {numeric:true, sensitivity:"base"});
  function sort(column, ascending) {
    headers.forEach(header => header.removeAttribute("aria-sort"));
    headers[column].setAttribute("aria-sort", ascending ? "ascending" : "descending");
    const values = rows.map(row => ({row, value:row.cells[column].textContent.trim()}));
    values.sort((a,b) => (ascending ? 1 : -1) * compare.compare(a.value,b.value));
    const fragment = document.createDocumentFragment();
    for (const item of values) fragment.append(item.row);
    body.append(fragment);
    reviewTable.parentElement.scrollTop = 0;
  }
  headers.forEach((header, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = header.textContent;
    button.onclick = () => sort(index, header.getAttribute("aria-sort") !== "ascending");
    header.replaceChildren(button);
  });
  headers[0].setAttribute("aria-sort", "ascending");
  tools.querySelector("[data-size]").onclick = () => reviewTable.classList.add("fit");
  tools.querySelector("[data-reset]").onclick = () => {
    reviewTable.classList.remove("fit");
    sort(0, true);
    reviewTable.parentElement.scrollLeft = 0;
  };
  const revise = form.querySelector("[name=revise]");
  if (revise) {
    const boxes = Array.from(reviewTable.querySelectorAll("input[type=checkbox]"));
    boxes.forEach(box => box.disabled = false);
    function updateReview() {
      const changed = boxes.some(box => box.checked !== box.defaultChecked);
      form.querySelector("[data-apply]").hidden = changed;
      revise.hidden = !changed;
      revise.disabled = !boxes.some(box => box.checked);
    }
    const filter = tools.querySelector("[data-row-filter]");
    if (filter) filter.oninput = () => {
      const term = filter.value.toLowerCase().trim();
      for (const row of rows)
        row.hidden = !Array.from(row.cells).some(cell => cell.textContent.toLowerCase().includes(term));
    };
    let anchor = null;
    boxes.forEach(box => box.onclick = event => {
      if (event.shiftKey && anchor) {
        const a = anchor.closest("tr").sectionRowIndex, b = box.closest("tr").sectionRowIndex;
        for (const row of Array.from(body.rows).slice(Math.min(a,b),Math.max(a,b)+1))
          if (!row.hidden) row.querySelector("input").checked = box.checked;
      }
      anchor = box;
    });
    tools.querySelectorAll("[data-mark]").forEach(button => {
      button.onclick = () => {
        const mode = button.dataset.mark;
        for (const box of boxes) {
          if (mode === "visible" || mode === "hide") {
            if (!box.closest("tr").hidden) box.checked = mode === "visible";
          } else if (mode === "all" || mode === "none" || box.closest("tr").dataset.existing === "1")
            box.checked = mode === "all" || mode === "existing";
        }
        updateReview();
      };
    });
    form.addEventListener("change", updateReview);
    updateReview();
  }
}
"""
