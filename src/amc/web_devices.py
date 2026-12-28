"""Screen profiles, private display-setting transfer and job notifications."""

DEVICE_TEXTS = (
    "Screen profiles",
    "Phone",
    "Tablet",
    "Default",
    "Larger touch controls",
    "Phone up to 650 px, tablet up to 1049 px. Applies when opening the catalog without filters.",
    "Job notifications",
    "In this tab",
    "System notifications",
    "Enable system notifications",
    "System alerts need HTTPS and browser permission. Tab alerts work on a local network.",
    "Keep the progress tab open with automatic refresh on. Alerts never include movie names.",
    "Job update available",
    "Check for updates every",
    "2 seconds",
    "5 seconds",
    "10 seconds",
    "Transfer settings",
    "Download settings",
    "Restore from file",
    "Review settings",
    "Back up appearance, layout, navigation and refresh choices. Excludes accounts, paths, searches and automation.",
    "Invalid or incompatible settings file.",
    "Restore settings",
    "Settings restored.",
    "Setting",
    "Current value",
    "New value",
    "No differences found.",
    "Settings could not be saved.",
    "Only open settings files you trust. Restoring replaces the choices shown below.",
    "Off",
    "On",
    "Theme",
    "Cancel",
    "Layout",
    "Rows",
    "Refresh automatically",
    "Picture defaults",
    "Catalog import",
    "Media folder",
    "Manual upload",
    "Scripts",
    "Movie pictures",
    "Extra pictures",
    "Maximum width in pixels",
    "Maximum height in pixels",
    "Convert to JPEG",
    "Leave dimensions blank for original size. These defaults apply to new pictures in this browser.",
)

DEVICE_SCRIPT = r"""
function prefNode(tag,text) {
  const node=document.createElement(tag);
  if (text) node.textContent=say(text);
  return node;
}
function bindDevice(field,key,fallback) {
  field.dataset.local=key;
  const value=desktopPrefs.read(key,fallback);
  if (field.type==="checkbox") field.checked=value===true;
  else {
    field.value=value;
    if (field.selectedIndex<0) field.value=fallback;
  }
  field.addEventListener("change",()=>{
    desktopPrefs.write(key,field.type==="checkbox" ? field.checked : field.value);
    if (key==="touch") document.documentElement.toggleAttribute("data-touch",field.checked);
  });
}
function devicePanel() {
  const panel=prefNode("fieldset");
  panel.className="device-options";
  panel.append(prefNode("legend","Screen profiles"),
    prefNode("small","Phone up to 650 px, tablet up to 1049 px. Applies when opening the catalog without filters."));
  for (const [device,title] of [["phone","Phone"],["tablet","Tablet"]]) {
    const row=prefNode("div");
    row.append(prefNode("strong",title));
    for (const key of ["layout","size"]) {
      const field=personalForm.elements.namedItem(key).cloneNode(true);
      field.removeAttribute("name");
      const label=prefNode("label",key==="layout" ? "Layout" : "Rows");
      field.setAttribute("aria-label",say(title)+" · "+label.textContent);
      field.prepend(new Option(say("Default"),""));
      bindDevice(field,device+"-"+key,"");
      label.append(field);
      row.append(label);
    }
    panel.append(row);
  }
  const touch=prefNode("input");
  touch.type="checkbox";
  bindDevice(touch,"touch",false);
  const label=prefNode("label","Larger touch controls");
  label.prepend(touch);
  panel.append(label);
  return panel;
}
function applyTouchPreference() {
  const enabled=desktopPrefs.read("touch",false)===true;
  document.documentElement.toggleAttribute("data-touch",enabled);
  const control=document.querySelector(".device-options input[data-local=touch]");
  if (control) control.checked=enabled;
}
window.addEventListener("storage", event => {
  if (event.key==="amc-ui-touch" || event.key===null) applyTouchPreference();
});
function applyDevice() {
  applyTouchPreference();
  const form=document.querySelector(".catalog-filters");
  if (!form || location.pathname!=="/" || resumeCatalog(form) || location.search || location.hash) return;
  const screen=matchMedia("(max-width:650px)").matches ? "phone" :
               matchMedia("(max-width:1049px)").matches ? "tablet" : "";
  if (!screen) return;
  const params=new URLSearchParams();
  for (const key of ["layout","size"]) {
    const field=form.elements.namedItem(key);
    const choice=desktopPrefs.read(screen+"-"+key,"");
    if (choice && field && field.value!==choice && [...field.options].some(o=>o.value===choice))
      params.set("screen_"+key,choice);
  }
  if (params.size) location.replace("/?"+params);
}
function jobOptions(panel) {
  const interval=prefNode("select");
  for (const [ms,title] of [["2000","2 seconds"],["5000","5 seconds"],["10000","10 seconds"]])
    interval.add(new Option(say(title),ms));
  bindDevice(interval,"interval","2000");
  const speed=prefNode("label","Check for updates every");
  speed.append(interval);
  const mode=prefNode("select");
  mode.add(new Option(say("Off"),"off"));
  mode.add(new Option(say("In this tab"),"tab"));
  const supported=window.isSecureContext && "Notification" in window;
  if (supported && Notification.permission==="granted")
    mode.add(new Option(say("System notifications"),"system"));
  bindDevice(mode,"alerts","off");
  const label=prefNode("label","Job notifications");
  label.append(mode);
  panel.append(speed,label,prefNode("small","Keep the progress tab open with automatic refresh on. Alerts never include movie names."));
  if (mode.options.length===2) {
    const hint=prefNode("small","System alerts need HTTPS and browser permission. Tab alerts work on a local network.");
    panel.append(hint);
    if (supported && Notification.permission==="default") {
      const grant=desktopButton(say("Enable system notifications"),async()=>{
        if (await Notification.requestPermission()==="granted") {
          mode.add(new Option(say("System notifications"),"system"));
          mode.value="system";
          mode.dispatchEvent(new Event("change"));
          hint.remove();
        }
        grant.remove();
      });
      panel.append(grant);
    }
  }
}
function jobAlert() {
  const mode=desktopPrefs.read("alerts","off");
  if (!["tab","system"].includes(mode)) return;
  const message=say("Job update available");
  if (mode==="system" && "Notification" in window && Notification.permission==="granted") {
    try {
      const notification=new Notification("AMC Python",{body:message});
      notification.onclick=()=>{window.focus(); notification.close();};
    } catch {
      navigator.serviceWorker?.getRegistration().then(reg=>reg?.showNotification("AMC Python",{body:message})).catch(()=>{});
    }
  }
  try {sessionStorage.setItem("amc-job-alert",String(Date.now()));} catch {}
}
function showJobAlert() {
  let when;
  try {
    when=Number(sessionStorage.getItem("amc-job-alert"));
    sessionStorage.removeItem("amc-job-alert");
  } catch {return;}
  if (!when || Date.now()-when>30000) return;
  const banner=prefNode("div","Job update available");
  banner.className="job-alert";
  banner.setAttribute("role","status");
  banner.append(desktopButton(say("Close"),()=>banner.remove()));
  document.querySelector("main")?.prepend(banner);
  const title=document.title;
  if (document.hidden) {
    document.title="● "+say("Job update available")+" · AMC Python";
    document.addEventListener("visibilitychange",()=>{document.title=title;},{once:true});
  }
}
function pictureDefaults(form) {
  const panel=prefNode("fieldset");
  panel.className="picture-defaults";
  panel.append(prefNode("legend","Picture defaults"),
    prefNode("small","Leave dimensions blank for original size. These defaults apply to new pictures in this browser."));
  for (const [source,caption] of [["upload","Manual upload"],["catalog","Catalog import"],
                                  ["media","Media folder"],["script","Scripts"]]) {
    const group=prefNode("details");
    group.append(prefNode("summary",caption));
    for (const kind of ["cover","extra"]) {
      const upload=source==="upload";
      const key=upload ? (kind==="cover" ? "movie-upload" : "extra-upload") : "picture-"+source+"-"+kind;
      const saved=desktopPrefs.read(key,{}) || {};
      const row=prefNode("div");
      const title=prefNode("strong",kind==="cover" ? "Movie pictures" : "Extra pictures");
      row.append(title);
      const fields=new Map();
      for (const [name,text] of [["max_width","Maximum width in pixels"],["max_height","Maximum height in pixels"],["jpeg","Convert to JPEG"]]) {
        const prop=upload ? (name==="jpeg" ? "convert_jpeg" : name) : kind+"_"+name;
        const label=prefNode("label",text);
        const field=prefNode("input");
        if (name==="jpeg") {
          field.type="checkbox";
          field.checked=saved[prop]===(upload ? true : "1");
          label.prepend(field);
        } else {
          field.type="number";
          field.min="1";
          field.max="20000";
          if (/^\d{1,5}$/.test(saved[prop]) && +saved[prop]>0 && +saved[prop]<=20000)
            field.value=saved[prop];
          label.append(field);
        }
        field.setAttribute("aria-label",[say(caption),title.textContent,say(text)].join(" · "));
        field.oninvalid=()=>{group.open=true;};
        fields.set(prop,field);
        row.append(label);
      }
      group.append(row);
      let dirty=false;
      row.oninput=()=>{dirty=true;};
      form.addEventListener("submit",event=>{
        if (event.submitter?.value==="reset") desktopPrefs.write(key,{});
        else if (dirty) {
          const values={};
          for (const [prop,field] of fields)
            values[prop]=field.type!=="checkbox" ? field.value : upload ? field.checked : field.checked ? "1" : "";
          desktopPrefs.write(key,values);
        }
      });
    }
    panel.append(group);
  }
  return panel;
}
"""

DEVICE_SCRIPT += r"""
function transferPanel() {
  const panel=prefNode("fieldset");
  panel.className="transfer-panel";
  const picker=prefNode("input");
  picker.type="file";
  picker.accept="application/json,.json";
  picker.hidden=true;
  const status=prefNode("small");
  status.setAttribute("role","status");
  const actions=prefNode("div");
  panel.append(prefNode("legend","Transfer settings"),
    prefNode("small","Back up appearance, layout, navigation and refresh choices. Excludes accounts, paths, searches and automation."),
    actions,status,picker);
  // Only display controls are portable. Never serialize the whole form or origin.
  function fields() {
    const result=new Map();
    for (const field of personalForm.querySelectorAll("input,select")) {
      const key=field.name;
      if (field.dataset.local && field.dataset.local!=="alerts") {
        result.set("ui."+field.dataset.local,field);
      } else if (field.type!=="hidden" && /^(layout|size|sort|desc|natural_sort|lang|column|order|widths|group|title_(articles|show|words|template)|(hide|show|group|extras)_[a-z_]+)$/.test(key)) {
        result.set(key==="column" ? "column."+field.value : key,field);
      }
    }
    return result;
  }
  function valueOf(field) {return field.type==="checkbox" ? field.checked : field.value;}
  function save() {
    const choices={theme};
    for (const [key,field] of fields()) choices[key]=valueOf(field);
    const link=prefNode("a");
    const file=JSON.stringify({format:"amc-display",version:1,choices,commands:commandSettings()},null,2);
    link.href=URL.createObjectURL(new Blob([file],{type:"application/json"}));
    link.download="amc-display.json";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }
  actions.append(desktopButton(say("Download settings"),save),desktopButton(say("Restore from file"),()=>picker.click()));
  const dialog=prefNode("dialog");
  dialog.className="settings-review";
  dialog.setAttribute("aria-label",say("Review settings"));
  document.body.append(dialog);
  function show(field,value) {
    if (typeof value==="boolean") return say(value ? "On" : "Off");
    if (!field) return say(value);
    if (field.options) return [...field.options].find(o=>o.value===value)?.text || "—";
    return value || "—";
  }
  function review(data) {
    if (data?.format!=="amc-display" || data.version!==1 || !data.choices ||
        typeof data.choices!=="object" || Array.isArray(data.choices)) throw Error();
    const available=fields();
    const changes=[];
    const table=prefNode("table");
    const header=table.createTHead().insertRow();
    for (const text of ["Setting","Current value","New value"]) header.append(prefNode("th",text));
    const body=table.createTBody();
    for (const [key,value] of Object.entries(data.choices)) {
      const field=available.get(key);
      if (key==="theme") {
        if (!themes.includes(value)) throw Error();
      } else {
        if (!field || typeof value!==typeof valueOf(field)) throw Error();
        if (typeof value==="string") {
          if (value.length>2048 || /[\x00-\x1f]/.test(value)) throw Error();
          const test=field.cloneNode(true);
          test.value=value;
          if (test.value!==value || !test.checkValidity()) throw Error();
        }
      }
      const old=field ? valueOf(field) : theme;
      if (old===value) continue;
      const label=field?.closest("label");
      const caption=field?.getAttribute("aria-label") || label?.firstChild?.textContent?.trim() ||
                    label?.textContent.trim() || say("Theme");
      const row=body.insertRow();
      for (const text of [caption,show(field,old),show(field,value)]) row.insertCell().textContent=text;
      changes.push([key,field,value]);
    }
    if (data.commands!==undefined) {
      if (!validCommands(data.commands)) throw Error();
      const old=commandSettings();
      if (JSON.stringify(old)!==JSON.stringify(data.commands)) {
        const row=body.insertRow();
        for (const value of [say("Customize commands"),JSON.stringify(old),JSON.stringify(data.commands)]) {
          const cell=row.insertCell();
          cell.style.overflowWrap="anywhere";
          cell.textContent=value;
        }
        changes.push(["ui.commands",null,data.commands]);
      }
    }
    if (!changes.length) {status.textContent=say("No differences found.");return;}
    const buttons=prefNode("div");
    const cancel=desktopButton(say("Cancel"),()=>dialog.close());
    const apply=desktopButton(say("Restore settings"),async()=>{
      apply.disabled=cancel.disabled=true;
      dialog.oncancel=event=>event.preventDefault();
      try {
        const params=new URLSearchParams(new FormData(personalForm));
        for (const key of ["after_add","card","breaks","break_text","drop"]) params.delete(key);
        if (changes.some(([key])=>key.startsWith("ui.") || key==="theme")) {
          localStorage.setItem("amc-settings-probe","1");
          localStorage.removeItem("amc-settings-probe");
        }
        const columns=new Set(params.getAll("column"));
        for (const [key,field,value] of changes) {
          if (!field?.name) continue;
          if (field.name==="column") {
            if (value) columns.add(field.value); else columns.delete(field.value);
          } else if (field.type==="checkbox") {
            if (value) params.set(key,field.value); else params.delete(key);
          } else params.set(key,value);
        }
        params.delete("column");
        for (const column of columns) params.append("column",column);
        params.set("save","restore");
        const response=await fetch("/preferences?"+params,{redirect:"error",cache:"no-store"});
        if (!response.ok || !(await response.json()).restored) throw Error();
        for (const [key,field,value] of changes) {
          if (key==="ui.commands") restoreCommands(value);
          else if (!field) chooseTheme(value);
          else if (field.dataset.local) {
            if (field.type==="checkbox") field.checked=value; else field.value=value;
            field.dispatchEvent(new Event("change",{bubbles:true}));
          }
        }
        const nav={};
        for (const key of ["keys","tint","ask","undo"]) nav[key]=valueOf(available.get("ui."+key));
        desktopPrefs.write("navigation",nav);
        location.replace("/preferences?restored=1");
      } catch {
        dialog.close();
        status.textContent=say("Settings could not be saved.");
      } finally {dialog.oncancel=null;}
    });
    buttons.append(cancel,apply);
    dialog.replaceChildren(prefNode("h2","Review settings"),
      prefNode("p","Only open settings files you trust. Restoring replaces the choices shown below."),table,buttons);
    dialog.showModal();
    cancel.focus({preventScroll:true});
    dialog.scrollTop=0;
  }
  picker.onchange=async()=>{
    const file=picker.files[0];
    picker.value="";
    if (!file) return;
    status.textContent="";
    try {
      if (file.size>65536) throw Error();
      review(JSON.parse(await file.text()));
    } catch {status.textContent=say("Invalid or incompatible settings file.");}
  };
  if (location.search==="?restored=1") {
    const message=prefNode("p","Settings restored.");
    message.setAttribute("role","status");
    personalForm.before(message);
    history.replaceState(null,"","/preferences");
  }
  return panel;
}
"""
DEVICE_CSS = """
.editor-form fieldset:is(.device-options,.picture-defaults) {grid-template-columns:1fr}
.device-options>div {display:grid;grid-template-columns:minmax(5rem,1fr) repeat(2,minmax(0,2fr));align-items:center;gap:.65rem;background:var(--soft);border:1px solid var(--line);border-radius:.5rem;padding:.75rem}
.device-options select,.picture-defaults input[type=number] {width:100%;min-width:0}
form[action="/preferences"] fieldset>small {grid-column:1/-1;color:var(--muted)}
.job-alert {display:flex;align-items:center;gap:1rem;justify-content:space-between;background:var(--tint);padding:.6rem 1rem;border-inline-start:4px solid var(--action);margin-bottom:1rem}
html[data-touch] body :is(main,header,dialog,.command-bar,.movie-popup) :is(button,select,summary,input:not([type=hidden],[type=radio],[type=checkbox])) {min-height:48px}
html[data-touch] body :is(label:has(input[type=checkbox]),.preferences-nav a,.catalog-tools a,.table-scroll td) {min-height:44px;padding-block:.65rem}
html[data-touch] body :is(.movie-strip,.catalog-pager,.command-bar,.movie-popup) button {min-width:44px}
html[data-touch] body #catalog-keyboard :is(.group-toggle,.row-actions summary,a[id^=movie-],.catalog-pager a) {min-height:44px;min-width:44px}
html[data-touch] body #catalog-keyboard .table-scroll label:has(input[form=batch-selection]) {min-width:44px;min-height:44px;justify-content:center}
html[data-touch] body #catalog-keyboard #selection-tools>label {min-height:44px!important}
html[data-touch] #catalog-menu>a {min-height:44px;align-content:center}
@media (pointer:coarse) {
  body :is(.command-bar,.movie-popup,.movie-strip,.catalog-pager) :is(button,summary),
  body #catalog-keyboard .group-toggle {min-height:44px;min-width:44px}
}
@media(max-width:600px) {
  .device-options>div {grid-template-columns:repeat(2,minmax(0,1fr))}
  .device-options strong {grid-column:1/-1}
}
.settings-review {width:min(42rem,94vw);max-width:94vw;background:var(--paper);color:var(--ink)}
.settings-review table {table-layout:fixed;width:100%;font-size:.92rem}
.settings-review :is(td,th) {overflow-wrap:anywhere;white-space:normal}
.settings-review>div,.transfer-panel>div {display:flex;gap:.6rem;flex-wrap:wrap;grid-column:1/-1}
.settings-review>div {position:sticky;bottom:0;padding-block:.75rem;background:var(--paper)}
.settings-review h2 {margin-top:0}
.picture-defaults details {border:1px solid var(--line);border-radius:.5rem;min-width:0}
.picture-defaults summary {padding:.7rem;cursor:pointer;font-weight:600;background:var(--soft)}
.picture-defaults details>div {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:end;gap:.6rem;padding:.7rem;border-top:1px solid var(--line)}
.picture-defaults details>div strong {grid-column:1/-1;color:var(--accent)}
.picture-defaults details>div label:has(input[type=checkbox]) {grid-column:1/-1}
@media(min-width:1050px) {
  .picture-defaults details>div {grid-template-columns:repeat(3,minmax(0,1fr))}
  .picture-defaults details>div label:has(input[type=checkbox]) {grid-column:auto;align-self:center}
}
"""
