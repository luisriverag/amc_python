"""Dense catalog layout and optional browser-local workspace tools."""

CSS = """
#selection-tools form {padding:0}
#catalog-keyboard td:has(input[form=batch-selection])>label {float:left;margin-right:.25rem}
#catalog-keyboard td:has(input[form=batch-selection])>a[id^=movie-] {display:block;overflow:hidden}
#catalog-keyboard .catalog-search input::placeholder {color:transparent}
@media(min-width:1050px) {
  #catalog-keyboard .catalog-filters>div:has(.layout-switch) {display:flex;align-items:center;gap:.38rem}
  .catalog-workspace #catalog-keyboard {padding:.5rem .7rem}
  .catalog-workspace #catalog-tools {margin:.5rem 0 0 .7rem}
  .catalog-workspace #catalog-tools section a {padding-block:.35rem}
  #catalog-keyboard .catalog-filters {padding:.45rem .6rem;gap:.32rem .55rem;align-items:center;font-size:.88rem}
  #catalog-keyboard .catalog-filters>label {display:flex;gap:.38rem;align-items:center;min-height:0;white-space:nowrap;max-width:none}
  #catalog-keyboard .catalog-filters>label :is(select,input:not([type=checkbox])) {min-width:0;width:100%}
  #catalog-keyboard .catalog-filters>.catalog-search {flex:1 1 14rem}
  #catalog-keyboard .catalog-filters>label:has(select:not([name=layout])) {flex:1 1 11rem;max-width:16rem}
  #catalog-keyboard .catalog-filters :is(button,input:not([type=checkbox]),select) {padding:.32rem .5rem}
  #catalog-keyboard .catalog-more-filters>summary {padding:0;min-height:0}
  #catalog-keyboard .catalog-history:not(:has(details[open])) {float:right}
  #catalog-keyboard .catalog-count {margin:.35rem 0}
  #catalog-keyboard .movie-strip {clear:both;margin:.3rem 0;gap:.22rem}
  #catalog-keyboard .movie-strip strong {flex:1 1 7rem;min-width:0;max-width:none}
  #catalog-keyboard .movie-strip button {padding:.32rem .48rem;font-size:.86rem}
  #catalog-keyboard .selection-panel {padding:.12rem .5rem;font-size:.89rem}
  #catalog-keyboard .table-scroll table :is(th,td) {padding-block:.16rem}
  #catalog-keyboard .table-scroll td .row-actions summary {padding-block:.1rem}
  body:not(.posters-large,.posters-small,.compact) #catalog-keyboard .table-scroll :is(.poster-placeholder,.poster-thumb) {width:23px;height:32px}
  #catalog-keyboard .catalog-pager {margin-top:.32rem;padding:.2rem .55rem}
}
@media(max-width:650px) {
  #catalog-keyboard .catalog-filters.condensed {padding:.4rem;gap:.3rem}
  #catalog-keyboard .catalog-filters.condensed .catalog-search {font-size:0;gap:0}
  #catalog-keyboard .catalog-filters.condensed .catalog-search input::placeholder {color:var(--muted)}
  #catalog-keyboard .catalog-filters.condensed #filter-layout {position:absolute;clip-path:inset(50%)}
  #catalog-keyboard #selection-tools {gap:.22rem!important}
  #catalog-keyboard #selection-tools button {padding:.25rem;font-size:.81rem}
  #catalog-keyboard #clear-selection {order:-1}
  #catalog-keyboard #selection-tools>:is(label,#invert-page) {order:-2}
  #catalog-keyboard #selection-by {flex:1 1 8rem;min-height:44px}
  #catalog-keyboard .table-scroll table:not(.sized-columns) .poster-cell {width:2.4rem}
  #catalog-keyboard .table-scroll table:not(.sized-columns) :is(.poster-placeholder,.poster-thumb) {width:26px;height:39px}
  #catalog-keyboard .catalog-filters.condensed :is(input,button) {font-size:.94rem}
  #catalog-keyboard .catalog-count {font-size:.8rem;margin:.25rem 0}
  #catalog-keyboard .selection-panel {gap:.2rem!important;font-size:.88rem}
  #catalog-keyboard .table-scroll th {padding-block:.1rem}
  #catalog-keyboard .table-scroll td {padding:.3rem}
  #catalog-keyboard:where(:not(.phone-list)) .table-scroll table:not(.sized-columns) td:has(a[id^=movie-]) {min-width:10rem}
  #catalog-keyboard:where(:not(.phone-list)) table:not(.sized-columns):has(colgroup[data-columns="poster,number,title,year,director"]):has(.row-actions) td:has(a[id^=movie-]) {
    width:clamp(7rem,100vw - 14.5rem,15rem);min-width:clamp(7rem,100vw - 14.5rem,15rem)
  }
  #catalog-keyboard:where(:not(.phone-list)) table:not(.sized-columns):has(colgroup[data-columns="poster,number,title,year,director"]) td>a[id^=movie-] {max-width:clamp(6rem,100vw - 17.8rem,14rem)}
  body .movie-tabs {display:flex;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:thin}
  body .movie-tabs button {flex:none;width:auto}
}
.binding-tools {display:flex;gap:.35rem;flex-wrap:wrap;margin:.3rem auto;max-width:96rem}
.binding-tools:empty {display:none}
.binding-tools button,.bindings button {background:var(--paper);color:var(--accent);border:1px solid var(--line);border-radius:.35rem;padding:.35rem .5rem}
.bindings {width:min(44rem,94vw);max-height:85vh;color:var(--ink);background:var(--paper);border:1px solid var(--line);border-radius:.6rem}
.bindings h2 {margin:.25rem 0}
.bindings input,.bindings select {display:block;width:100%;margin:.5rem 0}
.bindings fieldset {border:1px solid var(--line);margin:.7rem 0;min-width:0}
.bindings button {margin:.2rem}
.bindings output {display:block;color:var(--accent)}
"""

TEXTS = (
    "Customize commands",
    "Remember filters, position and selection on this device",
    "Ctrl or Alt with a letter, or a function key. Shift is optional. Up to three shortcuts per command.",
    "Record shortcut",
    "Shortcut unavailable",
    "Move {key} from {command}?",
    "File",
    "Movie",
    "Picture",
    "Extras",
    "Toolbar",
    "Copy visible table",
    "Copy chart",
    "Copied",
    "Select and copy the data below",
    "Open PNG to copy the chart",
)

SCRIPT = r"""
function resumeCatalog(form) {
  const panel = form.closest(".catalog-workspace");
  const key = "resume-" + panel.dataset.catalog;
  const previous = desktopPrefs.read(key, null);
  const pager = panel.querySelector(".catalog-pager");
  const query = pager.dataset.state;
  const batch = panel.querySelector("#batch-selection");
  const selectionKey = batch && "amc-selection-" + batch.dataset.key;
  const fresh = !location.search && !location.hash &&
    (!document.referrer || new URL(document.referrer).pathname === "/login");
  if (fresh && typeof previous?.query === "string" && previous.query !== query) {
    // Restore only catalog fields. Never replay actions or follow a stored URL.
    const params = new URLSearchParams(previous.query);
    const allowed = new Set([...form.elements].map(c => c.name).concat(["page","preview"]));
    const levels=Number(panel.querySelector("#sort-priorities")?.dataset.max);
    for (let n=2;n<=levels+1;n++) {allowed.add("sort"+n);allowed.add("desc"+n);}
    for (const name of [...params.keys()]) {
      if (!allowed.has(name) || ["navigation","jump"].includes(name)) params.delete(name);
    }
    if (params.size) {
      location.replace("/?" + params);
      return true;
    }
  }
  document.addEventListener("DOMContentLoaded", () => {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = !!previous;
    label.append(box, " ", say("Remember filters, position and selection on this device"));
    document.querySelector(".workspace-options h2").after(label);
    const pane = panel.querySelector("main>.table-scroll,.catalog-split>.table-scroll,main>.poster-grid");
    function remember() {
      if (!box.checked) return;
      const active = panel.querySelector(".active-movie a[id^=movie-]");
      let selection;
      try { if (batch) selection = sessionStorage.getItem(selectionKey); } catch {}
      desktopPrefs.write(key, {query:panel.querySelector("colgroup[data-state]")?.dataset.state || pager.dataset.state,
        version:batch?.dataset.version, active:active?.id,
        left:pane?.scrollLeft, top:pane?.scrollTop, y:scrollY, selection});
    }
    box.onchange = () => {
      if (box.checked) remember();
      else desktopPrefs.write(key, null);
    };
    addEventListener("pagehide", () => { if (desktopPrefs.read(key,null)) remember(); });
    if (previous?.query !== query || location.hash || panel.querySelector("[autofocus]")) return;
    requestAnimationFrame(() => {
      if (/^movie-\d+$/.test(previous.active))
        document.getElementById(previous.active)?.focus({preventScroll:true});
      pane?.scrollTo(Number(previous.left)||0, Number(previous.top)||0);
      window.scrollTo(0,Number(previous.y)||0);
    });
  });
  if (batch && previous?.query === query && previous.selection) {
    try {
      if (!sessionStorage.getItem(selectionKey)) {
        const versions = JSON.parse(batch.dataset.matches || batch.dataset.extra || "{}");
        const saved=JSON.parse(previous.selection);
        const valid=(saved.items||saved).filter(([id,rev]) =>
          versions[id] === rev || previous.version === batch.dataset.version);
        sessionStorage.setItem(selectionKey,JSON.stringify({version:batch.dataset.version,items:valid}));
      }
    } catch {}
  }
  return !!previous && fresh;
}

function customizeCommands(bar, commands) {
  const items = new Map(commands.map(c => [c.id,c]));
  const defaults = {"movie:copy":["Ctrl+C"],"movie:cut":["Ctrl+X"],
    "movie:paste":["Ctrl+V"],"movie:duplicate":["Ctrl+D"]};
  const prefs = desktopPrefs.read("bindings", {});
  const keys = new Map(Object.entries(defaults));
  const tools = ["File","Movie","Picture","Extras"];
  const bars = new Map(tools.map(name => [name,[]]));
  for (const [id,list] of Object.entries(prefs.keys || {})) {
    if (Array.isArray(list)) keys.set(stableCommand(id),list.filter(validBinding).slice(0,3));
  }
  for (const name of tools) {
    const order = prefs.bars?.[name];
    if (Array.isArray(order)) bars.set(name,[...new Set(order.filter(id=>typeof id==="string").map(stableCommand))]);
  }
  const shortcuts = id => keys.get(id) || [];
  const owner = key => [...keys].find(([,list])=>list.includes(key))?.[0];
  const dialog = document.createElement("dialog");
  dialog.className = "bindings";
  const title = document.createElement("h2");
  title.textContent = say("Customize commands");
  dialog.setAttribute("aria-label", title.textContent);
  const search = document.createElement("input");
  search.placeholder = say("Search");
  search.setAttribute("aria-label", search.placeholder);
  const pick = document.createElement("select");
  pick.size = 5;
  pick.setAttribute("aria-label",say("Commands"));
  const hint = document.createElement("p");
  hint.textContent = say("Ctrl or Alt with a letter, or a function key. Shift is optional. Up to three shortcuts per command.");
  const assigned = document.createElement("div");
  const message = document.createElement("output");
  const record = desktopButton(say("Record shortcut"), () => {
    record.focus();
    message.textContent = hint.textContent;
  });
  const panels = document.createElement("fieldset");
  const strip = document.createElement("div");
  strip.className = "binding-tools";
  bar.after(strip);
  function save() {
    desktopPrefs.write("bindings",{keys:Object.fromEntries(keys),bars:Object.fromEntries(bars)});
    render();
  }
  function bind(key) {
    const id = pick.value, other = owner(key);
    if (!id || id === other || shortcuts(id).length >= 3) return;
    if (other) {
      if (!confirm(say("Move {key} from {command}?",{key,command:items.get(other)?.title || other}))) return;
      keys.set(other,shortcuts(other).filter(k=>k!==key));
    }
    keys.set(id,[...shortcuts(id),key]);
    save();
  }
  function render() {
    const id = pick.value;
    assigned.replaceChildren();
    message.textContent = "";
    record.disabled = !id || shortcuts(id).length >= 3;
    for (const key of shortcuts(id)) assigned.append(desktopButton(key+" ×",()=>{
      keys.set(id,shortcuts(id).filter(k=>k!==key));
      save();
    }));
    panels.replaceChildren();
    strip.replaceChildren();
    const legend = document.createElement("legend");
    legend.textContent = say("Toolbar");
    panels.append(legend);
    for (const [name,order] of bars) {
      const row = document.createElement("div");
      const at = order.indexOf(id);
      const toggle = desktopButton((at<0?"+ ":"− ")+say(name),()=>{
        if (at<0) order.push(id); else order.splice(at,1);
        save();
      });
      toggle.disabled = !id;
      row.append(toggle);
      if (at>=0) for (const delta of [-1,1]) {
        const move = desktopButton(delta<0?"←":"→",()=>{
          order.splice(at+delta,0,...order.splice(at,1));
          save();
        });
        move.disabled = !order[at+delta];
        row.append(move);
      }
      panels.append(row);
      const group = document.createElement("div");
      group.dataset.kind=name;
      if (name==="Extras") group.dataset.extras="";
      group.setAttribute("role","toolbar");
      group.setAttribute("aria-label",say(name));
      for (const item of order) {
        const cmd = items.get(item);
        if (cmd) group.append(desktopButton(cmd.title,cmd.run));
      }
      if (group.childElementCount) strip.append(group);
    }
    for (const entry of bar.querySelectorAll("[data-binding]")) {
      const label = shortcuts(entry.dataset.binding).join(", ");
      if (label) entry.dataset.shortcut = label;
      else if (entry.dataset.original) entry.dataset.shortcut = entry.dataset.original;
      else delete entry.dataset.shortcut;
    }
  }
  function filter() {
    pick.replaceChildren();
    for (const [id,item] of items) {
      const label = say(item.group)+" · "+item.title;
      if (label.toLocaleLowerCase().includes(search.value.toLocaleLowerCase()))
        pick.add(new Option(label,id));
    }
    pick.selectedIndex = 0;
    render();
  }
  search.oninput = filter;
  pick.onchange = render;
  dialog.append(title,search,pick,hint,assigned,record,message,panels,
    desktopButton(say("Restore defaults"),()=>{
      keys.clear();
      for (const [id,list] of Object.entries(defaults)) keys.set(id,list);
      for (const order of bars.values()) order.length=0;
      save();
    }),desktopButton(say("Close"),()=>dialog.close()));
  document.body.append(dialog);
  document.addEventListener("DOMContentLoaded",filter);
  document.addEventListener("keydown",event=>{
    if (event.isComposing || event.metaKey || event.repeat || event.ctrlKey && event.altKey) return;
    if (event.ctrlKey || event.altKey ? !/^[a-z]$/i.test(event.key) : !/^F[0-9]+$/.test(event.key)) return;
    const key=(event.ctrlKey?"Ctrl+":event.altKey?"Alt+":"")+(event.shiftKey?"Shift+":"")+event.key.toUpperCase();
    if (event.target===record) {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (validBinding(key)) bind(key); else message.textContent=say("Shortcut unavailable");
      return;
    }
    if (event.target.closest("input,textarea,select,[contenteditable]") ||
        document.querySelector("dialog[open]") || !getSelection().isCollapsed) return;
    const command=items.get(owner(key));
    if (!command) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    command.run();
  },true);
  return () => { dialog.showModal(); search.focus(); };
}

function setupStatistics(form) {
  const params = new URLSearchParams(location.search);
  const saved = desktopPrefs.read("chart", {});
  // The server already rendered Star Vintage for this selection. A previous
  // chart preference must not redirect away from it after the first paint.
  if (form.elements.by.value!=="star_vintage" && !params.has("by") && !params.has("chart")) {
    let changed = false;
    for (const key of ["by","chart"]) {
      const field = form.elements[key];
      if (saved[key] && field.value !== saved[key] &&
          [...field.options].some(o=>o.value===saved[key])) {
        params.set(key,saved[key]);
        changed = true;
      }
    }
    for (const key of ["every","hide_empty"]) {
      if (!params.has(key) && saved[key] === true) {
        params.set(key,"1");
        changed=true;
      }
    }
    if (!params.has("presentation") && (saved.legend===false || saved.labels===false)) {
      params.set("presentation","1");
      for (const key of ["legend","labels"]) if (saved[key]!==false) params.set(key,"1");
      changed=true;
    }
    if (changed) location.replace("/statistics?"+params);
  }
  form.addEventListener("submit",()=> desktopPrefs.write("chart",
    {by:form.elements.by.value, chart:form.elements.chart.value,
      legend:form.elements.legend.checked, labels:form.elements.labels.checked,
      every:form.elements.every.checked, hide_empty:form.elements.hide_empty.checked}));
  const png = document.querySelector("a[href^='/statistics.png?']");
  if (!png) return;
  const section = png.closest("section");
  const output = document.createElement("output");
  const copy = desktopButton(say("Copy visible table"),async()=>{
    const text = [...section.querySelectorAll("tr")].map(row=>
      [...row.cells].map(cell=>cell.innerText.replace(/[\t\r\n]/g," ")).join("\t")).join("\n");
    try {
      await navigator.clipboard.writeText(text);
      output.textContent = say("Copied");
    } catch {
      const area = document.createElement("textarea");
      area.readOnly = true;
      area.value = text;
      area.setAttribute("aria-label", say("Copy visible table"));
      output.replaceChildren(say("Select and copy the data below"),area);
      area.select();
    }
  });
  const image = desktopButton(say("Copy chart"),async()=>{
    try {
      if (!navigator.clipboard?.write || !window.ClipboardItem) throw Error();
      const blob = fetch(png.href).then(response => {
        if (!response.ok) throw Error();
        return response.blob();
      });
      await navigator.clipboard.write([new ClipboardItem({"image/png":blob})]);
      output.textContent = say("Copied");
    } catch {
      output.textContent = say("Open PNG to copy the chart");
      png.focus();
    }
  });
  png.parentElement.append(" ",copy," ",image," ",output);
}
document.addEventListener("DOMContentLoaded",()=>{
  const form=document.querySelector("form[action='/statistics']");
  if (form) setupStatistics(form);
});
function setupLoanGroups() {
  if (document.getElementById("loan-checkout")) {
    const saved=desktopPrefs.read("loan-groups", {});
    for (const name of ["same_number","same_label"]) {
      const boxes=document.querySelectorAll("form[action='/manage/loans'] input[name='"+name+"']");
      for (const box of boxes) {
        box.checked=saved[name]===true;
        box.addEventListener("change",()=>{
          for (const peer of boxes) peer.checked=box.checked;
          saved[name]=box.checked;
          desktopPrefs.write("loan-groups", {same_number:saved.same_number===true,same_label:saved.same_label===true});
        });
      }
    }
  }
}
"""
