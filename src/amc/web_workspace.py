"""Desktop-style split view and local workspace controls."""

WORKSPACE_TEXTS = (
    "Customize Toolbars",
    "Restore defaults",
    "Scroll movie list separately",
    "General information",
    "Cast and crew",
    "Media details",
    "Icon-only movie toolbar",
    "Grid Settings",
    "Grid font",
    "Font (blank for default)",
    "Toolbar Icon Theme",
    "Show Custom Fields",
    "Hide Custom Fields",
    "Text only",
    "Outline",
    "Color",
    "Text size",
    "Default",
    "Serif",
    "Monospace",
    "Sans serif",
    "Filters and sorting",
    "Workspace name",
    "Save Workspace",
    "Load Workspace",
    "Delete",
    "Workspace saved",
    "Show Movie Toolbar",
    "Show Status Bar",
    "Show File Toolbar",
    "Show Picture Toolbar",
    "Previous Movie",
    "Next Movie",
    "View Picture",
    "No poster assigned",
    "Movie number",
    "Workspace",
    "Customize Workspace",
    "Classic AMC",
    "Restore previous workspace",
    "List on the left, details on the right, compact filters and rows.",
    "Reset catalog layout",
    "Show catalog tools",
    "Give Movie List More Space",
    "Give Preview More Space",
    "Resize sidebar",
    "Compact filter bar",
    "Resize preview",
    "Preview unavailable",
    "Open preview",
    "Compact rows",
    "Close",
)

WORKSPACE_CSS = """
.catalog-workspace[data-icon-theme=color] :is(.movie-strip,.catalog-tools,.layout-switch) svg {
  color:var(--action);stroke-width:2.2
}
.catalog-workspace[data-icon-theme=color] .movie-strip .picture-tool svg,
.catalog-workspace[data-icon-theme=color] .catalog-tools section:nth-of-type(even) svg {color:var(--accent)}
.catalog-workspace[data-icon-theme=color] .layout-switch button[aria-pressed=true] svg {color:inherit}
.catalog-workspace[data-icon-theme=color] .movie-strip button:disabled svg {color:var(--muted)}
.catalog-workspace[data-icon-theme=text] :is(.movie-strip,.catalog-tools,.layout-switch) svg {display:none}
.catalog-workspace[data-icon-theme=text] #catalog-keyboard .movie-strip button:has(svg) {font-size:.9rem!important}
.workspace-options .grid-family {width:100%;min-width:0}
.sidebar-handle {display:none}
@media(min-width:1050px) {
  body:not(:has(aside.movie-dock)) .catalog-workspace:not(.tools-off):has(.sidebar-handle) {
    grid-template-columns:minmax(0,min(var(--tools-width),34%)) 14px minmax(0,1fr)
  }
  body:not(:has(aside.movie-dock)) .catalog-workspace:not(.tools-off) .sidebar-handle {
    display:grid;place-items:center;cursor:col-resize;touch-action:none;align-self:start;
    position:sticky;top:4rem;height:var(--sidebar-height,70vh);max-height:calc(100vh - 5rem)
  }
  .sidebar-handle::before {content:"";height:3rem;border-left:4px solid var(--muted);border-radius:1rem}
  .sidebar-handle:is(:hover,:focus-visible)::before {border-color:var(--action);height:5rem}
  .catalog-workspace:not(.tools-off) .sidebar-handle+#catalog-keyboard {padding-left:0}
  .catalog-workspace #catalog-tools :is(a,summary) {overflow-wrap:anywhere}
  .catalog-workspace #catalog-tools h2 button {color:var(--accent);font-weight:650}
  .catalog-workspace #catalog-tools section {padding:.4rem}
  .catalog-workspace #catalog-tools section a {gap:.4rem}
  #catalog-keyboard .layout-switch svg {width:1rem;height:1rem;vertical-align:-.2rem;margin-right:.25rem;stroke:currentColor;fill:none;stroke-width:1.75}
  #catalog-keyboard .layout-switch button {white-space:nowrap}
  .compact-filter-bar #catalog-keyboard .catalog-filters.condensed .filter-extra {display:none}
  .compact-filter-bar #catalog-keyboard .compact-filters {display:block}
  #catalog-keyboard .movie-strip strong {padding-inline-end:.4rem}
  #catalog-keyboard .movie-strip button:disabled {color:var(--muted)}
}
@media(max-width:1240px) {.layout-switch svg {display:none}}
@media(min-width:1050px) and (max-width:1240px) {
  body header.catalog-header {column-gap:.6rem;padding-inline:.65rem}
  body header.catalog-header #catalog-menu>:is(a,details>summary) {padding-inline:.28rem}
  body header.catalog-header #catalog-menu {column-gap:.1rem;width:auto}
  #catalog-keyboard .catalog-split table:not(.sized-columns) :is(td,th) {padding-inline:.36rem}
  #catalog-keyboard .catalog-split table:not(.sized-columns) th:has(.column-resize) {padding-right:.9rem}
  #catalog-keyboard .catalog-split table:not(.sized-columns) td:has(a[id^=movie-]) {min-width:9rem}
  #catalog-keyboard .movie-strip button:has(svg) {font-size:0;padding:.36rem .62rem}
  #catalog-keyboard .movie-strip button svg {width:1.04rem;height:1.04rem;margin:0}
}
@media(min-width:851px) {
  #catalog-preview:has(.preview-sections) {padding:.8rem}
  #catalog-preview:has([data-section=general]>h3.sr-only) {container-type:inline-size}
  @container (min-width:31rem) {
    #catalog-preview .preview-sections button:not([hidden]) {flex-basis:7rem}
    #catalog-preview [data-section=general]:has(>img,>.open-picture) {
      display:grid;grid-template-columns:minmax(0,29%) minmax(0,1fr);
      align-items:start;gap:.65rem
    }
    #catalog-preview [data-section=general] :is(img,.open-picture) {
      max-width:100%;margin:0 auto;object-fit:contain
    }
    #catalog-preview [data-section=general]:has(>img,>.open-picture):not([hidden])>dl {margin-top:0}
  }
  #catalog-preview:has(.preview-sections)>h2 {line-height:1.25;margin:.45rem 0 .75rem;overflow-wrap:anywhere}
  #catalog-preview .preview-sections {top:-.8rem;gap:.12rem;padding-top:.12rem}
  #catalog-preview .preview-sections button {flex:1 1 43%;overflow-wrap:anywhere;padding:.45rem .4rem;border-radius:.3rem .3rem 0 0}
  #catalog-preview .preview-sections button:not([aria-pressed=true]) {background:var(--soft)}
  #catalog-preview .preview-sections button:hover {text-decoration:underline}
  #catalog-preview [data-section]:not([data-section=extras])>dl {
    margin:.6rem 0;gap:0;border:1px solid var(--line);border-radius:.35rem;overflow:hidden
  }
  #catalog-preview [data-section]:not([data-section=extras])>dl>:is(dt,dd) {
    padding:.35rem .5rem;overflow-wrap:anywhere;border-bottom:1px solid var(--line)
  }
  #catalog-preview [data-section]:not([data-section=extras])>dl>dt {background:var(--soft);color:inherit}
  #catalog-preview [data-section]:not([data-section=extras])>dl>:nth-last-child(-n+2) {border-bottom:0}
}

.toolbar-settings {margin:.5rem 0;border-block:1px solid var(--line);padding:.6rem 0}
.toolbar-settings>div {max-height:16rem;overflow:auto}
.toolbar-settings>div>div {display:flex;align-items:center;gap:.45rem;border-bottom:1px solid var(--line)}
.toolbar-settings label {flex:1}
.workspace-options .toolbar-settings>div button {padding:.3rem .6rem;margin:0}
.toolbar-settings button:disabled {opacity:.4}
.movie-strip [data-tool][hidden] {display:none!important}
.preview-sections {display:flex;gap:.3rem;flex-wrap:wrap;border-bottom:1px solid var(--line);margin:.6rem 0}
.preview-sections button {border:0;border-bottom:3px solid transparent;background:transparent;color:var(--accent);font-weight:550;font-size:.88rem}
.preview-sections button[aria-pressed=true] {border-color:var(--action);color:var(--action);background:var(--tint)}
@media(min-width:1050px) and (min-height:680px) {
  body:has(.catalog-workspace.docked) :is(.catalog-header,.command-bar,.catalog-workspace,.quick-strip) {max-width:none}
  .docked #catalog-keyboard>:is(.table-scroll,.catalog-split,.poster-grid) {height:var(--pane-height);min-height:220px}
  .docked #catalog-keyboard>.poster-grid {overflow:auto;align-content:start}
  .docked .catalog-split {grid-template-rows:minmax(0,1fr)}
  .docked .catalog-split :is(.table-scroll,.catalog-preview,.preview-handle) {position:static;height:100%;max-height:none;overflow:auto}
  .docked .table-scroll {background:var(--paper);scroll-padding-top:3rem}
  .docked .table-scroll thead {position:sticky;top:0;z-index:3;box-shadow:0 1px var(--line)}
  .docked #catalog-keyboard:has(>.table-scroll,>.catalog-split,>.poster-grid)>.catalog-pager+p {display:none}
  .docked #catalog-keyboard {margin:0 auto}
  .docked #catalog-tools {align-self:start;max-height:var(--sidebar-height,calc(100vh - 8rem))}
  .docked .catalog-split .catalog-preview>p:first-child a {color:var(--accent);font-size:.9rem;font-weight:600;text-decoration:none}
  .docked .catalog-split .catalog-preview>p:first-child a:hover {text-decoration:underline}
  .docked .catalog-preview h2 {font-size:1.28rem}
  .docked .catalog-preview [data-section] dl {font-size:.93rem;line-height:1.45}
  .docked .catalog-preview dt {color:var(--muted);font-weight:550}
  .docked .preview-sections {position:sticky;top:-1rem;background:var(--paper);z-index:1}
  .docked .table-scroll :is(tr,a[id^=movie-]) {scroll-margin-bottom:.3rem}

}

.catalog-workspace .table-scroll table :is(td,th),.catalog-workspace .poster-grid .card h2 {
  font-family:var(--grid-font, inherit);font-size:var(--grid-size, inherit)
}
.catalog-workspace .choose-group {font-size:.8rem;margin-left:.75rem;padding:.2rem .5rem;border-radius:.35rem}
.catalog-workspace #selection-by {width:auto;min-width:0;max-width:100%;padding:.4rem;font-size:.88rem}

/* Keep the record, editor and management pages consistent with the catalog. */
body header:not(.catalog-header) {display:flex;align-items:center;gap:.45rem 1rem;flex-wrap:wrap;border-radius:0 0 .75rem .75rem}
body header:not(.catalog-header) h1 {font-size:1.55rem;line-height:1.25;margin:.35rem 0;flex:1 1 16rem}
body header:not(.catalog-header) a {padding:.4rem .65rem;background:#2c4457;border-radius:.35rem;text-decoration:none}
body header:not(.catalog-header) a:hover {background:#3e5870}
body:not(:has(.catalog-workspace)) main a {color:var(--accent);text-underline-offset:.18em}
body:not(:has(.catalog-workspace)) main :is(button,input[type=submit]):not(.open-picture,.movie-tabs button,.editor-actions button,.editor-footer button,.search-help button) {background:#fff;border:1px solid #9cadbd;border-radius:.4rem;color:var(--accent)}
body:not(:has(.catalog-workspace)) main .workflow-form {padding:1rem;background:var(--paper);border:1px solid var(--line);border-radius:.7rem}
.workflow-form fieldset {border:1px solid var(--line);border-radius:.45rem}
.workflow-form legend {font-weight:600;color:var(--accent)}
main.details>section {min-width:0}
main.details>section>nav:has(a[rel]) {padding:0 0 .75rem;justify-content:space-between;gap:.6rem;flex-wrap:wrap}
main.details>section>nav a[rel] {background:#edf3f9;padding:.55rem .8rem;border-radius:.4rem;text-decoration:none;font-weight:600}
main.details>section>nav a[rel=prev]::before {content:"← "}
main.details>section>nav a[rel=next]::after {content:" →"}
main.details>section>nav a[rel=next] {margin-left:auto}
main.details>section>dl {display:grid;grid-template-columns:minmax(6rem,25%) minmax(0,1fr)}
main.details>section>dl :is(dt,dd) {margin:0;padding:.6rem .5rem;border-bottom:1px solid #dfe6ec;overflow-wrap:anywhere}
main.details>section>dl dt {background:#f3f6f9;color:#395267}
@media(min-width:851px) {
  main.details>.open-picture {position:sticky;top:1rem}
  main.details>.open-picture img {border-radius:.45rem;max-height:75vh}
}
@media(max-width:650px) {
  main.details>section>dl {display:block}
  main.details>section>dl dt {border:0}
  main.details>section>dl dd {border:0;margin-bottom:.3rem}
}

.catalog-tools section a:has(svg) {display:flex;align-items:center;gap:.55rem}
.movie-strip svg {vertical-align:-.18em;margin-right:.38em}
.movie-strip svg,.catalog-tools svg {width:1.05rem;height:1.05rem;flex:none;stroke:currentColor;stroke-width:1.8;fill:none;stroke-linecap:round;stroke-linejoin:round}
.catalog-tools section a:hover svg {stroke:#087365}
.catalog-history {display:flex;flex-wrap:wrap;gap:.4rem 1.25rem}
.catalog-history :is(#saved-filters,#recent-edits) {border:0;background:transparent;padding:0;margin:.4rem 0 0;font-size:.92rem}
.catalog-history details[open] {flex-basis:100%}
.catalog-history details[open]:is(#saved-filters,#recent-edits) {padding:.6rem 1rem;background:white;border:1px solid var(--line)}
.catalog-workspace .catalog-count {font-size:.9rem;font-variant-numeric:tabular-nums;margin:.45rem 0}
.catalog-workspace .catalog-filters,.catalog-workspace .selection-panel,.catalog-workspace .table-scroll {border-radius:.5rem}
.catalog-workspace .table-scroll th {background:#dce7ef}
.catalog-workspace .table-scroll tr.active-movie td:last-child {background:#e8f4f2}
.catalog-workspace .selection-panel {border-bottom:0;border-radius:.5rem .5rem 0 0;margin-bottom:0}
.catalog-workspace .selection-panel+.table-scroll {border-radius:0 0 .5rem .5rem}
.catalog-workspace .catalog-filters>label:has(select) select {font-weight:400}
.catalog-filters .compact-filters {display:none}
@media(min-width:1050px) {
  .catalog-workspace .catalog-filters {font-size:.94rem}
  .catalog-workspace .catalog-filters label:has(select) {max-width:14rem}
  .catalog-workspace .catalog-filters .catalog-search {flex:1 1 18rem}
  .catalog-workspace .catalog-filters>label:has(select[name=sort]) {flex:1 1 10rem}
  .catalog-workspace #selection-tools button {padding:.35rem .55rem;font-size:.9rem}
  .catalog-workspace .catalog-tools a {font-weight:500;line-height:1.35}
  .catalog-workspace .catalog-tools {border-radius:.5rem}
  .catalog-workspace .table-scroll th {padding-block:.5rem}
}
@media(max-width:650px) {
  .catalog-workspace .catalog-filters .compact-filters {display:block;grid-column:1/-1;background:#e6eef5;color:var(--accent);border:1px solid var(--line)}
  .catalog-filters .compact-filters::before {content:"▸ ";font-size:.85em}
  .catalog-filters .compact-filters[aria-expanded=true]::before {content:"▾ "}
  .catalog-workspace .table-scroll table:not(.sized-columns) .poster-cell {width:3.2rem;padding:.2rem}
  .catalog-workspace .table-scroll table:not(.sized-columns) :is(.poster-placeholder,.poster-thumb) {width:38px;height:55px}
  .catalog-workspace .table-scroll table:not(.sized-columns) td:has(a[id^=movie-]) {min-width:8rem}
  .catalog-workspace .table-scroll td:has(a[id^=movie-]) a {max-width:100%;overflow-wrap:anywhere}
  .catalog-workspace .table-scroll th {padding-left:.4rem}
  .catalog-workspace .catalog-filters.condensed .filter-extra {display:none}
  .catalog-workspace .catalog-filters.condensed>.catalog-search {grid-column:1/2}
  .catalog-workspace .catalog-filters.condensed>button:not([type],[name]) {grid-column:2;grid-row:1}
  .catalog-workspace .catalog-filters.condensed {grid-template-columns:minmax(0,1fr) auto}
  .catalog-history summary {padding-block:.5rem}
  .catalog-workspace .catalog-filters:not(.condensed) .compact-filters {grid-row:5}
}

.workspace-options :is(input:not([type=checkbox]),select) {width:100%;margin-top:.5rem}
.workspace-options fieldset {border:1px solid var(--line);border-radius:.5rem;margin:.5rem 0;min-width:0}
.workspace-options p:empty {display:none}
.catalog-workspace .movie-strip {display:flex;align-items:center;gap:.35rem;flex-wrap:wrap;margin:.6rem 0}
.movie-strip button {border:1px solid var(--line);border-radius:.4rem;background:var(--paper);color:var(--accent);padding:.36rem .65rem;font-size:.92rem;font-weight:550}
.movie-strip button:hover:not(:disabled) {background:#dce7f1}
.movie-strip button:disabled {color:#738392}
.movie-strip strong {max-width:22rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-right:auto}
.movie-off .movie-tool,.file-off .file-tool,.pictures-off .picture-tool,.status-off .catalog-count {display:none}
@media(max-width:850px) {.catalog-workspace .movie-strip {display:none}}

@media(min-width:1050px) {
  .catalog-workspace.tools-off:has(.catalog-tools) {grid-template-columns:minmax(0,1fr)}
  .catalog-workspace.tools-off .catalog-tools {display:none}
}
@media(min-width:851px) {
  .catalog-split:has(.preview-handle) {grid-template-columns:minmax(0,var(--list-width,60%)) 1rem minmax(0,1fr);gap:0}
  .preview-handle {cursor:col-resize;touch-action:none;position:sticky;top:.5rem;height:min(70vh,28rem);display:grid;place-items:center}
  .preview-handle::before {content:"";height:3rem;width:4px;border-radius:4px;background:#8399aa}
  .preview-handle:is(:hover,:focus-visible)::before {background:var(--accent)}
  .catalog-preview>p:first-child {margin:0 0 .75rem;line-height:1.75}
  .catalog-preview [data-section] dl {display:grid;grid-template-columns:minmax(0,34%) minmax(0,1fr);gap:.65rem}
  .catalog-preview :is(dd,dt) {margin:0}
  .catalog-preview[aria-busy=true] {opacity:.55;pointer-events:none}
}
@media(max-width:850px) {.preview-handle {display:none}}
.workspace-options {border:1px solid var(--line);border-radius:.8rem;color:inherit;width:min(25rem,94vw)}
.workspace-options::backdrop {background:#10233470}
.workspace-options h2 {margin-top:0;font-size:1.2rem}
.workspace-options label {display:block;padding:.6rem 0}
.workspace-options .classic-workspace {display:flex;align-items:center;gap:.45rem;flex-wrap:wrap;margin-block:.6rem;padding:.4rem;border-left:3px solid var(--action);background:var(--tint)}
.workspace-options .classic-workspace button {margin:0;white-space:normal}
.workspace-options .classic-workspace small {flex:1 1 12rem;overflow-wrap:anywhere}
.workspace-options .classic-workspace span:empty {display:none}
.workspace-options button {border:1px solid var(--line);background:#edf3f9;border-radius:.35rem;color:var(--accent);margin:.6rem .5rem 0 0}
"""

WORKSPACE_SCRIPT = """
function prependIcon(control,path) {
    const ns = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(ns,"svg");
    icon.setAttribute("viewBox","0 0 24 24");
    icon.setAttribute("aria-hidden","true");
    const line = document.createElementNS(ns,"path");
    line.setAttribute("d",path);
    icon.append(line);
    control.prepend(icon);
}
function decorateCatalog(workspace) {
  const paths = {
    collections:"M4 4h16v16H4z M8 4v16 M12 9h5m-5 5h5",
    insights:"M3 4v16h18 M8 16v-4m5 4V6m5 10V9",
    clean:"M4 20l5-8 3 3-8 5z M10 13l9-10 2 2-10 9 M12 20h8",
    rescan:"M3 7V3h4m10 0h4v4M3 17v4h4m10 0h4v-4M3 12h18",
    rollback:"M8 4l-6 6 6 6 M3 10h10q7 0 7 9",
    import:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    export:"M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5",
    "convert-pictures":"M3 4h18v16H3z M3 16l6-6 6 6 3-3 3 3 M16 8h1",
    template:"M3 4h18v16H3z M3 9h18 M10 9v11",
    scripts:"M8 6l-6 6 6 6M16 6l6 6-6 6M14 3l-4 18",
    backup:"M4 4v6h6M4 10a8 8 0 1 1 1 7M12 7v5l3 2",
    health:"M2 12h5l3-8 4 16 3-8h5",
    duplicates:"M3 3h12v12H3z M9 15v6h12V9h-6",
    "assign-pictures":"M3 4h18v16H3zM12 8v8M8 12h8",
    pictures:"M3 4h18v16H3z M8 12h8",
    "sort-extras":"M4 5h10M4 11h7M4 17h4M17 7v13m-4-4 4 4 4-4",
    renumber:"M9 3 6 21M18 3l-3 18M3 9h18M2 15h18"
  };
  for (const link of workspace.querySelectorAll(".catalog-tools a")) {
    const path = paths[link.pathname.split("/").pop()];
    if (path) prependIcon(link,path);
    else if(workspace.hasAttribute("data-tool-home"))
      prependIcon(link,link.closest("section")===workspace.querySelector("section:last-child")?
        "M3 7h8m4 0h6M3 17h3m4 0h11 M11 4h4v6h-4z M6 14h4v6H6z":
        "M3 6h7l2 2h9v12H3z M3 11h18");
  }
  const filters = workspace.querySelector(".catalog-filters");
  if (!filters) return;
  const layoutIcons = {
    Table:"M3 4h18v16H3z M3 9h18 M3 14h18 M9 9v11",
    Details:"M3 4h18v16H3z M11 4v16 M5 9h4m-4 4h4m-4 4h4 M13 8h6m-6 4h5",
    Posters:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    Poster:"M5 2h14v20H5z M5 17l5-6 3 3 2-2 4 5 M14 7h2",
    HTML:"M8 6l-6 6 6 6 M16 6l6 6-6 6 M14 3l-4 18"
  };
  filters.querySelectorAll(".layout-switch button").forEach((button,index)=>{
    const icon=layoutIcons[filters.elements.layout.options[index]?.value];
    if (icon) prependIcon(button,icon);
  });
  const history = document.createElement("div");
  history.className = "catalog-history";
  for (const node of workspace.querySelectorAll("#saved-filters,#recent-edits")) history.append(node);
  if (history.childElementCount) filters.after(history);
  const toggle = document.createElement("button");
  toggle.className = "compact-filters";
  toggle.type = "button";
  toggle.textContent = say("Filters and sorting");
  const more = filters.querySelector(".catalog-more-filters");
  const quick = filters.querySelectorAll(":scope>label:not(.catalog-search),:scope>button[name=navigation],:scope>.catalog-more-filters");
  for (const item of quick) item.classList.add("filter-extra");
  function expand(on) {
    toggle.setAttribute("aria-expanded", String(on));
    filters.classList.toggle("condensed", !on);
  }
  expand(more.open || filters.elements.view.value !== "All" || !!filters.elements.group?.value);
  toggle.onclick = () => expand(toggle.getAttribute("aria-expanded") !== "true");
  more.addEventListener("toggle", () => { if (more.open) expand(true); });
  more.before(toggle);
}

function setupWorkspace(bar, add) {
  const workspace = document.querySelector(".catalog-workspace");
  decorateCatalog(workspace);
  const split = workspace.querySelector(".catalog-split");
  const key = "amc-workspace-v1";
  const compact = document.body.classList.contains("compact");
  let prefs = {};
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (saved && typeof saved === "object" && !Array.isArray(saved)) prefs = saved;
  } catch { /* Use page defaults in restricted browser profiles. */ }
  function save() {
    try { localStorage.setItem(key, JSON.stringify(prefs)); } catch {}
  }
  const options = document.createElement("dialog");
  options.className = "workspace-options";
  const heading = document.createElement("h2");
  heading.id = "workspace-title";
  heading.textContent = say("Customize Workspace");
  options.setAttribute("aria-labelledby", heading.id);
  options.append(heading, themeControl());
  const fields = [];
  function setting(label, name, fallback, apply) {
    const row = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.dataset.setting = name;
    row.append(box, " " + say(label));
    options.append(row);
    function refresh() {
      box.checked = typeof prefs[name] === "boolean" ? prefs[name] : fallback;
      apply(box.checked);
    }
    fields.push(refresh);
    box.onchange = () => { prefs[name] = box.checked; refresh(); save(); };
    refresh();
  }
  const tools=workspace.querySelector(".catalog-tools");
  if (tools) {
    const sidebar=document.createElement("div");
    sidebar.className="sidebar-handle";
    sidebar.setAttribute("aria-controls",tools.id);
    tools.after(sidebar);
    divider(sidebar,"Resize sidebar","sidebar",176,352,232,8,
      px=>workspace.style.setProperty("--tools-width",px+"px"),
      (delta,start)=>start+delta);
    setting("Show catalog tools", "tools", true, on => workspace.classList.toggle("tools-off", !on));
  }
  setting("Compact filter bar", "filters", false, on => workspace.classList.toggle("compact-filter-bar",on));
  setting("Scroll movie list separately", "dock", true, on => workspace.classList.toggle("docked",on));
  setupCatalogPanes(workspace);
  setting("Keep menus in view", "pin", true, on => document.body.classList.toggle("pinned-menu",on));
  setting("Show grid lines", "lines", true, on => workspace.classList.toggle("grid-lines",on));
  setting("Compact rows", "compact", compact, on => document.body.classList.toggle("compact", on));
  const theme = document.createElement("select");
  for (const [value,name] of [["outline","Outline"],["color","Color"],["text","Text only"]])
    theme.add(new Option(say(name),value));
  const themeLabel=document.createElement("label");
  themeLabel.append(say("Toolbar Icon Theme"),theme);
  options.append(themeLabel);
  setting("Icon-only movie toolbar", "icons", false, on => workspace.classList.toggle("icons-only",on));
  const icons=options.querySelector('[data-setting=icons]');
  function applyTheme() {
    theme.value=["text","color"].includes(prefs.iconTheme)?prefs.iconTheme:"outline";
    workspace.dataset.iconTheme=theme.value;
    icons.disabled=theme.value==="text";
    icons.checked=!icons.disabled && prefs.icons===true;
    workspace.classList.toggle("icons-only",icons.checked);
  }
  theme.onchange=()=>{prefs.iconTheme=theme.value;applyTheme();save();};
  fields.push(applyTheme);
  applyTheme();
  setting("Show Movie Toolbar", "movie", true, on => workspace.classList.toggle("movie-off", !on));
  setting("Show titles below posters", "titles", !document.body.classList.contains("no-names"),
    on => document.body.classList.toggle("no-names",!on));
  if (workspace.querySelector("#batch-selection")) {
    setting("Show Extras Toolbar","extras",true,on=>workspace.classList.toggle("extras-off",!on));
    const label = document.createElement("label");
    label.append(say("Double-click on a movie"));
    const action = document.createElement("select");
    for (const [id,title] of [["cell","Edit cell"],["open","Open movie"],["edit","Edit"],["dock","Dock editor"]])
      action.add(new Option(say(title),id));
    function useAction() {
      action.value = ["cell","open","edit","dock"].includes(prefs.doubleClick)?prefs.doubleClick:"cell";
      workspace.querySelector("main").dataset.doubleClick = action.value;
    }
    action.onchange=()=>{prefs.doubleClick=action.value;useAction();save();};
    fields.push(useAction);
    useAction();
    label.append(action);
    options.append(label);
  }
  setting("Show Status Bar", "status", true, on => workspace.classList.toggle("status-off", !on));
  setting("Show Picture Toolbar", "pictures", true, on => workspace.classList.toggle("pictures-off", !on));
  if (workspace.querySelector(".catalog-tools")) {
    setting("Show File Toolbar", "file", false, on => workspace.classList.toggle("file-off", !on));
  }
  const grid = document.createElement("fieldset");
  const gridTitle = document.createElement("legend");
  gridTitle.textContent = say("Grid Settings");
  grid.append(gridTitle);
  function gridChoice(key, title, choices, property) {
    const label = document.createElement("label");
    const control = document.createElement("select");
    for (const [value,name] of choices) control.add(new Option(say(name),value));
    label.append(say(title),control);
    grid.append(label);
    function apply() {
      control.value = choices.some(([value]) => value === prefs[key]) ? prefs[key] : "";
      workspace.style.setProperty(property,control.value);
    }
    fields.push(apply);
    control.onchange = () => { prefs[key] = control.value; apply(); save(); };
    apply();
    return control;
  }
  const font = gridChoice("font", "Grid font", [
    ["","Default"],["sans-serif","Sans serif"],["serif","Serif"],["monospace","Monospace"]
  ],"--grid-font");
  const family=document.createElement("input");
  family.className="grid-family";
  family.maxLength=80;
  family.placeholder="Arial";
  const familyLabel=document.createElement("label");
  familyLabel.append(say("Font (blank for default)"),family);
  grid.append(familyLabel);
  function applyFamily() {
    const name=typeof prefs.family==="string"?prefs.family.trim().slice(0,80):"";
    family.value=name;
    const fallback=font.value || "system-ui";
    if (name) workspace.style.setProperty("--grid-font",'"'+CSS.escape(name)+'", '+fallback);
    else workspace.style.setProperty("--grid-font",font.value);
  }
  family.onchange=()=>{prefs.family=family.value;applyFamily();save();};
  font.addEventListener("change",applyFamily);
  fields.push(applyFamily);
  applyFamily();
  gridChoice("size", "Text size", [
    ["","Default"],...Array.from({length:23},(_,i)=>[i+10+"px",i+10+" px"])
  ],"--grid-size");
  options.append(grid);
  function button(label, run) {
    const control = document.createElement("button");
    control.type = "button";
    control.textContent = say(label);
    control.onclick = run;
    return control;
  }
  function reset() {
    prefs = {};
    for (const refresh of fields) refresh();
    save();
  }
  // Profiles keep presentation settings only. Never copy a query, movie ID or session key.
  const profileKey = "amc-workspace-profiles-v1";
  let profiles = [];
  try {
    const data = JSON.parse(localStorage.getItem(profileKey));
    if (Array.isArray(data)) profiles = data.filter(x => typeof x?.name === "string" &&
      typeof x.layout === "string" && Array.isArray(x.columns) && x.prefs).slice(0, 20);
  } catch {}
  const form = workspace.querySelector(".catalog-filters");
  const name = document.createElement("input");
  name.maxLength = 60;
  name.placeholder = say("Workspace name");
  name.setAttribute("aria-label", say("Workspace name"));
  const list = document.createElement("select");
  list.setAttribute("aria-label", say("Load Workspace"));
  const message = document.createElement("p");
  message.setAttribute("role", "status");
  function saveProfiles() {
    try {
      localStorage.setItem(profileKey, JSON.stringify(profiles));
      message.textContent = say("Workspace saved");
    } catch { message.textContent = say("Browser storage is unavailable."); }
    populate();
  }
  // Remember only the presentation keys changed by Classic. Preserve customized
  // commands and never write search, selection, account or movie data here.
  const classic = {filters:true,tools:false,file:true,icons:true,iconTheme:"color",lines:true,
    compact:true,split:38,dock:true,movie:true,status:true,doubleClick:"dock"};
  const classicBox = document.createElement("div");
  classicBox.className="classic-workspace";
  const hint = document.createElement("small");
  hint.textContent = say("List on the left, details on the right, compact filters and rows.");
  const notice = document.createElement("span");
  notice.setAttribute("role","status");
  function changeView(restore) {
    const current = new URLSearchParams(workspace.querySelector(".catalog-pager").dataset.state);
    const next = {...prefs};
    if (restore) {
      const previous=prefs.beforeClassic;
      for (const field of Object.keys(classic)) {
        delete next[field];
        if (Object.hasOwn(previous.settings,field)) next[field]=previous.settings[field];
      }
      delete next.beforeClassic;
      current.set("layout",previous.layout);
      current.set("columns",previous.columns);
      current.set("widths",previous.widths);
    } else {
      const settings = {};
      for (const field of Object.keys(classic)) {
        if (Object.hasOwn(prefs,field)) settings[field]=prefs[field];
      }
      // Save the applied column state, excluding unfinished filter input.
      const gridState = workspace.querySelector("colgroup[data-state]");
      const applied = gridState ? new URLSearchParams(gridState.dataset.state) : current;
      next.beforeClassic={settings, layout:current.get("layout"),
        columns:applied.get("columns") || form.elements.order.defaultValue,
        widths:applied.get("widths") || ""};
      Object.assign(next,classic);
      current.set("layout","Details");
      current.set("columns","poster,number,title");
      current.set("widths","");
    }
    const active=workspace.querySelector(".active-movie a[id^=movie-]");
    const number=active?.id.split("-")[1];
    if (number) current.set("preview",number);
    try { localStorage.setItem(key,JSON.stringify(next)); }
    catch {
      notice.textContent=say("Browser storage is unavailable.");
      return;
    }
    location.assign("/?"+current);
  }
  const applyClassic = button("Classic AMC",()=>changeView(false));
  const revert = button("Restore previous workspace",()=>changeView(true));
  function refreshClassic() {
    const old=prefs.beforeClassic;
    const available=!!old?.settings && typeof old.layout==="string" &&
      typeof old.columns==="string" && typeof old.widths==="string";
    document.body.classList.toggle("classic-amc", available);
    applyClassic.hidden=hint.hidden=available;
    revert.hidden=!available;
  }
  fields.push(refreshClassic);
  refreshClassic();
  classicBox.append(applyClassic,revert,hint,notice);
  heading.after(classicBox);
  const store = button("Save Workspace", () => {
    const label = name.value.trim();
    if (!label) { name.focus(); return; }
    const fields = new FormData(form);
    const profile = {
      sorting:[...form.querySelectorAll("select[name^=sort]")].map(select =>
        [select.value,fields.get(select.name.replace("sort","desc")) === "1"]),
      allSort:fields.has("sort_all"),
      commands:commandSettings(), name:label, prefs:{...prefs, beforeClassic:undefined,compact:document.body.classList.contains("compact")},
      layout:fields.get("layout"), size:fields.get("size"),
      order:fields.get("order"), widths:fields.get("widths"), columns:fields.getAll("column"),
    };
    profiles = [profile, ...profiles.filter(p => p.name !== label)].slice(0,20);
    saveProfiles();
    name.value = "";
  });
  const load = button("Load Workspace", () => {
    const profile = profiles[list.selectedIndex];
    if (!profile) return;
    const elements = form.elements;
    for (const key of ["layout", "size"]) {
      const field = elements.namedItem(key);
      if ([...field.options].some(option => option.value === profile[key])) field.value = profile[key];
    }
    const allowed = new Set(["title"]);
    for (const checkbox of form.querySelectorAll("input[name=column]")) {
      allowed.add(checkbox.value);
      checkbox.checked = profile.columns.includes(checkbox.value);
    }
    elements.namedItem("order").value = String(profile.order).split(",").filter(key => allowed.has(key)).join(",");
    elements.namedItem("widths").value = String(profile.widths).split(",").filter(pair => {
      const at = pair.lastIndexOf(":");
      const size = Number(pair.slice(at+1));
      return allowed.has(pair.slice(0,at)) && Number.isInteger(size) && size >= 48 && size <= 800;
    }).join(",");
    if (profile.sorting && form.restoreSort) {
      form.restoreSort(profile.sorting);
      elements.sort_all.checked = profile.allSort === true;
    }
    if (profile.commands) restoreCommands(profile.commands);
    prefs = {...profile.prefs};
    save();
    options.close();
    form.requestSubmit();
  });
  const remove = button("Delete", () => {
    profiles.splice(list.selectedIndex, 1);
    saveProfiles();
  });
  function populate() {
    list.replaceChildren(...profiles.map(profile => new Option(profile.name)));
    list.disabled = load.disabled = remove.disabled = !profiles.length;
  }
  populate();
  const profilesBox = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = say("Workspace");
  profilesBox.append(legend, name, store, list, load, remove, message);
  options.append(profilesBox);
  options.append(button("Reset catalog layout", reset), button("Close", () => options.close()));
  document.body.append(options);
  const show = () => options.showModal();
  bar.append(button("Workspace", show));
  add("View", say("Customize Workspace"), show);
  add("View", say("Grid Settings"), () => { show(); font.focus(); });
  add("View",say("Toolbar Icon Theme"),()=>{show();theme.focus();});
  const custom=[...form.querySelectorAll('input[name=column][value^="custom:"]')];
  if (custom.length) {
    const showCustom=!custom.every(box=>box.checked);
    const title=showCustom?"Show Custom Fields":"Hide Custom Fields";
    const toggle=()=>{
      for (const box of custom) box.checked=showCustom;
      options.close();
      form.requestSubmit();
    };
    grid.append(button(title,toggle));
    add("View",say(title),toggle,"View:Show Custom Fields");
  }
  add("View", say("Save Workspace"), () => { show(); name.focus(); });
  add("View", say("Load Workspace"), () => { show(); list.focus(); });
  add("View", say("Reset catalog layout"), reset);
  // Store stable action keys only. Rebuild the choices from the current user's controls.
  function configureToolbar(strip) {
    const controls = new Map([...strip.querySelectorAll("[data-tool]")].map(b => [b.dataset.tool,b]));
    const title = say("Customize Toolbars");
    const box = document.createElement("details");
    box.className = "toolbar-settings";
    const summary = document.createElement("summary");
    summary.textContent = title;
    const list = document.createElement("div");
    box.append(summary,list,button("Restore defaults", () => {
      delete prefs.toolbar;
      delete prefs.hidden;
      refresh();
      save();
    }));
    grid.before(box);
    add("View",title,() => { show(); box.open = true; summary.focus(); });
    function refresh() {
      const order = Array.isArray(prefs.toolbar) ? prefs.toolbar : [];
      const keys = [...new Set([...order,...controls.keys()])].filter(key => controls.has(key));
      const hidden = new Set(Array.isArray(prefs.hidden) ? prefs.hidden :
        [...controls.keys()].filter(key => controls.get(key).dataset.optional));
      list.replaceChildren();
      for (const [index,key] of keys.entries()) {
        const control = controls.get(key);
        const label = control.getAttribute("aria-label") || control.textContent;
        const row = document.createElement("div");
        const field = document.createElement("label");
        const check = document.createElement("input");
        check.type = "checkbox";
        check.checked = !hidden.has(key);
        control.hidden = !check.checked;
        strip.append(control);
        check.onchange = () => {
          if (check.checked) hidden.delete(key); else hidden.add(key);
          control.hidden = !check.checked;
          prefs.hidden = [...hidden];
          save();
        };
        field.append(check," ",label);
        row.append(field);
        for (const delta of [-1,1]) {
          const target = index + delta;
          const move = button(delta < 0 ? "↑" : "↓", () => {
            keys.splice(target,0,...keys.splice(index,1));
            prefs.toolbar = keys;
            refresh();
            save();
            const updated = list.children[target];
            const again = updated.querySelectorAll("button")[delta < 0 ? 0 : 1];
            (again.disabled ? updated.querySelector("button:not(:disabled)") : again).focus({preventScroll:true});
            updated.scrollIntoView({block:"nearest"});
          });
          move.setAttribute("aria-label",say(delta < 0 ? "Move up" : "Move down") + " " + label);
          move.disabled = target < 0 || target >= keys.length;
          row.append(move);
        }
        list.append(row);
      }
      const caption = strip.querySelector("strong");
      const boundary = keys.find(key => !["previous","next"].includes(key));
      if (boundary) controls.get(boundary).before(caption);
    }
    fields.push(refresh);
    refresh();
  }
  function divider(handle,label,key,min,max,initial,step,render,drag) {
    handle.tabIndex=0;
    handle.setAttribute("role","separator");
    handle.setAttribute("aria-orientation","vertical");
    handle.setAttribute("aria-label",say(label));
    handle.setAttribute("aria-valuemin",String(min));
    handle.setAttribute("aria-valuemax",String(max));
    let value;
    function paint(next) {
      value=Math.max(min,Math.min(max,Math.round(next)));
      render(value);
      handle.setAttribute("aria-valuenow",String(value));
      handle.setAttribute("aria-valuetext",value+(key==="split"?"%":" px"));
    }
    function adjust(next) {
      paint(next);
      prefs[key]=value;
      save();
    }
    const restore=()=>paint(Number.isFinite(prefs[key])?prefs[key]:initial);
    fields.push(restore);
    restore();
    handle.ondblclick=()=>adjust(initial);
    handle.onkeydown=event=>{
      const by=event.shiftKey?1:step;
      const next={ArrowLeft:value-by,ArrowRight:value+by,Home:min,End:max,Enter:initial}[event.key];
      if (typeof next!=="number") return;
      event.preventDefault();
      adjust(next);
    };
    handle.onpointerdown=event=>{
      if (!event.isPrimary || event.button!==0) return;
      const before=value;
      handle.setPointerCapture(event.pointerId);
      handle.onpointermove=move=>paint(drag(move.clientX-event.clientX,before));
      handle.onpointercancel=()=>paint(before);
      handle.onlostpointercapture=()=>{
        handle.onpointermove=null;
        adjust(value);
      };
    };
    return delta=>adjust(value+delta);
  }
  if (!split) return configureToolbar;
  const handle = document.createElement("div");
  handle.className = "preview-handle";
  split.querySelector(".table-scroll").after(handle);
  const move=divider(handle,"Resize preview","split",30,75,60,5,
    value=>split.style.setProperty("--list-width",value+"%"),
    (delta,start)=>start+delta*100/split.getBoundingClientRect().width);
  add("View", say("Give Movie List More Space"), () => move(5));
  add("View", say("Give Preview More Space"), () => move(-5));
  setupPreview(split);
  return configureToolbar;
}

function setupCatalogPanes(workspace) {
  const main = workspace.querySelector("main");
  const results = main.querySelector(":scope > :is(.table-scroll,.poster-grid,.catalog-split)");
  if (!results) return;
  const pager = main.querySelector(".catalog-pager");
  function resize() {
    // Let long forms and enlarged text push the list down without clipping it.
    const top = results.getBoundingClientRect().top + scrollY;
    const start = workspace.getBoundingClientRect().top + scrollY;
    workspace.style.setProperty("--sidebar-height",Math.max(300,innerHeight-start-26)+"px");
    workspace.style.setProperty("--pane-height", Math.max(220,innerHeight-top-pager.offsetHeight-22)+"px");
  }
  const observer = new ResizeObserver(resize);
  for (const item of [...document.body.children,...main.children]) {
    if (item !== results && item !== workspace && item.matches("header,div,nav,form,p,section,details")) {
      observer.observe(item);
    }
  }
  window.addEventListener("resize",resize);
  resize();
}

function setupPreview(split) {
  const wide = matchMedia("(min-width:851px)");
  const table = split.querySelector(".table-scroll");
  const selector = "a[href$='#catalog-preview']";
  let panel = split.querySelector("#catalog-preview");
  let pending, timer;
  let preferred = desktopPrefs.read("preview-section","general");
  function sections() {
    const panes = [...panel.querySelectorAll(":scope > [data-section]")];
    if (panes.length < 2) {
      if (panes.length) panes[0].querySelector("h3").className = "sr-only";
      return;
    }
    const bar = document.createElement("div");
    bar.className = "preview-sections";
    function selectPane(active) {
      panes.forEach((pane,index) => {
        pane.hidden = pane !== active;
        bar.children[index].setAttribute("aria-pressed", String(!pane.hidden));
      });
    }
    for (const pane of panes) {
      const heading = pane.querySelector("h3");
      heading.className = "sr-only";
      const choice = desktopButton(heading.textContent,() => {
        preferred = pane.dataset.section;
        desktopPrefs.write("preview-section",preferred);
        selectPane(pane);
      });
      bar.append(choice);
    }
    panes[0].before(bar);
    selectPane(panes.find(pane => pane.dataset.section === preferred) || panes[0]);
  }
  sections();
  function select(link) {
    clearTimeout(timer);
    pending?.abort();
    pending = null;
    panel.removeAttribute("aria-busy");
    panel.inert = false;
    const target = new URL(link.href);
    const number = target.searchParams.get("preview");
    if (panel.dataset.number === number) {
      if (!link.hasAttribute("aria-current")) {
        for (const other of table.querySelectorAll("[aria-current]")) other.removeAttribute("aria-current");
        link.setAttribute("aria-current","true");
      }
      return;
    }
    const controller = new AbortController();
    pending = controller;
    panel.setAttribute("aria-busy", "true");
    panel.inert = true;
    timer = setTimeout(async () => {
      try {
        const response = await fetch("/movie/" + number + target.search + "&panel=1",
          {signal: controller.signal, redirect:"error"});
        if (!response.ok) throw new Error();
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        const updated = doc.querySelector("#catalog-preview");
        if (controller.signal.aborted) return;
        if (!updated || updated.dataset.number !== number) throw new Error();
        panel.replaceWith(updated);
        panel = updated;
        sections();
        enhancePictures(panel);
        panel.dispatchEvent(new Event("amc-preview", {bubbles:true}));
        for (const other of table.querySelectorAll("[aria-current]")) other.removeAttribute("aria-current");
        link.setAttribute("aria-current", "true");
        history.replaceState(history.state, "", target.search);
        const sizing = table.querySelector("colgroup[data-state]");
        if (sizing) sizing.dataset.state = target.search.slice(1);
        for (const input of document.querySelectorAll("input[type=hidden][name=catalog_query]")) {
          input.value = target.search.slice(1);
        }
      } catch {
        if (controller.signal.aborted) return;
        panel.inert = false;
        panel.removeAttribute("aria-busy");
        for (const key of Object.keys(panel.dataset)) delete panel.dataset[key];
        const retry = document.createElement("a");
        retry.href = target.href;
        retry.textContent = say("Open preview");
        panel.replaceChildren(say("Preview unavailable") + " · ", retry);
      }
    }, 90);
  }
  table.addEventListener("amc-activate", event => {
    const link = event.target.querySelector(selector);
    if (link) select(link);
  });
  table.addEventListener("click", event => {
    if (!wide.matches || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest("tr")?.querySelector(selector);
    if (!link || (event.target.closest("a,button,input,label,summary,form") && !link.contains(event.target))) return;
    event.preventDefault();
  });
}
"""
