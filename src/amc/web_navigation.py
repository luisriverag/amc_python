"""Catalog movement, group disclosure and portable command identities."""

import json
from functools import lru_cache

from .texts import LANGUAGES, translate

TEXTS = (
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
  .command-bar button.side-toggle {display:none}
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
  #catalog-keyboard .table-scroll table:not(.sized-columns) .poster-cell {width:48px}
  #catalog-keyboard .table-scroll table:not(.sized-columns) td a[id^=movie-] {display:flex;width:34vw}
}
@media(max-width:650px) {
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-panel {justify-content:space-between}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-panel summary {min-height:44px;line-height:1.3}
  html:is([data-text-scale="125"],[data-text-scale="150"]) #catalog-keyboard .selection-toggle {padding:.2rem;font-size:.8rem}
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
const toolbarTools = new Set(["previous","next","open","links","select","edit","picture","dock","import","export","backup","copy","download","paste"]);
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

function catalogGroups(main,add) {
  const controls = [];
  for (const heading of main.querySelectorAll(".group-row,.group-heading")) {
    const link = heading.querySelector("a");
    if (!link) continue;
    const toggle = desktopButton("▾", () => expand(toggle.getAttribute("aria-expanded") !== "true"));
    toggle.className = "group-toggle";
    toggle.setAttribute("aria-label",link.textContent);
    toggle.setAttribute("aria-expanded","true");
    link.before(toggle);
    function expand(open) {
      toggle.setAttribute("aria-expanded",String(open));
      toggle.textContent = open ? "▾" : "▸";
      for (let row=heading.nextElementSibling;row && !row.matches(".group-heading,.group-row");row=row.nextElementSibling)
        row.hidden = !open;
    }
    toggle.onkeydown = event => {
      if (["ArrowLeft","ArrowRight"].includes(event.key)) {
        event.preventDefault();
        expand(event.key==="ArrowRight");
      }
    };
    controls.push(expand);
  }
  if (controls.length) {
    add("View", say("Open All Groups"), ()=>controls.forEach(expand=>expand(true)));
    add("View", say("Close All Groups"), ()=>controls.forEach(expand=>expand(false)));
  }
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
function catalogMovement(main,add) {
  compactSelection(main);
  catalogGroups(main,add);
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
  let prefix="", time=0, anchor=null;
  document.addEventListener("keydown",event=>{
    if (event.defaultPrevented || event.isComposing || event.altKey || event.metaKey || event.ctrlKey ||
        document.querySelector("dialog:modal") || event.target.closest(".movie-dock")) return;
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
    if (grid && current>=0 && ["ArrowRight","ArrowLeft","ArrowUp","ArrowDown"].includes(event.key)) {
      event.preventDefault();
      const direction = ["ArrowRight","ArrowDown"].includes(event.key)?1:-1;
      const vertical = ["ArrowDown","ArrowUp"].includes(event.key);
      let next = current+direction;
      if (vertical) {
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
      if (!list[next]) {if (!event.repeat && !event.shiftKey) main.movePage(direction);return;}
      if (event.shiftKey) {
        if (!anchor || !list.includes(anchor)) anchor=list[current];
        const from=list.indexOf(anchor);
        const boxes=list.slice(Math.min(from,next),Math.max(from,next)+1).map(a=>a.closest(".card").querySelector("input[form=batch-selection]")).filter(Boolean);
        document.getElementById("batch-selection")?.selectRange(boxes);
      } else anchor=null;
      list[next].focus();
      return;
    }
    if (event.key.length!==1 || event.key===" " || movement.includes(event.key)) return;
    const now=performance.now();
    prefix=(now-time<1000?prefix:"")+event.key.toLocaleLowerCase();
    time=now;
    const match=list.find(a=>(a.querySelector("h2") || a).textContent.trim().toLocaleLowerCase().startsWith(prefix));
    if (match) { event.preventDefault(); match.focus(); }
  },true);
  if (grid) grid.addEventListener("click",event=>{
    const card = event.target.closest("article.card");
    if (!card || !(event.ctrlKey || event.metaKey) || event.target.closest("input,label")) return;
    const box = card.querySelector("input[form=batch-selection]");
    if (box) {event.preventDefault();box.click();}
  });
}
"""
