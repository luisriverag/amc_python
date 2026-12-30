"""Catalog movement, group disclosure and portable command identities."""

import json
from functools import lru_cache

from .texts import LANGUAGES, translate

TEXTS = (
    "Mobile list",
    "{count} out of view",
    "Show more movies",
    "Find Next",
    "Find Previous",
    "Clear Search",
    "Open All Groups",
    "Close All Groups",
    "Double-click on a movie",
    "Show titles below posters",
    "Show Extras Toolbar",
    "Manage Extras",
    "Add extra",
    "Extra Values",
    "Poster",
    "Edit cell",
    "Saved Filters and History",
    "Recently Edited",
    "Random movie",
    "Posters",
    "Details",
    "Table",
    "HTML",
    "Ctrl or Alt with a letter, or a function key. Shift is optional. Up to three shortcuts per command.",
)


@lru_cache(maxsize=1)
def aliases(labels: tuple[str, ...]) -> str:
    """Map old localized command IDs to their original, language-neutral labels."""
    result = {translate(language, label): label for language in LANGUAGES for label in labels}
    result.update({label: label for label in labels})
    return "const commandNames = new Map(" + json.dumps(list(result.items())) + ");"


CSS = """
#catalog-keyboard .group-list {padding:0;list-style:none;background:var(--paper);border:1px solid var(--line);border-radius:.5rem}
#catalog-keyboard .group-list>li {padding:.45rem .65rem;border-bottom:1px solid var(--line)}
#catalog-keyboard .group-list ul {padding-inline-start:2rem;list-style:none;max-height:45vh;overflow:auto}
#catalog-keyboard .group-list ul a {display:block;font-weight:400;padding:.4rem;border-bottom:1px solid var(--line)}
#catalog-keyboard .group-list ul a:hover {background:var(--tint)}

#catalog-keyboard .result-tools {display:contents}
#catalog-keyboard .phone-list-toggle {display:none}
@media(max-width:650px) {
  #catalog-keyboard .result-tools {display:flex;flex-wrap:wrap;align-items:center;gap:.45rem;margin-block:.25rem}
  #catalog-keyboard .result-tools .catalog-count {flex:1 1 50%;min-width:0;overflow-wrap:anywhere}
  #catalog-keyboard .phone-list-toggle {display:block;min-height:44px;max-width:45%;background:var(--paper);color:var(--accent);border:1px solid currentColor;border-radius:.45rem;padding:.3rem .5rem;font-size:.88rem;overflow-wrap:anywhere}
  #catalog-keyboard .phone-list-toggle[aria-pressed=true] {background:var(--accent);color:var(--paper)}
  #catalog-keyboard .phone-list-toggle[aria-pressed=true]::before {content:"✓ " / ""}
  #catalog-keyboard.phone-list .table-scroll :is(thead,colgroup) {display:none}
  #catalog-keyboard.phone-list .table-scroll :is(table,tbody) {display:block;width:100%!important}
  #catalog-keyboard.phone-list .table-scroll tr:not([hidden]) {
    display:grid;grid-template-columns:minmax(0,1fr);align-items:start;gap:.2rem .55rem;
    padding:.55rem;border-bottom:1px solid var(--line)
  }
  #catalog-keyboard.phone-list .table-scroll tr:has(.poster-cell) {grid-template-columns:52px minmax(0,1fr)}
  #catalog-keyboard.phone-list .table-scroll table tr :is(td,th) {
    grid-column:-2;min-width:0;width:auto;padding:0;border:0;overflow-wrap:anywhere;white-space:normal
  }
  #catalog-keyboard.phone-list .table-scroll table tr .poster-cell {grid-column:1;grid-row:1/span 3}
  #catalog-keyboard.phone-list .table-scroll table :is(.poster-thumb,.poster-placeholder) {width:52px;height:76px}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=title] {order:-1;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;column-gap:.3rem}
  #catalog-keyboard.phone-list .table-scroll table td[data-phone=title]>a {grid-column:1;grid-row:1/span 2;max-width:100%;min-width:0;min-height:44px;width:auto;font-size:1rem;font-weight:650}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=title]>label {grid-column:2;display:grid;margin:0;place-items:center;min-width:44px;min-height:44px}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=field]:has(>.edit-cell) {display:flex;align-items:center;gap:.25rem}
  #catalog-keyboard.phone-list .table-scroll .edit-cell {position:static;opacity:1;min-width:44px;min-height:44px;margin-left:auto}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=field]::before {flex-shrink:0;max-width:48%;content:attr(data-caption) " ";font-weight:600}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=field]:empty {display:none}
  #catalog-keyboard.phone-list .table-scroll table td:has(.row-actions) {
    order:1;grid-column:1/-1;position:static;box-shadow:none;background:transparent;
    display:flex;align-items:start;flex-wrap:wrap;gap:.4rem;border-top:1px solid var(--line)
  }
  #catalog-keyboard.phone-list .table-scroll .row-actions {width:auto;max-width:100%;margin-left:auto}
  #catalog-keyboard.phone-list .table-scroll .row-actions[open] {flex:1 0 100%;min-width:0}
  #catalog-keyboard.phone-list .table-scroll .row-actions summary {white-space:normal}
  #catalog-keyboard.phone-list .table-scroll :is(.row-actions button,.row-actions summary,td>a) {min-height:44px}
  #catalog-keyboard.phone-list .table-scroll .cell-form {grid-column:1/-1}
}
#catalog-keyboard .poster-grid {position:relative;min-width:0}
#catalog-keyboard .poster-grid .card {position:relative}
#catalog-keyboard .poster-grid .card:has(:focus-visible) {outline:2px solid var(--action);outline-offset:-2px}
#catalog-keyboard .catalog-preview .poster-focus {display:block;margin:auto;max-height:calc(var(--pane-height,72vh) - 6rem);max-width:100%;width:auto;object-fit:contain}
#catalog-keyboard .poster-sizing {margin:.25rem 0;gap:.45rem;font-size:.88rem}
#catalog-keyboard .poster-sizing input[type=range] {min-height:32px}
#catalog-keyboard .poster-sizing label {display:flex;align-items:center;gap:.3rem}
#catalog-keyboard .group-toggle {border:1px solid var(--line);border-radius:.3rem;background:var(--paper);color:var(--accent);margin-right:.5rem;padding:.24rem .55rem}
#catalog-keyboard .group-toggle[aria-expanded=true] {color:var(--action);background:var(--tint)}
.binding-tools [role=toolbar] {display:flex;flex-wrap:wrap;gap:.2rem;padding-inline:.5rem;border-left:3px solid var(--action)}
body:has(.extras-off) .binding-tools [data-extras] {display:none}
#catalog-keyboard .selection-toggle {display:none;background:var(--paper);color:var(--accent);border:1px solid var(--line);border-radius:.35rem}
html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-toggle {display:inline-block}
html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard #selection-tools.selection-folded {display:none!important}
@media(min-width:651px) and (max-width:1049px) {
  .catalog-workspace #catalog-keyboard {padding:.5rem .75rem}
  #catalog-keyboard .catalog-filters {display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;padding:.5rem}
  #catalog-keyboard .catalog-filters>.catalog-search {flex:1 1 11rem}
  #catalog-keyboard .catalog-filters>.compact-filters {display:block;background:var(--soft);border:1px solid var(--line);color:var(--accent)}
  #catalog-keyboard .catalog-filters.condensed .filter-extra {display:none}
  #catalog-keyboard .catalog-filters label:has(select) {flex:1 1 9rem}
  #catalog-keyboard .catalog-filters>div:has(.layout-switch) {flex:0 1 auto}
  #catalog-keyboard .catalog-filters.condensed :is(.catalog-search,div:has(>.layout-switch)) {font-size:0;gap:0}
  #catalog-keyboard .catalog-filters.condensed :is(button,input) {font-size:1rem}
  #catalog-keyboard .catalog-filters.condensed .catalog-search input::placeholder {color:var(--muted)}
  #catalog-keyboard .selection-panel {padding:.25rem .4rem}
  #catalog-keyboard .selection-panel summary {min-height:0;padding:0}
  #catalog-keyboard .table-scroll td {padding:.26rem .4rem}
  body:not(.posters-large) #catalog-keyboard .table-scroll :is(.poster-placeholder,.poster-thumb) {width:30px;height:42px}
  .catalog-header #tools-toggle {background:#294659}
}
@media(min-width:1050px) {
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .catalog-filters.condensed .filter-extra {display:none}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .catalog-filters .compact-filters {display:block}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .movie-strip button:has(svg) {font-size:0;padding:.3rem}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .movie-strip button svg {width:1rem;height:1rem;margin:0}
}
@media(max-width:480px) {
  #catalog-keyboard .table-scroll table:not(.sized-columns) :is(td,th) {padding-inline:.2rem}
  #catalog-keyboard .table-scroll table:not(.sized-columns) th:has(.column-resize) {padding-inline-end:1.15rem}
  #catalog-keyboard .table-scroll table:not(.sized-columns) .poster-cell {width:48px}
  #catalog-keyboard:where(:not(.phone-list)) .table-scroll table:not(.sized-columns) td a[id^=movie-] {display:flex;width:34vw}
}
@media(max-width:650px) {
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-panel {justify-content:space-between}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-panel summary {min-height:44px;line-height:1.3}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-toggle {padding:.2rem;font-size:.8rem}
  #catalog-keyboard .poster-grid .card>a[id^="movie-"] {display:grid;align-content:center;min-height:44px}
  #catalog-keyboard .catalog-filters:not(.condensed) #filter-layout {margin-bottom:.5rem}
  #catalog-keyboard .layout-switch {display:grid;grid-template-columns:repeat(5,minmax(0,1fr))}
  #catalog-keyboard .catalog-filters .layout-switch button {font-size:.84rem;padding:.25rem .08rem;overflow-wrap:anywhere}
  html:is([data-text-scale="125"],[data-text-scale="150"]) header.catalog-header :is(#menu-toggle,#tools-toggle) {white-space:normal;line-height:1.15;padding:.3rem .15rem;overflow-wrap:anywhere}
  html[data-text-scale="150"] #catalog-keyboard .layout-switch {grid-template-columns:repeat(3,minmax(0,1fr))}
  #catalog-keyboard .catalog-filters.condensed>.compact-filters {grid-row:auto}
}
@media(max-width:1049px) {
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .catalog-filters.condensed>div:has(>.layout-switch) {display:none}
}
"""

SCRIPT = r"""
function validBinding(key) {
  return typeof key==="string" && (/^(Ctrl|Alt)(\+Shift)?\+[A-Z]$/.test(key) &&
    !/^(Ctrl\+(Shift\+)?[WTRNLPFQ]|Alt\+[DF])$/.test(key) ||
    /^(Shift\+)?F(4|7|8|9|1[3-9]|2[0-4])$/.test(key));
}

// Transfer only command identifiers. Catalog names, search criteria and session keys stay local.
function portableId(id) {
  return typeof id==="string" && id.length<=120 && !id.startsWith("file:recent:") &&
    /^(File|Edit|Movie|Get information|Picture|Tools|View|Help|movie|extras|path|select|script|file):[^?\x00-\x1f]+$/.test(id);
}
const toolbarTools = new Set(["print","add","remove","find","random","movie-copy","movie-paste","scripts",
  "loans","statistics","preferences","help","previous","next","open","links","select","edit","picture","dock","import","export","backup","copy","download","paste"]);
function toolbarPrefs() {
  try {
    const saved=JSON.parse(localStorage.getItem("amc-workspace-v1"));
    if (saved && typeof saved==="object" && !Array.isArray(saved)) return saved;
  } catch {}
  return {};
}
function commandSettings() {
  const prefs=desktopPrefs.read("bindings", {});
  const keys=Object.fromEntries(Object.entries(prefs.keys||{}).filter(([id,list])=>
    portableId(id) && Array.isArray(list) && list.every(validBinding)));
  const bars={};
  for (const name of ["File","Movie","Picture","Extras"]) {
    const order=prefs.bars?.[name];
    if (Array.isArray(order)) bars[name]=order.filter(portableId);
  }
  const pins=desktopPrefs.read("pins",[]);
  const workspace=toolbarPrefs();
  const tools={};
  for (const key of ["toolbar","hidden"]) {
    if (Array.isArray(workspace[key])) tools[key]=workspace[key].filter(id=>toolbarTools.has(id));
  }
  return {keys,bars,tools,pins:Array.isArray(pins)?pins.filter(portableId):[]};
}
function validCommands(data) {
  const obj=v=>v && typeof v==="object" && !Array.isArray(v);
  const list=(v,n)=>Array.isArray(v) && v.length<=n && v.every(portableId);
  return obj(data) && obj(data.keys) && obj(data.bars) && list(data.pins,9) &&
    Object.keys(data).every(key=>["keys","bars","pins","tools"].includes(key)) &&
    (data.tools===undefined || (obj(data.tools) && Object.entries(data.tools).every(([key,ids])=>
      ["toolbar","hidden"].includes(key) && Array.isArray(ids) && ids.length<=toolbarTools.size && ids.every(id=>toolbarTools.has(id))))) &&
    Object.entries(data.keys).every(([id,keys])=>portableId(id) && Array.isArray(keys) &&
      keys.length<=3 && keys.every(validBinding)) &&
    Object.entries(data.bars).every(([name,ids])=>["File","Movie","Picture","Extras"].includes(name) && list(ids,150));
}
function restoreCommands(data) {
  if (!validCommands(data)) return;
  desktopPrefs.write("bindings",{keys:data.keys,bars:data.bars});
  desktopPrefs.write("pins",data.pins);
  if (data.tools) {
    const workspace=toolbarPrefs();
    delete workspace.toolbar;
    delete workspace.hidden;
    try { localStorage.setItem("amc-workspace-v1",JSON.stringify({...workspace,...data.tools})); } catch {}
  }
}

function stableCommand(id) {
  const pos = id.indexOf(":");
  const prefix = id.slice(0,pos);
  if (!["File","Edit","Movie","Get information","Picture","Tools","View","Help"].includes(prefix)) return id;
  const title = id.slice(pos+1);
  return prefix+":"+(commandNames.get(title) || title);
}

function catalogGroups(main,add,selectRow) {
  const pager=main.querySelector(".catalog-pager");
  const groups=[];
  const batch=main.querySelector("#batch-selection");
  const storage="amc-groups-"+main.closest(".catalog-workspace").dataset.catalog;
  const closed=new Set();
  try {
    for (const id of JSON.parse(sessionStorage.getItem(storage)||"[]"))
      if (typeof id==="string" && /^[a-f0-9]{24}$/.test(id)) closed.add(id);
  } catch {}
  function save() {
    try {sessionStorage.setItem(storage,JSON.stringify([...closed].slice(-1000)));} catch {}
  }
  function change(items,open,restore=false) {
    const affected=new Set(items);
    const visible=groups.filter(g=>affected.has(g)?open:g.open);
    if (!visible.length && !restore) {
      // The group index has no active movie or record commands.
      const params=new URLSearchParams(pager.dataset.state);
      params.set("group_closed","1");
      for (const key of ["page","preview"]) params.delete(key);
      location.assign("/?"+params);
      return;
    }
    const active=main.querySelector(".active-movie");
    const replacement=visible.find(g=>g.rows.includes(active)) || visible[0] || groups[0];
    const row=replacement.rows[0];
    if (!open && active && !replacement.rows.includes(active) && !selectRow(row,()=>change(items,open,restore))) return;
    for (const group of items) {
      group.open=open || (!visible.length && group===replacement);
      group.toggle.setAttribute("aria-expanded",String(group.open));
      group.toggle.textContent=group.open?"▾":"▸";
      for (const row of group.rows) row.hidden=!group.open;
      if (group.open) closed.delete(group.id);
      else closed.add(group.id);
    }
    batch?.onVisibilityChange?.();
    main.dispatchEvent(new Event("amc-group-visibility"));
    if (!restore) save();
  }
  for (const heading of main.querySelectorAll(".group-row,.group-heading")) {
    const link=heading.querySelector("a");
    const group={id:heading.querySelector("[data-group-id]").dataset.groupId,open:true,rows:[]};
    for (let row=heading.nextElementSibling;row && !row.matches(".group-heading,.group-row");row=row.nextElementSibling)
      group.rows.push(row);
    const toggle=desktopButton("▾",()=>change([group],!group.open));
    toggle.className="group-toggle";
    toggle.setAttribute("aria-label",link.textContent);
    toggle.setAttribute("aria-expanded","true");
    link.before(toggle);
    group.toggle=toggle;
    toggle.onkeydown=event=>{
      if (["ArrowLeft","ArrowRight"].includes(event.key)) {
        event.preventDefault();
        change([group],event.key==="ArrowRight");
      }
    };
    groups.push(group);
  }
  if (groups.length) {
    const target=main.querySelector("a[autofocus]") || (location.hash.startsWith("#movie-") && document.getElementById(location.hash.slice(1)));
    const restore=groups.filter(group=>closed.has(group.id) && !group.rows.some(row=>target && row.contains(target)));
    if (restore.length) queueMicrotask(()=>change(restore,false,true));
    add("View",say("Open All Groups"),()=>change(groups,true));
    add("View",say("Close All Groups"),()=>change(groups,false));
  }
  const index=main.querySelector(".group-list");
  if (!index) return;
  add("View",say("Open All Groups"),()=>{
    closed.clear();
    save();
    const params=new URLSearchParams(pager.dataset.state);
    params.delete("group_closed");
    params.delete("page");
    location.assign("/?"+params);
  });
  // Load a single group's title links only when requested. Never insert fetched HTML.
  for (const item of index.children) {
    const link=item.querySelector("a");
    const list=document.createElement("ul");
    list.hidden=true;
    const toggle=desktopButton("▸",()=>{
      list.hidden=!list.hidden;
      toggle.textContent=list.hidden?"▸":"▾";
      toggle.setAttribute("aria-expanded",String(!list.hidden));
      if (!list.hidden && !list.childElementCount) load(1);
    });
    toggle.setAttribute("aria-label",link.textContent);
    toggle.className="group-toggle";
    toggle.setAttribute("aria-expanded","false");
    link.before(toggle);
    item.append(list);
    async function load(page) {
      const url=new URL(link.href);
      url.searchParams.set("page",page);
      url.searchParams.set("size","25");
      url.searchParams.set("layout","Table");
      list.setAttribute("aria-busy","true");
      toggle.disabled=true;
      try {
        const response=await fetch(url,{redirect:"error"});
        if (!response.ok) throw Error();
        const doc=new DOMParser().parseFromString(await response.text(),"text/html");
        const rows=doc.querySelectorAll(".table-scroll a[id^=movie-]");
        if (!rows.length) throw Error();
        for (const title of rows) {
          const li=document.createElement("li"), a=document.createElement("a");
          a.textContent=title.textContent;
          a.href=title.getAttribute("href");
          li.append(a);
          list.append(li);
        }
        if (page<Number(doc.querySelector(".catalog-pager").dataset.pages)) {
          const more=desktopButton(say("Show more movies"),()=>{more.remove();load(page+1);});
          const li=document.createElement("li");
          li.append(more);
          list.append(li);
        }
      } catch {
        list.append(link.cloneNode(true));
      } finally {
        list.removeAttribute("aria-busy");
        toggle.disabled=false;
      }
    }
  }
}

// Reflow the existing controls so selection, drafts and keyboard focus survive rotation.
function mobileList(main) {
  const table=main.querySelector(".table-scroll table");
  const count=main.querySelector(".catalog-count");
  if (!table || !count) return;
  const screen=matchMedia("(max-width:650px)");
  const region=table.closest(".table-scroll");
  const originalLabel=region.getAttribute("aria-label");
  // Narrow desktop windows keep their column controls. Use the list on touch
  // phones until the user picks a mode, including an explicit table choice.
  let enabled=desktopPrefs.read("phone-list",document.body.classList.contains("classic-amc") ||
    matchMedia("(pointer:coarse)").matches)===true;
  const toggle=desktopButton(say("Mobile list"),()=>{
    enabled=!enabled;
    desktopPrefs.write("phone-list",enabled);
    update();
  });
  toggle.className="phone-list-toggle";
  const tools=document.createElement("div");
  tools.className="result-tools";
  count.before(tools);
  tools.append(count,toggle);
  function update() {
    toggle.setAttribute("aria-pressed",String(enabled));
    const active=enabled && screen.matches;
    main.classList.toggle("phone-list",active);
    region.setAttribute("aria-label",active?say("Mobile list"):originalLabel);
    if (!active) return;
    const columns=table.querySelector("colgroup").dataset.columns.split(",");
    const labels=[...table.tHead.rows[0].cells].map(th=>
      (th.querySelector("a") || th).textContent.replace(/[▼▲]$/,"").trim());
    for (const cell of table.querySelectorAll("tbody td")) {
      const field=columns[cell.cellIndex - (labels.length - columns.length)];
      if (!field || field==="poster") continue;
      cell.dataset.phone=field==="title" ? "title" : "field";
      cell.dataset.caption=labels[cell.cellIndex];
    }
  }
  screen.addEventListener("change",update);
  update();
}
function compactSelection(main) {
  const panel = main.querySelector(".selection-panel");
  if (!panel) return;
  const tools=panel.querySelector("#selection-tools");
  const fold=desktopButton(say("Select movies")+" ▸",()=>{
    const open=fold.getAttribute("aria-expanded")!=="true";
    fold.setAttribute("aria-expanded",String(open));
    fold.textContent=say("Select movies")+(open?" ▾":" ▸");
    tools.classList.toggle("selection-folded",!open);
  });
  fold.className="selection-toggle";
  fold.setAttribute("aria-controls","selection-tools");
  fold.setAttribute("aria-expanded","false");
  tools.before(fold);
  tools.classList.add("selection-folded");
}
function catalogMovement(main,add,selectRow) {
  mobileList(main);
  compactSelection(main);
  catalogGroups(main,add,selectRow);
  const search = main.querySelector("input[name=q]");
  const titles = () => [...main.querySelectorAll("a[id^=movie-]")].filter(a=>!a.closest("[hidden]"));
  const grid = main.querySelector(".poster-grid");
  const active = () => main.querySelector(".active-movie a[id^=movie-]");
  const pager = main.querySelector(".catalog-pager");
  function find(step) {
    const list = titles();
    const next = list.indexOf(active()) + step;
    if (list[next]) list[next].focus();
    else if (!main.movePage(step)) {
      if (Number(pager.dataset.pages)>1) {
        const params = new URLSearchParams(pager.dataset.state);
        params.set("page",step>0?1:pager.dataset.pages);
        params.delete("preview");
        location.assign("/?"+params+(step>0?"#first-movie":"#last-movie"));
      } else list.at(step>0?0:-1)?.focus();
    }
  }
  function clearSearch() {
    search.value="";
    const params = new URLSearchParams(pager.dataset.state);
    for (const name of ["q","page","preview","reverse","whole_field"]) params.delete(name);
    location.assign("/?"+params+"#first-movie");
  }
  add("Edit",say("Find Next"),()=>find(1));
  add("Edit",say("Find Previous"),()=>find(-1));
  add("Edit",say("Clear Search"),clearSearch);
  const batch=main.querySelector("#batch-selection");
  let prefix="", time=0, range=null, extent=null, lookup;
  function reset() {range=extent=null;}
  batch?.addEventListener("amc-reset-range",reset);
  main.addEventListener("pointerdown",reset);
  // A range keeps the original selection and one set of names per crossed page.
  // Popping a page on reversal preserves movies also shown in another group.
  const rangeKey="amc-keyboard-range";
  const page=Number(pager.dataset.page);
  function extend(list,current,next,crossing=0) {
    if (!range) range={origin:page,id:list[current].id,base:[...batch.movieSelection()].map(([key])=>key),parts:[]};
    const from=page===range.origin ? list.findIndex(a=>a.id===range.id) : page>range.origin ? 0 : list.length-1;
    if (from<0) {reset();return;}
    extent=list[next];
    const boxes=list.slice(Math.min(from,next),Math.max(from,next)+1)
      .map(a=>a.closest("tr,.card").querySelector("input[form=batch-selection]")).filter(Boolean);
    const keep=new Set([...range.base,...range.parts.flat()]);
    if (!batch.selectRange(boxes,keep) || !crossing) return;
    const parts=range.parts.slice();
    if ((page-range.origin)*crossing<0) parts.pop();
    else parts.push(boxes.map(c=>c.name || c.dataset.copyOf));
    try {
      sessionStorage.setItem(rangeKey,JSON.stringify({range:{...range,parts},key:batch.dataset.key,
        version:batch.dataset.version,page:page+crossing,direction:crossing,when:Date.now()}));
      main.movePage(crossing);
    } catch { /* Without session storage a range stays on this page. */ }
  }
  // Restore after the group visibility and edge focus handlers have run.
  if (batch) {
    try {
      const transfer=JSON.parse(sessionStorage.getItem(rangeKey) || "null");
      sessionStorage.removeItem(rangeKey);
      if (transfer?.key===batch.dataset.key && transfer.version===batch.dataset.version &&
          transfer.page===page && Date.now()-transfer.when<30000 &&
          location.hash===(transfer.direction>0?"#first-movie":"#last-movie") &&
          Array.isArray(transfer.range?.base) && Array.isArray(transfer.range.parts))
        queueMicrotask(()=>requestAnimationFrame(()=>{
          const list=titles();
          const index=transfer.direction>0?0:list.length-1;
          if (!list.length || active()!==list[index]) return;
          range=transfer.range;
          extend(list,index,index);
        }));
    } catch { /* Missing or disabled storage leaves a local range. */ }
  }
  // A page miss is resolved against the same filtered, sorted results on the server.
  // Never move focus after the user has left the list or started a new search.
  function findAcrossPages(text) {
    const origin=document.activeElement;
    lookup=setTimeout(async()=>{
      if (prefix!==text || document.activeElement!==origin) return;
      const params=new URLSearchParams(pager.dataset.state);
      params.set("navigation","prefix");
      params.set("title_prefix",text);
      try {
        const response=await fetch("/?"+params,{redirect:"error"});
        if (!response.ok) return;
        const doc=new DOMParser().parseFromString(await response.text(),"text/html");
        const match=doc.querySelector("a[autofocus][id^=movie-]");
        if (!match || prefix!==text || document.activeElement!==origin) return;
        params.delete("title_prefix");
        params.set("navigation","jump");
        params.set("jump",match.id.split("-")[1]);
        location.assign("/?"+params+"#"+match.id);
      } catch { /* Local navigation remains available offline. */ }
    },350);
  }
  document.addEventListener("keydown",event=>{
    if (event.defaultPrevented || event.isComposing || event.altKey || event.metaKey || event.ctrlKey ||
        document.querySelector("dialog:modal") || event.target.closest(".movie-dock")) return;
    clearTimeout(lookup);
    if (event.key.length!==1) prefix="";
    if (event.target===search && event.key==="Escape") {
      event.preventDefault();
      clearSearch();
      return;
    }
    if (event.target!==search && event.target.closest("input,textarea,select,[contenteditable]")) return;
    if (event.key==="F3") {
      event.preventDefault();
      find(event.shiftKey?-1:1);
      return;
    }
    if (!event.target.matches("a[id^=movie-],#catalog-keyboard")) return;
    const list = titles();
    const current = list.indexOf(active());
    const edge=["Home","End"].includes(event.key);
    if (!event.shiftKey || extent!==list[current]) reset();
    if (edge && !event.shiftKey && list.length) {
      event.preventDefault();
      const last=event.key==="End";
      if (!main.moveEdge(last)) list.at(last?-1:0).focus();
      return;
    }
    const arrows=grid ? ["ArrowRight","ArrowLeft","ArrowUp","ArrowDown"] : ["ArrowUp","ArrowDown"];
    if (current>=0 && (grid || event.shiftKey) && (arrows.includes(event.key) || edge)) {
      event.preventDefault();
      const direction = ["ArrowRight","ArrowDown"].includes(event.key)?1:-1;
      const vertical = ["ArrowDown","ArrowUp"].includes(event.key);
      let next = edge ? (event.key==="End"?list.length-1:0) : current+direction;
      if (grid && vertical) {
        const card = i=>list[i].closest(".card");
        const start = card(current);
        while (list[next] && card(next).offsetTop===start.offsetTop) next+=direction;
        // A single row retains the list's previous/next shortcuts.
        if (!list[next] && card(0).offsetTop===card(list.length-1).offsetTop && Number(pager.dataset.pages)===1)
          next=current+direction;
        else if (list[next]) {
          const top = card(next).offsetTop;
          for (let i=next+direction;list[i] && card(i).offsetTop===top;i+=direction)
            if (Math.abs(card(i).offsetLeft-start.offsetLeft)<Math.abs(card(next).offsetLeft-start.offsetLeft)) next=i;
        }
      }
      if (!list[next]) {
        if (event.repeat) return;
        if (!event.shiftKey) main.movePage(direction);
        else if (batch && page+direction>=1 && page+direction<=Number(pager.dataset.pages))
          extend(list,current,direction>0?list.length-1:0,direction);
        return;
      }
      list[next].focus();
      if (event.shiftKey && batch && active()===list[next]) extend(list,current,next);
      return;
    }
    if (event.key.length!==1 || movement.includes(event.key) || !event.target.matches("a[id^=movie-]")) return;
    const now=performance.now();
    if (now-time>=1000) prefix="";
    if (event.key===" " && !prefix) return;
    event.preventDefault();
    prefix+=event.key.toLocaleLowerCase();
    time=now;
    const match=list.find(a=>(a.querySelector("h2") || a).textContent.trim().toLocaleLowerCase().startsWith(prefix));
    if (match) match.focus();
    else if (Number(pager.dataset.pages)>1) findAcrossPages(prefix);
  },true);
  if (grid) grid.addEventListener("click",event=>{
    const card = event.target.closest("article.card");
    if (!card || !(event.ctrlKey || event.metaKey) || event.target.closest("input,label")) return;
    const box = card.querySelector("input[form=batch-selection]");
    if (box) {event.preventDefault();box.click();}
  });
}
"""

# Keep catalog tools, page titles and content aligned when changing routes.
# Paper dimensions for standalone printable reports are independent of this shell.
SHELL_CSS = """
body:has(>header.catalog-header)>:is(header,main,.command-bar,.catalog-workspace,.quick-strip,.binding-tools) {
  max-width:none;width:100%;margin-inline:auto;min-width:0;box-sizing:border-box
}
body>header.catalog-header+header {border-radius:0;border-inline:none}
body>header.catalog-header {padding:.4rem 1rem;gap:.32rem .85rem}
body>header.catalog-header p {flex:1 1 7rem;max-width:none;min-width:0;text-align:left}
body>header.catalog-header #catalog-menu {gap:.22rem;flex-wrap:wrap;min-width:0}
body header.catalog-header #catalog-menu>a,
body header.catalog-header #catalog-menu>details>summary {
  display:flex;align-items:center;gap:.42rem;padding:.44rem .55rem;min-height:38px;line-height:1.25
}
#catalog-menu summary::-webkit-details-marker {display:none}
#catalog-menu summary::after {content:"";width:.38rem;height:.38rem;border:solid currentColor;
  border-width:0 1.5px 1.5px 0;transform:rotate(45deg);margin:0 .2rem .2rem .15rem}
#catalog-menu details[open] summary::after {transform:rotate(225deg);margin-block:.2rem 0}
#catalog-menu>a[href^="/manage?"] {background:#25475d;color:#eef8ff}
#catalog-menu>a[href^="/manage?"]:hover {background:#345e77}
@media(min-width:1050px) {
  #catalog-menu>a:is([href="/preferences"],[href="/edit/new"]),#catalog-menu>.account-menu {
    margin-inline-start:.55rem;position:relative
  }
  #catalog-menu>a:is([href="/preferences"],[href="/edit/new"])::after,#catalog-menu>.account-menu::before {
    content:"";position:absolute;inset-block:22%;left:-.39rem;border-left:1px solid #ffffff47
  }
}
/* Let translated labels wrap as a group when the filename no longer fits. */
@media(min-width:1050px) {
  body>header.catalog-header {padding:.22rem .7rem;column-gap:.6rem}
  body>header.catalog-header p {padding-left:.6rem;flex:1 1 6rem}
  body>header.catalog-header #catalog-menu {width:auto;max-width:100%;margin-left:auto;justify-content:flex-end}
  #catalog-keyboard .table-scroll table:not(.sized-columns) td:has(>.row-actions) {width:1%}
  #catalog-keyboard .table-scroll td .row-actions:not([open]) {margin-left:.4rem}
  #catalog-keyboard .table-scroll td:has(>.row-actions)>a {
    display:inline-flex;align-items:center;min-height:26px;padding-inline:.15rem
  }
  #catalog-keyboard .table-scroll td .row-actions summary {line-height:1.55}
}
@media(min-width:1050px) and (max-width:1450px) {
  body>header.catalog-header #catalog-menu {gap:.08rem}
  body>header.catalog-header #catalog-menu>a,body>header.catalog-header #catalog-menu>details>summary {
    min-height:34px;padding:.3rem .32rem
  }
}
@media(max-width:650px) {
  #catalog-keyboard .catalog-filters.condensed>div:has(>.layout-switch) {display:none}
  #catalog-keyboard .catalog-filters.condensed>.compact-filters {grid-row:2}
  #catalog-keyboard .catalog-history:not(:has(details[open])) {gap:.2rem .65rem}
  #catalog-keyboard .catalog-history :is(#saved-filters,#recent-edits) {margin:0}
  #catalog-keyboard .catalog-history summary {display:list-item;padding-block:.65rem;min-height:44px}
  #catalog-keyboard.phone-list .selection-toggle {display:inline-block;min-height:44px}
  #catalog-keyboard.phone-list #selection-tools.selection-folded {display:none!important}
  #catalog-keyboard.phone-list:has(#clear-selection:disabled) .selection-panel:has(.selection-folded)>details:not([open]) {
    display:none
  }
  #catalog-keyboard .selection-panel .selection-toggle {padding:.25rem .4rem}
  #catalog-keyboard .selection-panel {padding:.15rem .35rem}
  #catalog-keyboard .movie-strip {margin-block:.12rem}
  #catalog-keyboard.phone-list .table-scroll tr:not([hidden]) {padding:.35rem;row-gap:.1rem}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=title] {
    grid-template-columns:minmax(0,1fr) auto auto;gap:.1rem
  }
  #catalog-keyboard.phone-list .table-scroll td[data-phone=title]>.edit-cell {grid-column:3;grid-row:1}
  #catalog-keyboard.phone-list .table-scroll td[data-phone=title]>label {grid-row:1}
  #catalog-keyboard.phone-list .table-scroll table td[data-phone=title]>a {grid-row:1}
}
@media(max-width:1049px) {
  body>header.catalog-header {padding:.4rem .65rem}
  body>header.catalog-header p {text-align:right;flex-basis:3rem}
  body>header.catalog-header #menu-toggle {order:-1;flex:0 0 44px;width:44px;font-size:0;padding:0}
  body>header.catalog-header #menu-toggle::before {content:"";display:inline-block;width:19px;height:2px;background:currentColor;box-shadow:0 6px,0 -6px}
  body>header.catalog-header #menu-toggle[aria-expanded=true]::before {content:"×" / "";font-size:1.5rem;height:auto;box-shadow:none;background:none}
  body>header.catalog-header #catalog-menu>:is(a,details),body>header.catalog-header #catalog-menu>details>summary {min-width:0;min-height:44px}
  body>header.catalog-header #catalog-menu {gap:.4rem}
}

#catalog-menu>a>svg {width:1.13rem;height:1.13rem;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
@media(min-width:1050px) and (max-width:1450px) {#catalog-menu>a>svg {display:none}}
#catalog-menu>a[aria-current=location] {box-shadow:inset 0 -3px #79d8c6}

@media(max-width:850px) {
  #catalog-keyboard .result-tools .movie-strip {order:1;flex:1 1 100%;min-width:0;max-width:100%}
  #catalog-keyboard .movie-strip strong {flex:1 1 4rem;min-width:0}
}
@media(max-width:1049px) {
  body>header.catalog-header {
    display:grid;grid-template-columns:44px minmax(0,1fr) auto;
    grid-template-areas:"menu name tools" "menu file tools" "links links links";
    gap:0 .6rem;align-items:center
  }
  body>header.catalog-header #menu-toggle {grid-area:menu}
  body>header.catalog-header .app-name {grid-area:name;min-width:0;overflow-wrap:anywhere}
  body>header.catalog-header p {grid-area:file;text-align:left;border:0;padding:0;font-size:.81rem}
  body>header.catalog-header #tools-toggle {grid-area:tools;max-width:8rem;white-space:normal;overflow-wrap:anywhere;min-height:44px}
  body>header.catalog-header #catalog-menu:not([hidden]) {
    display:grid;grid-area:links;width:100%;margin-top:.4rem;
    grid-template-columns:repeat(auto-fit,minmax(min(100%,9rem),1fr))
  }
  #catalog-menu>details[open] {grid-column:1/-1}
  #catalog-menu>details>div {position:static;min-width:0;box-shadow:none}
  #catalog-menu>a,#catalog-menu>details>summary {overflow-wrap:anywhere;background:#213e52}
}
@media(max-width:395px) {
  body>header.catalog-header #tools-toggle {max-width:clamp(7.5rem,38vw,9rem);font-size:.82rem;line-height:1.2;padding-inline:.35rem}
  body>header.catalog-header .catalog-mark {display:none}
}

/* Classic keeps the browser's focus ring and uses theme colors for checked states. */
.classic-amc .movie-popup {max-height:85vh;overflow:auto}
.classic-amc #catalog-keyboard .movie-strip button[data-tool=remove] svg {color:var(--danger,#b4403c)}
.classic-amc .command-bar>details>div {max-width:min(28rem,90vw);border-radius:.2rem}
.classic-amc .command-bar>details>div :is(button,summary) {
  white-space:normal;overflow-wrap:anywhere;line-height:1.35;padding:.32rem .55rem;
  font-size:.9rem;border-radius:.15rem;color:var(--ink);background:var(--paper)
}
.classic-amc .command-bar>details>div :is(button,summary):is(:focus-visible,:hover) {
  color:var(--action);background:var(--tint)
}
.classic-amc .command-bar div details {border-left:2px solid var(--line);margin-left:.35rem}
.classic-amc .command-bar div details>button {padding-left:1.25rem}
.classic-amc .command-bar div summary::before {content:"▸ " / ""}
.classic-amc .command-bar div details[open]>summary::before {content:"▾ " / ""}
.classic-amc .command-bar div button[aria-pressed=true] {
  background:var(--tint);box-shadow:inset 3px 0 var(--action);font-weight:650
}
.classic-amc .command-bar div button[aria-pressed=true]::after {content:"✓" / ""}
@media(min-width:651px) {
  .classic-amc .command-bar>details>summary,.classic-amc .command-bar>button {
    padding:.3rem .5rem;font-size:.9rem;border-radius:.18rem
  }
  .classic-amc .command-bar {padding:.2rem .65rem;gap:.12rem}
}
@media(min-width:651px) and (max-width:1049px) {
  body.classic-amc>header.catalog-header {
    grid-template-columns:44px auto minmax(0,1fr) auto;
    grid-template-areas:"menu name file tools" "links links links links";padding-block:.15rem
  }
  .classic-amc .command-bar kbd {display:none}
  .classic-amc #catalog-keyboard .catalog-history:not(:has(details[open])) {float:right}
  .classic-amc #catalog-keyboard .catalog-count {margin:.3rem 0}
  .classic-amc #catalog-keyboard .movie-strip {clear:both;margin-block:.2rem}
}
@media(min-width:851px) {
  .classic-amc #catalog-keyboard .movie-strip {gap:.15rem}
  .classic-amc #catalog-keyboard .movie-strip button {
    border-radius:.15rem;min-width:28px;min-height:28px;padding:.2rem .35rem;
    line-height:1.2
  }
  .classic-amc #catalog-keyboard .movie-strip button:active:not(:disabled) {
    background:var(--tint);box-shadow:inset 1px 1px 2px var(--line)
  }
  .classic-amc .icons-only #catalog-keyboard .movie-strip button:has(svg) {font-size:0}
  .classic-amc .icons-only #catalog-keyboard .movie-strip button svg {width:17px;height:17px;margin:0}
  .classic-amc #catalog-keyboard .movie-strip strong {min-width:0;flex:1 1 4rem}
  .classic-amc #catalog-keyboard .movie-strip :is([data-tool=add],[data-tool=movie-copy],
    [data-tool=loans],[data-tool=help],[data-tool=previous]) {
    margin-left:.36rem;box-shadow:-.23rem 0 0 -.16rem var(--line)
  }
}
@media(min-width:1050px) and (max-width:1199px) {
  body.classic-amc>header.catalog-header {column-gap:.38rem}
  body.classic-amc>header.catalog-header p {flex-basis:4rem;padding-left:.35rem}
  body.classic-amc>header.catalog-header #catalog-menu {font-size:.84rem;gap:.04rem}
  body.classic-amc>header.catalog-header #catalog-menu>a,
  body.classic-amc>header.catalog-header #catalog-menu>details>summary {padding-inline:.22rem}
}
@media(min-width:651px) and (max-width:1199px) and (pointer:fine) {
  .classic-amc.compact #catalog-keyboard .selection-panel {padding:.1rem .4rem;font-size:.88rem}
  .classic-amc.compact #selection-tools>label {min-height:32px!important}
  .classic-amc.compact #catalog-keyboard :is(#selection-tools button,#selection-tools select, .selection-panel summary) {
    min-height:32px;padding-block:.18rem
  }
  .classic-amc.compact #catalog-keyboard .table-scroll table :is(td,th) {
    padding-block:.15rem;font-size:.86rem
  }
  .classic-amc.compact #catalog-keyboard .table-scroll table:not(.sized-columns) :is(td,th) {
    padding-inline:.25rem
  }
  .classic-amc.compact #catalog-keyboard .table-scroll table:not(.sized-columns) th:has(.column-resize) {
    padding-right:1rem;white-space:nowrap
  }
  .classic-amc.compact #catalog-keyboard .table-scroll table:not(.sized-columns) td[data-cell]:has(>.edit-cell) {
    position:relative;padding-inline-end:2.1rem
  }
  .classic-amc.compact #catalog-keyboard .table-scroll table:not(.sized-columns) td[data-cell]>.edit-cell {
    position:absolute;inset-inline-end:.15rem;top:50%;transform:translateY(-50%);margin:0
  }
  .classic-amc.compact #catalog-keyboard .table-scroll table:not(.sized-columns) td:has(a[id^=movie-]) {min-width:11.5rem}
  .classic-amc.compact #catalog-keyboard .table-scroll table:not(.sized-columns) .poster-cell {width:2.4rem}
  .classic-amc.compact #catalog-keyboard .table-scroll :is(td,th) :is(a,summary,label) {
    padding-block:.1rem;min-height:26px;line-height:1.55
  }
  .classic-amc.compact #catalog-keyboard .table-scroll td:has(>.row-actions:not([open])) {
    white-space:nowrap;width:1%
  }
  .classic-amc.compact #catalog-keyboard .catalog-split td .row-actions:not([open]) summary {
    font-size:0;list-style:none;padding-inline:.15rem;vertical-align:middle;min-width:24px;text-align:center
  }
  .classic-amc.compact #catalog-keyboard .catalog-split td .row-actions:not([open]) summary::before {
    content:"•••" / "";font-size:.75rem;line-height:1.75;color:var(--accent)
  }
  .classic-amc.compact #catalog-keyboard .table-scroll td .row-actions:not([open]) {
    display:inline-block;margin-left:.35rem
  }
  .classic-amc.compact #catalog-keyboard .table-scroll td:has(>.row-actions:not([open]))>a {
    display:inline-flex;align-items:center
  }
  .classic-amc.compact:not(.posters-large) #catalog-keyboard .table-scroll :is(.poster-placeholder,.poster-thumb) {
    width:23px;height:32px
  }
}
@media(max-width:650px) {
  .classic-amc #catalog-keyboard .selection-toggle {display:inline-block;min-height:44px}
  .classic-amc #catalog-keyboard #selection-tools.selection-folded {display:none!important}
  .classic-amc #catalog-keyboard:has(#clear-selection:disabled) .selection-panel:has(.selection-folded)>details:not([open]) {
    display:none
  }
}
"""
