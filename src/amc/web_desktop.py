"""Browser-local desktop preferences and navigation for the web catalog."""

from .web_devices import DEVICE_CSS, DEVICE_SCRIPT, DEVICE_TEXTS

DESKTOP_TEXTS = (
    *DEVICE_TEXTS,
    "Add priority",
    "Selected fields",
    "Available fields",
    "Remove all",
    "Add all fields",
    "Apply",
    "Move down",
    "No matching preferences",
    "Search preferences",
    "Accessibility",
    "Interface text size",
    "High contrast",
    "Underline links",
    "Reduce motion",
    "Changes apply immediately in this browser. System settings for contrast and motion still apply.",
    "Reset accessibility settings",
    "Show grid lines",
    "Keep menus in view",
    "Refresh automatically",
    "Elapsed time",
    "Cancelling…",
    "Automatic refresh stopped. Check progress manually or try again.",
    "Open List",
    "Save List As",
    "Could not read the file. Choose a UTF-8 text file.",
    "Previous / Next",
    "Checkbox color",
    "Confirm undo",
    "Ask for the number",
    "Undo last change",
    "Theme",
    "Automatic follows your device. Changes here apply immediately in this browser.",
    "Refresh background jobs automatically",
    "Refresh the Bugs log every 10 seconds",
    "Log refresh stopped. Choose Refresh to retry.",
    "Automatic",
    "Light",
    "Dark",
    "Quick Commands",
    "Keyboard shortcuts",
    "Close",
    "Groups",
    "Search groups",
    "Toggle sidebar",
    "Working…",
    "Cancel",
    "Pin up to nine commands. Alt+1 through Alt+9 run them in order.",
    "Move up",
    "Remove",
    "Add",
    "No matching commands",
    "Search",
)

DESKTOP_SCRIPT = (
    DEVICE_SCRIPT
    + r"""
const desktopPrefs = {
  read(key, fallback) {
    try { return JSON.parse(localStorage.getItem("amc-ui-" + key)) ?? fallback; }
    catch { return fallback; }
  },
  write(key, value) {
    try { localStorage.setItem("amc-ui-" + key, JSON.stringify(value)); }
    catch { /* Changes still work for the current page. */ }
  }
};
applyDevice();
showJobAlert();
const textScales = ["100","112.5","125","150"];
const systemContrast = matchMedia("(prefers-contrast: more)");
const systemMotion = matchMedia("(prefers-reduced-motion: reduce)");
let accessibility = desktopPrefs.read("accessibility",{});
let refreshAccessibilityPanel;
window.addEventListener("storage", event => {
  if (event.key !== "amc-ui-accessibility" && event.key !== null) return;
  accessibility = desktopPrefs.read("accessibility",{});
  applyAccessibility();
  refreshAccessibilityPanel?.();
});
function applyAccessibility() {
  const root = document.documentElement;
  root.dataset.textScale = textScales.includes(accessibility.scale) ? accessibility.scale : "100";
  root.toggleAttribute("data-high-contrast",accessibility.contrast===true || systemContrast.matches);
  root.toggleAttribute("data-reduce-motion",accessibility.motion===true || systemMotion.matches);
  root.toggleAttribute("data-underline-links",accessibility.links===true);
}
applyAccessibility();
systemContrast.addEventListener("change",applyAccessibility);
systemMotion.addEventListener("change",applyAccessibility);

function accessibilityControl() {
  const panel = document.createElement("fieldset");
  panel.className = "accessibility-setting";
  const legend = document.createElement("legend");
  legend.textContent = say("Accessibility");
  const help = document.createElement("p");
  help.textContent = say("Changes apply immediately in this browser. System settings for contrast and motion still apply.");
  const size = document.createElement("label");
  const scale = document.createElement("select");
  for (const value of textScales) scale.add(new Option(value+"%",value));
  scale.dataset.local="scale";
  size.append(say("Interface text size"),scale);
  panel.append(legend,help,size);
  const boxes = new Map();
  for (const [key,title] of [["contrast","High contrast"],["links","Underline links"],["motion","Reduce motion"]]) {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.dataset.local=key;
    label.append(box,say(title));
    panel.append(label);
    boxes.set(key,box);
  }
  function display() {
    scale.value = document.documentElement.dataset.textScale;
    for (const [key,box] of boxes) box.checked = accessibility[key]===true;
  }
  function save(values) {
    accessibility = values;
    desktopPrefs.write("accessibility",values);
    applyAccessibility();
    display();
  }
  panel.onchange = () => {
    const values = {scale:scale.value};
    for (const [key,box] of boxes) values[key] = box.checked;
    save(values);
  };
  panel.append(desktopButton(say("Reset accessibility settings"),() => save({})));
  document.addEventListener("submit",event => {
    if (event.target===panel.closest("form") && event.submitter?.value==="reset") save({});
  });
  refreshAccessibilityPanel = display;
  display();
  return panel;
}
const colorMode = matchMedia("(prefers-color-scheme: dark)");
const themes = ["Automatic", "Light", "Dark"];
let theme;
function readTheme() {
  const saved = desktopPrefs.read("theme", "Automatic");
  theme = themes.includes(saved) ? saved : "Automatic";
  paintTheme();
}
function chooseTheme(key) {
  theme = key;
  desktopPrefs.write("theme", key);
  paintTheme();
}
function paintTheme() {
  const dark = theme === "Dark" || (theme === "Automatic" && colorMode.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  for (const select of document.querySelectorAll(".theme-setting select")) select.value = theme;
  for (const button of document.querySelectorAll(".theme-options button"))
    button.setAttribute("aria-pressed", String(button.dataset.mode === theme));
}
readTheme();
window.addEventListener("storage", event => {
  if (event.key === "amc-ui-theme" || event.key === null) readTheme();
});
colorMode.addEventListener("change", paintTheme);
function themeControl() {
  const label = document.createElement("label");
  label.className = "theme-setting";
  const select = document.createElement("select");
  for (const key of themes) select.add(new Option(say(key), key));
  select.value = theme;
  select.onchange = () => chooseTheme(select.value);
  label.append(say("Theme") + " ", select);
  return label;
}
const template = document.querySelector("input[name=title_template]");
if (template) {
  const selector = document.querySelector("#insert-title-field");
  selector.hidden = false;
  selector.onchange = () => {
    if (!selector.value) return;
    template.setRangeText("[" + selector.value + "]",template.selectionStart,template.selectionEnd,"end");
    template.form.elements.title_show.value = "template";
    template.dispatchEvent(new Event("input",{bubbles:true}));
    selector.selectedIndex = 0;
    template.focus();
  };
}
for (const area of document.querySelectorAll("textarea[name=rules],form[action='/manage/lists'] textarea[name=values]")) {
  const bar = document.createElement("div");
  bar.className = "text-files";
  const picker = document.createElement("input");
  picker.type = "file";
  picker.accept = ".txt,text/plain";
  picker.hidden = true;
  picker.onchange = async () => {
    const file = picker.files[0];
    if (!file) return;
    picker.value = "";
    try {
      if (file.size > 1048576) throw new Error();
      const text = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
      if (text.includes("\0")) throw new Error();
      area.focus();
      area.setRangeText(text,0,area.value.length,"end");
      area.dispatchEvent(new Event("input",{bubbles:true}));
    } catch { alert(say("Could not read the file. Choose a UTF-8 text file.")); }
  };
  const save = desktopButton(say("Save List As"), () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([area.value],{type:"text/plain;charset=utf-8"}));
    link.download = area.name === "rules" ? "replacements.txt" : "values.txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),30000);
  });
  bar.append(desktopButton(say("Open List"), () => picker.click()),save,picker);
  area.closest("label").before(bar);
}
const personalForm = document.querySelector("form[action='/preferences']");
function appearancePanel() {
  const panel = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = say("Theme");
  const options = document.createElement("div");
  options.className = "theme-options";
  for (const key of themes) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.mode = key;
    button.textContent = say(key);
    button.onclick = () => chooseTheme(key);
    options.append(button);
  }
  const hint = document.createElement("small");
  hint.textContent = say("Automatic follows your device. Changes here apply immediately in this browser.");
  panel.append(legend, options, hint);
  return panel;
}
function refreshPanel() {
  const panel = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = say("Refresh automatically");
  panel.append(legend);
  for (const [key,caption] of [["poll","Refresh background jobs automatically"],
                              ["log-refresh","Refresh the Bugs log every 10 seconds"]]) {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.dataset.local=key;
    box.checked = desktopPrefs.read(key,key === "poll") === true;
    box.onchange = () => desktopPrefs.write(key,box.checked);
    label.append(box," ",say(caption));
    panel.append(label);
  }
  jobOptions(panel);
  return panel;
}

// Keep native summary and button semantics, including Tab and Enter.
function navigateMenuItems(event, container) {
  if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey ||
      event.metaKey || event.shiftKey || !["ArrowDown","ArrowUp","Home","End"].includes(event.key)) return;
  const items = [...container.querySelectorAll("button:enabled,a[href]")].filter(
    item => !item.closest("[hidden]"));
  if (!items.length) return;
  event.preventDefault();
  if (container.tagName === "DETAILS") container.open = true;
  const at = items.indexOf(event.target);
  const next = event.key === "Home" ? 0 : event.key === "End" ? items.length-1 :
    event.key === "ArrowDown" ? at+1 : at < 0 ? -1 : at-1;
  items[(next+items.length)%items.length].focus();
}

const headerMenus = [...document.querySelectorAll("#catalog-menu > details")];
for (const dropdown of headerMenus) {
  dropdown.addEventListener("toggle", () => {
    if (dropdown.open) for (const other of headerMenus) if (other !== dropdown) other.open = false;
  });
  dropdown.addEventListener("keydown", event => {
    navigateMenuItems(event,dropdown);
    if (event.key === "Escape" && dropdown.open) {
      event.stopPropagation();
      dropdown.open = false;
      dropdown.querySelector("summary").focus();
    }
  });
}
document.addEventListener("click", event => {
  for (const menu of headerMenus) if (!menu.contains(event.target)) menu.open = false;
});
const navigationIcons={
  "/statistics":"M3 4v16h18 M8 16v-4m5 4V6m5 10V9",
  "/reports":"M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6zM17 11h1",
  "/loans":"M3 7h17l-4-4M21 17H4l4 4",
  "/loan-history":"M4 5v5h5M4 10a8.5 8.5 0 1 1 1 7M12 7v5l4 2",
  "/preferences":"M3 6h6m4 0h8M3 12h12m4 0h2M3 18h3m4 0h11 M9 4h4v4H9zM15 10h4v4h-4zM6 16h4v4H6z",
  "/bugs":"M7 8h10v8a5 5 0 0 1-10 0zM9 8V5h6v3M4 6l3 4m10 0 3-4M3 13h4m10 0h4M7 17l-3 3m13-3 3 3M12 12v8",
  "/help":"M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0 M9 9a3 3 0 1 1 5 2l-2 2v1M12 17v.1",
  "/manage":"M3 5h7l2 3h9v12H3z M3 11h18"
};
for (const link of document.querySelectorAll("#catalog-menu > a")) {
  if(Object.hasOwn(navigationIcons,link.pathname)) prependIcon(link,navigationIcons[link.pathname]);
  if(link.pathname==="/manage" && location.pathname.startsWith("/manage/")) link.setAttribute("aria-current","location");
  if (link.pathname === location.pathname && link.pathname !== "/") link.setAttribute("aria-current","page");
}
const servers = document.querySelector(".catalog-servers div");
if (servers) {
  const links = [...servers.querySelectorAll("a")];
  const saved = desktopPrefs.read("servers", []);
  const recent = Array.isArray(saved) ? saved.filter(url => links.some(link => link.href === url)) : [];
  for (const url of [...recent].reverse()) servers.prepend(links.find(link => link.href === url));
  for (const link of links) link.addEventListener("click", () => {
    desktopPrefs.write("servers", [link.href, ...recent.filter(url => url !== link.href)].slice(0,10));
  });
}
const autoPreview = document.querySelector("form[data-auto-preview]");
if (autoPreview) {
  autoPreview.removeAttribute("data-auto-preview");
  autoPreview.requestSubmit();
}
const navigation = desktopPrefs.read("navigation", {}) || {};
const navigationKeys = ["arrows", "pages", "jk"];
const movement = [["ArrowUp","ArrowDown"], ["PageUp","PageDown"], ["k","j"]][
  Math.max(0, navigationKeys.indexOf(navigation.keys))
];
if (navigation.tint) document.documentElement.style.setProperty("--check-color", navigation.tint);
if (personalForm) {
  const panel = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = say("Keyboard shortcuts");
  panel.append(legend);
  const control = (key, input) => {
    const label = document.createElement("label");
    label.append(say(key), input);
    panel.append(label);
  };
  const keys = document.createElement("select");
  ["↑ / ↓", "Page Up / Page Down", "K / J"].forEach((label,i) => keys.add(new Option(label,navigationKeys[i])));
  keys.value = navigationKeys.includes(navigation.keys) ? navigation.keys : "arrows";
  control("Previous / Next", keys);
  const tint = document.createElement("input");
  tint.type = "color";
  tint.value = navigation.tint || "#08766d";
  control("Checkbox color", tint);
  function option(label, value) {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = !!value;
    control(label, box);
    return box;
  }
  const ask = option("Ask for the number", navigation.ask);
  const undo = option("Confirm undo", navigation.undo);
  for (const [key,input] of Object.entries({keys,tint,ask,undo})) input.dataset.local=key;
  personalForm.querySelector("fieldset").after(devicePanel(),panel,refreshPanel(),transferPanel());
  if (personalForm.elements.after_add)
    personalForm.elements.drop.closest("fieldset").after(pictureDefaults(personalForm));
  personalForm.prepend(appearancePanel(),accessibilityControl());
  paintTheme();
  const menu = document.createElement("nav");
  menu.className = "preferences-nav";
  for (const [i, section] of [...personalForm.querySelectorAll(":scope > fieldset")].entries()) {
    section.id = "preference-" + i;
    section.tabIndex = -1;
    const link = document.createElement("a");
    link.href = "#" + section.id;
    link.textContent = section.querySelector("legend").textContent;
    menu.append(link);
  }
  const search = document.createElement("input");
  search.type = "search";
  search.placeholder = say("Search preferences");
  search.setAttribute("aria-label", search.placeholder);
  const sections = [...personalForm.querySelectorAll(":scope > fieldset")];
  const noMatches = document.createElement("p");
  noMatches.textContent = say("No matching preferences");
  noMatches.hidden = true;
  search.oninput = () => {
    const term = search.value.trim().toLocaleLowerCase();
    sections.forEach((section,i) => {
      section.hidden = !section.textContent.toLocaleLowerCase().includes(term);
      menu.children[i].hidden = section.hidden;
    });
    noMatches.hidden = sections.some(section => !section.hidden);
  };
  search.onkeydown = event => {
    if (event.key === "Enter" || event.key === "ArrowDown") {
      event.preventDefault();
      menu.querySelector("a:not([hidden])")?.focus();
    }
    if (event.key === "Escape") { search.value = ""; search.oninput(); highlight(); }
  };
  // Keep the focus in the index while browsing, so repeated initials
  // cycle through matching translated captions even after filtering.
  menu.addEventListener("keydown", event => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;
    const visible = [...menu.children].filter(link => !link.hidden);
    const i = visible.indexOf(event.target);
    if (i < 0) return;
    let next;
    if (event.key === "Home") next = visible[0];
    else if (event.key === "End") next = visible.at(-1);
    else if (["ArrowDown","ArrowRight"].includes(event.key)) next = visible[(i+1)%visible.length];
    else if (["ArrowUp","ArrowLeft"].includes(event.key)) next = visible.at(i-1);
    else if (event.key.length === 1 && event.key.trim()) {
      next = [...visible.slice(i+1),...visible.slice(0,i+1)].find(link =>
        link.textContent.trim().toLocaleLowerCase().startsWith(event.key.toLocaleLowerCase()));
    }
    if (!next) return;
    event.preventDefault();
    next.focus();
    if (wide.matches) document.getElementById(next.hash.slice(1)).scrollIntoView({block:"start"});
  });
  const help = document.querySelector("main .page-help");
  if (help) document.addEventListener("keydown", event => {
    if (event.key !== "F1" || event.ctrlKey || event.altKey || event.metaKey ||
        document.querySelector("dialog[open]")) return;
    event.preventDefault();
    help.open = true;
    help.querySelector("summary").focus();
  });
  const pane = document.createElement("aside");
  pane.className = "preference-index";
  pane.style.setProperty("--sections",personalForm.children.length);
  pane.append(search,menu,noMatches);
  personalForm.prepend(pane);
  // Keep the original submit buttons in the form. On wide screens the
  // index has room for them without floating over the settings being edited.
  const actions = personalForm.querySelector(".preference-actions");
  const wide = matchMedia("(min-width:950px)");
  function placeActions() {
    (wide.matches ? pane : personalForm).append(actions);
  }
  wide.addEventListener("change",placeActions);
  placeActions();
  function highlight() {
    const current = sections.filter(section => !section.hidden && section.getBoundingClientRect().top <= 90).at(-1)
      || sections.find(section => !section.hidden);
    for (const link of menu.children) {
      if (current && link.hash === "#"+current.id) link.setAttribute("aria-current","location");
      else link.removeAttribute("aria-current");
    }
  }
  search.addEventListener("input",highlight);
  window.addEventListener("scroll",highlight,{passive:true});
  highlight();
  personalForm.addEventListener("invalid", () => {
    search.value = "";
    search.oninput();
  },true);
  const custom = personalForm.elements.break_text;
  if (custom) {
    custom.maxLength = 64;
    const mode = personalForm.elements.breaks;
    const update = () => {
      custom.closest("label").hidden = mode.value !== "custom";
      custom.required = mode.value === "custom";
    };
    mode.addEventListener("change", update);
    update();
  }
  personalForm.onsubmit = event => {
    if (event.submitter?.value === "reset") {
      for (const key of ["phone-layout","phone-size","tablet-layout","tablet-size","touch","interval","alerts"])
        desktopPrefs.write(key,null);
      chooseTheme("Automatic");
      desktopPrefs.write("poll",true);
      desktopPrefs.write("log-refresh",false);
    }
    desktopPrefs.write("navigation", event.submitter?.value === "reset" ? {} :
      {keys:keys.value, tint:tint.value, ask:ask.checked, undo:undo.checked});
  };
}
if (navigation.ask && location.pathname === "/edit/new" && !document.querySelector("#movie-error")) {
  document.querySelector("input[name=number]")?.focus();
}
if (navigation.undo) {
  document.addEventListener("submit", event => {
    if (event.target.matches("form[action='/manage/undo']") &&
        !confirm(say("Undo last change") + "?")) event.preventDefault();
  });
}

function chooseSortFields(form, pairs, limit, all) {
  const names=new Map([...pairs[0][0].options].filter(o=>o.value).map(o=>[o.value,o.text]));
  const keys=new Map();
  for (const [select,check] of pairs) {
    if (select.value && !keys.has(select.value)) keys.set(select.value,check.checked);
  }
  const dialog=document.createElement("dialog");
  dialog.className="sort-picker";
  dialog.setAttribute("aria-label",say("Sort by Several Fields…"));
  const heading=document.createElement("h2");
  heading.textContent=dialog.getAttribute("aria-label");
  dialog.append(heading);
  const fields=document.createElement("div");
  fields.className="sort-lists";
  dialog.append(fields);
  function list(title) {
    const label=document.createElement("label");
    const box=document.createElement("select");
    box.size=10;
    label.append(say(title),box);
    fields.append(label);
    return box;
  }
  const available=list("Available fields");
  const actions=document.createElement("div");
  fields.append(actions);
  const selected=list("Selected fields");
  function button(label,fn) {
    const b=desktopButton(say(label),fn);
    actions.append(b);
    return b;
  }
  function move(delta) {
    const order=[...keys], i=selected.selectedIndex;
    const [item]=order.splice(i,1);
    order.splice(i+delta,0,item);
    keys.clear();
    for (const [name,desc] of order) keys.set(name,desc);
    paint(item[0]);
  }
  const add=button("Add",()=>{
    const name=available.value;
    keys.set(name,false);
    paint(name);
  });
  const remove=button("Remove",()=>{
    const name=selected.value;
    keys.delete(name);
    paint();
    available.value=name;
  });
  function addAll() {
    // Movie numbers are unique, so keep them as the final tie breaker.
    const direction=keys.get("number") || false;
    keys.delete("number");
    for (const name of names.keys()) {
      if (name!=="number" && !keys.has(name)) keys.set(name,false);
    }
    if (names.has("number")) keys.set("number",direction);
  }
  const include=button("Add all fields",()=>{addAll();paint();});
  const clear=button("Remove all",()=>{keys.clear();paint();});
  const up=button("Move up",()=>move(-1));
  const down=button("Move down",()=>move(1));
  const label=document.createElement("label");
  const desc=document.createElement("input");
  desc.type="checkbox";
  label.append(desc," ",say("Descending"));
  desc.onchange=()=>{keys.set(selected.value,desc.checked);paint(selected.value);};
  dialog.append(label);
  function update() {
    up.disabled=selected.selectedIndex<=0;
    down.disabled=selected.selectedIndex<0 || selected.selectedIndex===keys.size-1;
    desc.disabled=remove.disabled=clear.disabled=!keys.size;
    desc.checked=keys.get(selected.value)||false;
    include.disabled=names.size>limit || !available.options.length;
    add.disabled=!available.options.length || keys.size>=limit;
  }
  function paint(value=selected.value) {
    const index=available.selectedIndex;
    available.replaceChildren();
    selected.replaceChildren();
    for (const [name,text] of names) if (!keys.has(name)) available.add(new Option(text,name));
    for (const [name,reverse] of keys) selected.add(new Option(names.get(name)+(reverse?" ↓":" ↑"),name));
    if (keys.has(value)) selected.value=value;
    else if (keys.size) selected.selectedIndex=0;
    if (available.options.length) available.selectedIndex=Math.max(0,Math.min(index,available.options.length-1));
    update();
  }
  available.ondblclick=()=>add.click();
  selected.ondblclick=()=>remove.click();
  selected.onchange=update;
  const footer=document.createElement("div");
  footer.className="sort-actions";
  footer.append(desktopButton(say("Cancel"),()=>dialog.close()),desktopButton(say("Apply"),()=>{
    form.restoreSort([...keys]);
    form.elements.sort.dispatchEvent(new Event("change",{bubbles:true}));
    dialog.close();
  }));
  dialog.append(footer);
  if (all && names.size<=limit) addAll();
  dialog.onclose=()=>dialog.remove();
  document.body.append(dialog);
  paint();
  dialog.showModal();
  available.focus();
}

function desktopButton(label, run) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.onclick = run;
  return button;
}

function setupNavigation(bar, add) {
  const tools = document.querySelector(".catalog-workspace .catalog-tools");
  const workspace = document.querySelector(".catalog-workspace");
  const form = workspace.querySelector(".catalog-filters");
  const group = form.elements.namedItem("group_value");
  if (tools) {
    const drawer = document.getElementById("tools-toggle");
    const toggle = desktopButton("", () => {
      if (!drawer.hidden) drawer.click();
      else document.querySelector(".workspace-options input[data-setting=tools]").click();
    });
    toggle.className = "side-toggle";
    prependIcon(toggle,"M3 5h18M3 12h18M3 19h18");
    toggle.title = say("Toggle sidebar");
    toggle.setAttribute("aria-label", toggle.title);
    toggle.setAttribute("aria-controls", tools.id);
    // The tablet drawer has transient state independent of the desktop preference.
    const reflect = () => toggle.setAttribute("aria-expanded",
      String(drawer.hidden ? !workspace.classList.contains("tools-off") : !tools.hidden));
    const observer = new MutationObserver(reflect);
    observer.observe(workspace, {attributes:true, attributeFilter:["class"]});
    for (const element of [tools,drawer]) observer.observe(element, {attributeFilter:["hidden"]});
    reflect();
    bar.prepend(toggle);
    for (const heading of tools.querySelectorAll("section h2")) {
      const section = heading.parentElement;
      const button = desktopButton(heading.textContent, () => {
        button.setAttribute("aria-expanded", String(!section.classList.toggle("folded")));
      });
      button.setAttribute("aria-expanded", "true");
      heading.replaceChildren(button);
    }
  }
  if (!group || !group.options.length) return;
  const panel = document.createElement("details");
  panel.className = "group-browser";
  panel.open = true;
  const heading = document.createElement("summary");
  heading.textContent = say("Groups") + " · " + form.elements.group.selectedOptions[0].text;
  const find = document.createElement("input");
  find.type = "search";
  find.placeholder = say("Search groups");
  find.setAttribute("aria-label", find.placeholder);
  const list = document.createElement("div");
  const names = [...group.options].map(option => option.text);
  // Render in chunks even for catalogs with thousands of distinct values.
  let indices, offset;
  function showNext() {
    const end = Math.min(indices.length, offset + 60);
    for (; offset < end; offset++) {
      const index = indices[offset];
      const button = desktopButton(names[index], () => {
        group.selectedIndex = index;
        form.requestSubmit();
      });
      if (index === group.selectedIndex) button.setAttribute("aria-current", "true");
      list.append(button);
    }
  }
  function filter() {
    const term = find.value.trim().toLocaleLowerCase();
    indices = [];
    names.forEach((name, i) => {
      if (name.toLocaleLowerCase().includes(term)) indices.push(i);
    });
    offset = 0;
    list.replaceChildren();
    showNext();
    if (!indices.length) list.textContent = "—";
  }
  find.oninput = filter;
  list.onscroll = () => {
    if (list.scrollTop + list.clientHeight >= list.scrollHeight - 80) showNext();
  };
  list.onfocusin = event => {
    if (event.target === list.lastElementChild) showNext();
  };
  filter();
  panel.append(heading, find, list);
  if (tools) tools.prepend(panel);
  else form.after(panel);
  add("View", say("Groups"), () => {
    if (tools && !tools.getClientRects().length) bar.querySelector(".side-toggle").click();
    panel.open = true;
    find.focus();
  });
}

function setupQuickCommands(bar, commands) {
  const key = "pins";
  const saved = desktopPrefs.read(key, []);
  const ids = Array.isArray(saved) ? [...new Set(saved.filter(id => typeof id === "string").map(stableCommand))].slice(0,9) : [];
  const available = new Map(commands.map(item => [item.id, item]));
  const dialog = document.createElement("dialog");
  dialog.className = "quick-options";
  dialog.setAttribute("aria-label", say("Quick Commands"));
  const heading = document.createElement("h2");
  heading.textContent = say("Quick Commands");
  const hint = document.createElement("p");
  hint.textContent = say("Pin up to nine commands. Alt+1 through Alt+9 run them in order.");
  const list = document.createElement("ol");
  const picker = document.createElement("select");
  picker.setAttribute("aria-label", say("Quick Commands"));
  const strip = document.createElement("div");
  strip.className = "quick-strip";
  bar.after(strip);
  function update() {
    desktopPrefs.write(key, ids);
    render();
  }
  const insert = desktopButton(say("Add"), () => {
    if (ids.length >= 9 || !available.has(picker.value) || ids.includes(picker.value)) return;
    ids.push(picker.value);
    update();
    picker.focus();
  });
  function render() {
    strip.replaceChildren();
    picker.replaceChildren();
    list.replaceChildren();
    for (const [id, item] of available) {
      if (!ids.includes(id)) picker.add(new Option(say(item.group) + " · " + item.title, id));
    }
    insert.disabled = !picker.length || ids.length >= 9;
    ids.forEach((id, index) => {
      const item = available.get(id);
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.textContent = item ? item.title : "—";
      const move = desktopButton("↑", () => {
        ids.splice(index-1, 0, ...ids.splice(index, 1));
        update();
        list.children[index-1].lastElementChild.focus();
      });
      move.disabled = !index;
      move.setAttribute("aria-label", say("Move up") + " " + name.textContent);
      const remove = desktopButton("×", () => {
        ids.splice(index, 1);
        update();
        picker.focus();
      });
      remove.setAttribute("aria-label", say("Remove") + " " + name.textContent);
      li.append(name, move, remove);
      list.append(li);
      if (!item) return;
      const button = desktopButton(item.title, item.run);
      const shortcut = "Alt+" + (index + 1);
      button.title = shortcut;
      button.setAttribute("aria-keyshortcuts", shortcut);
      const number = document.createElement("kbd");
      number.textContent = index + 1;
      button.prepend(number);
      strip.append(button);
    });
  }
  render();
  dialog.append(heading, hint, list, picker, insert, desktopButton(say("Close"), () => dialog.close()));
  document.body.append(dialog);
  function open() {
    dialog.showModal();
    picker.focus();
  }
  bar.append(desktopButton(say("Quick Commands"), open));
  document.addEventListener("keydown", event => {
    if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat ||
        document.querySelector("dialog[open]") || event.target.closest("input,textarea,select,[contenteditable]")) return;
    const match = /^Digit([1-9])$/.exec(event.code);
    const command = match && available.get(ids[Number(match[1])-1]);
    if (command) {
      event.preventDefault();
      command.run();
    }
  });
  return open;
}

const jobStatus = document.querySelector(".job-status");
if (jobStatus) {
  const meter = jobStatus.querySelector("progress");
  const processed = jobStatus.querySelector("#processed");
  processed.setAttribute("role","status");
  const percent = document.createElement("strong");
  percent.setAttribute("aria-hidden","true");
  percent.className = "job-percent";
  processed.after(percent);
  function paintProgress() {
    percent.hidden = meter.position < 0;
    percent.textContent = Math.floor(meter.value * 100 / meter.max) + "%";
  }
  paintProgress();
  const elapsed = jobStatus.querySelector("time[data-elapsed]");
  if (elapsed) {
    const start = performance.now() - Number(elapsed.dataset.elapsed)*1000;
    const label = document.createElement("span");
    elapsed.replaceWith(label);
    label.append(say("Elapsed time")," ",elapsed);
    setInterval(() => { elapsed.textContent = Math.floor((performance.now()-start)/1000) + " s"; },1000);
  }
  const poll = document.querySelector("form[data-poll]");
  let timer, request;
  function stopPolling() {
    clearTimeout(timer);
    request?.abort();
  }
  document.addEventListener("submit",event => {
    if (event.defaultPrevented) return;
    stopPolling();
    if (event.submitter?.name==="cancel" || event.target.querySelector("input[name=cancel]")) {
      processed.textContent = say("Cancelling…");
      jobStatus.classList.add("cancelling");
    }
  });
  if (poll) {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = desktopPrefs.read("poll",true) === true;
    const label = document.createElement("label");
    label.className = "job-refresh";
    label.append(box," ",say("Refresh automatically"));
    const error = document.createElement("p");
    error.className = "warning";
    error.setAttribute("role","alert");
    error.hidden = true;
    poll.before(label,error);
    // Only navigate when the server has a result or needs a script answer.
    async function refresh() {
      if (jobStatus.dataset.ready==="1") {
        poll.requestSubmit();
        return;
      }
      const current = new AbortController();
      request = current;
      const timeout = setTimeout(() => current.abort("timeout"),15000);
      const body = new URLSearchParams(new FormData(poll));
      body.set("status_only","1");
      try {
        const response = await fetch(poll.action,{method:"POST",body,redirect:"error",signal:current.signal});
        if (!response.ok) throw Error();
        const doc = new DOMParser().parseFromString(await response.text(),"text/html");
        if (current.signal.aborted) return;
        const next = doc.querySelector(".job-status");
        if (next.dataset.ready==="1") {
          jobAlert();
          poll.requestSubmit();
          return;
        }
        const text = next.querySelector("#processed").textContent;
        if (text!==processed.textContent) processed.textContent = text;
        const updated = next.querySelector("progress");
        jobStatus.dataset.done = next.dataset.done;
        jobStatus.dataset.total = next.dataset.total;
        meter.max = updated.max;
        if (updated.position<0) meter.removeAttribute("value");
        else meter.value = updated.value;
        paintProgress();
        jobStatus.querySelector("bdi").textContent = next.querySelector("bdi").textContent;
        schedule();
      } catch {
        if (current.signal.aborted && current.signal.reason!=="timeout") return;
        box.checked = false;
        error.hidden = false;
        error.textContent = say("Automatic refresh stopped. Check progress manually or try again.");
      } finally {
        clearTimeout(timeout);
      }
    }
    function schedule() {
      clearTimeout(timer);
      const notify = ["system","tab"].includes(desktopPrefs.read("alerts","off"));
      const ms = Number(desktopPrefs.read("interval","2000"));
      if (box.checked && (!document.hidden || notify))
        timer = setTimeout(refresh,[5000,10000].includes(ms) ? ms : 2000);
    }
    box.onchange = () => {
      desktopPrefs.write("poll",box.checked);
      stopPolling();
      error.hidden = true;
      schedule();
    };
    document.addEventListener("visibilitychange",() => { stopPolling(); schedule(); });
    window.addEventListener("pagehide",stopPolling);
    window.addEventListener("pageshow",schedule);
    schedule();
  }
}
// Give slow server operations feedback without disabling the submitted button.
let workingTimer;
const working = document.createElement("div");
working.className = "working";
working.hidden = true;
working.setAttribute("role", "status");
working.textContent = say("Working…");
const cancelLoading = desktopButton(say("Cancel"), () => { window.stop(); stopWorking(); });
const elapsed = document.createElement("span");
working.append(elapsed,cancelLoading);
let clock;
document.body.append(working);
function stopWorking() { clearTimeout(workingTimer); clearInterval(clock); working.hidden = true; }
window.addEventListener("pageshow", stopWorking);
document.addEventListener("submit", event => {
  if (event.defaultPrevented || event.target.target === "_blank") return;
  const readOnly = (event.submitter?.getAttribute("formmethod") || event.target.method) === "get";
  stopWorking();
  workingTimer = setTimeout(() => {
    if (event.defaultPrevented) return;
    cancelLoading.hidden = !readOnly;
    working.hidden = false;
    const started = Date.now();
    elapsed.textContent = "";
    clock = setInterval(() => {
      elapsed.textContent = " · " + Math.floor((Date.now()-started)/1000) + " s";
    },1000);
    // Browser downloads may leave the current document open.
    if (!readOnly || event.target.action.includes("/print")) workingTimer = setTimeout(stopWorking, 30000);
  }, 400);
});
"""
)

DESKTOP_CSS = (
    DEVICE_CSS
    + """
dialog.sort-picker {background:var(--paper);color:var(--ink);border:1px solid var(--line);border-radius:.5rem;
 width:min(42rem,92vw);max-height:90dvh;padding:1rem;box-sizing:border-box;overflow:auto}
.sort-picker::backdrop {background:#14203666}
.sort-picker h2 {margin-top:0;font-size:1.12rem}
.sort-lists {display:grid;grid-template-columns:1fr auto 1fr;gap:.65rem;align-items:center;margin-bottom:.6rem}
.sort-lists label,.sort-lists>div {display:grid;min-width:0;gap:.25rem}
.sort-lists select {width:100%;min-width:0;height:18rem;max-height:45dvh}
.sort-picker button {padding:.4rem .65rem}
.sort-picker button:disabled {opacity:.55}
.sort-actions {display:flex;justify-content:end;gap:.5rem}
@media(max-width:620px){
 .sort-lists {grid-template-columns:1fr 1fr;gap:.35rem}
 .sort-lists>div {grid-row:2;grid-column:1/-1;grid-template-columns:1fr 1fr}
 .sort-lists select {height:28dvh}
 .sort-picker button {min-height:40px}
}
main:has(.job-status) .job-status {display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:baseline;gap:.45rem .8rem;border-top:3px solid var(--action)}
.job-status :is(progress,div) {grid-column:1/-1}
.job-percent {color:var(--action);font-size:1.2rem;font-variant-numeric:tabular-nums}
.job-status.cancelling progress {opacity:.55}
.job-refresh {display:inline-flex;align-items:center;gap:.4rem;min-height:44px;cursor:pointer}
.job-refresh input {accent-color:var(--action);width:1.1rem;height:1.1rem}
.job-status div span {font-size:.85rem;white-space:nowrap;margin-inline-start:auto}
.job-status div {display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:1rem;color:var(--muted);font-size:.92rem;margin-top:.4rem}
.job-status bdi {overflow-wrap:anywhere;min-width:0}
.job-status time {white-space:nowrap;font-variant-numeric:tabular-nums}
.scan-controls {display:flex;gap:.65rem;flex-wrap:wrap;align-items:stretch}
main .scan-controls button {margin:0;min-height:44px}
main:has(.job-status) form[action$="/progress"] button {min-height:44px}
@media(max-width:500px){
  .scan-controls button,main:has(.job-status) form[action$="/progress"] button:only-of-type {flex:1 1 100%}
  .job-status div {row-gap:.3rem}
}
.scan-controls button[name=cancel] {background:var(--paper);color:var(--accent);border:1px solid var(--line)}
.movie-popup {max-height:85vh;overflow:auto;max-width:95vw}
.movie-popup button:focus-visible {outline:2px solid var(--action);outline-offset:-2px}
body .catalog-workspace .catalog-pager {display:flex;align-items:center;justify-content:center;gap:.5rem;margin:.5rem 0 0;padding:.4rem .7rem;border:1px solid var(--line);border-radius:.4rem;background:var(--paper);font-size:.9rem;font-variant-numeric:tabular-nums;color:var(--muted)}
.catalog-pager form {display:flex;flex-wrap:nowrap;gap:.3rem;align-items:center;margin:0}
.catalog-pager input {width:5.5rem;min-width:0;font:inherit;padding:.35rem}
.catalog-pager button {background:var(--soft);border:1px solid var(--line);color:var(--accent);padding:.26rem .55rem}
.catalog-pager button:disabled {opacity:.5}
.catalog-pager .current-record {flex:1;min-width:0;text-overflow:ellipsis;overflow:hidden;white-space:nowrap;color:var(--ink)}
.status-off .current-record {display:none}
@media(min-width:851px) {
  .catalog-workspace.icons-only .movie-strip button:has(svg) {font-size:0;padding:.45rem .6rem}
  .catalog-workspace.icons-only .movie-strip button svg {width:1.15rem;height:1.15rem;margin:0}
  .catalog-workspace.movie-off .movie-strip .movie-tool {display:none}
}
@media(min-width:1050px) and (min-height:580px) {
  .catalog-workspace:not(.status-off) .catalog-pager {box-shadow:0 -3px 8px #1122440d}
  .catalog-workspace:not(.status-off) :is(tr,article.card,a[id^=movie-]) {scroll-margin-bottom:4rem}
  body.pinned-menu .catalog-workspace .catalog-tools {top:4rem;max-height:calc(100vh - 4.5rem)}
}
@media(max-width:850px) {
  .catalog-pager .current-record {display:none}
  .catalog-pager button {min-width:44px;min-height:44px}
}

.catalog-servers {position:relative}
.catalog-servers summary {cursor:pointer}
.catalog-servers div {position:absolute;right:0;display:grid;z-index:20;background:#193749;border-radius:.4rem;padding:.5rem;min-width:12rem}
.job-status {border:1px solid var(--line);border-radius:.5rem;padding:1rem;background:var(--paper);margin:1rem auto}
.job-status p {margin:0 0 .45rem;font-weight:600}
.job-status progress {width:100%;accent-color:var(--action);height:1.2rem}
main:has(.job-status) form {margin-block:.65rem}
.discard-preview button,form:has(input[name=cancel]) button {background:var(--paper);color:var(--accent);border:1px solid var(--line)}
#sort-priorities .sort-priority {align-items:center;background:var(--soft);border:1px solid var(--line);border-radius:.4rem;padding:.45rem;margin:.35rem 0;gap:.45rem}
#sort-priorities .sort-priority label:first-child {flex:1 1 12rem}
#sort-priorities .sort-priority button {padding:.35rem .7rem;min-width:2.2rem;background:var(--paper);color:var(--accent);border:1px solid var(--line)}
#sort-priorities .sort-priority button:disabled {opacity:.45}
.catalog-workspace.grid-lines .table-scroll :is(td,th):not(:last-child) {border-inline-end:1px solid var(--line)}
@media(min-width:1050px) and (min-height:580px) {
  .pinned-menu .command-bar {position:sticky;top:0;z-index:25;box-shadow:0 2px 6px #15293414}
  .pinned-menu :is(.catalog-workspace,.catalog-workspace *) {scroll-margin-top:4rem}
}
.preferences-nav {display:flex;flex-wrap:wrap;gap:.45rem;margin-block:.6rem}
.preferences-nav a {border:1px solid var(--line);border-radius:.35rem;padding:.45rem .65rem;background:var(--paper);color:var(--accent)}
form[action="/preferences"] .preference-index input {width:100%}
@media(max-width:949px) {
  form[action="/preferences"] .preference-index {min-width:0}
  form[action="/preferences"] .preferences-nav {display:flex;flex-wrap:nowrap;overflow-x:auto;justify-content:flex-start;padding:.25rem;gap:.45rem}
  form[action="/preferences"] .preferences-nav a {flex:none;white-space:nowrap}
}
form[action="/preferences"] .preferences-nav a:is(:hover,[aria-current]) {background:var(--tint);color:var(--action);text-decoration:none}
@media(min-width:950px) {
  form[action="/preferences"]:has(.preference-index) {grid-template-columns:16rem minmax(0,1fr);gap:1rem}
  form[action="/preferences"]>.preference-index {grid-column:1;grid-row:1 / span var(--sections);position:sticky;top:.8rem;background:var(--paper);border:1px solid var(--line);border-radius:.5rem;padding:.65rem;max-height:calc(100vh - 2rem);overflow:auto}
  form[action="/preferences"] .preferences-nav {display:grid;gap:.12rem;margin-bottom:0}
  form[action="/preferences"] .preferences-nav a {border:0;text-decoration:none;padding:.46rem .6rem;font-weight:550;font-size:.95rem}
  form[action="/preferences"] .preferences-nav a[aria-current] {box-shadow:inset 3px 0 var(--action)}
  form[action="/preferences"]:has(.preference-index)>:not(aside) {grid-column:2}
  form[action="/preferences"] .preference-actions button[value="1"] {background:var(--action);color:var(--paper);font-weight:600}
  form[action="/preferences"]>.preference-index {display:flex;flex-direction:column;align-self:start;gap:.45rem}
  .preference-index .preferences-nav {min-height:4rem;overflow:auto;overscroll-behavior:contain}
  .preference-index .preference-actions {display:grid;gap:.4rem;border-top:1px solid var(--line);padding-top:.6rem;text-align:center}
  .preference-index .preference-actions button {max-width:100%;white-space:normal;overflow-wrap:anywhere}
}
.editor-form fieldset:target {outline:2px solid var(--accent);scroll-margin-top:1rem}
html[style*="--check-color"] body input[type=checkbox] {accent-color:var(--check-color)!important}
.page-help {margin:.5rem 0;padding:.6rem 1rem;background:var(--paper);border:1px solid var(--line);border-radius:.5rem}
.page-help summary {cursor:pointer;color:var(--accent)}

main form.editor-form:not([method]):is([action="/manage/collections"],[action="/manage/insights"]) {
  display:flex;flex-wrap:wrap;align-items:end;gap:.8rem;background:var(--paper);
  padding:1rem;border:1px solid var(--line);border-radius:.5rem;
}
main form.editor-form:not([method]):is([action="/manage/collections"],[action="/manage/insights"]) label {
  flex:1 1 14rem;min-width:0;
}
main:has(form[action="/manage/collections"]) .table-scroll table {width:100%}
main:has(form[action="/manage/insights"])>details {
  margin:.4rem 0;background:var(--paper);border:1px solid var(--line);border-radius:.4rem;
}
main:has(form[action="/manage/insights"])>details summary {padding:.7rem 1rem;color:var(--accent);cursor:pointer}
/* Shared chrome, including subpages opened from catalog commands. */
:root {--accent:#165976;--line:#cbd7df;--paper:#fff;--bg:#edf2f6;--ink:#172b3b;
  --muted:#4b6170;--soft:#f4f8fa;--head:#e2ebf0;--tint:#dff3ef;--action:#086a65}
body {font-family:system-ui,-apple-system,sans-serif;color:var(--ink)}
body:has(.catalog-header) {background:var(--bg)}
.catalog-header,.command-bar,.catalog-workspace,.quick-strip {max-width:112rem}
.catalog-header {background:#142c3d;border-radius:0;padding:.4rem 1rem}
.catalog-header h1 {font-size:1.2rem;letter-spacing:-.03em}
.catalog-mark {width:34px;height:34px;background:url('/favicon.png') center/contain no-repeat}
.catalog-header p {border-left:1px solid #587283;padding-left:1rem;font-size:.92rem}
#catalog-menu a[href="/edit/new"] {background:#a2e8d6;font-weight:700}
#catalog-menu a[href="/edit/new"]::before {content:"＋";font-size:1.15rem;margin-right:.3rem}
.command-bar,.quick-strip {background:var(--paper);border-bottom:1px solid var(--line);font-size:.92rem;padding:.28rem .7rem}
.command-bar :is(summary,button) {color:var(--ink);font-weight:500}
.command-bar .command-open {background:var(--soft);color:var(--accent)}
.command-bar kbd {font:inherit;font-size:.76rem;color:var(--muted)}
.command-bar summary:hover,.command-bar details[open] summary,.command-bar button:hover {background:var(--head)}
.command-bar details div {border-radius:.35rem;z-index:20}
.quick-strip {display:flex;flex-wrap:wrap;gap:.45rem;margin:auto}
.quick-strip:empty {display:none}
.quick-strip button,.quick-options button,.group-browser button {font:inherit;background:var(--soft);color:var(--accent);border:1px solid var(--line);padding:.38rem .55rem;border-radius:.35rem}
.quick-strip button:hover,.quick-options button:hover,.group-browser button:hover {background:var(--head)}
.quick-strip kbd {margin-right:.5rem;font:inherit;font-size:.8rem;color:var(--muted)}
.quick-options {width:min(30rem,96vw);border:1px solid var(--line);border-radius:.7rem;background:var(--paper);color:var(--ink)}
.quick-options::backdrop {background:#10233480}
.quick-options ol {padding-left:1.4rem}
.quick-options li {margin:.3rem 0}
.quick-options li span {display:inline-block;width:calc(100% - 5.5rem);overflow-wrap:anywhere;vertical-align:middle}
.quick-options button {margin-right:.4rem}
.quick-options select {width:100%;margin-bottom:.8rem}
.quick-options h2 {margin-top:0}
.theme-options {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.6rem;grid-column:1/-1}
.theme-options+small {margin-top:.4rem;grid-column:1/-1;color:var(--muted)}
body main .theme-options button {display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;width:100%;height:100%;padding:.4rem;overflow-wrap:anywhere;min-width:0}
body main .theme-options button[aria-pressed=true] {outline:2px solid var(--accent);outline-offset:1px;font-weight:700}
.theme-options button::before {content:"";display:block;height:2.7rem;border-radius:.28rem;margin-bottom:.35rem;
  background:linear-gradient(#08766d 20%,transparent 20%),linear-gradient(90deg,#dae6ec 22%,#fff 22%);border:1px solid var(--line)}
.theme-options button[data-mode=Dark]::before {background:linear-gradient(#124f58 20%,transparent 20%),linear-gradient(90deg,#304858 22%,#101820 22%)}
.theme-options button[data-mode=Automatic]::before {background:linear-gradient(#08766d 20%,transparent 20%),linear-gradient(115deg,#fff 50%,#101820 50%)}
.theme-setting {display:block;margin:.5rem 0;font-weight:600}
.theme-setting select {margin-left:.5rem}
.catalog-tools h2 button {display:flex;align-items:center;justify-content:space-between;font:inherit;text-transform:inherit;letter-spacing:inherit;background:none;border:0;color:var(--muted);padding:0;width:100%;text-align:left}
.catalog-tools h2 button::after {content:"−";font-size:1rem}
.catalog-tools h2 button[aria-expanded=false]::after {content:"+"}
.catalog-tools section.folded>a {display:none}
.catalog-tools .group-browser {padding:.6rem;border-top:0;border-bottom:1px solid var(--line)}
.group-browser summary {cursor:pointer;font-weight:650;padding:.55rem;color:var(--accent)}
.group-browser div {max-height:34vh;overflow:auto;overscroll-behavior:contain}
.group-browser input {width:100%;margin-bottom:.45rem;font-size:.9rem}
.group-browser button {display:block;width:100%;text-align:left;font-size:.9rem;background:none;border:0;overflow-wrap:anywhere}
.group-browser button[aria-current] {background:var(--tint);color:var(--action);font-weight:650}
.working {position:fixed;bottom:1rem;right:1rem;background:#173248;color:white;border:1px solid #627789;padding:.7rem 1rem;border-radius:.5rem;z-index:50}
.working button {margin-left:1rem;font-size:.9rem;padding:.28rem .55rem}
.working::before {content:"";display:inline-block;width:.8rem;height:.8rem;border-radius:50%;border:2px solid #9aebdc;border-right-color:transparent;margin-right:.65rem;vertical-align:middle}
@media(prefers-reduced-motion:no-preference) {
  .working::before {animation:amc-spin .8s linear infinite}
}
@keyframes amc-spin {to {transform:rotate(360deg)}}
@media(min-width:1050px) {
  .catalog-workspace:has(.catalog-tools) {grid-template-columns:14.5rem minmax(0,1fr)}
  .catalog-workspace .catalog-tools {margin:.8rem 0 0 .8rem}
  .catalog-workspace main {padding:.8rem}
  .catalog-tools section {padding:.55rem}
  .catalog-tools h2 {letter-spacing:.085em}
  .catalog-tools a {font-size:.9rem}
  .catalog-tools a:hover {background:var(--tint);color:var(--action);text-decoration:none}
  .catalog-workspace .catalog-filters {padding:.7rem .85rem;gap:.6rem .75rem;align-items:end}
  .catalog-filters :is(input:not([type=checkbox]),select,button) {padding:.42rem .55rem}
  .catalog-filters .layout-switch button {border-radius:0}
  .catalog-filters .layout-switch button:first-child {border-radius:.35rem 0 0 .35rem}
  .catalog-filters .layout-switch button:last-child {border-radius:0 .35rem .35rem 0}
  .layout-switch {gap:0}
  .catalog-filters .layout-switch button[aria-pressed=true],.catalog-filters>button:not([name],[type]) {background:var(--action);border-color:var(--action);color:white}
  .catalog-workspace .table-scroll th {background:var(--head);font-size:.89rem}
  .catalog-workspace .table-scroll th a {text-decoration:none}
  .catalog-workspace .table-scroll th a:hover {text-decoration:underline}
  .catalog-workspace .table-scroll td {font-size:.94rem}
  .table-scroll .column-resize::after {inset:23% 6px;border-inline:1px solid var(--muted)}
  .catalog-workspace :is(.movie-strip,.catalog-count,.catalog-history) {font-size:.9rem}
  .catalog-workspace .movie-strip button {border-radius:.35rem}
  .catalog-workspace .movie-strip button:hover:not(:disabled) {background:var(--tint);color:var(--action)}
  .catalog-workspace .table-scroll tr.active-movie:not([class*="tag-"]),.catalog-workspace .table-scroll tr.active-movie td:last-child {background:var(--tint)}
  .catalog-workspace .table-scroll a[id^=movie-] {text-decoration:none}
  .catalog-workspace .table-scroll a[id^=movie-]:hover {text-decoration:underline}
  .catalog-workspace input[form=batch-selection],#selection-tools #select-page {width:1.15rem;height:1.15rem;margin-right:.55rem}
}
@media(max-width:650px) {.side-toggle {display:none}}
@media(max-width:650px) {
  .catalog-header {padding:.5rem .75rem}
  .catalog-header p {padding-left:.35rem;font-size:.84rem}
  .command-bar {padding:.2rem .5rem;gap:0;justify-content:space-between}
  .command-bar button {font-size:.84rem;padding:.35rem .45rem}
  .command-bar .command-open {margin-left:0}
  .quick-strip {flex-wrap:nowrap;overflow-x:auto}
  .quick-strip button {min-height:44px;white-space:nowrap}
  .catalog-tools h2 button,.group-browser button {min-height:44px}
}
@media screen {
  html[data-theme=dark] {color-scheme:dark;--bg:#101820;--paper:#192632;--ink:#e3edf4;--line:#394d5d;
    --head:#293d4d;--soft:#21323f;--muted:#b0c1ce;--accent:#8bd2ef;--action:#77e1cc;--tint:#183f40}
  html[data-theme=dark] body {background:var(--bg);color:var(--ink)}
  html[data-theme=dark] :is(main,header,dialog,aside) a {color:var(--accent)}
  html[data-theme=dark] header a {color:#ebf5fa}
  html[data-theme=dark] :is(input:not([type=checkbox],[type=radio]),select,textarea) {color:var(--ink);background:var(--bg);border-color:#617886}
  html[data-theme=dark] :is(input[type=checkbox],input[type=radio]) {accent-color:#70cfbd}
  html[data-theme=dark] :is(button,dialog,.command-bar details div,.movie-popup,.card,.details,.catalog-preview,.workflow-form,.stat-summary div,.stat-tables section,.group-list,.catalog-history details[open],.editor-form fieldset,.editor-actions,.selection-panel,.search-help,.cell-form):not(#picture-viewer,#picture-viewer *) {color:var(--ink);background-color:var(--paper);border-color:var(--line)}
  html[data-theme=dark] body:not(:has(.catalog-workspace)) main :is(button:not(#picture-viewer *),input[type=submit]),
  html[data-theme=dark] .catalog-workspace :is(.layout-switch button,.movie-strip button,#selection-tools button,button[name=navigation],.compact-filters),
  html[data-theme=dark] main.details>section>nav a[rel] {background:var(--soft);color:var(--accent);border-color:var(--line)}
  html[data-theme=dark] .catalog-workspace .catalog-filters .layout-switch button[aria-pressed=true],
  html[data-theme=dark] body main :is(.movie-tabs button[aria-selected=true],.editor-actions button:not(#field-go),.editor-footer button),
  html[data-theme=dark] .catalog-workspace .catalog-filters>button:not([name],[type]) {background:#08766d;color:white;border-color:#339488}
  html[data-theme=dark] :is(button:hover:not(:disabled),.command-picker button:focus-visible,.catalog-tools a:hover,.command-bar details[open] summary,.movie-popup button:hover,.group-row th,.table-scroll th,th,main.details>section>dl dt,#recent-edits[open],#saved-filters[open]) {background:var(--head);color:var(--ink)}
  html[data-theme=dark] :is(.card p,.catalog-count,.poster-placeholder,.catalog-tools h2,.cover,.catalog-header p) {color:var(--muted)}
  html[data-theme=dark] .catalog-tools svg {stroke:var(--accent)}
  html[data-theme=dark] :is(.poster-placeholder,.cover,pre,.backup-list tr,.catalog-tools section a) {background-color:var(--soft)}
  html[data-theme=dark] .catalog-tools section a {background-color:transparent}
  html[data-theme=dark] .catalog-tools section a:hover {background-color:var(--head)}
  html[data-theme=dark] .stripes .table-scroll tbody tr:nth-child(even):not([class],:hover,:focus-within) {background:var(--soft)}
  html[data-theme=dark] :is(.table-scroll tr:hover,.table-scroll tr:focus-within,.card:focus-within,.poster-grid article.active-movie) {background:var(--tint)}
  html[data-theme=dark] :is(.card,.table-scroll tr)[class*="tag-"]:not(:hover,:focus-within) {color:#172b3b}
  html[data-theme=dark] :is(.card,.table-scroll tr)[class*="tag-"]:not(:hover,:focus-within) :is(a,p) {color:#124867}
  html[data-theme=dark] :is(.warning,[role=alert]) {background:#492a2c;color:#ffd9d9}
  html[data-theme=dark] button:disabled {opacity:.65}
}
header.catalog-header {position:relative;z-index:12;gap:.45rem 1rem;padding:.5rem 1.15rem;border-bottom:1px solid #305065}
.catalog-header .app-name {flex:none;font-size:1.13rem;letter-spacing:-.025em;font-weight:700;margin:0;line-height:1.2}
.catalog-header .app-name a {display:flex;align-items:center;gap:.55rem;color:#f7fbff;text-decoration:none}
.catalog-header .app-name a:hover {color:#adebdc}
.catalog-header p {min-width:5rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:22rem}
header.catalog-header #catalog-menu {gap:.22rem;font-size:.89rem;align-items:center}
#catalog-menu>a,#catalog-menu>details>summary {padding:.45rem .55rem;border-radius:.35rem;line-height:1.25;cursor:pointer}
#catalog-menu>a:hover,#catalog-menu>details>summary:hover,#catalog-menu>details[open]>summary {background:#29495e;text-decoration:none}
#catalog-menu>a[aria-current=page] {background:#28485c;color:#c1fff0;box-shadow:inset 0 -3px #79d8c6}
#catalog-menu>details {position:relative}
#catalog-menu>details>div {position:absolute;top:calc(100% + .4rem);right:0;display:grid;min-width:13rem;gap:.35rem;padding:.5rem;background:#193749;border:1px solid #547485;border-radius:.5rem;box-shadow:0 .5rem 1.3rem #00152340}
#catalog-menu .account-menu button {width:100%;text-align:left;background:#28495d;color:white;border:0}
#catalog-menu .account-menu button:hover {background:#375e74}
body header.catalog-header + header {border-radius:0 0 .6rem .6rem;background:var(--paper);color:var(--ink,#193449);padding:.7rem 1rem;border:1px solid var(--line);border-top:0}
body header.catalog-header + header h1 {font-size:1.32rem;letter-spacing:-.02em}
body header.catalog-header + header a {background:var(--soft,#e7f0f7);color:var(--accent);border:1px solid var(--line);font-size:.92rem;font-weight:600}
body header.catalog-header + header a:hover {background:var(--accent);color:var(--paper)}
body header.catalog-header + header a:focus-visible {outline-color:var(--accent)}
@media(min-width:651px) and (max-width:1170px) {
  header.catalog-header #catalog-menu {width:100%;justify-content:flex-start}
  header.catalog-header p {max-width:none}
}
@media(max-width:650px) {
  header.catalog-header {padding:.55rem .75rem;gap:.45rem}
  header.catalog-header .app-name {font-size:1rem}
  header.catalog-header #catalog-menu:not([hidden]) {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));width:100%;margin-top:0;gap:.35rem}
  #catalog-menu>a,#catalog-menu>details>summary {min-height:44px;background:#213e52;overflow-wrap:anywhere;align-content:center}
  #catalog-menu>details[open] {grid-column:1/-1}
  #catalog-menu>details>div {position:static;min-width:0;box-shadow:none}
  header.catalog-header #menu-toggle,header.catalog-header #tools-toggle {background:#25475d;color:#eef8ff;border-color:#48738d}
  body header.catalog-header + header {padding:.5rem .75rem;gap:.55rem}
  body header.catalog-header + header h1 {font-size:1.12rem;flex:1 1 8rem}
}
.text-files {display:flex;flex-wrap:wrap;gap:.45rem}
.catalog-workspace button.choose-group {border:1px solid var(--line);background:var(--paper);color:var(--accent);font-weight:550;cursor:pointer}
.catalog-workspace button.choose-group:hover {background:var(--tint)}
.catalog-workspace .table-scroll tr:has(input[form=batch-selection]:checked) td:first-child {box-shadow:inset 4px 0 #08766d}
.catalog-workspace .table-scroll tr:has(input[form=batch-selection]:checked):not([class*="tag-"]) td {background:var(--tint)}
@media(min-width:1050px) {
  .catalog-workspace .table-scroll table :is(td,th) {font-size:var(--grid-size,.92rem);padding-block:.32rem}
  .catalog-workspace .table-scroll td:has(>.row-actions) {white-space:nowrap}
  .catalog-workspace td .row-actions:not([open]) {display:inline-block;margin-left:.75rem}
  .catalog-workspace td .row-actions summary {min-height:0;padding:.28rem 0}
  .catalog-workspace td .row-actions form {white-space:normal}
  body:not(.posters-large,.posters-small) .catalog-workspace .table-scroll :is(.poster-placeholder,.poster-thumb) {width:34px;height:48px}
  body.compact .catalog-workspace .table-scroll td {padding-block:.12rem}
  body.compact:not(.posters-large) .catalog-workspace .table-scroll :is(.poster-placeholder,.poster-thumb) {width:23px;height:32px}
  .command-bar>details>summary {font-size:.89rem;padding:.38rem .55rem}
  .command-bar>details[open] summary {color:var(--accent)}
  .command-bar>details div button {display:flex;align-items:center;justify-content:space-between;gap:1.6rem;white-space:nowrap}
  .command-bar>details div button kbd {font-family:inherit;font-size:.78rem;color:var(--muted)}
  .catalog-workspace .selection-panel summary {min-height:0;padding:.15rem 0}
  .catalog-workspace #selection-tools>label {min-height:34px!important}
  .catalog-workspace #selection-tools button,.catalog-workspace #selection-by {padding:.32rem .55rem;border-radius:.28rem}
  .catalog-workspace .movie-strip .movie-tool {display:inline-flex;align-items:center;gap:.3rem}
  .workspace-options {width:min(38rem,94vw);max-height:88vh}
  .workspace-options>label:has([data-setting]) {display:inline-flex;width:49%;align-items:center;gap:.5rem}
  .workspace-options>fieldset:first-of-type {display:grid;grid-template-columns:1fr 1fr;gap:1rem}
}
.accessibility-setting p {grid-column:1/-1;margin:0;color:var(--muted);font-size:.92rem}
.accessibility-setting button {justify-self:start}
.accessibility-setting input[type=checkbox] {width:1.1rem;height:1.1rem;flex:none}
@media screen {
  html[data-text-scale="112.5"] {font-size:112.5%}
  html[data-text-scale="125"] {font-size:125%}
  html[data-text-scale="150"] {font-size:150%}
  html[data-text-scale] body {font-size:1rem}
  html[data-underline-links] a[href] {text-decoration:underline!important;text-underline-offset:.18em}
  html[data-reduce-motion] *,html[data-reduce-motion] *::before,html[data-reduce-motion] *::after {
    animation:none!important;transition:none!important;scroll-behavior:auto!important
  }
  html[data-high-contrast] {
    --ink:#000;--muted:#191919;--line:#454545;--paper:#fff;--bg:#fff;--soft:#f2f2f2;
    --head:#ddd;--tint:#c7eafa;--accent:#00368a;--action:#004539
  }
  html[data-theme=dark][data-high-contrast] {
    --ink:#fff;--muted:#eee;--line:#ddd;--paper:#000;--bg:#000;--soft:#151515;
    --head:#272727;--tint:#04434b;--accent:#8feaff;--action:#88ffcd
  }
  html[data-high-contrast] :is(main,dialog,aside,.command-bar) :is(input,textarea,select,button,th,td) {
    border-color:var(--line)!important
  }
  html[data-high-contrast] :focus-visible {outline:3px solid #ffbd00!important;outline-offset:1px;box-shadow:0 0 0 6px #000!important}
}
@media (forced-colors: active) {
  /* System palettes suppress shadows and background tints. */
  html body :focus-visible {outline:3px solid Highlight!important;outline-offset:-3px!important}
  #catalog-keyboard :is(tr,article).active-movie {outline:2px dashed CanvasText;outline-offset:-2px}
  #catalog-keyboard :is(tr,article):has(input[form=batch-selection]:checked) a[id^=movie-] {
    text-decoration:underline double;text-underline-offset:.2em
  }
  body :is(.command-bar,.movie-popup,.layout-switch,.movie-strip) button {border:1px solid ButtonText}
  body :is(button[aria-pressed=true],#catalog-menu a[aria-current=page],.command-bar details[open] summary) {
    text-decoration:underline;text-underline-offset:.2em
  }
}
"""
)
