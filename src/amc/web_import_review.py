"""Review incoming movies without changing the order used to match and import them."""

from __future__ import annotations

import json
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
    if policy.get("mode") == "replace" or policy.get("collision") == "error":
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
    if "row_mask" in form:
        mask = form["row_mask"]
        if len(mask) != len(incoming) or set(mask) - {"0", "1"}:
            raise ValueError("Invalid form submission")
        selected = [str(n) for n, checked in enumerate(mask, 1) if checked == "1"]
    else:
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
    paged = bool(matches) and len(incoming) > _LIMIT
    rows = []
    visible: Iterator[tuple[int, Movie]]
    indexed = enumerate(incoming)
    if len(incoming) > _LIMIT and selected is not None:
        # A requested range can begin beyond the preview window.
        visible = ((i, movie) for i, movie in indexed if i in selected)
    else:
        visible = iter(indexed)
    for index, movie in islice(visible, 100 if paged else _LIMIT):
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
        if paged:
            # One compact decision per original source position, independent of
            # display order. Never submit the movie text or trust it for import.
            records = [
                (
                    i + 1,
                    shown_title(movie),
                    movie.year or "",
                    movie.director,
                    movie.file_path,
                    bool(matches[i]),
                    selected is None or i in selected,
                )
                for i, movie in enumerate(incoming)
            ]
            data = html.escape(json.dumps(records, ensure_ascii=False, separators=(",", ":")))
            bulk += (
                f"<input type='hidden' data-import-items value='{data}'>"
                "<input type='hidden' name='row_mask'>"
                "<span data-pages><button type='button' data-back>Previous page</button>"
                "<label>Page <input type='number' min='1' value='1'></label>"
                "<button type='button' data-go>Go</button>"
                "<button type='button' data-next>Next page</button>"
                "<output aria-live='polite'></output></span>"
            )
        body += (
            "<div data-review-tools hidden><button type='button' data-size>Auto size columns</button>"
            "<button type='button' data-reset>Reset columns</button>" + bulk + "</div>"
            "<div class='table-scroll' tabindex='0'><table id='import-review'>"
            "<caption class='sr-only'>Preview movies</caption>"
            f"<thead><tr>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
        )
        count = len(selected) if selected is not None else len(incoming)
        if count > _LIMIT and not paged:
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
.sync-review details {flex:1 1 14rem;min-width:0;overflow-wrap:anywhere}
.sync-review .table-scroll {width:100%;max-height:58vh;overflow:auto}
.sync-review thead {position:sticky;top:0;z-index:1}
.sync-review :is(td,th) {min-width:9rem;max-width:28rem;vertical-align:top;white-space:pre-wrap;overflow-wrap:anywhere}
.sync-review input[type=number],#import-review-form [data-pages] input {width:6rem}
#import-review-form :is([data-review-tools],[data-pages]) {display:flex;flex-wrap:wrap;align-items:center;gap:.45rem}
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
for (const form of document.querySelectorAll("form.sync-review")) {
  const count=form.querySelector("output[data-others]");
  const update=()=>{
    count.querySelector("b").textContent=Number(count.dataset.others)+
      Array.from(form.querySelectorAll("select[name^=choice_]")).filter(item=>item.value).length;
  };
  form.addEventListener("change",update);
  update();
}
function pagedImport(table,items) {
  const form=table.closest("form");
  const tools=form.querySelector("[data-review-tools]");
  tools.hidden=false;
  const body=table.tBodies[0];
  const headings=Array.from(table.tHead.rows[0].cells);
  const pager=tools.querySelector("[data-pages]");
  const page=pager.querySelector("input");
  const previous=pager.querySelector("[data-back]");
  const next=pager.querySelector("[data-next]");
  const count=pager.querySelector("output");
  const sortBy=new Intl.Collator(document.documentElement.lang || undefined,{numeric:true,sensitivity:"base"});
  const selected=items.map(item=>item[6]);
  const filter=tools.querySelector("[data-row-filter]");
  const revise=form.querySelector("[name=revise]");
  const mask=form.querySelector("[name=row_mask]");
  const size=100;
  let visible=items.slice(), anchor=null, current=1;
  function refresh() {
    const changed=items.some(item=>item[6]!==selected[item[0]-1]);
    const total=selected.filter(Boolean).length;
    form.querySelector("[data-apply]").hidden=changed;
    revise.hidden=!changed;
    revise.disabled=!total;
    count.textContent=current+" / "+page.max+" · "+total+" / "+items.length+" ✓ · "+visible.length+" ⌕";
  }
  function draw(target) {
    const pages=Math.max(1,Math.ceil(visible.length/size));
    current=Math.min(pages,Math.max(1,Math.floor(target)||1));
    previous.disabled=current===1;
    next.disabled=current===pages;
    page.max=pages;
    page.value=current;
    const start=(current-1)*size;
    const fragment=document.createDocumentFragment();
    for (const [offset,item] of visible.slice(start,start+size).entries()) {
      const row=document.createElement("tr");
      row.dataset.source=item[0];
      row.dataset.existing=Number(item[5]);
      const label=document.createElement("label");
      const box=document.createElement("input");
      box.type="checkbox";
      box.checked=selected[item[0]-1];
      box.onclick=event=>{
        const index=start+offset;
        const from=event.shiftKey && anchor!==null?anchor:index;
        for (let i=Math.min(from,index);i<=Math.max(from,index);i++) selected[visible[i][0]-1]=box.checked;
        if (!event.shiftKey || anchor===null) anchor=index;
        for (const tr of body.rows) tr.querySelector("input").checked=selected[tr.dataset.source-1];
        refresh();
      };
      label.append(box," "+item[0]);
      row.insertCell().append(label);
      for (const text of item.slice(1,5)) row.insertCell().textContent=text;
      fragment.append(row);
    }
    body.replaceChildren(fragment);
    table.parentElement.scrollTop=0;
    refresh();
  }
  function search() {
    const term=filter.value.trim().toLowerCase();
    visible=items.filter(item=>!term || item.slice(0,5).some(text=>String(text).toLowerCase().includes(term)));
    anchor=null;
    draw(1);
  }
  function sort(column,ascending) {
    headings.forEach(h=>h.removeAttribute("aria-sort"));
    headings[column].setAttribute("aria-sort",ascending?"ascending":"descending");
    items.sort((a,b)=>(ascending?1:-1)*sortBy.compare(a[column],b[column]));
    search();
  }
  headings.forEach((h,index)=>{
    const button=document.createElement("button");
    button.type="button";
    button.textContent=h.textContent;
    button.onclick=()=>sort(index,h.getAttribute("aria-sort")!=="ascending");
    h.replaceChildren(button);
  });
  headings[0].setAttribute("aria-sort","ascending");
  tools.querySelector("[data-size]").onclick=()=>table.classList.add("fit");
  tools.querySelector("[data-reset]").onclick=()=>{table.classList.remove("fit");sort(0,true);table.parentElement.scrollLeft=0;};
  previous.onclick=()=>draw(current-1);
  next.onclick=()=>draw(current+1);
  pager.querySelector("[data-go]").onclick=()=>draw(page.valueAsNumber);
  tools.onkeydown=e=>{
    if (e.key==="Enter" && e.target.tagName==="INPUT") {
      e.preventDefault();
      if (e.target===page) draw(page.valueAsNumber);
    }
  };
  filter.oninput=search;
  for (const button of tools.querySelectorAll("[data-mark]")) button.onclick=()=>{
    const mode=button.dataset.mark;
    for (const item of (mode==="visible" || mode==="hide"?visible:items)) {
      if ((mode==="existing" || mode==="exclude") && !item[5]) continue;
      selected[item[0]-1]=["visible","all","existing"].includes(mode);
    }
    anchor=null;
    draw(current);
  };
  form.addEventListener("submit",event=>{
    if (event.submitter===revise) mask.value=selected.map(Number).join("");
    else if (!revise.hidden) event.preventDefault();
  });
  draw(1);
}
const reviewTable = document.getElementById("import-review");
const pagedItems=document.querySelector("[data-import-items]");
if (reviewTable && pagedItems) {
  pagedImport(reviewTable,JSON.parse(pagedItems.value));
  pagedItems.remove();
} else if (reviewTable) {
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
