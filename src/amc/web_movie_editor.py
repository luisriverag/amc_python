"""Progressive enhancement for the movie form. All fields submit together."""

MOVIE_EDITOR_TEXTS = (
    "Save",
    "Discard",
    "Arrange fields",
    "Reset layout",
    "Layout name",
    "Saved layouts",
    "Save layout",
    "Load layout",
    "Delete layout",
    "Layout saved",
    "Layout unavailable",
    "Position",
    "Start new row",
    "Columns",
    "Automatic",
    "Delete “{name}”?",
    "Replace “{name}”?",
    "Full width",
    "Fit text",
    "Move down",
    "Field width",
    "Field height",
)

MOVIE_EDITOR_CSS = """
.field-layout,.custom-entry.wide {grid-column:1/-1}
.custom-entry.new-row:not(.wide) {grid-column-start:1}
.field-layout {min-width:0;align-items:center}
.field-layout-options:not([hidden]) {display:flex;align-items:center;gap:.45rem;flex-wrap:wrap;width:100%;padding:.55rem;border-radius:.5rem;background:var(--tint)}
.field-layout-options :is(input,select) {max-width:100%;min-width:0;width:10rem}
.field-layout-options select:first-child {width:auto}
.field-layout-options [role=status] {overflow-wrap:anywhere}
.field-buttons input[inputmode=numeric] {width:4rem}
.field-buttons input[type=range] {max-width:100%}
.custom-entry :is(input,textarea,select,label) {min-width:0;max-width:100%}
.field-buttons {min-width:0;align-items:center}
.field-buttons button {max-width:100%;white-space:normal;overflow-wrap:anywhere}

.custom-entry {min-width:0;display:grid;align-content:start;gap:.45rem}
.field-layout,.arranging .field-buttons {display:flex;flex-wrap:wrap;gap:.35rem}
.field-buttons {display:none}
.field-buttons input[type=range] {width:8rem;max-width:100%}
.custom-entry {width:var(--field-width,100%)}
@media(max-width:650px) {.custom-entry {width:100%}}
.arranging .custom-entry {border:1px dashed var(--line);border-radius:.5rem;padding:.45rem}
.arranging .field-buttons button {font-size:.85rem;padding:.35rem .55rem}
.field-buttons [draggable] {cursor:grab}
.editor-form .field-layout [aria-pressed=true],.field-buttons [aria-pressed=true] {
  outline:2px solid var(--accent);outline-offset:-2px;font-weight:700
}

.movie-tabs {display:flex;flex-wrap:wrap;gap:.3rem;align-items:stretch}
.movie-tabs button {min-height:44px;background:var(--paper);color:var(--accent);border:1px solid var(--line);border-radius:.45rem}
.movie-tabs button[aria-selected=true] {background:var(--accent);color:white;font-weight:650;border-bottom:4px solid currentColor}
.movie-tabs button:focus-visible {outline-offset:2px}
.editor-form [aria-invalid=true] {outline:2px solid #ad2020;outline-offset:1px}
.editor-form [role=tabpanel] label:has(textarea) {grid-column:1/-1}
.editor-form [role=tabpanel] textarea {min-height:8rem}
.editor-actions:has(.editor-traversal) {flex-wrap:wrap}
.editor-traversal,.traversal-choice div {display:flex;flex-wrap:wrap;gap:.45rem;align-items:center}
.editor-traversal a,.traversal-choice button {border:1px solid var(--line);border-radius:.4rem;padding:.5rem .65rem;color:var(--accent);background:var(--paper);font-weight:600;min-height:44px;display:inline-flex;align-items:center}
.editor-traversal a:hover,.traversal-choice button:hover {background:var(--tint)}
.editor-traversal a[rel=prev]::before {content:"←";margin-right:.4rem}
.editor-traversal a[rel=next]::after {content:"→";margin-left:.4rem}
.traversal-choice {max-width:min(28rem,95vw);background:var(--paper);color:var(--ink);border:1px solid var(--line);border-radius:.75rem}
.traversal-choice::backdrop {background:#1237}
.traversal-choice button:first-child {background:var(--accent);color:white}
.editor-actions kbd {font:inherit;font-size:.8rem;opacity:.9}
main>.editor-form .editor-actions {flex-wrap:wrap;justify-content:start;gap:.4rem;border-radius:.4rem}
main>.editor-form .editor-actions .editor-traversal {padding:0;gap:.4rem;justify-content:start}
main>.editor-form .editor-actions .editor-identity {
  min-width:0;flex:1 1 8rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis
}
main>.editor-form .editor-actions .editor-cancel {
  display:inline-flex;align-items:center;min-height:44px;background:var(--paper);
  color:var(--accent);border:1px solid var(--line);border-radius:.4rem;padding:.4rem .65rem
}
@media(min-width:851px) {
  body:has(main>.editor-form) header.catalog-header+header {padding-block:.32rem}
  body:has(main>.editor-form) main {padding-block:.55rem}
  main>.editor-form {gap:.55rem}
  main>.editor-form .editor-actions {padding:.4rem}
  main>.editor-form .editor-actions label {max-width:15rem;flex:0 1 15rem}
  main>.editor-form .editor-actions :is(a.editor-cancel,.editor-traversal a,select,button) {
    padding:.3rem .55rem;min-height:36px;margin:0
  }
  main>.editor-form fieldset {border-radius:.4rem;padding:.65rem;gap:.6rem}
  main>.editor-form fieldset[role=tabpanel]:not(:has(.custom-entry)) {
    grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr))
  }
  main>.editor-form fieldset[role=tabpanel]:has(input[name=title]) {
    grid-template-columns:repeat(3,minmax(0,1fr))
  }
  main>.editor-form .movie-tabs {gap:.15rem}
  main>.editor-form .movie-tabs button {
    min-height:36px;border-radius:.35rem .35rem 0 0;padding:.3rem .65rem;margin:0
  }
}
@media(max-width:850px) {
  main>.editor-form .editor-actions {position:static}
  main>.editor-form .editor-actions .editor-identity {flex-basis:100%}
}
@media(max-width:650px) {
  .movie-tabs {display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
  .movie-tabs button {width:100%;font-size:.92rem;padding:.3rem}
  .editor-actions kbd {display:none}
}
"""

# Runs inside the field finder's block in catalog-keys.js.
MOVIE_EDITOR_SCRIPT = """
  const sections = [...form.querySelectorAll(":scope > fieldset")];
  const strip = document.createElement("div");
  strip.className = "movie-tabs";
  strip.setAttribute("role", "tablist");
  strip.setAttribute("aria-label", document.querySelector("h1")?.textContent || say("Dock editor"));
  const tabs = sections.map((section, index) => {
    const tab = document.createElement("button");
    tab.type = "button";
    tab.id = "movie-tab-" + index;
    tab.textContent = section.querySelector("legend").textContent;
    tab.setAttribute("role", "tab");
    section.id = "movie-panel-" + index;
    section.setAttribute("role", "tabpanel");
    section.setAttribute("aria-labelledby", tab.id);
    tab.setAttribute("aria-controls", section.id);
    tab.addEventListener("click", () => activate(index));
    tab.addEventListener("keydown", event => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const next = {ArrowLeft: (index + sections.length - 1) % sections.length,
        ArrowRight: (index + 1) % sections.length, Home: 0, End: sections.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      activate(next);
      tabs[next].focus();
    });
    strip.append(tab);
    return tab;
  });
  function activate(index) {
    for (const [i, tab] of tabs.entries()) {
      tab.setAttribute("aria-selected", String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      sections[i].hidden = i !== index;
    }
  }
  function reveal(control) {
    const index = sections.indexOf(control.closest("fieldset"));
    if (index >= 0) activate(index);
  }
  sections[0].before(strip);
  activate(0);
  const revision = form.elements.namedItem("custom_revision");
  if (revision) {
    const panel = revision.closest("fieldset");
    if (location.hash === "#custom-fields") {
      reveal(revision);
      panel.querySelector("input:not([type=hidden]),textarea,select")?.focus();
    }
    const key = "fields-" + revision.value;
    const saved = desktopPrefs.read(key, []);
    const items = [];
    const bar = document.createElement("div");
    bar.className = "field-layout";
    const toggle = desktopButton(say("Arrange fields"), () => {
      const open = panel.classList.toggle("arranging");
      toggle.setAttribute("aria-pressed", String(open));
      reset.hidden = !open;
      options.hidden = !open;
    });
    toggle.setAttribute("aria-pressed", "false");
    const options = document.createElement("div");
    options.className = "field-layout-options";
    options.hidden = true;
    const columns = document.createElement("select");
    columns.setAttribute("aria-label",say("Columns"));
    columns.add(new Option(say("Automatic"),""));
    for (const n of [1,2,3,4]) columns.add(new Option(say("Columns")+" · "+n,n));
    columns.onchange = () => display();
    const reset = desktopButton(say("Reset layout"), () => restore([], ""));
    reset.hidden = true;
    bar.append(toggle,reset,options);
    const layoutsKey = key + "-presets";
    const layouts = () => {
      const records = desktopPrefs.read(layoutsKey,[]);
      return Array.isArray(records) ? records.filter(entry => typeof entry?.name === "string" && Array.isArray(entry.fields)) : [];
    };
    const chooser = document.createElement("select");
    chooser.setAttribute("aria-label",say("Saved layouts"));
    const nameInput = document.createElement("input");
    nameInput.type = "text";
    nameInput.maxLength = 64;
    nameInput.placeholder = say("Layout name");
    nameInput.setAttribute("aria-label", nameInput.placeholder);
    const feedback = document.createElement("span");
    feedback.setAttribute("role","status");
    function refreshLayouts(name="") {
      chooser.replaceChildren(new Option(say("Saved layouts"),""));
      for (const record of layouts()) chooser.add(new Option(record.name,record.name));
      chooser.value = name;
      chooseLayout();
    }
    function chooseLayout() {
      nameInput.value = chooser.value;
      loadLayout.disabled = deleteLayout.disabled = !chooser.value;
      saveLayout.disabled = !nameInput.value.trim();
      feedback.textContent = "";
    }
    const saveLayout = desktopButton(say("Save layout"),()=>{
      const name = nameInput.value.trim();
      if (!name) return;
      const records = layouts();
      if (records.some(record => record.name===name) && !confirm(say("Replace “{name}”?",{name}))) return;
      const next = records.filter(record => record.name!==name);
      next.push({name,columns:columns.value,fields:display()});
      desktopPrefs.write(layoutsKey,next);
      if (JSON.stringify(layouts())!==JSON.stringify(next)) {
        feedback.textContent = say("Layout unavailable");
        return;
      }
      refreshLayouts(name);
      feedback.textContent = say("Layout saved");
    });
    const loadLayout = desktopButton(say("Load layout"),()=>{
      const record = layouts().find(record=>record.name===chooser.value);
      if (record) restore(record.fields,record.columns);
      else refreshLayouts();
    });
    const deleteLayout = desktopButton(say("Delete layout"),()=>{
      const name = chooser.value;
      if (!name || !confirm(say("Delete “{name}”?",{name}))) return;
      desktopPrefs.write(layoutsKey,layouts().filter(record=>record.name!==name));
      refreshLayouts();
    });
    chooser.onchange = chooseLayout;
    nameInput.oninput = () => { saveLayout.disabled = !nameInput.value.trim(); };
    nameInput.onkeydown = event => {
      if (event.key==="Enter" && !event.isComposing) {
        event.preventDefault();
        saveLayout.click();
      }
    };
    options.append(columns,chooser,loadLayout,deleteLayout,nameInput,saveLayout,feedback);
    refreshLayouts();
    panel.querySelector("legend").after(bar);
    // A field change can resize the panel or move rows before mouseup.
    // Delay blur until the browser has chosen the click target.
    function editingField(event) {
      const button = event.target.closest("button");
      const field = document.activeElement;
      return button && !button.draggable && panel.contains(field) &&
        field.matches("input,textarea,select");
    }
    panel.addEventListener("mousedown", event => {
      if (event.button === 0 && editingField(event)) event.preventDefault();
    });
    panel.addEventListener("click", event => {
      if (editingField(event)) event.target.closest("button").focus({preventScroll:true});
    }, true);
    let dragged;
    for (const label of panel.querySelectorAll(":scope > label")) {
      const name = label.control.name;
      if (name.endsWith("_add")) continue;
      const title = label.firstChild.textContent.trim();
      const box = document.createElement("div");
      box.className = "custom-entry";
      const actions = document.createElement("div");
      actions.className = "field-buttons";
      const item = {box, name, index:items.length};
      items.push(item);
      const option = (text, icon, run) => {
        const button = desktopButton(icon, run);
        button.title = say(text);
        button.setAttribute("aria-label", button.title + " · " + title);
        actions.append(button);
        return button;
      };
      function move(delta) {
        const i = items.indexOf(item);
        const next = i + delta;
        if (next < 0 || next >= items.length) return;
        items.splice(i, 1);
        items.splice(next, 0, item);
        display();
        (delta < 0 && next || next === items.length - 1 ? item.up : item.down).focus();
      }
      const handle = option("Arrange fields", "⠿", () => item.width.focus());
      handle.draggable = true;
      handle.ondragstart = event => {
        dragged = item;
        event.dataTransfer.setData("text/plain", title);
        event.dataTransfer.effectAllowed = "move";
      };
      handle.ondragend = () => { dragged = null; };
      box.ondragover = event => { if (dragged) event.preventDefault(); };
      box.ondrop = event => {
        if (!dragged || dragged === item) return;
        event.preventDefault();
        const from = items.indexOf(dragged);
        const to = items.indexOf(item);
        items.splice(from, 1);
        items.splice(to, 0, dragged);
        dragged = null;
        display();
      };
      item.up = option("Move up", "↑", () => move(-1));
      item.down = option("Move down", "↓", () => move(1));
      item.position = document.createElement("input");
      item.position.type = "text";
      item.position.inputMode = "numeric";
      item.position.setAttribute("aria-label",say("Position")+" · "+title);
      item.position.onchange = () => {
        const to = Number(item.position.value)-1;
        const from = items.indexOf(item);
        item.position.value = from+1;
        if (Number.isInteger(to) && to>=0 && to<items.length && to!==from) {
          move(to-from);
          item.position.focus();
        }
      };
      item.position.onkeydown = event => {
        if (event.key==="Enter") {
          event.preventDefault();
          item.position.onchange();
        }
      };
      actions.append(say("Position"),item.position);
      function setting(text) {
        const button = option(text, say(text), () => {
          button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"));
          display();
          button.focus();
        });
        button.setAttribute("aria-pressed", "false");
        return button;
      }
      function slider(text, min, max, initial) {
        const label = document.createElement("label");
        const input = document.createElement("input");
        input.type = "range";
        input.min = min;
        input.max = max;
        input.value = initial;
        input.setAttribute("aria-label", say(text) + " · " + title);
        label.append(say(text), input);
        actions.append(label);
        input.oninput = () => applySize(item);
        input.onchange = () => { display(); input.focus(); };
        return input;
      }
      item.newRow = setting("Start new row");
      item.width = setting("Full width");
      item.span = slider("Field width", 35, 100, 100);
      if (label.control.tagName === "TEXTAREA") {
        item.grow = setting("Fit text");
        item.initialRows = label.control.rows;
        item.rows = slider("Field height", 2, 30, item.initialRows);
        label.control.addEventListener("input", () => resize(item));
      }
      box.append(actions, label);
      const extra = form.elements.namedItem(name + "_add");
      if (extra) box.append(extra.closest("label"));
    }
    function resize(item) {
      if (!item.grow) return;
      const input = item.box.querySelector("textarea");
      input.style.height = "";
      if (input.offsetWidth && item.grow.getAttribute("aria-pressed") === "true") {
        input.style.height = (input.scrollHeight + 3) + "px";
      }
    }
    function applySize(item) {
      item.box.style.setProperty("--field-width", item.span.value + "%");
      if (item.rows) item.box.querySelector("textarea").rows = Number(item.rows.value);
      resize(item);
    }
    function display() {
      // Cap the column count while keeping fields usable in a narrow dock.
      const count = Number(columns.value);
      panel.style.gridTemplateColumns = count ?
        "repeat(auto-fit,minmax(min(100%,max(15rem,calc((100% - "+(count-1)*.75+"rem)/"+count+"))),1fr))" : "";
      const preferences = items.map((item, index) => {
        panel.append(item.box);
        item.position.value = index+1;
        item.up.disabled = index === 0;
        item.down.disabled = index === items.length - 1;
        const wide = item.width.getAttribute("aria-pressed") === "true";
        const newRow = item.newRow.getAttribute("aria-pressed") === "true";
        item.newRow.disabled = wide;
        item.box.classList.toggle("wide", wide);
        item.box.classList.toggle("new-row", newRow);
        applySize(item);
        return {name:item.name,wide,newRow,span:item.span.value,rows:item.rows?.value,grow:item.grow?.getAttribute("aria-pressed") === "true"};
      });
      desktopPrefs.write(key,preferences);
      desktopPrefs.write(key+"-columns",columns.value);
      feedback.textContent = "";
      items.forEach(resize);
      return preferences;
    }
    function restore(fields, count) {
      columns.value = ["1","2","3","4"].includes(count) ? count : "";
      const config = new Map(fields.map((value,i)=>[value?.name,{...value,order:i}]));
      for (const item of items) {
        const field = config.get(item.name);
        item.width.setAttribute("aria-pressed", String(field?.wide===true));
        item.newRow.setAttribute("aria-pressed",String(field?.newRow===true));
        item.grow?.setAttribute("aria-pressed", String(field?.grow===true));
        item.span.value = field?.span ?? 100;
        if (item.rows) item.rows.value = field?.rows ?? item.initialRows;
      }
      const order = item=>config.get(item.name)?.order ?? (fields.length+item.index);
      items.sort((a,b)=>order(a)-order(b));
      display();
    }
    restore(Array.isArray(saved)?saved:[],desktopPrefs.read(key+"-columns",""));
    new MutationObserver(() => items.forEach(resize)).observe(panel, {attributeFilter:["hidden"]});
    const resizeAll = () => items.forEach(resize);
    window.addEventListener("resize", resizeAll);
    form.addEventListener("dispose",()=>window.removeEventListener("resize", resizeAll));
  }
  const rejected = form.elements.namedItem(form.dataset.invalidField || "");
  if (rejected) {
    reveal(rejected);
    rejected.setAttribute("aria-invalid", "true");
    rejected.setAttribute("aria-describedby", "movie-error");
    rejected.focus();
    rejected.addEventListener("input", () => {
      rejected.removeAttribute("aria-invalid");
      rejected.removeAttribute("aria-describedby");
    }, {once:true});
  }
  form.addEventListener("invalid", event => {
    if (event.target === form.querySelector(":invalid:not(fieldset)")) reveal(event.target);
  }, true);
  const save = form.querySelector(".editor-actions button:not([type=button])");
  save.setAttribute("aria-keyshortcuts", "Control+S Meta+S");
  const hint = document.createElement("kbd");
  hint.textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? " ⌘S" : " Ctrl+S";
  save.append(hint);
  form.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey &&
        !event.isComposing && event.key.toLowerCase() === "s") {
      event.preventDefault();
      if (!event.repeat) form.requestSubmit(save);
    }
  });
"""

EDITOR_TRAVERSAL = """
function editorTraversal(form, nav, editor, move) {
  if (!nav) return;
  form.querySelector(".editor-actions").append(nav);
  nav.addEventListener("click", event => {
    const link = event.target.closest("a[rel]");
    if (!link || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    if (!editor.dirty()) return move(link,false);
    chooseMovieDraft(form,save=>move(link,save));
  });
}

function chooseMovieDraft(form, proceed) {
  if (document.querySelector(".traversal-choice[open]")) return;
  const dialog = document.createElement("dialog");
  dialog.className = "traversal-choice";
  const title = document.createElement("h2");
  title.textContent = say("Unsaved changes");
  dialog.setAttribute("aria-label", title.textContent);
  const movie = document.createElement("p");
  movie.textContent = form.dataset.displayTitle;
  const buttons = document.createElement("div");
  for (const action of ["Save","Discard","Cancel"]) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = say(action);
    button.onclick = () => {
      dialog.close();
      if (action !== "Cancel") proceed(action === "Save");
    };
    buttons.append(button);
  }
  dialog.append(title,movie,buttons);
  dialog.onclose = () => dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
}

async function submitMovieDraft(form) {
  const values = new URLSearchParams(new FormData(form));
  form.inert = true;
  try {
    const response = await fetch(form.action,{method:"POST",
      headers:{"X-AMC-Inline":"1","X-AMC-Dock":"1"},body:values,redirect:"error"});
    if (!response.ok) {
      const doc = new DOMParser().parseFromString(await response.text(),"text/html");
      showMovieConflict(doc,()=>form.dispatchEvent(new Event("amc-recover")));
      throw Error(doc.querySelector("[role=alert]")?.textContent || say("Could not save changes"));
    }
    const result = await response.json();
    if (!result.saved) throw Error(say("Could not save changes"));
    return result;
  } finally { form.inert = false; }
}

function standaloneEditor(finder) {
  const form = finder.form;
  const editor = setupMovieForm(finder);
  const nav = document.querySelector(".editor-traversal");
  const actions = form.querySelector(".editor-actions");
  const title = document.createElement("strong");
  title.className = "editor-identity";
  title.textContent = title.title = form.dataset.displayTitle;
  actions.prepend(title);
  const back = document.querySelector("body>header:not(.catalog-header)>a");
  if (back) {
    const cancel = document.createElement("a");
    cancel.className = "editor-cancel";
    cancel.href = back.href;
    cancel.textContent = say("Cancel");
    cancel.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      if (editor.dirty() && !confirm(say("Discard unsaved changes?"))) {
        event.preventDefault();
        return;
      }
      editor.dispose();
    });
    actions.append(cancel);
  }
  editorTraversal(form,nav,editor,async (link, save) => {
    if (save && !form.reportValidity()) return;
    try {
      if (save) await submitMovieDraft(form);
      editor.dispose();
      location.assign(link.href);
    } catch (error) {
      let warning = form.querySelector(".editor-actions [role=alert]");
      if (!warning) {
        warning = document.createElement("span");
        warning.setAttribute("role","alert");
        form.querySelector(".editor-actions").append(warning);
      }
      warning.textContent = error.message;
      warning.scrollIntoView({block:"nearest"});
    }
  });
}
"""
