"""Private, bounded movie snapshots and the catalog's docked movie editor."""

import json
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from .application import CatalogService
from .maintenance import PROTECTED, apply_differences
from .model import Movie
from .web_api import MAX_BATCH_MOVIES
from .web_edit import SESSION_SECONDS, movie_revision


@dataclass
class Snapshot:
    catalog: Path
    movies: list[Movie]
    token: str
    size: int
    expires: float


class Clipboards:
    """Owned by CatalogWebState and accessed under its lock."""

    def __init__(self) -> None:
        self.sessions: dict[str, Snapshot] = {}

    def forget(self, session: str, *, everyone: bool) -> None:
        if everyone:
            self.sessions.clear()
        else:
            self.sessions.pop(session, None)

    def perform(
        self, service: CatalogService, session: str, form: dict[str, str]
    ) -> dict[str, object]:
        now = time.monotonic()
        for key in list(self.sessions):
            if self.sessions[key].expires <= now:
                del self.sessions[key]
        action = form.get("operation")
        selected = [service.catalog.get(int(key[7:])) for key in form if key.startswith("select_")]
        if action not in {"paste", "preview"} and not 1 <= len(selected) <= MAX_BATCH_MOVIES:
            raise ValueError("Select one or more movies on the current page.")
        if any(movie_revision(m) != form.get(f"select_{m.number}") for m in selected):
            raise ValueError("The selection changed. Reload the catalog and try again.")
        if action in {"copy", "cut", "duplicate"}:
            if action != "copy" and form.get("confirm") != "1":
                raise ValueError("Confirmation required.")
            if action == "duplicate":
                service.add_many(selected)
                return {"saved": True}
            if action == "cut" and any(m.borrower for m in selected):
                raise ValueError("Return borrowed movies before cutting them.")
            size = sum(len(json.dumps(m.to_dict())) for m in selected)
            others = sum(s.size for key, s in self.sessions.items() if key != session)
            if size > 32 * 1024**2 or size + others > 128 * 1024**2:
                raise ValueError("Clipboard full. Select fewer movies.")
            clip = Snapshot(
                service.path,
                [Movie.from_dict(m.to_dict()) for m in selected],
                secrets.token_hex(16),
                size,
                now + SESSION_SECONDS,
            )
            if action == "cut":
                service.remove_many(m.number for m in selected)
            self.sessions[session] = clip
            return {"count": len(selected)}
        current = self.sessions.get(session)
        if current is None or current.catalog != service.path:
            raise ValueError("Copy movies first.")
        if action == "preview":
            return {"token": current.token, "titles": [m.display_title() for m in current.movies]}
        if action in {"paste", "apply"} and form.get("token") != current.token:
            raise ValueError("Clipboard changed. Review again.")
        if action == "paste":
            service.add_many(current.movies)
            return {"saved": True}
        if action not in {"fields", "apply"} or len(current.movies) != 1:
            raise ValueError("Copy a single movie to paste fields.")
        source = current.movies[0].to_dict()
        differences = [
            (m.number, key, getattr(m, key), value)
            for m in selected
            for key, value in source.items()
            if key not in PROTECTED and getattr(m, key) != value
        ]
        if action == "fields":
            return {"token": current.token, "differences": differences}
        chosen = set(form.get("chosen", "").split(","))
        rows = [row for row in differences if f"{row[0]}.{row[1]}" in chosen]
        if len(rows) != len(chosen):
            raise ValueError("Fields changed. Review the differences again.")
        service.replace_many(apply_differences(service.catalog, rows))
        return {"saved": True}


TEXTS = (
    "Copy Movies",
    "Cut Movies",
    "Paste Movies",
    "Duplicate Movies",
    "Paste Selected Fields",
    "Dock editor",
    "Save and next",
    "Discard changes?",
    "Copied",
    "Current",
    "Apply Selected",
    "Field",
    "Movie",
    "No differences",
    "Paste as new movies",
    "Copy movies first.",
    "Cut {count} movies? They will be removed and held in this session until you copy again, sign out or restart the server.",
    "Apply selected values, including blanks?",
)

CSS = """
.movie-dock {width:min(44rem,100vw);max-width:100vw;height:100dvh;max-height:100dvh;
  margin:0 0 0 auto;border-radius:0;border:0;border-left:1px solid var(--line);
  padding:0 1rem 1rem;background:var(--paper);color:inherit;box-shadow:-8px 0 32px #0002}
.movie-dock::backdrop {background:#1232}
.movie-dock .editor-actions {position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;gap:.45rem}
.movie-dock .editor-actions [role=alert] {width:100%;overflow-wrap:anywhere}
.movie-dock .editor-actions [role=alert]:empty {display:none}
.movie-dock .movie-tabs {display:flex;flex-wrap:nowrap;overflow-x:auto}
.movie-dock .movie-tabs button {white-space:nowrap;min-width:max-content}
.movie-dock table {width:100%;table-layout:fixed}
.movie-dock td {overflow-wrap:anywhere;white-space:pre-wrap}
.movie-dock h2 {font-size:1.15rem;overflow-wrap:anywhere}
.movie-dock label:has(input:checked) {font-weight:bold}
"""

SCRIPT = """
function setupMovieClipboard(add, button, batch, activeId, strip, titles) {
  const csrf = document.querySelector("form[action='/logout'] input[name=csrf]")?.value;
  if (!csrf || !document.querySelector("#catalog-tools")) return;
  function element(tag,text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }
  function panel(title) {
    const dialog = document.createElement("dialog");
    dialog.className = "movie-dock";
    dialog.setAttribute("aria-label", title);
    dialog.append(element("h2", title));
    document.body.append(dialog);
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
    return dialog;
  }
  async function responseError(response) {
    const doc = new DOMParser().parseFromString(await response.text(),"text/html");
    return doc.querySelector("[role=alert]")?.textContent || say("Could not save changes");
  }
  async function post(data) {
    const response = await fetch("/manage/clipboard", {method:"POST", body:data,redirect:"error"});
    if (!response.ok) throw Error(await responseError(response));
    return response.json();
  }
  async function run(operation) {
    const data = new URLSearchParams({csrf,operation});
    let count = 0;
    if (operation !== "preview") {
      for (const [name,revision] of batch.movieSelection()) {
        data.set(name,revision);
        count++;
      }
      if (!count) {
        const name = "select_" + activeId();
        data.set(name,batch.elements.namedItem(name).value);
        count++;
      }
    }
    if (operation === "cut" || operation === "duplicate") {
      const message = operation === "cut"
        ? "Cut {count} movies? They will be removed and held in this session until you copy again, sign out or restart the server."
        : "Apply this change to {count} selected movies?";
      if (!confirm(say(message,{count}))) return;
      data.set("confirm","1");
    }
    const result = await post(data);
    if (operation === "copy") {
      const notice = element("output",say("Copied") + " · " + result.count);
      strip.prepend(notice);
      setTimeout(() => notice.remove(),3500);
      return;
    }
    if (!result.token) {location.reload(); return;}
    const fields = operation === "fields";
    const dialog = panel(say(fields ? "Paste Selected Fields" : "Paste as new movies"));
    const bar = element("div","");
    bar.className = "editor-actions";
    const apply = button(say(fields ? "Apply Selected" : "Paste Movies"),async () => {
      if (fields && !confirm(say("Apply selected values, including blanks?"))) return;
      data.set("token",result.token);
      data.set("operation", fields ? "apply" : "paste");
      if (fields) data.set("chosen",[...dialog.querySelectorAll("input:checked")].map(c=>c.value).join(","));
      apply.disabled = true;
      try {await post(data); location.reload();}
      catch(error) { alert(error.message); apply.disabled = false; }
    });
    bar.append(apply,button(say("Cancel"),()=>dialog.close()));
    dialog.append(bar);
    if (!fields) {
      const list = element("ol","");
      for (const title of result.titles) list.append(element("li",title));
      dialog.append(list);
      return;
    }
    apply.disabled = true;
    if (!result.differences.length) { dialog.append(say("No differences"));return; }
    const table = element("table","");
    const head = table.createTHead().insertRow();
    for (const label of ["Movie","Field","Current","Copied"]) head.append(element("th",say(label)));
    const body = table.createTBody();
    for (const [number,field,before,after] of result.differences) {
      const row = body.insertRow();
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = number + "." + field;
      const label = element("label","#" + number);
      label.prepend(box);
      row.insertCell().append(label);
      for (const value of [field.replaceAll("_"," "),before,after]) row.insertCell().textContent = value ?? "";
    }
    table.onchange = () => apply.disabled = !table.querySelector("input:checked");
    dialog.append(table);
  }
  for (const [op,title] of [["copy","Copy Movies"],["cut","Cut Movies"],["duplicate","Duplicate Movies"],["preview","Paste Movies"],["fields","Paste Selected Fields"]]) {
    if (strip || op === "preview") add("Edit",say(title),()=>run(op).catch(error=>alert(error.message)),"movie:"+(op==="preview"?"paste":op));
  }
  if (!strip) return;
  async function dock(id) {
    const url = "/edit/" + id + "?" + batch.elements.catalog_query.value;
    const response = await fetch(url,{redirect:"error"});
    const doc = new DOMParser().parseFromString(await response.text(),"text/html");
    const form = doc.querySelector(".editor-form");
    if (!form || form.elements.csrf.value !== csrf) throw Error(say("Could not save changes"));
    const dialog = panel("#" + id + " · " + form.elements.namedItem("title").value);
    dialog.append(form);
    const actions = form.querySelector(".editor-actions");
    const next = element("button",say("Save and next"));
    next.type = "submit";
    const nextId = titles[titles.indexOf(document.getElementById("movie-"+id))+1]?.id.slice(6);
    const pager = document.querySelector(".catalog-pager").dataset;
    const page = Number(pager.page);
    next.disabled = !nextId && page >= Number(pager.pages);
    const issue = element("span","");
    issue.setAttribute("role","alert");
    actions.append(next,button(say("Cancel"),cancel),issue);
    const editor = setupMovieForm(form.querySelector("#field-finder"));
    let busy = false;
    function cancel() {
      if (busy || (editor.dirty() && !confirm(say("Discard changes?")))) return;
      editor.dispose();
      dialog.close();
    }
    dialog.oncancel = event => {event.preventDefault();cancel();};
    form.onsubmit = async event => {
      event.preventDefault();
      if (busy) return;
      const values = new URLSearchParams(new FormData(form));
      busy = true;
      form.inert = true;
      try {
        const response = await fetch(url,{method:"POST",headers:{"X-AMC-Inline":"1","X-AMC-Dock":"1"},body:values,redirect:"error"});
        if (!response.ok) throw Error(await responseError(response));
        const result = await response.json();
        if (!result.saved) throw Error(say("Could not save changes"));
        const list = document.querySelector(".table-scroll,.poster-grid");
        const advance = event.submitter === next;
        batch.refreshMovie(id,result.revision);
        const destination = new URL(location.href);
        const turnPage = advance && !nextId;
        if (turnPage) {
          destination.search = pager.state;
          destination.searchParams.set("page",page+1);
          destination.searchParams.delete("preview");
        } else if (advance && destination.searchParams.has("preview")) {
          destination.searchParams.set("preview",nextId);
        }
        destination.hash = turnPage ? "first-movie" : "movie-" + (advance ? nextId : id);
        history.replaceState({...history.state,movieDock:{id:advance ? nextId : id,advance,
          top:turnPage ? 0 : list?.scrollTop,left:list?.scrollLeft}}, "",destination);
        editor.dispose();
        location.reload();
      } catch(error) {
        issue.textContent = error.message;
        busy = form.inert = false;
        actions.scrollIntoView();
      }
    };
    form.querySelector("fieldset input")?.focus({preventScroll:true});
  }
  const open = id => dock(id).catch(error=>alert(error.message));
  const launch = button(say("Dock editor"),()=>open(activeId()));
  launch.className = "movie-tool";
  launch.dataset.tool = "dock";
  strip.append(launch);
  add("Edit",launch.textContent,launch.onclick,"movie:dock");
  const resume = history.state?.movieDock;
  if (resume) {
    history.replaceState({...history.state,movieDock:null},"");
    requestAnimationFrame(()=>{
      const title = resume.id ? document.getElementById("movie-"+resume.id) : titles[0];
      const list = title?.closest(".table-scroll,.poster-grid");
      if (!list) return;
      title.focus({preventScroll:true});
      list.scrollTo(resume.left,resume.top);
      if (resume.advance) {
        title.closest("tr,article").scrollIntoView({block:"nearest"});
        open(title.id.slice(6));
      }
    });
  }
}
"""
