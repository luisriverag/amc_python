"""Reconcile submitted movie fields with a newer catalog record."""

from __future__ import annotations

from . import web_html as html
from .custom_fields import editable_custom_fields
from .model import Movie
from .web_edit import GROUPS, form_revision, movie_revision
from .web_fields import fields_revision


def comparison(movie: Movie, metadata: dict[str, object], form: dict[str, str], url: str) -> str:
    """Only offer known editable fields. Keep custom indexes tied to their definitions."""
    rows: list[str] = []

    def compare(name: str, label: str, current: object) -> None:
        if name not in form:
            return
        stored = "" if current is None else str(current)
        draft = form[name]
        if stored.replace("\r\n", "\n") == draft.replace("\r\n", "\n"):
            return
        rows.append(
            f"<tr><th scope='row'><label><input type='checkbox' data-recover='{name}'> {label}</label></th>"
            f"<td data-label='{html.shown('Current')}'>{html.escape(stored) or '—'}</td>"
            f"<td data-label='{html.shown('Submitted draft')}'><span>{html.escape(draft)}</span></td></tr>"
        )

    for group in GROUPS.values():
        for name in group:
            compare(name, html.shown(name.replace("_", " ").capitalize()), getattr(movie, name))
    custom = editable_custom_fields(movie, metadata)
    revision = fields_revision(custom)
    if form.get("custom_revision") == revision:
        for i, field in enumerate(custom):
            compare(f"custom_{i}", html.escape(field.label), field.value)
            compare(f"custom_{i}_add", html.shown("Add a value to {field}", field=field.label), "")
    if not rows:
        return ""
    # No editor credentials or writeable form in the error response. A fresh
    # authorized GET must still match the exact record and session shown here.
    key = form_revision((form["csrf"], movie_revision(movie), revision))
    return (
        f"<section class='draft-review' data-source='{html.escape(url, quote=True)}' data-key='{key}'>"
        "<h2>Compare fields</h2>"
        "<p>Choose values from your draft. Unchecked fields keep the current value.</p>"
        "<div class='table-scroll'><table><thead><tr><th>Field</th><th>Current</th>"
        "<th>Submitted draft</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div><div class='draft-actions'>"
        "<button type='button' hidden disabled data-review>Review selected edits</button>"
        "<output role='status'></output></div></section>"
    )


CSS = """
.draft-review table {width:100%;table-layout:fixed}
.draft-review td {white-space:pre-wrap;overflow-wrap:anywhere}
.draft-review td span:empty::after {content:"—"}
.draft-review th:first-child {width:24%;overflow-wrap:anywhere}
.draft-review tr:has(:checked) td:last-child {box-shadow:inset 4px 0 var(--accent);font-weight:600}
.draft-review label {display:flex;align-items:center;gap:.45rem;min-height:44px;cursor:pointer}
.draft-review .table-scroll {max-height:52vh}
.draft-review thead {position:sticky;top:0;z-index:1}
.draft-dialog {width:min(60rem,94vw);max-width:94vw;background:var(--paper);color:inherit}
.draft-actions {display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;padding:.8rem 0}
.draft-actions [data-review]:enabled {background:var(--accent);color:white}
@media(max-width:650px) {
  .draft-review thead {display:none}
  .draft-review :is(table,tbody,tr,th:first-child) {display:block;width:100%}
  .draft-review td {display:grid;grid-template-columns:minmax(0,1fr)}
  .draft-review td::before {content:attr(data-label);font-size:.875rem;color:var(--accent);font-weight:600}
}
"""


SCRIPT = r"""
function recoverMovie(panel, release) {
  const button=panel.querySelector("[data-review]"), status=panel.querySelector("output");
  const selected=()=>[...panel.querySelectorAll("[data-recover]:checked")];
  const refresh=()=>{
    button.disabled=!selected().length;
    status.textContent=say("{count} selected",{count:selected().length});
  };
  panel.onchange=refresh;
  button.hidden=false;
  refresh();
  button.onclick=async()=>{
    button.disabled=true;
    panel.inert=true;
    try {
      const response=await fetch(panel.dataset.source,{cache:"no-store",redirect:"error"});
      const doc=new DOMParser().parseFromString(await response.text(),"text/html");
      const current=doc.querySelector("form[data-recovery-key]");
      if(!response.ok || !current || current.dataset.recoveryKey!==panel.dataset.key)
        throw Error(say("Movie changed"));
      const review=document.createElement("form");
      review.method="post";
      review.action=panel.dataset.source;
      const add=(name,value)=>{
        const field=document.createElement("input");
        field.type="hidden";field.name=name;field.value=value;
        review.append(field);
      };
      for(const field of ["csrf","revision","custom_revision"])
        if(current.elements.namedItem(field)) add(field,current.elements.namedItem(field).value);
      add("recovery_review","1");
      for(const box of selected()) add(box.dataset.recover,box.closest("tr").querySelector("td:last-child span").textContent);
      document.body.append(review);
      release?.();
      review.submit();
    } catch(error) {
      status.textContent=error.message;
      panel.inert=false;
      button.disabled=false;
    }
  };
}
function showMovieConflict(doc,release) {
  const panel=doc.querySelector(".draft-review");
  if(!panel) return;
  const dialog=document.createElement("dialog");
  dialog.className="draft-dialog";
  dialog.setAttribute("aria-label",say("Movie changed"));
  const cancel=document.createElement("button");
  cancel.textContent=say("Cancel");
  cancel.onclick=()=>dialog.close();
  panel.querySelector(".draft-actions").append(cancel);
  dialog.append(panel);
  document.body.append(dialog);
  dialog.onclose=()=>dialog.remove();
  recoverMovie(panel,release);
  dialog.showModal();
}
const staleDraft=document.querySelector(".draft-review");
if(staleDraft) recoverMovie(staleDraft);
"""
