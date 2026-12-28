"""Private, bounded movie snapshots and the catalog's docked movie editor."""

import base64
import json
import secrets
import time
from dataclasses import dataclass, replace
from pathlib import Path

from .application import CatalogService
from .custom_fields import CustomFieldReader, custom_field_definitions
from .maintenance import PROTECTED, apply_differences
from .model import Movie
from .picture_access import PictureAccess
from .picture_tools import picture_suffix, relative_link
from .presentation import FolderNames
from .supplementary import extra_picture, supplementary_rows
from .web_api import MAX_BATCH_MOVIES
from .web_edit import SESSION_SECONDS, form_revision, movie_revision
from .write_guard import revision


@dataclass
class Snapshot:
    catalog: Path
    movies: list[Movie]
    token: str
    size: int
    expires: float
    fields: dict[str, str]


def _schema(service: CatalogService) -> dict[str, str]:
    return {
        item.tag: form_revision((item.namespace, item.kind, item.choices, item.options))
        for item in custom_field_definitions(service.catalog.metadata)
    }


def _used_fields(service: CatalogService, movies: list[Movie]) -> dict[str, str]:
    reader = CustomFieldReader(service.catalog.metadata)
    tags = {
        f.tag for movie in movies for f in reader.fields(movie) if f.value and f.kind != "ftVirtual"
    }
    return {key: value for key, value in _schema(service).items() if key in tags}


def _transfer(
    service: CatalogService, clip: Snapshot
) -> tuple[list[Movie], dict[str, object], str]:
    """Resolve approved source artwork and bind the review to the destination and links."""
    schema = _schema(service)
    missing = sorted(key for key, value in clip.fields.items() if schema.get(key) != value)
    source = PictureAccess(clip.catalog, service.picture_folders)
    target = PictureAccess(service.path, service.picture_folders)
    names = FolderNames()
    unavailable: set[int] = set()
    links = []
    embedded = 0
    movies = []
    for original in clip.movies:
        movie = original
        rows = supplementary_rows(movie)
        for row in (None, *rows):
            holder = extra_picture(original, row) if row is not None else original
            stored = holder.extras.get("native_picture_base64")
            if stored:
                try:
                    picture_suffix(base64.b64decode(stored, validate=True))
                    embedded += 1
                except (TypeError, ValueError, OSError):
                    unavailable.add(original.number)
            elif holder.picture:
                path = source.find(holder.picture, names)
                if path is None or not target.allows(path):
                    unavailable.add(original.number)
                    continue
                link = relative_link(path, service.path)
                if target.find(link, names) != path:
                    unavailable.add(original.number)
                    continue
                links.append((link, revision(path)))
                if row is None:
                    movie = replace(movie, picture=link)
                else:
                    movie = row.update(movie, row.title, row.description, link)
        movies.append(movie)
    report: dict[str, object] = {
        "from": clip.catalog.name,
        "to": service.path.name,
        "fields": len(clip.fields),
        "linked": len(links),
        "embedded": embedded,
        "missing": missing,
        "unavailable": sorted(unavailable),
    }
    token = form_revision((clip.token, service.path, service.file_revision, links, report))
    return movies, report, token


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
        self,
        service: CatalogService,
        session: str,
        form: dict[str, str],
        *,
        approved: tuple[Path, ...] = (),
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
                _used_fields(service, selected),
            )
            if action == "cut":
                service.remove_many(m.number for m in selected)
            self.sessions[session] = clip
            return {"count": len(selected)}
        current = self.sessions.get(session)
        if current is None:
            raise ValueError("Copy movies first.")
        token = current.token
        movies = current.movies
        report: dict[str, object] = {}
        if current.catalog != service.path:
            if (
                current.catalog not in approved
                or service.path not in approved
                or current.catalog.is_symlink()
                or service.path.is_symlink()
            ):
                raise ValueError("Choose an approved catalog.")
            if action in {"preview", "paste"}:
                movies, report, token = _transfer(service, current)
            else:
                report = {"from": current.catalog.name, "to": service.path.name}
                token = form_revision(
                    (current.token, service.path, service.file_revision, "fields")
                )
        if action == "preview":
            return {
                "token": token,
                "titles": [m.display_title() for m in movies],
                "transfer": report,
            }
        if action in {"paste", "apply"} and form.get("token") != token:
            raise ValueError("Clipboard changed. Review again.")
        if action == "paste":
            if report.get("missing") or report.get("unavailable"):
                raise ValueError("Resolve the field or artwork conflicts before pasting.")
            service.add_many(movies)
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
            return {"token": token, "differences": differences, "transfer": report}
        chosen = set(form.get("chosen", "").split(","))
        rows = [row for row in differences if f"{row[0]}.{row[1]}" in chosen]
        if len(rows) != len(chosen):
            raise ValueError("Fields changed. Review the differences again.")
        service.replace_many(apply_differences(service.catalog, rows))
        return {"saved": True}


TEXTS = (
    "Custom fields · {count} / Linked artwork · {linked} / Embedded artwork · {embedded}",
    "Missing or incompatible fields",
    "Unavailable artwork on movies",
    "Copy Movies",
    "Cut Movies",
    "Paste Movies",
    "Duplicate Movies",
    "Paste Selected Fields",
    "Dock editor",
    "Save and next",
    "Resize editor",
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
.movie-dock::backdrop {background:#1235}
.extras-dock #add-extra {scroll-margin-top:5rem}
.extras-dock form:has([name=description]) {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:.75rem;align-items:start}
.extras-dock form:has([name=description]) label {display:grid;min-width:0;gap:.25rem}
.extras-dock label:has(textarea) {grid-column:1/-1}
.extras-dock textarea {width:100%;font:inherit}
.extras-dock :is([data-transfer-extras],#extras-selection) {background:var(--bg);padding:.75rem;border-radius:.5rem}
.movie-dock .editor-traversal {margin:0;flex:1 1 100%;justify-content:space-between}
.movie-dock .editor-actions :is([data-dock-extras],button[type=button]:not(#field-go)) {color:var(--accent);background:var(--paper);border-color:var(--line)}
@media(max-width:850px) {
  #catalog-keyboard .movie-strip:has([data-tool=dock]) {display:flex;flex-wrap:nowrap;gap:.3rem}
  #catalog-keyboard .movie-strip:has([data-tool=dock]) button:not([data-tool=previous],[data-tool=next],[data-tool=dock]) {display:none}
  #catalog-keyboard .movie-strip strong {min-width:0;flex:1}
  #catalog-keyboard .movie-strip button {flex:none;min-height:44px;min-width:44px}
  aside.movie-dock .editor-actions {position:static}
  aside.movie-dock .editor-traversal {flex-wrap:nowrap;overflow-x:auto}
  aside.movie-dock .editor-traversal a {white-space:nowrap}
}
aside.movie-dock {position:fixed;inset:0 0 0 auto;overflow:auto;z-index:50;width:var(--movie-dock-width,42vw)}
aside.movie-dock {overscroll-behavior:contain}
.movie-dock-grip {position:fixed;z-index:4;right:var(--movie-dock-width,42vw);top:0;width:1rem;height:100dvh;
  transform:translateX(50%);cursor:col-resize;touch-action:none;display:grid;place-items:center}
.movie-dock-grip::after {content:"";height:4rem;width:.35rem;background:var(--muted);border-radius:.5rem}
.movie-dock-grip:is(:hover,:focus-visible)::after {background:var(--action)}
@media(min-width:851px) {
  body:has(aside.movie-dock) {margin-right:var(--movie-dock-width,42vw)}
  body:has(aside.movie-dock) .catalog-workspace {grid-template-columns:minmax(0,1fr)}
  body:has(aside.movie-dock) .catalog-workspace :is(.catalog-preview,.preview-handle,#catalog-tools) {display:none}
  body:has(aside.movie-dock) .catalog-workspace .catalog-split {grid-template-columns:minmax(0,1fr)}
}
@media(max-width:850px) {
  .movie-dock-grip {right:0;top:auto;bottom:var(--movie-dock-height,55dvh);width:100%;height:1.75rem;
    transform:translateY(50%);cursor:row-resize}
  .movie-dock-grip::after {height:.35rem;width:4rem}
  aside.movie-dock {inset:auto 0 0;width:100%;height:var(--movie-dock-height,55dvh);border-top:1px solid var(--line)}
  body:has(aside.movie-dock) {padding-bottom:var(--movie-dock-height,55dvh)}
  body:has(aside.movie-dock) #catalog-keyboard :is(tr,article.card) {scroll-margin-bottom:var(--movie-dock-height,55dvh)}
}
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
function resizeMovieDock(dock,form) {
  const grip = document.createElement("div");
  grip.className = "movie-dock-grip";
  grip.tabIndex = 0;
  grip.setAttribute("role","separator");
  grip.setAttribute("aria-label",say("Resize editor"));
  grip.title = say("Resize editor");
  dock.prepend(grip);
  const narrow = matchMedia("(max-width:850px)");
  let key, min, max, initial, value;
  function paint(next,save=false) {
    value = Math.max(min, Math.min(max,Math.round(next)));
    document.body.style.setProperty("--movie-"+key,value+(narrow.matches?"dvh":"vw"));
    grip.setAttribute("aria-valuenow",value);
    grip.setAttribute("aria-valuetext",value+"%");
    if (save) desktopPrefs.write(key,value);
  }
  function restore() {
    const phone = narrow.matches;
    key = phone ? "dock-height" : "dock-width";
    [min,max,initial] = phone ? [35,85,55] : [32,65,42];
    grip.setAttribute("aria-orientation",phone?"horizontal":"vertical");
    grip.setAttribute("aria-valuemin",min);
    grip.setAttribute("aria-valuemax",max);
    const saved = desktopPrefs.read(key, initial);
    paint(Number.isFinite(saved) ? saved : initial);
  }
  restore();
  narrow.addEventListener("change",restore);
  form.addEventListener("dispose",()=>narrow.removeEventListener("change",restore));
  grip.ondblclick = () => paint(initial,true);
  grip.onkeydown = event => {
    const step = event.shiftKey ? 1 : 5;
    const increase = narrow.matches ? "ArrowUp" : "ArrowLeft";
    const decrease = narrow.matches ? "ArrowDown" : "ArrowRight";
    const next = {[increase]:value+step,[decrease]:value-step,Home:min,End:max,Enter:initial}[event.key];
    if (typeof next !== "number") return;
    event.preventDefault();
    paint(next,true);
  };
  grip.onpointerdown = event => {
    if (!event.isPrimary || event.button!==0) return;
    const start = value;
    grip.setPointerCapture(event.pointerId);
    grip.onpointermove = move => {
      const delta = narrow.matches ? (event.clientY-move.clientY)/innerHeight : (event.clientX-move.clientX)/innerWidth;
      paint(start+delta*100);
    };
    grip.onpointercancel = () => paint(start);
    grip.onlostpointercapture = () => {
      grip.onpointermove = null;
      paint(value,true);
    };
  };
}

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
      if (count>Number(batch.dataset.scripts)) {
        alert(say("Select up to {count} movies at once.",{count:batch.dataset.scripts}));
        return;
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
    const review = result.transfer;
    if (review?.from) {
      dialog.append(element("p",review.from + " → " + review.to));
      if (!fields) {
        dialog.append(element("p",say("Custom fields · {count} / Linked artwork · {linked} / Embedded artwork · {embedded}",{count:review.fields,linked:review.linked,embedded:review.embedded})));
        for (const [label,issues] of [["Missing or incompatible fields",review.missing],["Unavailable artwork on movies",review.unavailable]]) {
          if (!issues.length) continue;
          const warning = element("p",say(label) + " · " + issues.join(", "));
          warning.setAttribute("role","alert");
          dialog.append(warning);
          apply.disabled = true;
        }
      }
    }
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
  let pane, loading, guard;
  const main = document.getElementById("catalog-keyboard");
  main.addEventListener("click",event=>{
    if (pane && event.isTrusted && !event.ctrlKey && !event.metaKey && !event.shiftKey &&
        !event.altKey && event.target.closest("a[id^=movie-]")) event.preventDefault();
  });
  main.addEventListener("keydown",event=>{
    if (pane && event.key === "Escape" && event.target.closest("a[id^=movie-]")) {
      event.preventDefault();
      if (!guard || guard(closeDock)) closeDock();
    }
  });
  main.addEventListener("amc-before-activate",event=>{
    if (guard && !guard(event.detail,event.target)) event.preventDefault();
  });
  main.addEventListener("amc-activate",()=>{
    if (pane || loading) open(activeId(),false);
  });
  function closeDock() {
    loading?.abort();
    loading = guard = null;
    pane?.remove();
    pane = null;
  }
  async function dock(id,focus) {
    loading?.abort();
    const controller = new AbortController();
    loading = controller;
    const context = new URLSearchParams(batch.elements.catalog_query.value);
    const current = main.querySelector(".active-movie a[id^=movie-]");
    if (current?.dataset.rowGroup) context.set("row_group",current.dataset.rowGroup);
    const url = "/edit/" + id + "?" + context;
    const hidden = [...new Set(titles.filter(link=>link.closest("[hidden]")).map(link=>link.dataset.rowGroup))];
    const response = await fetch(url,{redirect:"error",signal:controller.signal,
      headers:{"X-AMC-Hidden-Groups":hidden.join(",")}});
    const doc = new DOMParser().parseFromString(await response.text(),"text/html");
    const form = doc.querySelector(".editor-form");
    if (!form || form.elements.csrf.value !== csrf) throw Error(say("Could not save changes"));
    if (controller.signal.aborted) return;
    loading = null;
    const dialog = pane ||= element("aside","");
    dialog.className = "movie-dock";
    dialog.dataset.number = id;
    const heading = "#" + id + " · " + form.dataset.displayTitle;
    dialog.setAttribute("aria-label",heading);
    dialog.replaceChildren(element("h2",heading),form);
    if (!dialog.isConnected) document.body.append(dialog);
    resizeMovieDock(dialog,form);
    dialog.scrollTop = 0;
    const actions = form.querySelector(".editor-actions");
    const next = element("button",say("Save and next"));
    next.type = "submit";
    const nav = doc.querySelector(".editor-traversal");
    const successor = nav?.querySelector("a[rel=next]");
    next.disabled = !successor;
    const issue = element("span","");
    issue.setAttribute("role","alert");
    actions.append(next,button(say("Cancel"),cancel),issue);
    const editor = setupMovieForm(form.querySelector("#field-finder"));
    setupMediaTools(form);
    const extras = button(say("Extras"),()=>openExtras(id));
    dialog.canOpenExtras=()=>{
      if (busy || editor.dirty()) {
        issue.textContent=say("Save movie changes before editing Extras.");
        return false;
      }
      return true;
    };
    extras.dataset.dockExtras=id;
    actions.insertBefore(extras,issue);
    let busy = false;
    editorTraversal(form, nav, editor, navigate);
    function dispose() {
      editor.dispose();
      dialog.replaceChildren();
      guard = null;
    }
    guard = (resume,row) => {
      if (busy) return false;
      if (!editor.dirty()) {
        dispose();
        return true;
      }
      chooseMovieDraft(form,save=>{
        if (!save) {
          dispose();
          resume();
          return;
        }
        const title = row?.querySelector("a[id^=movie-]");
        if (!title) return navigate(null,true);
        const destination = new URL("/edit/"+title.id.split("-")[1], location.href);
        destination.search = batch.elements.catalog_query.value;
        if (title.dataset.rowGroup) destination.searchParams.set("row_group",title.dataset.rowGroup);
        navigate(destination,true);
      });
      return false;
    };
    function cancel() {
      const close = () => {
        closeDock();
        current?.focus({preventScroll:true});
      };
      if (guard?.(close)) close();
    }
    dialog.onkeydown = event => {
      if (event.key === "Escape" && !event.isComposing) {
        event.preventDefault();
        cancel();
      }
    };
    form.onsubmit = event => {
      event.preventDefault();
      navigate(event.submitter === next ? successor : null, true);
    };
    async function navigate(link,save) {
      if (busy || (save && !form.reportValidity())) return;
      busy = true;
      try {
        if (save) {
          const result = await submitMovieDraft(form);
          batch.refreshMovie(id,result.revision);
        }
        const list = document.querySelector(".table-scroll,.poster-grid");
        const destination = new URL(location.href);
        const nextId = link?.pathname.split("/").pop() || id;
        if (link) {
          // Recompute the page under the saved filter and sort, preserving the
          // chosen occurrence even if the current record moved.
          destination.search = link.search;
          destination.searchParams.set("navigation","jump");
          destination.searchParams.set("jump",nextId);
          destination.searchParams.delete("preview");
        }
        destination.hash = link ? "" : current.id;
        history.replaceState({...history.state,movieDock:{id:nextId,advance:!!link,
          top:list?.scrollTop,left:list?.scrollLeft}}, "",destination);
        editor.dispose();
        location.reload();
      } catch(error) {
        issue.textContent = error.message;
        busy = false;
        actions.scrollIntoView();
      }
    }
    if (focus) form.querySelector("fieldset input")?.focus({preventScroll:true});
  }
  function open(id,focus=true) {
    if (pane && guard) {
      pane.querySelector("fieldset:not([hidden]) input")?.focus();
      return;
    }
    dock(id,focus).catch(error=>{
      if (error.name === "AbortError") return;
      closeDock();
      alert(error.message);
    });
  }
  const launch = button(say("Dock editor"),()=>open(activeId()));
  launch.className = "movie-tool";
  launch.dataset.tool = "dock";
  strip.append(launch);
  add("Edit",launch.textContent,launch.onclick,"movie:dock");
  if (history.state?.extrasDock) {
    const id=history.state.extrasDock;
    history.replaceState({...history.state,extrasDock:null},"");
    requestAnimationFrame(()=>open(id,false));
  }
  const resume = history.state?.movieDock;
  if (resume) {
    const canonical = new URL(location.href);
    const target = resume.advance ? main.querySelector("a[autofocus]") : document.getElementById(canonical.hash.slice(1));
    if (resume.advance) {
      canonical.search = document.querySelector(".catalog-pager").dataset.state;
      canonical.hash = target?.id || "";
    }
    history.replaceState({...history.state,movieDock:null},"",canonical);
    requestAnimationFrame(()=>{
      const title = target || (resume.id ? document.getElementById("movie-"+resume.id) : titles[0]);
      const list = title?.closest(".table-scroll,.poster-grid");
      if (!list) return;
      title.focus({preventScroll:true});
      list.scrollTo(resume.left,resume.top);
      if (resume.advance) {
        title.closest("tr,article").scrollIntoView({block:"nearest"});
        open(title.id.split("-")[1]);
      }
    });
  }
}
"""
