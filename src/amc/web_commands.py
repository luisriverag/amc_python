"""Catalog menus shared by the desktop-sized web view and the command finder."""

import re
from urllib.parse import urlsplit

from . import web_html as html


def catalog_servers(addresses: str) -> str:
    """Offer only configured HTTP origins. Never forward a catalog query or credential."""
    links = []
    for address in dict.fromkeys(addresses.split()):
        if not re.fullmatch(r"https?://[A-Za-z0-9._-]+(?::[0-9]{1,5})?/?", address):
            continue
        url = urlsplit(address)
        try:
            if url.port == 0:
                continue
        except ValueError:
            continue
        links.append(f"<a rel='noreferrer' href='{address}'>{html.escape(url.netloc)}</a>")
    if not links:
        return ""
    return (
        "<details class='catalog-servers'><summary>Recent Catalogs</summary><div>"
        + "".join(links)
        + "</div></details>"
    )


def catalog_tools(query: str, scripts: bool, readers: bool, *, home: bool = False) -> str:
    """Share the same editor destinations and filter context with Manage catalog."""
    groups = (
        (
            "Tools",
            (
                ("collections", "Smart Collections"),
                ("insights", "Collection Insights"),
                ("import", "Import or merge catalog"),
                ("export", "Export catalog"),
                ("convert-pictures", "Manage pictures"),
                ("template", "Preview HTML template"),
                *((("scripts", "Script Manager"),) if scripts else ()),
                ("backup", "Backups"),
            ),
        ),
        (
            "Maintenance",
            (
                ("clean", "Clean Selection"),
                ("rescan", "Rescan Media"),
                ("rollback", "Selective Rollback"),
                ("health", "Catalog health check"),
                ("script-sources", "Script Sources"),
                ("duplicates", "Review duplicates"),
                ("assign-pictures", "Assign pictures"),
                ("pictures", "Clear pictures"),
                ("sort-extras", "Sort Extras"),
                ("renumber", "Renumber movies"),
            ),
        ),
        (
            "Files and sync",
            (
                ("media", "Import media folder"),
                ("import-nfo", "Import NFO folder"),
                ("html-export", "Export HTML site"),
                ("portable", "Pack portable ZIP"),
                ("sync-start", "Prepare catalog for sync"),
                ("sync", "Catalog sync"),
            ),
        ),
        (
            "Catalog settings",
            (
                ("properties", "Catalog properties"),
                ("custom-fields", "Custom Field Definitions"),
                ("defaults", "Default values"),
                ("lists", "Suggestion lists"),
                ("name-rules", "File name replacements"),
                ("search-sites", "Search site links"),
                *((("readers", "Reader accounts"),) if readers else ()),
            ),
        ),
    )
    suffix = html.escape(query, quote=True)
    sections = []
    for title, items in groups:
        links = "".join(f"<a href='/manage/{key}?{suffix}'>{label}</a>" for key, label in items)
        sections.append(f"<section><h2>{title}</h2>{links}</section>")
    if home:
        return (
            "<div data-tool-home><div hidden class='tool-search'>"
            "<label>Find a tool <input type='search' autocomplete='off' aria-controls='catalog-tools'></label>"
            "<output role='status'></output><button type='button'>Clear</button></div>"
            "<aside id='catalog-tools' class='catalog-tools' aria-label='Catalog tools'>"
            + "".join(sections)
            + "</aside></div>"
        )
    return (
        "<aside id='catalog-tools' class='catalog-tools' aria-label='Catalog tools'>"
        + sections[0]
        + "<details open><summary>More tools</summary><div>"
        + "".join(sections[1:])
        + "</div></details></aside>"
    )


COMMAND_TEXTS = (
    "Sync from Catalog",
    "Go to page",
    "First page",
    "Last page",
    "Previous page",
    "Next page",
    "Run a script",
    "Display",
    "Groups formatting",
    "Kind of rounding",
    "Sort by",
    "Group by",
    "Ascending",
    "Descending",
    "Extras",
    "Get information",
    "Picture",
    "Download picture",
    "Sort by Several Fields…",
    "Select movies",
    "Select Checked",
    "Select Unchecked",
    "Select Whole Group",
    "Narrow the results before selecting this set. Limit: {count} movies.",
    "Select page",
    "Select none",
    "Invert page",
    "Keyboard shortcuts",
    "About AMC Python",
    "File",
    "Edit",
    "Movie",
    "Tools",
    "View",
    "Help",
    "Commands",
    "Close",
    "Find",
    "Refresh",
    "Open movie",
    "Toggle selection",
    "Add movie",
    "Remove movie",
    "Confirm removal",
    "Check",
    "Uncheck",
    "Check in",
    "Check out",
    "Borrower",
    "Search on the web",
    "Cancel",
    "Fit Columns to Contents",
    "Actions",
    "Batch actions",
    "More filters",
    "Table columns",
    "No matching commands",
    "Matching commands: {count}",
    "Search commands • ↑ ↓ to choose • Enter to run",
)

COMMAND_CSS = """
.command-bar {display:flex;align-items:center;gap:.2rem;max-width:96rem;margin:auto;padding:.3rem 1rem 0;flex-wrap:wrap}
.command-bar:empty {display:none}
.command-bar form {display:flex;align-items:center;gap:.2rem}
.command-bar form details {display:block}
.command-bar form details summary {padding:.25rem;color:var(--accent)}
.command-bar form details div {right:0;max-width:90vw}
.command-bar form label {font-size:.85rem;color:var(--ink)}
.command-bar button.side-toggle {padding:.45rem .55rem;margin-right:.45rem;line-height:1;position:relative}
.command-bar .side-toggle svg {display:block;stroke:currentColor;stroke-width:2;stroke-linecap:round;width:1.28rem;height:1.28rem}
.command-bar .side-toggle::after {content:"";position:absolute;right:-.35rem;top:20%;bottom:20%;border-right:1px solid var(--line)}
.command-bar .side-toggle[aria-expanded=true] {color:var(--action);background:var(--tint)}
.catalog-workspace .running-jobs {display:flex;flex-wrap:wrap;gap:.45rem;margin:0 0 .45rem}
.running-jobs a {display:flex;gap:.5rem;align-items:center;color:var(--action);background:var(--tint);padding:.4rem .65rem;font-size:.9rem;font-weight:600;text-decoration:none;border:1px solid currentColor;border-radius:.4rem}
.running-jobs a::before {content:"";border-radius:50%;width:.55rem;height:.55rem;background:currentColor}
.running-jobs a:hover {text-decoration:underline}
.command-bar details {position:relative}
.command-bar summary {list-style:none}
.command-bar summary::-webkit-details-marker {display:none}
.command-bar button,.command-bar summary,.command-picker button {background:none;border:none;color:var(--accent);font:inherit;padding:.45rem .7rem;border-radius:.35rem;text-align:left}
.command-bar summary:hover,.command-bar details[open] summary,.command-bar button:hover,.command-picker button:hover,.command-picker button:focus-visible {background:#dce7f1}
.command-bar .command-open {margin-left:auto;background:var(--paper);border:1px solid var(--line)}
.command-bar button[data-shortcut]::after {content:attr(data-shortcut);float:right;font-size:.82rem;margin-left:1rem;opacity:.8}
.command-bar kbd {font-size:.82rem;margin-left:.75rem}
.command-bar details div {position:absolute;z-index:10;min-width:15rem;max-height:65vh;overflow:auto;background:white;border:1px solid var(--line);border-radius:.5rem;box-shadow:0 6px 20px #1326332b;padding:.3rem}
body:has(.movie-off) .binding-tools [data-kind=Movie],
body:has(.pictures-off) .binding-tools [data-kind=Picture] {display:none}
.toolbar-popup {position:fixed;inset:auto;margin:0;padding:.3rem;max-width:100vw;max-height:100dvh;
  border:1px solid var(--line);border-radius:.4rem;background:var(--paper);box-shadow:0 6px 20px #1326332b}
.toolbar-popup button {display:block;text-align:left;width:100%;padding:.55rem .75rem;border:0;
  color:var(--ink);background:var(--paper);font:inherit}
.toolbar-popup button:hover,.toolbar-popup button:focus-visible {background:var(--head)}
.toolbar-popup button:not([aria-pressed]) {border-bottom:1px solid var(--line)}
.toolbar-popup [aria-pressed=true]::after {content:"✓" / "";float:right;margin-left:1rem}
.movie-popup {position:fixed;inset:auto;margin:0;padding:.3rem;min-width:12rem;border-radius:.5rem;border:1px solid var(--line);box-shadow:0 6px 20px #1326332b}
.movie-popup button {background:var(--paper);color:var(--accent);border:0;text-align:left;padding:.38rem .72rem}
.movie-popup button.context-section {border-top:1px solid var(--line);border-radius:0;margin-top:.18rem;padding-top:.55rem}
.movie-popup button.context-remove {color:var(--danger,#a52a2a)}
.movie-operation {width:min(26rem,92vw);color:var(--ink);background:var(--paper);border:1px solid var(--line);border-radius:.5rem;overflow-wrap:anywhere}
.movie-operation form {display:flex;flex-wrap:wrap;gap:.7rem;align-items:center}
.movie-operation label {width:100%}
.movie-operation input {max-width:100%}
.movie-operation h2 {margin-top:0;font-size:1.15rem}
.movie-popup button:hover {background:#dce7f1}
.command-bar details button,.command-picker div button,.movie-popup button {display:block;width:100%}
.command-picker {border:1px solid var(--line);border-radius:.8rem;color:inherit;width:min(34rem,95vw);max-height:85vh}
.command-picker[open] {
  display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:auto auto minmax(0,1fr);
  align-items:center;top:var(--picker-top,50%);bottom:auto;transform:translateY(-50%);
  max-height:var(--picker-height,85dvh);padding:clamp(.4rem,2vh,1rem)
}
.command-picker::backdrop {background:#10233470}
.command-picker input {width:100%;min-width:0;margin:.3rem 0;grid-column:1/-1}
.command-picker>button {grid-column:2;grid-row:1}
.command-picker h2 {grid-column:1;grid-row:1;margin:0;font-size:1.2rem;overflow-wrap:anywhere}
.command-picker div,.command-picker p {grid-column:1/-1;grid-row:3;overflow:auto;overscroll-behavior:contain}
.command-picker div {max-height:55vh;scroll-padding:.4rem;padding:.3rem}
.command-picker p {margin:.4rem}
.command-picker div button {overflow-wrap:anywhere}
.table-scroll tr.active-movie,.poster-grid article.active-movie {box-shadow:inset 4px 0 #167368;background:#e8f4f2}
@media(max-width:650px) {
  .command-bar details,.command-bar kbd {display:none}
  .command-bar {padding:.25rem .75rem 0}
  .command-bar button,.command-picker button {min-height:44px}
}
"""

# Resolve commands from controls already present on the page. A reader never gets
# an editor command, and links keep the catalog's actual filter and sort context.
COMMAND_SCRIPT = """
function setupCommands(bar) {
  const commands = [];
  function add(group, title, run, id = group + ":" + title) {
    commands.push({group, title, run, id:stableCommand(id)});
  }
  const configureToolbar = setupWorkspace(bar, add);
  const classic = document.body.classList.contains("classic-amc");
  const groups = classic ? ["File","Movie","Display","Tools","Help"] : ["File", "Edit", "Movie", "Get information", "Picture", "Tools", "View", "Help"];
  setupNavigation(bar, add);
  const movieTable = document.querySelector("#catalog-keyboard .table-scroll table");
  if (movieTable) add("View", say("Fit Columns to Contents"), () => {
    movieTable.dispatchEvent(new Event("amc-fit-columns"));
  });
  for (const link of document.querySelectorAll("#catalog-file-menu a")) {
    add("File",link.textContent.trim(),()=>link.click(),"file:"+link.hash.slice(1));
  }
  for (const recent of document.querySelectorAll("#catalog-file-menu button")) {
    add("File",recent.textContent.trim(),()=>recent.click(),"file:recent:"+recent.dataset.file);
  }
  const linkGroups = {
    File: ["import", "export", "portable", "html-export", "backup", "reports"],
    Edit: ["new", "defaults", "custom-fields", "lists", "name-rules"],
    "Get information": ["scripts","media","import-nfo","rescan"],
    Picture: ["pictures","clear-pictures","assign-pictures","convert-pictures"],
    Movie: ["loans", "loan-history", "sort-extras"],
    View: ["statistics", "preferences"],
    Help: ["help", "bugs", "shortcuts", "about"]
  };
  for (const link of document.querySelectorAll("#catalog-menu a, #catalog-tools a, #catalog-keyboard>p>a")) {
    if (link.pathname === "/login" || link.closest(".catalog-servers,#catalog-file-menu")) continue;
    const key = link.pathname.split("/").pop();
    const group = Object.keys(linkGroups).find(name => linkGroups[name].includes(key)) || "Tools";
    if (key==="rollback" || key==="script-sources") {
      const openSelection = (hash="") => {
        const numbers=[...main.querySelector("#batch-selection")?.movieSelection?.() || []].map(([key])=>key.slice(7));
        const url=new URL(link.pathname,location.origin);
        if (numbers.length) url.searchParams.set("numbers",numbers.join(","));
        url.hash=hash;
        location.assign(url);
      };
      if (key==="rollback") {
        add("Tools",say("Sync from Catalog"),()=>openSelection("compare-catalog"),"path:/manage/rollback#compare-catalog");
      }
      add(group,link.textContent.trim(),()=>openSelection(),"path:"+link.pathname);
      continue;
    }
    add(group, link.textContent.trim(), () => link.click(), "path:" + link.pathname + (link.download ? ":download" : ""));
  }
  for (const [label, path] of [["Keyboard shortcuts","/shortcuts"],["About AMC Python","/about"]]) {
    if (!commands.some(item => item.id === "path:" + path)) {
      add("Help", say(label), () => location.assign(path), "path:" + path);
    }
  }
  const priorityMenu = document.querySelector("#sort-priorities");
  if (priorityMenu) add("View",say("Sort by Several Fields…"), () => reveal(priorityMenu.querySelector("select")));
  function reveal(target) {
    for (let node = target; node; node = node.parentElement) {
      if (node.tagName === "DETAILS") node.open = true;
    }
    const form = target.closest(".catalog-filters.condensed");
    if (form && target.closest(".filter-extra")) form.querySelector(".compact-filters").click();
    target.focus();
    target.scrollIntoView({block:"center"});
  }
  for (const [name, selector] of [
    ["Find", ".catalog-search input[name=q]"],
    ["More filters", ".catalog-more-filters>summary"],
    ["Table columns", ".catalog-more-filters details:has(fieldset input[name=order])>summary"],
    ["Batch actions", ".selection-panel summary"],
  ]) {
    const target = document.querySelector(selector);
    if (target) add("Edit", say(name), () => reveal(target));
  }
  for (const target of document.querySelectorAll(".layout-switch button,.catalog-filters button[value=random]")) {
    add("View", target.textContent.trim(), () => target.click());
  }
  for (const target of document.querySelectorAll("#saved-filters>summary,#recent-edits>summary")) {
    if (!target.parentElement.hidden) add("Edit", target.textContent.trim(), () => reveal(target));
  }
  const main = document.getElementById("catalog-keyboard");
  const pager = main.querySelector(".catalog-pager");
  const pageNumber = Number(pager.dataset.page);
  const pages = Number(pager.dataset.pages);
  function visit(number,edge="") {
    if (number < 1 || number > pages || number === pageNumber) return false;
    const params = new URLSearchParams(pager.dataset.state);
    params.set("page",number);
    params.delete("preview");
    location.assign("/?" + params + edge);
    return true;
  }
  main.moveEdge = last => visit(last ? pages : 1,last ? "#last-movie" : "#first-movie");
  main.movePage = delta => {
    const dock = document.querySelector("aside.movie-dock");
    if (dock) {
      const link = dock.querySelector(delta>0 ? "a[rel=next]" : "a[rel=prev]");
      link?.click();
      return !!link;
    }
    return visit(pageNumber+delta,delta>0 ? "#first-movie" : "#last-movie");
  };
  if (pages > 1) {
    const jump = document.createElement("form");
    const page = document.createElement("input");
    page.type = "number";
    page.min = "1";
    page.max = String(pages);
    page.value = String(pageNumber);
    page.required = true;
    page.setAttribute("aria-label",say("Go to page"));
    jump.onsubmit = event => {
      event.preventDefault();
      visit(page.valueAsNumber,"#results");
    };
    const go = button("↵", () => jump.requestSubmit());
    go.title = say("Go to page");
    go.setAttribute("aria-label",go.title);
    jump.append(page,go);
    const first = button("⇤", () => visit(1,"#results"));
    const last = button("⇥", () => visit(pages,"#results"));
    first.disabled = pageNumber === 1;
    last.disabled = pageNumber === pages;
    first.title = say("First page");
    last.title = say("Last page");
    for (const control of [first,last]) control.setAttribute("aria-label",control.title);
    pager.prepend(first);
    pager.append(last,jump);
    add("View",say("Go to page"),()=>{ page.focus(); page.select(); });
  }
  const status = document.createElement("strong");
  status.className = "current-record";
  pager.prepend(status);
  const subset = document.getElementById("selection-by");
  if (subset) {
    for (const [name,id] of [["Select page","select-page"],["Invert page","invert-page"],["Select none","clear-selection"]]) {
      if (id !== "clear-selection" && !main.querySelector("input[form=batch-selection]")) continue;
      add("Edit", say(name), () => document.getElementById(id).click(), "select:" + id);
    }
    for (const option of subset.options) {
      if (option.value) add("Edit", option.text, () => {
        subset.value = option.value;
        subset.dispatchEvent(new Event("change"));
      }, "select:" + option.value);
    }
  }
  // Repeated categories share one submitted field but every occurrence is interactive.
  for (const copy of main.querySelectorAll("a[id^=movie-][id*='-copy']")) {
    const original = document.getElementById(copy.id.split("-copy")[0]);
    const label = original?.closest("tr,article").querySelector("label:has(input[form=batch-selection])")?.cloneNode(true);
    if (!label) continue;
    const input = label.querySelector("input");
    input.dataset.copyOf = input.name;
    input.removeAttribute("name");
    copy.before(label);
  }
  const titleSelector = "a[id^=movie-],a[href$='#catalog-preview'],a[href^='/movie/']";
  let active;
  let refreshTools = () => {};
  function selectRow(row, resume) {
    if (!row || row === active || !row.querySelector(titleSelector)) return true;
    const retry = resume || (() => {
      if (selectRow(row)) row.querySelector(titleSelector).focus();
    });
    if (!row.dispatchEvent(new CustomEvent("amc-before-activate",
        {bubbles:true,cancelable:true,detail:retry}))) return false;
    active?.classList.remove("active-movie");
    active = row;
    const link = row.querySelector(titleSelector);
    if (link.dataset.rowGroup && link.id !== history.state?.activeOccurrence) {
      history.replaceState({...history.state,activeOccurrence:link.id},"");
    }
    row.classList.add("active-movie");
    row.dispatchEvent(new Event("amc-activate",{bubbles:true}));
    refreshTools();
    return true;
  }
  function refreshCatalog() {
    // Match RefreshMovieList(KeepSelection=True), including a repeated group row.
    const link=active?.querySelector(titleSelector);
    if (link?.id) history.replaceState({...history.state,refreshedMovie:link.id},"");
    location.reload();
  }
  add("View",say("Refresh"),refreshCatalog,"View:Refresh");
  document.addEventListener("keydown",event=>{
    if (event.key!=="F5" || event.defaultPrevented || event.isComposing || event.shiftKey ||
        event.altKey || event.ctrlKey || event.metaKey || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    if (!event.repeat) refreshCatalog();
  });
  const refreshed=document.getElementById(history.state?.refreshedMovie);
  if (history.state?.refreshedMovie) {
    const state={...history.state};
    delete state.refreshedMovie;
    history.replaceState(state,"");
  }
  const restored = document.getElementById(history.state?.activeOccurrence);
  const first = refreshed || main.querySelector("a[autofocus]") || (restored?.dataset.rowGroup && restored)
    || main.querySelector("a[aria-current=true]") || main.querySelector(titleSelector);
  selectRow(first?.closest("tr,article.card"));
  let blockedRow;
  for (const event of ["pointerdown","focusin","click","contextmenu"]) {
    main.addEventListener(event, e => {
      if (event === "pointerdown") blockedRow = null;
      const row = e.target.closest(".table-scroll tbody tr,.poster-grid article.card");
      if (!row || (event === "pointerdown" && !document.querySelector("aside.movie-dock"))) return;
      if ((blockedRow !== row || event === "focusin") && selectRow(row)) return;
      // A refused pointer change must also cancel the synthetic checkbox/link click.
      blockedRow = event === "pointerdown" ? row : null;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (event === "focusin") active?.querySelector(titleSelector)?.focus({preventScroll:true});
    },true);
  }
  catalogMovement(main,add,selectRow);
  const movieCommands = [];
  function movieCommand(title, run, group = "Movie") {
    movieCommands.push({title, run});
    add(group, title, run);
  }
  if (active) {
    movieCommand(say("Open movie"), () => {
      const link = active.querySelector(titleSelector);
      if (link.hash === "#catalog-preview") location.assign("/movie/" + movieId() + link.search);
      else link.click();
    });
    movieCommand(say("Movie URL and files"), () => {
      const current = active.querySelector(titleSelector);
      const query = new URLSearchParams(current.search);
      query.delete("movie_view");
      location.assign("/movie/" + movieId() + "?" + query + "#movie-url");
    });
    const selection = document.getElementById("batch-selection");
    function movieId() {
      const link = active.querySelector(titleSelector);
      const url = new URL(link.href);
      return url.searchParams.get("preview") && url.pathname === "/"
        ? url.searchParams.get("preview") : url.pathname.split("/").pop();
    }
    const strip = document.createElement("div");
    strip.className = "movie-strip";
    const titles = [...main.querySelectorAll(".table-scroll a[id^=movie-],.poster-grid a[id^=movie-]")];
    const current = () => titles.indexOf(active.querySelector(titleSelector));
    main.addEventListener("keydown",event => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
      if (event.key === "F6") {
        const panel = main.querySelector("#catalog-preview:not([inert])");
        const search = main.querySelector("input[name=q]");
        const targets = [search,titles[current()],panel].filter(node => node?.getClientRects().length);
        const here = event.target.closest(".catalog-preview") || event.target;
        const index = targets.indexOf(here);
        if (index < 0) return;
        event.preventDefault();
        targets[(index + (event.shiftKey ? -1 : 1) + targets.length) % targets.length].focus();
        return;
      }
      if (!["PageUp","PageDown"].includes(event.key) || event.shiftKey) return;
      const index = titles.indexOf(event.target);
      if (index < 0) return;
      event.preventDefault();
      const direction = event.key === "PageDown" ? 1 : -1;
      if (!titles[index + direction]) {
        if (!event.repeat) main.movePage(direction);
        return;
      }
      const list = event.target.closest(".table-scroll,.poster-grid");
      const row = node => node.closest("tr,article.card").getBoundingClientRect();
      const start = row(event.target);
      const header = list.querySelector("thead")?.offsetHeight || 0;
      const distance = Math.max(1,Math.min(list.clientHeight, innerHeight) - header - start.height);
      let next = index;
      while (titles[next + direction]) {
        next += direction;
        if (Math.abs(row(titles[next]).top - start.top) >= distance) break;
      }
      while (titles[next]?.closest("[hidden]")) next+=direction;
      if (titles[next]) titles[next].focus(); else main.movePage(direction);
    });
    function neighbor(step) {
      let index = current()+step;
      while (titles[index]?.closest("[hidden]")) index+=step;
      return titles[index];
    }
    function move(step) {
      const title = neighbor(step);
      if (!title) { main.movePage(step); return; }
      title.focus({preventScroll:true});
      const row = title.closest("tr,article.card");
      row.scrollIntoView({block:"nearest",inline:"nearest"});
    }
    const before = button("←", () => move(-1));
    const after = button("→", () => move(1));
    before.title = say("Previous Movie");
    after.title = say("Next Movie");
    for (const control of [before, after]) {
      control.className = "movie-tool";
      control.setAttribute("aria-label", control.title);
    }
    const caption = document.createElement("strong");
    caption.className = "movie-tool";
    before.dataset.tool = "previous";
    after.dataset.tool = "next";
    strip.append(before, after, caption);
    add("Movie", before.title, before.onclick);
    add("Movie", after.title, after.onclick);
    const jump = main.querySelector("input[name=jump]");
    if (jump) add("Movie", say("Movie number"), () => reveal(jump));
    if (selection) {
      for (const [label,path] of [["Manage Extras","extras"],["Add extra","extras#add-extra"],["Extra Values","extra-values"]]) {
        add("Movie",say(label),()=>path.startsWith("extras")
          ? openExtras(movieId(),path.includes("#"))
          : location.assign("/edit/"+movieId()+"/"+path),"extras:"+path);
      }
      movieCommand(say("Toggle selection"), () => active.querySelector("input[form=batch-selection]")?.click());
      movieCommand(say("Edit"), () => {
        const edit = active.querySelector("a[href^='/edit/']");
        if (edit) edit.click();
        else location.assign("/edit/" + movieId() + "?" + selection.elements.catalog_query.value);
      });
    }
    const movieIcons = new Map([
      [say("Movie URL and files"),"M8 12h8 M10 7H7a5 5 0 0 0 0 10h3 M14 7h3a5 5 0 0 1 0 10h-3"],
      [say("Open movie"),"M4 3h16v18H4z M10 8l6 4-6 4z"],
      [say("Toggle selection"),"M3 3h18v18H3z M7 12l4 4 6-8"],
      [say("Edit"),"M4 16L17 3l4 4L8 20l-5 1z M14 6l4 4"]
    ]);
    const keys = ["open","links","select","edit"];
    for (const [index, command] of movieCommands.entries()) {
      const control = button(command.title, command.run);
      control.className = "movie-tool";
      control.dataset.tool = keys[index];
      control.title = command.title;
      control.setAttribute("aria-label",command.title);
      prependIcon(control,movieIcons.get(command.title));
      strip.append(control);
    }
    // Resolve the cover by movie, even when the table omits its Poster column.
    // Avoid loading a hidden thumbnail for every row or every focus change.
    const image = () => active.querySelector('img[src="/poster/' + movieId() + '"]')
      || document.querySelector('#catalog-preview[data-number="' + movieId() + '"] img[src="/poster/' + movieId() + '"]');
    const hasImage = () => active.hasAttribute("data-has-poster") || !!image();
    main.addEventListener("amc-preview", () => refreshTools());
    function withImage(run) {
      return () => {
        if (!hasImage()) return window.alert(say("No poster assigned"));
        let img = image();
        if (!img) {
          img = new Image();
          img.src = "/poster/" + movieId();
          img.alt = caption.textContent;
        }
        run(img);
      };
    }
    const view = button(say("View Picture"), withImage(openCatalogPicture));
    view.className = "picture-tool";
    view.setAttribute("aria-label",view.textContent);
    prependIcon(view,"M3 4h18v16H3z M3 16l6-6 6 6 3-3 3 3 M16 8h1");
    view.dataset.tool = "picture";
    strip.append(view);
    movieCommand(view.textContent, withImage(openCatalogPicture), "Picture");
    movieCommand(say("Copy picture"), withImage(copyCatalogPicture), "Picture");
    movieCommand(say("Download picture"), withImage(img => {
      const link = document.createElement("a");
      link.href = img.src + "?download=1";
      link.download = "";
      link.click();
    }), "Picture");
    if (selection) {
      movieCommand(say("Paste picture"), () => pasteCatalogPicture(active), "Picture");
      if (document.querySelector("#catalog-tools a[href^='/manage/scripts?']")) {
        add("Get information", say("Run a script"), () =>
          location.assign("/manage/scripts?scope=Selected&numbers=" + movieId()), "script:active");
      }
    }
    for (const link of document.querySelectorAll("#catalog-tools a[href^='/manage/import?'],#catalog-tools a[href^='/manage/export?'],#catalog-tools a[href^='/manage/backup?']")) {
      const control = button(link.textContent, () => link.click());
      control.className = "file-tool";
      control.dataset.tool = link.pathname.split("/").pop();
      if (classic && control.dataset.tool!=="export") control.dataset.optional="1";
      control.title = link.textContent;
      const icon = link.querySelector("svg");
      if (icon) control.prepend(icon.cloneNode(true));
      strip.append(control);
    }
    const extraPictures = [];
    for (const [key,label,path] of [
      ["copy","Copy picture","M9 9h12v12H9z M15 6V3H3v12h3"],
      ["download","Download picture","M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"],
      ["paste","Paste picture","M8 5H4v16h16V5h-4 M8 3h8v5H8z M8 13h8m-8 4h6"]
    ]) {
      const command = movieCommands.find(item => item.title === say(label));
      if (!command) continue;
      const control = button(command.title,command.run);
      control.dataset.tool = key;
      control.dataset.optional = "1";
      control.className = "picture-tool";
      control.title = command.title;
      prependIcon(control,path);
      if (key !== "paste") extraPictures.push(control);
      strip.append(control);
    }
    if (selection) setupMovieClipboard(add, button, selection, movieId, strip, titles);
    if (classic) {
      if (selection && active.dataset.dropRevision) {
        add("Movie",say("Remove movie"),()=>editAction("remove",say("Remove movie")),"movie:remove");
      }
      // Only offer actions available to this session. Keep custom toolbar orders.
      for (const [key,id,path] of [
        ["print","path:/reports","M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6z"],
        ["add","path:/edit/new","M12 4v16M4 12h16"],
        ["remove","movie:remove","M5 5l14 14M19 5L5 19"],
        ["find","Edit:Find","M16 16l5 5M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0"],
        ["random","View:Random movie","M3 6h4l10 12h4m-3-3 3 3-3 3M3 18h4L17 6h4m-3-3 3 3-3 3"],
        ["movie-copy","movie:copy","M9 9h12v12H9z M15 6V3H3v12h3"],
        ["movie-paste","movie:paste","M8 5H4v16h16V5h-4 M8 3h8v5H8z M8 13h8m-8 4h6"],
        ["scripts","script:active","M9 6l-6 6 6 6M15 6l6 6-6 6"],
        ["loans","path:/loans","M3 5h18v14H3z M7 9h10M7 14h5"],
        ["statistics","path:/statistics","M3 3v18h18M8 18V9M13 18V5M18 18v-6"],
        ["preferences","path:/preferences","M3 6h18M3 12h18M3 18h18M7 4v4M16 10v4M10 16v4"],
        ["help","path:/help","M3 12a9 9 0 1 0 18 0 9 9 0 0 0-18 0M9 9a3 3 0 1 1 4 3l-1 2M12 17v.2"]
      ]) {
        const action=commands.find(item=>item.id===id);
        if (!action) continue;
        const control=button(action.title,action.run);
        control.dataset.tool=key;
        control.className="movie-tool";
        control.title=action.title;
        control.setAttribute("aria-label",action.title);
        prependIcon(control,path);
        strip.append(control);
      }
      for (const key of ["print","export","add","remove","find","random","picture","movie-copy",
          "movie-paste","scripts","loans","statistics","preferences","help","previous",
          "next","open","links","select","edit","dock"]) {
        const control=strip.querySelector('[data-tool="'+key+'"]');
        if (control) strip.append(control);
      }
    }
    configureToolbar(strip);
    main.addEventListener("dblclick",event=>{
      const target = event.target.closest("tbody tr,article.card");
      if (!target || event.target.closest("a,button,input,label,summary,form") ||
          !target.querySelector(titleSelector) || !selectRow(target)) return;
      const action = main.dataset.doubleClick;
      if (action==="open") movieCommands[0].run();
      if (action==="edit") movieCommands.find(item=>item.title===say("Edit"))?.run();
      if (action==="dock") strip.querySelector("[data-tool=dock]")?.click();
    });
    refreshTools = () => {
      before.disabled = pageNumber === 1 && !neighbor(-1);
      after.disabled = pageNumber === pages && !neighbor(1);
      const link = active.querySelector(titleSelector);
      caption.textContent = "#" + movieId() + "  " + (link.querySelector("h2") || link).textContent.trim();
      status.textContent = caption.textContent;
      view.disabled = !hasImage() || typeof openCatalogPicture !== "function";
      for (const control of extraPictures) control.disabled = !hasImage();
      view.title = view.disabled ? say("No poster assigned") : view.textContent;
    };
    refreshTools();
    main.addEventListener("amc-group-visibility",refreshTools);
    main.querySelector("#results").after(strip);
    if (refreshed) {
      requestAnimationFrame(()=>{
        if (!refreshed.closest("[hidden]")) refreshed.focus();
      });
    } else if (location.hash === "#first-movie" || location.hash === "#last-movie") {
      requestAnimationFrame(() => {
        const shown=titles.filter(a=>!a.closest("[hidden]"));
        (location.hash === "#last-movie" ? shown.at(-1) : shown[0])?.focus();
      });
    }
    if (selection && active.querySelector("td[data-cell]")) {
      add("Edit", say("Edit cell"), () => editCatalogCell(active));
    }
    if (active.querySelector(".row-actions")) {
      movieCommand(say("Actions"), () => reveal(active.querySelector(".row-actions summary")));
    }
  }
  if (main.querySelector(".poster-grid")) {
    add("View", say("Zoom in"), () => zoomCatalogPosters(1));
    add("View", say("Zoom out"), () => zoomCatalogPosters(-1));
    add("View", say("Reset size"), () => zoomCatalogPosters(0));
  }
  if (!active) setupMovieClipboard(add, button);
  // main.dfm PopupToolbar, wired to the live Workspace checkboxes so named
  // workspaces, keyboard bindings and the popup cannot diverge.
  const toolbarChoices = [];
  for (const name of ["movie","pictures","extras","status"]) {
    const box=document.querySelector(".workspace-options input[data-setting="+name+"]");
    if (!box) continue;
    const title=box.closest("label").textContent.trim();
    const choice={group:"View",title,run:()=>box.click(),id:"toolbar:"+name,checked:()=>box.checked};
    commands.push(choice);
    toolbarChoices.push(choice);
  }
  const customize = setupQuickCommands(bar, commands);
  add("View", say("Quick Commands"), customize);
  const bindings = customizeCommands(bar,commands);
  add("View", say("Customize commands"), bindings);
  document.querySelector(".workspace-options").append(desktopButton(say("Customize commands"),bindings));
  if ("showPopover" in HTMLElement.prototype && toolbarChoices.length) {
    const popup=document.createElement("div");
    popup.className="toolbar-popup";
    popup.popover="auto";
    popup.setAttribute("role","group");
    popup.setAttribute("aria-label",say("Customize Workspace"));
    document.body.append(popup);
    const preferences=commands.find(c=>c.id==="path:/preferences");
    let origin;
    function openToolbar(target,x,y) {
      closeMenus();
      origin=target;
      popup.replaceChildren();
      for (const item of [preferences,...toolbarChoices]) {
        if (!item) continue;
        const entry=button(item.title,()=>{
          popup.hidePopover();
          item.run();
          if (origin.getClientRects().length) origin.focus({preventScroll:true});
          else active?.querySelector(titleSelector).focus({preventScroll:true});
        });
        if (item.checked) entry.setAttribute("aria-pressed",String(item.checked()));
        popup.append(entry);
      }
      popup.showPopover();
      popup.style.left=Math.max(0,Math.min(x,innerWidth-popup.offsetWidth))+"px";
      popup.style.top=Math.max(0,Math.min(y,innerHeight-popup.offsetHeight))+"px";
      popup.firstElementChild.focus({preventScroll:true});
    }
    popup.addEventListener("keydown",event=>{
      navigateMenuItems(event,popup);
      if (event.key==="Escape") {
        event.preventDefault();
        popup.hidePopover();
        origin.focus({preventScroll:true});
      }
    });
    for (const host of document.querySelectorAll(".command-bar,.movie-strip,.binding-tools")) {
      host.addEventListener("contextmenu",event=>{
        if (event.target.closest("a,input,select,textarea,details[open] div,[contenteditable]")) return;
        event.preventDefault();
        openToolbar(event.target.closest("button,summary") || host,event.clientX,event.clientY);
      });
      host.addEventListener("keydown",event=>{
        if (event.key!=="ContextMenu" && !(event.key==="F10" && event.shiftKey)) return;
        if (!event.target.closest("button,summary")) return;
        event.preventDefault();
        const rect=event.target.getBoundingClientRect();
        openToolbar(event.target,rect.left,rect.bottom);
      });
    }
  }
  const menus = [];
  let menuOrigin;
  function focusMenu(menu,open) {
    closeMenus();
    menu.open=open;
    const target=open ? menu.querySelector(":scope > div > button,:scope > div > details > summary")
      : menu.firstElementChild;
    target?.focus();
  }
  function leaveMenus() {
    closeMenus();
    const target = menuOrigin?.getClientRects().length ? menuOrigin :
      active?.querySelector(titleSelector) || main;
    menuOrigin = null;
    target.focus();
  }
  function closeMenus() {
    for (const menu of menus) menu.open = false;
  }
  function button(label, run) {
    const node = document.createElement("button");
    node.type = "button";
    node.textContent = label;
    node.onclick = run;
    return node;
  }
  function editAction(action, title) {
    const dialog = document.createElement("dialog");
    dialog.className = "movie-operation";
    const heading = document.createElement("h2");
    heading.textContent = title + " · " + active.dataset.dropTitle;
    dialog.setAttribute("aria-label",heading.textContent);
    const form = document.createElement("form");
    form.method = "post";
    form.action = "/edit/" + active.dataset.dropNumber + "/" + action;
    const selection = document.getElementById("batch-selection");
    for (const key of ["csrf","catalog_query"]) form.append(selection.elements[key].cloneNode());
    const revision = document.createElement("input");
    revision.type = "hidden";
    revision.name = "revision";
    revision.value = active.dataset.dropRevision;
    form.append(revision);
    if (action === "out" || action === "remove") {
      const label = document.createElement("label");
      const field = document.createElement("input");
      field.required = true;
      if (action === "out") {
        field.name = "borrower";
        field.setAttribute("list","catalog-borrowers");
        label.append(say("Borrower"), " ", field);
      } else {
        field.type = "checkbox";
        field.name = "confirm";
        field.value = "yes";
        label.append(field, " ", say("Confirm removal"));
      }
      form.append(label);
    }
    const apply = document.createElement("button");
    apply.textContent = title;
    form.append(apply,button(say("Cancel"),()=>dialog.close()));
    dialog.append(heading,form);
    document.body.append(dialog);
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
  }
  if (active && "showPopover" in HTMLElement.prototype) {
    const popup = document.createElement("div");
    popup.popover = "auto";
    popup.className = "movie-popup";
    popup.setAttribute("role","group");
    popup.setAttribute("aria-label",say("Movie"));
    function option(title, run, style="") {
      const item = button(title, () => {
        popup.hidePopover();
        active.querySelector(titleSelector).focus({preventScroll:true});
        run();
      });
      item.className = style;
      popup.append(item);
    }
    document.body.append(popup);
    function showPopup(x,y) {
      popup.replaceChildren();
      if (classic) {
        for (const id of ["path:/edit/new","movie:remove","Movie:Movie number","script:active",
            "movie:copy","movie:paste","Edit:Batch actions","select:checked","select:unchecked"]) {
          const action=commands.find(c=>c.id===id);
          if (action) option(action.title,action.run,id==="movie:remove" ? "context-remove" :
            ["movie:copy","Edit:Batch actions"].includes(id) ? "context-section" : "");
        }
      }
      for (const {title, run} of movieCommands) {
        option(title,run,title === say("View Picture") ? "context-section" : "");
        if (title === say("Movie URL and files") && !main.hasAttribute("data-no-sites")) {
          option(say("Search on the web"), () => {
            const link = active.querySelector(titleSelector);
            const query = new URLSearchParams(link.search);
            query.delete("movie_view");
            const number = link.id.split("-")[1];
            location.assign("/movie/" + number + "?" + query + "#search-sites");
          });
        }
        if (title === say("Edit") && active.dataset.dropRevision) {
          if (!classic) option(say("Add movie"),()=>location.assign("/edit/new"));
          for (const [action,label] of [
            ["checked",active.hasAttribute("data-checked") ? "Uncheck" : "Check"],
            active.hasAttribute("data-on-loan") ? ["in","Check in"] : ["out","Check out"],
            ...classic ? [] : [["remove","Remove movie"]]
          ]) option(say(label),()=>editAction(action,say(label)),action === "remove" ? "context-remove" : "");
        }
      }
      if (classic) {
        for (const [field,label] of [["sort","Sort by"],["group","Group by"],["group_format","Groups formatting"]]) {
          const control=main.querySelector(".catalog-filters select[name="+field+"]");
          if (control) option(say(label),()=>reveal(control),field==="sort" ? "context-section" : "");
        }
      }
      popup.showPopover();
      popup.scrollTop = 0;
      popup.style.left = Math.max(0, Math.min(x, innerWidth - popup.offsetWidth)) + "px";
      popup.style.top = Math.max(0, Math.min(y, innerHeight - popup.offsetHeight)) + "px";
      popup.firstElementChild.focus({preventScroll:true});
    }
    main.addEventListener("keydown", event => {
      if (!(event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) ||
          event.target.closest("input,textarea,select,[contenteditable]")) return;
      const row = event.target.closest("tr,article.card");
      if (!row?.querySelector(titleSelector)) return;
      event.preventDefault();
      selectRow(row);
      const rect = event.target.getBoundingClientRect();
      showPopup(rect.left,rect.bottom);
    });
    popup.addEventListener("keydown",event => {
      navigateMenuItems(event,popup);
      if (event.key === "Escape") {
        event.preventDefault();
        popup.hidePopover();
        active.querySelector(titleSelector).focus();
      }
    });
    main.addEventListener("contextmenu", event => {
      const row = event.target.closest("tr,article.card");
      // The Actions summary is part of the row's command surface. Keep native
      // context menus on links, selected text and editable controls.
      if (!row?.querySelector(titleSelector) || event.target.closest("a,button,input,textarea,select,[contenteditable]")
          || window.getSelection()?.toString()) return;
      event.preventDefault();
      selectRow(row);
      showPopup(event.clientX,event.clientY);
    });
  }
  const picker = document.createElement("dialog");
  picker.className = "command-picker";
  picker.setAttribute("aria-labelledby", "command-title");
  const title = document.createElement("h2");
  title.id = "command-title";
  title.textContent = say("Commands");
  const query = document.createElement("input");
  query.type = "search";
  query.placeholder = say("Search commands • ↑ ↓ to choose • Enter to run");
  query.setAttribute("aria-label", say("Commands"));
  const list = document.createElement("div");
  const resultCount = document.createElement("p");
  resultCount.setAttribute("role","status");
  resultCount.id = "command-count";
  query.setAttribute("aria-describedby",resultCount.id);
  query.setAttribute("aria-controls","command-results");
  list.id = "command-results";
  picker.append(button(say("Close"), () => picker.close()), title, query, list, resultCount);
  document.body.append(picker);
  const items = [];
  const keyHints = new Map([
    [say("Refresh"),"F5"],[say("Open movie"),"Enter"],[say("Toggle selection"),"␣"],
    [say("Edit"),"F2"],[say("Edit cell"),"Shift+F2"]
  ]);
  // Build the Classic hierarchy separately from the stable shortcut/pin IDs.
  // Entries inherited from the active session retain their original callbacks.
  function classicChoices() {
    const paths = {
      "path:/reports":["File"],"path:/manage/import":["File"],"path:/manage/export":["File"],
      "path:/manage/properties":["File"],
      "path:/edit/new":["Movie"],"movie:remove":["Movie"],"Edit:Find":["Movie"],"View:Random movie":["Movie"],
      "Movie:Movie number":["Movie"],"Movie:Edit":["Movie"],"Movie:Open movie":["Movie"],
      "Picture:View Picture":["Movie","Picture"],"Picture:Download picture":["Movie","Picture"],
      "Picture:Copy picture":["Movie","Picture"],"Picture:Paste picture":["Movie","Picture"],
      "Movie:Movie URL and files":["Movie"],"movie:copy":["Movie"],"movie:paste":["Movie"],
      "movie:fields":["Movie"],"movie:cut":["Movie"],"movie:duplicate":["Movie"],
      "script:active":["Movie","Get information"],
      "View:Refresh":["Display"],"View:Sort by Several Fields…":["Display","Sort by"],
      "View:Table":["Display"],"Edit:Table columns":["Display"],"View:Details":["Display"],
      "View:Posters":["Display"],"View:HTML":["Display"],"path:/manage/template":["Display"],
      "path:/manage/custom-fields":["Tools"],"path:/loans":["Tools"],"path:/loan-history":["Tools"],
      "path:/statistics":["Tools"],"path:/preferences":["Tools"],
      "path:/help":["Help"],"path:/shortcuts":["Help"],"path:/bugs":["Help"],"path:/about":["Help"]
    };
    function route({id,group}) {
      if (id.startsWith("file:")) return ["File"];
      if (id.startsWith("extras:")) return ["Movie","Extras"];
      if (id.startsWith("select:")) return ["Movie","Select movies"];
      if (group==="Picture" || group==="Get information") return ["Movie",group];
      if (group==="View") return ["Display","Workspace"];
      if (group==="Edit") return id.startsWith("path:") ? ["Tools"] : ["Movie","Edit"];
      return [group];
    }
    const result=[];
    const filters=main.querySelector(".catalog-filters");
    function option(path,title,field,value) {
      const current=()=>field.type==="checkbox" ? field.checked : field.value;
      result.push({path,title,checked:()=>current()===value,run:()=>{
        if (field.type==="checkbox") field.checked=value;
        else field.value=value;
        if (field.name.startsWith("group") && filters.elements.group_value)
          filters.elements.group_value.value="";
        filters.requestSubmit();
      }});
    }
    // Read choices from the real form, including custom fields and localized labels.
    const sort=["Display","Sort by"];
    const format=["Display","Groups formatting"];
    if (filters?.elements.desc) {
      option(sort,say("Ascending"),filters.elements.desc,false);
      option(sort,say("Descending"),filters.elements.desc,true);
    }
    const advanced=commands.find(c=>c.id==="View:Sort by Several Fields…");
    if (advanced) result.push({...advanced,path:sort});
    for (const [name,path] of [["sort",sort],["group",["Display","Group by"]],
        ["group_format",format],["group_round",[...format,"Kind of rounding"]]]) {
      const field=filters?.elements.namedItem(name);
      for (const choice of field?.options || []) option(path,choice.text,field,choice.value);
    }
    const ordered=new Map(commands.map(c=>[c.id,c]));
    const all=[...new Set([...commands.filter(c=>c.id.startsWith("file:")),
      ...Object.keys(paths).map(id=>ordered.get(id)).filter(Boolean),...commands])];
    for (const command of all) if (command!==advanced) result.push({...command,path:paths[command.id] || route(command)});
    return result;
  }
  const choicesByPath=classic ? classicChoices() : commands.map(c=>({...c,path:[c.group]}));
  for (const group of groups) {
    const choices = choicesByPath.filter(command => command.path[0] === group);
    if (!choices.length) continue;
    const menu = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = say(group);
    const panel = document.createElement("div");
    const branches=new Map();
    function destination(path) {
      let parent=panel;
      for (let n=1;n<path.length;n++) {
        const key=path.slice(1,n+1).join("/");
        if (!branches.has(key)) {
          const branch=document.createElement("details");
          const label=document.createElement("summary");
          label.textContent=say(path[n]);
          branch.append(label);
          parent.append(branch);
          branches.set(key,branch);
        }
        parent=branches.get(key);
      }
      return parent;
    }
    const checks=[];
    for (const {title, run, id, path,checked} of choices) {
      function invoke() {
        if (picker.open) picker.close();
        else if (menuOrigin) leaveMenus();
        else {
          closeMenus();
          summary.focus({preventScroll:true});
        }
        run();
      }
      const entry = button(title, invoke);
      if (keyHints.has(title)) entry.dataset.shortcut = keyHints.get(title);
      if (id) entry.dataset.binding = id;
      if (checked) checks.push(()=>entry.setAttribute("aria-pressed",String(checked())));
      entry.dataset.original = entry.dataset.shortcut || "";
      destination(path).append(entry);
      const item = button([...path.map(label=>say(label)),title].join(" · "), invoke);
      items.push(item);
      list.append(item);
    }
    menu.append(summary, panel);
    menu.addEventListener("toggle", () => {
      if (!menu.open) {
        for (const branch of branches.values()) branch.open=false;
        return;
      }
      for (const update of checks) update();
      panel.style.left = "";
      const bounds = panel.getBoundingClientRect();
      if (bounds.right > innerWidth - 8) panel.style.left = (innerWidth - 8 - bounds.right) + "px";
    });
    menu.addEventListener("toggle", () => {
      if (menu.open) for (const other of menus) if (other !== menu) other.open = false;
    });
    menu.addEventListener("keydown", event => {
      if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey ||
          event.metaKey || event.shiftKey) return;
      // AMC marks the initial of each Classic menu heading as its mnemonic.
      // After F10, accept the displayed initial without stealing browser Alt shortcuts.
      if (classic && event.target===summary && event.key.length===1 && !event.repeat) {
        const first=menus.indexOf(menu)+1;
        const target=[...menus.slice(first),...menus.slice(0,first)].find(node=>
          node.firstElementChild.textContent.toLocaleLowerCase().startsWith(event.key.toLocaleLowerCase()));
        if (target) {
          event.preventDefault();
          focusMenu(target,true);
          return;
        }
      }
      if (branches.size) {
        const branch=event.target.closest("details");
        const label=event.target.tagName==="SUMMARY";
        if (["ArrowRight","Enter"].includes(event.key) && label && branch!==menu) {
          event.preventDefault();
          branch.open=true;
          branch.querySelector(":scope > button,:scope > details > summary")?.focus();
          return;
        }
        const current=branch.open ? branch : branch.parentElement.closest("details");
        if (current && current!==menu && ["ArrowLeft","Escape"].includes(event.key)) {
          event.preventDefault();
          current.open=false;
          current.firstElementChild.focus();
          return;
        }
        if (["ArrowDown","ArrowUp","Home","End"].includes(event.key)) {
          event.preventDefault();
          menu.open=true;
          // A branch summary belongs to its parent's list. Wrap within the
          // current submenu until Left or Escape explicitly leaves it.
          const level=label ? branch.parentElement.closest("details") : branch;
          const rows=[...(level && level!==menu ? level : panel).querySelectorAll(
            ":scope > details > summary,:scope > button:enabled")];
          const at=rows.indexOf(event.target);
          const index=event.key==="Home"?0:event.key==="End"?-1:
            event.key==="ArrowDown"?at+1:at<0?-1:at-1;
          rows[(index+rows.length)%rows.length]?.focus();
          return;
        }
      } else navigateMenuItems(event,menu);
      if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
        event.preventDefault();
        const step = event.key === "ArrowRight" ? 1 : -1;
        const next = menus[(menus.indexOf(menu) + step + menus.length) % menus.length];
        focusMenu(next,menu.open);
      }
      if (event.key === "Escape") {
        event.preventDefault();
        if (menu.open) {
          menu.open = false;
          summary.focus();
        } else leaveMenus();
      }
    });
    summary.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse" && !menu.open && menus.some(other => other.open)) {
        closeMenus();
        menu.open = true;
      }
    });
    menus.push(menu);
  }
  const sidebar = bar.querySelector(".side-toggle");
  if (sidebar) sidebar.after(...menus);
  else bar.prepend(...menus);
  document.addEventListener("click", event => {
    if (!event.target.closest(".command-bar details")) closeMenus();
  });
  document.addEventListener("focusin", event => {
    if (!menus.some(menu => menu.contains(event.target))) {
      menuOrigin = null;
      closeMenus();
    }
  });
  function filter() {
    const words = query.value.toLocaleLowerCase().trim().split(/\\s+/);
    for (const item of items) {
      const label = item.textContent.toLocaleLowerCase();
      item.hidden = !words.every(word => label.includes(word));
    }
    const count = items.filter(item => !item.hidden).length;
    list.hidden = !count;
    resultCount.classList.toggle("sr-only",!!count);
    resultCount.textContent = count ? say("Matching commands: {count}",{count}) : say("No matching commands");
    list.scrollTop = 0;
  }
  query.oninput = filter;
  picker.addEventListener("keydown", event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const matches = items.filter(item => !item.hidden);
    if (event.key === "Enter" && event.target === query) {
      event.preventDefault();
      matches[0]?.click();
    }
    if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
    event.preventDefault();
    const next = event.target===query && event.key==="ArrowUp" ? matches.length-1 :
      matches.indexOf(event.target) + (event.key === "ArrowDown" ? 1 : -1);
    (matches[next] || query).focus();
  });
  // A phone keyboard can shrink the visible area without resizing the layout.
  const viewport=window.visualViewport;
  function fitPicker() {
    if (!viewport) return;
    picker.style.setProperty("--picker-top",viewport.offsetTop+viewport.height/2+"px");
    picker.style.setProperty("--picker-height",Math.max(1,Math.min(innerHeight*.85,viewport.height-12))+"px");
  }
  picker.addEventListener("close",()=>{
    viewport?.removeEventListener("resize",fitPicker);
    viewport?.removeEventListener("scroll",fitPicker);
  });
  function open() {
    // Restore a visible focus target before the modal records its invoker.
    if (menus.some(menu => menu.contains(document.activeElement))) leaveMenus();
    else closeMenus();
    query.value = "";
    filter();
    fitPicker();
    viewport?.addEventListener("resize",fitPicker);
    viewport?.addEventListener("scroll",fitPicker);
    picker.showModal();
    query.focus();
  }
  document.addEventListener("keydown",event => {
    if (event.key !== "F10" || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey ||
        document.querySelector("dialog[open]") ||
        ("showPopover" in HTMLElement.prototype && document.querySelector(":popover-open"))) return;
    event.preventDefault();
    if (menus.some(menu => menu.contains(event.target))) {
      leaveMenus();
      return;
    }
    closeMenus();
    const start = menus[0]?.querySelector("summary");
    if (start?.getClientRects().length) {
      menuOrigin = document.activeElement === document.body ? null : document.activeElement;
      start.focus();
    } else open();
  });
  const launch = button(say("Commands"), open);
  launch.className = "command-open";
  const hint = document.createElement("kbd");
  hint.textContent = navigator.platform.startsWith("Mac") ? "⌘ Shift P" : "Ctrl Shift P";
  launch.append(hint);
  bar.append(launch);
  document.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === "p"
        && !document.querySelector("dialog[open]")) {
      event.preventDefault();
      open();
    }
  });
}
const commandBar = document.querySelector(".command-bar");
if (commandBar) setupCommands(commandBar);
"""


MANAGE_CSS = """
[data-tool-home] .catalog-tools {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));align-items:start;gap:.8rem;background:transparent;border:0}
[data-tool-home] .catalog-tools section {display:block;border:1px solid var(--line);border-radius:.7rem;background:var(--paper);min-width:0;padding:.4rem}
[data-tool-home] .catalog-tools h2 {padding:.65rem .6rem;margin:0 0 .25rem;background:var(--soft);border-radius:.45rem;color:var(--accent)}
[data-tool-home] .catalog-tools a {display:flex;align-items:center;gap:.6rem;min-height:44px;background:transparent;overflow-wrap:anywhere;line-height:1.25;color:var(--ink);font-size:.92rem}
[data-tool-home] .catalog-tools a:is(:hover,:focus-visible) {background:var(--tint);color:var(--action)}
[data-tool-home] svg {height:1.2rem;width:1.2rem;flex:none;fill:none;stroke:var(--accent);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
[data-tool-home] :is(a,section)[hidden] {display:none!important}
.tool-search:not([hidden]),.tool-history {display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;background:var(--paper);border:1px solid var(--line);padding:.65rem;border-radius:.65rem;margin:.75rem 0}
.tool-search label {display:flex;gap:.65rem;flex-wrap:wrap;align-items:center;flex:1 1 17rem;font-weight:600;min-width:0}
.tool-search input {flex:1 1 14rem;min-width:0}
.tool-search output {font-variant-numeric:tabular-nums;color:var(--muted)}
main .tool-history :is(p,form) {padding:0;margin:0;border:none;box-shadow:none;background:transparent}
main .tool-history form {display:flex;flex-wrap:wrap;align-items:center;gap:.5rem}
.tool-history a {display:inline-flex;align-items:center;min-height:44px}
body .manage-title a,body .manage-title button {min-height:44px;display:inline-flex;align-items:center}
body .manage-title .all-tools {font-size:.92rem;gap:.45rem}
body .manage-title .all-tools::before {content:"▦"}
body:has(.manage-title) main>form:not(.report-workbench) button {min-height:40px;margin-block:.1rem}
body:has(.manage-title) main>form :is(input,textarea,select):focus-visible {outline:2px solid var(--accent);outline-offset:2px}
body:has(.manage-title) main>form>fieldset {border:1px solid var(--line);border-radius:.6rem}
body:has(.manage-title) main>form>fieldset legend {font-weight:650;color:var(--accent)}
body:has(.manage-title) main>[role=alert] {border-left:4px solid currentColor;padding:.75rem;background:var(--soft)}
dialog:is(.traversal-choice,.draft-dialog,.movie-operation) {padding:1rem;background:var(--paper);color:var(--ink);border:1px solid var(--line);box-shadow:0 12px 40px #0003}
dialog:is(.traversal-choice,.draft-dialog,.movie-operation)::backdrop {background:#0d243b66}
@media(max-width:650px){
  body header.manage-title h1 {flex:1 0 100%;order:3;font-size:1.25rem}
  body header.manage-title .all-tools {margin-left:auto}
}
"""

MANAGE_SCRIPT = r"""
const toolsHome=document.querySelector("[data-tool-home]");
if(toolsHome) {
  decorateCatalog(toolsHome);
  const search=toolsHome.querySelector("input[type=search]");
  const sections=[...toolsHome.querySelectorAll("section")];
  const links=[...toolsHome.querySelectorAll(".catalog-tools a")];
  const count=toolsHome.querySelector("output");
  const clear=toolsHome.querySelector("button");
  const normalized=value=>value.toLocaleLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  function filterTools(){
    const terms=normalized(search.value.trim()).split(/\s+/);
    let shown=0;
    for(const section of sections){
      const group=section.querySelector("h2").textContent;
      let any=false;
      for(const link of section.querySelectorAll("a")){
        const label=normalized(group+" "+link.textContent);
        link.hidden=!terms.every(term=>label.includes(term));
        if(!link.hidden){any=true;shown++;}
      }
      section.hidden=!any;
    }
    clear.disabled=!search.value;
    count.textContent=shown+" / "+links.length;
  }
  clear.onclick=()=>{search.value="";filterTools();search.focus();};
  search.addEventListener("input",filterTools);
  search.onkeydown=event=>{
    if(event.key==="Escape") {event.preventDefault();clear.click();}
    if(event.key==="ArrowDown" || event.key==="Enter"){
      event.preventDefault();
      const first=links.find(link=>!link.hidden);
      if(event.key==="Enter") first?.click(); else first?.focus();
    }
  };
  toolsHome.addEventListener("keydown",event=>{
    if(event.target.tagName!=="A" || event.altKey || event.ctrlKey || event.metaKey) return;
    if(event.key==="Escape") {event.preventDefault();search.focus();return;}
    if(!["ArrowUp","ArrowDown"].includes(event.key)) return;
    event.preventDefault();
    const available=links.filter(link=>!link.hidden);
    const index=available.indexOf(event.target)+(event.key==="ArrowDown"?1:-1);
    (index<0?search:available[index])?.focus();
  });
  search.closest("div").hidden=false;
  filterTools();
}
"""
